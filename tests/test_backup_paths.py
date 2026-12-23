# ABOUTME: Checks that backup names stay distinct and portable across filesystems.
# ABOUTME: Exercises run allocation and export verification against real files.

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Timer
import unittest
from zipfile import ZipFile

from UltimateBackupForFusion import backup_paths
from UltimateBackupForFusion.backup_paths import create_run, unique_name, verify_export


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

    def test_download_waits_for_the_zip_directory_to_arrive(self):
        output = self.root / 'Assembly.F3Z'
        stopped = Event()
        with ZipFile(output, 'w') as archive:
            archive.writestr('Manifest.json', b'{}')
            archive.writestr('DesignDescription.json', b'{}')
            with self.assertRaisesRegex(backup_paths.DownloadTimeout, 'F3Z'):
                backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=0)

        partial = output.rename(self.root / 'transfer.part')
        delivery = Timer(0.05, partial.rename, args=(output,))
        delivery.start()
        self.addCleanup(delivery.join)
        self.assertEqual(backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=2), output)

    @unittest.skipIf(os.name == 'nt', 'Windows reserves these names.')
    def test_archive_leaf_can_contain_mac_filename_characters(self):
        for name in ('Gearbox 5:1', 'Aux', 'COM1', 'left\\right', 'aux.plate', 'X:Y table'):
            with self.subTest(name=name):
                self.assertEqual(backup_paths.prepare_archive_download(self.root, name), [])
        self.assertEqual(list(self.root.iterdir()), [])
        folders = backup_paths.prepare_archive_download(self.root, 'frame/aux.txt')
        self.assertEqual(folders, [self.root / 'frame'])

    def test_windows_archive_folders_cannot_alias_another_path(self):
        for name in ('a /b', 'a./b', 'aux.txt/b', 'frame/C:part', 'a|b/c', 'a\\b', 'C:/x', 'NUL', 'a/b:stream'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'assembly name'):
                backup_paths.archive_name_parts(name, windows=True)
        self.assertEqual(backup_paths.archive_name_parts('a/b', windows=True), ['a', 'b'])
        for name in ('W' * 161, 'Cafe\u0301', 'Long\u00a0name', 'Plate 6" wide', 'Rev A.', 'frame/Plate 6"'):
            self.assertEqual(backup_paths.archive_name_parts(name, windows=True), name.split('/'))

    def test_archive_name_cannot_redirect_the_download(self):
        for name in ('/root', '../escape', 'a/../b', 'a/./b', 'a//b', 'a/', 'a/..',
                     'a/.. /b', '\\root', 'a\\..\\b', 'a/\0b'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'assembly name'):
                backup_paths.prepare_archive_download(self.root, name)
            self.assertEqual(list(self.root.iterdir()), [])
        with self.assertRaisesRegex(ValueError, r"'\.\.'"):
            backup_paths.prepare_archive_download(self.root, 'frame/../left')
        with self.assertRaisesRegex(ValueError, 'frame//left.*empty'):
            backup_paths.prepare_archive_download(self.root, 'frame//left')

    def test_archive_preparation_refuses_redirected_or_existing_directories(self):
        outside = self.root / 'outside'
        outside.mkdir()
        link = self.root / 'link'
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(OSError, 'download directory'):
            backup_paths.prepare_archive_download(link, 'frame/left')
        with self.assertRaisesRegex(OSError, 'download directory'):
            backup_paths.wait_for_archive(link, Event().is_set, timeout=0)
        for name in ('outside/frame/left', 'link/frame/left'):
            with self.subTest(name=name), self.assertRaises(FileExistsError):
                backup_paths.prepare_archive_download(self.root, name)
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(os.name == 'nt', 'Directory junctions are Windows-specific.')
    def test_archive_wait_rejects_a_windows_junction(self):
        (self.root / 'outside').mkdir()
        subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', 'link', 'outside'],
                       cwd=self.root, check=True, capture_output=True)
        with self.assertRaisesRegex(OSError, 'download directory'):
            backup_paths.wait_for_archive(self.root / 'link', Event().is_set, timeout=0)

    @unittest.skipIf(os.name == 'nt', 'Windows manages folder permissions separately.')
    def test_archive_preparation_keeps_folders_private(self):
        previous = os.umask(0)
        self.addCleanup(os.umask, previous)
        folders = backup_paths.prepare_archive_download(self.root, 'frame/left/top')
        self.assertEqual([p.stat().st_mode & 0o777 for p in folders], [0o700, 0o700])

    def test_archive_wait_rechecks_parent_folders_and_ignores_unrelated_folders(self):
        folders = backup_paths.prepare_archive_download(self.root, 'a/b/c')
        other = self.root / 'other'
        other.mkdir()
        (other / 'part.f3d').touch()
        with self.assertRaises(backup_paths.DownloadTimeout):
            backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0, folders=folders)
        (self.root / 'a').rename(other / 'a')
        (self.root / 'a').symlink_to(other / 'a', target_is_directory=True)
        with self.assertRaisesRegex(OSError, 'download directory'):
            backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0, folders=folders)

    def test_archive_delivery_may_be_flat_but_must_be_unambiguous(self):
        folders = backup_paths.prepare_archive_download(self.root, 'a.f3d/b.f3z/c')
        output = self.root / 'flat.f3z'
        with ZipFile(output, 'w') as archive:
            archive.writestr('Manifest.json', b'{}')
            archive.writestr('DesignDescription.json', b'{}')
        self.assertEqual(backup_paths.wait_for_archive(
            self.root, Event().is_set, timeout=0, folders=folders), output)
        nested = self.root / 'a.f3d' / 'b.f3z' / 'c.f3z'
        nested.touch()
        with self.assertRaisesRegex(OSError, 'multiple'):
            backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0, folders=folders)
        nested.rename(nested.with_suffix('.f3d'))
        with self.assertRaisesRegex(OSError, 'standalone'):
            backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0, folders=folders)

    def test_an_embedded_design_does_not_finish_an_assembly_download(self):
        design = BytesIO()
        with ZipFile(design, 'w') as inner:
            inner.writestr('Manifest.dat', b'part')
            inner.writestr('Properties.dat', b'data')
        output = self.root / 'assembly.f3z'
        with output.open('wb') as stream, ZipFile(stream, 'w') as outer:
            outer.writestr('part.f3d', design.getvalue())
            stream.flush()
            with self.assertRaises(TimeoutError):
                backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0)
            outer.writestr('Manifest.json', b'{}')
            outer.writestr('DesignDescription.json', b'{}')
        self.assertEqual(backup_paths.wait_for_archive(self.root, Event().is_set, timeout=0), output)

    def test_download_stops_on_cancel_and_rejects_ambiguous_files(self):
        stopped = Event()
        stopped.set()
        with self.assertRaises(backup_paths.ArchiveCancelled):
            backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=1)
        stopped.clear()
        for name in ('first.f3z', 'other.f3z'):
            (self.root / name).write_bytes(b'unexpected')
        with self.assertRaisesRegex(OSError, 'multiple'):
            backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=1)

    def test_cancel_during_an_incomplete_download(self):
        partial = self.root / 'assembly.f3z'
        partial.write_bytes(b'PK')
        stopped = Event()
        cancellation = Timer(0.05, stopped.set)
        cancellation.start()
        self.addCleanup(cancellation.join)
        with self.assertRaisesRegex(backup_paths.ArchiveCancelled, 'waiting for F3Z'):
            backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=2)
        self.assertEqual(partial.read_bytes(), b'PK')

    def test_download_rejects_a_standalone_archive_or_directory(self):
        stopped = Event()
        wrong = self.root / 'assembly.f3z.f3d'
        wrong.touch()
        with self.assertRaisesRegex(OSError, 'F3D'):
            backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=1)
        wrong.unlink()
        (self.root / 'assembly.f3z').mkdir()
        with self.assertRaisesRegex(OSError, 'regular file'):
            backup_paths.wait_for_archive(self.root, stopped.is_set, timeout=1)

    def test_cloud_command_quotes_the_download_folder_and_rejects_injected_text(self):
        path = self.root / 'export staging'
        self.assertEqual(backup_paths.archive_command(path), f'data.fileExport f3z "{path}"')
        for suffix in ('a"b', 'one\ntwo', 'end\rstart', 'a\0b'):
            with self.assertRaises(ValueError):
                backup_paths.archive_command(self.root / suffix)

    def test_local_export_command_selects_the_protocol_and_rejects_injected_paths(self):
        step = self.root / 'test part.step'
        sat = self.root / 'test part.sat'
        self.assertEqual(backup_paths.local_command(step, 'step242'), f'NuClientCommands.ExportCmd "{step}" /UseAP242')
        self.assertEqual(backup_paths.local_command(step, 'step'), f'NuClientCommands.ExportCmd "{step}"')
        self.assertEqual(backup_paths.local_command(sat, 'sat'), f'NuClientCommands.ExportCmd "{sat}"')
        with self.assertRaises(ValueError):
            backup_paths.local_command(step, 'sat')
        for path in (Path('relative.step'), self.root / 'x.obj', self.root / 'a"b.step', self.root / 'a\nb.sat',
                     self.root / '..' / 'file.step', self.root / 'bad\x7f.step'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                backup_paths.local_command(path, 'step242')

    def test_obj_keeps_materials_and_textures_together_without_replacing_existing_files(self):
        stage = self.root / 'staging'
        stage.mkdir()
        destination = self.root / 'part.1_OBJ'
        (stage / 'mesh.obj').write_bytes(b'mtllib mesh.mtl\nf 1 2 3\n')
        (stage / 'mesh.mtl').write_bytes(b'newmtl steel\nmap_Kd steel.png\n')
        (stage / 'steel.png').write_bytes(b'texture')
        backup_paths.publish_obj(stage, destination)
        self.assertEqual((destination / 'mesh.obj').read_bytes(), b'mtllib mesh.mtl\nf 1 2 3\n')
        self.assertIn(b'steel.png', (destination / 'mesh.mtl').read_bytes())
        self.assertEqual((destination / 'steel.png').read_bytes(), b'texture')
        retry = self.root / 'retry'
        retry.mkdir()
        (retry / 'mesh.obj').write_bytes(b'f 3 2 1\n')
        with self.assertRaises(FileExistsError):
            backup_paths.publish_obj(retry, destination)
        self.assertEqual((destination / 'mesh.obj').read_bytes(), b'mtllib mesh.mtl\nf 1 2 3\n')

    def test_obj_rejects_missing_or_unsafe_materials_before_publishing(self):
        stage = self.root / 'staging'
        stage.mkdir()
        destination = self.root / 'part_OBJ'
        (self.root / 'other.mtl').write_bytes(b'newmtl other')
        for name in (b'missing.mtl', b'../other.mtl'):
            (stage / 'mesh.obj').write_bytes(b'mtllib ' + name + b'\nf 1 2 3\n')
            with self.subTest(name=name), self.assertRaisesRegex(OSError, 'material'):
                backup_paths.publish_obj(stage, destination)
            self.assertFalse(destination.exists())

    def test_obj_rejects_a_missing_texture_beside_an_existing_material(self):
        stage = self.root / 'staging'
        stage.mkdir()
        (stage / 'mesh.obj').write_bytes(b'mtllib mesh.mtl\nf 1 2 3\n')
        (stage / 'mesh.mtl').write_bytes(b'newmtl steel\nmap_Kd missing.png\n')
        destination = self.root / 'part_OBJ'
        with self.assertRaisesRegex(OSError, 'texture'):
            backup_paths.publish_obj(stage, destination)
        self.assertFalse(destination.exists())

    def test_obj_rejects_wrong_material_type_or_empty_companion(self):
        stage = self.root / 'staging'
        stage.mkdir()
        for name, contents, detail in [('mesh.txt', b'newmtl steel', 'material'), ('mesh.mtl', b'', 'empty')]:
            (stage / 'mesh.obj').write_text(f'mtllib {name}\nf 1 2 3\n')
            (stage / name).write_bytes(contents)
            with self.subTest(name=name), self.assertRaisesRegex(OSError, detail):
                backup_paths.publish_obj(stage, self.root / 'part_OBJ')
            self.assertFalse((self.root / 'part_OBJ').exists())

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

    def test_competing_exports_cannot_replace_the_winner(self):
        destination = self.root / 'assembly.f3z'
        candidates = [self.root / name for name in ('left', 'right')]
        for path in candidates:
            path.write_bytes(path.name.encode() * 1024)

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(backup_paths.publish_export, path, destination): path for path in candidates}
        winner, = [path for job, path in jobs.items() if job.exception() is None]
        failure, = [job.exception() for job in jobs if job.exception() is not None]
        self.assertIsInstance(failure, FileExistsError)
        self.assertEqual(destination.read_bytes(), winner.name.encode() * 1024)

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

    def test_original_download_requires_bytes_without_interpreting_the_extension(self):
        output = self.root / 'upload.step'
        output.touch()
        with self.assertRaisesRegex(OSError, 'empty'):
            backup_paths.verify_file(output, True)
        contents = b'original upload'
        output.write_bytes(contents)
        with self.assertRaisesRegex(OSError, 'Fusion'):
            backup_paths.verify_file(output, False)
        self.assertEqual(backup_paths.verify_file(output, True), len(contents))
        with self.assertRaisesRegex(OSError, 'STEP'):
            verify_export(str(output), True)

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
        with self.assertRaisesRegex(OSError, 'regular file'):
            backup_paths.verify_file(output, True)
