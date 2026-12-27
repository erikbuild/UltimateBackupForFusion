# ABOUTME: Collects a Fusion backup selection and inventories the chosen cloud designs.
# ABOUTME: Exports saved versions to local files and reports every outcome.
import adsk.core
import adsk.fusion
import json
import os
import shutil
import subprocess
import platform
import tempfile
from datetime import datetime
from pathlib import Path
from ... import assembly_archive, backup, backup_index, backup_paths, cloud_export, config, events
from ... import export_checks, export_formats, native_archive, recovery
from . import non_models

app = adsk.core.Application.get()
ui = app.userInterface

# Command identity information
CMD_ID = f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_backupCmd'
ADDIN_TITLE = 'Ultimate Backup for Fusion'
CMD_NAME = 'Run Backup'
BACKUP_EVENT = f'{CMD_ID}_export'
SCOPES = ('all_projects', 'single_project', 'folder', 'resume')
RESUME_HINT = ('Choose your own dated backup folder. Resume uses the saved versions and formats. '
               'Check Job Status first if a cloud export was interrupted.')
HISTORY_HINT = 'Use the same backup directory. Keep earlier folders together.'
FORMATS = export_formats.FORMATS
CMD_Description = 'Back up saved Fusion projects or folders to your computer.'

# Command will be promoted to the panel
IS_PROMOTED = True

# Define the location where the command button will be created
WORKSPACE_ID = 'FusionSolidEnvironment'
TAB_ID = 'ToolsTab'
PANEL_ID = f'{CMD_ID}_panel'
PANEL_NAME = 'Ultimate Backup'
PANEL_BESIDE_ID = 'SolidScriptsAddinsPanel'

# People can move the button to a panel on this tab through the settings file
CUSTOM_PANEL_TAB_ID = 'SolidTab'
PANEL_SETTINGS_PATH = Path(__file__).resolve().parents[2] / 'config.json'

# This file exists while the user has the button unpinned
UNPINNED_PATH = PANEL_SETTINGS_PATH.with_name(f'{CMD_ID}.unpinned')

# The panel that holds the button while the add-in runs
button_panel_id = PANEL_ID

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


def find_or_create_custom_panel(tabs):
    """Return the panel on Solid that the settings file asks for. None keeps the button on Utilities."""
    try:
        settings = json.loads(PANEL_SETTINGS_PATH.read_text(encoding='utf-8'))
        if settings.get('use_custom_panel'):
            panels = tabs.itemById(CUSTOM_PANEL_TAB_ID).toolbarPanels
            panel_id = settings.get('panel_id', 'CustomPlugins_Panel')
            return panels.itemById(panel_id) or panels.add(panel_id, settings.get('panel_name', 'ERIKBUILD'))
    except Exception:
        # An unusable settings file must not take the backup button away.
        events.handle_error('toolbar panel selection')
    return None


def find_or_create_panel():
    """Return the panel for the button, on Utilities unless the settings file asks for one on Solid."""
    tabs = ui.workspaces.itemById(WORKSPACE_ID).toolbarTabs
    custom_panel = find_or_create_custom_panel(tabs)
    if custom_panel:
        return custom_panel
    panels = tabs.itemById(TAB_ID).toolbarPanels
    return panels.itemById(PANEL_ID) or panels.add(PANEL_ID, PANEL_NAME, PANEL_BESIDE_ID, False)


def remember_pin(control):
    """Keep for the next start whether the user has the button pinned."""
    try:
        if control.isPromoted:
            UNPINNED_PATH.unlink(missing_ok=True)
        else:
            UNPINNED_PATH.touch()
    except OSError:
        # A folder that can't be written must not keep the add-in from stopping.
        events.handle_error('remembering the unpinned button')


def start():
    """Executed when add-in is run."""
    global button_panel_id
    cmd_def = ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_Description, ICON_FOLDER)
    events.add_handler(cmd_def.commandCreated, command_created)
    events.add_handler(app.registerCustomEvent(BACKUP_EVENT), run_backup)

    panel = find_or_create_panel()
    button_panel_id = panel.id
    control = panel.controls.addCommand(cmd_def)
    control.isPromotedByDefault = IS_PROMOTED
    control.isPromoted = IS_PROMOTED and not UNPINNED_PATH.exists()


