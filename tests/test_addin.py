# ABOUTME: Checks the files Fusion needs to discover Ultimate Backup for Fusion.
# ABOUTME: Validates the package name, script, manifest and icon together.
import json
from pathlib import Path
import unittest


class FusionInstallation(unittest.TestCase):
    def test_addin_has_a_matching_manifest_and_entry_point(self):
        root = Path(__file__).resolve().parents[1]
        manifest, = root.glob('*.manifest')
        self.assertEqual(manifest.stem, 'UltimateBackupForFusion')
        self.assertTrue(manifest.with_suffix('.py').is_file())
        settings = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertEqual(settings['autodeskProduct'], 'Fusion')
        self.assertEqual(settings['type'], 'addin')
        self.assertTrue((root / settings['iconFilename']).is_file())

    def test_host_check_has_a_matching_script_package(self):
        folder = Path(__file__).resolve().parent / 'UltimateBackupForFusionCheck'
        manifest = folder / (folder.name + '.manifest')
        script = manifest.with_suffix('.py')
        self.assertTrue(folder.is_dir(), folder)
        self.assertTrue(manifest.is_file(), manifest)
        self.assertTrue(script.is_file(), script)
        settings = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertEqual(settings['autodeskProduct'], 'Fusion')
        self.assertEqual(settings['type'], 'script')
        self.assertEqual(settings['scriptType'], 'python')
