# ABOUTME: Checks local backup and recovery on a disposable solid inside Fusion.
# ABOUTME: Optionally exports an Autodesk sample to verify document ownership.
import importlib.util
import json
import math
import sys
import tempfile
import traceback
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest import TestCase

import adsk.core
import adsk.fusion


@contextmanager
def backup_command():
    """Load the checkout without sharing modules with a running add-in."""
    root = Path(__file__).resolve().parents[2]
    name = '_FusionBackupCheckAddin'
    spec = importlib.util.spec_from_file_location(
        name, root / 'UltimateFusionBackup.py', submodule_search_locations=[str(root)]
    )
    package = importlib.util.module_from_spec(spec)
    try:
        sys.modules[name] = package
        spec.loader.exec_module(package)
        yield package.commands.backupCommand
    finally:
        for key in list(sys.modules):
            if key == name or key.startswith(name + '.'):
                del sys.modules[key]


def close_fixture(document):
    if document.isValid and not document.close(False):
        raise RuntimeError('Fusion could not close the test document')


def restore_document(document):
    # Fusion can replace its empty startup tab when the first saved file opens.
    if document.isValid:
        document.activate()


def check_files(base, formats, exports):
    check = TestCase()
    check.assertCountEqual(exports, formats)
    sizes = {}
    for extension in formats:
        output = exports[extension]
        check.assertTrue(output['success'], output)
        path = base.with_suffix('.' + extension)
        check.assertEqual(Path(output['path']), path)
        sizes[extension] = path.stat().st_size
        check.assertGreater(sizes[extension], 0)
        check.assertEqual(output['bytes'], sizes[extension])

    step = base.with_suffix('.step').read_bytes().strip()
    check.assertTrue(step.startswith(b'ISO-10303-21;'))
    check.assertTrue(step.endswith(b'END-ISO-10303-21;'))
    return sizes


def check_exports(app, entry, result):
    check = TestCase()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as documents:
        source = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        documents.callback(close_fixture, source)
        design = adsk.fusion.Design.cast(source.products.itemByProductType('DesignProductType'))
        root = design.rootComponent
        sketch = root.sketches.add(root.xYConstructionPlane)
        sketch.sketchCurves.sketchLines.addTwoPointRectangle(
            adsk.core.Point3D.create(0, 0, 0), adsk.core.Point3D.create(1, 2, 0)
        )
        root.features.extrudeFeatures.addSimple(
            sketch.profiles.item(0), adsk.core.ValueInput.createByReal(3),
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation
        )

        base = Path(folder) / 'Test solid'
        formats = ['f3d', 'step', 'stl']
        exports = entry.export_design(design, str(base), formats)
        result['sizes'] = check_files(base, formats, exports)
        stl = base.with_suffix('.stl').read_bytes()
        triangles = int.from_bytes(stl[80:84], 'little')
        check.assertGreater(triangles, 0)
        check.assertEqual(len(stl), 84 + 50 * triangles)

        options = app.importManager.createFusionArchiveImportOptions(str(base.with_suffix('.f3d')))
        restored = app.importManager.importToNewDocument(options)
        check.assertIsNotNone(restored)
        documents.callback(close_fixture, restored)
        restored_design = adsk.fusion.Design.cast(restored.products.itemByProductType('DesignProductType'))
        bodies = restored_design.rootComponent.bRepBodies
        check.assertEqual(bodies.count, 1)
        result['volume_cm3'] = bodies.item(0).volume
        check.assertTrue(math.isclose(result['volume_cm3'], 6.0, rel_tol=1e-6), result)


