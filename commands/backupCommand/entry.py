# ABOUTME: Collects a Fusion backup selection and inventories the chosen cloud designs.
# ABOUTME: Exports saved versions to local files and reports every outcome.
import adsk.core
import adsk.fusion
import os
import shutil
import subprocess
import platform
import tempfile
from datetime import datetime
from ...lib import fusionAddInUtils as futil
from ... import assembly_archive, backup, backup_paths, config

app = adsk.core.Application.get()
ui = app.userInterface

# Command identity information
CMD_ID = f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_backupCmd'
ADDIN_TITLE = 'Ultimate Backup for Fusion'
CMD_NAME = 'Run Backup'
BACKUP_EVENT = f'{CMD_ID}_export'
SCOPES = ('all_projects', 'single_project', 'folder')
FORMATS = ('fusion', 'step', 'stl')
CMD_Description = 'Back up saved Fusion projects or folders to your computer.'

# Command will be promoted to the panel
IS_PROMOTED = True

# Define the location where the command button will be created
WORKSPACE_ID = 'FusionSolidEnvironment'
TAB_ID = 'ToolsTab'
PANEL_ID = f'{CMD_ID}_panel'
PANEL_NAME = 'Ultimate Backup'
PANEL_BESIDE_ID = 'SolidScriptsAddinsPanel'

# Resource location for command icons
ICON_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', '')

# Local list of event handlers
local_handlers = []

# Guard flag to prevent double-triggering of browse dialogs
_showing_folder_dialog = False

# The dialog holds IDs separately from display labels.
project_ids = []
selected_folder_id = None
output_directory = ''
pending_backup = backup.PendingBackup()
backup_running = False


def start():
    """Executed when add-in is run."""
    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    panels = workspace.toolbarTabs.itemById(TAB_ID).toolbarPanels

    cmd_def = ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_Description, ICON_FOLDER)
    futil.add_handler(cmd_def.commandCreated, command_created)
    futil.add_handler(app.registerCustomEvent(BACKUP_EVENT), run_backup)

    panel = panels.itemById(PANEL_ID)
    if not panel:
        panel = panels.add(PANEL_ID, PANEL_NAME, PANEL_BESIDE_ID, False)
    control = panel.controls.addCommand(cmd_def)
    control.isPromotedByDefault = IS_PROMOTED
    control.isPromoted = IS_PROMOTED


def stop():
    """Executed when add-in is stopped."""
    pending_backup.clear()
    app.unregisterCustomEvent(BACKUP_EVENT)
    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    panel = workspace.toolbarPanels.itemById(PANEL_ID)
    command_control = panel.controls.itemById(CMD_ID) if panel else None
    command_definition = ui.commandDefinitions.itemById(CMD_ID)

    if command_control:
        command_control.deleteMe()
    if panel and panel.controls.count == 0:
        panel.deleteMe()
    if command_definition:
        command_definition.deleteMe()


