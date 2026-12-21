# ABOUTME: Exercises recovery with damaged inventories, progress logs and results.
# ABOUTME: Checks that file replacements and links cannot redirect backup operations.
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import backup, recovery


STAMP = '20261221_123456'


class RecoveryGuards(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / 'run'
        self.root.mkdir()
        part = dict(name='Pin', id='part', version_id='pin-v2', version_number=2, extension='f3d')
        folder = dict(name='Root', files=[part], subfolders=[])
        project = dict(name='Workshop', folders=[folder], ancestors=[])
        self.analysis = dict(timestamp=STAMP, projects=[project], hub_id='team', total_files=1,
                             selected_formats=['obj'], scope='single_project', cancelled=False, errors=[])
        self.inventory = Path(backup.write_report(self.root, 'analysis', STAMP, self.analysis))
        self.run = recovery.RunProgress.start(self.root, STAMP)
        self.target = self.run.targets[0]
        self.log = self.root / f'backup_progress_{STAMP}.jsonl'
        self.results = self.root / f'backup_results_{STAMP}.json'

    def resume(self):
        return recovery.RunProgress.resume(self.root, 'team')

    def test_damaged_inventory_explains_how_to_recover(self):
        del self.analysis['projects']
        for data in (json.dumps(self.analysis).encode(), b'[]', b'{"timestamp":', b'\xff'):
            with self.subTest(data=data):
                self.inventory.write_bytes(data)
                with self.assertRaisesRegex(ValueError, 'inventory.*fresh backup'):
                    self.resume()
                self.assertEqual(self.inventory.read_bytes(), data)

    def test_damaged_results_are_left_in_place(self):
        for data in (b'{}', b'[]', b'{"timestamp":', b'\xff'):
            with self.subTest(data=data):
                self.results.write_bytes(data)
                with self.assertRaisesRegex(ValueError, 'results.*aside'):
                    self.resume().preserve_results()
                self.assertEqual(self.results.read_bytes(), data)
                self.assertEqual(list(self.root.glob('backup_previous_*')), [])

    def test_results_link_is_never_archived(self):
        report = backup.report_results(STAMP, 1, [], cancelled=True, errors=[])
        other = self.root.parent / 'other.json'
        other.write_text(json.dumps(report), encoding='utf-8')
        self.results.symlink_to(other)

        with self.assertRaisesRegex(ValueError, 'results.*aside'):
            self.resume().preserve_results()

        self.assertTrue(self.results.is_symlink())
        self.assertEqual(json.loads(other.read_bytes()), report)
        self.assertEqual(list(self.root.glob('backup_previous_*')), [])

    def test_empty_or_damaged_progress_header_is_never_repaired(self):
        for data in (b'', b'{"event":', b'{"event":}\n', b'\xff\n', b'[' * 2000 + b']' * 2000 + b'\n'):
            with self.subTest(data=data):
                self.log.write_bytes(data)
                with self.assertRaisesRegex(ValueError, 'progress'):
                    self.resume()
                self.assertEqual(self.log.read_bytes(), data)

    def test_progress_hard_link_blocks_resume(self):
        os.link(self.log, self.root.parent / 'other')
        with self.assertRaisesRegex(ValueError, 'progress'):
            self.resume()

    def test_progress_hard_link_blocks_checkpoint_write(self):
        before = self.log.read_bytes()
        other = self.root.parent / 'other'
        os.link(self.log, other)

        with self.assertRaisesRegex(recovery.CheckpointError, 'progress'):
            self.run.record(1, self.target, 'opening')

        self.assertEqual(other.read_bytes(), before)
        self.assertEqual(self.log.read_bytes(), before)

    def test_identical_replacement_log_blocks_checkpoint_write(self):
        original = self.log.rename(self.root / 'original')
        before = original.read_bytes()
        self.log.write_bytes(before)

        with self.assertRaisesRegex(recovery.CheckpointError, 'progress'):
            self.run.record(1, self.target, 'opening')

        self.assertEqual(self.log.read_bytes(), before)
        self.assertEqual(original.read_bytes(), before)

    def test_resume_rejects_a_link_to_the_run_folder(self):
        link = self.root.parent / 'link'
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'dated'):
            recovery.RunProgress.resume(link, 'team')

    def test_unfinished_mesh_publication_names_the_folder_to_move_aside(self):
        folder = Path(self.target['base_path'] + '_OBJ')
        folder.mkdir(parents=True)
        mesh = folder / 'mesh.obj'
        mesh.write_bytes(b'v 1 2 3')
        material = folder / 'mesh.mtl'
        material.write_bytes(b'newmtl surface')
        self.run.verified(1, self.target, 'obj', mesh)
        mesh.unlink()
        pending, saved = self.resume().remaining(1, self.target)
        self.assertEqual(pending, [])
        self.assertIn(folder.name, saved['obj']['error'])
        self.assertIn('aside and resume', saved['obj']['error'])
        self.assertEqual(material.read_bytes(), b'newmtl surface')

    def test_linked_mesh_directory_is_a_conflict_even_with_identical_files(self):
        folder = Path(self.target['base_path'] + '_OBJ')
        folder.mkdir(parents=True)
        mesh = folder / 'mesh.obj'
        mesh.write_bytes(b'v 1 2 3')
        self.run.verified(1, self.target, 'obj', mesh)
        other = folder.rename(self.root.parent / 'other')
        folder.symlink_to(other, target_is_directory=True)

        pending, saved = self.resume().remaining(1, self.target)

        self.assertEqual(pending, [])
        self.assertFalse(saved['obj']['success'])
        self.assertEqual((other / 'mesh.obj').read_bytes(), b'v 1 2 3')
