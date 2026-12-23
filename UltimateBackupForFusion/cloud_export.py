# ABOUTME: Requests online design conversions for one saved Fusion lineage.
# ABOUTME: Waits for a single completed file in a private download directory.

import math
from pathlib import Path
import re
import shutil
import stat
import time

if __package__:
    from .backup_paths import check_command_path, check_download_directory, DownloadTimeout
    from .export_formats import FORMATS, output_path
else:
    from backup_paths import check_command_path, check_download_directory, DownloadTimeout
    from export_formats import FORMATS, output_path


def _check_format(format_id):
    if format_id not in FORMATS or not FORMATS[format_id].cloud:
        raise ValueError('Unsupported cloud export format.')


def command(format_id, directory, lineage_id):
    """Export the open design identified by its lineage, regardless of tab order."""
    _check_format(format_id)
    return _command(format_id, directory, lineage_id)


def native_command(directory, lineage_id):
    """Request the specified drawing or electronics project as a Fusion archive."""
    return _command('f3z', directory, lineage_id)


def _command(format_id, directory, lineage_id):
    directory = Path(directory)
    check_command_path(directory)
    if not isinstance(lineage_id, str) or not re.fullmatch(r'urn:adsk\.[a-z0-9]+:dm\.lineage:[A-Za-z0-9_-]+', lineage_id):
        raise ValueError('Invalid Fusion lineage ID. Reopen the saved design and retry.')
    return f'data.fileExport {format_id} "{directory}" "{lineage_id}" /suppressUI /skipEmailNotice'


def _download(directory, extensions):
    """Describe the only nonempty file once temporary downloads are gone."""
    check_download_directory(directory)
    candidate = None
    pending = False
    for path in directory.iterdir():
        try:
            info = path.lstat()
        except (FileNotFoundError, PermissionError):
            return None
        if not stat.S_ISREG(info.st_mode):
            raise OSError('The download is not a regular file.')
        suffix = path.suffix.lower()
        if suffix in ('.part', '.partial', '.tmp', '.download', '.crdownload'):
            pending = True
        elif suffix not in extensions:
            raise OSError(f'Fusion returned an unexpected file: {path.name}')
        elif candidate:
            raise OSError('Fusion returned multiple files for one conversion.')
        else:
            candidate = path, info.st_ino, info.st_size, info.st_mtime_ns
            pending = pending or not info.st_size
    return None if pending else candidate


def stage_download(source, staging, base_path, format_id):
    """Give the staged file and its destination the same checkpoint name."""
    destination = output_path(base_path, format_id, package=source.suffix.lower() == '.zip')
    temporary = Path(staging) / destination.name
    info = source.stat()
    shutil.copyfile(source, temporary)
    if source.stat().st_mtime_ns != info.st_mtime_ns or temporary.stat().st_size != info.st_size:
        raise OSError('The download changed while Fusion was exporting it.')
    return temporary, destination


def wait_for_download(format_id, directory, cancelled, timeout=300):
    """Wait for one file to finish downloading before staging it for verification."""
    _check_format(format_id)
    if not math.isfinite(timeout):
        raise ValueError('The cloud download timeout must be finite.')
    directory = Path(directory)
    extensions = ('.ipt', '.zip') if format_id == 'ipt' else ('.' + format_id,)
    quiet_seconds = 2.0 if format_id in ('ipt', 'skp') else 0.5
    unchanged_since = time.monotonic()
    deadline = unchanged_since + timeout
    previous = None
    while True:
        if cancelled():
            raise InterruptedError(f'Cancelled while waiting for {format_id.upper()}.')
        current = _download(directory, extensions)
        now = time.monotonic()
        if now >= deadline:
            raise DownloadTimeout(f'No complete {format_id.upper()} arrived within {timeout} seconds.')
        if current != previous:
            previous = current
            unchanged_since = now
        elif current and now - unchanged_since >= quiet_seconds:
            return current[0]
        time.sleep(min(0.1, deadline - now))
