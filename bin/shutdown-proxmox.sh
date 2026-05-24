#!/usr/bin/env bash
# ============================================================
# Script Name: shutdown-proxmox.sh
# Version : v0.9.2-direct
# Author : Ruhani Rabin Homelab
# Node : pve-node01 / pve-node02
# Created : 2026-04-14
# Updated : 2026-05-08
#
# Description:
# Hardened Proxmox shutdown script with atomic locking,
# shutdown-state detection, and dual execution support
# (Home Assistant + systemd). Prevents duplicate execution,
# race conditions, and shutdown re-entry issues.
#
# Dependencies:
# - /usr/local/bin/send_telegram.sh (or skip via --direct)
# - flock (util-linux)
# - qm, pct (Proxmox)
#
# Usage:
# - Home Assistant:
#   /usr/local/bin/shutdown-proxmox.sh --execute
#
# - systemd:
#   systemctl start shutdown-proxmox.service
#
# - UPS-triggered (no internet, skip Telegram):
#   /usr/local/bin/shutdown-proxmox.sh --execute --direct
#
# - Manual (requires --execute flag):
#   /usr/local/bin/shutdown-proxmox.sh --execute
#
# Migration Note:
# This is the STANDALONE version with original paths preserved.
# When migrating to full Proxmox Agent, paths will change to
# canonical pa-* naming (pa-send-telegram.sh, /var/log/pa-shutdown, etc.)
#
# Changelog:
# v0.9.2-direct
# - Added --direct flag for UPS-triggered shutdown (skips Telegram)
# - Replaced hardcoded send_telegram.sh calls with notify() wrapper
# - notify() falls back to logger + log file in direct mode
#
# v0.9.1-hardened
# - Replaced lockfile with flock (atomic lock)
# - Added shutdown-state detection
# - Prevented re-entry during shutdown phase
# - Improved execution tracing (PID, PPID, caller)
# - Hardened against HA + systemd double-trigger
#
# v0.9.0
# - Replaced lockfile with flock (atomic lock)
# - Added shutdown-state detection
# - Prevented re-entry during shutdown phase
# - Improved execution tracing (PID, PPID, caller)
# - Hardened against HA + systemd double-trigger
#
# v0.8.1
# - Initial lock configuration
# ============================================================

set -o pipefail

# ==== settings ====
NODE_NAME=$(hostname -s)
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# ==== logging (standalone paths - preserved for compatibility) ====
LOG_DIR="/var/log/proxmox_shutdown"
LOG_FILE="$LOG_DIR/shutdown_$(date '+%Y-%m-%d').log"
mkdir -p "$LOG_DIR"

log() {
 echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] $1" >> "$LOG_FILE"
}

# ==== notification wrapper (Telegram or local-only) ====
notify() {
 local msg="$1"
 if [ "$DIRECT_MODE" -eq 1 ]; then
 log "DIRECT (no Telegram): $msg"
 logger -t "shutdown-proxmox" "DIRECT: $msg"
 else
 /usr/local/bin/send_telegram.sh "$msg"
 fi
}

# ============================================================
# Atomic Lock (flock) - Prevents duplicate execution
# ============================================================

LOCK_FILE="/var/lock/proxmox_shutdown.lock"
exec 200>$LOCK_FILE

flock -n 200 || {
 log "Abort: another shutdown instance already running"
 exit 1
}

# ============================================================
# Execution guard: allow systemd invocation, or explicit SSH-triggered --execute
# ============================================================

EXECUTE_FLAG=0
DIRECT_MODE=0
for arg in "$@"; do
 case "$arg" in
 --execute) EXECUTE_FLAG=1 ;;
 --direct)  DIRECT_MODE=1 ;;
 esac
done

if [[ -n "${INVOCATION_ID:-}" ]]; then
 CALLER="systemd"
elif [[ "$EXECUTE_FLAG" -eq 1 ]]; then
 CALLER="ssh"
else
 CALLER="unknown"
fi