def command_created(args: adsk.core.CommandCreatedEventArgs):
    """Called when user clicks the button in the UI."""
    futil.log(f'{CMD_NAME} Command Created Event')
    if pending_backup.clear():
        ui.messageBox('The previous backup did not start. Select the scope and destination again.', ADDIN_TITLE)

    # Set dialog size for better visibility
    args.command.setDialogInitialSize(480, 450)
    args.command.okButtonText = 'Back up'
    global selected_folder_id, output_directory
    selected_folder_id = None
    output_directory = ''
    project_ids.clear()

    inputs = args.command.commandInputs

    # Backup scope selection
    scope_group = inputs.addGroupCommandInput('scope_group', 'Backup Scope')
    scope_group.isExpanded = True
    scope_group_inputs = scope_group.children

    scope_dropdown = scope_group_inputs.addDropDownCommandInput(
        'scope_dropdown',
        'Back up',
        adsk.core.DropDownStyles.LabeledIconDropDownStyle
    )
    for index, label in enumerate(('All Projects in Active Hub', 'Single Project', 'Specific Folder')):
        if not scope_dropdown.listItems.add(label, index == 0):
            args.command.isOKButtonVisible = False
            ui.messageBox('Fusion could not load the backup scopes. Close the dialog and retry.', ADDIN_TITLE)
            return
    scope_dropdown.tooltip = 'Choose the projects or folder to back up.'

    # Project selection (initially hidden, shown when Single Project is selected)
    project_dropdown = scope_group_inputs.addDropDownCommandInput(
        'project_dropdown',
        'Select Project',
        adsk.core.DropDownStyles.LabeledIconDropDownStyle
    )
    project_dropdown.isVisible = False

    # Folder selection (initially hidden, shown when Specific Folder is selected)
    folder_text = scope_group_inputs.addTextBoxCommandInput(
        'folder_text',
        'Folder Path',
        'No folder selected',
        2,
        True
    )
    folder_text.isVisible = False

    folder_button = scope_group_inputs.addBoolValueInput(
        'folder_button',
        'Choose Fusion folder',
        False
    )
    folder_button.isVisible = False
    folder_button.isFullWidth = True

    # File format selection
    format_group = inputs.addGroupCommandInput('format_group', 'Export Formats')
    format_group.isExpanded = True
    format_group_inputs = format_group.children

    archive = format_group_inputs.addBoolValueInput('format_fusion', 'Fusion archive (F3D or F3Z)', True, '', True)
    archive.tooltip = ('Linked assemblies use F3Z. Fusion packages each one online and may email you '
                       'when the download is ready.')
    format_group_inputs.addBoolValueInput('format_step', 'STEP (CAD exchange)', True, '', False)
    format_group_inputs.addBoolValueInput('format_stl', 'STL (3D printing)', True, '', False)

    # Output directory selection
    output_group = inputs.addGroupCommandInput('output_group', 'Output Settings')
    output_group.isExpanded = True
    output_group_inputs = output_group.children

    output_group_inputs.addTextBoxCommandInput(
        'output_text',
        'Backup Directory',
        'No directory selected',
        2,
        True
    )

    output_button = output_group_inputs.addBoolValueInput(
        'output_button',
        'Choose backup directory',
        False
    )
    output_button.isFullWidth = True

    # Connect to events
    futil.add_handler(args.command.execute, command_execute, local_handlers=local_handlers)
    futil.add_handler(args.command.inputChanged, command_input_changed, local_handlers=local_handlers)
    futil.add_handler(args.command.validateInputs, command_validate_input, local_handlers=local_handlers)
    futil.add_handler(args.command.destroy, command_destroy, local_handlers=local_handlers)


def populate_projects(dropdown: adsk.core.DropDownCommandInput):
    """Populate the project dropdown with available projects."""
    try:
        # Clear existing items first
        dropdown.listItems.clear()

        # Access projects through the data object
        project_ids.clear()
        for project in app.data.dataProjects.asArray():
            if not dropdown.listItems.add(project.name, False):
                raise RuntimeError('Fusion could not add a project to the list.')
            project_ids.append(project.id)
        if not project_ids:
            dropdown.listItems.add('(No projects found)', False)
    except Exception as e:
        project_ids.clear()
        dropdown.listItems.clear()
        dropdown.listItems.add('(Error loading projects)', False)
        futil.log(f'Error populating projects: {str(e)}')


def dropdown_id(dropdown, identifiers):
    item = dropdown.selectedItem
    return backup.selected_id(identifiers, dropdown.listItems.count, item.index) if item else None


