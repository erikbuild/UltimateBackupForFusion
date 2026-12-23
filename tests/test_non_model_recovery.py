# ABOUTME: Exercises opt-in file categories against Fusion inventories and local checkpoints.
# ABOUTME: Checks format routing, original filenames and exact-version reuse across interruptions.
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import backup, backup_paths, export_formats, recovery


OTHER = ['original', 'drawing', 'pdf', 'electronics', 'library']


class FileSelections(unittest.TestCase):
    def test_dialog_categories_are_opt_in_and_identify_cloud_archives(self):
        choices = export_formats.NON_MODEL_FORMATS
        self.assertEqual(list(choices), OTHER)
        self.assertFalse(any(option.default for option in choices.values()))
        self.assertEqual({name for name, option in choices.items() if option.cloud}, {'drawing', 'electronics'})
        self.assertIn('PDF', choices['drawing'].label)
        self.assertIn('F3Z', choices['drawing'].label)
        self.assertIn('F3Z', choices['electronics'].label)
        self.assertIn('FLBR', choices['library'].label)

    def test_only_formats_for_each_source_are_requested(self):
        routing = {'f3d': ['fusion', 'step242'], 'f2d': ['drawing', 'pdf'], 'fprj': ['electronics'],
                   'flbr': ['library'], 'fsch': [], 'fbrd': [], 'htm': ['original'], 'pdf': ['original']}
        for ext, formats in routing.items():
            with self.subTest(ext=ext):
                self.assertEqual(export_formats.for_file(['fusion', 'step242', *OTHER], ext), formats)
                self.assertEqual(export_formats.for_file([], ext), [])
                self.assertEqual(export_formats.for_file(OTHER, ext), formats if ext != 'f3d' else [])
                self.assertEqual(export_formats.for_file(['fusion'], ext), ['fusion'] if ext == 'f3d' else [])

    def test_resolved_outputs_avoid_ambiguity_with_assembly_archives(self):
        endings = dict(drawing='.drawing.f3z', pdf='.pdf', electronics='.electronics.f3z', library='.flbr')
        for selection, ending in endings.items():
            with self.subTest(selection=selection):
                self.assertEqual(export_formats.output_path('Sheet', selection), Path('Sheet' + ending))
        self.assertEqual(export_formats.output_path('Part.GBR', 'original'), Path('Part.GBR'))


def item(name, extension, identity):
    return dict(name=name, extension=extension, id=identity, version_id=identity + '-v1', version_number=1)


UPLOAD = item('Traces.GBR', 'htm', 'layer')
DRAWING = item('Plan', 'f2d', 'drawing')
PROJECT = item('Circuit', 'fprj', 'project')
LIBRARY = item('Circuit', 'flbr', 'library')


