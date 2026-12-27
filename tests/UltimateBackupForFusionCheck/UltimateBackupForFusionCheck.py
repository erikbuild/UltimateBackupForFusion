# ABOUTME: Checks local backup and recovery on a disposable solid inside Fusion.
# ABOUTME: Optionally exports an Autodesk sample to verify document ownership.
import importlib.util
import json
import math
import shutil
import struct
import sys
import tempfile
import traceback
from contextlib import ExitStack, contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile


STAMP = '20261221_123456'
ADDIN = Path(__file__).resolve().parents[2] / 'UltimateBackupForFusion'


def addin_spec(root=ADDIN):
    """Locate the installable package without starting Fusion."""
    return importlib.util.spec_from_file_location(
        '_UltimateBackupForFusionCheckAddin', root / 'UltimateBackupForFusion.py',
        submodule_search_locations=[str(root)]
    )


@contextmanager
def backup_command(root=ADDIN):
    """Load the checkout or a copy of it without sharing modules with a running add-in."""
    spec = addin_spec(root)
    name = spec.name
    package = importlib.util.module_from_spec(spec)
    try:
        sys.modules[name] = package
        spec.loader.exec_module(package)
        TestCase().assertEqual(package.commands.backup.CMD_NAME, 'Run Backup')
        yield package.commands.backup
    finally:
        for key in list(sys.modules):
            if key == name or key.startswith(name + '.'):
                del sys.modules[key]


def application():
    import adsk.core
    return adsk.core.Application.get()


def check_events():
    """Verify that each callback lives as long as its registration scope."""
    import adsk
    import time
    from uuid import uuid4

    check = TestCase()
    app = application()
    with backup_command() as entry:
        event_id = 'UltimateBackupCheck_' + uuid4().hex
        event = app.registerCustomEvent(event_id)
        check.assertIsNotNone(event)
        handlers = []
        received = []

        def deliver(label):
            app.fireCustomEvent(event_id, label)
            deadline = time.monotonic() + 5
            while ('command', label) not in received and time.monotonic() < deadline:
                adsk.doEvents()
            check.assertIn(('command', label), received)

        try:
            entry.events.add_handler(event, lambda args: received.append(('addin', args.additionalInfo)))
            entry.events.add_handler(event, lambda args: received.append(('command', args.additionalInfo)),
                                    local_handlers=handlers)
            deliver('running')
            entry.events.clear_handlers()
            deliver('stopped')
            check.assertCountEqual(received, [('addin', 'running'), ('command', 'running'), ('command', 'stopped')])
        finally:
            entry.events.clear_handlers()
            handlers.clear()
            app.unregisterCustomEvent(event_id)
    print('PASS - backup event lifetimes')


def check_ribbon(running=True):
    """Check the Design ribbon after starting or stopping the add-in."""
    check = TestCase()
    ui = application().userInterface
    workspace = ui.workspaces.itemById('FusionSolidEnvironment')
    tab = workspace.toolbarTabs.itemById('ToolsTab')
    panels = tab.toolbarPanels
    command_id = 'erikbuild_UltimateBackupForFusion_backupCmd'
    panel_id = f'{command_id}_panel'
    # A tab can retain an invalid collection slot after a panel is deleted.
    matches = [panel for panel in workspace.toolbarPanels if panel.controls.itemById(command_id)]
    if not running:
        check.assertNotEqual(ui.activeCommand, command_id, 'Run Backup stayed open after shutdown')
        check.assertEqual(matches, [])
        check.assertIsNone(workspace.toolbarPanels.itemById(panel_id))
        check.assertIsNone(ui.commandDefinitions.itemById(command_id))
        print('PASS - Run Backup removed')
        return

    check.assertEqual([panel.name for panel in matches], ['Ultimate Backup'])
    panel = panels.itemById(panel_id)
    check.assertIsNotNone(panel)
    check.assertEqual(matches[0].id, panel.id)
    add_ins = panels.itemById('SolidScriptsAddinsPanel')
    check.assertEqual(panel.indexWithinTab(tab.id), add_ins.indexWithinTab(tab.id) + 1)
    button = panel.controls.itemById(command_id)
    check.assertEqual(button.commandDefinition.name, 'Run Backup')
    check.assertTrue(button.isPromoted)
    check.assertTrue(button.isPromotedByDefault)
    print('PASS - Run Backup on Utilities')


def check_format_dialog(inputs, additional=()):
    """Check the visible choices and retained selection after collapsing More formats."""
    check = TestCase()
    primary = inputs.itemById('format_group')
    more = inputs.itemById('more_formats')
    check.assertTrue(primary.isExpanded)
    check.assertFalse(more.isExpanded)
    categories = inputs.itemById('non_models')
    check.assertEqual(categories.name, 'Include non-model files')
    check.assertFalse(categories.isExpanded)
    check.assertEqual([(i.id, i.value) for i in categories.children], [
        ('format_original', False), ('format_drawing', False),
        ('format_electronics', False), ('format_library', False)])
    option = inputs.itemById('changed_only')
    check.assertIsNotNone(option)
    check.assertEqual(option.name, 'Backup only if changed')
    check.assertFalse(option.isFullWidth, 'Fusion hides the label on a full-width checkbox')
    check.assertTrue(option.isVisible)
    check.assertFalse(option.value)
    hint = inputs.itemById('history_hint')
    check.assertFalse(hint.isVisible)
    check.assertEqual(hint.numRows, 1)
    check.assertIn('Keep earlier folders together', hint.text)
    check.assertEqual([(i.id, i.value) for i in primary.children],
                      [('format_fusion', True), ('format_step242', True), ('format_step', False)])
    check.assertEqual(more.children.count, 12)
    check.assertEqual([i.id for i in more.children if i.value], ['format_' + name for name in additional])
    summary = inputs.itemById('more_selected')
    check.assertIsNotNone(summary)
    check.assertEqual(summary.isVisible, bool(additional))
    for name in additional:
        check.assertIn(name.upper(), summary.text)
    print('PASS - backup format selection')


