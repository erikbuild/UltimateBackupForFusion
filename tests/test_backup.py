# ABOUTME: Checks scope validation, nested backup paths and file outcomes.
# ABOUTME: Exercises inventory and cancellation reports on a real filesystem.
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from UltimateBackupForFusion import backup
from UltimateBackupForFusion.backup import export_status, report_results, valid_selection, write_report
from UltimateBackupForFusion.backup_paths import DownloadTimeout, export_targets


def folder(name, *children, files=()):
    return {'name': name, 'subfolders': list(children), 'files': list(files)}


class SelectionTests(unittest.TestCase):
    def test_local_files_and_native_archive_precede_cloud_conversions(self):
        selected = ['fusion', 'step242', 'ipt', 'dwg', 'stl']
        self.assertEqual(backup.design_formats(selected, linked=True), ['step242', 'stl', 'f3z', 'ipt', 'dwg'])
        self.assertEqual(backup.design_formats(selected, linked=False), ['step242', 'stl', 'f3d', 'ipt', 'dwg'])

    def test_a_download_timeout_keeps_later_local_exports_in_the_run(self):
        for name in ('f3z', 'dwg'):
            with self.subTest(name=name):
                failed = backup.format_failure(name, DownloadTimeout('No download.'))
                self.assertTrue(failed['timed_out'])
                self.assertNotIn('timed_out', backup.format_failure(name, TimeoutError('Disk timeout.')))
                for linked in (True, False):
                    ordered = backup.design_formats(['fusion', 'step242', 'dwg', 'skp'], linked)
                    deferred = backup.deferred_exports(ordered)
                    self.assertEqual([item for item in ordered if item not in deferred],
                                     ['step242'] if linked else ['step242', 'f3d'])
                    self.assertEqual(set(deferred), {'dwg', 'skp', 'f3z'} if linked else {'dwg', 'skp'})
                    self.assertIn('Job Status', deferred['dwg']['error'])
                    self.assertNotIn('timed_out', deferred['dwg'])
                    self.assertEqual(export_status({**deferred, 'step242': {'success': True}}), 'partial_success')

    def test_native_archive_follows_references_without_changing_exchange_formats(self):
        formats = ['fusion', 'step', 'stl']
        self.assertEqual(backup.design_formats(formats, linked=True), ['step', 'stl', 'f3z'])
        self.assertEqual(backup.design_formats(formats, linked=False), ['step', 'stl', 'f3d'])
        self.assertEqual(backup.design_formats(['step'], linked=True), ['step'])
        self.assertEqual(backup.design_formats(['fusion'], linked=True), ['f3z'])
        self.assertEqual(formats, ['fusion', 'step', 'stl'])

    def test_retry_rejects_a_late_event_and_runs_only_once(self):
        request = backup.PendingBackup()
        first = request.queue({'scope': 'all_projects'})
        self.assertTrue(request.clear())
        self.assertFalse(request.clear())
        selection = {'scope': 'folder'}
        second = request.queue(selection)
        self.assertIsNone(request.take(first))
        self.assertEqual(request.take(second), selection)
        self.assertIsNone(request.take(second))

    def test_incomplete_dropdown_cannot_redirect_the_selection(self):
        ids = ['missing', 'selected']
        self.assertIsNone(backup.selected_id(ids, 1, 0))
        self.assertIsNone(backup.selected_id(ids, 2, -1))
        self.assertIsNone(backup.selected_id(ids, 2, 2))
        self.assertEqual(backup.selected_id(ids, 2, 1), 'selected')

    def test_scope_needs_its_own_selection(self):
        self.assertTrue(valid_selection('all_projects', None, None))
        self.assertTrue(valid_selection('resume', None, None))
        self.assertTrue(valid_selection('single_project', 'project-id', None))
        self.assertTrue(valid_selection('folder', None, 'folder-id'))
        self.assertFalse(valid_selection('single_project', None, 'folder-id'))
        self.assertFalse(valid_selection('folder', 'project-id', None))
        self.assertFalse(valid_selection('unknown', 'project-id', 'folder-id'))