class FileRecovery(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.sequence = count(1)

    def start(self, files, formats=OTHER, changed=False):
        stamp = f'20261223_{next(self.sequence):06}'
        directory = self.root / stamp
        directory.mkdir()
        folder = dict(name='Root', files=files, subfolders=[])
        project = dict(name='Workshop', folders=[folder], ancestors=[])
        analysis = dict(timestamp=stamp, projects=[project], hub_id='team', total_files=len(files),
                        selected_formats=formats, cancelled=False, errors=[], changed_only=changed)
        backup.write_report(directory, 'analysis', stamp, analysis)
        return recovery.RunProgress.start(directory, stamp)

    def publish(self, run, index, name):
        target = run.targets[index - 1]
        path = export_formats.output_path(target['base_path'], name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with backup_paths.stage_export(path) as folder:
            staged = Path(folder) / path.name
            staged.write_bytes(target['version_id'].encode())
            backup_paths.publish_export(staged, path, name=name,
                                        verified=lambda key, file: run.verified(index, target, key, file))
        return path

    def test_resume_only_retries_the_unfinished_drawing_output(self):
        run = self.start([DRAWING, UPLOAD, item('Gear', 'f3d', 'gear')], ['drawing', 'pdf'])
        run.record(1, run.targets[0], 'opening', formats=['drawing', 'pdf'])
        path = self.publish(run, 1, 'pdf')
        resumed = recovery.RunProgress.resume(run.directory, 'team')
        self.assertIn('Drawings', resumed.summary())
        self.assertIn('PDF', resumed.summary())
        pending, saved = resumed.remaining(1, resumed.targets[0])
        self.assertEqual(pending, ['drawing'])
        self.assertEqual(saved['pdf']['path'], str(path))
        self.assertTrue(saved['pdf']['reused'])
        for i in (2, 3):
            self.assertEqual(resumed.remaining(i, resumed.targets[i - 1]), ([], {}))

    def test_saved_output_must_apply_to_its_file_even_in_a_mixed_run(self):
        for source, wrong in [(UPLOAD, 'f3d'), (DRAWING, 'f3z'), (LIBRARY, 'original'),
                              (PROJECT, 'drawing'), (item('Board', 'fbrd', 'brd'), 'electronics')]:
            with self.subTest(extension=source['extension'], wrong=wrong):
                run = self.start([source], ['fusion', *OTHER])
                run.record(1, run.targets[0], 'verified', format=wrong, files={'file': 'hash'})
                with self.assertRaisesRegex(ValueError, 'progress record'):
                    recovery.RunProgress.resume(run.directory, 'team')

    def test_unrelated_openings_cannot_defer_a_drawing(self):
        run = self.start([DRAWING, UPLOAD])
        run.record(1, run.targets[0], 'opening', formats=['original'])
        run.record(1, run.targets[0], 'opening', formats=['original'])
        with self.assertRaisesRegex(ValueError, 'progress record'):
            recovery.RunProgress.resume(run.directory, 'team')

    def test_upload_name_preserves_the_actual_suffix_even_for_duplicate_and_long_names(self):
        files = [UPLOAD, item('Traces.GBR', 'htm', 'other'), item('車' * 120 + '.FCStd', 'htm', 'tool'),
                 item('../outside/evil\\part.Zip', 'bz', 'archive'), item('NUL.txt', 'txt', 'reserved')]
        run = self.start(files, ['original'])
        paths = [self.publish(run, i, 'original') for i in range(1, 6)]
        self.assertEqual([p.name for p in paths[:2]], ['Traces.GBR', 'Traces.GBR'])
        self.assertNotEqual(paths[0].parent, paths[1].parent)
        self.assertEqual(paths[2].suffix, '.FCStd')
        self.assertEqual(paths[3].name, '.._outside_evil_part.Zip')
        self.assertEqual(paths[4].name, '_NUL.txt')
        for path in paths:
            self.assertEqual(path.parent.parent, run.directory / 'Workshop')

    def test_resume_preserves_modified_upload_and_refuses_a_redirected_folder(self):
        run = self.start([UPLOAD], ['original'])
        path = self.publish(run, 1, 'original')
        path.write_bytes(b'changed!')
        resumed = recovery.RunProgress.resume(run.directory, 'team')
        pending, saved = resumed.remaining(1, resumed.targets[0])
        self.assertEqual(pending, [])
        self.assertFalse(saved['original']['success'])
        self.assertIn('Move', saved['original']['error'])
        self.assertEqual(path.read_bytes(), b'changed!')
        elsewhere = path.parent.rename(self.root / 'elsewhere')
        path.parent.symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'directory'):
            resumed.remaining(1, resumed.targets[0])

    def test_changed_only_checks_each_saved_output_even_after_a_drawing_interruption(self):
        files = [UPLOAD, PROJECT, LIBRARY, DRAWING]
        source = self.start(files)
        paths = {}
        for index, name in enumerate(('original', 'electronics', 'library', 'drawing'), 1):
            source.record(index, source.targets[index - 1], 'opening', formats=[name])
            paths[name] = self.publish(source, index, name)
        current = self.start(files, changed=True)
        for i, name in enumerate(paths, 1):
            with self.subTest(selection=name):
                pending, saved = current.remaining(i, current.targets[i - 1])
                self.assertEqual(pending, ['pdf'] if name == 'drawing' else [])
                self.assertEqual(set(saved), {name})
                self.assertTrue(saved[name]['reused'])
                self.assertEqual(saved[name]['path'], str(paths[name]))
        paths['original'].write_bytes(b'changed!')
        paths['electronics'].unlink()
        resumed = recovery.RunProgress.resume(current.directory, 'team')
        self.assertEqual(resumed.remaining(1, resumed.targets[0]), (['original'], {}))
        self.assertEqual(resumed.remaining(2, resumed.targets[1]), (['electronics'], {}))

    def test_source_id_version_and_extension_must_all_match_for_upload_reuse(self):
        source = self.start([UPLOAD])
        original = self.publish(source, 1, 'original')
        files = [dict(UPLOAD, id='different'), dict(UPLOAD, version_id='layer-v2', version_number=2),
                 dict(UPLOAD, extension='bz'), dict(UPLOAD, name='Layer.GBR')]
        current = self.start(files, ['original'], changed=True)
        for i in (1, 2, 3):
            self.assertEqual(current.remaining(i, current.targets[i - 1]), (['original'], {}))
        pending, saved = current.remaining(4, current.targets[3])
        self.assertEqual(pending, [])
        self.assertEqual(saved['original']['path'], str(original))
