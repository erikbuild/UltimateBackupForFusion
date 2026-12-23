# ABOUTME: Records durable progress against one saved Fusion inventory.
# ABOUTME: Restores checkpoints for the same hub without trusting stored output paths.
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
from functools import cached_property
import hashlib
from itertools import count
import json
import os
from pathlib import Path
import re
import stat

from . import backup, backup_paths, export_formats


INVALID_INVENTORY = 'Invalid backup inventory. Start a fresh backup.'
INVALID_RESULTS = 'Unexpected results file. Move it aside before resuming.'
INVALID_INDEX = 'Unexpected backup index. Move it aside before resuming.'


class CheckpointError(OSError):
    """Further exports cannot safely be recorded."""


def _regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    redirected = getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    return stat.S_ISREG(info.st_mode) and not redirected


def _report(data, message):
    try:
        report = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ValueError(message) from error
    if not isinstance(report, dict):
        raise ValueError(message)
    return report


def _file_version(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def checksum(path, archives=None):
    """Read a shared F3Z once per pass while its file identity and metadata agree."""
    if not _regular(path):
        raise OSError('Missing or unsafe export file.')
    with path.open('rb') as stream:
        info = os.fstat(stream.fileno())
        if not info.st_size:
            raise OSError('Empty export file.')
        version = _file_version(info)
        cached = archives.get(path) if archives else None
        if cached and cached[0] == version:
            value = cached[1]
        else:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
            value = digest.hexdigest()
        if _file_version(path.lstat()) != version:
            raise OSError('The export changed during verification.')
        if archives is not None and path.suffix == '.f3z' and info.st_ino:
            archives[path] = version, value
    return value


def contents(name, path, archives=None):
    if name == 'obj':
        backup_paths.check_directory(path.parent, 'mesh directory')
        if not _regular(path):
            raise OSError('Missing or unsafe mesh directory.')
        return {item.name: checksum(item) for item in path.parent.iterdir() if item.name != '.DS_Store'}
    return {path.name: checksum(path, archives)}


def _upload_name(name):
    """Keep the actual filename suffix when a long upload name needs truncating."""
    safe = backup_paths.unique_name(name, set())
    suffix = Path(name).suffix
    if not safe.endswith(suffix) and re.fullmatch(r'\.[a-zA-Z0-9_-]{1,32}', suffix):
        return safe + suffix
    return safe


def _choices(base, selection):
    if selection == 'fusion':
        return [(name, export_formats.output_path(base, name)) for name in ('f3d', 'f3z')]
    options = [(selection, export_formats.output_path(base, selection))]
    if selection == 'ipt':
        options.append(('ipt', export_formats.output_path(base, 'ipt', package=True)))
    return options


def published_export(base, selection, recorded, archives=None):
    """Identify a verified output or a conflict at its inventory destination."""
    present = [(name, path) for name, path in _choices(base, selection)
               if os.path.lexists(path.parent if name == 'obj' else path)]
    if not present:
        return None
    name, path = present[0]
    if recorded and len(present) > 1:
        name, path = next(pair for pair in present if pair[0] == recorded['format'])
    try:
        if (len(present) != 1 or not recorded or recorded['format'] != name
                or recorded['files'] != contents(name, path, archives)):
            raise ValueError('Output changed or has no matching checkpoint.')
        outcome = dict(success=True, bytes=path.stat().st_size, reused=True, files=recorded['files'])
    except (OSError, ValueError) as error:
        location = f'the folder "{path.parent.name}"' if name == 'obj' else 'it'
        outcome = backup.format_failure(name, f'{error} Move {location} aside and resume.')
    return name, {**outcome, 'path': str(path)}


class RunProgress:
    """Keep the inventory and each durable checkpoint together for one backup."""

    def __init__(self, directory, timestamp):
        self.directory = Path(directory)
        self.root = self.directory.resolve(strict=True)
        if not self.directory.is_absolute() or self.directory.is_symlink():
            raise ValueError('Choose the dated backup directory directly.')
        if not re.fullmatch(r'[0-9]{8}_[0-9]{6}', timestamp):
            raise ValueError('Invalid inventory timestamp.')
        path = self.directory / f'backup_analysis_{timestamp}.json'
        if not _regular(path):
            raise ValueError('Missing or unsafe backup inventory.')
        data = path.read_bytes()
        self.header = {'event': 'inventory', 'sha256': hashlib.sha256(data).hexdigest()}
        self.analysis = _report(data, INVALID_INVENTORY)
        if self.analysis.get('cancelled') is not False:
            raise ValueError('The scan was interrupted. Start a fresh backup.')
        self.formats = self.analysis.get('selected_formats')
        if (self.analysis.get('timestamp') != timestamp or not self.analysis.get('hub_id')
                or not isinstance(self.formats, list) or not self.formats
                or any(not isinstance(name, str) or name not in export_formats.ALL_FORMATS for name in self.formats)
                or len(set(self.formats)) != len(self.formats)):
            raise ValueError('Invalid inventory or export choices. Start a fresh backup.')
        if (not isinstance(self.analysis.get('projects'), list) or not isinstance(self.analysis.get('errors'), list)
                or any(not isinstance(error, str) for error in self.analysis['errors'])):
            raise ValueError(INVALID_INVENTORY)
        try:
            self.targets = list(backup_paths.export_targets(self.analysis['projects'], self.directory, timestamp))
        except (KeyError, TypeError, AttributeError, RecursionError) as error:
            raise ValueError(INVALID_INVENTORY) from error
        if len(self.targets) != self.analysis.get('total_files'):
            raise ValueError('Incomplete inventory. Start a fresh backup.')
        for target in self.targets:
            if (not all(target.get(key) for key in ('id', 'version_id', 'extension', 'version_number'))
                    or not isinstance(target['extension'], str)):
                raise ValueError(INVALID_INVENTORY)
            if 'original' in export_formats.for_file(self.formats, target['extension']):
                target['base_path'] = str(Path(target['base_path']) / _upload_name(target['name']))
        self.path = self.directory / f'backup_progress_{timestamp}.jsonl'
        self.exports = {}
        self.interruptions = Counter()
        self.deferred_designs = 0
        self.checked_folders = set()
        self.staging_folders = []
        self.history_error = ''

    @cached_property
    def history(self):
        if self.analysis.get('changed_only') is True:
            from .history import History
            history = History(self)
            self.history_error = history.baseline.error
            return history
        return None

    def export_prompt(self, pending):
        """Explain missing history only when an export is about to start."""
        if not pending or self.history is None:
            return ''
        if self.history_error:
            return self.history_error
        if not self.history and not self.exports:
            return 'No backup history was found for this hub in the selected directory.'
        return ''

    @classmethod
    def start(cls, directory, timestamp):
        run = cls(directory, timestamp)
        with run.path.open('xb') as stream:
            run._write(stream, run.header)
        return run

    @classmethod
    def resume(cls, directory, hub_id):
        root = Path(directory)
        inventories = list(root.glob('backup_analysis_*.json'))
        if root.is_symlink() or len(inventories) != 1:
            raise ValueError('Choose the dated folder containing one backup inventory.')
        run = cls(root, inventories[0].stem.removeprefix('backup_analysis_'))
        if run.analysis['hub_id'] != hub_id:
            raise ValueError('Switch to the original hub before resuming.')
        if not _regular(run.path) or run.path.stat().st_nlink != 1:
            raise ValueError('No safe progress log found. Start a fresh backup.')
        with run.path.open('rb') as stream:
            run.identity = os.fstat(stream.fileno())
            run.offset = 0
            try:
                for line in stream:
                    # Only a final, unterminated write can be lost on interruption.
                    if not line.endswith(b'\n'):
                        break
                    row = json.loads(line)
                    if not run.offset:
                        if row != run.header:
                            raise ValueError('The backup inventory does not match the progress log.')
                    else:
                        run._read_record(row)
                    run.offset += len(line)
            except (json.JSONDecodeError, UnicodeError, KeyError, TypeError, IndexError, RecursionError) as error:
                raise ValueError('Damaged progress log. Start a fresh backup.') from error
            if not run.offset:
                raise ValueError('Incomplete progress log. Start a fresh backup.')
        return run

    def summary(self):
        count = len(self.targets)
        noun = 'file' if count == 1 else 'files'
        labels = ', '.join(export_formats.ALL_FORMATS[name].label for name in self.formats
                           if name != 'pdf' or 'drawing' not in self.formats)
        text = f'Found {count} {noun}. Click Back up to check copies and retry missing exports for {labels}.'
        if self.analysis.get('changed_only') is True:
            text += ' Backup only if changed is on. Keep earlier backup folders together in the backup directory.'
        if self.interruptions:
            index, attempts = self.interruptions.most_common(1)[0]
            item = f'Item {index} ({self.targets[index - 1]["name"]})'
            if attempts >= 2:
                text += f' {item} was interrupted twice. Resume will finish the other files first.'
            else:
                text += f' {item} was interrupted. Resume will check it before retrying.'
        return text

    def _read_record(self, row):
        index = row['index']
        if (type(index) is not int or index < 1 or row['version_id'] != self.targets[index - 1]['version_id']
                or row['event'] not in ('opening', 'verified', 'finished')):
            raise ValueError('Invalid backup progress record.')
        choices = export_formats.for_file(self.formats, self.targets[index - 1]['extension'])
        if row['event'] == 'opening':
            formats = row.get('formats', choices)
            if not isinstance(formats, list) or not formats or any(name not in choices for name in formats):
                raise ValueError('Invalid opening progress record.')
            self.interruptions[index] += 1
        elif row['event'] == 'finished':
            # A deferred visit must survive a later interruption in the same pass.
            if index == len(self.targets) and row.get('status') != 'cancelled':
                self.interruptions.clear()
            elif not row.get('deferred'):
                self.interruptions.pop(index, None)
        else:
            name = row['format']
            selection = 'fusion' if name in ('f3d', 'f3z') else name
            if selection not in choices or name == 'fusion' or not isinstance(row['files'], dict):
                raise ValueError('Invalid export progress record.')
            self.exports[index, selection] = row

    def preserve_results(self):
        """Validate both reports before moving either one aside for Resume."""
        stamp = self.analysis['timestamp']
        paths = []
        for phase, error in (('results', INVALID_RESULTS), ('index', INVALID_INDEX)):
            path = self.directory / f'backup_{phase}_{stamp}.json'
            if not os.path.lexists(path):
                continue
            if not _regular(path):
                raise ValueError(error)
            report = _report(path.read_bytes(), error)
            if report.get('timestamp') != stamp:
                raise ValueError(error)
            if phase == 'index' and (report.get('hub_id') != self.analysis['hub_id']
                                     or report.get('selected_formats') != self.formats):
                raise ValueError(error)
            prefix = 'previous_index' if phase == 'index' else 'previous'
            paths.append((path, f'backup_{prefix}_{stamp}'))
        for path, prefix in paths:
            self._preserve(path, prefix)

    def _preserve(self, path, prefix):
        for number in count(1):
            try:
                backup_paths.publish_export(path, self.directory / f'{prefix}_{number}.json')
            except FileExistsError:
                continue
            if os.name != 'nt':
                path.unlink()
            return

    def verified(self, index, target, name, path):
        """Checkpoint verified staging bytes, including every mesh companion."""
        try:
            files = contents(name, path)
        except OSError as error:
            raise CheckpointError(f'Cannot check the staged {name} export: {error}') from error
        row = self.record(index, target, 'verified', format=name, files=files)
        self._read_record(row)

    def finish(self, index, target, outcome):
        """Record whether this visit left work deferred until the pass finishes."""
        deferred = any(item.get('deferred') for item in outcome['formats'].values())
        self.record(index, target, 'finished', status=outcome['status'], deferred=deferred,
                    close_error=outcome.get('close_error'))
        self.deferred_designs += deferred

    def remaining(self, index, target):
        """Resolve current outputs and deferrals before checking other backups."""
        base = target['base_path']
        parent = Path(base).parent
        if not parent.is_relative_to(self.directory) or parent.resolve() != self.root / parent.relative_to(self.directory):
            raise ValueError('Unsafe export directory. Check the backup folder for links.')
        if parent not in self.checked_folders:
            self.checked_folders.add(parent)
            self.staging_folders.extend(
                str(folder.relative_to(self.directory)) for folder in parent.glob(backup_paths.STAGING_PREFIX + '*')
                if not folder.is_symlink() and folder.is_dir()
            )
        pending = []
        outcomes = {}
        for selection in export_formats.for_file(self.formats, target['extension']):
            result = published_export(base, selection, self.exports.get((index, selection)))
            if not result and self.interruptions[index] >= 2:
                outcomes[selection] = {
                    'success': False, 'deferred': True,
                    'error': 'Two attempts were interrupted here. Check this file in Fusion, then resume again.'
                }
                continue
            if not result and self.history:
                result = self.history.find(target, selection)
            if result:
                name, outcome = result
                outcomes[name] = outcome
            else:
                pending.append(selection)
        return pending, outcomes

    def _write(self, stream, row):
        stream.write(json.dumps(row, ensure_ascii=False).encode('utf-8') + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
        self.offset = stream.tell()
        self.identity = os.fstat(stream.fileno())

    def record(self, index, target, event, **fields):
        try:
            if not _regular(self.path):
                raise OSError('The progress log is missing or unsafe.')
            with self.path.open('r+b') as stream:
                info = os.fstat(stream.fileno())
                if (info.st_nlink != 1 or not os.path.samestat(info, self.identity)
                        or info.st_size != self.identity.st_size):
                    raise OSError('The progress log changed during backup.')
                stream.seek(self.offset)
                if self.offset < info.st_size:
                    stream.truncate()
                row = dict(index=index, version_id=target['version_id'], event=event, **fields)
                self._write(stream, row)
                return row
        except OSError as error:
            raise CheckpointError(f'Cannot save backup progress: {error}') from error