def command_input_changed(args: adsk.core.InputChangedEventArgs):
    """Called when user changes any input in the dialog."""
    global _showing_folder_dialog, selected_folder_id, output_directory

    changed_input = args.input
    inputs = args.inputs
    futil.log(f'{CMD_NAME} Input Changed: {changed_input.id}')

    # Handle scope dropdown changes
    if changed_input.id == 'scope_dropdown':
        scope = dropdown_id(changed_input, SCOPES)
        project_dropdown = inputs.itemById('project_dropdown')
        project_dropdown.isVisible = scope == 'single_project'
        if project_dropdown.isVisible:
            # Repopulate projects when switching to this mode
            populate_projects(project_dropdown)
        inputs.itemById('folder_text').isVisible = scope == 'folder'
        inputs.itemById('folder_button').isVisible = scope == 'folder'
        return

    # Prevent double-trigger by checking guard flag
    if changed_input.id not in ('output_button', 'folder_button') or _showing_folder_dialog:
        return
    # Only show dialog if button is checked
    if not changed_input.value:
        return

    # Set guard flag and reset button
    _showing_folder_dialog = True
    try:
        changed_input.value = False
        if changed_input.id == 'output_button':
            # Handle output directory browse button
            dialog = ui.createFolderDialog()
            dialog.title = 'Select Backup Output Directory'
            if dialog.showDialog() == adsk.core.DialogResults.DialogOK:
                output_directory = dialog.folder
                inputs.itemById('output_text').text = output_directory
        else:
            # Handle folder browse button
            dialog = ui.createCloudFolderDialog()
            dialog.title = 'Select Fusion folder to back up'
            if dialog.showDialog() == adsk.core.DialogResults.DialogOK:
                folder = dialog.dataFolder
                label = '/'.join([folder.parentProject.name] + folder_path(folder))
                selected_folder_id = folder.id
                inputs.itemById('folder_text').text = label
    finally:
        # Always clear guard flag
        _showing_folder_dialog = False


def command_settings(inputs):
    """Get settings from inputs, ignoring selections hidden by the current scope."""
    scope = dropdown_id(inputs.itemById('scope_dropdown'), SCOPES)
    project_id = None
    if scope == 'single_project':
        project_id = dropdown_id(inputs.itemById('project_dropdown'), project_ids)
    folder_id = selected_folder_id if scope == 'folder' else None
    formats = [name for name in FORMATS if inputs.itemById(f'format_{name}').value]
    # Check that output directory is specified
    if not output_directory or not backup.valid_selection(scope, project_id, folder_id):
        return None
    # Check that at least one format is selected
    if not formats:
        return None
    return {
        'scope': scope, 'selected_project': project_id, 'selected_folder': folder_id,
        'output_dir': output_directory, 'formats': formats
    }


def command_validate_input(args: adsk.core.ValidateInputsEventArgs):
    """Validate inputs before allowing OK button."""
    args.areInputsValid = False
    args.areInputsValid = not backup_running and not pending_backup and command_settings(args.inputs) is not None


def command_execute(args: adsk.core.CommandEventArgs):
    """Queue work so document changes run outside the command transaction."""
    futil.log(f'{CMD_NAME} Command Execute Event')
    settings = command_settings(args.command.commandInputs)
    if backup_running or pending_backup or not settings:
        args.executeFailed = True
        args.executeFailedMessage = 'Check the scope, export formats and backup directory.'
        return
    settings['hub_id'] = app.data.activeHub.id
    request_id = pending_backup.queue(settings)
    try:
        # Fusion can return False for a delivered event. The callback consumes the queued selection.
        app.fireCustomEvent(BACKUP_EVENT, request_id)
    except Exception as error:
        pending_backup.clear()
        args.executeFailed = True
        args.executeFailedMessage = f'Fusion could not start the backup: {error}'


def run_backup(args: adsk.core.CustomEventArgs):
    """Run the queued backup on the Fusion main thread."""
    global backup_running
    if backup_running:
        return
    settings = pending_backup.take(args.additionalInfo)
    if not settings:
        return
    backup_running = True
    try:
        execute_backup(settings)
    finally:
        backup_running = False