def check_resume_dialog(inputs):
    """Inspect the live dialog after selecting Resume interrupted backup."""
    check = TestCase()
    scope = inputs.itemById('scope_dropdown')
    check.assertEqual(scope.selectedItem.index, 3)
    check.assertEqual(scope.selectedItem.name, 'Resume interrupted backup')
    check.assertEqual(scope.parentCommand.okButtonText, 'Back up')
    check.assertTrue(inputs.itemById('resume_hint').isVisible)
    check.assertFalse(inputs.itemById('changed_only').isVisible)
    check.assertFalse(inputs.itemById('history_hint').isVisible)
    for name in ('format_group', 'more_formats', 'more_selected', 'non_models', 'project_dropdown', 'folder_text', 'folder_button'):
        check.assertFalse(inputs.itemById(name).isVisible, name)
    for name in ('output_group', 'output_text', 'output_button'):
        check.assertTrue(inputs.itemById(name).isVisible, name)
    check.assertTrue(inputs.itemById('output_button').isEnabled)
    print('PASS - resume dialog')


def check_blocked_start():
    """Reserve the command ID and check that a refused start leaves no empty group."""
    check_ribbon(running=False)
    with backup_command() as entry:
        entry.ui.commandDefinitions.addButtonDefinition(entry.CMD_ID, entry.CMD_NAME, 'Reserved for test')
        try:
            with TestCase().assertRaises(RuntimeError):
                entry.start()
            workspace = entry.ui.workspaces.itemById(entry.WORKSPACE_ID)
            TestCase().assertIsNone(workspace.toolbarPanels.itemById(entry.PANEL_ID))
        finally:
            entry.stop()
    print('PASS - blocked start left no group')


def check_button_place():
    """Start a copy of the install folder with each panel setting and find Run Backup on the ribbon."""
    import adsk
    import time

    check_ribbon(running=False)
    check = TestCase()
    ui = application().userInterface
    workspace = ui.workspaces.itemById('FusionSolidEnvironment')
    solid_panels = workspace.toolbarTabs.itemById('SolidTab').toolbarPanels
    command_id = 'erikbuild_UltimateBackupForFusion_backupCmd'
    panel_id = 'UltimateBackupForFusionCheck_panel'

    @contextmanager
    def started(installed):
        with backup_command(installed) as entry:
            try:
                entry.start()
                yield
            finally:
                entry.stop()
        check_ribbon(running=False)

    def let_fusion_take_note():
        """Process events for as long as Fusion needs to act on a changed pin, and longer."""
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            adsk.doEvents()

    def remove_panel():
        panel = workspace.toolbarPanels.itemById(panel_id)
        if panel:
            panel.deleteMe()

    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        # The checkout holds this file while its own button is unpinned.
        installed = Path(shutil.copytree(ADDIN, Path(folder) / ADDIN.name,
                                         ignore=shutil.ignore_patterns('*.unpinned')))
        settings = installed / 'config.json'
        with started(installed):
            check_ribbon()
        for unusable in ('{"use_custom_panel": true,', 'null', '{"use_custom_panel": true, "panel_id": null}', None):
            settings.unlink()
            if unusable:
                settings.write_text(unusable, encoding='utf-8')
            with redirect_stdout(StringIO()) as log, started(installed):
                check_ribbon()
            check.assertIn('toolbar panel selection', log.getvalue(), unusable)

        settings.write_text(json.dumps({'use_custom_panel': True, 'panel_id': panel_id,
                                        'panel_name': 'BACKUP CHECK'}), encoding='utf-8')
        neighbor = ui.commandDefinitions.addButtonDefinition(f'{panel_id}_neighbor', 'Neighbor', 'Another add-in')
        stack.callback(neighbor.deleteMe)
        stack.callback(remove_panel)
        with started(installed):
            panel = solid_panels.itemById(panel_id)
            check.assertIsNotNone(panel, 'The chosen panel is missing from Solid')
            check.assertEqual(panel.name, 'BACKUP CHECK')
            button = panel.controls.itemById(command_id)
            check.assertTrue(button.isPromoted)
            check.assertTrue(button.isPromotedByDefault)
            matches = [found.id for found in workspace.toolbarPanels if found.controls.itemById(command_id)]
            check.assertEqual(matches, [panel_id])
            check.assertIsNone(workspace.toolbarPanels.itemById(f'{command_id}_panel'), 'Empty group on Utilities')
            panel.controls.addCommand(neighbor)
        check.assertEqual([control.id for control in panel.controls], [neighbor.id])
        panel.controls.itemById(neighbor.id).deleteMe()
        with started(installed):
            check.assertIsNotNone(solid_panels.itemById(panel_id).controls.itemById(command_id))
        check.assertIsNone(workspace.toolbarPanels.itemById(panel_id), 'Empty panel left on Solid')

        # Fusion always keeps one button pinned in a panel, so Run Backup can only be unpinned beside another one.
        panel = solid_panels.add(panel_id, 'BACKUP CHECK')
        beside = panel.controls.addCommand(neighbor)
        beside.isPromoted = True
        for pinned in (False, True, False):
            with started(installed):
                panel.controls.itemById(command_id).isPromoted = pinned
            with started(installed):
                let_fusion_take_note()
                button = panel.controls.itemById(command_id)
                check.assertEqual(button.isPromoted, pinned, 'The next start undid what someone did in the toolbar')
                check.assertTrue(button.isPromotedByDefault)
        beside.isPromoted = False  # It has no icon, so Fusion lets it be and forgets the panel's pins.
        let_fusion_take_note()
        beside.deleteMe()
    print('PASS - Run Backup follows config.json and stays as someone pinned it')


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
    suffix = {'step': '.AP214.step', 'step242': '.AP242.step', 'iges': '.igs', 'obj': '_OBJ/mesh.obj'}
    for extension in formats:
        output = exports[extension]
        check.assertTrue(output['success'], output)
        path = Path(str(base) + suffix.get(extension, '.' + extension))
        check.assertEqual(Path(output['path']), path)
        sizes[extension] = path.stat().st_size
        check.assertGreater(sizes[extension], 0)
        check.assertEqual(output['bytes'], sizes[extension])

    for name, schema in [('step', b'AUTOMOTIVE_DESIGN'), ('step242', b'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF')]:
        if name in formats:
            with Path(exports[name]['path']).open('rb') as stream:
                header = stream.read(65536).split(b'ENDSEC;')[0]
            check.assertIn(schema, header)
    return sizes