class ListingTests(unittest.TestCase):
    files_error = '2 : InternalValidationError : status.isOk() && files'
    folders_error = '2 : InternalValidationError : status.isOk() && folders'

    def read_sequence(self, *responses):
        responses = iter(responses)

        def read():
            result = next(responses)
            if isinstance(result, Exception):
                raise result
            return result

        return read

    def test_quota_errors_retry_the_missing_listing_without_duplicating_entries(self):
        for message in (self.files_error, self.folders_error, 'HTTP 429', 'Too Many Requests',
                        'Quota limit exceeded.', 'HTTP/2 429', 'Request failed with status code 429',
                        'rate limit exceeded', '429'):
            with self.subTest(message=message):
                delays = []
                read = self.read_sequence(RuntimeError(message), ['pin', 'bolt'])
                self.assertEqual(backup.ScanRetries().read_listing(read, delays.append), ['pin', 'bolt'])
                self.assertEqual(delays, [5])

    def test_an_empty_listing_is_a_success(self):
        self.assertEqual(backup.ScanRetries().read_listing(self.read_sequence([]), self.fail), [])

    def test_repeated_limits_back_off_and_keep_the_last_failure_visible(self):
        delays = []
        last = RuntimeError('HTTP 429 Too Many Requests')
        read = self.read_sequence(*[RuntimeError(self.files_error) for _ in range(3)], last, [])
        with self.assertRaises(RuntimeError) as caught:
            backup.ScanRetries().read_listing(read, delays.append)
        self.assertIn('4 attempts', str(caught.exception))
        self.assertIn('Wait', str(caught.exception))
        self.assertIn(str(last), str(caught.exception))
        self.assertEqual(delays, [5, 15, 45])

    def test_retry_after_can_extend_but_never_shorten_a_pause(self):
        delays = []
        read = self.read_sequence(RuntimeError('429 Too Many Requests\nRetry-After: 0025'),
                                  RuntimeError('HTTP 429 retry-after: 1'),
                                  RuntimeError('429\r\nRetry-After: 60'), ['plate'])
        self.assertEqual(backup.ScanRetries().read_listing(read, delays.append), ['plate'])
        self.assertEqual(delays, [25, 15, 60])

    def test_unrelated_failures_propagate_without_a_wait(self):
        for message in ('Access denied', 'InternalValidationError : status.isOk() && item',
                        'Invalid folder 1429', 'Access denied to folder 429', 'HTTP 403',
                        '429 files could not be read: Access denied',
                        '2 : InternalValidationError : status.isOk() && filesReady'):
            with self.subTest(message=message):
                failure = RuntimeError(message)
                with self.assertRaises(RuntimeError) as caught:
                    backup.ScanRetries().read_listing(self.read_sequence(failure, []), self.fail)
                self.assertIs(caught.exception, failure)

    def test_long_server_cooldown_is_reported_instead_of_retrying_early(self):
        scan = backup.ScanRetries()
        pauses = []
        read = self.read_sequence(RuntimeError('HTTP 429 Retry-After: 120'), ['gear'])
        self.assertEqual(scan.read_listing(read, pauses.append), ['gear'])
        self.assertEqual(pauses, [120])

        for seconds in (121, 86400):
            with self.subTest(seconds=seconds):
                scan = backup.ScanRetries()
                read = self.read_sequence(RuntimeError(f'HTTP 429 Retry-After: {seconds}'), [])
                with self.assertRaisesRegex(RuntimeError, f'Scan stopped.*{seconds}'):
                    scan.read_listing(read, self.fail)
                self.assertTrue(scan.stopped)
                with self.assertRaisesRegex(RuntimeError, 'Scan stopped'):
                    scan.read_listing(self.fail, self.fail)

    def test_a_long_outage_cannot_multiply_waits_without_bound(self):
        scan = backup.ScanRetries()
        pauses = []
        for _ in range(11):
            read = self.read_sequence(*[RuntimeError(self.files_error) for _ in range(4)])
            with self.assertRaises(RuntimeError) as caught:
                scan.read_listing(read, pauses.append)
            if scan.stopped:
                break
        self.assertTrue(scan.stopped)
        self.assertIn('Scan stopped', str(caught.exception))
        self.assertLessEqual(sum(pauses), 300)
        self.assertGreaterEqual(sum(pauses), 260)
        self.assertEqual(backup.ScanRetries().read_listing(self.read_sequence(['pin']), self.fail), ['pin'])

    def test_a_cooldown_on_the_last_attempt_stops_the_scan(self):
        scan = backup.ScanRetries()
        read = self.read_sequence(*[RuntimeError('HTTP 429 Retry-After: 30') for _ in range(4)])
        pauses = []
        with self.assertRaisesRegex(RuntimeError, 'Scan stopped'):
            scan.read_listing(read, pauses.append)
        self.assertEqual(pauses, [30, 30, 45])
        self.assertTrue(scan.stopped)

    def test_cancel_during_backoff_does_not_request_another_listing(self):
        start = time.monotonic()

        def wait(seconds):
            return backup.wait_cancelled(seconds, lambda: time.monotonic() - start >= 0.05)

        with self.assertRaisesRegex(InterruptedError, 'cancelled'):
            backup.ScanRetries().read_listing(self.read_sequence(RuntimeError(self.folders_error), ['pin']), wait)
        self.assertLess(time.monotonic() - start, 0.5)

    def test_elapsed_wait_allows_a_retry(self):
        self.assertFalse(backup.wait_cancelled(0.01, lambda: False))


