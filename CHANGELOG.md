# Changelog

All notable changes follow Semantic Versioning.

## [1.3.0] - 2026-11-27

### Added
- Always-on per-guest archive acceptance checks for USB and NAS backups,
  independent of detailed reporting. Require a mounted target and a new,
  readable, nonempty final archive after each successful `vzdump`.
- Warn when an archive is less than 50% of the previous archive's size for that
  guest. `ARCHIVE_SIZE_WARNING_PERCENT` accepts 0–100; 0 disables only the warning.
- Isolated failure-path tests for missing, empty, stale, unreadable, unfinished,
  and wrong-guest archives, mount loss, and filesystem inspection errors.

### Fixed
- Missing or invalid guest archives now fail the run with exit code 60 and the
  normal failure notification while still attempting normal cleanup.
- Sidecar files and symlinks cannot be counted as verified backups. A failed
  `vzdump` cannot be rescued by a leftover nonempty file.
- Detailed cards count only accepted archives and label rejected ones
  `NOT VERIFIED` rather than implying every rejection means a missing file.

## [1.2.1] - 2026-11-27

### Fixed
- Preserve existing systemd service definitions, custom launchers, timer schedules,
  masks, report hooks, enablement, and runtime state during upgrades. Fresh
  installs keep Home Assistant defaults; `PVEXB_DISABLE_SYSTEMD=auto` is the default.
- Require an explicit reporting migration choice before replacing a reporter on
  nodes without `TELEGRAM_REPORT_ENABLED`; back up the reporter and migrated config.
- Match service completion reports to the current systemd invocation and honor
  all non-success service results. Report unavailable verification when the
  current run has no manifest instead of reusing an earlier success.

### Added
- Offline regression coverage for USB and NAS upgrade behavior and reporting.
- `SYSTEMD_DIR` installer override for isolated validation.

## [1.2.0] - 2026-09-27

### Added
- Opt-in detailed Telegram completion reports for both `pvexb-backup.service`
  (network/NAS) and `pvexb-usb-backup.service` (USB launcher). Set
  `TELEGRAM_REPORT_ENABLED=true` to enable them after installation.
- `bin/pvexb-backup-report` renders a human-readable guest card from a
  pre-unmount manifest, including archive count, sizes, failed guests, and the
  run log. It labels verification as NAS or USB according to `POWER_MODE`.
- Systemd `ExecStopPost` drop-ins for both service names, installed and daemon
  reloaded by `install.sh`.

### Changed
- The backup runner records archive verification before unmount, so USB and
  NFS targets can use the same post-run reporting flow.

## [1.1.0] - 2026-05-16

### Added
- **bin/shutdown-proxmox.sh**: Hardened Proxmox shutdown script with VM/LXC graceful
  shutdown, flock locking, shutdown-state detection, and boot protection.
  - `--execute`: Required flag for SSH/HA invocation (prevents accidental runs).
  - `--direct`: Skips Telegram notifications, falls back to `logger` + log file only.
    Designed for UPS-triggered shutdown when internet is unavailable.
- **systemd-first triggering for Home Assistant**: New `systemd/pvexb-backup.service`
  with `TimeoutStartSec=12h` for long-running backups. HA should now use:
  `systemctl start --no-block pvexb-backup.service` instead of `nohup ... &`.
- **pvexb-usb-launcher**: New `bin/pvexb-usb-launcher` script for USB mode when HA
  does not mount the drive externally. Mounts by UUID, runs backup, unmounts.
- **pvexb-usb-backup.service**: New systemd service using the launcher for USB mode.
- **install.sh** now installs all three systemd units to `/etc/systemd/system/` and
  disables them by default (preserving HA-triggered mode). Set
  `PVEXB_DISABLE_SYSTEMD=false` to keep timer scheduling enabled.
- **USB_UUID** config variable: Set in `/etc/pvexb.conf` for automatic USB mount
  when using `pvexb-usb-launcher`.

### Changed
- README now recommends systemd triggering as primary, with `nohup` documented as
  legacy fallback.
- `systemd/pvexb-backup.service` now includes `TimeoutStartSec=12h` and `KillMode=process`
  for robust long-backup handling.

### Deprecated
- `nohup ... > /dev/null 2>&1 &` pattern in HA shell_command examples is now
  documented as legacy fallback. New setups should use systemd.