def check_exports(app, entry, result):
    import adsk.core
    import adsk.fusion

    check = TestCase()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as documents:
        source = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        documents.callback(close_fixture, source)
        design = adsk.fusion.Design.cast(source.products.itemByProductType('DesignProductType'))
        design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        root = design.rootComponent
        sketch = root.sketches.add(root.xYConstructionPlane)
        sketch.sketchCurves.sketchLines.addTwoPointRectangle(
            adsk.core.Point3D.create(0, 0, 0), adsk.core.Point3D.create(1, 2, 0)
        )
        root.features.extrudeFeatures.addSimple(
            sketch.profiles.item(0), adsk.core.ValueInput.createByReal(3),
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation
        )

        base = Path(folder) / 'Test solid.1'
        formats = ['f3d', 'step242', 'step', '3mf', 'iges', 'obj', 'sat', 'smt', 'stl', 'usdz']
        checkpoints = []

        def checkpoint(name, path):
            destination = entry.export_formats.output_path(str(base), name)
            check.assertTrue(path.is_file())
            check.assertTrue(path.parent.name.startswith('.fusion-export-'))
            check.assertEqual(path.name, destination.name)
            check.assertFalse((destination.parent if name == 'obj' else destination).exists())
            checkpoints.append(name)

        exports = entry.export_design(design, str(base), formats, verified=checkpoint)
        check.assertEqual({key: value for key, value in exports.items() if not value['success']}, {})
        check.assertEqual(checkpoints, formats)
        result['sizes'] = check_files(base, formats, exports)

        drawing = dict(project='Workshop', folder='', name='Plan', id='plan', extension='f2d',
                       version_id='plan-v1', version_number=1)
        skipped = entry.export_file(drawing, [], None)
        check.assertEqual(skipped['status'], 'skipped')
        check.assertEqual(skipped['extension'], 'f2d')
        check.assertEqual(skipped['formats'], {})
        solid = dict(status=entry.backup.export_status(exports), formats=exports)
        report = entry.backup.report_results(STAMP, 2, [solid, skipped])
        check.assertEqual(report['status'], 'complete')
        check.assertEqual(report['total_successful'], 1)
        check.assertEqual(report['total_skipped'], 1)

        mesh = Path(exports['obj']['path'])
        check.assertIn(b'mtllib mesh.mtl', mesh.read_bytes())
        check.assertIn(b'newmtl', mesh.with_suffix('.mtl').read_bytes())
        stl = Path(exports['stl']['path']).read_bytes()
        triangles = int.from_bytes(stl[80:84], 'little')
        check.assertGreater(triangles, 0)
        check.assertEqual(len(stl), 84 + 50 * triangles)
        obj_points = [tuple(map(float, line.split()[1:4])) for line in mesh.read_text().splitlines()
                      if line.startswith('v ')]
        stl_points = [struct.unpack_from('<3f', stl, face + offset)
                      for face in range(84, len(stl), 50) for offset in (12, 24, 36)]
        result['mesh_extents_mm'] = {}
        for name, points in [('obj', obj_points), ('stl', stl_points)]:
            extents = [max(axis) - min(axis) for axis in zip(*points)]
            result['mesh_extents_mm'][name] = extents
            check.assertEqual(extents, [10.0, 20.0, 30.0], name)

        result['volume_cm3'] = {}
        for name in ('f3d', 'step242', 'step'):
            factory = (app.importManager.createFusionArchiveImportOptions if name == 'f3d'
                       else app.importManager.createSTEPImportOptions)
            restored = app.importManager.importToNewDocument(factory(exports[name]['path']))
            check.assertIsNotNone(restored)
            documents.callback(close_fixture, restored)
            restored_design = adsk.fusion.Design.cast(restored.products.itemByProductType('DesignProductType'))
            bodies = [body for component in restored_design.allComponents for body in component.bRepBodies]
            check.assertEqual(len(bodies), 1, name)
            result['volume_cm3'][name] = bodies[0].volume
            check.assertTrue(math.isclose(bodies[0].volume, 6.0, rel_tol=1e-6), result)