class CleanupTests(unittest.TestCase):
    def test_linked_designs_get_more_cleanup_time(self):
        for linked, duration in ((False, 0.5), (True, 2.5)):
            with self.subTest(linked=linked):
                start = time.monotonic()
                backup.wait_for_cleanup(linked, lambda: False)
                elapsed = time.monotonic() - start

                self.assertGreaterEqual(elapsed, duration)
                self.assertLess(elapsed, duration + 1)

    def test_cancellation_during_cleanup_ends_the_wait_promptly(self):
        start = time.monotonic()

        def cancelled():
            return time.monotonic() - start >= 0.05

        backup.wait_for_cleanup(True, cancelled)
        elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, 0.05)
        self.assertLess(elapsed, 0.5)


class InventoryTests(unittest.TestCase):
    def test_changed_only_is_opt_in_and_saved_with_the_fresh_scan(self):
        settings = dict(scope='folder', hub_id='team', formats=['fusion', 'step242'])
        scan = dict(timestamp='20261222_163100', projects=[], errors=[], total_files=0, cancelled=False)
        for choice in (None, True, False):
            with self.subTest(choice=choice):
                if choice is not None:
                    settings['changed_only'] = choice
                report = backup.inventory_report(scan, settings)
                self.assertEqual(report, dict(scan, scope='folder', hub_id='team',
                                              selected_formats=settings['formats'], changed_only=bool(choice)))
        self.assertNotIn('changed_only', scan)

    def test_nested_branches_and_versions_survive_round_trip(self):
        left = folder('Parts', files=[{'name': 'pin', 'version_id': 'pin-left'}])
        right = folder('Parts', files=[{'name': 'pin', 'version_id': 'pin-right'}])
        root = folder('root', folder('Left', left), folder('Right', right))
        project = {'name': 'Tools', 'ancestors': [], 'folders': [root]}
        with tempfile.TemporaryDirectory() as output:
            path = write_report(output, 'analysis', 'stamp', {'projects': [project]})
            report = json.loads(Path(path).read_text())
            targets = list(export_targets(report['projects'], output, 'stamp'))
            self.assertEqual([t['version_id'] for t in targets], ['pin-left', 'pin-right'])
            self.assertEqual([Path(t['base_path']).relative_to(output).as_posix() for t in targets],
                             ['Tools/Left/Parts/pin_stamp', 'Tools/Right/Parts/pin_stamp'])

    def test_selected_subtree_and_case_collisions(self):
        selected = folder('Gear', files=[{'name': 'Pin'}, {'name': 'pin'}, {'name': '../pin'}])
        project = {'name': 'Mill', 'ancestors': ['Motor', 'Gear'], 'folders': [selected]}
        targets = list(export_targets([project, project], '/output', 'stamp'))
        self.assertEqual(len({t['base_path'].casefold() for t in targets}), 6)
        self.assertEqual(targets[0]['folder'], 'Motor/Gear')
        self.assertEqual(Path(targets[0]['base_path']), Path('/output/Mill/Motor/Gear/Pin_stamp'))
        self.assertTrue(all('..' not in Path(t['base_path']).parts for t in targets))


