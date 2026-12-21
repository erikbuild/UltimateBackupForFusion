# ABOUTME: Exercises format checks on valid, mislabeled and incomplete design exports.
# ABOUTME: Distinguishes STEP protocols and verifies package contents and integrity.

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from UltimateBackupForFusion.export_checks import verify_format


AP214 = b'AUTOMOTIVE_DESIGN { 1 0 10303 214 3 1 1 }'
AP242 = b'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 2 1 4 }'


def step(schema):
    return (b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('part; O''Brien'), '2;1');\n"
            b"FILE_NAME('test', '', (''), (''), '', '', '');\nFILE_SCHEMA (('" + schema +
            b"'));\nENDSEC;\nDATA;\n#1=POINT('part');\nENDSEC;\nEND-ISO-10303-21;\n")


class ExportChecks(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'design.step'

    def test_step_cannot_be_relabelled_as_another_protocol(self):
        for schema, correct, wrong, expected in [
            (AP242, 'step242', 'step', 'AP214'), (AP214, 'step', 'step242', 'AP242')
        ]:
            with self.subTest(schema=schema):
                self.path.write_bytes(step(schema))
                verify_format(self.path, correct)
                with self.assertRaisesRegex(OSError, expected):
                    verify_format(self.path, wrong)

    def test_step_requires_a_single_matching_header_schema_and_complete_exchange(self):
        valid = step(AP242)
        schema = b"FILE_SCHEMA (('" + AP242 + b"'));"
        quoted = schema.replace(b"'", b"''")
        for data in [
            valid[1:], valid[:-5], valid.replace(b'ENDSEC;\nEND-', b'END-'),
            valid.replace(b"#1=POINT('part');", b''), valid.replace(b'ISO-10303-21;', b'/*invalid*/ISO-10303-21;', 1),
            valid.replace(schema, b'/*' + schema + b'*/'),
            step(AP214).replace(b'test', quoted),
            valid.replace(schema, b'').replace(b'DATA;', b'DATA;' + schema),
            valid.replace(schema, schema + schema), valid.replace(AP242, AP242 + b'_wrong'),
            b'ISO-10303-21;HEADER;',
            valid.replace(b'10303 442', b'10303 214'), step(b'CONFIG_CONTROL_DESIGN')
        ]:
            with self.subTest(data=data), self.assertRaisesRegex(OSError, 'AP242'):
                self.path.write_bytes(data)
                verify_format(self.path, 'step242')

    def test_local_formats_require_distinct_signatures_and_complete_records(self):
        model = b'700 0 1 0  \n30 Autodesk Translation Framework\nbody $1 #\n'
        start = b' ' * 72 + b'S      1\n'
        end = b'S      1G      1D      2P      1' + b' ' * 40 + b'T      1\n'
        for name, data in [
            ('iges', start + end), ('sat', model + b'End-of-ACIS-data '),
            ('smt', model + b'End-of-ASM-data '),
            ('obj', b'# Mesh\nv 1 0 0\nv 0 0 0\nv 0 1 0\nf 1/1/1 2/2/2 3/3/3\n# 1 groups\n')
        ]:
            with self.subTest(name=name):
                self.path.write_bytes(data)
                verify_format(self.path, name)
                for damaged in (data[:len(data)//2], b'wrong format'):
                    self.path.write_bytes(damaged)
                    with self.assertRaisesRegex(OSError, name.upper()):
                        verify_format(self.path, name)

    def test_sat_and_smt_are_not_interchangeable(self):
        self.path.write_bytes(b'700 0 1 0\nbody $1 #\nEnd-of-ACIS-data ')
        with self.assertRaisesRegex(OSError, 'SMT'):
            verify_format(self.path, 'smt')

    def test_missing_mesh_geometry_or_incomplete_iges_terminator(self):
        for name, data in [
            ('obj', b'v 1 2 3\nf '), ('obj', b'v broken\nf 1 2 3\n'), ('obj', b'v a b c\nf 1 2 3\n'),
            ('iges', b' ' * 72 + b'S      1\nT      1'),
            ('iges', b' ' * 72 + b'X      1\nS      1G      1D      2P      1' + b' ' * 40 + b'T      1\n')
        ]:
            with self.subTest(name=name), self.assertRaisesRegex(OSError, name.upper()):
                self.path.write_bytes(data)
                verify_format(self.path, name)

    def write_package(self, files):
        with ZipFile(self.path, 'w') as package:
            for name, value in files.items():
                package.writestr(name, value)

    def test_mesh_packages_require_a_model_and_intact_members(self):
        for name, files in [
            ('3mf', {'3D/3dmodel.model': b'<?xml version="1.0"?><model unit="millimeter"></model>',
                     '[Content_Types].xml': b'<Types/>', '_rels/.rels': b'<Relationships/>'}),
            ('usdz', {'model.usdc': b'PXR-USDC\x00\x08\x00\x00'})
        ]:
            with self.subTest(name=name):
                self.write_package({**files, 'preview.png': b'picture'})
                verify_format(self.path, name)
                damaged = self.path.read_bytes().replace(b'picture', b'corrupt')
                self.path.write_bytes(damaged)
                with self.assertRaisesRegex(OSError, name.upper()):
                    verify_format(self.path, name)
                for member in files:
                    for value in (None, b'', b'wrong format'):
                        content = files.copy()
                        if value is None:
                            del content[member]
                        else:
                            content[member] = value
                        self.write_package(content)
                        with self.subTest(member=member, value=value), self.assertRaisesRegex(OSError, name.upper()):
                            verify_format(self.path, name)

    def test_packaged_models_reject_ambiguous_and_unsafe_members(self):
        link = ZipInfo('texture.png')
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        for member in (link, 'MODEL.usdc', 'C:/texture.png', r'assets\texture.png', '../texture.png'):
            with self.subTest(member=member):
                self.write_package({'model.usdc': b'PXR-USDC\x00\x08\x00\x00', member: b'PXR-USDC\x00\x08\x00\x00'})
                with self.assertRaisesRegex(OSError, 'USDZ'):
                    verify_format(self.path, 'usdz')

    def test_autocad_formats_require_their_own_trailer(self):
        header = bytes(range(108))
        dwg = b'AC1027'.ljust(128, b'\x00') + header + b'body' + header
        self.path.write_bytes(dwg.replace(header, bytes(108)))
        with self.assertRaisesRegex(OSError, 'DWG'):
            verify_format(self.path, 'dwg')
        dxf = b'  0\r\nSECTION\r\n  2\r\nHEADER\r\n  0\r\nENDSEC\r\n  0\r\nEOF\r\n'
        for name, data in [('dwg', dwg), ('dxf', dxf)]:
            self.path.write_bytes(data)
            verify_format(self.path, name)
            for damaged in (data.lstrip()[1:], data[:-7]):
                with self.subTest(name=name), self.assertRaisesRegex(OSError, name.upper()):
                    self.path.write_bytes(damaged)
                    verify_format(self.path, name)

    def test_binary_scene_files_require_identifying_records(self):
        fbx = (b'Kaydara FBX Binary  \x00\x1a\x00' + b'\x20\x1c\x00\x00' + b'FBXHeaderExtension'
               + b'\x20\x1c\x00\x00' + bytes(120) + bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b'))
        skp = (b'\xff\xfe\xff\x0e' + 'SketchUp Model'.encode('utf-16le') + b'CVersionMap'
               + 'CSketchUpModel'.encode('utf-16le') + bytes(4096) + b'\x01\x00\x00\x00\x00')
        self.path.write_bytes(fbx[:23] + b'\x00' * 4 + fbx[27:])
        with self.assertRaisesRegex(OSError, 'FBX'):
            verify_format(self.path, 'fbx')
        self.path.write_bytes(skp[:90] + skp[-16:])
        with self.assertRaisesRegex(OSError, 'SKP'):
            verify_format(self.path, 'skp')
        for name, data in [('fbx', fbx), ('skp', skp)]:
            with self.subTest(name=name):
                self.path.write_bytes(data)
                verify_format(self.path, name)
                for damaged in (data[1:], data[:48], data[:len(data)//2], data[:-1]):
                    self.path.write_bytes(damaged)
                    with self.assertRaisesRegex(OSError, name.upper()):
                        verify_format(self.path, name)

    def inventor_part(self):
        part = bytearray(2048)
        part[:8] = bytes.fromhex('d0cf11e0a1b11ae1')
        part[30] = 9
        part[44] = 1
        part[48] = 1
        part[512:1024] = bytes.fromhex('fdffffff feffffff feffffff') + b'\xff' * 500
        part[1024:1044] = 'Root Entry'.encode('utf-16le')
        part[1104:1120] = bytes.fromhex('90b4294db249d01193c37e0706000000')
        return part

    def test_inventor_part_or_package_requires_inventor_document_class(self):
        self.path = self.path.with_suffix('.ipt')
        part = self.inventor_part()
        self.path.write_bytes(part)
        verify_format(self.path, 'ipt')
        for damaged in (part[:-1], part[:-512], part[:1024], part + b'x', part.replace(b'\x90\xb4', b'xx')):
            self.path.write_bytes(damaged)
            with self.assertRaisesRegex(OSError, 'IPT'):
                verify_format(self.path, 'ipt')
        self.path = self.path.with_suffix('.inventor.zip')
        self.write_package({'components/one.ipt': part})
        verify_format(self.path, 'ipt')
        for files in [{'one.ipt': b'not a part'}, {'readme': b'data'}, {'../one.ipt': part},
                      {'one.ipt': part, 'two.ipt': b'broken'}]:
            self.write_package(files)
            with self.assertRaisesRegex(OSError, 'IPT'):
                verify_format(self.path, 'ipt')

    def test_extended_inventor_allocation_table_points_into_the_file(self):
        # A 110th FAT location lives in the first DIFAT sector outside the header.
        part = self.inventor_part()
        part[44] = 110
        part[68] = 2
        part[72] = 1
        part[1536:1540] = (3).to_bytes(4, 'little')
        part.extend(bytes.fromhex('feffffff feffffff') + b'\xff' * 504)
        self.path = self.path.with_suffix('.ipt')
        with self.path.open('wb') as stream:
            stream.write(part)
            stream.truncate((1 + 109 * 128 + 2) * 512)
        verify_format(self.path, 'ipt')
        with self.path.open('r+b') as stream:
            stream.truncate(self.path.stat().st_size - 512)
        with self.assertRaisesRegex(OSError, 'IPT'):
            verify_format(self.path, 'ipt')

    def test_unknown_format_is_not_validated_as_generic_data(self):
        self.path.write_bytes(step(AP214))
        with self.assertRaisesRegex(OSError, 'Unknown'):
            verify_format(self.path, 'other')