def select_sample(inventory, sample):
    # Limit both exports to the pinned sample in the actual folder inventory.
    check = TestCase()
    project, = inventory['projects']
    folder, = project['folders']
    check.assertEqual(folder['id'], sample.parentFolder.id)
    folder['files'] = [item for item in folder['files'] if item['version_id'] == sample.versionId]
    check.assertEqual(len(folder['files']), 1)
    check.assertEqual(folder['files'][0]['id'], sample.id)
    folder['subfolders'] = []
    folder['file_count'] = project['file_count'] = inventory['total_files'] = 1


def check_resume(app, entry, inventory, settings, progress):
    """Resume a sample run without a results report and protect edited exports."""
    import adsk.core
    import time

    check = TestCase()
    original = app.activeDocument
    documents = list(app.documents)
    opened = []
    closed = []

    class Opened(adsk.core.DocumentEventHandler):
        def notify(self, args):
            opened.append(time.monotonic())

    class Closed(adsk.core.DocumentEventHandler):
        def notify(self, args):
            closed.append(time.monotonic())

    def check_documents():
        check.assertEqual(app.activeDocument, original)
        check.assertTrue(original.isModified)
        check.assertCountEqual(list(app.documents), documents)

    with tempfile.TemporaryDirectory() as destination, ExitStack() as stack:
        directory = Path(destination) / STAMP
        directory.mkdir()
        run_settings = {**settings, 'directory': str(directory), 'formats': ['fusion', 'step242', 'step']}
        progress.show('Checking resume', 'Exporting Autodesk sample', 0, 100)
        stack.callback(progress.hide)
        entry.create_pre_export_report(inventory, run_settings)
        report = entry.perform_backup(inventory, run_settings, progress)
        check.assertEqual(report['status'], 'complete', report)
        check_documents()
        outcome, = report['exports']
        sample_version = outcome['version_id']
        paths = {key: Path(value['path']) for key, value in outcome['formats'].items()}
        base = paths['f3d'].with_suffix('')

        def snapshot(name):
            path = paths[name]
            return path.stat().st_mtime_ns, path.read_bytes()

        def resume():
            opened.clear()
            closed.clear()
            report = entry.resume_backup(str(directory), progress)
            if closed:
                check.assertGreaterEqual(time.monotonic() - closed[-1], 0.5)
            check_documents()
            outcome, = report['exports']
            check.assertEqual(outcome['version_id'], sample_version)
            return report, outcome['formats']

        for event, handler in ((app.documentOpened, Opened()), (app.documentClosed, Closed())):
            check.assertTrue(event.add(handler))
            stack.callback(event.remove, handler)
        retained = {name: snapshot(name) for name in ('f3d', 'step242')}
        paths['step'].unlink()
        report, formats = resume()
        check.assertEqual(report['status'], 'complete', report)
        if not any(doc.isSaved and doc.dataFile.id == outcome['id'] for doc in documents):
            check.assertTrue(opened, 'Fusion did not report opening the closed sample')
            check.assertTrue(closed, 'Fusion did not report closing the owned sample')
        progress_path = directory / f'backup_progress_{STAMP}.jsonl'
        rows = [json.loads(line) for line in progress_path.read_bytes().splitlines()]
        check.assertEqual([row['event'] for row in rows], [
            'inventory', 'opening', 'verified', 'verified', 'verified', 'finished',
            'opening', 'verified', 'finished'
        ])
        check.assertEqual({row['version_id'] for row in rows[1:]}, {sample_version})
        check.assertCountEqual([row['format'] for row in rows[2:5]], ['f3d', 'step242', 'step'])
        check.assertEqual(rows[6]['formats'], ['step'])
        check.assertEqual(rows[7]['format'], 'step')
        check_files(base, ['f3d', 'step242', 'step'], formats)
        for name, expected in retained.items():
            check.assertEqual(snapshot(name), expected, name)

        restored = snapshot('step')
        report, formats = resume()
        check.assertEqual(report['status'], 'complete', report)
        check.assertEqual(report['conflicts'], 0)
        check.assertEqual(opened, [])
        check.assertEqual(snapshot('step'), restored)
        check_files(base, ['f3d', 'step242', 'step'], formats)

        paths['step'].unlink()
        run = entry.recovery.RunProgress.resume(directory, settings['hub_id'])
        for _ in range(2):
            run.record(1, run.targets[0], 'opening', formats=['step'])
        report, formats = resume()
        check.assertEqual(report['deferred_designs'], 1)
        check.assertTrue(formats['step']['deferred'])
        check.assertEqual(opened, [])
        check.assertTrue(json.loads(progress_path.read_bytes().splitlines()[-1])['deferred'])
        check.assertFalse(paths['step'].exists())
        report, formats = resume()
        check.assertEqual(report['status'], 'complete', report)
        check.assertEqual(report['deferred_designs'], 0)
        check_files(base, ['f3d', 'step242', 'step'], formats)
        restored = snapshot('step')

        # Change one digit in the STEP data while keeping the header and byte count intact.
        data = restored[1]
        index = data.index(b'#', data.index(b'DATA;')) + 1
        digit = b'2' if data[index:index + 1] == b'1' else b'1'
        paths['step'].write_bytes(data[:index] + digit + data[index + 1:])
        edited = snapshot('step')
        for _ in range(2):
            report, formats = resume()
            check.assertEqual(report['status'], 'incomplete', report)
            check.assertEqual(report['conflicts'], 1)
            check.assertEqual(opened, [])
            check.assertFalse(formats['step']['success'], formats)
            check.assertIn('changed', formats['step']['error'])
            check.assertEqual(snapshot('step'), edited)
            for name, expected in retained.items():
                check.assertTrue(formats[name]['success'], formats)
                check.assertEqual(snapshot(name), expected, name)