class ReportTests(unittest.TestCase):
    def test_skipped_non_designs_do_not_reduce_design_coverage(self):
        skips = [backup.skipped_file(ext) for ext in ('f2d', 'pdf')]
        self.assertEqual([item['file_type'] for item in skips], ['drawing', 'pdf'])
        report = report_results('stamp', 3, [dict(status='success', file_type='design'), *skips])
        self.assertEqual(report['status'], 'complete')
        self.assertEqual(report['total_successful'], 1)
        self.assertEqual(report['total_skipped'], 2)
        self.assertEqual(report['total_unprocessed'], 0)

    def test_only_non_designs_leaves_nothing_to_back_up(self):
        report = report_results('stamp', 1, [backup.skipped_file('pdf')])
        self.assertEqual(report['status'], 'empty')
        self.assertEqual(report['total_skipped'], 1)

    def test_skips_cannot_mask_missing_designs_errors_or_cancellation(self):
        skipped = backup.skipped_file('f2d')
        entries = [skipped, dict(status='success', file_type='design')]
        for status in ('skipped', 'partial_success', 'failed'):
            with self.subTest(status=status):
                design = dict(status=status, file_type='design', extension='f3d')
                self.assertEqual(report_results('stamp', 3, [*entries, design])['status'], 'incomplete')
        self.assertEqual(report_results('stamp', 3, entries)['status'], 'incomplete')
        self.assertEqual(report_results('stamp', 1, [skipped], scan_errors=['unreadable'])['status'], 'incomplete')
        self.assertEqual(report_results('stamp', 2, entries, cancelled=True)['status'], 'cancelled')

    def test_design_extension_is_a_non_design_but_f3d_cannot_be_skipped(self):
        skipped = backup.skipped_file('design')
        self.assertEqual(report_results('stamp', 1, [skipped])['status'], 'empty')
        with self.assertRaises(ValueError):
            backup.skipped_file('f3d')

    def test_dialog_distinguishes_skips_from_failures_and_an_empty_selection(self):
        drawing = backup.skipped_file('f2d')
        cases = [
            ([], False, 'No files found'),
            ([drawing], False, 'No Fusion designs found'),
            ([drawing, dict(status='success')], False, 'Backup complete'),
            ([drawing, dict(status='failed')], False, 'Backup incomplete'),
            ([drawing], True, 'Backup cancelled')
        ]
        for entries, cancelled, title in cases:
            with self.subTest(title=title):
                report = report_results('stamp', len(entries), entries, cancelled=cancelled)
                lines = backup.result_summary(report).splitlines()
                self.assertEqual(lines[0], title)
                if drawing in entries:
                    self.assertIn('Non-design files skipped: 1', lines)

    def test_verified_children_are_counted_separately_from_their_parent_archive(self):
        archive = dict(success=True, path='assembly.f3z', reused=True)
        child = dict(archive, member='pin.f3d')
        entries = [dict(status='success', formats={'f3z': item}) for item in (archive, child)]
        report = report_results('stamp', 2, entries)
        self.assertEqual(report['total_f3z'], 1)
        self.assertEqual(report['total_embedded'], 1)
        self.assertEqual(report['total_successful'], 2)

    def test_format_summary_identifies_dependencies_and_reports_zero_writes(self):
        results = dict(total_written=0, total_reused=4, total_outstanding=1,
                       required_folders=['20261221_123456', 'Catch-up'], index='backup_index_date.json')
        message = backup.format_summary(results)
        self.assertIn('Written: 0', message)
        self.assertIn('Reused: 4', message)
        self.assertIn('Outstanding: 1', message)
        self.assertIn('20261221_123456', message)
        self.assertIn('Catch-up', message)
        self.assertIn('backup_index_date.json', message)
        self.assertNotIn('Keep', backup.format_summary(dict(results, required_folders=[])))
        self.assertEqual(backup.format_summary({'scan_cancelled': True}), '')

    def test_unopenable_assembly_reports_every_missing_export_and_how_to_recover(self):
        formats = backup.design_formats(['fusion', 'step242', 'fbx'], linked=True)
        failures = backup.unfinished_exports(formats, {}, ValueError('Close or save the open design.'))
        self.assertEqual(set(failures), {'f3z', 'step242', 'fbx'})
        self.assertIn('Close or save', failures['f3z']['error'])
        self.assertIn('File > Export', failures['f3z']['error'])
        self.assertNotIn('requires_f3z', failures['step242'])
        outcome = {'status': export_status(failures), 'formats': failures}
        self.assertEqual(report_results('test', 1, [outcome])['total_requires_f3z'], 1)

    def test_cancellation_accounts_for_every_unattempted_format_without_manual_exports(self):
        done = {'step': {'success': True}}
        left = backup.unfinished_exports(['step', 'f3z', 'fbx'], done, InterruptedError('Cancelled.'))
        self.assertEqual(set(left), {'f3z', 'fbx'})
        self.assertTrue(left['f3z']['cancelled'])
        self.assertNotIn('requires_f3z', left['f3z'])
        self.assertEqual(export_status({**done, **left}), 'partial_success')
        self.assertEqual(export_status(left), 'cancelled')

    def test_verified_assemblies_are_complete_and_need_no_manual_export(self):
        entries = [
            {'status': 'success', 'formats': {'f3z': {'success': True}}},
            {'status': 'success', 'formats': {'f3d': {'success': True}}}
        ]
        report = report_results('stamp', 2, entries)
        self.assertEqual(report['total_f3z'], 1)
        self.assertEqual(report['total_requires_f3z'], 0)
        self.assertEqual(report['status'], 'complete')

    def test_linked_designs_are_identifiable_even_when_exchange_files_succeed(self):
        entries = [
            {'status': 'partial_success', 'formats': {
                'f3z': {'success': False, 'requires_f3z': True}, 'step': {'success': True}
            }},
            {'status': 'failed', 'formats': {'f3d': {'success': False, 'error': 'disk full'}}}
        ]
        report = report_results('stamp', 2, entries)
        self.assertEqual(report['total_requires_f3z'], 1)
        self.assertEqual(report['status'], 'incomplete')

    @unittest.skipIf(os.name == 'nt', 'Creating directory links can require extra permissions on Windows.')
    def test_index_and_results_refuse_a_redirected_run_directory(self):
        with tempfile.TemporaryDirectory() as output:
            earlier = Path(output) / 'earlier'
            earlier.mkdir()
            run = Path(output) / 'run'
            run.symlink_to(earlier, target_is_directory=True)
            for phase in ('index', 'results'):
                with self.subTest(phase=phase), self.assertRaisesRegex(OSError, 'backup directory'):
                    write_report(run, phase, 'stamp', {'status': 'complete'})
            self.assertEqual(list(earlier.iterdir()), [])

    def test_failed_report_write_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as output:
            path = Path(output) / 'backup_results_stamp.json'
            path.write_text('original')
            sibling = path.with_suffix('.json.tmp')
            sibling.write_text('another write')
            with self.assertRaises(TypeError):
                write_report(output, 'results', 'stamp', {'invalid': object()})
            self.assertEqual(path.read_text(), 'original')
            self.assertEqual(sibling.read_text(), 'another write')
            self.assertCountEqual(Path(output).iterdir(), [path, sibling])

    def test_export_errors_take_priority_over_scan_errors_in_the_dialog(self):
        scan = ['Folder unavailable', 'Another folder unavailable']
        for errors in ([backup.CLOUD_PAUSED], [backup.CLOUD_PAUSED, 'Export interrupted: disk full'], []):
            with self.subTest(errors=errors):
                results = report_results('stamp', 1, [], errors=errors, scan_errors=scan)
                self.assertEqual(results['errors'], errors + scan)
                self.assertEqual(results['status'], 'incomplete')
                message = backup.error_summary(results)
                for error in errors:
                    self.assertLess(message.index(error), message.index(scan[0]))
                self.assertIn(scan[0], message)
                self.assertIn('Start a fresh backup', message)
                self.assertNotIn(scan[1], message)

    def test_export_error_alone_does_not_require_a_fresh_scan(self):
        results = report_results('stamp', 1, [], errors=[backup.CLOUD_PAUSED])
        self.assertEqual(backup.error_summary(results), backup.CLOUD_PAUSED)
        self.assertEqual(backup.error_summary(report_results('stamp', 0, [])), '')

    def test_scan_or_close_errors_make_a_run_incomplete(self):
        self.assertEqual(report_results('stamp', 0, [], errors=['no access'])['status'], 'incomplete')
        entries = [{'status': 'success', 'close_error': 'document still open'}]
        self.assertEqual(report_results('stamp', 1, entries)['status'], 'incomplete')
        entries[0]['close_error'] = ''
        self.assertEqual(report_results('stamp', 1, entries)['status'], 'incomplete')

    def test_every_requested_format_must_succeed(self):
        outcomes = {'f3d': {'success': True}, 'step': {'success': True}}
        self.assertEqual(export_status(outcomes), 'success')
        outcomes['step'] = {'success': False, 'error': 'disk full'}
        self.assertEqual(export_status(outcomes), 'partial_success')
        outcomes['f3d'] = {'success': False, 'error': 'linked design'}
        self.assertEqual(export_status(outcomes), 'failed')
        self.assertEqual(export_status({}), 'failed')

    def test_cancellation_keeps_completed_work_and_counts_pending_files(self):
        entries = [{'status': s} for s in ('success', 'partial_success', 'failed', 'skipped')]
        results = report_results('stamp', 7, entries, cancelled=True)
        with tempfile.TemporaryDirectory() as output:
            path = write_report(output, 'results', 'stamp', results)
            saved = json.loads(Path(path).read_text())
            self.assertEqual(saved['exports'], entries)
            self.assertEqual(saved['total_unprocessed'], 3)
            self.assertEqual(saved['total_successful'], 1)
            self.assertEqual(saved['total_partial'], 1)
            self.assertEqual(saved['total_failed'], 1)
            self.assertEqual(saved['total_skipped'], 1)
            self.assertEqual(saved['status'], 'cancelled')
            self.assertEqual(os.listdir(output), ['backup_results_stamp.json'])

    def test_cancelled_assembly_does_not_count_as_a_failed_or_manual_export(self):
        for exchange in ({}, {'step': {'success': True}}):
            with self.subTest(exchange=exchange):
                formats = {**exchange, 'f3z': {'success': False, 'cancelled': True}}
                entry = {'status': export_status(formats), 'formats': formats}
                results = report_results('stamp', 2, [entry], cancelled=True)
                self.assertEqual(results['status'], 'cancelled')
                self.assertEqual(results['total_failed'], 0)
                self.assertEqual(results['total_requires_f3z'], 0)
                self.assertEqual(results['total_partial'], 1 if exchange else 0)
                self.assertEqual(results['total_unprocessed'], 1 if exchange else 2)
                self.assertEqual(entry['status'], 'partial_success' if exchange else 'cancelled')

    def test_incomplete_and_empty_runs_are_distinct_from_success(self):
        for status in ('failed', 'partial_success', 'skipped'):
            with self.subTest(status=status):
                self.assertEqual(report_results('stamp', 1, [{'status': status}])['status'], 'incomplete')
        self.assertEqual(report_results('stamp', 0, [])['status'], 'empty')
        self.assertEqual(report_results('stamp', 1, [])['status'], 'incomplete')
        self.assertEqual(report_results('stamp', 1, [{'status': 'success'}])['status'], 'complete')
