# AGENTS.md

Concise source of truth for AI agents working on this repo.

## Project

PVEXB is a Bash-based Proxmox USB backup runner. It preserves Home Assistant-triggered operation by default and keeps systemd scheduling optional.

## Versioning

- Semantic Versioning only: `MAJOR.MINOR.PATCH`.
- Root `VERSION` is the single source of truth.
- Any behavior, installer, script, docs, or compatibility change must bump `VERSION`.
- Update `CHANGELOG.md` in the same change as `VERSION`.
- Update `README.md` when user-facing commands, files, install behavior, errors, or defaults change.
- Scripts must read version from `../VERSION` in repo or `/usr/local/share/pvexb/VERSION` after install.

## GitHub Sync

- This repository is public on GitHub; keep `main` synchronized after completed version changes unless the user explicitly says not to push.
- Before committing a version change, verify `VERSION`, `CHANGELOG.md`, and any required `README.md` updates are included.
- Use clear commit messages that describe the user-facing change, for example `docs: add GitHub one-line install instructions`.
- Run the validation commands below before committing.
- After a successful commit, push the current branch to `origin`.

## Naming

- Canonical prefix: `pvexb-`.
- Main command: `bin/pvexb-backup`.
- Telegram helper: `bin/pvexb-send-telegram`.
- Keep compatibility wrappers unless explicitly removed.

## Safety

- Failure paths must be actionable: name the missing/bad file or command and say whether to rerun `install.sh` or edit config/env.
- Do not enable `pvexb-backup.timer` by default.
- Home Assistant mode expects systemd service/timer disabled.
- Preserve existing config/env files; migrate instead of overwrite.
- Back up legacy scripts before replacing them with wrappers.

## Validation

Run before handoff:

```bash
bash -n install.sh
bash -n bin/pvexb-backup
bash -n bin/pvexb-send-telegram
bash -n bin/pvexb-backup-report
bash -n bin/proxmox-usb-backup
bash -n bin/proxmox_usb_backup.sh
bash -n bin/unmount_usb_backup.sh
bash -n bin/send_telegram.sh
bash bin/pvexb-backup version
bash bin/pvexb-send-telegram --version
bash bin/pvexb-backup-report --version
```

## SilverBullet project record

For every material project change, use the `silverbullet-project-docs` skill before declaring the work complete. Material changes include implementation, configuration, source-policy changes, accepted architecture decisions, verified operational results, incidents, meaningful scope/status changes, and durable follow-up work. Do not create SilverBullet records for wording-only or formatting-only edits.

The canonical SilverBullet project page is:

```text
/home/rabin/remote-sync/silverbullet/Projects/Proxmox Backups.md
```

The daily note is:

```text
/home/rabin/remote-sync/silverbullet/Journal/Daily/YYYY-MM-DD.md
```

Before updating either page, read `/home/rabin/remote-sync/silverbullet/AGENTS.md`, inspect the existing canonical project page and work-date daily note, and preserve the knowledge base schema. Update the project page first with evidence-backed current state, verification, decisions, risks, and next steps. Keep its final `## Change Audit` section in reverse chronological order. Then add one concise activity line to the matching daily note using `[[Projects/FreshRSS Substack Content Pipeline]]`; do not duplicate the durable explanation there.

Use the work date supported by evidence, not a guessed date. Keep private homelab operational details in SilverBullet when useful, but never record credentials, tokens, or secret values. Do not commit or synchronize the SilverBullet repository - it's sync via syncthing.

