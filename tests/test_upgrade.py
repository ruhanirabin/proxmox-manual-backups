"""Offline regression checks: python3 -m unittest discover -s tests -v."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state = self.base / 'state'
        self.state.mkdir()
        self.conf = self.base / 'pvexb.conf'
        self.conf.write_text(f'TELEGRAM_REPORT_ENABLED=true\nTELEGRAM_REPORT_STATE_DIR="{self.state}"\n')
        self.env = dict(os.environ, PVEXB_CONFIG=str(self.conf))
        for key in ('INVOCATION_ID', 'SERVICE_RESULT', 'EXIT_CODE', 'EXIT_STATUS'):
            self.env.pop(key, None)
        self.node = subprocess.check_output(['hostname', '-s'], text=True).strip()

    def manifest(self, invocation='old'):
        path = self.state / f'run-{self.node}.tsv'
        path.write_text(f'meta\tINVOCATION_ID\t{invocation}\nmeta\tRESULT\tSUCCESS\nmeta\tSUCCESS\t1\nmeta\tFAILED\t0\nmeta\tVERIFIED\t1\n')
        return path

    def report(self, **context):
        return subprocess.run(['bash', str(ROOT / 'bin/pvexb-backup-report'), '--dry-run'],
                              env=dict(self.env, **context), text=True, capture_output=True, check=True).stdout

    def test_failure_does_not_reuse_earlier_success(self):
        self.manifest()
        output = self.report(INVOCATION_ID='current', SERVICE_RESULT='exit-code')
        self.assertNotIn('<b>SUCCESS</b>', output)
        self.assertIn('exit-code', output)
        self.assertIn('unavailable', output)

    def test_service_failure_overrides_matching_success(self):
        self.manifest('current')
        output = self.report(INVOCATION_ID='current', SERVICE_RESULT='timeout')
        self.assertIn('<b>FAILED</b>', output)
        self.assertIn('timeout', output)

    def test_matching_success(self):
        self.manifest('current')
        self.assertIn('<b>SUCCESS</b>', self.report(INVOCATION_ID='current', SERVICE_RESULT='success'))

    def test_missing_current_manifest_never_claims_success(self):
        self.manifest()
        output = self.report(INVOCATION_ID='current', SERVICE_RESULT='success')
        self.assertNotIn('<b>SUCCESS</b>', output)
        self.assertIn('unavailable', output)

    def test_failed_service_without_invocation_does_not_reuse_success(self):
        self.manifest()
        output = self.report(SERVICE_RESULT='signal', EXIT_CODE='killed', EXIT_STATUS='TERM')
        self.assertNotIn('<b>SUCCESS</b>', output)
        self.assertIn('signal', output)
        self.assertIn('killed/TERM', output)

    def test_runner_writes_invocation_into_manifest(self):
        source = (ROOT / 'bin/pvexb-backup').read_text()
        function = source.split('write_report_manifest() {', 1)[1].split('\nunmount_drive()', 1)[0]
        script = 'write_report_manifest() {' + function + '\n' + """