def check_changed_only():
    """Back up one Autodesk sample, reuse both exports, then replace a missing STEP."""
    import adsk.core

    check = TestCase()
    app = application()
    opened = []

    class Opened(adsk.core.DocumentEventHandler):
        def notify(self, args):
            opened.append(args.document.name)

    with backup_command() as entry, tempfile.TemporaryDirectory() as destination, ExitStack() as stack:
        sample = app.data.findFileById('urn:adsk.wipprod:fs.file:vf.KoBHzV4mTOiNvFStiBwpzA?version=1')
        check.assertIsNotNone(sample, 'Autodesk sample is unavailable')
        original = stack.enter_context(unsaved_sketch(app))
        documents = list(app.documents)
        settings = dict(scope='folder', selected_folder=sample.parentFolder.id, hub_id=app.data.activeHub.id,
                        formats=['fusion', 'step242'])
        progress = app.userInterface.createProgressDialog()
        progress.show('Checking changed-only backups', 'Reading sample', 0, 100)
        stack.callback(progress.hide)
        handler = Opened()
        check.assertTrue(app.documentOpened.add(handler))
        stack.callback(app.documentOpened.remove, handler)

        def run(stamp, changed_only, counts):
            directory = Path(destination) / stamp
            directory.mkdir()
            choice = dict(settings, timestamp=stamp, directory=str(directory), changed_only=changed_only)
            inventory = entry.analyze_backup_scope(entry.selected_roots(choice), stamp, progress)
            check.assertEqual(inventory['errors'], [])
            select_sample(inventory, sample)
            opened.clear()
            entry.create_pre_export_report(inventory, choice)
            results = entry.perform_backup(inventory, choice, progress)
            entry.create_post_export_report(results, choice)
            check.assertEqual(results['status'], 'complete', results)
            check.assertEqual((results['total_written'], results['total_reused']), counts)
            check.assertEqual(results['total_outstanding'], 0)
            check.assertTrue((directory / results['index']).is_file())
            check.assertEqual(app.activeDocument, original)
            check.assertCountEqual(list(app.documents), documents)
            return results['exports'][0]['formats']

        first = run(STAMP, False, (2, 0))
        native = Path(first['f3d']['path'])
        snapshot = native.stat().st_mtime_ns, native.read_bytes()
        second = run('20261221_123457', True, (0, 2))
        check.assertEqual(opened, [])
        for name in first:
            check.assertEqual(second[name]['path'], first[name]['path'])
        step = Path(first['step242']['path'])
        check.assertTrue(step.is_relative_to(destination))
        step.unlink()
        third = run('20261221_123458', True, (1, 1))
        check.assertEqual(third['f3d']['path'], str(native))
        check.assertEqual((native.stat().st_mtime_ns, native.read_bytes()), snapshot)
        check.assertFalse(step.exists())
        check.assertTrue(Path(third['step242']['path']).is_file())
        opened.clear()
        resumed = entry.resume_backup(str(Path(destination) / '20261221_123458'), progress)
        check.assertEqual(resumed['total_reused'], 2, resumed)
        check.assertEqual(resumed['total_written'], 0)
        check.assertEqual(opened, [])
        check.assertEqual(app.activeDocument, original)
        check.assertCountEqual(list(app.documents), documents)
    print('PASS - changed-only backup and resume')


def check_scan_retries(folder):
    """Replay recorded listing failures at the boundary of a live folder scan."""
    import time

    check = TestCase()
    progress = application().userInterface.createProgressDialog()
    progress.isCancelButtonShown = True
    progress.show('Checking scan retries', 'Reading folder contents', 0, 100)

    class ListingReplay:
        def __init__(self, **errors):
            self.errors = errors

        def __getattr__(self, name):
            if name in self.errors:
                raise RuntimeError(self.errors.pop(name))
            return getattr(folder, name)

    try:
        with backup_command() as entry:
            project = folder.parentProject
            expected = entry.analyze_backup_scope([(project, folder)], STAMP, progress)
            check.assertFalse(expected['cancelled'])
            check.assertEqual(expected['errors'], [])
            check.assertGreater(expected['total_files'], 0)

            replay = ListingReplay(dataFiles='2 : InternalValidationError : status.isOk() && files',
                                   dataFolders='2 : InternalValidationError : status.isOk() && folders')
            start = time.monotonic()
            recovered = entry.analyze_backup_scope([(project, replay)], STAMP, progress)
            check.assertEqual(recovered['errors'], [])
            check.assertEqual(recovered, expected)
            check.assertGreaterEqual(time.monotonic() - start, 10)

            blocked = ListingReplay(dataFolders='HTTP 429 Retry-After: 600')
            partial = entry.analyze_backup_scope([(project, blocked), (project, folder)], STAMP, progress)
            check.assertEqual(len(partial['projects']), 1)
            check.assertIn('Scan stopped', partial['errors'][0])
            check.assertEqual(partial['total_files'], len(expected['projects'][0]['folders'][0]['files']))
    finally:
        progress.hide()
    print('PASS - recovered both listings and stopped on a long cooldown')


