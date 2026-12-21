# ABOUTME: Validates backup scope and summarizes per-format export results.
# ABOUTME: Publishes inventory and results reports as complete JSON files.
import json
import os
import tempfile
from collections import Counter
from uuid import uuid4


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
    return scope == 'all_projects'


def design_formats(formats, linked):
    """Finish exchange exports before waiting for a cloud archive."""
    extensions = [name for name in formats if name != 'fusion']
    if 'fusion' in formats:
        extensions.append('f3z' if linked else 'f3d')
    return extensions


def export_status(formats):
    succeeded = sum(item['success'] for item in formats.values())
    if not succeeded:
        if formats and all(item.get('cancelled') for item in formats.values()):
            return 'cancelled'
        return 'failed'
    return 'success' if succeeded == len(formats) else 'partial_success'


def report_results(timestamp, total, exports, cancelled=False, errors=()):
    counts = Counter(item['status'] for item in exports)
    close_errors = sum('close_error' in item for item in exports)
    assemblies = [item.get('formats', {}).get('f3z', {}) for item in exports]
    if cancelled:
        status = 'cancelled'
    elif errors or counts['success'] != total or close_errors:
        status = 'incomplete'
    elif total == 0:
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
        'total_f3z': sum(bool(item.get('success')) for item in assemblies),
        'total_requires_f3z': sum(bool(item.get('requires_f3z')) for item in assemblies),
        'total_unprocessed': total - len(exports) + counts['cancelled'],
        'errors': list(errors),
        'exports': exports
    }


def write_report(directory, phase, timestamp, report):
    path = os.path.join(directory, f'backup_{phase}_{timestamp}.json')
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        temporary = os.path.join(staging, 'report.json')
        with open(temporary, 'x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
        os.replace(temporary, path)
    return path
