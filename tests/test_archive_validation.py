"""Exercise runner outcomes with temporary archives and no live services."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ArchiveValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.dump = self.base / 'target with spaces' / 'dump'
        self.dump.mkdir(parents=True)
        self.start = int(time.time()) - 60
        self.runner = self.base / 'runner'
        source = (ROOT / 'bin/pvexb-backup').read_text()
        self.runner.write_text(source.split('\ncase "$ACTION" in', 1)[0])

    def archive(self, size=100, guest=101, kind='qemu', suffix='vma.zst', old=False, extra=''):
        timestamp = self.start - 3600 if old else self.start + 1
        stamp = time.strftime('%Y_%m_%d-%H_%M_%S', time.localtime(timestamp))
        path = self.dump / f'vzdump-{kind}-{guest}-{stamp}.{suffix}{extra}'
        path.write_bytes(b'x' * size)
        os.utime(path, (timestamp, timestamp))
        return path

    def run_backup(self, reports=False, guests='101', overrides='', percent=50):
        script = r'''
source "$TEST_RUNNER"
load_config() { :; }
validate_config() { :; }
validate_runtime_dependencies() { :; }
prune_logs() { :; }
acquire_lock() { :; }
run_power_on() { :; }
run_mount_nfs() { :; }
set_backup_storage_enabled() { :; }
preflight() { :; }
run_vzdump_for_guest() { return 0; }
mountpoint() { return 0; }
unmount_drive() { echo CLEANUP; }
run_power_off() { :; }
run_sleep_nas() { :; }
notify() { printf 'NOTICE: %s | %s\n' "$2" "$3"; }
MOUNT_POINT="$TEST_MOUNT"
RUN_LOG="$TEST_BASE/run.log"
MAIN_LOG="$TEST_BASE/main.log"
LOG_DIR="$TEST_BASE"
START_TS="$TEST_START"
RUN_ID=test
NODE_NAME=test-node
POWER_MODE=external
STORAGE_ID=test-storage
BACKUP_MODE=suspend
COMPRESS=zstd
TELEGRAM_REPORT_ENABLED="$TEST_REPORTS"
TELEGRAM_REPORT_STATE_DIR="$TEST_BASE/state"
ARCHIVE_SIZE_WARNING_PERCENT="$TEST_PERCENT"
read -r -a VM_IDS <<< "$TEST_GUESTS"
'''+overrides+'\nrun_backup\n'
        env = dict(os.environ, TEST_RUNNER=str(self.runner), TEST_MOUNT=str(self.dump.parent),
                   TEST_BASE=str(self.base), TEST_START=str(self.start), TEST_GUESTS=guests,
                   TEST_PERCENT=str(percent), TEST_REPORTS=str(reports).lower())
        result = subprocess.run(['bash', '-c', script], env=env, text=True, capture_output=True)
        self.assertIn('CLEANUP', result.stdout, result.stderr)
        self.assertNotIn('unbound variable', result.stderr)
        return result

    def assert_failed(self, result):
        self.assertEqual(result.returncode, 60, result.stdout + result.stderr)
        self.assertIn('NOTICE: pvexb-backup finished: FAILED', result.stdout)
        self.assertNotIn('finished: SUCCESS', result.stdout)
        self.assertLess(result.stdout.index('NOTICE: pvexb-backup guest backup failed'), result.stdout.index('CLEANUP'))

    def test_no_files_fails_and_alerts_with_reports_off(self):
        self.assert_failed(self.run_backup())
        self.assertFalse((self.base / 'state').exists())

    def test_empty_file_fails_even_when_vzdump_succeeded(self):
        self.archive(size=0)
        result = self.run_backup(reports=True)
        self.assert_failed(result)
        manifest = (self.base / 'state/test-test-node.tsv').read_text()
        self.assertIn('meta\tRESULT\tFAILED', manifest)
        self.assertIn('meta\tSUCCESS\t0', manifest)
        self.assertIn('meta\tVERIFIED\t0', manifest)

    def test_old_archive_does_not_satisfy_current_run(self):
        self.archive(old=True)
        self.assert_failed(self.run_backup())

    def test_notes_logs_and_unfinished_files_do_not_count(self):
        for extra in ['.notes', '.log', '.tmp', '.part', '.protected']:
            self.archive(extra=extra)
        self.assert_failed(self.run_backup())

    def test_supported_vm_and_container_archives_pass(self):
        for kind, base_suffix in [('qemu', 'vma'), ('lxc', 'tar')]:
            for compression in ['', '.zst', '.gz', '.lzo']:
                with self.subTest(kind=kind, compression=compression):
                    for old in self.dump.iterdir():
                        old.unlink()
                    self.archive(kind=kind, suffix=base_suffix + compression)
                    result = self.run_backup()
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('finished: SUCCESS', result.stdout)

    def test_stat_failure_fails_the_run(self):
        self.archive()
        self.assert_failed(self.run_backup(overrides='stat() { return 1; }'))

    def test_read_error_fails_the_run(self):
        self.archive()
        self.assert_failed(self.run_backup(overrides='head() { return 1; }'))

    def test_directory_inspection_error_fails_the_run(self):
        self.archive()
        self.assert_failed(self.run_backup(overrides='find() { return 1; }'))

    def test_mount_lost_before_verification_fails_the_run(self):
        self.archive()
        self.assert_failed(self.run_backup(overrides='mountpoint() { return 1; }'))

    def test_small_archive_warns_but_does_not_fail(self):
        self.archive(size=1000, old=True)
        self.archive(size=100)
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('archive size warning', result.stdout)
        self.assertIn('100 bytes', result.stdout)

    def test_size_warning_can_be_disabled(self):
        self.archive(size=1000, old=True)
        self.archive(size=100)
        result = self.run_backup(percent=0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('archive size warning', result.stdout)

    def test_failed_vzdump_is_not_rescued_by_nonempty_file(self):
        self.archive()
        result = self.run_backup(reports=True, overrides='run_vzdump_for_guest() { return 1; }')
        self.assert_failed(result)
        self.assertIn('meta\tVERIFIED\t0', (self.base / 'state/test-test-node.tsv').read_text())

    def test_mixed_guests_have_correct_counts_and_failure_id(self):
        self.archive(guest=102)
        result = self.run_backup(reports=True, guests='101 102')
        self.assert_failed(result)
        manifest = (self.base / 'state/test-test-node.tsv').read_text()
        for field in ['meta\tSUCCESS\t1', 'meta\tFAILED\t1', 'meta\tFAILED_IDS\t101', 'meta\tVERIFIED\t1']:
            self.assertIn(field, manifest)

    def test_symlink_is_not_an_archive(self):
        archive = self.archive()
        actual = self.base / 'data'
        archive.rename(actual)
        archive.symlink_to(actual)
        self.assert_failed(self.run_backup())

    def test_wrong_guest_archive_does_not_satisfy_expected_guest(self):
        self.archive(guest=102)
        self.assert_failed(self.run_backup())

    def test_wrong_archive_type_is_rejected(self):
        self.archive(kind='qemu', suffix='tar.zst')
        self.assert_failed(self.run_backup())

    def test_newest_empty_archive_is_not_hidden_by_an_older_current_run_file(self):
        self.archive(size=100, suffix='vma.gz')
        newer = self.archive(size=0)
        os.utime(newer, (self.start + 2, self.start + 2))
        self.assert_failed(self.run_backup())

    def test_first_backup_needs_no_history(self):
        self.archive(size=1)
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('archive size warning', result.stdout)

    def test_invalid_warning_percent_is_actionable(self):
        config = self.base / 'config'
        for value in ['-1', '101', '08', '50.0', 'bad']:
            with self.subTest(value=value):
                config.write_text(f'VM_LIST="101"\nLOG_DIR="{self.base}"\nTELEGRAM_ENABLED=false\nARCHIVE_SIZE_WARNING_PERCENT={value}\n')
                result = subprocess.run(['bash', '-c', 'source "$TEST_RUNNER"; load_config && validate_config'],
                                        env=dict(os.environ, TEST_RUNNER=str(self.runner), PVEXB_CONFIG=str(config)),
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 21, result.stdout + result.stderr)
                self.assertIn('ARCHIVE_SIZE_WARNING_PERCENT', result.stdout)
                self.assertIn(str(config), result.stdout)
