# ABOUTME: Checks that Fusion cloud conversions name the requested saved design.
# ABOUTME: Exercises real download files, incomplete transfers and cancellation.

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Timer
import time
import unittest

from UltimateBackupForFusion import backup_paths, cloud_export


LINEAGE = 'urn:adsk.wipprod:dm.lineage:AbcdEfG_hijkLMNOPqrs-t'


class CloudExport(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / 'Fusion downloads'
        self.folder.mkdir()
        self.cancelled = Event()

    def wait(self, format_id='dwg', timeout=5):
        return cloud_export.wait_for_download(format_id, self.folder, self.cancelled.is_set, timeout)

    def test_command_names_the_requested_design_and_suppresses_email(self):
        for ext in ('dwg', 'dxf', 'fbx', 'skp', 'ipt'):
            with self.subTest(ext=ext):
                self.assertEqual(
                    cloud_export.command(ext, self.folder, LINEAGE),
                    f'data.fileExport {ext} "{self.folder}" "{LINEAGE}" /suppressUI /skipEmailNotice'
                )

    def test_cloud_translation_accepts_regional_lineage_ids(self):
        regional = LINEAGE.replace('wipprod', 'wipemea')
        self.assertIn(f'"{regional}"', cloud_export.command('ipt', self.folder, regional))
        with self.assertRaisesRegex(ValueError, 'lineage'):
            cloud_export.command('ipt', self.folder, regional.replace('wipemea', 'wip" /argument'))

    def test_a_pause_in_a_sketchup_download_does_not_finish_it(self):
        path = self.folder / 'part.skp'
        path.write_bytes(b'partial')
        delivery = Timer(1.0, path.write_bytes, args=(b'completed',))
        delivery.start()
        self.addCleanup(delivery.join)
        self.assertEqual(self.wait('skp').read_bytes(), b'completed')

    def test_rejects_unapproved_formats_and_command_arguments(self):
        for ext in ('', 'f3z', 'zip', 'stp', 'dwg /activeConfig', 'dwg\n'):
            with self.subTest(ext=ext), self.assertRaisesRegex(ValueError, 'format'):
                cloud_export.command(ext, self.folder, LINEAGE)
            with self.subTest(ext=ext), self.assertRaisesRegex(ValueError, 'format'):
                self.wait(ext, timeout=0)
        for folder in ('relative', self.folder / '..', self.folder / 'end"arg', self.folder / 'a\nb',
                       self.folder / 'a\0b', self.folder / 'a\rb'):
            with self.subTest(folder=folder), self.assertRaisesRegex(ValueError, 'directory'):
                cloud_export.command('dwg', folder, LINEAGE)
        for lineage in (None, '', 'urn:adsk.wipprod:dm.lineage:', 'urn:adsk.wipprod:fs.file:vf.x?version=1',
                        LINEAGE + ' /activeConfig', LINEAGE + '"', LINEAGE + '\n', LINEAGE + '/'):
            with self.subTest(lineage=lineage), self.assertRaisesRegex(ValueError, 'lineage'):
                cloud_export.command('dwg', self.folder, lineage)

    def test_waits_for_the_last_write_and_accepts_uppercase_extensions(self):
        path = self.folder / 'Gear v1.DWG'
        path.write_bytes(b'pre-sized')
        start = time.monotonic()
        delivery = Timer(0.2, path.write_bytes, args=(b'completed',))
        delivery.start()
        self.addCleanup(delivery.join)
        self.assertEqual(self.wait(), path)
        self.assertEqual(path.read_bytes(), b'completed')
        self.assertGreaterEqual(time.monotonic() - start, 0.6)

    def test_nonfinite_timeout_cannot_leave_fusion_waiting_forever(self):
        self.cancelled.set()
        for timeout in (float('nan'), float('inf')):
            with self.subTest(timeout=timeout), self.assertRaisesRegex(ValueError, 'timeout'):
                self.wait(timeout=timeout)

    def test_awaits_a_temporary_file_and_accepts_an_inventor_package(self):
        partial = self.folder / 'Assembly.zip.part'
        final = self.folder / 'Assembly.zip'
        partial.write_bytes(b'package')
        delivery = Timer(0.05, partial.rename, args=(final,))
        delivery.start()
        self.addCleanup(delivery.join)
        self.assertEqual(self.wait('ipt'), final)

    def test_cancel_during_delivery_leaves_the_file_untouched(self):
        path = self.folder / 'part.ipt'
        path.write_bytes(b'start')
        cancellation = Timer(0.05, self.cancelled.set)
        cancellation.start()
        self.addCleanup(cancellation.join)
        with self.assertRaisesRegex(InterruptedError, 'IPT'):
            self.wait('ipt')
        self.assertEqual(path.read_bytes(), b'start')

    def test_missing_empty_and_still_transferring_downloads_time_out(self):
        with self.assertRaisesRegex(backup_paths.DownloadTimeout, 'DWG'):
            self.wait(timeout=0)
        path = self.folder / 'part.dwg'
        path.touch()
        with self.assertRaisesRegex(TimeoutError, 'DWG'):
            self.wait(timeout=0.7)
        path.write_bytes(b'incomplete')
        (self.folder / 'transfer.tmp').touch()
        with self.assertRaisesRegex(TimeoutError, 'DWG'):
            self.wait(timeout=0.7)

    def test_rejects_another_format_or_two_completed_files(self):
        (self.folder / 'part.dwg').write_bytes(b'part')
        other = self.folder / 'second.zip'
        other.write_bytes(b'archive')
        with self.assertRaisesRegex(OSError, 'unexpected'):
            self.wait()
        other.rename(self.folder / 'second.DWG')
        with self.assertRaisesRegex(OSError, 'multiple'):
            self.wait()

    def test_rejects_directories_and_links_including_a_linked_download_folder(self):
        path = self.folder / 'part.dwg'
        path.mkdir()
        with self.assertRaisesRegex(OSError, 'regular file'):
            self.wait()
        path.rmdir()
        source = self.folder.parent / 'source'
        source.write_bytes(b'design')
        try:
            path.symlink_to(source)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows requires link creation privileges or Developer Mode.')
            raise
        with self.assertRaisesRegex(OSError, 'regular file'):
            self.wait()
        path.unlink()
        path.write_bytes(b'design')
        alias = self.folder.parent / 'alias'
        alias.symlink_to(self.folder, target_is_directory=True)
        with self.assertRaisesRegex(OSError, 'directory'):
            cloud_export.wait_for_download('dwg', alias, self.cancelled.is_set, 1)
