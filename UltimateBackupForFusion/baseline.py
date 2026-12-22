# ABOUTME: Looks up exact Fusion versions in a separately imported backup snapshot.
# ABOUTME: Checks the saved bytes and any explicit F3Z member before reuse.
# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import re
import stat
import unicodedata

from . import assembly_archive, backup_paths, export_formats, recovery


FILENAME = 'backup_baseline.json'


def _digest(snapshot):
    data = json.dumps(snapshot, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()


def encode(snapshot):
    """Cover the links between identities, locations and individual file hashes."""
    return json.dumps(dict(snapshot, sha256=_digest(snapshot)), ensure_ascii=False, indent=2).encode()


def safe_file(root, relative):
    """Follow only regular paths inside the selected backup directory."""
    path = root
    for part in relative.split('/'):
        if (not part or part.endswith((' ', '.')) or backup_paths.WINDOWS_INVALID.search(part)
                or backup_paths.WINDOWS_DEVICE.fullmatch(part.partition('.')[0].rstrip())):
            raise ValueError(f'Unsafe backup path: {relative}')
        backup_paths.check_directory(path)
        path /= part
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or not info.st_size
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f'Missing or unsafe backup file: {relative}')
    return path


def check_version(design, versions):
    """Require the exact root or named child in the saved design graph."""
    if versions.get(design['fusion'].get('member')) != design['version_id']:
        raise ValueError('F3Z design does not match the saved version.')


def index_designs(designs):
    """Reject ambiguous identities and paths before making any matches."""
    records = {}
    versions = set()
    locations = set()
    for design in designs:
        identity, version = design['id'], design['version_id']
        if (not all(isinstance(value, str) and value for value in (identity, version))
                or identity in records or version in versions):
            raise ValueError('Missing or duplicate Fusion design identity.')
        for selection in ('fusion', 'step242'):
            copy = design[selection]
            path = copy['path']
            member = copy.get('member', '')
            if selection == 'fusion':
                suffix = Path(path).suffix
                valid = suffix in ('.f3d', '.f3z') and (not member or (
                    suffix == '.f3z' and Path(member).suffix == '.f3d' and not backup_paths.WINDOWS_INVALID.search(member)))
            else:
                valid = path.endswith(export_formats.output_suffix(selection)) and not member
            location = tuple(unicodedata.normalize('NFC', value.casefold()) for value in (path, member))
            if (not valid or location in locations or not re.fullmatch('[0-9a-f]{64}', copy['sha256'])
                    or not isinstance(copy.get('note', ''), str)):
                raise ValueError(f'Invalid or duplicate baseline location: {path}')
            locations.add(location)
        records[identity] = design
        versions.add(version)
    return records


def verified_path(root, copy):
    path = safe_file(root, copy['path'])
    if recovery._checksum(path) != copy['sha256']:
        raise ValueError(f'Checksum mismatch: {path}')
    return path


def verify_copy(root, design, selection):
    copy = design[selection]
    path = verified_path(root, copy)
    name = path.suffix[1:] if selection == 'fusion' else selection
    if name == 'f3z':
        try:
            check_version(design, assembly_archive.design_versions(path, check_contents=False))
        except Exception as error:
            raise ValueError(f'Cannot verify F3Z design in {path}: {error}') from error
    outcome = dict(success=True, path=str(path), bytes=path.stat().st_size, reused=True,
                   files={path.name: copy['sha256']})
    for key in ('member', 'note'):
        if copy.get(key):
            outcome[key] = copy[key]
    return name, outcome


class Baseline:
    def __init__(self, root, hub_id):
        self.root = Path(root).absolute()
        self.records = {}
        try:
            data = json.loads(safe_file(self.root, FILENAME).read_bytes())
            digest = data.pop('sha256')
            if hub_id and data['hub_id'] == hub_id and data['version'] == 1 and _digest(data) == digest:
                self.records = index_designs(data['designs'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            # The snapshot is optional. A damaged one supplies no candidates.
            return

    def __bool__(self):
        return bool(self.records)

    def find(self, target, selection):
        if selection not in ('fusion', 'step242'):
            return None
        try:
            design = self.records[target['id']]
            if design['version_id'] == target['version_id']:
                return verify_copy(self.root, design, selection)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return None
