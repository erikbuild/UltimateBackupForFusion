# ABOUTME: Identifies Fusion exchange files by their headers and completion markers.
# ABOUTME: Checks STEP application protocols and packaged models without extracting files.

import math
from pathlib import Path
import re
import stat
from zipfile import ZipFile


STEP_SCHEMAS = {
    'step': ('AP214', rb'AUTOMOTIVE_DESIGN', b'214'),
    'step242': ('AP242', rb'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF', b'442')
}


def _check_step(start, end, format_id):
    protocol, name, part = STEP_SCHEMAS[format_id]
    # Keep quoted strings intact so filenames, comments and DATA cannot supply the schema.
    data = b''
    records = []
    record = []
    for token in re.finditer(rb"/\*.*?\*/|'(?:''|[^'])*'|[\w-]+|\S", start, re.DOTALL):
        value = token.group()
        if value.startswith(b'/*'):
            continue
        if value != b';':
            record.append(value)
            continue
        records.append(record)
        if record == [b'DATA']:
            data = start[token.end():]
            break
        record = []
    schema = rb"'" + name + rb"(?:\s*\{\s*1\s+0\s+10303\s+" + part + rb"(?:\s+\d+)*\s*\})?'"
    if not (start.startswith(b'ISO-10303-21;') and len(records) == 7 and records[1] == [b'HEADER']
            and records[2][:1] == [b'FILE_DESCRIPTION'] and records[3][:1] == [b'FILE_NAME']
            and records[4][:3] == [b'FILE_SCHEMA', b'(', b'('] and records[4][4:] == [b')', b')']
            and re.fullmatch(schema, records[4][3]) and records[5:] == [[b'ENDSEC'], [b'DATA']]
            and re.match(rb'\s*#\d+\s*=', data)
            and re.search(rb'ENDSEC;\s*END-ISO-10303-21;\s*\Z', end)):
        raise OSError(f'Expected a complete STEP {protocol} export with a matching FILE_SCHEMA.')


def _fits_allocation_table(stream, header, sectors, sector_size):
    """Reject a compound document whose allocation table extends past the download."""
    count = int.from_bytes(header[44:48], 'little')
    entries = sector_size // 4
    if count != (sectors + entries - 1) // entries:
        return False

    # MS-CFB sections 2.3 and 2.5. The header holds the first 109 FAT locations.
    locations = header[76:]
    next_table = header[68:72]
    while count > len(locations) // 4:
        count -= len(locations) // 4
        index = int.from_bytes(next_table, 'little')
        if index >= sectors:
            return False
        stream.seek((1 + index) * sector_size)
        table = stream.read(sector_size)
        if len(table) != sector_size:
            return False
        locations, next_table = table[:-4], table[-4:]
    last = int.from_bytes(locations[(count - 1) * 4:count * 4], 'little')
    if last >= sectors:
        return False
    stream.seek((1 + last) * sector_size)
    unused = (-sectors % entries) * 4
    allocation = stream.read(sector_size)
    return len(allocation) == sector_size and allocation.endswith(b'\xff' * unused)


def _inventor(stream, size, suffix):
    # The compound file's root directory entry identifies the Inventor document class.
    header = stream.read(512)
    shift = int.from_bytes(header[30:32], 'little')
    if not header.startswith(bytes.fromhex('d0cf11e0a1b11ae1')) or shift not in (9, 12):
        return False
    offset = (1 + int.from_bytes(header[48:52], 'little')) << shift
    if size % (1 << shift) or offset >= size:
        return False
    if not _fits_allocation_table(stream, header, (size >> shift) - 1, 1 << shift):
        return False
    stream.seek(offset)
    root = stream.read(128)
    expected = '90b4294db249' if suffix == '.ipt' else 'e1810fe6b349'
    return (root.startswith('Root Entry'.encode('utf-16le')) and
            root[80:96] == bytes.fromhex(expected + 'd01193c37e0706000000'))