def stop():
    """Executed when add-in is stopped."""
    pending_backup.clear()
    if ui.activeCommand == CMD_ID:
        ui.terminateActiveCommand()
    app.unregisterCustomEvent(BACKUP_EVENT)
    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    panel = workspace.toolbarPanels.itemById(button_panel_id)
    command_control = panel.controls.itemById(CMD_ID) if panel else None
    command_definition = ui.commandDefinitions.itemById(CMD_ID)

    if command_control:
        remember_pin(command_control)
        command_control.deleteMe()
    if panel and panel.controls.count == 0:
        panel.deleteMe()
    if command_definition:
        command_definition.deleteMe()


def command_created(args: adsk.core.CommandCreatedEventArgs):
    """Called when user clicks the button in the UI."""
    events.log(f'{CMD_NAME} Command Created Event')
    if pending_backup.clear():
        ui.messageBox('The previous backup did not start. Select the scope and destination again.', ADDIN_TITLE)

    # Set dialog size for better visibility
    args.command.setDialogInitialSize(500, 600)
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
    for index, label in enumerate(('All Projects in Active Hub', 'Single Project', 'Specific Folder',
                                   'Resume interrupted backup')):
        if not scope_dropdown.listItems.add(label, index == 0):
            args.command.isOKButtonVisible = False
            ui.messageBox('Fusion could not load the backup scopes. Close the dialog and retry.', ADDIN_TITLE)
            return
    scope_dropdown.tooltip = 'Choose what to back up or resume a run from its dated folder.'
    resume_hint = scope_group_inputs.addTextBoxCommandInput('resume_hint', '', RESUME_HINT, 3, True)
    resume_hint.isFullWidth = True
    resume_hint.isVisible = False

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
    more_formats = inputs.addGroupCommandInput('more_formats', 'More formats')
    for index, (name, option) in enumerate(FORMATS.items()):
        group = format_group if index < 3 else more_formats
        checkbox = group.children.addBoolValueInput(f'format_{name}', option.label, True, '', option.default)
        checkbox.tooltip = option.tooltip
    more_formats.isExpanded = False
    categories = inputs.addGroupCommandInput('non_models', 'Include non-model files')
    for name, option in export_formats.NON_MODEL_FORMATS.items():
        if name != 'pdf':
            checkbox = categories.children.addBoolValueInput(f'format_{name}', option.label, True, '', False)
            checkbox.tooltip = option.tooltip
    categories.isExpanded = False
    summary = inputs.addTextBoxCommandInput('more_selected', '', ' ', 1, True)
    summary.isFullWidth = True
    summary.isVisible = False

    # Output directory selection
    output_group = inputs.addGroupCommandInput('output_group', 'Output Settings')
    output_group.isExpanded = True
    output_group_inputs = output_group.children
    changed = output_group_inputs.addBoolValueInput('changed_only', 'Backup only if changed', True, '', False)
    changed.tooltip = ('Export changed versions and missing formats. '
                       'The index points to verified copies in earlier folders.')
    history_hint = output_group_inputs.addTextBoxCommandInput('history_hint', '', HISTORY_HINT, 1, True)
    history_hint.isFullWidth = True
    history_hint.isVisible = False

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
    events.add_handler(args.command.execute, command_execute, local_handlers=local_handlers)
    events.add_handler(args.command.inputChanged, command_input_changed, local_handlers=local_handlers)
    events.add_handler(args.command.validateInputs, command_validate_input, local_handlers=local_handlers)
    events.add_handler(args.command.destroy, command_destroy, local_handlers=local_handlers)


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
        events.log(f'Error populating projects: {str(e)}')


def dropdown_id(dropdown, identifiers):
    item = dropdown.selectedItem
    return backup.selected_id(identifiers, dropdown.listItems.count, item.index) if item else None


