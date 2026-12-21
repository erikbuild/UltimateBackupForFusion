# ABOUTME: Records durable progress against one saved Fusion inventory.
# ABOUTME: Restores checkpoints for the same hub without trusting stored output paths.
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
import hashlib
from itertools import count
import json
import os
from pathlib import Path
import re

from . import backup, backup_paths, export_formats


INVALID_INVENTORY = 'Invalid backup inventory. Start a fresh backup.'
INVALID_RESULTS = 'Unexpected results file. Move it aside before resuming.'


class CheckpointError(OSError):
    """Further exports cannot safely be recorded."""


def _regular(path):
    return not path.is_symlink() and path.is_file()


def _report(data, message):
    try:
        report = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ValueError(message) from error
    if not isinstance(report, dict):
        raise ValueError(message)
    return report


def _checksum(path):
    if not _regular(path):
        raise OSError('Missing or unsafe export file.')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _contents(name, path):
    if name == 'obj':
        if path.parent.is_symlink() or not _regular(path):
            raise OSError('Missing or unsafe mesh directory.')
        return {item.name: _checksum(item) for item in path.parent.iterdir() if item.name != '.DS_Store'}
    return {path.name: _checksum(path)}


def _choices(base, selection):
    if selection == 'fusion':
        return [(name, export_formats.output_path(base, name)) for name in ('f3d', 'f3z')]
    options = [(selection, export_formats.output_path(base, selection))]
    if selection == 'ipt':
        options.append(('ipt', export_formats.output_path(base, 'ipt', package=True)))
    return options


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
                or any(not isinstance(name, str) or name not in export_formats.FORMATS for name in self.formats)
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
            if not all(target.get(key) for key in ('id', 'version_id', 'extension', 'version_number')):
                raise ValueError(INVALID_INVENTORY)
        self.path = self.directory / f'backup_progress_{timestamp}.jsonl'
        self.exports = {}
        self.interruptions = Counter()
        self.deferred_designs = 0
        self.checked_folders = set()
        self.staging_folders = []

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
        labels = ', '.join(export_formats.FORMATS[name].label for name in self.formats)
        text = f'Found {count} {noun}. Click Back up to check copies and retry missing exports for {labels}.'
        if self.interruptions:
            index, attempts = self.interruptions.most_common(1)[0]
            item = f'Item {index} ({self.targets[index - 1]["name"]})'
            if attempts >= 2:
                text += f' {item} was interrupted twice. Resume will finish the other designs first.'
            else:
                text += f' {item} was interrupted. Resume will check it before retrying.'
        return text

    def _read_record(self, row):
        index = row['index']
        if (type(index) is not int or index < 1 or row['version_id'] != self.targets[index - 1]['version_id']
                or row['event'] not in ('opening', 'verified', 'finished')):
            raise ValueError('Invalid backup progress record.')
        if row['event'] == 'opening':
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
            if selection not in self.formats or name == 'fusion' or not isinstance(row['files'], dict):
                raise ValueError('Invalid export progress record.')
            self.exports[index, selection] = row

    def preserve_results(self):
        """Set the prior report aside before recording a resumed attempt."""
        stamp = self.analysis['timestamp']
        path = self.directory / f'backup_results_{stamp}.json'
        if not os.path.lexists(path):
            return
        if not _regular(path) or _report(path.read_bytes(), INVALID_RESULTS).get('timestamp') != stamp:
            raise ValueError(INVALID_RESULTS)
        for number in count(1):
            try:
                backup_paths.publish_export(path, self.directory / f'backup_previous_{stamp}_{number}.json')
            except FileExistsError:
                continue
            if os.name != 'nt':
                path.unlink()
            return

    def verified(self, index, target, name, path):
        """Checkpoint verified staging bytes, including every mesh companion."""
        try:
            files = _contents(name, path)
        except OSError as error:
            raise CheckpointError(f'Cannot check the staged {name} export: {error}') from error
        self.record(index, target, 'verified', format=name, files=files)

    def finish(self, index, target, outcome):
        """Record whether this visit left work deferred until the pass finishes."""
        deferred = any(item.get('deferred') for item in outcome['formats'].values())
        self.record(index, target, 'finished', status=outcome['status'], deferred=deferred,
                    close_error=outcome.get('close_error'))
        self.deferred_designs += deferred

    def remaining(self, index, target):
        """Return absent choices and the outcomes of all occupied destinations."""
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
        for selection in self.formats:
            present = [(name, path) for name, path in _choices(base, selection)
                       if os.path.lexists(path.parent if name == 'obj' else path)]
            if not present:
                pending.append(selection)
                continue
            recorded = self.exports.get((index, selection))
            name, path = present[0]
            if recorded and len(present) > 1:
                name, path = next(pair for pair in present if pair[0] == recorded['format'])
            try:
                if (len(present) != 1 or not recorded or recorded['format'] != name
                        or recorded['files'] != _contents(name, path)):
                    raise ValueError('Output changed or has no matching checkpoint.')
                outcome = dict(success=True, bytes=path.stat().st_size, reused=True)
            except (OSError, ValueError) as error:
                location = f'the folder "{path.parent.name}"' if name == 'obj' else 'it'
                outcome = backup.format_failure(name, f'{error} Move {location} aside and resume.')
            outcomes[name] = {**outcome, 'path': str(path)}
        if self.interruptions[index] >= 2:
            for name in pending:
                outcomes[name] = {
                    'success': False, 'deferred': True,
                    'error': 'Two attempts were interrupted here. Check this design in Fusion, then resume again.'
                }
            pending = []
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
                self._write(stream, dict(index=index, version_id=target['version_id'], event=event, **fields))
        except OSError as error:
            raise CheckpointError(f'Cannot save backup progress: {error}') from error
