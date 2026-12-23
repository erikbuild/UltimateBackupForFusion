# ABOUTME: Checks recovery paths and format coverage in a dated backup index.
# ABOUTME: Exercises fresh exports and resumed runs using real inventories and files.
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from UltimateBackupForFusion import backup, backup_index, backup_paths, recovery


STAMP = '20261222_123456'
PART = dict(name='Pin', id='pin', version_id='pin-v2', version_number=2, extension='f3d')


class BackupIndex(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / 'backups'
        self.directory = self.root / STAMP
        self.directory.mkdir(parents=True)
        self.index = self.directory / f'backup_index_{STAMP}.json'

    def start(self, formats, files=(PART,), **settings):
        folder = dict(name='Shaft', files=files, subfolders=[])
        project = dict(name='Mill', ancestors=['Motor', 'Shaft'], folders=[folder])
        analysis = dict(timestamp=STAMP, projects=[project], scope='folder', hub_id='team',
                        selected_formats=formats, total_files=len(files), cancelled=False,
                        errors=[], **settings)
        backup.write_report(self.directory, 'analysis', STAMP, analysis)
        return recovery.RunProgress.start(self.directory, STAMP)

    def test_full_backup_records_mesh_companions_and_counts_one_choice(self):
        run = self.start(['obj'])
        target = run.targets[0]
        folder = Path(target['base_path'] + '_OBJ')
        folder.parent.mkdir(parents=True)
        with backup_paths.stage_export(folder) as staging:
            mesh = Path(staging) / 'mesh.obj'
            mesh.write_bytes(b'mtllib mesh.mtl')
            (mesh.parent / 'mesh.mtl').write_bytes(b'map_Kd texture.png')
            (mesh.parent / 'texture.png').write_bytes(b'image')
            backup_paths.publish_obj(mesh.parent, folder, lambda name, path: run.verified(1, target, name, path))
        output = folder / 'mesh.obj'
        formats = {'obj': dict(success=True, path=str(output), bytes=output.stat().st_size)}
        results = backup.report_results(STAMP, 1, [dict(status='success', formats=formats)])
        original = json.dumps(results['exports'])

        backup_index.write(run, results)

        self.assertEqual(results.get('index'), self.index.name)
        self.assertEqual(json.dumps(results['exports']), original)
        index = json.loads(self.index.read_bytes())
        self.assertFalse(index['changed_only'])
        self.assertEqual(index['hub_id'], 'team')
        self.assertEqual(index['scope'], 'folder')
        self.assertEqual(index['selected_formats'], ['obj'])
        self.assertEqual(index['status'], 'complete')
        for report in (index, results):
            self.assertEqual(report['total_written'], 1)
            self.assertEqual(report['total_reused'], 0)
            self.assertEqual(report['total_outstanding'], 0)
            self.assertEqual(report['required_folders'], [])
        part, = index['exports']
        for key, value in dict(PART, project='Mill', folder='Motor/Shaft').items():
            self.assertEqual(part[key], value)
        obj = part['formats']['obj']
        self.assertEqual(obj['status'], 'written')
        self.assertEqual(obj['path'], f'{STAMP}/Mill/Motor/Shaft/Pin_{STAMP}_OBJ/mesh.obj')
        self.assertEqual(obj['files'], {file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                                        for file in folder.iterdir()})
        self.assertNotIn(str(self.root), self.index.read_text())

    def test_reused_member_and_step_follow_their_sources_when_backups_move(self):
        drawing = dict(PART, name='Plan', id='plan', version_id='plan-v2', extension='f2d')
        run = self.start(['fusion', 'step242', 'step'], [PART, drawing], changed_only=True)
        assembly = self.root / '20261221_123456' / 'Parent.f3z'
        assembly.parent.mkdir()
        with ZipFile(assembly, 'w') as archive:
            archive.writestr('Pin.f3d', b'pin archive')
        step = self.root / '20261220_123456' / 'Other' / 'Bolt.AP242.step'
        step.parent.mkdir(parents=True)
        step.write_bytes(b'wireframe')
        ap214 = step.with_name('Bolt.AP214.step')
        ap214.write_bytes(b'AP214')

        def reused(path, **details):
            files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()}
            return dict(success=True, reused=True, path=str(path), bytes=path.stat().st_size, files=files, **details)

        formats = dict(f3z=reused(assembly, member='Pin.f3d'), step242=reused(step, note='Wireframe'),
                       step=reused(ap214))
        skipped = backup.skipped_file(drawing['extension'])
        results = backup.report_results(STAMP, 2, [dict(status='success', formats=formats), skipped])
        backup_index.write(run, results)

        moved = self.root.rename(self.root.with_name('moved'))
        index = json.loads((moved / STAMP / self.index.name).read_bytes())
        self.assertTrue(index['changed_only'])
        self.assertEqual(index['exports'][1]['status'], 'skipped')
        self.assertEqual(index['exports'][1]['reason'], skipped['reason'])
        for report in (index, results):
            self.assertEqual(report['status'], 'complete')
            self.assertEqual(report['required_folders'], ['20261220_123456', '20261221_123456'])
            self.assertEqual(report['total_reused'], 3)
            self.assertEqual(report['total_written'], 0)
            self.assertEqual(report['total_outstanding'], 0)
        choices = index['exports'][0]['formats']
        native = choices['fusion']
        self.assertEqual(native['format'], 'f3z')
        self.assertEqual(native['status'], 'reused')
        with ZipFile(moved / native['path']) as archive:
            self.assertEqual(archive.read(native['member']), b'pin archive')
        self.assertEqual(choices['step242']['note'], 'Wireframe')
        self.assertEqual((moved / choices['step242']['path']).read_bytes(), b'wireframe')
        self.assertEqual((moved / choices['step']['path']).read_bytes(), b'AP214')
        for choice in choices.values():
            path = moved / choice['path']
            self.assertEqual(choice['files'], {path.name: hashlib.sha256(path.read_bytes()).hexdigest()})

    def test_cancelled_resume_shows_conflicts_deferrals_and_unvisited_items(self):
        drawing = dict(PART, name='Plan', id='plan', version_id='plan-v2', extension='f2d')
        files = [PART, drawing, dict(PART, id='arm', version_id='arm-v2'), PART]
        run = self.start(['fusion', 'step242', 'ipt'], files)
        target = run.targets[0]
        path = Path(target['base_path'] + '.inventor.zip')
        path.parent.mkdir(parents=True)
        path.write_bytes(b'Inventor package')
        run.verified(1, target, 'ipt', path)
        Path(target['base_path'] + '.f3d').write_bytes(b'unrelated file')
        run.record(1, target, 'opening')
        run.record(1, target, 'opening')
        run = recovery.RunProgress.resume(self.directory, 'team')
        pending, saved = run.remaining(1, target)
        self.assertEqual(pending, [])
        stopped = backup.unfinished_exports(['f3z', 'step242', 'ipt'], {}, InterruptedError('Stopped'))
        exports = [
            dict(status=backup.export_status(saved), formats=saved),
            dict(status='skipped', formats={}, reason='Only designs'),
            dict(status=backup.export_status(stopped), formats=stopped)
        ]
        results = backup.report_results(STAMP, 4, exports, cancelled=True, scan_errors=['Unreadable folder'])

        backup_index.write(run, results)

        index = json.loads(self.index.read_bytes())
        self.assertEqual(index['status'], 'cancelled')
        self.assertEqual(index['errors'], ['Unreadable folder'])
        self.assertEqual(index['total_files'], 4)
        self.assertEqual(results['required_folders'], [])
        self.assertEqual(results['total_written'], 0)
        self.assertEqual(results['total_reused'], 1)
        self.assertEqual(results['total_outstanding'], 8)
        partial, excluded, cancelled, untouched = index['exports']
        self.assertEqual(partial['formats']['ipt']['status'], 'reused')
        self.assertTrue(partial['formats']['ipt']['path'].endswith('.inventor.zip'))
        self.assertEqual(partial['formats']['step242']['status'], 'deferred')
        self.assertEqual(partial['formats']['fusion']['status'], 'failed')
        self.assertIn('error', partial['formats']['fusion'])
        self.assertNotIn('path', partial['formats']['fusion'])
        self.assertEqual(excluded['status'], 'skipped')
        self.assertEqual(excluded['reason'], 'Only designs')
        self.assertEqual(excluded['formats'], {})
        self.assertEqual(cancelled['formats']['fusion']['status'], 'cancelled')
        self.assertEqual(cancelled['formats']['fusion']['reason'], 'Stopped')
        self.assertEqual(untouched['status'], 'unprocessed')
        self.assertEqual(set(untouched['formats']), {'fusion', 'step242', 'ipt'})
        for entry in untouched['formats'].values():
            self.assertEqual(entry['status'], 'unprocessed')

    def test_cancelling_final_verification_keeps_checked_paths_and_resumable_files(self):
        run = self.start(['fusion'], files=[PART, dict(PART, id='bolt', version_id='bolt-v2')])
        exports = []
        for index, target in enumerate(run.targets, 1):
            path = Path(target['base_path'] + '.f3d')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(target['id'].encode())
            run.verified(index, target, 'f3d', path)
            _, outputs = run.remaining(index, target)
            exports.append(dict(status='success', formats=outputs))
        results = backup.report_results(STAMP, 2, exports)

        backup_index.write(run, results, lambda current, total: current < total)

        self.assertEqual(results['status'], 'cancelled')
        self.assertEqual(results['total_reused'], 1)
        self.assertEqual(results['total_outstanding'], 1)
        self.assertEqual(results['total_unprocessed'], 1)
        checked, pending = json.loads(self.index.read_bytes())['exports']
        self.assertEqual(checked['formats']['fusion']['status'], 'reused')
        self.assertEqual(pending['formats']['fusion']['status'], 'cancelled')
        self.assertNotIn('path', pending['formats']['fusion'])
        resumed = recovery.RunProgress.resume(self.directory, 'team')
        self.assertEqual(resumed.remaining(2, resumed.targets[1])[0], [])

    def test_an_edit_after_matching_disqualifies_the_export_and_any_damaged_mesh(self):
        run = self.start(['fusion', 'obj'])
        target = run.targets[0]
        folder = Path(target['base_path'] + '_OBJ')
        folder.mkdir(parents=True)
        mesh = folder / 'mesh.obj'
        mesh.write_bytes(b'mtllib mesh.mtl')
        material = folder / 'mesh.mtl'
        material.write_bytes(b'newmtl surface')
        archive = Path(target['base_path'] + '.f3d')
        archive.write_bytes(b'part')
        run.verified(1, target, 'obj', mesh)
        run.verified(1, target, 'f3d', archive)
        _, outputs = run.remaining(1, target)
        results = backup.report_results(STAMP, 1, [dict(status='success', formats=outputs)])
        material.write_bytes(b'newmtl changed')
        archive.write_bytes(b'edit')

        backup_index.write(run, results)

        self.assertEqual(results['total_outstanding'], 2)
        self.assertEqual(results['total_reused'], 0)
        self.assertEqual(results['status'], 'incomplete')

    def test_resume_preserves_a_matching_index_and_refuses_unrelated_data(self):
        run = self.start(['fusion'])
        results = backup.report_results(STAMP, 1, [], cancelled=True)
        backup_index.write(run, results)
        previous = self.index.read_bytes()
        run.preserve_results()
        self.assertEqual((self.directory / f'backup_previous_index_{STAMP}_1.json').read_bytes(), previous)
        self.index.write_bytes(b'unrelated data')
        with self.assertRaisesRegex(ValueError, 'index'):
            run.preserve_results()
        with self.assertRaises(FileExistsError):
            backup_index.write(run, results)
        self.assertEqual(self.index.read_bytes(), b'unrelated data')

    def test_refusing_a_foreign_index_leaves_both_reports_in_place(self):
        run = self.start(['fusion'])
        foreign = dict(timestamp=STAMP, hub_id='other', selected_formats=['fusion'])
        self.index.write_text(json.dumps(foreign))
        results = Path(backup.write_report(self.directory, 'results', STAMP, dict(timestamp=STAMP)))
        with self.assertRaisesRegex(ValueError, 'index'):
            run.preserve_results()
        self.assertEqual(json.loads(self.index.read_bytes()), foreign)
        self.assertEqual(json.loads(results.read_bytes()), dict(timestamp=STAMP))
        self.assertEqual(list(self.directory.glob('backup_previous*')), [])

    def test_disappearing_companion_downgrades_success_before_publication(self):
        run = self.start(['fusion', 'obj'])
        target = run.targets[0]
        folder = Path(target['base_path'] + '_OBJ')
        folder.mkdir(parents=True)
        mesh = folder / 'mesh.obj'
        mesh.write_bytes(b'mtllib mesh.mtl')
        material = folder / 'mesh.mtl'
        material.write_bytes(b'newmtl surface')
        archive = Path(target['base_path'] + '.f3d')
        archive.write_bytes(b'part')
        run.verified(1, target, 'obj', mesh)
        run.verified(1, target, 'f3d', archive)
        pending, outputs = run.remaining(1, target)
        self.assertEqual(pending, [])
        results = backup.report_results(STAMP, 1, [dict(status='success', formats=outputs)])
        material.unlink()

        backup_index.write(run, results)

        index = json.loads(self.index.read_bytes())
        for report in (results, index):
            self.assertEqual(report['status'], 'incomplete')
            self.assertEqual(report['total_reused'], 1)
            self.assertEqual(report['total_outstanding'], 1)
            self.assertEqual(report['exports'][0]['status'], 'partial_success')
            self.assertIn('resume', report['errors'][0].lower())
        self.assertEqual(results['total_successful'], 0)
        self.assertEqual(results['total_partial'], 1)
        self.assertFalse(outputs['obj']['success'])
        self.assertNotIn('path', index['exports'][0]['formats']['obj'])

    def test_replaced_source_directory_keeps_scan_and_close_errors_visible(self):
        run = self.start(['fusion'], changed_only=True)
        earlier = self.root / '20261220_123456'
        earlier.mkdir()
        path = earlier / 'Part.f3d'
        path.write_bytes(b'part')
        files = {path.name: hashlib.sha256(b'part').hexdigest()}
        output = dict(success=True, reused=True, path=str(path), bytes=4, files=files)
        exports = [dict(status='success', formats={'f3d': output}, close_error='Still open')]
        results = backup.report_results(STAMP, 1, exports, errors=['Paused'], scan_errors=['Unreadable'])
        results['conflicts'] = 1
        outside = earlier.rename(self.root.parent / 'elsewhere')
        earlier.symlink_to(outside, target_is_directory=True)

        backup_index.write(run, results)

        self.assertEqual(results['required_folders'], [])
        self.assertEqual(results['total_failed'], 1)
        self.assertEqual(results['total_close_errors'], 1)
        self.assertEqual(results['conflicts'], 1)
        self.assertEqual(results['total_scan_errors'], 1)
        self.assertEqual(results['errors'][-1], 'Unreadable')
        self.assertIn('Paused', results['errors'])
        self.assertEqual(json.loads(self.index.read_bytes())['exports'][0]['close_error'], 'Still open')