def command_input_changed(args: adsk.core.InputChangedEventArgs):
    """Called when user changes any input in the dialog."""
    global _showing_folder_dialog, selected_folder_id, output_directory

    changed_input = args.input
    inputs = args.inputs
    events.log(f'{CMD_NAME} Input Changed: {changed_input.id}')

    if changed_input.id == 'changed_only':
        inputs = changed_input.parentCommand.commandInputs
        inputs.itemById('history_hint').isVisible = changed_input.isVisible and changed_input.value
        return

    if changed_input.id.startswith('format_'):
        inputs = changed_input.parentCommand.commandInputs
        options = inputs.itemById('more_formats').children
        names = [option.id.removeprefix('format_').upper() for option in options if option.value]
        names.extend(option.id.removeprefix('format_').replace('original', 'uploads').title()
                     for option in inputs.itemById('non_models').children if option.value)
        summary = inputs.itemById('more_selected')
        summary.isVisible = bool(names)
        summary.numRows = 1 + len(', '.join(names)) // 50
        summary.text = 'Also exporting ' + ', '.join(names)
        return

    # Handle scope dropdown changes
    if changed_input.id == 'scope_dropdown':
        command = changed_input.parentCommand
        inputs = command.commandInputs
        scope = dropdown_id(changed_input, SCOPES)
        resuming = scope == 'resume'
        if resuming != inputs.itemById('resume_hint').isVisible:
            output_directory = ''
            inputs.itemById('resume_hint').text = RESUME_HINT
            inputs.itemById('resume_hint').numRows = 3
            inputs.itemById('output_text').text = 'Choose the dated run folder' if resuming else 'No directory selected'
        inputs.itemById('resume_hint').isVisible = resuming
        changed = inputs.itemById('changed_only')
        changed.isVisible = not resuming
        inputs.itemById('history_hint').isVisible = not resuming and changed.value
        inputs.itemById('format_group').isVisible = not resuming
        inputs.itemById('more_formats').isVisible = not resuming
        inputs.itemById('non_models').isVisible = not resuming
        inputs.itemById('more_selected').isVisible = not resuming and any(
            option.value for group in ('more_formats', 'non_models') for option in inputs.itemById(group).children
        )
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
            inputs = changed_input.parentCommand.commandInputs
            resuming = dropdown_id(inputs.itemById('scope_dropdown'), SCOPES) == 'resume'
            dialog = ui.createFolderDialog()
            dialog.title = 'Choose the dated backup folder to resume' if resuming else 'Select Backup Output Directory'
            if dialog.showDialog() == adsk.core.DialogResults.DialogOK:
                if resuming:
                    try:
                        run = recovery.RunProgress.resume(dialog.folder, app.data.activeHub.id)
                    except Exception as error:
                        ui.messageBox(f'Cannot resume this folder. {error}', ADDIN_TITLE)
                        return
                    hint = inputs.itemById('resume_hint')
                    hint.text = run.summary()
                    hint.numRows = min(12, 1 + len(hint.text) // 48)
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
    formats = [] if scope == 'resume' else backup.selected_formats([
        name for name in export_formats.ALL_FORMATS if name != 'pdf' and inputs.itemById(f'format_{name}').value
    ])
    # Check that output directory is specified
    if not output_directory or not backup.valid_selection(scope, project_id, folder_id):
        return None
    # Check that at least one format is selected
    if scope != 'resume' and not formats:
        return None
    return {
        'scope': scope, 'selected_project': project_id, 'selected_folder': folder_id,
        'output_dir': output_directory, 'formats': formats,
        'changed_only': scope != 'resume' and inputs.itemById('changed_only').value
    }


def command_validate_input(args: adsk.core.ValidateInputsEventArgs):
    """Validate inputs before allowing OK button."""
    args.areInputsValid = False
    args.areInputsValid = not backup_running and not pending_backup and command_settings(args.inputs) is not None


def command_execute(args: adsk.core.CommandEventArgs):
    """Queue work so document changes run outside the command transaction."""
    events.log(f'{CMD_NAME} Command Execute Event')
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

        if backup_settings['scope'] == 'resume':
            output_folder = backup_settings['output_dir']
            results = resume_backup(output_folder, progressDialog)
            backup_settings.update(timestamp=results['timestamp'], directory=output_folder)
        else:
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
        msg = backup.result_summary(results)
        if results['total_f3z']:
            msg += f'Verified F3Z archives: {results["total_f3z"]}\n'
        if results['total_embedded']:
            msg += f'Files inside parent F3Z archives: {results["total_embedded"]}\n'
        msg += backup.format_summary(results)
        if results['total_requires_f3z']:
            msg += (f'\nF3Z archives still needed: {results["total_requires_f3z"]}\n'
                    'Check the results report, then resume or use File > Export in Fusion.\n')
        if results['errors']:
            msg += f'\n{backup.error_summary(results)}\n'
        if results['total_close_errors']:
            msg += '\nFusion left documents open. See the results report.\n'
        if results.get('conflicts'):
            msg += f'\nExisting outputs left untouched: {results["conflicts"]}. Check the results report.\n'
        if results.get('deferred_designs'):
            msg += f'\nFiles deferred after repeated interruptions: {results["deferred_designs"]}.\n'
        if results.get('staging_folders'):
            msg += f'\nTemporary folders left in place: {len(results["staging_folders"])}. See the report.\n'
        if results.get('scan_cancelled') and not results['total_scan_errors']:
            msg += '\nStart a fresh backup to finish scanning.\n'
        elif not results.get('scan_cancelled') and (
                results['total_unprocessed'] or results['total_failed'] or results['total_partial']):
            msg += '\nChoose Resume interrupted backup and select this dated folder to continue.\n'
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
                events.log(f'Failed to open folder: {str(e)}')

    except Exception as e:
        if progressDialog:
            progressDialog.hide()
        location = backup_settings.get('directory', backup_settings['output_dir'])
        ui.messageBox(f'Backup failed: {e}\n\nDestination: {location}', ADDIN_TITLE)
        events.log(f'Backup error: {str(e)}')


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
    retries = backup.ScanRetries()
    try:
        for index, (project, folder) in enumerate(roots, 1):
            if progressDialog.wasCancelled or retries.stopped:
                break
            try:
                project_data = analyze_project(project, folder, progressDialog, errors, retries)
                analysis_data['projects'].append(project_data)
                analysis_data['total_files'] += project_data['file_count']
            except Exception as error:
                errors.append(f'Cannot read project {index}: {error}')
    except Exception as error:
        errors.append(f'Cannot read the backup selection: {error}')
    analysis_data['cancelled'] = progressDialog.wasCancelled
    return analysis_data


def analyze_project(project, folder, progressDialog, errors, retries):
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
    folder_data = analyze_folder(root_folder, progressDialog, errors, retries)
    project_data['folders'].append(folder_data)
    project_data['file_count'] = folder_data['file_count']
    return project_data


def analyze_folder(folder, progressDialog, errors, retries):
    """Recursively analyze a folder and its contents."""
    folder_data = {
        'name': folder.name,
        'id': folder.id,
        'files': [],
        'subfolders': [],
        'file_count': 0
    }
    name = folder_data['name']
    scanning = f'Analyzing {name}...'
    progressDialog.message = scanning
    adsk.doEvents()
    if progressDialog.wasCancelled:
        return folder_data

    def pause(seconds):
        progressDialog.message = f'Waiting {seconds} seconds before retrying {name}...'
        events.log(f'Fusion listing unavailable. Waiting {seconds} seconds before retrying.')
        try:
            return backup.wait_cancelled(seconds, lambda: check_cancelled(progressDialog))
        finally:
            progressDialog.message = scanning

    # Get all data files in this folder
    try:
        files = retries.read_listing(lambda: folder.dataFiles.asArray(), pause)
        for index, data_file in enumerate(files):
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
                errors.append(f'Cannot read item {index + 1} in {name}: {error}')
    except Exception as error:
        if progressDialog.wasCancelled:
            return folder_data
        errors.append(f'Cannot list files in {name}: {error}')
        if retries.stopped:
            return folder_data

    # Recursively process subfolders
    try:
        subfolders = retries.read_listing(lambda: folder.dataFolders.asArray(), pause)
        for index, subfolder in enumerate(subfolders):
            if progressDialog.wasCancelled or retries.stopped:
                break
            try:
                subfolder_data = analyze_folder(subfolder, progressDialog, errors, retries)
            except Exception as error:
                errors.append(f'Cannot read subfolder {index + 1} in {name}: {error}')
                continue
            folder_data['subfolders'].append(subfolder_data)
            folder_data['file_count'] += subfolder_data['file_count']
    except Exception as error:
        if not progressDialog.wasCancelled:
            errors.append(f'Cannot read subfolders of {name}: {error}')
    return folder_data


def create_pre_export_report(analysis_data, settings):
    """Record the inventory before opening any documents."""
    report_data = backup.inventory_report(analysis_data, settings)
    report_path = backup.write_report(settings['directory'], 'analysis', settings['timestamp'], report_data)
    events.log(f'Pre-export report created: {report_path}')
    return report_path


def resume_backup(directory, progress):
    """Continue an existing inventory without scanning or substituting newer versions."""
    run = recovery.RunProgress.resume(directory, app.data.activeHub.id)
    run.preserve_results()
    return export_inventory(run, progress)


def perform_backup(analysis_data, settings, progressDialog):
    """Perform the actual backup export."""
    if analysis_data['cancelled']:
        results = backup.report_results(settings['timestamp'], analysis_data['total_files'], [],
                                        cancelled=True, scan_errors=analysis_data['errors'])
        results['scan_cancelled'] = True
        return results
    run = recovery.RunProgress.start(settings['directory'], settings['timestamp'])
    return export_inventory(run, progressDialog)


def export_inventory(run, progressDialog):
    """Export the recorded selection, merging verified files with each attempt."""
    exports = []
    cloud_paused = False
    errors = []
    total = len(run.targets)
    conflicts = 0
    pending_members = []
    declined = confirmed = False
    original = app.activeDocument
    try:
        # Export files from all folders
        for current, target in enumerate(run.targets, 1):
            # Check if user cancelled
            if check_cancelled(progressDialog):
                break

            # Update progress dialog
            progressDialog.message = f'Processing: {target["name"]} ({current}/{total})'
            remaining, prior = [], {}
            if export_formats.for_file(run.formats, target['extension']):
                remaining, prior = run.remaining(current, target)
                if check_cancelled(progressDialog):
                    break
                prompt = '' if confirmed else run.export_prompt(remaining)
                if prompt:
                    answer = ui.messageBox(
                        prompt + '\n\nExport all missing files for this selection? This may start cloud conversions.',
                        ADDIN_TITLE, adsk.core.MessageBoxButtonTypes.YesNoButtonType,
                        adsk.core.MessageBoxIconTypes.QuestionIconType
                    )
                    if answer != adsk.core.DialogResults.DialogYes:
                        declined = True
                        break
                    confirmed = True
                if app.data.activeHub.id != run.analysis['hub_id']:
                    raise ValueError('The active hub changed. Switch back to the original hub and resume.')
                conflicts += sum(not item['success'] and not item.get('deferred') for item in prior.values())
                if remaining:
                    run.record(current, target, 'opening', formats=remaining)

            def verified(name, path):
                run.verified(current, target, name, path)

            outcome = export_file(target, remaining, progressDialog, cloud_paused, prior, verified, run.formats)
            project = outcome['formats'].get('electronics')
            if project and project['success']:
                if project.get('reused'):
                    try:
                        project['members'] = native_archive.verify_archive(
                            project['path'], 'fprj', target['version_id'], None)
                    except (OSError, ValueError) as error:
                        outcome['formats']['electronics'] = backup.format_failure('electronics', error)
                        outcome['status'] = 'failed'
                else:
                    project['files'] = run.exports[current, 'electronics']['files']
            exports.append(outcome)
            if outcome['status'] == 'pending':
                pending_members.append((current, target, outcome))
            else:
                run.finish(current, target, outcome)
            if any(item.get('timed_out') for item in outcome['formats'].values()):
                cloud_paused = True
                errors.append(backup.CLOUD_PAUSED)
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

    if 'electronics' in run.formats:
        backup.resolve_electronics(exports, declined or progressDialog.wasCancelled)
        try:
            for index, target, outcome in pending_members:
                run.finish(index, target, outcome)
        except recovery.CheckpointError as error:
            errors.append(str(error))
    results = backup.report_results(
        run.analysis['timestamp'], total, exports,
        declined or progressDialog.wasCancelled, errors, scan_errors=run.analysis['errors']
    )
    results['conflicts'] = conflicts
    results['deferred_designs'] = run.deferred_designs
    results['staging_folders'] = run.staging_folders

    def verification_progress(index, count):
        progressDialog.message = f'Verifying backup files for the index ({index}/{count})'
        progressDialog.progressValue = int(index * 100 / count)
        adsk.doEvents()
        return results['status'] == 'cancelled' or not progressDialog.wasCancelled

    backup_index.write(run, results, verification_progress)
    return results


def export_file(target, formats, progressDialog, cloud_paused=False, prior=None, verified=None, selections=()):
    """Export the inventoried version and preserve every user-owned document."""
    export_info = {
        'project': target['project'],
        'folder': target['folder'],
        'file': target['name'],
        'id': target['id'],
        'version_id': target['version_id'],
        'version_number': target['version_number'],
        'formats': dict(prior or {})
    }
    export_info['extension'] = target['extension']
    if not formats and not prior:
        export_info.update(backup.indirect_file(target['extension'], selections))
        return export_info

    doc = None
    owned = False
    linked = False
    remaining = formats
    outcomes = export_info['formats']
    export_info['file_type'] = backup.file_type(target['extension'])
    if not formats:
        export_info['status'] = backup.export_status(outcomes)
        return export_info
    try:
        # Find the data file
        data_file = app.data.findFileById(target['version_id'])
        if not data_file or data_file.versionId != target['version_id'] or data_file.id != target['id']:
            raise ValueError('The analyzed version is unavailable.')
        if not data_file.isComplete:
            raise ValueError('Fusion is still processing this version. Retry when the upload completes.')

        if data_file.fileExtension.lower() != target['extension']:
            raise ValueError('The file type does not match the saved inventory.')
        if target['extension'] != 'f3d':
            if cloud_paused:
                outcomes.update(backup.deferred_exports(remaining))
                remaining = [name for name in remaining if name not in outcomes]
            if remaining:
                non_models.export(app, data_file, target, remaining, export_info, verified,
                                  lambda: check_cancelled(progressDialog), progressDialog)
            export_info['status'] = backup.export_status(outcomes)
            return export_info

        try:
            linked = data_file.hasChildReferences
        except Exception as error:
            linked = True
            if 'fusion' in formats:
                outcomes['fusion'] = {'success': False, 'error': f'Cannot check external references: {error}'}
        remaining = backup.design_formats([name for name in formats if name not in outcomes], linked)
        if cloud_paused:
            outcomes.update(backup.deferred_exports(remaining))
            remaining = [name for name in remaining if name not in outcomes]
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
            visible = linked or any(name in backup_paths.LOCAL_TRANSLATORS or name in export_formats.CLOUD_FORMATS
                                    for name in remaining)
            doc = app.documents.open(data_file, visible)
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
        # Export in each requested format
        outcomes.update(export_design(design, target['base_path'], remaining, target['version_id'],
                                      progressDialog, verified))
        export_info['status'] = backup.export_status(outcomes)
    except recovery.CheckpointError:
        raise
    except Exception as error:
        outcomes.update(backup.unfinished_exports(remaining, outcomes, error))
        export_info['status'] = backup.export_status(outcomes)
        export_info['error'] = str(error)
        events.log(f'Export failed for {target["name"]}: {error}')
    finally:
        # Always close the document if it was opened
        if owned and doc.isValid:
            try:
                if doc.isModified:
                    export_info['close_error'] = 'Document was modified during export and was left open.'
                elif not doc.close(False):
                    export_info['close_error'] = 'Fusion could not close the document.'
                else:
                    progressDialog.message = 'Waiting for Fusion to finish closing the design...'
                    backup.wait_for_cleanup(linked, lambda: check_cancelled(progressDialog))
            except Exception as error:
                export_info['close_error'] = str(error) or 'Fusion could not close the document.'
    return export_info


def check_cancelled(progress):
    """Allow Fusion to deliver cancellation and finish pending UI work."""
    adsk.doEvents()
    return progress.wasCancelled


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
        return check_cancelled(progress)

    def request(command):
        response = app.executeTextCommand(command)
        if response.strip().lower() != 'success':
            raise RuntimeError(f'Fusion could not start the F3Z download: {response}')

    with tempfile.TemporaryDirectory(prefix='UltimateBackupForFusion-') as directory:
        progress.message = f'Waiting for Fusion to package {doc.name} as F3Z...'
        if cancelled():
            raise backup_paths.ArchiveCancelled('Cancelled before requesting F3Z.')
        if app.activeDocument != doc or doc.isModified or doc.dataFile.versionId != version_id:
            raise ValueError('The active assembly or its saved version changed.')
        archive = backup_paths.download_archive(directory, doc.dataFile.name, request, cancelled)
        progress.message = f'Verifying F3Z for {doc.name}...'
        shutil.copyfile(archive, temporary)
    size = assembly_archive.verify_archive(temporary, version_id, references)
    if cancelled():
        raise backup_paths.ArchiveCancelled('Cancelled before publishing F3Z.')
    return size


def check_document(doc, version_id):
    """Prevent an export of unsaved edits or a different version after Fusion processes events."""
    if version_id and (not doc.isValid or doc.isModified or doc.dataFile.versionId != version_id):
        raise ValueError('The design or its saved version changed. Save or close it and retry.')


def activate_document(doc, version_id):
    if app.activeDocument != doc and not doc.activate():
        raise RuntimeError('Could not activate the design for export.')
    if app.activeDocument != doc:
        raise ValueError('Fusion switched to another design before export.')
    check_document(doc, version_id)


def export_local(design, format_id, path, version_id):
    """Export the whole design, using the active document for the desktop translators."""
    manager = design.exportManager
    if format_id in backup_paths.LOCAL_TRANSLATORS or format_id == 'usdz':
        # Keep user-controlled names out of text commands and USDZ's internal file references.
        with tempfile.TemporaryDirectory(prefix='FusionExport-') as folder:
            source = Path(folder) / ('model' + path.suffix)
            if format_id == 'usdz':
                succeeded = manager.execute(manager.createUSDExportOptions(str(source)))
            else:
                activate_document(design.parentDocument, version_id)
                response = app.executeTextCommand(backup_paths.local_command(source, format_id))
                if response.strip().lower() != 'ok':
                    raise RuntimeError(f'Fusion could not export {path.name}: {response}')
                succeeded = True
            backup_paths.verify_export(source, succeeded)
            shutil.copyfile(source, path)
        return True
    if format_id == 'f3d':
        options = manager.createFusionArchiveExportOptions(str(path))
    elif format_id == 'iges':
        options = manager.createIGESExportOptions(str(path))
    elif format_id == 'smt':
        options = manager.createSMTExportOptions(str(path))
    elif format_id in ('stl', '3mf', 'obj'):
        factory = {'stl': manager.createSTLExportOptions, '3mf': manager.createC3MFExportOptions,
                   'obj': manager.createOBJExportOptions}[format_id]
        options = factory(design.rootComponent, str(path))
        options.isOneFilePerBody = False
        options.sendToPrintUtility = False
        options.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementMedium
        if format_id == 'obj':
            options.unitType = design.fusionUnitsManager.distanceDisplayUnits
        if format_id == 'stl':
            # STL export for 3D printing
            options.isBinaryFormat = True
    else:
        raise ValueError(f'Unknown export format: {format_id}')
    return manager.execute(options)


def export_cloud(doc, version_id, format_id, staging, base_path, cancelled):
    """Request the saved design by lineage and reject a change of version during translation."""
    if not version_id:
        raise ValueError('Cloud conversion requires a saved design.')
    with tempfile.TemporaryDirectory(prefix='FusionExport-') as directory:
        activate_document(doc, version_id)
        data_file = doc.dataFile
        if data_file.latestVersion.versionId != version_id:
            raise ValueError('A newer version is available. Scan the project again.')
        command = cloud_export.command(format_id, directory, data_file.id)
        response = app.executeTextCommand(command)
        if response.strip().lower() != 'success':
            raise RuntimeError(f'Fusion could not start the {format_id.upper()} export: {response}')
        source = cloud_export.wait_for_download(format_id, directory, cancelled)
        if data_file.latestVersion.versionId != version_id:
            raise ValueError('The saved version changed during cloud export. Scan the project again.')
        return cloud_export.stage_download(source, staging, base_path, format_id)


def export_design(design, base_path, formats, version_id=None, progress=None, verified=None):
    """Publish each requested file only after Fusion completes the export."""
    def cancelled():
        if progress is None:
            return False
        return check_cancelled(progress)

    doc = design.parentDocument
    outcomes = {}
    for name in formats:
        path = None
        try:
            path = export_formats.output_path(base_path, name)
            if cancelled():
                raise InterruptedError('Backup cancelled before export.')
            check_document(doc, version_id)
            if progress:
                label = FORMATS[name].label if name in FORMATS else name.upper()
                progress.message = f'Exporting {doc.name} as {label}...'
            destination = path.parent if name == 'obj' else path
            if os.path.lexists(destination):
                raise FileExistsError(f'Output already exists: {destination}')
            with backup_paths.stage_export(destination) as staging:
                temporary = Path(staging) / path.name
                if name == 'f3z':
                    size = export_assembly(doc, version_id, temporary, progress)
                else:
                    if name in export_formats.CLOUD_FORMATS:
                        temporary, path = export_cloud(doc, version_id, name, staging, base_path, cancelled)
                        succeeded = True
                    else:
                        succeeded = export_local(design, name, temporary, version_id)
                    size = backup_paths.verify_export(temporary, succeeded)
                    if name not in ('f3d', 'stl'):
                        export_checks.verify_format(temporary, name)
                if cancelled():
                    raise InterruptedError('Backup cancelled before publication.')
                check_document(doc, version_id)
                if name == 'obj':
                    backup_paths.publish_obj(Path(staging), path.parent, verified)
                else:
                    backup_paths.publish_export(temporary, path, name=name, verified=verified)
            outcomes[name] = {'success': True, 'path': str(path), 'bytes': size}
        except recovery.CheckpointError:
            raise
        except InterruptedError as error:
            outcomes[name] = backup.format_failure(name, error)
            outcomes.update(backup.unfinished_exports(formats, outcomes, InterruptedError('Cancelled before export.')))
            break
        except Exception as error:
            failure = backup.format_failure(name, error)
            outcomes[name] = {**failure, 'path': str(path) if path else None}
            events.log(f'{name.upper()} export failed for {path}: {error}')
            if failure.get('timed_out'):
                outcomes.update(backup.unfinished_exports(formats, outcomes, backup.CLOUD_PAUSED))
                break
    return outcomes


def create_post_export_report(export_results, settings):
    """Create a JSON report of export results."""
    # Save in the timestamped directory
    report_path = backup.write_report(settings['directory'], 'results', settings['timestamp'], export_results)
    events.log(f'Post-export report created: {report_path}')
    return report_path


def command_destroy(args: adsk.core.CommandEventArgs):
    """Called when the command terminates."""
    events.log(f'{CMD_NAME} Command Destroy Event')
    global local_handlers
    local_handlers = []
