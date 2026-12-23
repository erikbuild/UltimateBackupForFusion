# ABOUTME: Exercises mixed backup selections and exact electronics project membership.
# ABOUTME: Checks index coverage, timeouts and intentional exclusions without Fusion.
import json
from pathlib import Path
import tempfile
import unittest

from UltimateBackupForFusion import backup, backup_index, cloud_export, recovery


def target(ext, version):
    return dict(name='Circuit', id=version, extension=ext, version_id=version, version_number=2)


def exported(ext, version, **formats):
    return dict(target(ext, version), formats=formats, status=backup.export_status(formats))


class OtherFiles(unittest.TestCase):
    def test_drawing_includes_pdf_and_keeps_other_choices_independent(self):
        self.assertEqual(backup.selected_formats(['drawing']), ['drawing', 'pdf'])
        self.assertEqual(backup.selected_formats(['original', 'library']), ['original', 'library'])
        self.assertEqual(backup.selected_formats(['fusion', 'electronics']), ['fusion', 'electronics'])
        self.assertEqual(backup.selected_formats([]), [])

    def test_excluding_models_is_intentional_only_for_a_non_model_selection(self):
        skipped = backup.indirect_file('f3d')
        report = backup.report_results('stamp', 2, [skipped, dict(status='success')])
        self.assertEqual(report['status'], 'complete')
        self.assertIn('Files outside selection: 1', backup.result_summary(report))
        self.assertIn('No matching files', backup.result_summary(backup.report_results('s', 1, [skipped])))
        self.assertEqual(backup.report_results('s', 1, [dict(status='skipped', extension='f3d')])['status'],
                         'incomplete')

    def test_non_model_selection_without_matches_names_the_selection(self):
        skipped = backup.indirect_file('f2d', ['original'])
        result = backup.report_results('s', 1, [skipped])
        self.assertIn('No matching files', backup.result_summary(result))

    def test_selected_schematic_has_no_skip_reason_before_or_after_resolution(self):
        item = dict(target('fsch', 's1'), formats={})
        item.update(backup.indirect_file('fsch', ['electronics']))
        self.assertEqual(item['status'], 'pending')
        backup.resolve_electronics([item], False)
        self.assertEqual(item['status'], 'failed')
        self.assertNotIn('reason', item)
        self.assertEqual(backup.indirect_file('fsch', ['library'])['status'], 'skipped')

    def test_cloud_pause_preserves_local_outputs_and_existing_design_commands(self):
        choices = ['drawing', 'pdf', 'electronics', 'library', 'original']
        self.assertEqual(set(backup.deferred_exports(choices)), {'drawing', 'electronics'})
        with tempfile.TemporaryDirectory() as directory:
            lineage = 'urn:adsk.wipprod:dm.lineage:abcdef'
            self.assertEqual(cloud_export.native_command(directory, lineage),
                             f'data.fileExport f3z "{directory}" "{lineage}" /suppressUI /skipEmailNotice')
            with self.assertRaisesRegex(ValueError, 'lineage'):
                cloud_export.native_command(directory, lineage + '" /argument')

    def test_project_members_match_exact_versions_even_with_identical_names(self):
        archive = dict(success=True, path='Circuit.f3z', files={'Circuit.f3z': 'digest'}, bytes=6,
                       members={'a2': 'first.fsch', 'b2': 'second.fsch', 'v2': 'board.fbrd'})
        project = exported('fprj', 'p2', electronics=archive)
        children = [exported('fsch', name) for name in ['a2', 'a1', 'b2', 'v2']]
        board = exported('fbrd', 'v2')
        rows = [*children, project, board]
        backup.resolve_electronics(rows, cancelled=False)
        self.assertEqual([entry['status'] for entry in rows],
                         ['success', 'failed', 'success', 'failed', 'success', 'success'])
        self.assertEqual(children[2]['formats']['electronics']['member'], 'second.fsch')
        self.assertEqual(board['formats']['electronics']['files'], archive['files'])
        self.assertEqual(backup.report_results('s', len(rows), rows)['total_f3z'], 1)
        self.assertEqual(backup.report_results('s', len(rows), rows)['total_embedded'], 3)

    def test_pending_child_is_cancelled_and_a_failed_parent_never_covers_it(self):
        for cancelled, expected in [(True, 'cancelled'), (False, 'failed')]:
            row = exported('fsch', 's1')
            project = exported('fprj', 'p2', electronics=dict(success=False, members={'s1': 'a.fsch'}))
            backup.resolve_electronics([project, row], cancelled)
            self.assertEqual(row['status'], expected)
            self.assertFalse(row['formats']['electronics']['success'])
            if not cancelled:
                self.assertIn('resume', row['formats']['electronics']['error'].lower())

    def test_index_keeps_a_single_archive_and_lists_its_embedded_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            stamp = '20261223_110000'
            files = [target('fsch', 'a2'), target('fprj', 'p2'), target('f2d', 'd2')]
            folder = dict(files=files, subfolders=[])
            analysis = dict(timestamp=stamp, cancelled=False, errors=[], hub_id='hub',
                            projects=[dict(name='Work', ancestors=[], folders=[folder])], total_files=3,
                            selected_formats=['fusion', 'electronics', 'drawing', 'pdf'])
            backup.write_report(directory, 'analysis', stamp, analysis)
            run = recovery.RunProgress.start(directory, stamp)
            path = Path(run.targets[1]['base_path'] + '.electronics.f3z')
            path.parent.mkdir()
            path.write_bytes(b'saved')
            run.verified(2, run.targets[1], 'electronics', path)
            digests = run.exports[2, 'electronics']['files']
            archive = dict(success=True, path=str(path), bytes=5, files=digests, members={'a2': 'a.fsch'})
            rows = [exported('fsch', 'a2'), exported('fprj', 'p2', electronics=archive)]
            backup.resolve_electronics(rows, cancelled=True)
            results = backup.report_results(stamp, 3, rows, cancelled=True)
            backup_index.write(run, results)
            index = json.loads((directory / results['index']).read_bytes())
            self.assertEqual(index['total_written'], 1)
            self.assertEqual(index['total_outstanding'], 2)
            child, parent, drawing = [e['formats'] for e in index['exports']]
            self.assertEqual(child['electronics']['member'], 'a.fsch')
            self.assertEqual(child['electronics']['path'], parent['electronics']['path'])
            self.assertEqual(set(drawing), {'drawing', 'pdf'})
            self.assertEqual(drawing['drawing']['status'], 'unprocessed')