def _package(path, format_id):
    with ZipFile(path) as archive:
        files = {}
        for entry in archive.infolist():
            name = entry.orig_filename.rstrip('/').casefold()
            if (name in files or any(part in ('', '.', '..') for part in name.split('/'))
                    or re.search(r'[\\:\x00]', name) or stat.S_ISLNK(entry.external_attr >> 16)):
                return False
            files[name] = entry
        if not files or archive.testzip() is not None:
            return False
        if format_id == 'ipt':
            designs = [key for key in files if key.endswith(('.iam', '.ipt'))]
            for key in designs:
                with archive.open(files[key]) as stream:
                    if not _inventor(stream, files[key].file_size, Path(key).suffix):
                        return False
            return bool(designs)
        if format_id == 'usdz':
            layer = next(iter(files))
            with archive.open(files[layer]) as stream:
                return (layer.endswith(('.usd', '.usdc', '.usda'))
                        and stream.read(16).startswith((b'PXR-USDC', b'#usda ')))
        for key, tag in [('3d/3dmodel.model', b'model'), ('[content_types].xml', b'Types'),
                         ('_rels/.rels', b'Relationships')]:
            with archive.open(files[key]) as stream:
                if not re.search(rb'<' + tag + rb'[\s/>]', stream.read(4096)):
                    return False
        return True


def _matches(stream, format_id):
    size = stream.seek(0, 2)
    stream.seek(0)
    if format_id == 'ipt':
        return _inventor(stream, size, '.ipt')
    if format_id == 'obj':
        vertex = next((line.split() for line in stream if line.startswith(b'v ')), [])
        face = next((line.split() for line in stream if line.startswith(b'f ')), [])
        try:
            return (len(vertex) >= 4 and all(math.isfinite(float(n)) for n in vertex[1:4])
                    and len(face) >= 4 and all(int(index.partition(b'/')[0]) for index in face[1:]))
        except ValueError:
            return False
    start = stream.read(65536)
    stream.seek(max(0, size - 512))
    end = stream.read(512)
    if format_id in STEP_SCHEMAS:
        _check_step(start, end, format_id)
        return True
    if format_id == 'iges':
        return (start[72:80] == b'S      1'
                and re.search(rb'\nS[ 0-9]{7}G[ 0-9]{7}D[ 0-9]{7}P[ 0-9]{7} {40}T      1\s*\Z', end))
    if format_id in ('sat', 'smt'):
        marker = b'End-of-ACIS-data' if format_id == 'sat' else b'End-of-ASM-data'
        return re.match(rb'\d+ +\d+ +\d+ +\d+\s', start) and end.rstrip().endswith(marker)
    if format_id == 'dwg':
        # Fusion's DWG versions repeat the 108-byte file header at the end.
        return (size > 344 and start[:6] in (b'AC1018', b'AC1024', b'AC1027', b'AC1032')
                and start[128:236] == end[-108:] and any(end[-108:]))
    if format_id == 'dxf':
        return (start.split(None, 4)[:4] == [b'0', b'SECTION', b'2', b'HEADER']
                and end.split()[-4:] == [b'0', b'ENDSEC', b'0', b'EOF'])
    if format_id == 'fbx':
        return (start.startswith(b'Kaydara FBX Binary  \x00\x1a\x00') and b'FBXHeaderExtension' in start
                and end[-140:-136] == start[23:27] and end.endswith(bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b')))
    if format_id == 'skp':
        # Fusion's SketchUp 2015 translator writes these closing records after the model.
        return (size > 2048 and start.startswith(b'\xff\xfe\xff\x0e' + 'SketchUp Model'.encode('utf-16le'))
                and b'CVersionMap' in start and 'CSketchUpModel'.encode('utf-16le') in start
                and end.endswith(bytes(11) + b'\x01\x00\x00\x00\x00'))
    raise OSError(f'Unknown export format: {format_id}')


def verify_format(path: Path, format_id: str) -> None:
    """Check that the staged export matches the selected format."""
    if format_id in ('3mf', 'usdz') or (format_id == 'ipt' and path.suffix.lower() == '.zip'):
        try:
            valid = _package(path, format_id)
        except Exception as error:
            raise OSError(f'Could not verify {format_id.upper()} package: {error}') from error
    else:
        with path.open('rb') as stream:
            valid = _matches(stream, format_id)
    if not valid:
        raise OSError(f'Invalid or incomplete {format_id.upper()} export: {path}')