def execute_backup(backup_settings):
    """Export the selection and show the outcome and actual report directory."""
    # Create progress dialog
    progressDialog = ui.createProgressDialog()
    progressDialog.cancelButtonText = 'Cancel'
    progressDialog.isBackgroundTranslucent = False
    progressDialog.isCancelButtonShown = True

    try:
        # Phase 1: Analyze and create pre-export report
        progressDialog.show(ADDIN_TITLE, 'Analyzing files...', 0, 100, 0)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_folder = backup_paths.create_run(backup_settings['output_dir'], timestamp)
        backup_settings.update(timestamp=timestamp, directory=output_folder)
        analysis_data = analyze_backup_scope(selected_roots(backup_settings), timestamp, progressDialog)
        create_pre_export_report(analysis_data, backup_settings)

        # Phase 2: Perform backup
        progressDialog.message = f'Starting backup of {analysis_data["total_files"]} files...'
        results = perform_backup(analysis_data, backup_settings, progressDialog)

        # Phase 3: Create post-export report
        progressDialog.message = 'Creating final report...'
        create_post_export_report(results, backup_settings)

        # Hide progress dialog
        progressDialog.hide()

        # Show completion message
        title = {
            'complete': 'Backup complete',
            'incomplete': 'Backup incomplete',
            'empty': 'No files found',
            'cancelled': 'Backup cancelled'
        }[results['status']]
        msg = (f'{title}\n\n'
               f'Files analyzed: {results["total_files"]}\n'
               f'Fully exported: {results["total_successful"]}\n'
               f'Partially exported: {results["total_partial"]}\n'
               f'Skipped: {results["total_skipped"]}\n'
               f'Failed: {results["total_failed"]}\n'
               f'Unprocessed: {results["total_unprocessed"]}\n')
        if results['total_f3z']:
            msg += f'Verified F3Z archives: {results["total_f3z"]}\n'
        if results['total_requires_f3z']:
            msg += (f'\nManual F3Z exports needed: {results["total_requires_f3z"]}\n'
                    'See the results report for their names. Use File > Export in Fusion.\n')
        if results['errors']:
            msg += f'\n{results["errors"][0]}\n'
        if results['total_close_errors']:
            msg += '\nFusion left documents open. See the results report.\n'
        msg += f'\nReports saved to:\n{output_folder}\n\nOpen the backup folder?'

        # Ask if user wants to open the output folder
        result = ui.messageBox(
            msg,
            ADDIN_TITLE,
            adsk.core.MessageBoxButtonTypes.YesNoButtonType,
            adsk.core.MessageBoxIconTypes.QuestionIconType
        )

        if result == adsk.core.DialogResults.DialogYes:
            try:
                # Open folder in file explorer based on OS
                if platform.system() == 'Darwin':  # macOS
                    subprocess.run(['open', output_folder])
                elif platform.system() == 'Windows':
                    subprocess.run(['explorer', output_folder])
                else:  # Linux
                    subprocess.run(['xdg-open', output_folder])
            except Exception as e:
                futil.log(f'Failed to open folder: {str(e)}')

    except Exception as e:
        if progressDialog:
            progressDialog.hide()
        location = backup_settings.get('directory', backup_settings['output_dir'])
        ui.messageBox(f'Backup failed: {e}\n\nDestination: {location}', ADDIN_TITLE)
        futil.log(f'Backup error: {str(e)}')


def folder_path(folder):
    """Return the path beneath the project root, including the selected folder."""
    parts = []
    while folder and not folder.isRoot:
        parts.append(folder.name)
        folder = folder.parentFolder
    return list(reversed(parts))


def selected_roots(settings):
    if app.data.activeHub.id != settings['hub_id']:
        raise ValueError('The active hub changed. Select the backup scope again.')
    if settings['scope'] == 'folder':
        # Analyze specific folder
        folder = app.data.findFolderById(settings['selected_folder'])
        if not folder or folder.id != settings['selected_folder']:
            raise ValueError('The selected folder is unavailable.')
        yield folder.parentProject, folder
    elif settings['scope'] == 'single_project':
        # Analyze single project
        project = app.data.dataProjects.itemById(settings['selected_project'])
        if not project:
            raise ValueError('The selected project is unavailable.')
        yield project, None
    elif settings['scope'] == 'all_projects':
        # Analyze all projects
        for project in app.data.dataProjects.asArray():
            yield project, None
    else:
        raise ValueError('Unknown backup scope.')


