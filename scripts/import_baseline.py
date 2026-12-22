# ABOUTME: Pairs a checksum-verified catch-up index with its original Fusion inventory.
# ABOUTME: Publishes one portable baseline beside the backup folders after checking all files.
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from UltimateBackupForFusion import assembly_archive, backup_paths, baseline, export_checks


INDEX = 'Backup index.csv'
HEADER = ['Project', 'Folder', 'Design', 'Version', 'Native format', 'Native path from Fusion Backups',
          'Member inside parent F3Z', 'STEP AP242 path from Fusion Backups', 'Fusion version ID',
          'Native archive SHA-256', 'STEP AP242 SHA-256']


def _metadata(source, digest):
    manifest = baseline.safe_file(source, 'SHA256SUMS').read_bytes()
    if hashlib.sha256(manifest).hexdigest() != digest:
        raise ValueError('SHA256SUMS does not match the supplied checksum.')
    checks = {}
    for line in manifest.decode().splitlines():
        checksum, name = line.split('  ', 1)
        if name in checks:
            raise ValueError(f'Duplicate checksum entry: {name}')
        checks[name] = checksum

    def read(name):
        data = baseline.safe_file(source, name).read_bytes()
        if checks.pop(name, None) != hashlib.sha256(data).hexdigest():
            raise ValueError(f'Missing or incorrect checksum for {name}.')
        return data

    report = json.loads(read('backup.json'))
    rows = csv.reader(io.StringIO(read(INDEX).decode('utf-8-sig'), newline=''), strict=True)
    if report['index'] != INDEX or next(rows, None) != HEADER:
        raise ValueError('Unexpected backup index.')
    return report, rows, checks


def _inventory(path, report):
    with baseline.safe_file(path.parent, path.name).open(encoding='utf-8') as stream:
        events = [json.loads(line) for line in stream]
    start, = [row for row in events if row['event'] == 'start']
    finish, = [row for row in events if row['event'] == 'finished']
    projects, = [row['projects'] for row in events if row['event'] == 'projects']
    folders = [row for row in events if row['event'] == 'folder']
    files = [item for folder in folders for item in folder['files']]
    excluded = Counter(item['extension'] for item in files if item['extension'] != 'f3d')
    if (not start['hub'] or start['hub'] != report['hub_id'] or finish['issues'] or report['inventory_errors']
            or not len(dict(projects)) == finish['projects'] == report['projects']
            or not len({row['folder_id'] for row in folders}) == len(folders) == finish['folders'] == report['folders']
            or not len({item['id'] for item in files}) == len(files) == finish['total']
            or len({item['version_id'] for item in files}) != len(files)
            or dict(excluded) != report['excluded_by_extension']):
        raise ValueError('Inventory hub, identities or counts disagree with the report.')
    return {item['version_id']: item for item in files if item['extension'] == 'f3d'}


def _designs(rows, inventory, report):
    designs = []
    coverage = Counter()
    for row in rows:
        project, folder, name, number, label, native, member, step, version, native_hash, step_hash = row
        item = inventory.pop(version, None)
        expected = 'Inside parent F3Z' if member else Path(native).suffix[1:].upper()
        if not item or str(item['version_number']) != number or label != expected:
            raise ValueError(f'Unmatched design version or archive type for {name}.')
        coverage[label] += 1
        fusion = dict(path=native, sha256=native_hash)
        if member:
            fusion['member'] = member
        designs.append(dict(id=item['id'], version_id=version, fusion=fusion, step242=dict(path=step, sha256=step_hash)))
    if (inventory or not designs or report['uncovered_designs'] or dict(coverage) != report['native_coverage']
            or not len(designs) == report['active_saved_designs'] == report['covered_designs'] == report['ap242_coverage']):
        raise ValueError('Inventory and index coverage do not agree with the report.')
    return baseline.index_designs(designs)


def _additions(source, records, report, checks):
    if len(report['designs']) != report['added_designs']:
        raise ValueError('Incorrect number of catch-up exports.')
    for addition in report['designs']:
        design = records[addition['id']]
        native = Path(design['fusion']['path']).suffix[1:]
        if (design['version_id'] != addition['version_id'] or set(addition['files']) != {native, 'step242'}
                or not isinstance(addition.get('step_representation', ''), str)):
            raise ValueError('Catch-up export does not match the inventory version or selected formats.')
        for name, file in addition['files'].items():
            copy = design['step242' if name == 'step242' else 'fusion']
            if (copy['path'] != source.name + '/' + file['path'] or copy['sha256'] != file['sha256']
                    or checks.pop(file['path'], None) != file['sha256']
                    or baseline.safe_file(source, file['path']).stat().st_size != file['bytes']):
                raise ValueError('Catch-up export does not match the report or manifest.')
        if 'step_representation' in addition:
            design['step242']['note'] = addition['step_representation']
    if checks:
        raise ValueError('Unexpected files in the checksum manifest.')


def _verify_native(root, design, archives):
    native = design['fusion']
    key = native['path'], native['sha256']
    if key in archives:
        baseline.check_version(design, archives[key])
        return
    path = baseline.verified_path(root, native)
    try:
        if path.suffix == '.f3d':
            with ZipFile(path) as archive:
                assembly_archive.check_design(archive, path.name)
        else:
            archives[key] = assembly_archive.design_versions(path, check_contents=True)
            baseline.check_version(design, archives[key])
    except NotImplementedError as error:
        raise ValueError('Use Python 3.14 or later with Zstandard support to check compressed Fusion designs.') from error
    except Exception as error:
        raise ValueError(f'Cannot verify {path}: {error}') from error


def read_snapshot(source, inventory, digest):
    """Verify the complete snapshot without writing to the backup directory."""
    backup_paths.check_directory(source.parent)
    backup_paths.check_directory(source)
    report, rows, checks = _metadata(source, digest)
    records = _designs(rows, _inventory(inventory, report), report)
    _additions(source, records, report, checks)
    archives = {}
    for design in records.values():
        _verify_native(source.parent, design, archives)
        export_checks.verify_format(baseline.verified_path(source.parent, design['step242']), 'step242')
    return dict(version=1, hub_id=report['hub_id'], designs=list(records.values()))


def main():
    parser = argparse.ArgumentParser(description='Import verified Fusion archive and STEP AP242 locations.')
    parser.add_argument('source', type=Path, help='Catch-up folder containing SHA256SUMS')
    parser.add_argument('inventory', type=Path, help='Original inventory.jsonl from the Fusion scan')
    parser.add_argument('digest', help='Independently recorded SHA-256 of SHA256SUMS')
    args = parser.parse_args()
    source = args.source.absolute()
    destination = source.parent / baseline.FILENAME
    try:
        if os.path.lexists(destination):
            raise FileExistsError(f'Baseline already exists: {destination}')
        snapshot = read_snapshot(source, args.inventory, args.digest)
        with backup_paths.stage_export(destination) as folder:
            temporary = Path(folder) / destination.name
            temporary.write_bytes(baseline.encode(snapshot))
            backup_paths.publish_export(temporary, destination)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, csv.Error) as error:
        parser.error(str(error))
    print(f"Verified and imported {len(snapshot['designs'])} designs into {destination}.")


if __name__ == '__main__':
    main()
