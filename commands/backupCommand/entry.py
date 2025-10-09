import adsk.core
import adsk.fusion
import os
import json
import subprocess
import platform
from datetime import datetime
from ...lib import fusionAddInUtils as futil
from ... import config

app = adsk.core.Application.get()
ui = app.userInterface

# Command identity information
CMD_ID = f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_backupCmd'
CMD_NAME = 'Ultimate Fusion Backup'
CMD_Description = 'Comprehensive backup solution for Fusion 360 projects'

# Command will be promoted to the panel
IS_PROMOTED = True

# Define the location where the command button will be created
WORKSPACE_ID = 'FusionSolidEnvironment'
PANEL_ID = 'SolidScriptsAddinsPanel'
COMMAND_BESIDE_ID = 'ScriptsManagerCommand'

# Resource location for command icons
ICON_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', '')

# Local list of event handlers
local_handlers = []

# Guard flag to prevent double-triggering of browse dialogs
_showing_folder_dialog = False

# Global variables for backup process
backup_settings = {
    'output_dir': '',
    'scope': 'all_projects',  # all_projects, single_project, folder
    'selected_project': None,
    'selected_folder': None,
    'formats': {'f3d': True, 'step': False, 'stl': False},
    'timestamp': ''
}


def start():
    """Executed when add-in is run."""
    cmd_def = ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_Description, ICON_FOLDER)
    futil.add_handler(cmd_def.commandCreated, command_created)

    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    panel = workspace.toolbarPanels.itemById(PANEL_ID)
    control = panel.controls.addCommand(cmd_def, COMMAND_BESIDE_ID, False)
    control.isPromoted = IS_PROMOTED


def stop():
    """Executed when add-in is stopped."""
    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    panel = workspace.toolbarPanels.itemById(PANEL_ID)
    command_control = panel.controls.itemById(CMD_ID)
    command_definition = ui.commandDefinitions.itemById(CMD_ID)

    if command_control:
        command_control.deleteMe()
    if command_definition:
        command_definition.deleteMe()


def command_created(args: adsk.core.CommandCreatedEventArgs):
    """Called when user clicks the button in the UI."""
    futil.log(f'{CMD_NAME} Command Created Event')

    # Set dialog size for better visibility
    args.command.dialogWidth = 550
    args.command.dialogHeight = 650

    inputs = args.command.commandInputs

    # Backup scope selection
    scope_group = inputs.addGroupCommandInput('scope_group', 'Backup Scope')
    scope_group.isExpanded = True
    scope_group_inputs = scope_group.children

    scope_dropdown = scope_group_inputs.addDropDownCommandInput(
        'scope_dropdown',
        'Select Backup Scope',
        adsk.core.DropDownStyles.LabeledIconDropDownStyle
    )
    scope_dropdown.listItems.add('All Projects', True)
    scope_dropdown.listItems.add('Single Project', False)
    scope_dropdown.listItems.add('Specific Folder', False)
    scope_dropdown.tooltip = 'Choose what to backup'

    # Project selection (initially hidden, shown when Single Project is selected)
    project_dropdown = scope_group_inputs.addDropDownCommandInput(
        'project_dropdown',
        'Select Project',
        adsk.core.DropDownStyles.LabeledIconDropDownStyle
    )
    project_dropdown.isVisible = False
    populate_projects(project_dropdown)

    # Folder selection (initially hidden, shown when Specific Folder is selected)
    folder_text = scope_group_inputs.addTextBoxCommandInput(
        'folder_text',
        'Folder Path',
        'Select folder using browser below',
        2,
        True
    )
    folder_text.isVisible = False

    folder_button = scope_group_inputs.addBoolValueInput(
        'folder_button',
        'Browse for Folder',
        False
    )
    folder_button.isVisible = False

    # File format selection
    format_group = inputs.addGroupCommandInput('format_group', 'Export Formats')
    format_group.isExpanded = True
    format_group_inputs = format_group.children

    format_group_inputs.addBoolValueInput('format_f3d', 'F3D (Fusion 360 Archive)', True, '', True)
    format_group_inputs.addBoolValueInput('format_step', 'STEP (Standard for Exchange)', True, '', False)
    format_group_inputs.addBoolValueInput('format_stl', 'STL (3D Printing)', True, '', False)

    # Output directory selection
    output_group = inputs.addGroupCommandInput('output_group', 'Output Settings')
    output_group.isExpanded = True
    output_group_inputs = output_group.children

    output_text = output_group_inputs.addTextBoxCommandInput(
        'output_text',
        'Backup Directory',
        'Click Browse to select',
        2,
        True
    )

    output_button = output_group_inputs.addBoolValueInput(
        'output_button',
        'Browse for Output Directory',
        False
    )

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
        data_projects = app.data.dataProjects
        if data_projects:
            project_count = 0
            for project in data_projects:
                dropdown.listItems.add(project.name, False)
                project_count += 1

            if project_count == 0:
                dropdown.listItems.add('(No projects found)', False)
                futil.log('No projects found in Fusion 360 account')
        else:
            dropdown.listItems.add('(No projects available)', False)
            futil.log('No data projects available')
    except Exception as e:
        dropdown.listItems.clear()
        dropdown.listItems.add('(Error loading projects)', False)
        futil.log(f'Error populating projects: {str(e)}')