def check_cloud_design(app, entry, result):
    """Exercise the read-only 02-2D Strategies sample with and without an open tab."""
    check = TestCase()
    sample = app.data.findFileById('urn:adsk.wipprod:fs.file:vf.KoBHzV4mTOiNvFStiBwpzA?version=1')
    check.assertIsNotNone(sample, 'Autodesk sample is unavailable')
    check.assertEqual(entry.folder_path(sample.parentFolder)[-2:], ['API-Samples', 'Models'])
    settings = {
        'scope': 'folder', 'selected_folder': sample.parentFolder.id,
        'hub_id': app.data.activeHub.id, 'timestamp': STAMP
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
                {**settings, 'directory': destination, 'formats': ['fusion']}, progress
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
    select_sample(inventory, sample)
    original = app.activeDocument
    initial = list(app.documents)
    existing = next((doc for doc in initial if doc.isSaved and doc.dataFile.id == sample.id), None)
    check_resume(app, entry, inventory, settings, progress)

    def export(directory):
        directory.mkdir()
        run_settings = {**settings, 'directory': str(directory), 'formats': ['fusion', 'step242', 'step']}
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
        base = directory.joinpath(sample.parentProject.name, *project['ancestors'], f'{sample.name}_{STAMP}')
        result['sizes'][directory.name] = check_files(base, ['f3d', 'step242', 'step'], outcome['formats'])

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
        target, = entry.backup_paths.export_targets(inventory['projects'], destination, 'paused')
        progress.show('Checking local recovery', 'Exporting while online jobs are paused', 0, 100)
        try:
            outcome = entry.export_file(target, ['fusion', 'dwg'], progress, cloud_paused=True)
        finally:
            progress.hide()
        check.assertEqual(outcome['status'], 'partial_success', outcome)
        check.assertIn('Job Status', outcome['formats']['dwg']['error'])
        check.assertEqual(app.activeDocument, original)
        result['sizes']['paused'] = check_files(target['base_path'], ['f3d'], {'f3d': outcome['formats']['f3d']})
        check.assertTrue(existing.isValid)
        check.assertFalse(existing.isModified)
        check.assertCountEqual(list(app.documents), before)
    check.assertFalse(any(doc.isValid and doc not in initial and doc.isSaved for doc in app.documents))


def check_all_formats(sample):
    """Run all local and cloud conversions on one saved standalone part."""
    check = TestCase()
    app = application()
    check.assertFalse(sample.hasChildReferences)
    check.assertTrue(sample.isComplete)
    check.assertEqual(sample.versionId, sample.latestVersion.versionId)
    progress = app.userInterface.createProgressDialog()
    initial = list(app.documents)
    original = app.activeDocument
    with backup_command() as entry, tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        settings = {
            'scope': 'folder', 'selected_folder': sample.parentFolder.id, 'timestamp': STAMP,
            'hub_id': app.data.activeHub.id, 'directory': directory, 'formats': list(entry.FORMATS)
        }
        progress.show('Checking all formats', 'Reading the selected folder', 0, 100)
        stack.callback(progress.hide)
        inventory = entry.analyze_backup_scope(list(entry.selected_roots(settings)), STAMP, progress)
        check.assertEqual(inventory['errors'], [])
        select_sample(inventory, sample)
        analysis = entry.create_pre_export_report(inventory, settings)
        check.assertEqual(len(json.loads(Path(analysis).read_text(encoding='utf-8'))['selected_formats']), 15)
        report = entry.perform_backup(inventory, settings, progress)
        result = entry.create_post_export_report(report, settings)
        check.assertEqual(json.loads(Path(result).read_text(encoding='utf-8')), report)
        check.assertEqual(report['status'], 'complete', report)
        outcome, = report['exports']
        check.assertEqual(outcome['version_id'], sample.versionId)
        formats = ['f3d', 'step242', 'step', '3mf', 'ipt', 'dwg', 'dxf', 'fbx', 'iges',
                   'obj', 'sat', 'skp', 'smt', 'stl', 'usdz']
        base = Path(outcome['formats']['f3d']['path']).with_suffix('')
        sizes = check_files(base, formats, outcome['formats'])
        if original and original.isValid:
            check.assertEqual(app.activeDocument, original)
        check.assertFalse(any(doc not in initial and doc.isSaved for doc in app.documents))
    print('PASS - all 15 formats')
    return sizes


@contextmanager
def unsaved_sketch(app):
    import adsk.core
    import adsk.fusion

    original = app.activeDocument
    with ExitStack() as stack:
        if original:
            stack.callback(restore_document, original)
        unsaved = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        stack.callback(close_fixture, unsaved)
        design = adsk.fusion.Design.cast(unsaved.products.itemByProductType('DesignProductType'))
        root = design.rootComponent
        sketch = root.sketches.add(root.xYConstructionPlane)
        sketch.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(), 1)
        yield unsaved
        TestCase().assertTrue(unsaved.isValid and unsaved.isModified)
        TestCase().assertEqual(sketch.sketchCurves.sketchCircles.count, 1)


