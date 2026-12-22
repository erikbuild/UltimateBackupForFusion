# ABOUTME: Exercises interrupted backups and repeated resume attempts on disk.
# ABOUTME: Checks that inventory identity and output contents survive a process exit.
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import backup, backup_paths, cloud_export, recovery


STAMP = '20261221_123456'


class RunRecovery(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        files = [dict(name='Pin', id='part', version_id='pin-v2', version_number=2, extension='f3d')] * 2
        folder = dict(name='Root', files=files, subfolders=[])
        project = dict(name='Workshop', folders=[folder], ancestors=[])
        self.analysis = dict(timestamp=STAMP, projects=[project], scope='single_project',
                             selected_formats=['fusion', 'step242'], hub_id='team',
                             cancelled=False, errors=[], total_files=2)
        self.inventory = Path(backup.write_report(self.root, 'analysis', STAMP, self.analysis))
        self.log = self.root / f'backup_progress_{STAMP}.jsonl'
        self.targets = list(backup_paths.export_targets([project], self.root, STAMP))

    def start(self):
        return recovery.RunProgress.start(self.root, STAMP)

    def resume(self):
        return recovery.RunProgress.resume(self.root, 'team')

    def test_progress_survives_two_interruptions_during_a_write(self):
        run = self.start()
        run.record(1, self.targets[0], 'opening')
        for index in (1, 2):
            with self.log.open('ab') as stream:
                stream.write(b'{"interrupted":"\xf0')
            resumed = self.resume()
            self.assertEqual(resumed.analysis, self.analysis)
            resumed.record(index, self.targets[index - 1], 'finished', status='success')
        rows = [json.loads(line) for line in self.log.read_bytes().splitlines()]
        self.assertEqual([row['event'] for row in rows], ['inventory', 'opening', 'finished', 'finished'])
        self.assertEqual(rows[-1]['version_id'], 'pin-v2')
        self.assertEqual(rows[-1]['index'], 2)

    def test_cancelled_inventory_or_missing_progress_cannot_be_resumed(self):
        with self.assertRaisesRegex(ValueError, 'progress'):
            self.resume()
        self.analysis['cancelled'] = True
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        with self.assertRaisesRegex(ValueError, 'scan'):
            self.start()
        self.assertFalse(self.log.exists())

    def test_wrong_hub_and_changed_inventory_are_rejected_before_writes(self):
        self.start()
        before = self.log.read_bytes()
        with self.assertRaisesRegex(ValueError, 'hub'):
            recovery.RunProgress.resume(self.root, 'personal')
        self.analysis['selected_formats'].append('dwg')
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        with self.assertRaisesRegex(ValueError, 'inventory'):
            self.resume()
        self.assertEqual(self.log.read_bytes(), before)

    def test_invalid_run_folder_and_ambiguous_inventories_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'dated'):
            recovery.RunProgress.resume(self.root.parent / 'missing', 'team')
        self.start()
        backup.write_report(self.root, 'analysis', '20261221_123457', self.analysis)
        with self.assertRaisesRegex(ValueError, 'dated'):
            self.resume()

    def test_timestamp_is_not_a_path_and_formats_are_known(self):
        for field, value in [('timestamp', '../../other'), ('selected_formats', []),
                             ('selected_formats', ['f3d']), ('total_files', 1),
                             ('errors', [None]), ('errors', ['No access', {'folder': 'Fixtures'}])]:
            with self.subTest(field=field):
                backup.write_report(self.root, 'analysis', STAMP, {**self.analysis, field: value})
                with self.assertRaisesRegex(ValueError, 'inventory'):
                    self.start()
                self.assertFalse(self.log.exists())

    def test_progress_cannot_be_overwritten_or_follow_a_link(self):
        self.start()
        with self.assertRaises(FileExistsError):
            self.start()
        other = self.log.rename(self.root / 'other')
        self.log.symlink_to(other)
        with self.assertRaisesRegex(ValueError, 'progress'):
            self.resume()

    def test_damaged_complete_record_is_not_discarded(self):
        self.start()
        with self.log.open('ab') as stream:
            stream.write(b'{"bad":}\n')
        before = self.log.read_bytes()
        with self.assertRaisesRegex(ValueError, 'progress'):
            self.resume()
        self.assertEqual(self.log.read_bytes(), before)

    def test_a_second_writer_cannot_truncate_progress(self):
        original = self.start()
        second = self.resume()
        original.record(1, self.targets[0], 'opening')
        before = self.log.read_bytes()
        with self.assertRaisesRegex(recovery.CheckpointError, 'progress'):
            second.record(2, self.targets[1], 'opening')
        self.assertEqual(self.log.read_bytes(), before)

    def test_resume_uses_occurrence_and_format_even_when_versions_repeat(self):
        first, second = self.targets
        run = self.start()
        path = Path(first['base_path'] + '.AP242.step')
        path.parent.mkdir()
        path.write_bytes(b'one export')
        run.verified(1, first, 'step242', path)
        resumed = self.resume()
        pending, saved = resumed.remaining(1, first)
        self.assertEqual(pending, ['fusion'])
        self.assertEqual(saved['step242'], dict(success=True, bytes=10, path=str(path), reused=True,
                                                files={path.name: hashlib.sha256(b'one export').hexdigest()}))
        self.assertEqual(resumed.remaining(2, second), (['fusion', 'step242'], {}))

        path.write_bytes(b'same size!')
        pending, saved = self.resume().remaining(1, first)
        self.assertEqual(pending, ['fusion'])
        self.assertFalse(saved['step242']['success'])
        self.assertIn('changed', saved['step242']['error'])
        self.assertEqual(path.read_bytes(), b'same size!')
        path.unlink()
        self.assertEqual(self.resume().remaining(1, first), (['fusion', 'step242'], {}))

    def test_recorded_native_type_and_inventor_package_are_unambiguous(self):
        self.analysis['selected_formats'] = ['fusion', 'ipt']
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        run = self.start()
        for i, (name, ending) in enumerate([('f3z', '.inventor.zip'), ('f3d', '.ipt')], 1):
            target = self.targets[i - 1]
            for kind, suffix in ((name, '.' + name), ('ipt', ending)):
                path = Path(target['base_path'] + suffix)
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b'checked export')
                run.verified(i, target, kind, path)
            pending, saved = self.resume().remaining(i, target)
            self.assertEqual(pending, [])
            self.assertEqual(set(saved), {name, 'ipt'})
            self.assertTrue(all(value['success'] for value in saved.values()))
            self.assertTrue(saved['ipt']['path'].endswith(ending))
        first = self.targets[0]
        Path(first['base_path'] + '.f3d').write_bytes(b'other archive')
        pending, saved = self.resume().remaining(1, first)
        self.assertFalse(saved['f3z']['success'])
        self.assertTrue(saved['f3z']['requires_f3z'])
        self.assertTrue(saved['ipt']['success'])

    def test_materials_and_textures_are_part_of_the_mesh_checkpoint(self):
        self.analysis['selected_formats'] = ['obj']
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        run = self.start()
        target = self.targets[0]
        folder = Path(target['base_path'] + '_OBJ')
        folder.mkdir(parents=True)
        mesh = folder / 'mesh.obj'
        mesh.write_bytes(b'mtllib mesh.mtl')
        (folder / 'mesh.mtl').write_bytes(b'map_Kd texture.png')
        texture = folder / 'texture.png'
        texture.write_bytes(b'image')
        run.verified(1, target, 'obj', mesh)
        self.assertTrue(self.resume().remaining(1, target)[1]['obj']['success'])
        texture.unlink()
        pending, saved = self.resume().remaining(1, target)
        self.assertFalse(saved['obj']['success'])
        self.assertIn(folder.name, saved['obj']['error'])
        self.assertEqual(pending, [])
        self.assertTrue(mesh.is_file())

    def test_resume_preserves_unrecorded_outputs_and_refuses_directory_redirects(self):
        target = self.targets[0]
        self.start()
        path = Path(target['base_path'] + '.f3d')
        path.parent.mkdir()
        path.write_bytes(b'unknown')
        pending, saved = self.resume().remaining(1, target)
        self.assertEqual(pending, ['step242'])
        self.assertFalse(saved['f3d']['success'])
        self.assertEqual(path.read_bytes(), b'unknown')
        outside = path.parent.rename(self.root / 'elsewhere')
        path.parent.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'directory'):
            self.resume().remaining(1, target)

    def test_a_replaced_export_link_is_not_reused_even_if_bytes_match(self):
        run = self.start()
        target = self.targets[0]
        path = Path(target['base_path'] + '.AP242.step')
        path.parent.mkdir()
        path.write_bytes(b'content')
        run.verified(1, target, 'step242', path)
        other = path.rename(self.root / 'elsewhere')
        path.symlink_to(other)
        pending, saved = self.resume().remaining(1, target)
        self.assertEqual(pending, ['fusion'])
        self.assertFalse(saved['step242']['success'])

    def test_each_resume_preserves_the_previous_results_report(self):
        self.start()
        for count in (1, 2):
            report = backup.report_results(STAMP, 2, [], cancelled=True, errors=[str(count)])
            path = Path(backup.write_report(self.root, 'results', STAMP, report))
            self.resume().preserve_results()
            self.assertFalse(path.exists())
            saved = self.root / f'backup_previous_{STAMP}_{count}.json'
            self.assertEqual(json.loads(saved.read_text()), report)

    def test_resume_refuses_to_move_unrelated_results(self):
        self.start()
        path = Path(backup.write_report(self.root, 'results', STAMP, {'timestamp': 'different'}))
        with self.assertRaisesRegex(ValueError, 'results'):
            self.resume().preserve_results()
        self.assertTrue(path.is_file())

    def test_a_volume_alias_above_the_run_keeps_the_selected_path(self):
        folder = self.root / 'backups'
        folder.mkdir()
        alias = self.root / 'volume'
        alias.symlink_to(folder, target_is_directory=True)
        run_path = alias / STAMP
        run_path.mkdir()
        backup.write_report(run_path, 'analysis', STAMP, self.analysis)
        run = recovery.RunProgress.start(run_path, STAMP)
        self.assertEqual(Path(run.targets[0]['base_path']).parent, run_path / 'Workshop')
        self.assertEqual(run.remaining(1, run.targets[0]), (['fusion', 'step242'], {}))

    def test_resume_summary_names_the_action_and_the_recorded_formats(self):
        run = self.start()
        self.assertIn('2 files', run.summary())
        self.assertIn('Fusion archive (F3D or F3Z)', run.summary())
        self.assertIn('STEP (AP242)', run.summary())
        self.assertNotIn('AP214', run.summary())
        run.targets.pop()
        self.assertIn('1 file.', run.summary())
        self.assertIn('Back up', run.summary())

    def test_two_unfinished_openings_defer_only_that_occurrence_for_one_pass(self):
        run = self.start()
        first, other = self.targets
        run.record(1, first, 'opening')
        path = Path(first['base_path'] + '.f3d')
        path.parent.mkdir()
        path.write_bytes(b'archived')
        run.verified(1, first, 'f3d', path)
        retry = self.resume()
        self.assertEqual(retry.remaining(1, first)[0], ['step242'])
        retry.record(1, first, 'opening')

        resumed = self.resume()
        self.assertIn('interrupted twice', resumed.summary())
        pending, prior = resumed.remaining(1, first)
        self.assertEqual(pending, [])
        self.assertTrue(prior['f3d']['success'])
        self.assertFalse(prior['step242']['success'])
        self.assertTrue(prior['step242']['deferred'])
        self.assertEqual(backup.export_status(prior), 'partial_success')
        self.assertEqual(resumed.remaining(2, other), (['fusion', 'step242'], {}))
        resumed.finish(1, first, dict(status=backup.export_status(prior), formats=prior))
        self.assertEqual(resumed.deferred_designs, 1)
        self.assertEqual(self.resume().remaining(1, first)[0], [])
        resumed.record(2, other, 'finished', status='success')
        self.assertEqual(self.resume().remaining(1, first)[0], ['step242'])

    def test_deferred_designs_wait_through_another_crash_and_cancellation(self):
        def visit_deferred(run, index):
            target = self.targets[index - 1]
            pending, prior = run.remaining(index, target)
            self.assertEqual(pending, [])
            run.finish(index, target, dict(status=backup.export_status(prior), formats=prior))

        first, second = self.targets
        run = self.start()
        run.record(1, first, 'opening')
        self.resume().record(1, first, 'opening')
        run = self.resume()
        visit_deferred(run, 1)
        run.finish(2, second, dict(status='cancelled', formats={}))
        for _ in range(2):
            run = self.resume()
            visit_deferred(run, 1)
            self.assertEqual(run.remaining(2, second)[0], ['fusion', 'step242'])
            run.record(2, second, 'opening')
        run = self.resume()
        self.assertIn('Pin', run.summary())
        visit_deferred(run, 1)
        visit_deferred(run, 2)
        self.assertEqual(run.deferred_designs, 2)
        resumed = self.resume()
        for index, target in enumerate(self.targets, 1):
            self.assertEqual(resumed.remaining(index, target), (['fusion', 'step242'], {}))

    def test_interruption_before_and_after_file_publication(self):
        target = self.targets[0]
        path = Path(target['base_path'] + '.AP242.step')
        stage = path.parent / '.fusion-export-test'
        stage.mkdir(parents=True)
        source = stage / path.name
        source.write_bytes(b'verified STEP')
        run = self.start()
        run.verified(1, target, 'step242', source)
        resumed = self.resume()
        self.assertEqual(resumed.remaining(1, target), (['fusion', 'step242'], {}))
        self.assertIn(str(stage.relative_to(self.root)), resumed.staging_folders)
        self.assertEqual(source.read_bytes(), b'verified STEP')

        backup_paths.publish_export(source, path)
        pending, outcomes = self.resume().remaining(1, target)
        self.assertEqual(pending, ['fusion'])
        self.assertTrue(outcomes['step242']['reused'])

    def test_regular_publication_requires_a_durable_checkpoint(self):
        run = self.start()
        target = run.targets[0]
        path = Path(target['base_path'] + '.AP242.step')
        path.parent.mkdir()

        def checkpoint(name, source):
            self.assertFalse(path.exists())
            run.verified(1, target, name, source)

        with backup_paths.stage_export(path) as folder:
            self.assertTrue(Path(folder).name.startswith('.fusion-export-'))
            source = Path(folder) / path.name
            source.write_bytes(b'checked STEP')
            original = self.log.rename(self.root / 'moved')
            with self.assertRaises(recovery.CheckpointError):
                backup_paths.publish_export(source, path, name='step242', verified=checkpoint)
            self.assertFalse(path.exists())
            original.rename(self.log)
            backup_paths.publish_export(source, path, name='step242', verified=checkpoint)
        self.assertFalse(Path(folder).exists())
        self.assertTrue(self.resume().remaining(1, target)[1]['step242']['reused'])

    def test_inventor_download_keeps_its_published_name_in_the_checkpoint(self):
        self.analysis['selected_formats'] = ['ipt']
        self.analysis['projects'][0]['folders'][0]['files'][0]['name'] = 'Pin.1'
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        run = self.start()
        for index, (extension, ending) in enumerate([('.ZIP', '.inventor.zip'), ('.ipt', '.ipt')], 1):
            target = run.targets[index - 1]
            output = Path(target['base_path'] + ending)
            output.parent.mkdir(exist_ok=True)
            download = self.root / ('download' + extension)
            download.write_bytes(b'Inventor data')
            with backup_paths.stage_export(output) as folder:
                source, destination = cloud_export.stage_download(download, folder, target['base_path'], 'ipt')
                self.assertEqual(destination, output)
                self.assertEqual(source, Path(folder) / output.name)
                self.assertEqual(source.read_bytes(), download.read_bytes())
                backup_paths.publish_export(source, destination, name='ipt',
                                            verified=lambda name, path: run.verified(index, target, name, path))
            pending, saved = self.resume().remaining(index, target)
            self.assertEqual(pending, [])
            self.assertTrue(saved['ipt']['reused'])

    def test_mesh_checkpoint_is_taken_after_validation_and_before_publication(self):
        self.analysis['selected_formats'] = ['obj']
        backup.write_report(self.root, 'analysis', STAMP, self.analysis)
        target = self.targets[0]
        destination = Path(target['base_path'] + '_OBJ')
        stage = destination.parent / '.fusion-export-test'
        stage.mkdir(parents=True)
        mesh = stage / 'mesh.obj'
        mesh.write_bytes(b'mtllib mesh.mtl')
        run = self.start()

        def checkpoint(name, path):
            self.assertFalse(destination.exists())
            run.verified(1, target, name, path)

        with self.assertRaisesRegex(OSError, 'material'):
            backup_paths.publish_obj(stage, destination, checkpoint)
        self.assertEqual(len(self.log.read_bytes().splitlines()), 1)
        (stage / 'mesh.mtl').write_bytes(b'newmtl surface')
        backup_paths.publish_obj(stage, destination, checkpoint)
        (destination / '.DS_Store').write_bytes(b'finder')
        pending, saved = self.resume().remaining(1, target)
        self.assertEqual(pending, [])
        self.assertTrue(saved['obj']['reused'])