log "EXECUTION START PID=$$ PPID=$PPID CALLER=$CALLER DIRECT=$DIRECT_MODE ARGS=$*"

if [[ "$CALLER" == "unknown" ]]; then
 log "Abort: invalid invocation (missing --execute or systemd)"
 exit 1
fi

# ============================================================
# Shutdown-state detection (critical) - Prevents re-entry during shutdown
# ============================================================

if systemctl is-system-running 2>/dev/null | grep -q "stopping"; then
 log "Abort: system already in stopping state"
 exit 1
fi

# ============================================================
# Boot protection
# ============================================================

uptime_secs=$(cut -d. -f1 /proc/uptime)
if [ "$uptime_secs" -lt 300 ]; then
 log "Skipping shutdown: system booted recently ($uptime_secs sec)"
 exit 0
fi

# ============================================================
# Log rotation (7 days)
# ============================================================

find "$LOG_DIR" -type f -name "shutdown_*.log" -mtime +7 -exec rm -f {} \;

# ============================================================
# Start shutdown
# ============================================================

START_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')

log "==== $NODE_NAME Shutdown started at $START_TS via $CALLER (direct=$DIRECT_MODE) ===="
logger "Proxmox $NODE_NAME shutdown initiated via $CALLER"

notify "⚠️  Proxmox $NODE_NAME shutdown started at <b>$START_TS</b>"

# ============================================================
# Wait helper
# ============================================================

wait_for_shutdown() {
 local TYPE="$1"
 local ID="$2"
 local TIMEOUT=120
 local INTERVAL=5
 local ELAPSED=0
 local STATUS

 while [ $ELAPSED -lt $TIMEOUT ]; do
 if [ "$TYPE" = "vm" ]; then
 STATUS=$(qm status "$ID" 2>/dev/null | awk '{print $2}')
 else
 STATUS=$(pct status "$ID" 2>/dev/null | awk '{print $2}')
 fi

 if [ "$STATUS" != "running" ]; then
 log "$TYPE $ID stopped successfully"
 return 0
 fi

 sleep $INTERVAL
 ELAPSED=$((ELAPSED + INTERVAL))
 done

 log "WARNING: $TYPE $ID timeout → forcing stop"

 if [ "$TYPE" = "vm" ]; then
 qm stop "$ID" >> "$LOG_FILE" 2>&1
 else
 pct stop "$ID" >> "$LOG_FILE" 2>&1
 fi

 return 1
}

# ============================================================
# Shutdown VMs
# ============================================================

log "Shutting down VMs..."

for vmid in $(qm list | awk 'NR>1 {print $1}'); do
 STATUS=$(qm status "$vmid" 2>/dev/null | awk '{print $2}')

 if [ "$STATUS" = "running" ]; then
 log "Shutting down VM $vmid"
 qm shutdown "$vmid" --timeout 90 >> "$LOG_FILE" 2>&1
 wait_for_shutdown "vm" "$vmid"
 else
 log "VM $vmid already stopped"
 fi
done

# ============================================================
# Shutdown LXCs
# ============================================================

log "Shutting down LXCs..."

for lxcid in $(pct list | awk 'NR>1 {print $1}'); do
 STATUS=$(pct status "$lxcid" 2>/dev/null | awk '{print $2}')

 if [ "$STATUS" = "running" ]; then
 log "Shutting down LXC $lxcid"
 pct shutdown "$lxcid" >> "$LOG_FILE" 2>&1
 wait_for_shutdown "lxc" "$lxcid"
 else
 log "LXC $lxcid already stopped"
 fi
done

# ============================================================
# Final notification
# ============================================================

FINAL_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')

log "Sending final shutdown notification"
notify "🛑 Proxmox host <b>$NODE_NAME</b> shutting down at <b>$FINAL_TS</b>"

sleep 3

# ============================================================
# Final shutdown
# ============================================================

log "Shutting down host now"
logger "Proxmox $NODE_NAME shutting down"

/sbin/shutdown -h now
