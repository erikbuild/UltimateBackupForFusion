# ABOUTME: Builds a catch-up snapshot and a Fusion inventory in a temporary backup directory.
# ABOUTME: Checks exact version matches, embedded designs and refusals before publication.
from contextlib import contextmanager
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import backup, backup_index, recovery
from UltimateBackupForFusion.baseline import Baseline
from tests.test_assembly_archive import archive_bytes, design, CHILD, LEAF, ROOT
from tests.test_export_checks import step, AP214, AP242


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'import_baseline.py'
NOTE = 'AP242 wireframe from the saved sketch.'
HEADER = ['Project', 'Folder', 'Design', 'Version', 'Native format', 'Native path from Fusion Backups',
          'Member inside parent F3Z', 'STEP AP242 path from Fusion Backups', 'Fusion version ID',
          'Native archive SHA-256', 'STEP AP242 SHA-256']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CatchUp(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / 'Backups'
        self.source = self.root / 'Catch-up'
        self.source.mkdir(parents=True)
        self.inventory = self.root.parent / 'inventory.jsonl'
        self.baseline = self.root / 'backup_baseline.json'
        self.manifest = self.source / 'SHA256SUMS'
        self.index = self.source / 'Backup index.csv'
        self.report = self.source / 'backup.json'
        self.package = self.root / 'First' / 'assembly.f3z'
        self.package.parent.mkdir()
        self.objects = [design(1, ROOT, 'assembly.f3d', [2]), design(2, CHILD, 'part.f3d', [3]),
                        design(3, LEAF, 'pin.f3d', [])]
        self.part = dict(id='part', version_id=CHILD, version_number=1, extension='f3d', name='Part')
        self.assembly = dict(id='assembly', version_id=ROOT, version_number=3, extension='f3d', name='Assembly')
        self.sketch = dict(id='sketch', version_id='sketch?version=2', version_number=2, extension='f3d', name='Sketch')
        self.files = [self.assembly, self.part, self.sketch]
        self.events = [
            dict(event='start', hub='hub'),
            dict(event='projects', projects=[['project', 'Workshop']]),
            dict(event='folder', project_id='project', folder_id='folder', parts=['Workshop'], files=self.files),
            dict(event='finished', projects=1, folders=1, total=3, issues=[]),
            dict(event='preserved')
        ]
        data = archive_bytes({'Manifest.dat': b'manifest', 'Properties.dat': b'data'})
        self.contents = {item['relativePath']: data for item in self.objects}
        self.contents['Manifest.json'] = json.dumps({'root': 'assembly.f3d'})
        self.write_archive()
        self.native = self.source / 'Sketch.f3d'
        self.native.write_bytes(data)
        self.rows = []
        for item, label, path, member in [(self.assembly, 'F3Z', self.package, ''),
                                           (self.part, 'Inside parent F3Z', self.package, 'part.f3d'),
                                           (self.sketch, 'F3D', self.native, '')]:
            output = path.parent / (item['name'] + '.AP242.step')
            output.write_bytes(step(AP242))
            self.rows.append(['Workshop', '', item['name'], item['version_number'], label,
                              path.relative_to(self.root).as_posix(), member, output.relative_to(self.root).as_posix(),
                              item['version_id'], digest(path), digest(output)])
        self.step = output
        added = dict(**self.sketch, step_representation=NOTE, files={
            name: dict(path=path.name, bytes=path.stat().st_size, sha256=digest(path))
            for name, path in [('step242', self.step), ('f3d', self.native)]
        })
        self.summary = dict(hub_id='hub', projects=1, folders=1, inventory_errors=[], active_saved_designs=3,
                            covered_designs=3, uncovered_designs=0, ap242_coverage=3, excluded_by_extension={},
                            native_coverage={'F3D': 1, 'F3Z': 1, 'Inside parent F3Z': 1}, index=self.index.name,
                            added_designs=1, designs=[added])
        self.save()

    def write_archive(self, current_version=3):
        graph = dict(rootIds=[1], designObjects=self.objects)
        description = dict(designGraphs=[graph], currentVersion=current_version)
        self.contents['DesignDescription.json'] = json.dumps(dict(designDescription=description))
        self.package.write_bytes(archive_bytes(self.contents))

    def save(self):
        self.inventory.write_text(''.join(json.dumps(event) + '\n' for event in self.events), encoding='utf-8')
        with self.index.open('w', newline='', encoding='utf-8-sig') as stream:
            csv.writer(stream).writerows([HEADER] + self.rows)
        self.report.write_text(json.dumps(self.summary), encoding='utf-8')
        self.manifest.write_text(''.join(f'{digest(path)}  {path.name}\n'
                                         for path in [self.index, self.report, self.native, self.step]), encoding='utf-8')
        self.checksum = digest(self.manifest)

    def invoke(self):
        return subprocess.run([sys.executable, '-B', str(SCRIPT), str(self.source), str(self.inventory), self.checksum],
                              cwd=self.root.parent, text=True, capture_output=True)

    def rejected(self):
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn('error:', result.stderr)
        self.assertFalse(self.baseline.exists())

    def publish(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertNotIn(str(self.root), self.baseline.read_text(encoding='utf-8'))
        return Baseline(self.root, 'hub')

    @contextmanager
    def archive_reads(self, on_read=None):
        """Observe each digest stream separately from reads of the ZIP directory."""
        reads = []

        def observe(frame, event, method):
            if event == 'c_return' and method.__name__ == 'read' and frame.f_globals is vars(recovery):
                stream = method.__self__
                if stream.name == str(self.package) and stream not in reads:
                    reads.append(stream)
                    if on_read:
                        on_read()

        previous = sys.getprofile()
        sys.setprofile(observe)
        try:
            yield reads
        finally:
            sys.setprofile(previous)

    def archive_run(self, stamp):
        directory = self.root / stamp
        directory.mkdir()
        folder = dict(name='Root', files=[self.assembly, self.part], subfolders=[])
        project = dict(name='Workshop', folders=[folder], ancestors=[])
        analysis = dict(timestamp=stamp, projects=[project], hub_id='hub', total_files=2,
                        selected_formats=['fusion'], changed_only=True, cancelled=False, errors=[])
        backup.write_report(directory, 'analysis', stamp, analysis)
        return recovery.RunProgress.start(directory, stamp)

    def test_checkpoint_and_imported_child_share_one_archive_read(self):
        source = self.archive_run('20261221_123456')
        target = source.targets[0]
        destination = Path(target['base_path'] + '.f3z')
        destination.parent.mkdir()
        self.package = self.package.rename(destination)
        source.verified(1, target, 'f3z', self.package)
        for row in self.rows[:2]:
            row[5] = self.package.relative_to(self.root).as_posix()
        self.save()
        self.publish()
        run = self.archive_run('20261222_123456')

        with self.archive_reads() as reads:
            for index, target in enumerate(run.targets, 1):
                pending, matches = run.remaining(index, target)
                self.assertEqual(pending, [])
                self.assertEqual(matches['f3z']['path'], str(self.package))

        self.assertEqual(len(reads), 1)

    def test_matching_and_indexing_each_hash_a_shared_archive_once(self):
        self.publish()
        stamp = '20261222_123456'
        run = self.archive_run(stamp)
        directory = run.directory

        with self.archive_reads() as reads:
            exports = []
            for index, target in enumerate(run.targets, 1):
                pending, formats = run.remaining(index, target)
                self.assertEqual(pending, [])
                exports.append(dict(status=backup.export_status(formats), formats=formats))
            matching = len(reads)
            results = backup.report_results(stamp, 2, exports)
            backup_index.write(run, results)
            indexing = len(reads) - matching
            resumed = recovery.RunProgress.resume(directory, 'hub')
            self.assertEqual(resumed.remaining(1, resumed.targets[0])[0], [])

        self.assertEqual((matching, indexing, len(reads) - matching - indexing), (1, 1, 1))
        report = json.loads((directory / results['index']).read_bytes())
        self.assertEqual(report['total_reused'], 2)
        self.assertEqual(report['exports'][1]['formats']['fusion']['member'], 'part.f3d')

    def test_archive_changed_while_hashing_cannot_supply_a_match(self):
        copies = self.publish()
        damaged = self.package.read_bytes().replace(b'manifest', b'MANIFEST', 1)

        with self.archive_reads(lambda: self.package.write_bytes(damaged)) as reads:
            self.assertIsNone(copies.find(self.assembly, 'fusion'))

        self.assertEqual(len(reads), 1)
        self.assertIsNone(copies.find(self.part, 'fusion'))

    def test_cached_parent_still_requires_the_exact_member_and_hash(self):
        copies = self.publish()
        self.assertEqual(copies.find(self.assembly, 'fusion')[0], 'f3z')
        member = copies.records['part']['fusion']
        for key, wrong in [('member', 'pin.f3d'), ('sha256', '0' * 64)]:
            with self.subTest(key=key):
                original = member[key]
                member[key] = wrong
                self.assertIsNone(copies.find(self.part, 'fusion'))
                member[key] = original

    def test_editing_or_replacing_a_parent_invalidates_its_digest(self):
        copies = self.publish()
        original = self.package.read_bytes()
        damaged = original.replace(b'manifest', b'MANIFEST', 1)
        self.assertNotEqual(original, damaged)
        for path in [self.package, self.package.with_name('replacement.f3z')]:
            with self.subTest(path=path.name):
                self.package.write_bytes(original)
                self.assertEqual(copies.find(self.assembly, 'fusion')[0], 'f3z')
                info = self.package.stat()
                path.write_bytes(damaged)
                if path != self.package or os.name != 'nt':
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                if path != self.package:
                    path.replace(self.package)
                self.assertIsNone(copies.find(self.part, 'fusion'))

    def test_only_the_exact_design_version_and_selection_match_after_a_move(self):
        self.assertFalse(Baseline(self.root, 'hub'))
        self.publish()
        moved = self.root.rename(self.root.parent / 'Moved')
        self.assertFalse(Baseline(moved, 'other'))
        copies = Baseline(moved, 'hub')
        self.assertTrue(copies)
        for update in [{'id': 'other'}, {'version_id': 'later'}, {'id': 'pin', 'version_id': LEAF}]:
            self.assertIsNone(copies.find({**self.part, **update}, 'fusion'))
        self.assertIsNone(copies.find(self.part, 'step'))
        self.assertIsNone(copies.find(self.part, 'obj'))
        name, outcome = copies.find(dict(self.part, name='Moved'), 'fusion')
        parent = moved / 'First' / self.package.name
        self.assertEqual(name, 'f3z')
        self.assertEqual(outcome, dict(path=str(parent), files={parent.name: digest(parent)}, member='part.f3d',
                                       success=True, reused=True, bytes=parent.stat().st_size))
        self.assertNotIn('member', copies.find(self.assembly, 'fusion')[1])
        self.assertEqual(copies.find(self.sketch, 'fusion')[0], 'f3d')
        self.assertEqual(copies.find(self.sketch, 'step242')[1]['note'], NOTE)
        self.assertNotIn('note', copies.find(self.sketch, 'fusion')[1])

    def test_existing_baseline_is_never_replaced(self):
        self.baseline.write_bytes(b'keep')
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.baseline.read_bytes(), b'keep')
        self.assertFalse(Baseline(self.root, 'hub'))

    def test_edited_identities_and_paths_cannot_reuse_another_design(self):
        self.publish()
        snapshot = self.baseline.read_bytes()
        for original, changed in [(b'sketch?version=2', b'sketch?version=3'), (b'"part"', b'"post"'),
                                  (b'First/assembly', b'Other/assembly')]:
            with self.subTest(original=original):
                self.assertIn(original, snapshot)
                self.baseline.write_bytes(snapshot.replace(original, changed))
                self.assertFalse(Baseline(self.root, 'hub'))

    def test_manifest_digest_and_both_metadata_checksums_must_match(self):
        for path in (self.manifest, self.index, self.report):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b' ')
                self.rejected()
                path.write_bytes(original)

    def test_hub_counts_and_unique_identities_must_agree(self):
        for record, key, altered in [(self.events[0], 'hub', 'other'), (self.summary, 'covered_designs', 2),
                                      (self.part, 'id', 'sketch'), (self.assembly, 'version_id', CHILD),
                                      (self.rows[0], 8, CHILD), (self.rows[1], 3, 5),
                                      (self.summary, 'inventory_errors', ['denied'])]:
            with self.subTest(key=key):
                original = record[key]
                record[key] = altered
                self.save()
                self.rejected()
                record[key] = original

    def test_wrong_member_or_version_is_rejected_even_with_matching_archive_hashes(self):
        for field, value in [('relativePath', 'missing.f3d'), ('about', LEAF), ('version', 4),
                             ('downloadAs', 'other.f3d'), ('contentType', 'step')]:
            with self.subTest(field=field):
                original = self.objects[1][field]
                self.objects[1][field] = value
                self.reject_archive()
                self.objects[1][field] = original

    def test_member_must_be_a_complete_design_before_publication(self):
        self.contents['part.f3d'] = archive_bytes({'Manifest.dat': b'partial'})
        self.reject_archive()

    def reject_standalone(self, data):
        self.native.write_bytes(data)
        self.rows[2][9] = digest(self.native)
        self.summary['designs'][0]['files']['f3d'].update(sha256=digest(self.native), bytes=self.native.stat().st_size)
        self.save()
        self.rejected()

    def test_matching_checksums_cannot_make_junk_a_standalone_design(self):
        self.reject_standalone(b'junk')

    def test_standalone_design_needs_both_design_markers(self):
        self.reject_standalone(archive_bytes({'Properties.dat': b'data'}))

    def reject_archive(self, current_version=3):
        self.write_archive(current_version)
        for row in self.rows:
            if row[5] == self.package.relative_to(self.root).as_posix():
                row[9] = digest(self.package)
        self.save()
        self.rejected()

    def test_junk_root_disqualifies_the_entire_package(self):
        self.contents['assembly.f3d'] = b'junk'
        self.reject_archive()

    def test_missing_transitive_design_disqualifies_the_package(self):
        del self.contents['pin.f3d']
        self.reject_archive()

    def test_verified_parent_still_requires_exact_member_and_hash_for_each_row(self):
        for column, value in [(6, 'pin.f3d'), (9, '0' * 64)]:
            with self.subTest(column=column):
                original = self.rows[1][column]
                self.rows[1][column] = value
                self.save()
                self.rejected()
                self.rows[1][column] = original

    def test_duplicate_graph_identity_disqualifies_the_package(self):
        self.objects[2]['id'] = 2
        self.reject_archive()

    def test_dangling_reference_disqualifies_the_package(self):
        self.objects[1]['references'] = [dict(type='XREF', ids=[99])]
        self.reject_archive()

    def test_disagreeing_root_version_disqualifies_the_package(self):
        self.reject_archive(current_version=4)

    def test_member_only_import_checks_the_entire_package_without_adding_the_root(self):
        self.files.remove(self.assembly)
        del self.rows[0]
        self.events[3]['total'] = 2
        self.summary.update(active_saved_designs=2, covered_designs=2, ap242_coverage=2)
        del self.summary['native_coverage']['F3Z']
        self.save()
        copies = self.publish()
        self.assertIsNone(copies.find(self.assembly, 'fusion'))
        self.assertEqual(copies.find(self.part, 'fusion')[1]['member'], 'part.f3d')
        self.baseline.unlink()
        del self.contents['pin.f3d']
        self.reject_archive()

    def test_report_must_describe_the_actual_catch_up_exports(self):
        addition = self.summary['designs'][0]
        addition['files']['f3z'] = addition['files'].pop('f3d')
        self.save()
        self.rejected()

    def test_mislabelled_step_is_rejected_even_when_the_recorded_digest_matches(self):
        path = self.root / self.rows[0][7]
        path.write_bytes(step(AP214))
        self.rows[0][10] = digest(path)
        self.save()
        self.rejected()

    def test_paths_must_stay_inside_the_backup_and_use_the_selected_protocol(self):
        for path in ['../Backups/First/Assembly.AP242.step', 'First/../First/Assembly.AP242.step',
                     r'First\Assembly.AP242.step', str(self.root / self.rows[0][7]), self.rows[1][7]]:
            with self.subTest(path=path):
                self.rows[0][7] = path
                self.save()
                self.rejected()

    def test_normalized_filenames_cannot_supply_two_separate_exports(self):
        for row, label in zip(self.rows, ('Café', 'Cafe\u0301')):
            row[7] = f'First/{label}.AP242.step'
            (self.root / row[7]).write_bytes(step(AP242))
        self.save()
        self.rejected()

    def test_dotfile_cannot_bypass_archive_validation(self):
        self.package.with_name('.f3z').write_bytes(self.package.read_bytes())
        self.rows[1][5] = 'First/.f3z'
        self.rows[1][6] = 'pin.f3d'
        self.save()
        self.rejected()

    def test_missing_or_changed_files_disqualify_only_the_affected_choices(self):
        original = self.package.read_bytes()
        self.package.write_bytes(original + b'damaged')
        self.rejected()
        self.package.write_bytes(original)
        copies = self.publish()
        self.package.write_bytes(original + b'damaged')
        self.step.unlink()
        self.assertIsNone(copies.find(self.part, 'fusion'))
        self.assertIsNone(copies.find(self.assembly, 'fusion'))
        self.assertIsNone(copies.find(self.sketch, 'step242'))
        self.assertEqual(copies.find(self.part, 'step242')[0], 'step242')

    def test_redirected_folder_is_refused_during_import_and_reuse(self):
        copies = self.publish()
        self.assertEqual(copies.find(self.assembly, 'fusion')[0], 'f3z')
        self.baseline.unlink()
        outside = self.package.parent.rename(self.root.parent / 'Outside')
        try:
            self.package.parent.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows requires link creation privileges or Developer Mode.')
            raise
        self.assertIsNone(copies.find(self.part, 'fusion'))
        self.rejected()