def analyze_backup_scope(roots, timestamp, progressDialog):
    """Analyze the scope and return information about files to back up."""
    analysis_data = {
        'projects': [],
        'total_files': 0,
        'timestamp': timestamp,
        'errors': []
    }
    errors = analysis_data['errors']
    try:
        for index, (project, folder) in enumerate(roots, 1):
            if progressDialog.wasCancelled:
                break
            try:
                project_data = analyze_project(project, folder, progressDialog, errors)
                analysis_data['projects'].append(project_data)
                analysis_data['total_files'] += project_data['file_count']
            except Exception as error:
                errors.append(f'Cannot read project {index}: {error}')
    except Exception as error:
        errors.append(f'Cannot read the backup selection: {error}')
    analysis_data['cancelled'] = progressDialog.wasCancelled
    return analysis_data


def analyze_project(project, folder, progressDialog, errors):
    """Analyze the target folder or the project's entire tree."""
    project_data = {
        'name': project.name,
        'id': project.id,
        'ancestors': folder_path(folder) if folder else [],
        'folders': [],
        'file_count': 0
    }

    # Recursively analyze root folder
    root_folder = folder or project.rootFolder
    folder_data = analyze_folder(root_folder, progressDialog, errors)
    project_data['folders'].append(folder_data)
    project_data['file_count'] = folder_data['file_count']
    return project_data


def analyze_folder(folder, progressDialog, errors):
    """Recursively analyze a folder and its contents."""
    folder_data = {
        'name': folder.name,
        'id': folder.id,
        'files': [],
        'subfolders': [],
        'file_count': 0
    }
    progressDialog.message = f'Analyzing {folder.name}...'
    adsk.doEvents()
    if progressDialog.wasCancelled:
        return folder_data

    # Get all data files in this folder
    try:
        for index, data_file in enumerate(folder.dataFiles.asArray()):
            if index % 20 == 0:
                adsk.doEvents()
            if progressDialog.wasCancelled:
                return folder_data
            try:
                file_info = {
                    'name': data_file.name,
                    'id': data_file.id,
                    'version_number': data_file.versionNumber,
                    'version_id': data_file.versionId,
                    'extension': data_file.fileExtension.lower()
                }
                folder_data['files'].append(file_info)
                folder_data['file_count'] += 1
            except Exception as error:
                errors.append(f'Cannot read item {index + 1} in {folder.name}: {error}')
    except Exception as error:
        errors.append(f'Cannot list files in {folder.name}: {error}')

    # Recursively process subfolders
    try:
        for index, subfolder in enumerate(folder.dataFolders.asArray()):
            if progressDialog.wasCancelled:
                break
            try:
                subfolder_data = analyze_folder(subfolder, progressDialog, errors)
            except Exception as error:
                errors.append(f'Cannot read subfolder {index + 1} in {folder.name}: {error}')
                continue
            folder_data['subfolders'].append(subfolder_data)
            folder_data['file_count'] += subfolder_data['file_count']
    except Exception as error:
        errors.append(f'Cannot read subfolders of {folder.name}: {error}')
    return folder_data


def create_pre_export_report(analysis_data, settings):
    """Record the inventory before opening any documents."""
    report_data = {
        **analysis_data,
        'scope': settings['scope'],
        'hub_id': settings['hub_id'],
        'selected_formats': settings['formats']
    }
    report_path = backup.write_report(settings['directory'], 'analysis', settings['timestamp'], report_data)
    futil.log(f'Pre-export report created: {report_path}')
    return report_path


