# ABOUTME: Checks downloaded F3Z archives against a saved assembly and its linked versions.
# ABOUTME: Verifies embedded Fusion designs and metadata without extracting the package.

import json
from pathlib import Path
import stat
from zipfile import ZipFile


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError('Duplicate field in F3Z metadata')
    return fields


def _check_contents(archive):
    names = set()
    for member in archive.infolist():
        name = member.orig_filename
        key = name.rstrip('/').casefold()
        if (key in names or '\\' in name or ':' in name or '\0' in name or
                any(part in ('', '.', '..') for part in key.split('/')) or
                stat.S_ISLNK(member.external_attr >> 16)):
            raise ValueError(f'Unsafe or ambiguous archive member: {name}')
        names.add(key)
    if not names or archive.testzip() is not None:
        raise ValueError('Empty or damaged archive')


def _design_number(value):
    if type(value) is not int or value < 1:
        raise ValueError('Invalid F3Z design ID or version number')
    return value


def _check_graph(archive, version_id, references):
    manifest = json.loads(archive.read('Manifest.json'), object_pairs_hook=_unique_fields)
    metadata = json.loads(archive.read('DesignDescription.json'), object_pairs_hook=_unique_fields)
    description = metadata['designDescription']
    graph, = description['designGraphs']
    root_id, = graph['rootIds']
    objects = graph['designObjects']
    by_id = {_design_number(item['id']): item for item in objects}
    paths = {item['relativePath'] for item in objects}
    versions = {item['about'] for item in objects}
    if not len(by_id) == len(paths) == len(versions) == len(objects):
        raise ValueError('Duplicate design ID, path or version')
    designs = {}
    for identity, item in by_id.items():
        name = item['relativePath']
        if item.get('downloadAs', name) != name:
            raise ValueError(f'Conflicting download name: {name}')
        if name == 'pim.zip' and item['contentType'] == 'application/pim.autodesk.fusion360':
            if item['about'] or item['references']:
                raise ValueError('F3Z metadata cannot represent a design')
            continue
        version = _design_number(item['version'])
        content_type = item.get('contentType', 'f3d')
        zipped_design = content_type == 'zip' and name.endswith('.zip.f3d')
        if (not name.endswith('.f3d') or '/' in name or (content_type != 'f3d' and not zipped_design)
                or not item['about'].endswith(f'?version={version}')):
            raise ValueError(f'Invalid embedded design: {name} (content type {content_type!r}, version {version})')
        designs[identity] = item

    root = designs[_design_number(root_id)]
    if (root['about'] != version_id or root['relativePath'] != manifest['root'] or
            str(description.get('currentVersion', root['version'])) != str(root['version'])):
        raise ValueError('F3Z root does not match the selected assembly version')

    edges = set()
    for item in designs.values():
        for reference in item['references']:
            if reference['type'] != 'XREF':
                continue
            ids = {_design_number(child) for child in reference['ids']}
            if 'relationships' in reference:
                related = {_design_number(r['id']) for r in reference['relationships']}
                if related != ids:
                    raise ValueError('Inconsistent F3Z relationships')
            for child in ids:
                edges.add((item['about'], designs[child]['about']))
    if edges != references or not any(parent == version_id for parent, child in edges):
        raise ValueError('F3Z links do not match the saved assembly references')
    return paths | {name for name in archive.namelist() if name.endswith('.f3d') or name == 'pim.zip'}


def verify_archive(path, version_id, references):
    """Return the verified package size, or raise an error suitable for the backup report."""
    output = Path(path)
    info = output.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError(f'F3Z is not a regular file: {path}')
    if output.suffix.lower() != '.f3z':
        raise ValueError(f'Expected a Fusion assembly archive: {path}')
    try:
        with ZipFile(output) as archive:
            _check_contents(archive)
            paths = _check_graph(archive, version_id, references)
            for name in paths:
                with archive.open(name) as stream, ZipFile(stream) as embedded:
                    _check_contents(embedded)
                    if name.endswith('.f3d'):
                        for marker in ('Manifest.dat', 'Properties.dat'):
                            if not embedded.getinfo(marker).file_size:
                                raise ValueError(f'Missing design data in {name}')
    except (OSError, ValueError):
        raise
    except Exception as error:
        raise ValueError(f'Could not verify F3Z archive: {error}') from error
    return info.st_size