log() { :; }
TELEGRAM_REPORT_ENABLED=true
TELEGRAM_REPORT_STATE_DIR="$TEST_STATE"
RUN_ID=test
NODE_NAME=test-node
START_TS=1
POWER_MODE=external
STORAGE_ID=test-storage
RUN_LOG=test.log
VM_IDS=(101)
declare -A REPORT_SIZES=([101]=42) REPORT_FOUND=([101]=true)
write_report_manifest SUCCESS 10 1 0 none
"""
        subprocess.run(['bash', '-c', script], check=True,
                       env=dict(self.env, INVOCATION_ID='current', TEST_STATE=str(self.state)))
        text = (self.state / 'test-test-node.tsv').read_text()
        self.assertIn('meta\tINVOCATION_ID\tcurrent', text)
        self.assertIn('guest\t101\tverified\t42', text)

    def test_manual_preview_can_read_latest_manifest(self):
        self.manifest()
        self.assertIn('<b>SUCCESS</b>', self.report())


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.prefix = self.base / 'bin'
        self.units = self.base / 'systemd'
        self.prefix.mkdir()
        self.units.mkdir()
        self.conf = self.base / 'pvexb.conf'
        self.calls = self.base / 'systemctl.calls'
        fake = self.base / 'fake'
        fake.mkdir()
        ctl = fake / 'systemctl'
        ctl.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "$CALLS"\n'
                       'if [ "$1" = show ]; then\n'
                       '  if [ "$2" = "${EXTERNAL_UNIT:-}" ]; then echo /usr/lib/systemd/system/$2; fi\n'
                       '  exit 0\nfi\n')
        ctl.chmod(0o755)
        self.env = dict(os.environ, PATH=f'{fake}:{os.environ["PATH"]}',
                        CALLS=str(self.calls), PREFIX=str(self.prefix),
                        SHARE_DIR=str(self.base / 'share'), CONFIG_FILE=str(self.conf),
                        TELEGRAM_ENV_FILE=str(self.base / 'telegram.env'),
                        LEGACY_CONFIG_FILE=str(self.base / 'legacy.conf'),
                        LEGACY_TELEGRAM_ENV_FILE=str(self.base / 'legacy.env'),
                        LOG_DIR=str(self.base / 'logs'), LOGROTATE_DIR=str(self.base / 'rotate'),
                        SYSTEMD_DIR=str(self.units), BACKUP_DIR=str(self.base / 'backups'),
                        PVEXB_INSTALL_NONINTERACTIVE='true', PVEXB_DISABLE_SYSTEMD='auto',
                        PVEXB_MIGRATE_REPORT_ENABLED='')

    def install(self, **options):
        return subprocess.run(['bash', 'install.sh'], cwd=ROOT,
                              env=dict(self.env, **options), text=True, capture_output=True)

    def test_fresh_install_keeps_timer_disabled(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('disable --now pvexb-backup.timer', self.calls.read_text())
        self.assertIn('TELEGRAM_REPORT_ENABLED=false', self.conf.read_text())

    def test_node01_preserves_custom_launcher_and_configuration(self):
        self.conf.write_text('POWER_MODE="external"\n')
        unit = self.units / 'pvexb-usb-backup.service'
        unit.write_text('[Service]\nExecStart=/usr/local/sbin/custom-usb-launcher\n')
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('custom-usb-launcher', unit.read_text())
        self.assertEqual(self.conf.read_text(), 'POWER_MODE="external"\n')
        self.assertNotIn('disable', self.calls.read_text())
        self.assertNotIn('enable ', self.calls.read_text())

    def node02(self):
        self.conf.write_text('POWER_MODE="network"\n')
        (self.prefix / 'pvexb-backup-report').write_text('# custom pvexb-backup reporter\n')
        (self.units / 'pvexb-backup.timer').write_text('[Timer]\nOnCalendar=Sat *-*-* 09:00:00\n')
        hook = self.units / 'pvexb-backup.service.d'
        hook.mkdir()
        (hook / '10-telegram-report.conf').write_text('# custom hook\n')

    def test_node02_requires_explicit_report_migration_before_writes(self):
        self.node02()
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('PVEXB_MIGRATE_REPORT_ENABLED=true', result.stderr)
        self.assertFalse((self.base / 'share').exists())
        self.assertEqual((self.prefix / 'pvexb-backup-report').read_text(), '# custom pvexb-backup reporter\n')

    def test_node02_keeps_weekly_schedule_and_migrates_reports(self):
        self.node02()
        result = self.install(PVEXB_MIGRATE_REPORT_ENABLED='true')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('OnCalendar=Sat *-*-* 09:00:00', (self.units / 'pvexb-backup.timer').read_text())
        self.assertNotIn('disable', self.calls.read_text())
        self.assertIn('TELEGRAM_REPORT_ENABLED=true', self.conf.read_text())
        self.assertEqual((self.base / 'backups/pvexb.conf').read_text(), 'POWER_MODE="network"\n')
        self.assertEqual((self.base / 'backups/pvexb-backup-report').read_text(), '# custom pvexb-backup reporter\n')
        self.assertEqual((self.units / 'pvexb-backup.service.d/10-telegram-report.conf').read_text(), '# custom hook\n')
        # A repeat install must not duplicate migration settings.
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.conf.read_text().count('TELEGRAM_REPORT_ENABLED='), 1)

    def test_report_migration_can_explicitly_opt_out(self):
        self.node02()
        result = self.install(PVEXB_MIGRATE_REPORT_ENABLED='false')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TELEGRAM_REPORT_ENABLED=false', self.conf.read_text())

    def test_explicit_disabled_reports_are_preserved(self):
        self.node02()
        self.conf.write_text('POWER_MODE="network"\nTELEGRAM_REPORT_ENABLED=false\n')
        result = self.install(PVEXB_MIGRATE_REPORT_ENABLED='true')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TELEGRAM_REPORT_ENABLED=false', self.conf.read_text())

    def test_package_supplied_timer_is_not_shadowed_or_disabled(self):
        result = self.install(EXTERNAL_UNIT='pvexb-backup.timer')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.units / 'pvexb-backup.timer').exists())
        self.assertNotIn('disable', self.calls.read_text())

    def test_masked_unit_is_preserved(self):
        self.conf.write_text('POWER_MODE="external"\n')
        timer = self.units / 'pvexb-backup.timer'
        timer.symlink_to('/dev/null')
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(timer.is_symlink())
        self.assertNotIn('disable', self.calls.read_text())


if __name__ == '__main__':
    unittest.main()