def perform_backup(analysis_data, settings, progressDialog):
    """Perform the actual backup export."""
    exports = []
    errors = list(analysis_data['errors'])
    total = analysis_data['total_files']
    if analysis_data['cancelled']:
        return backup.report_results(settings['timestamp'], total, exports, cancelled=True, errors=errors)
    original = app.activeDocument
    try:
        targets = backup_paths.export_targets(
            analysis_data['projects'], settings['directory'], settings['timestamp']
        )
        # Export files from all folders
        for current, target in enumerate(targets, 1):
            # Check if user cancelled
            adsk.doEvents()
            if progressDialog.wasCancelled:
                break

            # Update progress dialog
            progressDialog.message = f'Processing: {target["name"]} ({current}/{total})'
            exports.append(export_file(target, settings['formats'], progressDialog))
            if progressDialog.wasCancelled:
                break
            # Calculate progress percentage
            progressDialog.progressValue = int(current * 100 / total)
    except Exception as error:
        errors.append(f'Export interrupted: {error}')
    finally:
        if original and original.isValid and app.activeDocument != original:
            try:
                if not original.activate():
                    errors.append('Could not reactivate the original document.')
            except Exception as error:
                errors.append(f'Could not reactivate the original document: {error}')

    return backup.report_results(
        settings['timestamp'], total, exports,
        progressDialog.wasCancelled, errors
    )


def archive_failure(error):
    return {
        'success': False, 'requires_f3z': True,
        'error': f'{error} Use File > Export in Fusion to save an F3Z archive.'
    }


def export_file(target, formats, progressDialog):
    """Export the inventoried version and preserve every user-owned document."""
    export_info = {
        'project': target['project'],
        'folder': target['folder'],
        'file': target['name'],
        'id': target['id'],
        'version_id': target['version_id'],
        'version_number': target['version_number'],
        'formats': {}
    }
    # Handle drawings - skip them
    if target['extension'] != 'f3d':
        export_info['file_type'] = 'drawing' if target['extension'] == 'f2d' else target['extension']
        export_info['status'] = 'skipped'
        export_info['reason'] = 'Only Fusion designs can be exported as a Fusion archive, STEP or STL.'
        return export_info

    doc = None
    owned = False
    linked = False
    outcomes = export_info['formats']
    try:
        # Find the data file
        data_file = app.data.findFileById(target['version_id'])
        if not data_file or data_file.versionId != target['version_id'] or data_file.id != target['id']:
            raise ValueError('The analyzed version is unavailable.')
        if not data_file.isComplete:
            raise ValueError('Fusion is still processing this version. Retry when the upload completes.')

        if 'fusion' in formats:
            try:
                linked = data_file.hasChildReferences
            except Exception as error:
                outcomes['fusion'] = {'success': False, 'error': f'Cannot check external references: {error}'}
        remaining = backup.design_formats([name for name in formats if name not in outcomes], linked)
        if not remaining:
            export_info['status'] = backup.export_status(outcomes)
            return export_info

        # Create output directory structure
        os.makedirs(os.path.dirname(target['base_path']), exist_ok=True)

        # Open the document
        open_documents = list(app.documents)
        for candidate in open_documents:
            if candidate.isSaved and candidate.dataFile.id == data_file.id:
                doc = candidate
                break
        if doc is None:
            doc = app.documents.open(data_file, linked)
            if not doc:
                raise RuntimeError('Could not open document')
            owned = doc not in open_documents
        if doc.dataFile.versionId != target['version_id']:
            raise ValueError('A different version is open. Close it and retry.')
        if doc.isModified:
            raise ValueError('The document has unsaved changes. Save or close it and retry.')

        design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
        if not design:
            raise ValueError('Document does not contain a design product')
        export_info['file_type'] = 'design'

        # Export in each requested format
        outcomes.update(export_design(design, target['base_path'], remaining, target['version_id'], progressDialog))
        export_info['status'] = backup.export_status(outcomes)
    except Exception as error:
        if linked:
            outcomes['f3z'] = archive_failure(error)
        export_info['status'] = 'failed'
        export_info['error'] = str(error)
        futil.log(f'Export failed for {target["name"]}: {error}')
    finally:
        # Always close the document if it was opened
        if owned and doc.isValid:
            try:
                if doc.isModified:
                    export_info['close_error'] = 'Document was modified during export and was left open.'
                elif not doc.close(False):
                    export_info['close_error'] = 'Fusion could not close the document.'
            except Exception as error:
                export_info['close_error'] = str(error) or 'Fusion could not close the document.'
    return export_info


