# ABOUTME: Exercises changed-only selection against inventories and published backup files.
# ABOUTME: Checks that exact identities, intact companions and current-run conflicts govern reuse.
import hashlib
from itertools import count
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import backup, backup_index, baseline, recovery


PIN = dict(name='Pin', id='part', version_id='part-v2', version_number=2, extension='f3d')
DEFAULTS = ['fusion', 'step242']


class BackupHistory(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / 'backups'
        self.root.mkdir()
        self.sequence = count(1)

    def start(self, formats=DEFAULTS, *, files=(PIN,), folders=(), hub='team', changed=True):
        stamp = f'20261222_{next(self.sequence):06}'
        directory = self.root / stamp
        directory.mkdir()
        folder = dict(name='Root', files=files, subfolders=[])
        project = dict(name='Workshop', folders=[folder], ancestors=folders)
        analysis = dict(timestamp=stamp, projects=[project], hub_id=hub, total_files=len(files),
                        selected_formats=formats, scope='folder' if folders else 'all_projects',
                        cancelled=False, errors=[])
        if changed is not None:
            analysis['changed_only'] = changed
        backup.write_report(directory, 'analysis', stamp, analysis)
        return recovery.RunProgress.start(directory, stamp)

    def publish(self, run, name, suffix, index=1):
        target = run.targets[index - 1]
        path = Path(target['base_path'] + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'published')
        if name == 'obj':
            (path.parent / 'mesh.mtl').write_bytes(b'map_Kd surface.png')
            (path.parent / 'surface.png').write_bytes(b'pixels')
        run.verified(index, target, name, path)
        return path

    def test_move_and_rename_reuse_exact_version_from_interrupted_run(self):
        source = self.start(changed=None)
        source.record(1, source.targets[0], 'opening')
        archive = self.publish(source, 'f3d', '.f3d')
        step = self.publish(source, 'step242', '.AP242.step')
        before = source.path.read_bytes()
        current = self.start(files=[dict(PIN, name='Post')], folders=['Parts'])

        pending, saved = current.remaining(1, current.targets[0])

        self.assertEqual(pending, [])
        self.assertEqual(saved['f3d'], dict(success=True, path=str(archive), bytes=9, reused=True,
                                            files={archive.name: hashlib.sha256(b'published').hexdigest()}))
        self.assertEqual(saved['step242']['path'], str(step))
        self.assertEqual(source.path.read_bytes(), before)
        self.assertEqual(current.exports, {})

    def test_changed_bytes_with_same_length_require_only_that_protocol_on_resume(self):
        source = self.start()
        self.publish(source, 'f3d', '.f3d')
        step = self.publish(source, 'step242', '.AP242.step')
        current = self.start()
        original, _ = current.remaining(1, current.targets[0])
        step.write_bytes(b'different')

        resumed = recovery.RunProgress.resume(current.directory, 'team')
        pending, saved = resumed.remaining(1, resumed.targets[0])

        self.assertEqual(pending, ['step242'])
        self.assertEqual(original, [])
        self.assertEqual(set(saved), {'f3d'})
        self.assertIn('Backup only if changed', resumed.summary())
        self.assertIn('earlier backup folders', resumed.summary())

    def test_only_exact_identity_matches_even_with_colliding_names(self):
        files = [dict(PIN, id='other'), dict(PIN, version_id='part-v3'), PIN]
        source = self.start(files=files)
        archive = self.publish(source, 'f3d', '.f3d', index=3)
        current = self.start(files=files)

        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))
        self.assertEqual(current.remaining(2, current.targets[1]), (DEFAULTS, {}))
        pending, saved = current.remaining(3, current.targets[2])
        self.assertEqual(pending, ['step242'])
        self.assertEqual(saved['f3d']['path'], str(archive))
        self.assertIn('Pin (3)_', archive.name)

    def test_all_selections_match_their_concrete_exports(self):
        outputs = dict(f3z='.f3z', step242='.AP242.step', step='.AP214.step', ipt='.inventor.zip',
                       iges='.igs', obj='_OBJ/mesh.obj')
        for name in ('3mf', 'dwg', 'dxf', 'fbx', 'sat', 'skp', 'smt', 'stl', 'usdz'):
            outputs[name] = '.' + name
        formats = ['fusion' if name == 'f3z' else name for name in outputs]
        source = self.start(formats)
        paths = {name: self.publish(source, name, suffix) for name, suffix in outputs.items()}
        current = self.start(formats)

        pending, saved = current.remaining(1, current.targets[0])

        self.assertEqual(pending, [])
        self.assertEqual({name: item['path'] for name, item in saved.items()},
                         {name: str(path) for name, path in paths.items()})
        self.assertEqual(set(saved['obj']['files']), {'mesh.obj', 'mesh.mtl', 'surface.png'})

    def test_newest_matching_copy_per_format_survives_narrower_scopes_and_damage(self):
        broad = self.start(['step', 'ipt'])
        part = self.publish(broad, 'ipt', '.ipt')
        first = self.publish(broad, 'step', '.AP214.step')
        narrow = self.start(['step'], folders=['Parts'])
        second = self.publish(narrow, 'step', '.AP214.step')
        narrow.directory.rename(self.root / '0000 saved')
        current = self.start(['step242', 'ipt', 'step'])

        pending, saved = current.remaining(1, current.targets[0])
        self.assertEqual(pending, ['step242'])
        self.assertEqual(saved['ipt']['path'], str(part))
        latest = self.root / '0000 saved' / second.relative_to(narrow.directory)
        self.assertEqual(saved['step']['path'], str(latest))

        latest.unlink()
        self.assertEqual(current.remaining(1, current.targets[0])[1]['step']['path'], str(first))

    def test_wrong_hub_results_only_and_mismatched_inventory_are_ignored(self):
        self.publish(self.start(hub='other'), 'f3d', '.f3d')
        results = self.start()
        self.publish(results, 'f3d', '.f3d')
        results.path.unlink()
        backup.write_report(results.directory, 'results', results.analysis['timestamp'], {'status': 'complete'})
        mismatch = self.start()
        self.publish(mismatch, 'step242', '.AP242.step')
        backup.write_report(mismatch.directory, 'analysis', mismatch.analysis['timestamp'],
                            dict(mismatch.analysis, scope='folder'))
        current = self.start()

        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))
        self.assertFalse(current.history)

    def test_malformed_identity_cannot_interrupt_other_matches(self):
        invalid = self.start(files=[dict(PIN, id=['part'])])
        self.publish(invalid, 'f3d', '.f3d')
        source = self.start()
        self.publish(source, 'step242', '.AP242.step')
        current = self.start()

        pending, saved = current.remaining(1, current.targets[0])

        self.assertEqual(pending, ['fusion'])
        self.assertEqual(set(saved), {'step242'})

    def test_empty_output_is_never_a_usable_copy(self):
        source = self.start()
        target = source.targets[0]
        path = Path(target['base_path'] + '.f3d')
        path.parent.mkdir()
        path.touch()
        source.record(1, target, 'verified', format='f3d', files={path.name: hashlib.sha256(b'').hexdigest()})
        current = self.start()

        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))

    def test_imported_copies_supply_only_formats_missing_from_verified_runs(self):
        folder = self.root / 'First'
        folder.mkdir()
        native = folder / 'Pin.f3d'
        step = folder / 'Pin.AP242.step'
        native.write_bytes(b'archive')
        step.write_bytes(b'wireframe')
        design = dict(id='part', version_id='part-v2',
                      fusion=dict(path='First/Pin.f3d', sha256=hashlib.sha256(b'archive').hexdigest()),
                      step242=dict(path='First/Pin.AP242.step', sha256=hashlib.sha256(b'wireframe').hexdigest(),
                                   note='wireframe'))
        snapshot = dict(version=1, hub_id='team', designs=[design])
        (self.root / 'backup_baseline.json').write_bytes(baseline.encode(snapshot))

        source = self.start()
        pending, saved = source.remaining(1, source.targets[0])
        self.assertEqual(pending, [])
        self.assertEqual(saved['f3d']['path'], str(native))
        direct = self.publish(source, 'f3d', '.f3d')
        current = self.start()
        pending, saved = current.remaining(1, current.targets[0])
        self.assertEqual(pending, [])
        self.assertEqual(saved['f3d']['path'], str(direct))
        self.assertEqual(saved['step242']['note'], 'wireframe')
        direct.unlink()
        self.assertEqual(current.remaining(1, current.targets[0])[1]['f3d']['path'], str(native))

    def test_corrupt_baseline_requires_confirmation_even_with_another_run(self):
        sibling = self.start()
        self.publish(sibling, 'f3d', '.f3d')
        snapshot = baseline.encode(dict(version=1, hub_id='team', designs=[]))
        (self.root / baseline.FILENAME).write_bytes(snapshot.replace(b'team', b'team2'))
        run = self.start()
        pending, saved = run.remaining(1, run.targets[0])
        self.assertEqual(pending, ['step242'])
        self.assertTrue(saved['f3d']['reused'])
        self.assertIn(baseline.FILENAME, run.export_prompt(pending))
        self.assertFalse(run.export_prompt([]))

        results = backup.report_results(run.analysis['timestamp'], 1, [], cancelled=True)
        backup_index.write(run, results)
        index = json.loads((run.directory / results['index']).read_bytes())
        for report in (results, index):
            self.assertIn(baseline.FILENAME, report['history_error'])
        self.assertIn(baseline.FILENAME, backup.format_summary(results))

    def test_selected_directory_alias_keeps_baseline_and_sibling_paths_together(self):
        source = self.start()
        step = self.publish(source, 'step242', '.AP242.step')
        native = source.directory / 'Pin.f3d'
        native.write_bytes(b'archive')
        def copy(path):
            return dict(path=path.relative_to(self.root).as_posix(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        design = dict(id=PIN['id'], version_id=PIN['version_id'], fusion=copy(native), step242=copy(step))
        (self.root / baseline.FILENAME).write_bytes(baseline.encode(dict(version=1, hub_id='team', designs=[design])))
        alias = self.root.parent / 'volume'
        try:
            alias.symlink_to(self.root, target_is_directory=True)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Creating links needs extra privileges.')
            raise
        self.root = alias
        run = self.start()
        pending, saved = run.remaining(1, run.targets[0])
        self.assertEqual(pending, [])
        self.assertFalse(run.history_error)
        results = backup.report_results(run.analysis['timestamp'], 1, [dict(status='success', formats=saved)])
        backup_index.write(run, results)
        self.assertEqual(results['required_folders'], [source.directory.name])
        self.assertEqual(results['total_reused'], 2)

    def test_resume_checks_current_files_before_offering_a_full_export(self):
        first = self.start()
        self.assertIn('No backup history', first.export_prompt(DEFAULTS))
        self.publish(first, 'f3d', '.f3d')
        step = self.publish(first, 'step242', '.AP242.step')
        run = recovery.RunProgress.resume(first.directory, 'team')
        pending, copies = run.remaining(1, run.targets[0])
        self.assertEqual(pending, [])
        self.assertFalse(run.export_prompt(pending))
        results = backup.report_results(run.analysis['timestamp'], 1, [dict(status='success', formats=copies)])
        backup_index.write(run, results)
        self.assertEqual(results['status'], 'complete')
        self.assertEqual(results['total_reused'], 2)
        self.assertFalse(results.get('history_error'))
        step.unlink()
        pending, _ = run.remaining(1, run.targets[0])
        self.assertEqual(pending, ['step242'])
        self.assertFalse(run.export_prompt(pending))

    def test_full_backup_never_reuses_sibling_exports(self):
        self.publish(self.start(), 'f3d', '.f3d')
        for mode in (None, False):
            with self.subTest(mode=mode):
                current = self.start(changed=mode)
                self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))
                self.assertIsNone(current.history)
                self.assertFalse(current.export_prompt(DEFAULTS))
                self.assertNotIn('Backup only if changed', current.summary())

    def test_source_needs_publication_and_intact_mesh_companions(self):
        source = self.start(['obj', 'fusion'])
        mesh = self.publish(source, 'obj', '_OBJ/mesh.obj')
        staging = source.directory / '.fusion-export-test'
        staging.mkdir()
        archive = staging / (Path(source.targets[0]['base_path']).name + '.f3z')
        archive.write_bytes(b'staged')
        source.verified(1, source.targets[0], 'f3z', archive)
        current = self.start(['obj', 'fusion'])
        self.assertEqual(current.remaining(1, current.targets[0])[0], ['fusion'])

        (mesh.parent / 'surface.png').write_bytes(b'edited')
        self.assertEqual(current.remaining(1, current.targets[0]), (['obj', 'fusion'], {}))
        self.assertEqual(archive.read_bytes(), b'staged')

    def test_file_and_directory_links_cannot_supply_matching_bytes(self):
        source = self.start()
        archive = self.publish(source, 'f3d', '.f3d')
        step = self.publish(source, 'step242', '.AP242.step')
        current = self.start()
        self.assertEqual(current.remaining(1, current.targets[0])[0], [])

        other = step.rename(self.root.parent / 'other')
        step.symlink_to(other)
        self.assertEqual(current.remaining(1, current.targets[0])[0], ['step242'])
        moved = archive.parent.rename(self.root.parent / 'folder')
        archive.parent.symlink_to(moved, target_is_directory=True)
        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))
        archive.parent.unlink()
        moved.rename(archive.parent)
        directory = source.directory.rename(self.root.parent / 'away')
        source.directory.symlink_to(directory, target_is_directory=True)
        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))

    @unittest.skipIf(os.name == 'nt', 'Backslashes cannot be part of a directory name on Windows.')
    def test_sibling_name_cannot_turn_into_a_parent_path_on_windows(self):
        source = self.start()
        self.publish(source, 'f3d', '.f3d')
        source.directory.rename(self.root / r'..\outside')
        current = self.start()
        self.assertEqual(current.remaining(1, current.targets[0]), (DEFAULTS, {}))

    def test_current_exports_conflicts_and_deferrals_take_priority(self):
        source = self.start()
        self.publish(source, 'f3d', '.f3d')
        self.publish(source, 'step242', '.AP242.step')
        current = self.start(files=[PIN, PIN])
        first, second = current.targets
        path = self.publish(current, 'f3z', '.f3z')
        conflict = Path(first['base_path'] + '.AP242.step')
        conflict.write_bytes(b'unknown')
        current.record(2, second, 'opening')
        current.record(2, second, 'opening')

        resumed = recovery.RunProgress.resume(current.directory, 'team')
        pending, saved = resumed.remaining(1, first)
        self.assertEqual(pending, [])
        self.assertEqual(saved['f3z']['path'], str(path))
        self.assertFalse(saved['step242']['success'])
        self.assertEqual(conflict.read_bytes(), b'unknown')
        pending, deferred = resumed.remaining(2, second)
        self.assertEqual(pending, [])
        self.assertEqual({name for name, item in deferred.items() if item['deferred']}, set(DEFAULTS))
        self.assertEqual(current.exports, resumed.exports)

    def test_same_run_exports_never_supply_another_occurrence(self):
        current = self.start(files=[PIN, PIN])
        self.publish(current, 'f3d', '.f3d')

        self.assertEqual(current.remaining(2, current.targets[1]), (DEFAULTS, {}))
        self.assertFalse(current.history)
