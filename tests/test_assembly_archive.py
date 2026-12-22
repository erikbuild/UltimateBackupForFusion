# ABOUTME: Builds linked Fusion archives with nested designs and versioned references.
# ABOUTME: Checks that only complete archives matching the selected assembly pass verification.

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from UltimateBackupForFusion import backup_paths
from UltimateBackupForFusion.assembly_archive import verify_archive


ROOT = 'urn:adsk.wipprod:fs.file:vf.assembly?version=3'
CHILD = 'urn:adsk.wipprod:fs.file:vf.part?version=1'
LEAF = 'urn:adsk.wipprod:fs.file:vf.pin?version=1'
REFERENCES = {(ROOT, CHILD), (CHILD, LEAF)}


def archive_bytes(contents):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
    return stream.getvalue()


def design(identity, version, name, children):
    return {
        'id': identity, 'about': version, 'version': int(version.split('=')[-1]),
        'relativePath': name, 'downloadAs': name, 'contentType': 'f3d',
        'references': [{'type': 'XREF', 'ids': children,
                        'relationships': [{'id': child} for child in children]}] if children else []
    }


class AssemblyArchive(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'assembly.f3z'
        self.objects = [
            design(2, CHILD, 'part.f3d', [3]),
            design(1, ROOT, 'assembly.f3d', [2]),
            design(3, LEAF, 'pin.f3d', [])
        ]
        self.graph = {'rootIds': [1], 'designObjects': self.objects}
        self.description = {'currentVersion': '3', 'designGraphs': [self.graph]}
        self.files = {item['relativePath']: archive_bytes({
            'Manifest.dat': b'manifest', 'Properties.dat': b'properties'
        }) for item in self.objects}
        self.files['Manifest.json'] = json.dumps({'root': 'assembly.f3d'})

    def write_archive(self):
        self.files['DesignDescription.json'] = json.dumps({'designDescription': self.description})
        self.path.write_bytes(archive_bytes(self.files))

    def test_slash_in_saved_name_delivers_a_nested_archive(self):
        root = self.path.parent
        self.path = root / 'frame' / 'left.f3z'
        requests = []

        def deliver(command):
            requests.append(command)
            self.write_archive()

        archive = backup_paths.download_archive(root, 'frame/left', deliver, lambda: False, timeout=0)
        self.assertEqual(requests, [f'data.fileExport f3z "{root}"'])
        self.assertEqual(archive, self.path)
        self.assertEqual(verify_archive(archive, ROOT, REFERENCES), self.path.stat().st_size)

    def test_valid_nested_assembly_with_unlinked_files_returns_size(self):
        self.objects.append(design(5, LEAF + '0', 'spare.f3d', []))
        self.files['spare.f3d'] = self.files['pin.f3d']
        self.objects.append({'id': 4, 'about': '', 'relativePath': 'pim.zip',
                             'contentType': 'application/pim.autodesk.fusion360', 'references': []})
        self.files['pim.zip'] = archive_bytes({'item.json': b'{}'})
        self.write_archive()

        self.assertEqual(verify_archive(self.path, ROOT, REFERENCES), self.path.stat().st_size)

    def test_metadata_zip_cannot_replace_a_linked_design(self):
        del self.files['pin.f3d']
        self.objects[2].update(relativePath='pim.zip', downloadAs='pim.zip',
                               contentType='application/pim.autodesk.fusion360')
        self.files['pim.zip'] = archive_bytes({'info.json': b'{}'})
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_zipped_fusion_reference_requires_the_recorded_links_and_design_metadata(self):
        name = 'pin.zip.f3d'
        self.objects[2].update(relativePath=name, downloadAs=name, contentType='zip')
        self.files[name] = self.files.pop('pin.f3d')
        self.write_archive()
        self.assertEqual(verify_archive(self.path, ROOT, REFERENCES), self.path.stat().st_size)
        with self.assertRaisesRegex(ValueError, 'links do not match'):
            verify_archive(self.path, ROOT, {(ROOT, CHILD)})

        for marker in ('Manifest.dat', 'Properties.dat'):
            with self.subTest(marker=marker):
                self.files[name] = archive_bytes({'Manifest.dat': b'm', 'Properties.dat': b'p', marker: b''})
                self.write_archive()
                with self.assertRaisesRegex(ValueError, 'Missing design data'):
                    verify_archive(self.path, ROOT, REFERENCES)

    def test_zip_content_type_alone_cannot_describe_a_design(self):
        self.objects[2]['contentType'] = 'zip'
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'Invalid embedded design.*type.*zip'):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_unsupported_types_do_not_become_designs_through_the_filename(self):
        design_bytes = self.files.pop('pin.f3d')
        for label, name in [('application/zip', 'pin.zip.f3d'), ('ZIP', 'pin.zip.f3d'),
                            (None, 'pin.zip.f3d'), ('step', 'pin.step.f3d'), ('step', 'pin.f3d')]:
            with self.subTest(label=label, name=name):
                self.objects[2].update(contentType=label, relativePath=name, downloadAs=name)
                self.files[name] = design_bytes
                self.write_archive()
                with self.assertRaisesRegex(ValueError, 'Invalid embedded design'):
                    verify_archive(self.path, ROOT, REFERENCES)
                del self.files[name]

    def test_zip_label_still_requires_both_design_markers_at_the_member_root(self):
        name = 'pin.zip.f3d'
        self.objects[2].update(contentType='zip', relativePath=name, downloadAs=name)
        del self.files['pin.f3d']
        for files, missing in [({'readme.txt': b'plain zip'}, 'Manifest.dat'),
                               ({'nested/Manifest.dat': b'm', 'nested/Properties.dat': b'p'}, 'Manifest.dat'),
                               ({'Manifest.dat': b'm'}, 'Properties.dat')]:
            with self.subTest(files=list(files)):
                self.files[name] = archive_bytes(files)
                self.write_archive()
                with self.assertRaisesRegex(ValueError, missing):
                    verify_archive(self.path, ROOT, REFERENCES)

    def test_metadata_zip_cannot_be_the_graph_root(self):
        del self.files['assembly.f3d']
        self.objects[1].update(relativePath='pim.zip', downloadAs='pim.zip', references=[],
                               contentType='application/pim.autodesk.fusion360')
        self.files['pim.zip'] = archive_bytes({'info.json': b'{}'})
        self.files['Manifest.json'] = json.dumps({'root': 'pim.zip'})
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, {(CHILD, LEAF)})

    def test_disconnected_links_do_not_make_the_root_an_assembly(self):
        self.objects[1]['references'] = []
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, {(CHILD, LEAF)})

    def test_wrong_root_version_missing_extra_or_reparented_links_fail(self):
        self.write_archive()
        for root, edges in [(ROOT + '0', REFERENCES), (ROOT, {(ROOT, CHILD)}),
                            (ROOT, REFERENCES | {(ROOT, LEAF)}),
                            (ROOT, {(ROOT, CHILD), (ROOT, LEAF)}),
                            (ROOT, {(ROOT, CHILD), (CHILD, LEAF + '0')})]:
            with self.subTest(root=root, edges=edges), self.assertRaises(ValueError):
                verify_archive(self.path, root, edges)

    def test_inconsistent_metadata_fails(self):
        for mapping, key, value in [
            (self.description, 'designGraphs', [self.graph, self.graph]),
            (self.description, 'currentVersion', '2'),
            (self.graph, 'rootIds', [True]),
            (self.graph, 'rootIds', [2]), (self.graph, 'rootIds', [1, 2]),
            (self.objects[0], 'id', 2.0), (self.objects[0], 'version', '1'),
            (self.objects[0], 'id', 1), (self.objects[0], 'version', 9),
            (self.objects[0], 'downloadAs', 'pin.f3d'),
            (self.objects[0]['references'][0], 'ids', [3.0]),
            (self.objects[0]['references'][0], 'ids', [9]),
            (self.objects[0]['references'][0], 'relationships', [{'id': 1}]),
            (self.files, 'Manifest.json', '{"root":"pin.f3d"}'),
            (self.files, 'Manifest.json', '{"root":"pin.f3d","root":"assembly.f3d"}'),
            (self.files, 'Manifest.json', 'broken')
        ]:
            with self.subTest(key=key, value=value):
                original = mapping[key]
                mapping[key] = value
                self.write_archive()
                mapping[key] = original
                with self.assertRaises(ValueError):
                    verify_archive(self.path, ROOT, REFERENCES)

    def test_missing_or_corrupt_design_fails_even_with_valid_outer_crc(self):
        corrupt = self.files.pop('pin.f3d').replace(b'properties', b'corruption')
        for data in [None, b'broken', archive_bytes({'other': b'contents'}), corrupt]:
            if data is not None:
                self.files['pin.f3d'] = data
            self.write_archive()
            with self.subTest(data=data), self.assertRaises(ValueError):
                verify_archive(self.path, ROOT, REFERENCES)

    def test_unsafe_or_misnamed_design_fails_even_if_member_exists(self):
        for name in ['../pin.f3d', r'..\pin.f3d', '/pin.f3d', 'C:pin.f3d', 'pin.zip', 'part.f3d']:
            self.objects[2].update(relativePath=name, downloadAs=name)
            self.files[name] = self.files['pin.f3d']
            self.write_archive()
            del self.files[name]
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_archive(self.path, ROOT, REFERENCES)

    def test_symlink_fails(self):
        self.write_archive()
        link = self.path.with_name('link.f3z')
        try:
            link.symlink_to(self.path)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows requires link creation privileges or Developer Mode.')
            raise
        with self.assertRaises(OSError):
            verify_archive(link, ROOT, REFERENCES)

    def test_truncated_archive_fails(self):
        self.write_archive()
        self.path.write_bytes(self.path.read_bytes()[:-10])
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_invalid_metadata_package_fails(self):
        self.objects.append({'id': 4, 'about': '', 'relativePath': 'pim.zip',
                             'contentType': 'application/pim.autodesk.fusion360', 'references': []})
        self.files['pim.zip'] = b'broken'
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_case_colliding_member_and_damaged_outer_crc_fail(self):
        self.files['PIN.f3d'] = self.files['pin.f3d']
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)
        del self.files['PIN.f3d']
        self.files['extra.txt'] = b'unlinked'
        self.write_archive()
        self.path.write_bytes(self.path.read_bytes().replace(b'unlinked', b'damaged!'))
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_duplicate_version_with_distinct_id_and_path_fails(self):
        self.objects.append(design(4, LEAF, 'copy.f3d', []))
        self.files['copy.f3d'] = self.files['pin.f3d']
        self.write_archive()
        with self.assertRaises(ValueError):
            verify_archive(self.path, ROOT, REFERENCES)

    def test_unlisted_embedded_archives_still_require_valid_contents(self):
        for name in ('unlinked.f3d', 'pim.zip'):
            self.files[name] = b'broken'
            self.write_archive()
            del self.files[name]
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_archive(self.path, ROOT, REFERENCES)
