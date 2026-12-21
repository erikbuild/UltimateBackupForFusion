# ABOUTME: Allocates distinct backup directories and portable project, folder and design names.
# ABOUTME: Verifies Fusion archives, STEP exchange markers and binary STL triangle counts.

from itertools import count
from pathlib import Path
import re
import stat
import unicodedata
from zipfile import BadZipFile, ZipFile
import zlib


# Leave room for the export timestamp, extension and collision suffix.
NAME_BYTES = 160
WINDOWS_DEVICE = re.compile(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]', re.IGNORECASE)


def create_run(output_dir: str, timestamp: str) -> str:
    """Reserve an empty directory for this run, even when backups start together."""
    destination = Path(output_dir)
    if not destination.is_absolute():
        raise ValueError('Select an absolute backup directory.')
    if not destination.is_dir():
        raise NotADirectoryError(f'Backup directory is unavailable: {destination}')
    if unique_name(timestamp, set()) != timestamp:
        raise ValueError(f'Invalid backup timestamp: {timestamp}')

    for index in count(1):
        directory = destination / (timestamp if index == 1 else f'{timestamp} ({index})')
        try:
            directory.mkdir()
        except FileExistsError:
            continue
        return str(directory)


def _fit_name(name: str, byte_limit: int) -> str:
    return name.encode('utf-8')[:byte_limit].decode('utf-8', errors='ignore').rstrip(' .') or '_'


def unique_name(name: str, used: set[str]) -> str:
    """Reserve one filename component among siblings on case-insensitive volumes."""
    name = unicodedata.normalize('NFC', name)
    name = _fit_name(re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name), NAME_BYTES)
    if WINDOWS_DEVICE.fullmatch(name.partition('.')[0].rstrip()):
        name = '_' + name

    for index in count(1):
        suffix = '' if index == 1 else f' ({index})'
        candidate = _fit_name(name, NAME_BYTES - len(suffix)) + suffix
        key = unicodedata.normalize('NFC', candidate.casefold())
        if key not in used:
            used.add(key)
            return candidate


def verify_export(path: str, succeeded: bool) -> int:
    """Return the exported byte count or raise an error suitable for the run report."""
    if not succeeded:
        raise OSError(f'Fusion reported a failed export: {path}')
    output = Path(path)
    info = output.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError(f'Export is not a regular file: {path}')
    if info.st_size == 0:
        raise OSError(f'Export is empty: {path}')

    extension = output.suffix.lower()
    if extension == '.f3d':
        try:
            with ZipFile(output) as archive:
                if not any(item.file_size and not item.is_dir() for item in archive.infolist()):
                    raise BadZipFile('No file contents')
                if archive.testzip() is not None:
                    raise BadZipFile('Archive integrity check failed')
        except (BadZipFile, RuntimeError, zlib.error) as error:
            raise OSError(f'Could not verify F3D archive: {path} ({error})') from error
    elif extension == '.step':
        with output.open('rb') as stream:
            start = stream.read(32)
            stream.seek(max(0, info.st_size - 64))
            end = stream.read(64)
        if not start.startswith(b'ISO-10303-21;') or not end.rstrip().endswith(b'END-ISO-10303-21;'):
            raise OSError(f'Missing STEP exchange markers: {path}')
    elif extension == '.stl':
        with output.open('rb') as stream:
            stream.seek(80)
            triangles = int.from_bytes(stream.read(4), 'little')
        if not triangles or info.st_size != 84 + 50 * triangles:
            raise OSError(f'Invalid binary STL triangle count or file size: {path}')
    return info.st_size


def export_targets(projects, directory, timestamp):
    """Assign paths once from the inventory, including a selected subtree's parents."""
    used_projects = set()
    for project in projects:
        path = Path(directory) / unique_name(project['name'], used_projects)
        for name in project['ancestors']:
            path /= unique_name(name, set())
        for folder in project['folders']:
            yield from _folder_targets(project['name'], project['ancestors'], folder, path, timestamp)


def _folder_targets(project, ancestors, folder, directory, timestamp):
    used_files = set()
    for item in folder['files']:
        stem = unique_name(item['name'], used_files)
        yield {
            **item,
            'project': project,
            'folder': '/'.join(ancestors),
            'base_path': str(directory / f'{stem}_{timestamp}')
        }

    used_folders = set()
    for child in folder['subfolders']:
        path = directory / unique_name(child['name'], used_folders)
        yield from _folder_targets(project, ancestors + [child['name']], child, path, timestamp)
