# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Ultimate Backup for Fusion offers 15 design export choices and four optional non-model categories. It writes JSON inventory and results reports. The Fusion archive and STEP AP242 are selected by default. A failed F3Z check flags the assembly for manual export.

## Development Environment

Run `make test` for Python unit and filesystem tests. The dialog, cloud API and document operations require Fusion. See the [installation steps](README.md#installation) and [local and online Fusion checks](docs/development.md).

### Testing the Add-in

1. Test the add-in inside Fusion
   - In the Design workspace, open Utilities > Add-Ins > Scripts and Add-Ins
   - If the add-in is already listed, use that entry. Otherwise click "+" in the Add-Ins tab and select the inner `UltimateBackupForFusion/` folder. Keep that checkout out of `AddIns` to avoid a second registration.
   - Select the add-in from the list and click "Run"
   - In Design > Utilities > Ultimate Backup, click Run Backup to open the backup dialog

2. Debug mode is controlled via `config.py` (`DEBUG = True/False`)
   - When `DEBUG = True`, detailed logs are written to the Text Command window in Fusion 360
   - Logs can also be viewed in Python console during development

### Project Structure

Only the inner `UltimateBackupForFusion/` folder goes into Fusion. Code paths below are relative to it. The checkout keeps `tests/`, including the Fusion host check, alongside the install folder.

For the ribbon PNGs, render the checkout's `docs/artwork/RunBackupSmall.svg` at 16 and 32 pixels for `16x16` and `16x16@2x`. Render `AddInIcon.svg` at 32 and 64 pixels for `32x32`, `32x32@2x` and `64x64`. Set the SVG width and height to the target size before rendering with `sips -s format png` and omit EXIF and XMP metadata.

```
UltimateBackupForFusion/
├── UltimateBackupForFusion.manifest # Fusion registration and version
├── AddInIcon.svg                  # Scripts and Add-Ins icon
├── UltimateBackupForFusion.py       # Main entry point (run/stop)
├── config.json                    # Optional toolbar panel for the button
├── config.py                      # Global configuration (DEBUG, ADDIN_NAME, etc.)
├── backup.py                      # Selection and results
├── recovery.py                    # Progress log and export checksums
├── history.py                     # Verified exports from other runs
├── baseline.py                    # Imported backup records
├── backup_index.py                # Per-format recovery paths
├── backup_paths.py                # Portable filenames and export integrity
├── export_formats.py              # Format choices and output suffixes
├── export_checks.py               # Protocol, header and archive validation
├── cloud_export.py                # Online conversion requests and downloads
├── assembly_archive.py            # Linked assembly validation
├── native_archive.py              # Drawing and electronics file validation
├── events.py                      # Fusion callback lifetimes and diagnostics
├── LICENSE                        # GNU GPL version 3
├── NOTICE                         # Copyright and version 3 or later grant
└── commands/                      # Command modules
    ├── __init__.py                # Exposes the backup command
    └── backupCommand/             # Main backup functionality
```

## Architecture

### Add-in Lifecycle

1. **Startup** (`UltimateBackupForFusion.py:run()`):
   - Calls `commands.backup.start()` to register the button and event handlers

2. **Shutdown** (`UltimateBackupForFusion.py:stop()`):
   - Calls `events.clear_handlers()` to remove all add-in event handlers
   - Calls `commands.backup.stop()` even if a handler could not be removed

### Command Pattern

All commands follow a standard pattern (see `commands/backupCommand/entry.py`):

1. **start()** registers Run Backup in the Ultimate Backup panel on the Design workspace's Utilities tab, or in the panel on the Solid tab that `config.json` asks for. The button is pinned unless someone unpinned it
2. **command_created()**: Builds the command dialog/UI inputs, connects event handlers
3. **Event handlers**:
   - `command_execute()` queues the selection for `run_backup()` after the command transaction ends
   - `command_input_changed()`: React to UI input changes
   - `command_validate_input()`: Validate inputs before allowing OK button
   - `command_destroy()`: Cleanup when command terminates
4. **stop()** closes the Run Backup dialog if active, unregisters the custom event, notes whether the button is unpinned and removes the button, empty panel and command definition

### Event Handler Management

Register Fusion callbacks through `events.add_handler()`. Cleanup callbacks retain
the add-in's event handlers until shutdown. For dialog events, pass
`local_handlers=` and clear that list on destroy. Log unexpected callback
errors to Fusion's application log, including when the UI is unavailable.

### Backup Command Architecture

The backup command (`commands/backupCommand/entry.py`) runs on Fusion's main thread.

1. **Analysis Phase** (`analyze_backup_scope()`):
   - Recursively scans projects/folders to build a complete inventory
   - Returns structured data about all files to be backed up

2. **Pre-Export Report** (`create_pre_export_report()`):
   - Generates JSON report of what will be exported before any export happens
   - Saved as `backup_analysis_<timestamp>.json`

3. **Export Phase** (`perform_backup()` or `resume_backup()`, then `export_inventory()`):
   - Starts a progress log for a finished scan. Resume checks the hub and inventory and uses the same export loop. Reuse requires matching contents for the exact target and format.
   - With **Backup only if changed**, checks missing choices against earlier copies in the same parent directory before opening Fusion documents. The index records direct paths and required folders.
   - Resolves the inventoried version and checks for open documents and unsaved edits
   - Maps the Fusion archive selection to F3D for standalone designs and F3Z for linked assemblies
   - Routes uploads, drawings, electronics projects and libraries through `commands/backupCommand/non_models.py`. Resolves schematic and board versions against verified project members after the export loop.
   - Selects AP242 and AP214 explicitly and checks the exported schema before publishing either STEP file
   - Requests online exports one at a time and processes Fusion events while waiting. A download timeout defers further online jobs and allows local exports to continue
   - Verifies each export before moving it into the local project tree
   - Flushes a checkpoint for each verified export. Leaves existing documents open and restores the original tab when available. Drawing and electronics tabs can open already marked modified. Check their exact versions and initial state before closing them, then process events during cleanup.

4. **Post-Export Report** (`create_post_export_report()`):
   - Generates JSON report of export results (success/failure per file)
   - Saved as `backup_results_<timestamp>.json`

### Configuration

- `config.py`: Contains global settings
  - `DEBUG`: Controls logging verbosity
  - `ADDIN_NAME`: Auto-derived from directory name
  - `COMPANY_NAME`: Used in unique ID generation
- `config.json`: Where people choose the toolbar panel. When the file is missing or unusable, the button stays on the Utilities tab and the log says why.
  - `use_custom_panel`: Moves the button to a panel on the Solid tab (off by default)
  - `panel_id` and `panel_name`: Identify that panel. Add-ins with the same `panel_id` share it.
- `<command id>.unpinned`: An empty file that shutdown leaves in the install folder while the button is unpinned. Startup then leaves it unpinned.

## Adding New Commands

1. Follow the registration pattern in `backupCommand/`
2. Modify `entry.py` with your command logic
3. Import the command module in `commands/__init__.py`
4. Register and stop it in `UltimateBackupForFusion.py`

## Important Notes

- All command/UI element IDs must be unique - use `config.COMPANY_NAME` and `config.ADDIN_NAME` as prefixes
- Keep event handlers alive for the full lifetime of their registration
- The Fusion 360 API requires absolute paths for file operations
- [Document.close](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_Document_close.htm) is unavailable during a command event. Use the queued custom event for document operations.
