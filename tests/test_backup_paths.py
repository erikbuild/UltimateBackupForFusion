# ABOUTME: Checks that backup names stay distinct and portable across filesystems.
# ABOUTME: Exercises run allocation and export verification against real files.

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from backup_paths import create_run, unique_name, verify_export


class BackupNames(unittest.TestCase):
    def test_preserves_readable_names_and_disambiguates_collisions(self):
        used = set()
        names = [unique_name(name, used) for name in ('Café', 'CAFE\u0301', 'Café (2)', 'Café')]

        self.assertEqual(names, ['Café', 'CAFÉ (2)', 'Café (2) (2)', 'Café (3)'])

    def test_separators_reserved_characters_and_controls_cannot_make_paths(self):
        used = set()
        self.assertEqual(unique_name('A/B', used), 'A_B')
        self.assertEqual(unique_name('A\\B', used), 'A_B (2)')
        self.assertEqual(unique_name('C:<r>"|?*\0\n', used), 'C__r_______')
        for name in ('', '.', '..', '   ', '... '):
            with self.subTest(name=name):
                self.assertEqual(unique_name(name, set()), '_')

    def test_windows_device_names_are_reserved_even_with_extensions(self):
        for name in ('aux', 'NUL.txt', 'con .part', 'PRN', 'Lpt3', 'COM¹', 'CONOUT$'):
            with self.subTest(name=name):
                self.assertEqual(unique_name(name, set()), '_' + name)
        self.assertEqual(unique_name('Control plate...  ', set()), 'Control plate')

    def test_truncation_preserves_whole_characters_and_the_suffix(self):
        used = set()
        name = '車' * 100
        first = unique_name(name, used)
        second = unique_name(name + 'b', used)

        self.assertEqual(first, '車' * 53)
        self.assertEqual(second, '車' * 52 + ' (2)')

    def test_truncation_cannot_leave_a_device_name(self):
        self.assertEqual(unique_name('NUL' + ' ' * 160 + 'disk', set()), '_NUL')


class BackupFiles(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_concurrent_runs_cannot_reuse_or_overwrite_any_existing_path(self):
        stamp = '20261221_083001'
        existing = self.root / stamp
        existing.write_text('preserve me')
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(create_run, str(self.root), stamp) for _ in range(4)]
            runs = {Path(future.result()) for future in futures}

        self.assertEqual(len(runs), 4)
        for run in runs:
            self.assertEqual(run.parent, self.root)
            self.assertTrue(run.is_dir())
        self.assertEqual(existing.read_text(), 'preserve me')

    def test_refuses_relative_or_missing_destinations_and_unsafe_run_names(self):
        with self.assertRaises(ValueError):
            create_run('.', '20261221_083001')
        with self.assertRaises(NotADirectoryError):
            create_run(str(self.root / 'absent'), '20261221_083001')
        for name in ('', '.', '..', '../outside', 'a/b', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                create_run(str(self.root), name)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_success_requires_fusion_and_a_nonempty_regular_file(self):
        output = Path(create_run(str(self.root), '20261221_083001')) / 'part.stl'
        with self.assertRaisesRegex(OSError, 'part.stl'):
            verify_export(str(output), True)
        with self.assertRaisesRegex(OSError, 'regular file'):
            verify_export(str(output.parent), True)
        output.touch()
        with self.assertRaisesRegex(OSError, 'empty'):
            verify_export(str(output), True)
        output.write_bytes(bytes(80) + (1).to_bytes(4, 'little') + bytes(50))
        with self.assertRaisesRegex(OSError, 'Fusion'):
            verify_export(str(output), False)
        self.assertEqual(verify_export(str(output), True), 134)

    def test_stl_requires_a_positive_triangle_count_and_matching_size(self):
        output = self.root / 'part.stl'
        for count, length in ((0, 0), (1, 49), (1, 51), (2, 50)):
            output.write_bytes(bytes(80) + count.to_bytes(4, 'little') + bytes(length))
            with self.subTest(count=count, length=length), self.assertRaisesRegex(OSError, 'STL'):
                verify_export(str(output), True)

    def test_step_requires_both_exchange_markers(self):
        output = self.root / 'part.step'
        start = b'ISO-10303-21;\r\n'
        body = b'HEADER;\r\nENDSEC;\r\n'
        end = b'END-ISO-10303-21;\r\n'
        output.write_bytes(start + body + end)
        self.assertEqual(verify_export(str(output), True), output.stat().st_size)

        for contents in (body + end, start + body, start + body + end + b'trailing data'):
            output.write_bytes(contents)
            with self.subTest(contents=contents), self.assertRaisesRegex(OSError, 'STEP'):
                verify_export(str(output), True)

    def test_f3d_requires_a_readable_archive_with_verified_contents(self):
        output = self.root / 'part.f3d'
        with ZipFile(output, 'w') as archive:
            archive.writestr('folder/', b'')
        with self.assertRaisesRegex(OSError, 'F3D'):
            verify_export(str(output), True)

        with ZipFile(output, 'a') as archive:
            archive.writestr('folder/item', b'correct')
        self.assertEqual(verify_export(str(output), True), output.stat().st_size)

        contents = output.read_bytes()
        for damaged in (contents[:-20], contents.replace(b'correct', b'corrupt')):
            output.write_bytes(damaged)
            with self.assertRaisesRegex(OSError, 'F3D'):
                verify_export(str(output), True)

    def test_a_link_to_another_export_is_not_a_backup(self):
        original = self.root / 'source.f3d'
        original.write_bytes(b'preserve me')
        output = self.root / 'part.f3d'
        try:
            output.symlink_to(original)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows requires link creation privileges or Developer Mode.')
            raise

        with self.assertRaisesRegex(OSError, 'regular file'):
            verify_export(str(output), True)
