# ABOUTME: Checks the backup format choices, defaults and cloud labels.
# ABOUTME: Verifies per-format filenames and rejects unknown export types.
import unittest

from UltimateBackupForFusion.export_formats import FORMATS, output_suffix


class BackupFormats(unittest.TestCase):
    def test_archive_and_step_variants_lead_the_dialog(self):
        self.assertEqual(list(FORMATS), [
            'fusion', 'step242', 'step', '3mf', 'ipt', 'dwg', 'dxf', 'fbx',
            'iges', 'obj', 'sat', 'skp', 'smt', 'stl', 'usdz'
        ])
        self.assertEqual([key for key, item in FORMATS.items() if item.default], ['fusion', 'step242'])
        self.assertIn('F3D', FORMATS['fusion'].label)
        self.assertIn('F3Z', FORMATS['fusion'].label)
        self.assertIn('STEP (AP242)', FORMATS['step242'].label)
        self.assertIn('PMI', FORMATS['step242'].tooltip)
        self.assertIn('STEP (AP214)', FORMATS['step'].label)
        self.assertIn('CAD exchange', FORMATS['step'].label)

    def test_cloud_formats_are_identified_before_selection(self):
        cloud = {'ipt', 'dwg', 'dxf', 'fbx', 'skp'}
        self.assertEqual({key for key, item in FORMATS.items() if item.cloud}, cloud)
        self.assertEqual({key for key, item in FORMATS.items() if 'cloud' in item.label.lower()}, cloud)
        self.assertIn('online', FORMATS['fusion'].tooltip)
        for name in cloud:
            self.assertIn(name.upper(), FORMATS[name].label)
            self.assertNotIn(') (', FORMATS[name].label)

    def test_actual_formats_have_distinct_output_names(self):
        self.assertEqual(output_suffix('step242'), '.AP242.step')
        self.assertEqual(output_suffix('step'), '.AP214.step')
        self.assertEqual(output_suffix('iges'), '.igs')
        for name in ('f3d', 'f3z', '3mf', 'ipt', 'dwg', 'dxf', 'fbx', 'obj', 'sat', 'skp', 'smt', 'stl', 'usdz'):
            with self.subTest(name=name):
                self.assertEqual(output_suffix(name), '.' + name)

    def test_output_requires_a_known_concrete_format(self):
        for name in ('fusion', 'other', '', '../stl', r'..\step', '.step', 'step/../part'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'format'):
                output_suffix(name)
