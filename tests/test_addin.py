# ABOUTME: Checks the files Fusion needs to discover Ultimate Backup for Fusion.
# ABOUTME: Validates the package name, script, manifest and icon together.
import hashlib
import json
from modulefinder import ModuleFinder
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ADDIN = ROOT / 'UltimateBackupForFusion'


class FusionInstallation(unittest.TestCase):
    def test_install_folder_includes_the_project_license_and_grant(self):
        license_text = (ROOT / 'LICENSE').read_bytes()
        # https://www.gnu.org/licenses/gpl-3.0.txt, allowing for Git's Windows checkout settings.
        self.assertEqual(hashlib.sha256(license_text.replace(b'\r\n', b'\n')).hexdigest(),
                         '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986')
        self.assertEqual((ADDIN / 'LICENSE').read_bytes(), license_text)
        self.assertIn('GPL-3.0-or-later', (ADDIN / 'NOTICE').read_text(encoding='utf-8'))
        for module in ('UltimateBackupForFusion.py', 'commands/__init__.py', 'config.py', 'events.py'):
            with self.subTest(module=module):
                self.assertIn('# SPDX-License-Identifier: GPL-3.0-or-later',
                              (ADDIN / module).read_text(encoding='utf-8').splitlines()[:3])

    def test_run_backup_icons_match_their_ribbon_sizes(self):
        icons = ADDIN / 'commands' / 'backupCommand' / 'resources'
        for name, size in [('16x16', 16), ('16x16@2x', 32), ('32x32', 32), ('32x32@2x', 64), ('64x64', 64)]:
            with self.subTest(name=name):
                data = (icons / f'{name}.png').read_bytes()
                self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(data[16:24], size.to_bytes(4, 'big') * 2)
                self.assertEqual(data[25], 6, 'Expected a transparent RGBA icon')

    def test_addin_has_a_matching_manifest_and_entry_point(self):
        self.assertFalse(list(ROOT.glob('*.manifest')))
        self.assertFalse((ROOT / 'UltimateBackupForFusion.py').exists())
        manifest, = ADDIN.glob('*.manifest')
        self.assertEqual(manifest.stem, ADDIN.name)
        self.assertTrue(manifest.with_suffix('.py').is_file())
        settings = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertEqual(settings['autodeskProduct'], 'Fusion')
        self.assertEqual(settings['type'], 'addin')
        self.assertEqual(settings['version'], '1.3.1')
        icon = ET.parse(ADDIN / settings['iconFilename']).getroot()
        self.assertEqual(icon.tag, '{http://www.w3.org/2000/svg}svg')
        self.assertTrue(icon.findall('.//{*}path'))
        self.assertFalse(icon.findall('.//{*}image'))

    def test_button_stays_on_utilities_until_someone_turns_the_panel_option_on(self):
        settings = json.loads((ADDIN / 'config.json').read_text(encoding='utf-8'))
        self.assertEqual(settings, {'use_custom_panel': False, 'panel_id': 'CustomPlugins_Panel',
                                    'panel_name': 'ERIKBUILD'})

    def test_install_folder_is_self_contained(self):
        with TemporaryDirectory() as destination:
            installed = shutil.copytree(
                ADDIN, Path(destination) / ADDIN.name,
                ignore=shutil.ignore_patterns('__pycache__', '.vscode'),
            )
            self.assertEqual({p.name for p in installed.iterdir() if p.is_dir()}, {'commands'})
            for module in (
                'commands/__init__.py',
                'commands/backupCommand/__init__.py',
                'commands/backupCommand/entry.py',
                'events.py',
            ):
                with self.subTest(module=module):
                    self.assertTrue((installed / module).is_file(), module)
            probe = """
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
from UltimateBackupForFusion import assembly_archive, backup, backup_paths, cloud_export, config, export_checks, export_formats
assert config.ADDIN_NAME == 'UltimateBackupForFusion'
assert backup.design_formats(['fusion'], linked=True) == ['f3z']
assert len(export_formats.FORMATS) == 15
"""
            result = subprocess.run([sys.executable, '-I', '-B', '-c', probe], cwd=destination,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, '')

            # Fusion loads the entry script as a package. ModuleFinder needs
            # explicit package files to trace its imports without executing adsk.
            shutil.copyfile(installed / (installed.name + '.py'), installed / '__init__.py')
            finder = ModuleFinder(path=[destination])
            finder.import_hook(installed.name)
            self.assertIn(f'{installed.name}.commands.backupCommand.entry', finder.modules)
            self.assertIn(f'{installed.name}.events', finder.modules)
            self.assertEqual([m for m in finder.any_missing() if m.startswith(installed.name + '.')], [])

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
        spec = runpy.run_path(str(script))['addin_spec']()
        self.assertEqual(Path(spec.origin), ADDIN / 'UltimateBackupForFusion.py')
        self.assertEqual(spec.submodule_search_locations, [str(ADDIN)])
