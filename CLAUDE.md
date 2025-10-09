# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

UltimateFusionBackup is a Fusion 360 add-in that provides comprehensive backup functionality for Fusion 360 projects. The add-in allows users to export their designs to multiple formats (F3D, F3Z, STEP) with detailed pre- and post-export reporting.

## Development Environment

This is a **Fusion 360 Python add-in** that runs directly within Autodesk Fusion 360. It cannot be tested outside of Fusion 360.

### Testing the Add-in

1. The add-in must be tested from within Fusion 360:
   - Open Fusion 360
   - Go to Tools & Utilities tab → Add-Ins panel → Scripts and Add-Ins
   - In the Add-Ins tab, click the green "+" icon to add the add-in directory
   - Select the add-in from the list and click "Run"

2. Debug mode is controlled via `config.py` (`DEBUG = True/False`)
   - When `DEBUG = True`, detailed logs are written to the Text Command window in Fusion 360
   - Logs can also be viewed in Python console during development

### Project Structure

```
UltimateFusionBackup/
├── UltimateFusionBackup.py       # Main entry point (run/stop)
├── config.py                      # Global configuration (DEBUG, ADDIN_NAME, etc.)
├── commands/                      # Command modules
│   ├── __init__.py               # Registers and manages all commands
│   ├── backupCommand/            # Main backup functionality
│   ├── commandDialog/            # Sample dialog command (template)
│   ├── paletteShow/              # Sample palette command (template)
│   └── paletteSend/              # Sample palette send command (template)
└── lib/
    └── fusionAddInUtils/         # Utility library
        ├── general_utils.py      # Logging and error handling
        └── event_utils.py        # Event handler management
```

## Architecture

### Add-in Lifecycle

1. **Startup** (`UltimateFusionBackup.py:run()`):
   - Calls `commands.start()` which invokes `start()` in each command module
   - Each command registers UI elements and event handlers

2. **Shutdown** (`UltimateFusionBackup.py:stop()`):
   - Calls `futil.clear_handlers()` to remove all global event handlers
   - Calls `commands.stop()` which invokes `stop()` in each command module
   - Each command cleans up UI elements

### Command Pattern

All commands follow a standard pattern (see `commands/backupCommand/entry.py`):

1. **start()**: Creates command definition, registers it in UI, adds to toolbar
2. **command_created()**: Builds the command dialog/UI inputs, connects event handlers
3. **Event handlers**:
   - `command_execute()`: Main execution logic
   - `command_input_changed()`: React to UI input changes
   - `command_validate_input()`: Validate inputs before allowing OK button
   - `command_destroy()`: Cleanup when command terminates
4. **stop()**: Removes UI controls and command definitions

### Event Handler Management

The `fusionAddInUtils` library provides critical event handler utilities:

- **Global handlers** (`_handlers` list in `event_utils.py`): Automatically managed, cleared on shutdown
- **Local handlers** (passed via `local_handlers=` parameter): Command-specific, cleared on command destroy
- Always use `futil.add_handler()` to register event handlers - this prevents garbage collection

### Backup Command Architecture

The backup command (`commands/backupCommand/entry.py`) implements a three-phase process:

1. **Analysis Phase** (`analyze_backup_scope()`):
   - Recursively scans projects/folders to build a complete inventory
   - Returns structured data about all files to be backed up

2. **Pre-Export Report** (`create_pre_export_report()`):
   - Generates JSON report of what will be exported before any export happens
   - Saved as `backup_analysis_<timestamp>.json`

3. **Export Phase** (`perform_backup()`):
   - Opens each design file
   - Exports to selected formats (F3D, F3Z, STEP)
   - Maintains directory structure mirroring Fusion 360 organization
   - Closes documents without saving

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

1. Duplicate an existing command folder (e.g., `commandDialog/`)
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
- Documents opened during export should be closed with `doc.close(False)` to avoid saving unwanted changes