def saved_links(app, sample):
    """Read the saved versions before the backup opens or exports the assembly."""
    check = TestCase()
    with ExitStack() as stack:
        stack.callback(restore_document, app.activeDocument)
        documents = list(app.documents)
        assembly = next((doc for doc in documents if doc.isSaved and doc.dataFile.id == sample.id), None)
        if assembly is None:
            assembly = app.documents.open(sample)
            check.assertIsNotNone(assembly)
            if assembly not in documents:
                stack.callback(close_fixture, assembly)
        check.assertEqual(assembly.dataFile.versionId, sample.versionId)
        check.assertFalse(assembly.isModified)
        links = set()
        for link in assembly.allDocumentReferences:
            links.add((link.parentDocument.dataFile.versionId, link.dataFile.versionId))
        check.assertTrue(any(parent == sample.versionId for parent, child in links))
        return links


def check_linked_design(sample, require_nested=False, require_slash=False):
    """Back up one saved assembly and exercise a blocked archive destination."""
    check = TestCase()
    check.assertTrue(sample.hasChildReferences)
    if require_slash:
        check.assertIn('/', sample.name)
    app = application()
    progress = app.userInterface.createProgressDialog()
    with backup_command() as entry, tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        original = stack.enter_context(unsaved_sketch(app))
        settings = {
            'scope': 'folder', 'selected_folder': sample.parentFolder.id,
            'hub_id': app.data.activeHub.id, 'timestamp': STAMP,
            'directory': directory, 'formats': ['fusion', 'step']
        }
        progress.show('Checking assembly backup', 'Reading selected folder', 0, 100)
        stack.callback(progress.hide)
        roots = list(entry.selected_roots(settings))
        inventory = entry.analyze_backup_scope(roots, settings['timestamp'], progress)
        check.assertEqual(inventory['errors'], [])
        select_sample(inventory, sample)
        expected = saved_links(app, sample)
        if require_nested:
            check.assertTrue(any(parent != sample.versionId for parent, child in expected))
        check.assertEqual(app.activeDocument, original)
        entry.create_pre_export_report(inventory, settings)
        report = entry.perform_backup(inventory, settings, progress)
        check.assertEqual(app.activeDocument, original)
        check.assertEqual(report['status'], 'complete', report)
        check.assertEqual(report['total_f3z'], 1)
        check.assertEqual(report['total_requires_f3z'], 0)
        outcome, = report['exports']
        check.assertEqual(outcome['version_id'], sample.versionId)
        archive, = Path(directory).rglob('*.f3z')
        if require_slash:
            check.assertEqual(archive.name, f"{sample.name.replace('/', '_')}_{STAMP}.f3z")
        base = archive.with_suffix('')
        check_files(base, ['f3z', 'step'], outcome['formats'])
        check.assertFalse(list(Path(directory).rglob('*.f3d')))
        with ZipFile(archive) as package:
            check.assertIsNone(package.testzip())
            description = json.loads(package.read('DesignDescription.json'))
            graph, = description['designDescription']['designGraphs']
            designs = {item['id']: item for item in graph['designObjects']}
            root_id, = graph['rootIds']
            root = designs[root_id]
            check.assertEqual(root['about'], sample.versionId)
            archived = set()
            for design in designs.values():
                for reference in design.get('references', []):
                    if reference['type'] == 'XREF':
                        for key in reference['ids']:
                            archived.add((design['about'], designs[key]['about']))
            check.assertEqual(archived, expected)
            members = {item['about']: item['relativePath'] for item in designs.values()}
            for version in {sample.versionId} | {child for parent, child in expected}:
                name = members[version]
                check.assertTrue(name.endswith('.f3d'))
                check.assertGreater(package.getinfo(name).file_size, 0)

        Path(outcome['formats']['step']['path']).unlink()
        archive.write_bytes(b'occupied')
        report = entry.resume_backup(directory, progress)
        check.assertEqual(app.activeDocument, original)
        check.assertEqual(archive.read_bytes(), b'occupied')
        check.assertEqual(report['status'], 'incomplete', report)
        check.assertEqual(report['total_f3z'], 0)
        check.assertEqual(report['total_requires_f3z'], 1)
        outcome, = report['exports']
        check.assertEqual(outcome['status'], 'partial_success', outcome)
        failure = outcome['formats']['f3z']
        check.assertFalse(failure['success'])
        check.assertTrue(failure['requires_f3z'])
        check.assertIn('changed', failure['error'])
        check.assertIn('File > Export', failure['error'])
        check_files(base, ['step'], {'step': outcome['formats']['step']})


def run(context):
    app = application()
    original = app.activeDocument
    report = Path(tempfile.gettempdir()) / 'UltimateBackupForFusionCheck.json'
    result = {'passed': False, 'sizes': {}}
    try:
        if context != 'cloud':
            check_events()
        with ExitStack() as stack:
            if original:
                stack.callback(restore_document, original)
            entry = stack.enter_context(backup_command())
            if context == 'cloud':
                with unsaved_sketch(app):
                    check_cloud_design(app, entry, result)
            else:
                check_exports(app, entry, result)
        result['passed'] = True
    except Exception:
        result['traceback'] = traceback.format_exc()
    report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    outcome = 'PASS' if result['passed'] else 'FAIL'
    app.log(f'UltimateBackupForFusionCheck {outcome} - {report}')


