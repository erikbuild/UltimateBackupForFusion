# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Ultimate Backup for Fusion offers 15 design export choices and writes JSON inventory and results reports. The Fusion archive and STEP AP242 are selected by default. A failed F3Z check flags the assembly for manual export.

## Development Environment

Run `make test` for Python unit and filesystem tests. The dialog, cloud API and document operations require Fusion. See [README.md](README.md) for installation and the local and online Fusion checks.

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
├── config.py                      # Global configuration (DEBUG, ADDIN_NAME, etc.)
├── backup.py                      # Selection and results
├── backup_paths.py                # Portable filenames and export integrity
├── export_formats.py              # Format choices and output suffixes
├── export_checks.py               # Protocol, header and archive validation
├── cloud_export.py                # Online conversion requests and downloads
├── assembly_archive.py            # Linked assembly validation
├── commands/                      # Command modules
│   ├── __init__.py               # Registers and manages all commands
│   └── backupCommand/            # Main backup functionality
└── lib/
    └── fusionAddInUtils/         # Utility library
        ├── general_utils.py      # Logging and error handling
        └── event_utils.py        # Event handler management
```

## Architecture

### Add-in Lifecycle

1. **Startup** (`UltimateBackupForFusion.py:run()`):
   - Calls `commands.start()` which invokes `start()` in each command module
   - Each command registers UI elements and event handlers

2. **Shutdown** (`UltimateBackupForFusion.py:stop()`):
   - Calls `futil.clear_handlers()` to remove all global event handlers
   - Calls `commands.stop()` which invokes `stop()` in each command module
   - Each command cleans up UI elements

### Command Pattern

All commands follow a standard pattern (see `commands/backupCommand/entry.py`):

1. **start()** registers Run Backup in the Ultimate Backup panel on the Design workspace's Utilities tab
2. **command_created()**: Builds the command dialog/UI inputs, connects event handlers
3. **Event handlers**:
   - `command_execute()` queues the selection for `run_backup()` after the command transaction ends
   - `command_input_changed()`: React to UI input changes
   - `command_validate_input()`: Validate inputs before allowing OK button
   - `command_destroy()`: Cleanup when command terminates
4. **stop()** unregisters the custom event and removes the button, empty panel and command definition

### Event Handler Management

The `fusionAddInUtils` library provides critical event handler utilities:

- **Global handlers** (`_handlers` list in `event_utils.py`): Automatically managed, cleared on shutdown
- **Local handlers** (passed via `local_handlers=` parameter): Command-specific, cleared on command destroy
- Always use `futil.add_handler()` to register event handlers - this prevents garbage collection

### Backup Command Architecture

The backup command (`commands/backupCommand/entry.py`) runs on Fusion's main thread.

1. **Analysis Phase** (`analyze_backup_scope()`):
   - Recursively scans projects/folders to build a complete inventory
   - Returns structured data about all files to be backed up

2. **Pre-Export Report** (`create_pre_export_report()`):
   - Generates JSON report of what will be exported before any export happens
   - Saved as `backup_analysis_<timestamp>.json`

3. **Export Phase** (`perform_backup()`):
   - Resolves the inventoried version and checks for open documents and unsaved edits
   - Maps the Fusion archive selection to F3D for standalone designs and F3Z for linked assemblies
   - Selects AP242 and AP214 explicitly and checks the exported schema before publishing either STEP file
   - Requests online exports one at a time and processes Fusion events while waiting. A download timeout defers further online jobs and allows local exports to continue
   - Verifies each export before moving it into the local project tree
   - Closes only unchanged documents opened by the backup and restores the original tab when available

4. **Post-Export Report** (`create_post_export_report()`):
   - Generates JSON report of export results (success/failure per file)
   - Saved as `backup_results_<timestamp>.json`

### Configuration

- `config.py`: Contains global settings
  - `DEBUG`: Controls logging verbosity
  - `ADDIN_NAME`: Auto-derived from directory name
  - `COMPANY_NAME`: Used in unique ID generation
  - Palette IDs for UI palettes

## Adding New Commands

1. Follow the registration pattern in `backupCommand/`
2. Modify `entry.py` with your command logic
3. Import the new command in `commands/__init__.py`:
   ```python
   from .myNewCommand import entry as myNewCommand
   ```
4. Add to the `commands` list in `commands/__init__.py`

## Important Notes

- All command/UI element IDs must be unique - use `config.COMPANY_NAME` and `config.ADDIN_NAME` as prefixes
- Event handlers must be kept in a list (global `_handlers` or local `local_handlers`) to prevent garbage collection
- The Fusion 360 API requires absolute paths for file operations
- [Document.close](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_Document_close.htm) is unavailable during a command event. Use the queued custom event for document operations.