def command_input_changed(args: adsk.core.InputChangedEventArgs):
    """Called when user changes any input in the dialog."""
    global _showing_folder_dialog

    changed_input = args.input
    inputs = args.inputs

    futil.log(f'{CMD_NAME} Input Changed: {changed_input.id}')

    # Handle scope dropdown changes
    if changed_input.id == 'scope_dropdown':
        scope_dropdown = inputs.itemById('scope_dropdown')
        project_dropdown = inputs.itemById('project_dropdown')
        folder_text = inputs.itemById('folder_text')
        folder_button = inputs.itemById('folder_button')

        selected_scope = scope_dropdown.selectedItem.name

        if selected_scope == 'Single Project':
            # Repopulate projects when switching to this mode
            populate_projects(project_dropdown)
            project_dropdown.isVisible = True
            folder_text.isVisible = False
            folder_button.isVisible = False
            backup_settings['scope'] = 'single_project'
        elif selected_scope == 'Specific Folder':
            # Repopulate projects when switching to this mode
            populate_projects(project_dropdown)
            project_dropdown.isVisible = True
            folder_text.isVisible = True
            folder_button.isVisible = True
            backup_settings['scope'] = 'folder'
        else:  # All Projects
            project_dropdown.isVisible = False
            folder_text.isVisible = False
            folder_button.isVisible = False
            backup_settings['scope'] = 'all_projects'

    # Handle output directory browse button
    elif changed_input.id == 'output_button':
        # Prevent double-trigger by checking guard flag
        if _showing_folder_dialog:
            return

        output_button = inputs.itemById('output_button')

        # Only show dialog if button is checked
        if output_button.value:
            # Set guard flag and reset button
            _showing_folder_dialog = True
            output_button.value = False

            try:
                folder_dialog = ui.createFolderDialog()
                folder_dialog.title = 'Select Backup Output Directory'

                if folder_dialog.showDialog() == adsk.core.DialogResults.DialogOK:
                    output_path = folder_dialog.folder
                    output_text = inputs.itemById('output_text')
                    output_text.text = output_path
                    backup_settings['output_dir'] = output_path
            finally:
                # Always clear guard flag
                _showing_folder_dialog = False

    # Handle folder browse button
    elif changed_input.id == 'folder_button':
        # Prevent double-trigger by checking guard flag
        if _showing_folder_dialog:
            return

        folder_button = inputs.itemById('folder_button')

        # Only show dialog if button is checked
        if folder_button.value:
            # Set guard flag and reset button
            _showing_folder_dialog = True
            folder_button.value = False

            try:
                # For folder selection, we'll need to show the data panel browser
                # This is a simplified version - actual folder browsing in Fusion's data panel
                # would require additional dialog implementation
                folder_text = inputs.itemById('folder_text')
                ui.messageBox('Please enter the folder path manually in the format:\nProjectName/Folder/Subfolder')
            finally:
                # Always clear guard flag
                _showing_folder_dialog = False


def command_validate_input(args: adsk.core.ValidateInputsEventArgs):
    """Validate inputs before allowing OK button."""
    inputs = args.inputs

    output_text = inputs.itemById('output_text')
    format_f3d = inputs.itemById('format_f3d')
    format_step = inputs.itemById('format_step')
    format_stl = inputs.itemById('format_stl')

    # Check that output directory is specified
    if not output_text.text or output_text.text == 'Click Browse to select':
        args.areInputsValid = False
        return

    # Check that at least one format is selected
    if not (format_f3d.value or format_step.value or format_stl.value):
        args.areInputsValid = False
        return

    args.areInputsValid = True