def check_cloud_design(app, entry, result):
    """Exercise the read-only 02-2D Strategies sample with and without an open tab."""
    check = TestCase()
    sample = app.data.findFileById('urn:adsk.wipprod:fs.file:vf.KoBHzV4mTOiNvFStiBwpzA?version=1')
    check.assertIsNotNone(sample, 'Autodesk sample is unavailable')
    check.assertEqual(entry.folder_path(sample.parentFolder)[-2:], ['API-Samples', 'Models'])
    settings = {
        'scope': 'folder', 'selected_folder': sample.parentFolder.id,
        'hub_id': app.data.activeHub.id, 'timestamp': 'check'
    }
    progress = app.userInterface.createProgressDialog()
    progress.show('Checking backup selection', 'Reading Autodesk samples', 0, 100)
    try:
        roots = list(entry.selected_roots(settings))
        inventory = entry.analyze_backup_scope(roots, settings['timestamp'], progress)
        unavailable = app.data.dataProjects.itemById('missing-project')
        check.assertIsNone(unavailable)
        partial = entry.analyze_backup_scope([(unavailable, None), *roots], settings['timestamp'], progress)
        check.assertEqual(partial['projects'], inventory['projects'])
        check.assertEqual(len(partial['errors']), 1)
        check.assertIn('Cannot read project 1', partial['errors'][0])
        with tempfile.TemporaryDirectory() as destination:
            cancelled = entry.perform_backup(
                {**inventory, 'cancelled': True},
                {**settings, 'directory': destination, 'formats': ['f3d']}, progress
            )
            check.assertEqual(cancelled['status'], 'cancelled')
            check.assertEqual(cancelled['total_unprocessed'], inventory['total_files'])
            check.assertFalse(list(Path(destination).iterdir()))
    finally:
        progress.hide()
    check.assertEqual(inventory['errors'], [])
    check.assertEqual(len(inventory['projects']), 1)
    project = inventory['projects'][0]
    folder = project['folders'][0]
    check.assertEqual(folder['id'], sample.parentFolder.id)
    check.assertCountEqual(
        [item['version_id'] for item in folder['files']],
        [item.versionId for item in sample.parentFolder.dataFiles.asArray()]
    )
    check.assertEqual(inventory['total_files'], folder['file_count'])
    # Limit both exports to the pinned sample in the actual folder inventory.
    folder['files'] = [item for item in folder['files'] if item['id'] == sample.id]
    check.assertEqual(len(folder['files']), 1)
    check.assertEqual(folder['files'][0]['version_id'], sample.versionId)
    folder['subfolders'] = []
    folder['file_count'] = project['file_count'] = inventory['total_files'] = 1
    original = app.activeDocument
    initial = list(app.documents)
    existing = next((doc for doc in initial if doc.isSaved and doc.dataFile.id == sample.id), None)
    formats = ['f3d', 'step']

    def export(directory):
        directory.mkdir()
        run_settings = {**settings, 'directory': str(directory), 'formats': formats}
        check.assertEqual(app.activeDocument, original)
        progress.show('Checking sample backup', 'Exporting Autodesk sample', 0, 100)
        try:
            entry.create_pre_export_report(inventory, run_settings)
            report = entry.perform_backup(inventory, run_settings, progress)
            path = entry.create_post_export_report(report, run_settings)
        finally:
            progress.hide()
        check.assertEqual(app.activeDocument, original)
        check.assertEqual(json.loads(Path(path).read_text(encoding='utf-8')), report)
        check.assertEqual(report['status'], 'complete', report)
        check.assertEqual(report['total_successful'], 1)
        check.assertEqual(len(report['exports']), 1)
        outcome = report['exports'][0]
        check.assertEqual(outcome['status'], 'success', outcome)
        check.assertFalse(outcome.get('close_error'), outcome)
        check.assertEqual(outcome['id'], sample.id)
        check.assertEqual(outcome['version_id'], sample.versionId)
        check.assertEqual(outcome['version_number'], sample.versionNumber)
        check.assertEqual(outcome['file'], sample.name)
        check.assertEqual(outcome['project'], sample.parentProject.name)
        check.assertEqual(outcome['folder'], '/'.join(project['ancestors']))
        base = directory.joinpath(sample.parentProject.name, *project['ancestors'], f'{sample.name}_check')
        result['sizes'][directory.name] = check_files(base, formats, outcome['formats'])

    with tempfile.TemporaryDirectory() as destination, ExitStack() as documents:
        if existing is None:
            export(Path(destination) / 'closed')
            check.assertFalse(any(d.isSaved and d.dataFile.id == sample.id for d in app.documents))
            existing = app.documents.open(sample)
            check.assertIsNotNone(existing)
            documents.callback(close_fixture, existing)
            original.activate()
        check.assertFalse(existing.isModified, 'The sample has unsaved edits')
        check.assertEqual(existing.dataFile.versionId, sample.versionId)
        before = list(app.documents)
        export(Path(destination) / 'open')
        check.assertTrue(existing.isValid)
        check.assertFalse(existing.isModified)
        check.assertCountEqual(list(app.documents), before)
    check.assertFalse(any(doc.isValid and doc not in initial and doc.isSaved for doc in app.documents))


def check_linked_design(sample):
    """Check archive reporting even when the destination blocks the exchange export."""
    check = TestCase()
    check.assertTrue(sample.hasChildReferences)
    with backup_command() as entry, tempfile.TemporaryDirectory() as directory:
        blocked = Path(directory) / 'occupied'
        blocked.touch()
        target = {
            'name': sample.name, 'id': sample.id, 'version_id': sample.versionId,
            'version_number': sample.versionNumber, 'extension': sample.fileExtension.lower(),
            'project': sample.parentProject.name, 'folder': sample.parentFolder.name,
            'base_path': str(blocked / 'assembly')
        }
        for formats in (['f3d'], ['f3d', 'step']):
            outcome = entry.export_file(target, formats)
            check.assertEqual(outcome['status'], 'failed')
            check.assertTrue(outcome['formats'].get('f3d', {}).get('requires_f3z'), outcome)
            check.assertEqual('error' in outcome, 'step' in formats)


def run(context):
    app = adsk.core.Application.get()
    original = app.activeDocument
    report = Path(tempfile.gettempdir()) / 'FusionBackupCheck.json'
    result = {'passed': False, 'sizes': {}}
    try:
        with ExitStack() as stack:
            if original:
                stack.callback(restore_document, original)
            entry = stack.enter_context(backup_command())
            if context == 'cloud':
                unsaved = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
                stack.callback(close_fixture, unsaved)
                design = adsk.fusion.Design.cast(unsaved.products.itemByProductType('DesignProductType'))
                root = design.rootComponent
                sketch = root.sketches.add(root.xYConstructionPlane)
                sketch.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(), 1)
                check_cloud_design(app, entry, result)
                TestCase().assertTrue(unsaved.isValid and unsaved.isModified)
                TestCase().assertEqual(sketch.sketchCurves.sketchCircles.count, 1)
            else:
                check_exports(app, entry, result)
        result['passed'] = True
    except Exception:
        result['traceback'] = traceback.format_exc()
    report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    outcome = 'PASS' if result['passed'] else 'FAIL'
    app.log(f'FusionBackupCheck {outcome} - {report}')
