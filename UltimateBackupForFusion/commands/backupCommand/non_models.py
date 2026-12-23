# ABOUTME: Exports uploaded files, drawings and electronics at their inventoried versions.
# ABOUTME: Restricts document cleanup to the files opened for an individual export.
# SPDX-License-Identifier: GPL-3.0-or-later
from contextlib import contextmanager
from pathlib import Path
import shutil
import tempfile

import adsk.drawing

from ... import backup, backup_paths, cloud_export, export_formats, native_archive, recovery


def _library(app, path):
    with tempfile.TemporaryDirectory(prefix='FusionExport-') as directory:
        source = Path(directory) / 'library.flbr'
        backup_paths.check_command_path(source)
        response = app.executeTextCommand(f'NuClientCommands.ExportCmd "{source}"')
        if response.strip().lower() != 'ok':
            raise RuntimeError(f'Fusion could not export this library: {response}')
        native_archive.verify_library(source)
        shutil.copyfile(source, path)


@contextmanager
def _suspend_progress(progress):
    """Fusion cancels a visible progress dialog when it closes the last library tab."""
    if progress.wasCancelled:
        raise InterruptedError('Cancelled before opening the file.')
    if not progress.isShowing:
        yield
        return
    settings = (progress.title, progress.message, progress.minimumValue, progress.maximumValue)
    value = progress.progressValue
    progress.hide()
    try:
        yield
    finally:
        progress.show(*settings)
        progress.progressValue = value


@contextmanager
def _opened(app, file, references, info):
    """Own only the requested tabs that Fusion creates synchronously during open."""
    before = list(app.documents)
    sources = [file, *references]
    ids = {source.id for source in sources}
    versions = {source.versionId for source in sources}
    if any(doc.isSaved and doc.dataFile.id in ids for doc in before):
        raise ValueError('Close this file and its linked tabs before backing it up, then resume.')

    # An invisible drawing can stall inside DrawingDocument.waitForOpenToComplete.
    # Opening a project can return the board instead of the project.
    opened = app.documents.open(file, True)
    owned = [doc for doc in app.documents if doc not in before and doc.isSaved
             and doc.dataFile.versionId in versions]
    initial = [(doc, doc.isModified, doc.dataFile.versionId) for doc in owned]
    root = next((doc for doc in owned if doc.dataFile.versionId == file.versionId), None)
    try:
        if not opened or root is None:
            raise ValueError('Fusion did not open the requested saved version.')
        if root.isModified and file.fileExtension.lower() == 'flbr':
            raise ValueError('The library has unsaved changes.')
        yield root
    finally:
        # Drawing and electronics tabs may already be marked modified on open.
        # No event pump or cloud wait runs between capturing that state and cleanup.
        for doc, dirty, version in sorted(initial, key=lambda item: item[0] != root):
            try:
                if not doc.isValid or doc not in list(app.documents):
                    continue
                if (doc.dataFile.versionId != version or doc.isModified != dirty or
                        (dirty and doc.dataFile.fileExtension.lower() not in ('f2d', 'fprj', 'fbrd'))):
                    info['close_error'] = 'A document changed during export and was left open.'
                elif not doc.close(False):
                    info['close_error'] = 'Fusion could not close a document.'
            except Exception as error:
                info['close_error'] = str(error)


def _request(app, file, directory):
    """Submit a single lineage-bound request while the source is open."""
    if file.latestVersion.versionId != file.versionId:
        raise ValueError('A newer version exists. Start a fresh backup.')
    folders = backup_paths.prepare_archive_download(directory, file.name)
    answer = app.executeTextCommand(cloud_export.native_command(directory, file.id))
    if answer.strip().lower() != 'success':
        raise RuntimeError(f'Fusion could not start the archive export: {answer}')
    return folders


def _model_links(references, cancelled):
    """Collect the saved model graph behind a drawing, including shared subassemblies."""
    pending = list(references)
    seen = set()
    links = set()
    while pending:
        model = pending.pop()
        if model.versionId in seen:
            continue
        if cancelled():
            raise InterruptedError('Cancelled while checking model links.')
        seen.add(model.versionId)
        for child in model.childReferences.asArray():
            links.add((model.versionId, child.versionId))
            pending.append(child)
    return links


def _export_document(app, file, paths, directory, info, cancelled, progress):
    """Produce local files and release owned documents before the cloud wait."""
    outcomes = info['formats']
    folders = []
    references = file.childReferences.asArray() if file.fileExtension.lower() != 'flbr' else []
    children = {ref.versionId: ref.fileExtension.lower() for ref in references}
    nested_links = _model_links(references, cancelled) if 'drawing' in paths else None
    with _suspend_progress(progress), _opened(app, file, references, info) as doc:
        for name, path in paths.items():
            try:
                if name == 'library':
                    if app.activeDocument != doc:
                        raise ValueError('Fusion did not activate the requested library.')
                    _library(app, path)
                elif name == 'pdf':
                    drawing = adsk.drawing.DrawingDocument.cast(doc).drawing
                    manager = drawing.exportManager
                    options = manager.createPDFExportOptions(str(path))
                    options.sheetsToExport = adsk.drawing.PDFSheetsExport.AllPDFSheetsExport
                    if not manager.execute(options):
                        raise RuntimeError('Fusion could not export the drawing PDF.')
                    native_archive.verify_pdf(path)
                else:
                    if not children:
                        raise ValueError('Fusion did not resolve any saved links for this archive.')
                    folders = _request(app, file, directory)
            except Exception as error:
                outcomes[name] = backup.format_failure(name, error)

    backup.wait_for_cleanup(bool(references), cancelled)
    return children, folders, nested_links


def export(app, file, target, formats, info, verified, cancelled, progress):
    """Stage each requested file, validate it, then checkpoint it before publication."""
    outcomes = info['formats']
    if cancelled():
        raise InterruptedError('Cancelled before export.')
    destinations = {name: export_formats.output_path(target['base_path'], name) for name in formats}
    first = next(iter(destinations.values()))
    first.parent.mkdir(parents=True, exist_ok=True)
    with backup_paths.stage_export(first) as staging, tempfile.TemporaryDirectory(prefix='FusionExport-') as directory:
        paths = {name: Path(staging) / path.name for name, path in destinations.items()}
        if 'original' in paths:
            original = paths['original']
            backup_paths.verify_file(original, file.download(str(original), None))
        else:
            children, folders, nested_links = _export_document(app, file, paths, directory, info, cancelled, progress)

        for name in sorted(formats, key=lambda fmt: export_formats.ALL_FORMATS[fmt].cloud):
            if name in outcomes:
                continue
            path = paths[name]
            details = {}
            try:
                if name in ('drawing', 'electronics'):
                    source = backup_paths.wait_for_archive(directory, cancelled, folders=folders)
                    shutil.copyfile(source, path)
                    details['members'] = native_archive.verify_archive(
                        path, target['extension'], target['version_id'], children, nested_links)
                if cancelled():
                    raise InterruptedError('Cancelled before publication.')
                if file.versionId != target['version_id'] or file.id != target['id']:
                    raise ValueError('Fusion switched saved versions during export.')
                size = path.stat().st_size
                backup_paths.publish_export(path, destinations[name], name=name, verified=verified)
                outcomes[name] = dict(success=True, path=str(destinations[name]), bytes=size, **details)
            except recovery.CheckpointError:
                raise
            except Exception as error:
                outcomes[name] = backup.format_failure(name, error)