def command_execute(args: adsk.core.CommandEventArgs):
    """Execute the backup operation."""
    futil.log(f'{CMD_NAME} Command Execute Event')

    inputs = args.command.commandInputs

    # Get settings from inputs
    backup_settings['timestamp'] = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_settings['output_dir'] = inputs.itemById('output_text').text
    backup_settings['formats']['f3d'] = inputs.itemById('format_f3d').value
    backup_settings['formats']['step'] = inputs.itemById('format_step').value
    backup_settings['formats']['stl'] = inputs.itemById('format_stl').value

    scope_dropdown = inputs.itemById('scope_dropdown')
    selected_scope = scope_dropdown.selectedItem.name

    if selected_scope == 'Single Project':
        project_dropdown = inputs.itemById('project_dropdown')
        if project_dropdown.selectedItem:
            backup_settings['selected_project'] = project_dropdown.selectedItem.name
    elif selected_scope == 'Specific Folder':
        folder_text = inputs.itemById('folder_text')
        backup_settings['selected_folder'] = folder_text.text

    # Create progress dialog
    progressDialog = ui.createProgressDialog()
    progressDialog.cancelButtonText = 'Cancel'
    progressDialog.isBackgroundTranslucent = False
    progressDialog.isCancelButtonShown = True

    try:
        # Phase 1: Analyze and create pre-export report
        progressDialog.show('Ultimate Fusion Backup', 'Analyzing files...', 0, 100, 0)

        analysis_data = analyze_backup_scope(backup_settings)
        pre_export_report = create_pre_export_report(analysis_data, backup_settings)

        # Phase 2: Perform backup
        progressDialog.message = f'Starting backup of {analysis_data["total_files"]} files...'

        export_results = perform_backup(analysis_data, backup_settings, progressDialog)

        # Check if user cancelled
        if progressDialog.wasCancelled:
            progressDialog.hide()
            ui.messageBox('Backup cancelled by user', 'Cancelled')
            return

        # Phase 3: Create post-export report
        progressDialog.message = 'Creating final report...'
        progressDialog.progressValue = 100

        post_export_report = create_post_export_report(export_results, backup_settings)

        # Hide progress dialog
        progressDialog.hide()

        # Show completion message
        msg = f'Backup completed!\n\n'
        msg += f'Files analyzed: {analysis_data["total_files"]}\n'
        msg += f'Files exported: {export_results["successful"]}\n'
        msg += f'Files skipped: {export_results["skipped"]}\n'
        msg += f'Files failed: {export_results["failed"]}\n\n'
        msg += f'Reports saved to:\n{backup_settings["output_dir"]}'

        ui.messageBox(msg, 'Backup Complete')

        # Ask if user wants to open the output folder
        output_folder = os.path.join(backup_settings['output_dir'], backup_settings['timestamp'])
        result = ui.messageBox(
            'Would you like to open the backup folder?',
            'Open Folder',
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
        ui.messageBox(f'Backup failed: {str(e)}', 'Error')
        futil.log(f'Backup error: {str(e)}')


def analyze_backup_scope(settings):
    """Analyze the scope and return information about files to backup."""
    analysis_data = {
        'projects': [],
        'total_files': 0,
        'timestamp': settings['timestamp']
    }

    data_projects = app.data.dataProjects

    if settings['scope'] == 'all_projects':
        # Analyze all projects
        for project in data_projects:
            project_data = analyze_project(project)
            analysis_data['projects'].append(project_data)
            analysis_data['total_files'] += project_data['file_count']

    elif settings['scope'] == 'single_project':
        # Analyze single project
        for project in data_projects:
            if project.name == settings['selected_project']:
                project_data = analyze_project(project)
                analysis_data['projects'].append(project_data)
                analysis_data['total_files'] += project_data['file_count']
                break

    elif settings['scope'] == 'folder':
        # Analyze specific folder
        # Parse folder path (format: ProjectName/Folder/Subfolder)
        if settings['selected_folder']:
            parts = settings['selected_folder'].split('/')
            if len(parts) > 0:
                project_name = parts[0]
                for project in data_projects:
                    if project.name == project_name:
                        folder_data = analyze_folder_path(project, parts[1:])
                        analysis_data['projects'].append(folder_data)
                        analysis_data['total_files'] += folder_data['file_count']
                        break

    return analysis_data


def analyze_project(project):
    """Analyze a project and return file information."""
    project_data = {
        'name': project.name,
        'folders': [],
        'file_count': 0
    }

    # Recursively analyze root folder
    root_folder = project.rootFolder
    folder_data = analyze_folder(root_folder)
    project_data['folders'].append(folder_data)
    project_data['file_count'] = folder_data['file_count']

    return project_data


def analyze_folder(folder):
    """Recursively analyze a folder and its contents."""
    folder_data = {
        'name': folder.name,
        'files': [],
        'subfolders': [],
        'file_count': 0
    }

    # Get all data files in this folder
    for data_file in folder.dataFiles:
        file_info = {
            'name': data_file.name,
            'id': data_file.id,
            'version_number': data_file.versionNumber
        }
        folder_data['files'].append(file_info)
        folder_data['file_count'] += 1

    # Recursively process subfolders
    for subfolder in folder.dataFolders:
        subfolder_data = analyze_folder(subfolder)
        folder_data['subfolders'].append(subfolder_data)
        folder_data['file_count'] += subfolder_data['file_count']

    return folder_data


def analyze_folder_path(project, folder_path):
    """Analyze a specific folder path within a project."""
    current_folder = project.rootFolder

    # Navigate to the specified folder
    for folder_name in folder_path:
        found = False
        for subfolder in current_folder.dataFolders:
            if subfolder.name == folder_name:
                current_folder = subfolder
                found = True
                break
        if not found:
            break

    # Analyze the target folder
    folder_data = analyze_folder(current_folder)

    return {
        'name': project.name,
        'folders': [folder_data],
        'file_count': folder_data['file_count']
    }


def create_pre_export_report(analysis_data, settings):
    """Create a JSON report of what will be exported."""
    # Create the timestamped directory if it doesn't exist
    timestamp_dir = os.path.join(settings['output_dir'], settings['timestamp'])
    os.makedirs(timestamp_dir, exist_ok=True)

    report_path = os.path.join(
        timestamp_dir,
        f'backup_analysis_{settings["timestamp"]}.json'
    )

    report_data = {
        'timestamp': settings['timestamp'],
        'scope': settings['scope'],
        'selected_formats': [k for k, v in settings['formats'].items() if v],
        'total_files': analysis_data['total_files'],
        'projects': analysis_data['projects']
    }

    with open(report_path, 'w') as f:
        json.dump(report_data, f, indent=2)

    futil.log(f'Pre-export report created: {report_path}')
    return report_path


def perform_backup(analysis_data, settings, progressDialog):
    """Perform the actual backup export."""
    export_results = {
        'successful': 0,
        'failed': 0,
        'skipped': 0,
        'exports': [],
        'current_file': 0,
        'total_files': analysis_data['total_files']
    }

    data_projects = app.data.dataProjects

    # Process each project
    for project_data in analysis_data['projects']:
        # Check if user cancelled
        if progressDialog.wasCancelled:
            break

        # Find the project
        project = None
        for p in data_projects:
            if p.name == project_data['name']:
                project = p
                break

        if not project:
            continue

        # Export files from all folders
        for folder_data in project_data['folders']:
            export_folder_files(
                project,
                project.rootFolder,
                folder_data,
                settings,
                export_results,
                progressDialog
            )

    return export_results


def export_folder_files(project, current_folder, folder_data, settings, results, progressDialog):
    """Export all files from a folder and its subfolders."""
    # Process files in this folder
    for file_info in folder_data['files']:
        # Check if user cancelled
        if progressDialog.wasCancelled:
            return

        # Find the data file
        data_file = None
        for df in current_folder.dataFiles:
            if df.id == file_info['id']:
                data_file = df
                break

        if data_file:
            export_file(project, current_folder, data_file, settings, results, progressDialog)

    # Process subfolders
    for subfolder_data in folder_data['subfolders']:
        # Check if user cancelled
        if progressDialog.wasCancelled:
            return

        # Find the subfolder
        subfolder = None
        for sf in current_folder.dataFolders:
            if sf.name == subfolder_data['name']:
                subfolder = sf
                break

        if subfolder:
            export_folder_files(project, subfolder, subfolder_data, settings, results, progressDialog)


def export_file(project, folder, data_file, settings, results, progressDialog):
    """Export a single file in requested formats."""
    # Update progress
    results['current_file'] += 1
    current = results['current_file']
    total = results['total_files']

    # Calculate progress percentage
    percent = int((current / total) * 100)

    # Update progress dialog
    progressDialog.message = f'Processing: {data_file.name} ({current}/{total})'
    progressDialog.progressValue = percent

    export_info = {
        'project': project.name,
        'folder': folder.name,
        'file': data_file.name,
        'formats': {}
    }

    doc = None
    try:
        # Create output directory structure
        output_base = os.path.join(
            settings['output_dir'],
            settings['timestamp'],
            project.name,
            folder.name
        )
        os.makedirs(output_base, exist_ok=True)

        # Open the document
        doc = app.documents.open(data_file)
        if not doc:
            raise Exception("Could not open document")

        # Try to detect document type - handle both None returns and exceptions
        design = None
        is_drawing = False

        try:
            design = doc.products.itemByProductType('DesignProductType')
        except:
            # If we can't get design product, check if it's a drawing
            pass

        if not design:
            try:
                drawing = doc.products.itemByProductType('DrawingProductType')
                if drawing:
                    is_drawing = True
            except:
                pass

        # Handle drawings - skip them
        if is_drawing or (not design and 'drawing' in data_file.name.lower()):
            export_info['file_type'] = 'drawing'
            export_info['status'] = 'skipped'
            export_info['reason'] = 'Drawing files are not supported for F3D/STEP/STL export'
            results['skipped'] += 1
            futil.log(f'Skipped drawing file: {data_file.name}')
            results['exports'].append(export_info)
            return  # Exit early, document will be closed in finally block

        if not design:
            raise Exception("Document does not contain a design product")

        export_info['file_type'] = 'design'

        # Export in each requested format
        base_filename = f"{data_file.name}_{settings['timestamp']}"

        if settings['formats']['f3d']:
            try:
                f3d_path = os.path.join(output_base, f"{base_filename}.f3d")
                export_options = design.exportManager.createFusionArchiveExportOptions(f3d_path)
                success = design.exportManager.execute(export_options)
                export_info['formats']['f3d'] = {'success': success, 'path': f3d_path}
            except Exception as e:
                export_info['formats']['f3d'] = {'success': False, 'error': str(e)}
                futil.log(f'F3D export failed for {data_file.name}: {str(e)}')

        if settings['formats']['stl']:
            try:
                # STL export for 3D printing
                stl_path = os.path.join(output_base, f"{base_filename}.stl")
                export_options = design.exportManager.createSTLExportOptions(design.rootComponent, stl_path)
                export_options.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementMedium
                success = design.exportManager.execute(export_options)
                export_info['formats']['stl'] = {'success': success, 'path': stl_path}
            except Exception as e:
                export_info['formats']['stl'] = {'success': False, 'error': str(e)}
                futil.log(f'STL export failed for {data_file.name}: {str(e)}')

        if settings['formats']['step']:
            try:
                step_path = os.path.join(output_base, f"{base_filename}.step")
                export_options = design.exportManager.createSTEPExportOptions(step_path)
                success = design.exportManager.execute(export_options)
                export_info['formats']['step'] = {'success': success, 'path': step_path}
            except Exception as e:
                export_info['formats']['step'] = {'success': False, 'error': str(e)}
                futil.log(f'STEP export failed for {data_file.name}: {str(e)}')

        # Check if any format succeeded
        any_success = any(
            fmt.get('success', False)
            for fmt in export_info['formats'].values()
        )

        if any_success:
            results['successful'] += 1
            export_info['status'] = 'partial_success' if len(export_info['formats']) > 1 else 'success'
        else:
            results['failed'] += 1
            export_info['status'] = 'failed'

    except Exception as e:
        export_info['status'] = 'failed'
        export_info['error'] = str(e)
        results['failed'] += 1
        futil.log(f'Export failed for {data_file.name}: {str(e)}')

    finally:
        # Always close the document if it was opened
        if doc:
            try:
                doc.close(False)
            except:
                pass

    results['exports'].append(export_info)


def create_post_export_report(export_results, settings):
    """Create a JSON report of export results."""
    # Save in the timestamped directory
    timestamp_dir = os.path.join(settings['output_dir'], settings['timestamp'])

    report_path = os.path.join(
        timestamp_dir,
        f'backup_results_{settings["timestamp"]}.json'
    )

    report_data = {
        'timestamp': settings['timestamp'],
        'total_successful': export_results['successful'],
        'total_skipped': export_results['skipped'],
        'total_failed': export_results['failed'],
        'exports': export_results['exports']
    }

    with open(report_path, 'w') as f:
        json.dump(report_data, f, indent=2)

    futil.log(f'Post-export report created: {report_path}')
    return report_path


def command_destroy(args: adsk.core.CommandEventArgs):
    """Called when the command terminates."""
    futil.log(f'{CMD_NAME} Command Destroy Event')
    global local_handlers
    local_handlers = []
