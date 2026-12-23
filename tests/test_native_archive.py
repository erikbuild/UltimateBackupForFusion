# ABOUTME: Builds drawing, electronics and library packages with real nested ZIP members.
# ABOUTME: Checks saved links, document types and PDF cross-references before publication.

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tests.test_assembly_archive import archive_bytes, design, CHILD, LEAF, ROOT
from UltimateBackupForFusion import assembly_archive, native_archive


def document(asset, **files):
    return archive_bytes({'Manifest.dat': b'manifest', 'Properties.dat': b'properties',
                          f'{asset}[Active]/Manifest.dat': b'asset', **files})


def native(identity, version, filename, children):
    item = design(identity, version, filename, children)
    item['contentType'] = filename.split('.')[-1]
    if item['contentType'] == 'f2d':
        item['references'][0]['type'] = 'DERIVED'
    return item


class NativeArchive(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'package.f3z'
        self.objects = [native(1, ROOT, 'project.fprj', [2, 3]),
                        native(2, CHILD, 'first.fsch', []),
                        native(3, LEAF, 'second.fbrd', [])]
        self.files = {'project.fprj': document('Electronics Design Document Asset'),
                      'first.fsch': document('Schematic Document Asset'),
                      'second.fbrd': document('PCB Document Asset')}
        self.children = {CHILD: 'fsch', LEAF: 'fbrd'}

    def write_archive(self):
        graph = dict(rootIds=[1], designObjects=self.objects)
        description = dict(currentVersion='3', designGraphs=[graph])
        self.files['DesignDescription.json'] = json.dumps(dict(designDescription=description))
        self.files.setdefault('Manifest.json', json.dumps(dict(root=self.objects[0]['relativePath'])))
        self.path.write_bytes(archive_bytes(self.files))

    def test_electronics_tracks_each_direct_child_by_version(self):
        self.write_archive()
        self.assertEqual(native_archive.verify_archive(self.path, 'fprj', ROOT, self.children),
                         {CHILD: 'first.fsch', LEAF: 'second.fbrd'})
        with self.assertRaisesRegex(ValueError, 'Invalid embedded design'):
            assembly_archive.verify_archive(self.path, ROOT, {(ROOT, CHILD), (ROOT, LEAF)})

    def test_reused_project_recovers_only_the_verified_root_links(self):
        self.write_archive()
        self.assertEqual(native_archive.verify_archive(self.path, 'fprj', ROOT, None),
                         {CHILD: 'first.fsch', LEAF: 'second.fbrd'})
        with self.assertRaisesRegex(ValueError, 'root'):
            native_archive.verify_archive(self.path, 'fprj', ROOT + '0', None)

        self.objects[0]['references'] = []
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'links'):
            native_archive.verify_archive(self.path, 'fprj', ROOT, None)

    def test_reused_project_cannot_claim_a_model_as_a_board(self):
        self.objects[2] = design(3, LEAF, 'second.f3d', [])
        del self.files['second.fbrd']
        self.files['second.f3d'] = document('FusionAssetName')
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'links'):
            native_archive.verify_archive(self.path, 'fprj', ROOT, None)

    def test_project_can_have_two_schematics(self):
        self.objects[2] = native(3, LEAF, 'other.fsch', [])
        del self.files['second.fbrd']
        self.files['other.fsch'] = self.files['first.fsch']
        self.write_archive()
        self.assertEqual(native_archive.verify_archive(self.path, 'fprj', ROOT, {CHILD: 'fsch', LEAF: 'fsch'}),
                         {CHILD: 'first.fsch', LEAF: 'other.fsch'})

    def drawing_with_assembly(self):
        self.objects = [native(1, ROOT, 'page.f2d', [2]), design(2, CHILD, 'model.f3d', [3]),
                        design(3, LEAF, 'bolt.f3d', [])]
        self.files = {'page.f2d': document('Documentation'), 'model.f3d': document('FusionAssetName'),
                      'bolt.f3d': document('FusionAssetName')}
        self.write_archive()

    def test_drawing_checks_derived_link_and_nested_assembly(self):
        self.drawing_with_assembly()
        with self.assertRaisesRegex(ValueError, 'nested'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'})
        with self.assertRaisesRegex(ValueError, 'links'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, None, {(CHILD, LEAF)})
        self.objects[0]['references'][0]['type'] = 'XREF'
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'DERIVED'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'})
        self.objects[0]['references'][0]['type'] = 'DERIVED'
        self.objects[1]['references'][0]['ids'] = [5]
        self.objects[1]['references'][0]['relationships'] = [{'id': 5}]
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'reference'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'})

    def test_drawing_rejects_invented_and_missing_model_links(self):
        self.drawing_with_assembly()
        links = {(CHILD, LEAF)}
        self.assertEqual(native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'}, links),
                         {CHILD: 'model.f3d'})
        for wrong in (set(), {(CHILD, LEAF + '0')}):
            with self.assertRaisesRegex(ValueError, 'nested'):
                native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'}, wrong)
        self.objects[1]['references'][0]['type'] = 'BOGUS'
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'reference type'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'}, links)
        self.objects[1]['references'] = []
        self.objects.pop()
        del self.files['bolt.f3d']
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'nested'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'}, links)
        self.assertEqual(native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'}, set()),
                         {CHILD: 'model.f3d'})

    def test_wrong_root_or_child_type_and_unexpected_versions_fail(self):
        self.write_archive()
        for ext, version, children, message in [
            ('f2d', ROOT, self.children, 'root'),
            ('f3d', ROOT, self.children, 'root'),
            ('fprj', ROOT + '0', self.children, 'root'),
            ('fprj', ROOT, {CHILD: 'fsch'}, 'links'),
            ('fprj', ROOT, {CHILD: 'fbrd', LEAF: 'fsch'}, 'links'),
            ('fprj', ROOT, {CHILD: 'fsch', LEAF + '0': 'fbrd'}, 'links'),
        ]:
            with self.subTest(children=children, version=version), self.assertRaisesRegex(ValueError, message):
                native_archive.verify_archive(self.path, ext, version, children)

    def test_shared_graph_reading_keeps_assembly_version_mandatory(self):
        self.objects = [design(1, ROOT, 'model.f3d', [2]), design(2, CHILD, 'bolt.f3d', [])]
        self.files = {'model.f3d': document('FusionAssetName'), 'bolt.f3d': document('FusionAssetName')}
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'root'):
            assembly_archive.verify_archive(self.path, None, {(ROOT, CHILD)})

    def test_cycles_and_disconnected_objects_fail(self):
        self.objects = [native(1, ROOT, 'page.f2d', [2]), design(2, CHILD, 'model.f3d', [3]),
                        design(3, LEAF, 'bolt.f3d', [2])]
        self.files = {'page.f2d': document('Documentation'), 'model.f3d': document('FusionAssetName'),
                      'bolt.f3d': document('FusionAssetName')}
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'cycle'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'})

        self.objects[1]['references'] = []
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'Disconnected'):
            native_archive.verify_archive(self.path, 'f2d', ROOT, {CHILD: 'f3d'})

    def test_unexpected_nested_document_type_fails(self):
        self.objects[1]['references'] = [{'ids': [4], 'type': 'XREF'}]
        self.objects.append(native(4, LEAF + '1', 'third.fprj', []))
        self.files['third.fprj'] = self.files['project.fprj']
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'nested'):
            native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)

    def test_graph_integrity(self):
        ref = self.objects[0]['references'][0]
        for item, key, value, message in [
            (ref, 'type', 'DERIVED', 'XREF'),
            (ref, 'relationships', [{'id': 2}], 'relationships'),
            (self.objects[1], 'id', 3, 'Duplicate'),
            (self.objects[1], 'version', 99, 'Invalid embedded design'),
            (self.objects[1], 'contentType', 'fbrd', 'Invalid embedded design'),
            (self.objects[1], 'downloadAs', 'wrong.fsch', 'Conflicting download name'),
            (self.objects[1], 'about', LEAF, 'Duplicate'),
        ]:
            with self.subTest(value=value):
                original = item[key]
                item[key] = value
                self.write_archive()
                item[key] = original
                with self.assertRaisesRegex(ValueError, message):
                    native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)

        self.files['Manifest.json'] = '{"root":"wrong","root":"project.fprj"}'
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'Duplicate field'):
            native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)

    def test_unsafe_extra_and_missing_members(self):
        for name, message in [('../hidden', 'Unsafe'), ('FIRST.FSCH', 'Unsafe'), ('orphan.fbrd', 'unlisted')]:
            with self.subTest(name=name):
                self.files[name] = self.files['second.fbrd']
                self.write_archive()
                del self.files[name]
                with self.assertRaisesRegex(ValueError, message):
                    native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)
        del self.files['first.fsch']
        self.write_archive()
        with self.assertRaisesRegex(ValueError, 'first.fsch'):
            native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)

    def test_outer_crc_does_not_mask_corrupt_inner_files_or_wrong_asset(self):
        corrupt = self.files['first.fsch'].replace(b'properties', b'corruption')
        for data, message in [
            (corrupt, 'damaged'),
            (self.files['second.fbrd'], 'Schematic Document Asset'),
            (archive_bytes({'Manifest.dat': b'm'}), 'Properties.dat'),
            (document('Schematic Document Asset', **{'../hidden': b'pass'}), 'Unsafe'),
        ]:
            with self.subTest(message=message):
                self.files['first.fsch'] = data
                self.write_archive()
                with self.assertRaisesRegex(ValueError, message):
                    native_archive.verify_archive(self.path, 'fprj', ROOT, self.children)

    def test_external_symlinks_fail_for_all_three_formats(self):
        self.write_archive()
        for suffix, verifier, args in [
            ('f3z', native_archive.verify_archive, ['fprj', ROOT, self.children]),
            ('pdf', native_archive.verify_pdf, []),
            ('flbr', native_archive.verify_library, [])
        ]:
            link = self.path.with_name('link.' + suffix)
            try:
                link.symlink_to(self.path)
            except OSError as error:
                if getattr(error, 'winerror', None) == 1314:
                    self.skipTest('Windows requires link creation privileges or Developer Mode.')
                raise
            with self.subTest(suffix=suffix), self.assertRaisesRegex(OSError, 'regular'):
                verifier(link, *args)

    def test_library_requires_fusion_markers_and_one_eagle_library(self):
        path = self.path.with_suffix('.flbr')
        name = 'Library Document Asset[Active]/electron.BlobParts/ExtFile.id.lbr'
        xml = b'<eagle><drawing><library><packages/></library></drawing></eagle>'
        path.write_bytes(document('Library Document Asset', **{name: xml}))
        self.assertEqual(native_archive.verify_library(path), path.stat().st_size)

        for data, message in [
            (document('Library Document Asset'), 'library'),
            (document('Library Document Asset', **{name: xml, name + '.lbr': xml}), 'library'),
            (document('Library Document Asset', **{name: b'<eagle/>'}), 'library'),
            (document('Library Document Asset', **{name: b'<eagle>'}), 'library'),
            (archive_bytes({name: xml}), 'Manifest.dat'),
        ]:
            with self.subTest(size=len(data)):
                path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, message):
                    native_archive.verify_library(path)

    def test_pdf_checks_header_end_and_cross_reference_position(self):
        path = self.path.with_suffix('.pdf')
        header = b'%PDF-1.7\n'
        table = b'xref\n0 1\n0000000000 65535 f\r\ntrailer\n<< /Size 1 >>\n'
        stream = b'8 0 obj\n<< /Type /XRef /Length 0 >>\nstream\nendstream\nendobj\n'
        trailer = b'startxref\n9\n%%EOF\n'
        for body in (table, stream):
            path.write_bytes(header + body + trailer)
            self.assertEqual(native_archive.verify_pdf(path), path.stat().st_size)
        for data in [b'not a PDF', header + trailer, header + table, header + table + trailer[:-4],
                     header + table + trailer.replace(b'9', b'999'), header + stream.replace(b'XRef', b'Page') + trailer]:
            with self.subTest(size=len(data)):
                path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, 'PDF'):
                    native_archive.verify_pdf(path)