def check_library_safety(library):
    """Check ownership, cancellation and publication with an unrelated unsaved sketch."""
    check = TestCase()
    app = application()
    check.assertEqual(library.fileExtension.lower(), 'flbr')
    check.assertEqual(app.documents.count, 1)
    check.assertFalse(app.activeDocument.isModified or app.activeDocument.isSaved)
    check.assertEqual(app.userInterface.activeCommand, 'SelectCommand')
    with backup_command() as entry, tempfile.TemporaryDirectory() as directory, unsaved_sketch(app) as sketch:
        progress = app.userInterface.createProgressDialog()
        target = dict(base_path=str(Path(directory) / 'sample'), extension='flbr',
                      version_id=library.versionId, id=library.id)
        destination = entry.export_formats.output_path(target['base_path'], 'library')
        opened = app.documents.open(library, True)
        check.assertEqual(opened.dataFile.versionId, library.versionId)
        check.assertFalse(opened.isModified)
        try:
            with check.assertRaisesRegex(ValueError, 'Close this file'):
                with entry.non_models._opened(app, library, [], {}):
                    check.fail('Backup took ownership of an open library')
            check.assertIn(opened, list(app.documents))
        finally:
            if opened.isValid and not opened.isModified:
                close_fixture(opened)
        entry.backup.wait_for_cleanup(False, lambda: entry.check_cancelled(progress))
        check.assertEqual(app.activeDocument, sketch)

        def staged():
            return any(Path(directory).glob('*/sample.flbr'))

        def verified(name, path):
            check.assertEqual(name, 'library')
            check.assertTrue(path.is_file())
            check.assertFalse(destination.exists())
            checkpoints.append(path.read_bytes())

        checkpoints = []
        progress.show('Checking library backup', 'Checking cancellation and publication', 0, 100)
        try:
            for cancel in (True, False):
                info = dict(formats={})
                entry.non_models.export(app, library, target, ['library'], info, verified,
                                        lambda: entry.check_cancelled(progress) or (cancel and staged()), progress)
                check.assertNotIn('close_error', info)
                check.assertTrue(progress.isShowing and not progress.wasCancelled)
                check.assertTrue(sketch.isModified)
                check.assertEqual(app.activeDocument, sketch)
                if cancel:
                    check.assertTrue(info['formats']['library']['cancelled'])
                    check.assertFalse(destination.exists())
                    check.assertEqual(checkpoints, [])
                else:
                    check.assertTrue(info['formats']['library']['success'])
                    check.assertEqual(checkpoints, [destination.read_bytes()])
        finally:
            progress.hide()


def check_non_models(files, destination):
    """Back up one real PDF, library, drawing and electronics project with its two children."""
    import adsk.core

    check = TestCase()
    app = application()
    check.assertCountEqual([file.fileExtension.lower() for file in files],
                           ['pdf', 'flbr', 'f2d', 'fprj', 'fsch', 'fbrd'])
    check.assertEqual(app.documents.count, 1)
    check.assertFalse(app.activeDocument.isModified or app.activeDocument.isSaved)
    check.assertEqual(app.userInterface.activeCommand, 'SelectCommand')
    progress = app.userInterface.createProgressDialog()
    formats = ['original', 'library', 'drawing', 'pdf', 'electronics']
    samples = {}
    items = [dict(name=file.name, id=file.id, extension=file.fileExtension.lower(),
                  version_number=file.versionNumber, version_id=file.versionId) for file in files]
    folder = dict(files=items, subfolders=[])
    with backup_command() as entry, ExitStack() as stack:
        progress.show('Checking non-model files', 'Preparing sample exports', 0, 100)
        stack.callback(progress.hide)
        for stamp, changed in [(STAMP, False), ('20261221_123457', True)]:
            directory = Path(destination) / stamp
            directory.mkdir()
            settings = dict(directory=str(directory), formats=formats, scope='folder', hub_id=app.data.activeHub.id,
                            changed_only=changed, timestamp=stamp)
            inventory = dict(projects=[dict(name='Samples', ancestors=[], folders=[folder])],
                             total_files=len(items), cancelled=False, errors=[], timestamp=stamp)
            entry.create_pre_export_report(inventory, settings)
            report = entry.perform_backup(inventory, settings, progress)
            entry.create_post_export_report(report, settings)
            check.assertEqual(report['status'], 'complete', report)
            check.assertEqual(report['total_successful'], 6)
            check.assertEqual(report['total_written'], 0 if changed else 5)
            check.assertEqual(report['total_reused'], 5 if changed else 0)
            check.assertEqual(report['total_embedded'], 2)
            check.assertEqual(report['total_outstanding'], 0)
            for item in report['exports']:
                if item['extension'] == 'f2d':
                    check.assertEqual(item['file_type'], 'drawing')
                for name, result in item['formats'].items():
                    if item['extension'] in ('fsch', 'fbrd'):
                        check.assertTrue(result['member'].endswith('.' + item['extension']))
                    else:
                        path = Path(result['path'])
                        check.assertTrue(path.is_file())
                        check.assertEqual(path, samples.setdefault(name, path))
            check.assertEqual(app.documents.count, 1)
            check.assertFalse(app.activeDocument.isModified or app.activeDocument.isSaved)
            if not changed:
                resumed = entry.resume_backup(str(directory), progress)
                check.assertEqual(resumed['total_reused'], 5)
                check.assertEqual(resumed['status'], 'complete')
        check.assertEqual(set(samples), set(formats))
        return samples
