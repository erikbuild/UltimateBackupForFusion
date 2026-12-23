# ABOUTME: Validates backup scope and summarizes per-format export results.
# ABOUTME: Publishes inventory and results reports as complete JSON files.
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

if __package__:
    from .backup_paths import check_directory, DownloadTimeout, publish_export
    from .export_formats import CLOUD_FORMATS
else:
    from backup_paths import check_directory, DownloadTimeout, publish_export
    from export_formats import CLOUD_FORMATS


CLOUD_PAUSED = 'A cloud export timed out. Check Fusion Job Status before choosing Resume interrupted backup.'


class PendingBackup:
    """Keep a selection until its own Fusion event arrives or the user retries."""
    def __init__(self):
        self.settings = None
        self.request_id = None

    def __bool__(self):
        return self.settings is not None

    def queue(self, settings):
        self.settings = settings
        self.request_id = uuid4().hex
        return self.request_id

    def clear(self):
        pending = bool(self)
        self.settings = self.request_id = None
        return pending

    def take(self, request_id):
        if request_id != self.request_id:
            return None
        settings = self.settings
        self.clear()
        return settings


def selected_id(identifiers, count, index):
    if count != len(identifiers) or not 0 <= index < count:
        return None
    return identifiers[index]


def valid_selection(scope, project_id, folder_id):
    if scope == 'single_project':
        return bool(project_id)
    if scope == 'folder':
        return bool(folder_id)
    return scope in ('all_projects', 'resume')


def design_formats(formats, linked):
    """Finish exchange exports before waiting for a cloud archive."""
    extensions = [name for name in formats if name != 'fusion']
    if 'fusion' in formats:
        extensions.append('f3z' if linked else 'f3d')
    # Finish local files and the native archive before starting optional cloud conversions.
    return sorted(extensions, key=CLOUD_FORMATS.__contains__)


def wait_for_cleanup(linked, cancelled):
    """Give Fusion time to dispose of a closed document between exports."""
    deadline = time.monotonic() + (2.5 if linked else 0.5)
    while not cancelled():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(0.05, remaining))


def format_failure(name, error):
    if isinstance(error, InterruptedError):
        return {'success': False, 'cancelled': True, 'reason': str(error)}
    failure = {'success': False, 'error': str(error)}
    if name == 'f3z':
        failure['requires_f3z'] = True
        failure['error'] += ' Resolve the issue and resume, or use File > Export in Fusion to save an F3Z archive.'
    if isinstance(error, DownloadTimeout):
        failure['timed_out'] = True
    return failure


def unfinished_exports(formats, outcomes, error):
    return {name: format_failure(name, error) for name in formats if name not in outcomes}


def deferred_exports(formats):
    """Leave an outstanding cloud job alone while continuing with local files."""
    return {name: format_failure(name, CLOUD_PAUSED) for name in formats
            if name in CLOUD_FORMATS or name == 'f3z'}


def export_status(formats):
    succeeded = sum(item['success'] for item in formats.values())
    if not succeeded:
        if formats and all(item.get('cancelled') for item in formats.values()):
            return 'cancelled'
        return 'failed'
    return 'success' if succeeded == len(formats) else 'partial_success'


def inventory_report(scan, settings):
    """Keep the export choices with the saved versions used by Resume."""
    return dict(scan, scope=settings['scope'], hub_id=settings['hub_id'],
                selected_formats=settings['formats'], changed_only=settings.get('changed_only', False))


def skipped_file(extension):
    """Keep the raw extension separate from display labels such as design and drawing."""
    if not extension or extension == 'f3d':
        raise ValueError('Only known non-design files can be skipped.')
    return dict(status='skipped', extension=extension, file_type='drawing' if extension == 'f2d' else extension,
                reason='Only Fusion designs can be exported by this command.')


def report_results(timestamp, total, exports, cancelled=False, errors=(), scan_errors=()):
    errors = [*errors, *scan_errors]
    counts = Counter(item['status'] for item in exports)
    excluded = sum(item['status'] == 'skipped' and item.get('extension') not in (None, '', 'f3d')
                   for item in exports)
    close_errors = sum('close_error' in item for item in exports)
    assemblies = [item.get('formats', {}).get('f3z', {}) for item in exports]
    verified = [item for item in assemblies if item.get('success')]
    embedded = sum(bool(item.get('member')) for item in verified)
    if cancelled:
        status = 'cancelled'
    elif errors or counts['success'] + excluded != total or close_errors:
        status = 'incomplete'
    elif not counts['success']:
        status = 'empty'
    else:
        status = 'complete'

    return {
        'timestamp': timestamp,
        'status': status,
        'total_files': total,
        'total_successful': counts['success'],
        'total_partial': counts['partial_success'],
        'total_failed': counts['failed'],
        'total_skipped': counts['skipped'],
        'total_close_errors': close_errors,
        'total_f3z': len(verified) - embedded,
        'total_embedded': embedded,
        'total_requires_f3z': sum(bool(item.get('requires_f3z')) for item in assemblies),
        'total_unprocessed': total - len(exports) + counts['cancelled'],
        'total_scan_errors': len(scan_errors),
        'errors': errors,
        'exports': exports
    }


def result_summary(results):
    """Show design coverage and intentional skips in the completion dialog."""
    title = {
        'complete': 'Backup complete',
        'incomplete': 'Backup incomplete',
        'empty': 'No Fusion designs found' if results['total_skipped'] else 'No files found',
        'cancelled': 'Backup cancelled'
    }[results['status']]
    return (f'{title}\n\n'
            f'Files analyzed: {results["total_files"]}\n'
            f'Fully backed up: {results["total_successful"]}\n'
            f'Partially backed up: {results["total_partial"]}\n'
            f'Non-design files skipped: {results["total_skipped"]}\n'
            f'Failed: {results["total_failed"]}\n'
            f'Unprocessed: {results["total_unprocessed"]}\n')


def format_summary(results):
    """Show which earlier folders the user needs to keep with this run."""
    if 'index' not in results:
        return ''
    text = (f'\nRequested exports\n'
            f'Written: {results["total_written"]}    Reused: {results["total_reused"]}    '
            f'Outstanding: {results["total_outstanding"]}\n'
            f'Index: {results["index"]}\n')
    folders = results['required_folders']
    if folders:
        label = ', '.join(folders) if len(folders) <= 3 else f'all {len(folders)} folders listed in the index'
        text += f'Keep this backup together with {label}.\n'
    if results.get('history_error'):
        text += f'\n{results["history_error"]}\n'
    return text


def error_summary(results):
    """Show export failures and keep a missed folder visible even after a retry."""
    errors = results['errors']
    scan_count = results['total_scan_errors']
    if not scan_count:
        return '\n'.join(errors)
    messages = errors[:-scan_count]
    messages.append(f'Scan errors: {scan_count}. {errors[-scan_count]}')
    messages.append('Start a fresh backup to include files missed during the scan.')
    return '\n'.join(messages)


def write_report(directory, phase, timestamp, report):
    check_directory(Path(directory))
    path = os.path.join(directory, f'backup_{phase}_{timestamp}.json')
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        temporary = os.path.join(staging, 'report.json')
        with open(temporary, 'x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
        if phase == 'index':
            publish_export(temporary, path)
        else:
            os.replace(temporary, path)
    return path
