# ABOUTME: Allocates distinct backup directories and portable project, folder and design names.
# ABOUTME: Verifies Fusion archives, STEP exchange markers and binary STL triangle counts.

from itertools import count
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import unicodedata
from zipfile import BadZipFile, ZipFile
import zlib


# Leave room for the export timestamp, extension and collision suffix.
NAME_BYTES = 160
STAGING_PREFIX = '.fusion-export-'
WINDOWS_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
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
    name = _fit_name(WINDOWS_INVALID.sub('_', name), NAME_BYTES)
    if WINDOWS_DEVICE.fullmatch(name.partition('.')[0].rstrip()):
        name = '_' + name

    for index in count(1):
        suffix = '' if index == 1 else f' ({index})'
        candidate = _fit_name(name, NAME_BYTES - len(suffix)) + suffix
        key = unicodedata.normalize('NFC', candidate.casefold())
        if key not in used:
            used.add(key)
            return candidate


def check_command_path(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or '"' in str(path) or not str(path).isprintable():
        raise ValueError('Invalid Fusion export directory or filename.')


LOCAL_TRANSLATORS = {'step': '.step', 'step242': '.step', 'sat': '.sat'}


def local_command(path, format_id):
    """Select a STEP protocol explicitly because the API inherits the translator's last setting."""
    check_command_path(path)
    suffix = LOCAL_TRANSLATORS.get(format_id)
    if path.suffix != suffix:
        raise ValueError('Unsupported local export type.')
    flag = ' /UseAP242' if format_id == 'step242' else ''
    return f'NuClientCommands.ExportCmd "{path}"{flag}'


def archive_command(directory):
    """Pass only the private download directory to Fusion's text command."""
    check_command_path(directory)
    return f'data.fileExport f3z "{directory}"'


def check_directory(path, label='backup directory'):
    info = path.lstat()
    redirected = getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if redirected or not stat.S_ISDIR(info.st_mode):
        raise OSError(f'Expected a {label} without links or redirects.')


def backup_path(root, relative):
    """Allow a user-selected root alias and refuse redirects beneath it."""
    path = root
    for part in relative.split('/'):
        if (not part or part.endswith((' ', '.')) or WINDOWS_INVALID.search(part)
                or WINDOWS_DEVICE.fullmatch(part.partition('.')[0].rstrip())):
            raise ValueError(f'Unsafe backup path: {relative}')
        if path != root:
            check_directory(path)
        path /= part
    return path


def check_download_directory(path):
    check_directory(path, 'private download directory')


def archive_name_parts(design_name, *, windows):
    """Reject redirects even if Fusion interprets a backslash as a separator."""
    parts = design_name.split('/')
    for part in re.split(r'[/\\]', design_name):
        if not part.rstrip(' .') or re.search(r'[\x00-\x1f]', part):
            issue = repr(part) if part else 'empty path component'
            raise ValueError(f'Unsafe assembly name {design_name!r} ({issue}). Choose a simple export name.')
    if windows:
        for part in parts:
            if '\\' in part or ':' in part or WINDOWS_DEVICE.fullmatch(part.partition('.')[0].rstrip()):
                raise ValueError(f'Unsafe Windows assembly name {design_name!r}. Choose a simple export name.')
        for folder in parts[:-1]:
            if WINDOWS_INVALID.search(folder) or folder.endswith((' ', '.')):
                raise ValueError(f'Invalid Windows folder {folder!r} in assembly name. Choose a simple export name.')
    return parts


def prepare_archive_download(directory, design_name):
    """Fusion treats slashes in the saved name as folders but does not create them."""
    parts = archive_name_parts(design_name, windows=os.name == 'nt')
    parent = Path(directory)
    check_download_directory(parent)
    folders = []
    for part in parts[:-1]:
        parent = parent / part
        parent.mkdir(mode=0o700)
        folders.append(parent)
    return folders


def download_archive(directory, design_name, request, cancelled, timeout=300):
    """Prepare the delivery path before Fusion can write the requested file."""
    folders = prepare_archive_download(directory, design_name)
    request(archive_command(directory))
    return wait_for_archive(directory, cancelled, timeout, folders=folders)


class ArchiveCancelled(InterruptedError):
    """The user stopped an assembly export in Fusion."""


class DownloadTimeout(TimeoutError):
    """An Autodesk export may still be running after its download deadline."""


def wait_for_archive(directory, cancelled, timeout=300, *, folders=()):
    """Wait for Fusion to finish writing the ZIP directory before verification."""
    deadline = time.monotonic() + timeout
    while True:
        if cancelled():
            raise ArchiveCancelled('Cancelled while waiting for F3Z.')
        files = []
        for folder in (Path(directory), *folders):
            check_download_directory(folder)
            files.extend(path for path in folder.iterdir() if path not in folders)
        candidates = [path for path in files if path.suffix.lower() == '.f3z']
        if len(candidates) > 1:
            raise OSError('Fusion returned multiple F3Z archives.')
        if any(path.suffix.lower() == '.f3d' for path in files):
            raise OSError('Fusion returned a standalone F3D for a linked assembly.')
        if candidates:
            path = candidates[0]
            if not stat.S_ISREG(path.lstat().st_mode):
                raise OSError('The F3Z download is not a regular file.')
            try:
                with ZipFile(path) as package:
                    if {'Manifest.json', 'DesignDescription.json'} <= set(package.namelist()):
                        return path
            except (BadZipFile, PermissionError, FileNotFoundError):
                # Fusion may still be writing, locking or renaming the download.
                pass
        if time.monotonic() >= deadline:
            raise DownloadTimeout(f'No readable F3Z arrived within {timeout} seconds.')
        time.sleep(0.1)


def stage_export(destination):
    """Keep unfinished exports identifiable on the destination volume."""
    return tempfile.TemporaryDirectory(dir=destination.parent, prefix=STAGING_PREFIX)


def publish_export(temporary, destination, *, name=None, verified=None):
    """Publish a verified file from same-volume staging without replacing another file."""
    if verified:
        verified(name, temporary)
    if os.name == 'nt':
        os.rename(temporary, destination)
    else:
        # The staging directory removes the temporary name after publication.
        os.link(temporary, destination)


def publish_obj(staging, destination, verified=None):
    """Keep each mesh and its material files together, publishing the mesh last."""
    files = {path.name: path for path in staging.iterdir()}
    mesh = files['mesh.obj']
    for path in files.values():
        verify_export(path, True)
        if path.suffix.lower() == '.mtl':
            with path.open(encoding='utf-8') as stream:
                for line in stream:
                    fields = line.strip().split(maxsplit=1)
                    if fields and (fields[0].startswith('map_') or fields[0] in ('bump', 'disp', 'decal', 'refl')):
                        if len(fields) != 2 or fields[1] not in files:
                            raise OSError('OBJ texture is missing or outside the export directory.')
    with mesh.open('rb') as stream:
        for line in stream:
            if line.startswith(b'mtllib '):
                material = line[7:].strip().decode('utf-8')
                if material not in files or not material.lower().endswith('.mtl'):
                    raise OSError('OBJ material file is missing or outside the export directory.')

    if verified:
        verified('obj', mesh)
    destination.mkdir()
    for path in files.values():
        if path != mesh:
            publish_export(path, destination / path.name)
    publish_export(mesh, destination / mesh.name)


def verify_file(path, succeeded: bool) -> int:
    """Require a successful transfer and a nonempty regular file regardless of its name."""
    if not succeeded:
        raise OSError(f'Fusion reported a failed export: {path}')
    info = Path(path).lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError(f'Export is not a regular file: {path}')
    if info.st_size == 0:
        raise OSError(f'Export is empty: {path}')
    return info.st_size


def verify_export(path: str, succeeded: bool) -> int:
    """Return the exported byte count or raise an error suitable for the run report."""
    size = verify_file(path, succeeded)
    output = Path(path)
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
            stream.seek(max(0, size - 64))
            end = stream.read(64)
        if not start.startswith(b'ISO-10303-21;') or not end.rstrip().endswith(b'END-ISO-10303-21;'):
            raise OSError(f'Missing STEP exchange markers: {path}')
    elif extension == '.stl':
        with output.open('rb') as stream:
            stream.seek(80)
            triangles = int.from_bytes(stream.read(4), 'little')
        if not triangles or size != 84 + 50 * triangles:
            raise OSError(f'Invalid binary STL triangle count or file size: {path}')
    return size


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
