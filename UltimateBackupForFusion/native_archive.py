# ABOUTME: Verifies saved drawing and electronics references in native Fusion archives.
# ABOUTME: Checks embedded document types, library XML and drawing PDF structure.
# SPDX-License-Identifier: GPL-3.0-or-later
from contextlib import contextmanager
from graphlib import TopologicalSorter
from pathlib import Path
import re
import stat
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from . import assembly_archive


ASSETS = {
    'f2d': 'Documentation',
    'f3d': 'FusionAssetName',
    'fprj': 'Electronics Design Document Asset',
    'fsch': 'Schematic Document Asset',
    'fbrd': 'PCB Document Asset',
}


def _file_size(path, extension):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError(f'Expected a regular file: {path}')
    if path.suffix.lower() != '.' + extension or not info.st_size:
        raise ValueError(f'Expected a nonempty {extension.upper()} file: {path}')
    return info.st_size


@contextmanager
def _package(path, extension):
    size = _file_size(path, extension)
    try:
        with ZipFile(path) as archive:
            yield archive, size
    except (OSError, ValueError):
        raise
    except Exception as error:
        raise ValueError(f'Could not verify {extension.upper()} package: {error}') from error


def _links(root, designs, extension, children, nested_links):
    """Require a connected graph and the exact model or electronics links of the root."""
    drawing = extension == 'f2d'
    link = 'DERIVED' if drawing else 'XREF'
    allowed = ('f3d',) if drawing else ('fsch', 'fbrd')
    edges = {}
    for identity, item in designs.items():
        if item is not root and Path(item['relativePath']).suffix[1:] not in allowed:
            raise ValueError('Unexpected nested document type in F3Z links.')
        ids = set()
        for reference in item['references']:
            if item is root and reference['type'] != link:
                raise ValueError(f'Expected a {link} link from the {extension.upper()} root.')
            if reference['type'] not in ('DERIVED', 'XREF'):
                raise ValueError('Unknown nested reference type.')
            ids.update(assembly_archive.reference_ids(reference))
        if not ids <= designs.keys():
            raise ValueError('Missing F3Z reference target.')
        edges[identity] = ids

    direct = [designs[key] for key in edges[root['id']]]
    actual = {item['about']: Path(item['relativePath']).suffix[1:] for item in direct}
    # A checksummed project on Resume supplies its own saved schematic and board IDs.
    if not actual or ((drawing or children is not None) and actual != children):
        raise ValueError('F3Z links do not match the saved file versions and types.')
    if set().union(*edges.values()) != designs.keys() - {root['id']}:
        raise ValueError('Disconnected or invalid F3Z references.')
    TopologicalSorter(edges).prepare()
    if drawing:
        nested = {(designs[parent]['about'], designs[child]['about'])
                  for parent, targets in edges.items() if parent != root['id'] for child in targets}
        if nested != nested_links:
            raise ValueError('F3Z nested links do not match the saved model versions.')
    return {item['about']: item['relativePath'] for item in direct}


def verify_archive(path, extension, version_id, children, nested_links=None):
    """Return member names by direct child version after checking the entire F3Z."""
    if extension not in ('f2d', 'fprj') or not version_id:
        raise ValueError('Expected a saved drawing or electronics project root.')
    with _package(Path(path), 'f3z') as (archive, _):
        assembly_archive.check_archive_contents(archive)
        root, designs, paths = assembly_archive.read_graph(archive, ASSETS)
        if root['contentType'] != extension or root['about'] != version_id:
            raise ValueError(f'Expected the saved {extension.upper()} root version.')
        members = _links(root, designs, extension, children, nested_links)
        for name in archive.namelist():
            if name not in paths and name not in ('DesignDescription.json', 'Manifest.json'):
                raise ValueError(f'Unexpected unlisted archive member: {name}')
        for name in paths:
            with archive.open(name) as stream, ZipFile(stream) as embedded:
                if name == 'pim.zip':
                    assembly_archive.check_archive_contents(embedded)
                    continue
                assembly_archive.check_design(embedded, name)
                asset = ASSETS[Path(name).suffix[1:]]
                if not any(f.filename.startswith(f'{asset}[Active]/') and f.file_size for f in embedded.infolist()):
                    raise ValueError(f'Missing {asset} in {name}')
        return members


def verify_library(path):
    """Check the native library package and its embedded EAGLE library."""
    with _package(Path(path), 'flbr') as (archive, size):
        assembly_archive.check_design(archive, path)
        folder = 'Library Document Asset[Active]/'
        if not archive.getinfo(folder + 'Manifest.dat').file_size:
            raise ValueError('Missing library manifest.')
        libraries = [name for name in archive.namelist() if name.endswith('.lbr')]
        if len(libraries) != 1 or not libraries[0].startswith(folder + 'electron.BlobParts/'):
            raise ValueError('Expected one embedded library.')
        try:
            with archive.open(libraries[0]) as stream:
                root = ET.parse(stream).getroot()
        except ET.ParseError as error:
            raise ValueError(f'Invalid library XML: {error}') from error
        if root.tag != 'eagle' or root.find('drawing/library') is None:
            raise ValueError('Missing EAGLE library data.')
        return size


def verify_pdf(path):
    """Check the PDF header, end marker and offset of its cross-reference table or stream."""
    path = Path(path)
    size = _file_size(path, 'pdf')
    with path.open('rb') as stream:
        if not re.match(rb'%PDF-[12]\.\d\s', stream.read(10)):
            raise ValueError('Missing drawing PDF header.')
        stream.seek(max(0, size - 1024))
        end = re.search(rb'startxref\s+(\d+)\s+%%EOF\s*\Z', stream.read())
        if not end or int(end[1]) >= size:
            raise ValueError('Invalid drawing PDF trailer.')
        stream.seek(int(end[1]))
        section = stream.read(4096)
        if not (re.match(rb'xref\s+\d+\s+\d+', section) or
                (re.match(rb'\d+\s+\d+\s+obj\b', section) and re.search(rb'/Type\s*/XRef\b', section))):
            raise ValueError('Invalid drawing PDF cross-reference offset.')
    return size