## [1.0.3] - 2026-05-14

### Fixed
- Disable `POWER_MODE=network` Proxmox storage again when preflight fails after
  temporary storage enablement. This prevents NAS-backed storage from staying
  enabled after low-free-space or storage validation failures.

## [1.0.2] - 2026-05-14

### Added
- `NETWORK_STORAGE_DISABLE_IDLE=true` for `POWER_MODE=network`: PVEXB now enables the
  Proxmox storage after the NFS mount succeeds and disables it again after unmount.
  This avoids `pvestatd` warning spam for on-demand NAS storage while preserving
  `is_mountpoint 1` protection against accidental local-root backup writes.

### Changed
- Network backup documentation now recommends `disable` + `is_mountpoint 1` for
  NAS-backed `dir` storage and clarifies that `pvexb-backup run` is the full
  network-mode validation path.

## [1.0.1] - 2026-05-02

### Changed
- Home Assistant `shell_command` examples now use `nohup ... &` for fire-and-forget
  async backup execution to avoid HA's ~60s command timeout on multi-VM backups

## [1.0.0] - 2026-05-02

### Added
- **POWER_MODE=network**: Support for NFS-based backups to a sleeping/wakeable NAS
  - WOL (Wake-on-LAN) to power on NAS before backup
  - Automatic NFS mount/unmount around backup window
  - Configurable NAS sleep after backup (SSH or custom command)
  - Sleep window scheduling (e.g., weekdays 1AM-7AM only)
  - New config variables: NAS_MAC, NAS_IP, NAS_SSH_USER, NFS_EXPORT, NFS_OPTIONS,
    NAS_SLEEP_MODE, NAS_SLEEP_CMD, NAS_SLEEP_WINDOW, NAS_PING_TIMEOUT, NAS_PING_INTERVAL
- Network dependency checks in install.sh (wakeonlan/etherwake, nfs-common)
- Network config section in pvexb.conf.example

### Changed
- POWER_MODE validation now accepts: external, command, network
- vzdump output now always logged to run log (removed --quiet flag)
- Version bump to 1.0.0 for new network backup architecture

### Compatibility
- POWER_MODE=external (USB) flow is fully unchanged -- existing node-01 setups continue to work
- All existing config variables, file names, and commands remain the same
- install.sh preserves existing config files and creates backups of legacy files

## [0.7.8] - 2026-05-01

- Added comprehensive troubleshooting section to README covering: mount failures, silent backup detection, storage errors, low free space, stale locks, Telegram issues, systemd hyphen escaping, and log locations.
- Added external triggering section with Home Assistant, systemd, and SSH/agent integration examples including direct mount approach.
- Added retention documentation explaining prune-backups in storage.cfg.
- Clarified that PVEXB does not mount or power the USB drive — only waits for mount.

## [0.7.7] - 2026-05-01

- Fixed GitHub one-line install: added `chmod +x install.sh` after tar extraction since `.tar.gz` archives from GitHub do not preserve executable permissions.

## [0.7.6] - 2026-04-29

- Added agent instructions for committing and syncing completed version changes to the public GitHub repository.

## [0.7.5] - 2026-04-29

- Added Proxmox host one-line GitHub install documentation with installer environment parameter examples.

## [0.7.4] - 2026-04-29

- Added an optional Proxmox-in-Docker test harness under `tests/proxmox-docker/`.
- Ignored test harness runtime data directories.

## [0.7.3] - 2026-04-29

- Added MIT license.
- Added `.gitignore` with common local artifacts and legacy `old-files/` exclusion.

## [0.7.2] - 2026-04-29

- Improved graceful failure messages for missing configs, missing dependencies, invalid Telegram env, and missing canonical wrapper targets.
- Added installer preflight checks for required repo files, commands, and SemVer source.
- Added agent instructions requiring version, changelog, and README updates for behavior changes.

## [0.7.1] - 2026-04-29

- Added `pvexb-` canonical naming with backward-compatible wrappers.
- Added install-time migration from legacy scripts/config/env files.
- Added Telegram credential setup during install.
- Added Home Assistant-safe systemd disabling by default.
- Added centralized version tracking via `VERSION`.
- Added script headers with relative dependency markers.
