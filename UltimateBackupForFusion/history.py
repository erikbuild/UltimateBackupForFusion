# ABOUTME: Finds matching design versions and formats in sibling Fusion backups.
# ABOUTME: Verifies direct exports against inventory checkpoints before reuse.
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import defaultdict
from pathlib import Path

from . import backup_paths, recovery
from .baseline import Baseline


def _key(target, selection):
    if target['extension'] == 'f3d' and all(isinstance(target[field], str) for field in ('id', 'version_id')):
        return target['id'], target['version_id'], selection
    return None


class History:
    """Index same-hub checkpoints once and verify only the requested copies."""

    def __init__(self, run):
        self.copies = defaultdict(list)
        for directory in run.directory.parent.iterdir():
            try:
                if directory.name != backup_paths.unique_name(directory.name, set()):
                    continue
                backup_paths.check_directory(directory)
                if directory.samefile(run.directory):
                    continue
                source = recovery.RunProgress.resume(directory, run.analysis['hub_id'])
            except (OSError, ValueError):
                continue
            for (index, selection), row in source.exports.items():
                target = source.targets[index - 1]
                key = _key(target, selection)
                if key is None:
                    continue
                self.copies[key].append((source.analysis['timestamp'], directory, target['base_path'], row))
        self.baseline = Baseline(run.directory.parent, run.analysis['hub_id'])

    def __bool__(self):
        return bool(self.copies or self.baseline)

    def find(self, target, selection):
        """Try matching checkpoints newest first, including interrupted backups."""
        key = _key(target, selection)
        if key is None:
            return None
        copies = self.copies.get(key, ())
        for _, directory, base, row in sorted(copies, key=lambda copy: copy[:2], reverse=True):
            try:
                relative = Path(base).relative_to(directory.parent)
                backup_paths.backup_path(directory.parent, relative.as_posix())
                result = recovery.published_export(base, selection, row, self.baseline.archives)
            except (OSError, ValueError):
                continue
            if result and result[1]['success']:
                return result
        return self.baseline.find(target, selection)