def export_assembly(doc, version_id, temporary, progress):
    """Request a cloud archive for the active saved version and verify its download."""
    if app.activeDocument != doc and not doc.activate():
        raise RuntimeError('Could not activate the linked assembly.')
    references = {
        (ref.parentDocument.dataFile.versionId, ref.dataFile.versionId)
        for ref in doc.allDocumentReferences
    }
    if not references or not any(parent == version_id for parent, child in references):
        raise ValueError('Fusion could not resolve the assembly references.')

    def cancelled():
        adsk.doEvents()
        return progress.wasCancelled

    with tempfile.TemporaryDirectory(prefix='UltimateBackupForFusion-') as directory:
        progress.message = f'Waiting for Fusion to package {doc.name} as F3Z...'
        if cancelled():
            raise backup_paths.ArchiveCancelled('Cancelled before requesting F3Z.')
        if app.activeDocument != doc or doc.isModified or doc.dataFile.versionId != version_id:
            raise ValueError('The active assembly or its saved version changed.')
        response = app.executeTextCommand(backup_paths.archive_command(directory))
        if response.strip().lower() != 'success':
            raise RuntimeError(f'Fusion could not start the F3Z download: {response}')
        archive = backup_paths.wait_for_archive(directory, cancelled)
        progress.message = f'Verifying F3Z for {doc.name}...'
        shutil.copyfile(archive, temporary)
    size = assembly_archive.verify_archive(temporary, version_id, references)
    if cancelled():
        raise backup_paths.ArchiveCancelled('Cancelled before publishing F3Z.')
    return size


def export_design(design, base_path, formats, version_id=None, progress=None):
    """Publish each requested file only after Fusion completes the export."""
    manager = design.exportManager
    outcomes = {}
    for extension in formats:
        path = f'{base_path}.{extension}'
        try:
            if os.path.lexists(path):
                raise FileExistsError(f'Output already exists: {path}')
            with tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as staging:
                temporary = os.path.join(staging, os.path.basename(path))
                if extension == 'f3z':
                    size = export_assembly(design.parentDocument, version_id, temporary, progress)
                elif extension == 'f3d':
                    options = manager.createFusionArchiveExportOptions(temporary)
                elif extension == 'step':
                    options = manager.createSTEPExportOptions(temporary)
                elif extension == 'stl':
                    # STL export for 3D printing
                    options = manager.createSTLExportOptions(design.rootComponent, temporary)
                    options.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementMedium
                    options.isBinaryFormat = True
                else:
                    raise ValueError(f'Unknown export format: {extension}')
                if extension != 'f3z':
                    size = backup_paths.verify_export(temporary, manager.execute(options))
                backup_paths.publish_export(temporary, path)
            outcomes[extension] = {'success': True, 'path': path, 'bytes': size}
        except backup_paths.ArchiveCancelled as error:
            outcomes[extension] = {'success': False, 'cancelled': True, 'reason': str(error)}
            break
        except Exception as error:
            failure = archive_failure(error) if extension == 'f3z' else {'success': False, 'error': str(error)}
            outcomes[extension] = {**failure, 'path': path}
            futil.log(f'{extension.upper()} export failed for {path}: {error}')
    return outcomes


def create_post_export_report(export_results, settings):
    """Create a JSON report of export results."""
    # Save in the timestamped directory
    report_path = backup.write_report(settings['directory'], 'results', settings['timestamp'], export_results)
    futil.log(f'Post-export report created: {report_path}')
    return report_path


def command_destroy(args: adsk.core.CommandEventArgs):
    """Called when the command terminates."""
    futil.log(f'{CMD_NAME} Command Destroy Event')
    global local_handlers
    local_handlers = []
