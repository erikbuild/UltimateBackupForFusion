# ABOUTME: Lists the saved versions and requested exports for a single backup.
# ABOUTME: Records direct paths relative to the folder holding the dated backups.
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
from pathlib import Path

from . import backup, backup_paths, export_formats, recovery


_IDENTITY = ('project', 'folder', 'name', 'id', 'version_id', 'version_number', 'extension')


def _location(root, name, outcome, files, archives):
    """Check that the verified files are still present when the run ends."""
    path = Path(outcome['path'])
    try:
        relative = path.relative_to(root)
        if path.name not in files:
            return None
        path = backup_paths.backup_path(root, relative.as_posix())
        if path.stat().st_size == outcome['bytes'] and recovery.contents(name, path, archives) == files:
            return relative
    except (OSError, ValueError):
        return None


def _failure(name, outcome):
    status = next((key for key in ('deferred', 'cancelled') if outcome.get(key)), 'failed')
    details = {key: outcome[key] for key in ('reason', 'error') if key in outcome}
    return dict(status=status, format=name, **details)


def write(run, results, progress=None):
    """Publish the recovery index and add format coverage to the results."""
    analysis = run.analysis
    archives = {}
    exports = []
    counts = Counter()
    folders = set()
    missing = 0
    cancelled = False
    for index, target in enumerate(run.targets, 1):
        if progress and not cancelled:
            cancelled = progress(index, len(run.targets)) is False
        item = {key: target[key] for key in _IDENTITY}
        export = results['exports'][index - 1] if index <= len(results['exports']) else {}
        item.update({key: export[key] for key in ('reason', 'error', 'close_error') if key in export})
        choices = export_formats.for_file(run.formats, target['extension'])
        if target['extension'] in ('fsch', 'fbrd') and 'electronics' in run.formats:
            choices = ['electronics']
        formats = {choice: dict(status='unprocessed') for choice in choices}
        for name, outcome in export.get('formats', {}).items():
            selection = 'fusion' if name in ('f3d', 'f3z') else name
            if not outcome['success']:
                formats[selection] = _failure(name, outcome)
                continue
            files = outcome.get('files') or run.exports.get((index, selection), {}).get('files', {})
            path = None if cancelled else _location(run.directory.parent, name, outcome, files, archives)
            if not path:
                if cancelled:
                    error = InterruptedError('Final verification cancelled. Resume to check this output.')
                else:
                    missing += 1
                    error = 'Missing or changed export. Check the files and resume.'
                failure = backup.format_failure(name, error)
                export['formats'][name] = failure
                export['status'] = backup.export_status(export['formats'])
                formats[selection] = _failure(name, failure)
                continue
            if path.parts[0] != run.directory.name:
                folders.add(path.parts[0])
            status = 'reused' if outcome.get('reused') else 'written'
            details = {key: outcome[key] for key in ('member', 'note') if key in outcome}
            formats[selection] = dict(status=status, format=name, path=path.as_posix(),
                                      files=files, bytes=outcome['bytes'], **details)
        counts.update(entry['status'] for key, entry in formats.items()
                      if key != 'electronics' or not entry.get('member'))
        exports.append(dict(item, status=export.get('status', 'unprocessed'), formats=formats))

    if missing or cancelled:
        split = len(results['errors']) - results['total_scan_errors']
        errors = results['errors'][:split]
        if missing:
            errors.append(f'Missing or changed exports: {missing}. Check the files and resume.')
        results.update(backup.report_results(analysis['timestamp'], len(exports), results['exports'],
                                             cancelled or results['status'] == 'cancelled', errors, results['errors'][split:]))
    outstanding = sum(counts.values()) - counts['written'] - counts['reused']
    coverage = dict(total_written=counts['written'], total_reused=counts['reused'],
                    total_outstanding=outstanding, required_folders=sorted(folders))
    if run.history_error:
        coverage['history_error'] = run.history_error
    report = dict(timestamp=analysis['timestamp'], hub_id=analysis['hub_id'], scope=analysis.get('scope'),
                  selected_formats=run.formats, changed_only=analysis.get('changed_only', False),
                  status=results['status'], total_files=len(exports), errors=results['errors'],
                  exports=exports, **coverage)
    path = backup.write_report(run.directory, 'index', analysis['timestamp'], report)
    results.update(coverage, index=Path(path).name)
