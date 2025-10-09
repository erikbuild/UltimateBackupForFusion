# Ultimate Fusion Backup

A comprehensive backup solution for Autodesk Fusion 360 that allows you to export your designs to multiple formats with detailed reporting.

## Features

- **Multiple Backup Scopes**
  - Backup all projects in your Fusion 360 account
  - Backup a single project
  - Backup a specific folder within a project

- **Multiple Export Formats**
  - **F3D** (Fusion 360 Archive) - Native Fusion format with full parametric history
  - **STEP** (Standard for Exchange) - Industry-standard CAD format for interoperability
  - **STL** (3D Printing) - Mesh format for 3D printing and visualization

- **Comprehensive Reporting**
  - Pre-export analysis report (what will be backed up)
  - Post-export results report (success/failure status for each file)
  - Both reports saved as JSON for easy parsing

- **Organized Output**
  - Maintains your project/folder structure
  - Timestamped backups for version control
  - Detailed file naming with timestamps

## Installation

1. Download or clone this repository
2. Copy the `UltimateFusionBackup` folder to your Fusion 360 add-ins directory:
   - **Windows**: `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\`
   - **macOS**: `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/`
3. Open Fusion 360
4. Navigate to **Tools & Utilities** tab → **Add-Ins** panel → **Scripts and Add-Ins**
5. In the **Add-Ins** tab, select **UltimateFusionBackup** from the list
6. Click **Run**
7. (Optional) Check **Run on Startup** to automatically load the add-in when Fusion 360 starts

## Usage

### Running a Backup

1. In Fusion 360, go to the **Tools & Utilities** tab
2. In the **Scripts and Add-Ins** panel, click **Ultimate Fusion Backup**
3. Configure your backup settings:

   **Backup Scope:**
   - **All Projects** - Backs up everything in your Fusion 360 account
   - **Single Project** - Select a specific project from the dropdown
   - **Specific Folder** - Enter a folder path (format: `ProjectName/Folder/Subfolder`)

   **Export Formats:**
   - Select one or more formats (F3D, STEP, STL)
   - At least one format must be selected
   - F3D recommended for complete backups with full parametric history

   **Output Settings:**
   - Click **Browse for Output Directory** to select where backups will be saved

4. Click **OK** to start the backup
5. A completion dialog will show:
   - Number of files analyzed
   - Number of files successfully exported
   - Number of files that failed
   - Location of the reports

### Output Structure

Backups are organized in the following structure:

```
<Output Directory>/
└── <timestamp>/
    ├── backup_analysis_<timestamp>.json
    ├── backup_results_<timestamp>.json
    └── <Project Name>/
        ├── <Folder Name>/
        │   ├── design1_<timestamp>.f3d
        │   ├── design1_<timestamp>.step
        │   └── design2_<timestamp>.f3d
        └── <Subfolder Name>/
            └── design3_<timestamp>.f3d
```

### Understanding the Reports

**Pre-Export Analysis Report** (`backup_analysis_<timestamp>.json`):
- Lists all projects and folders that will be backed up
- Shows total file count
- Provides complete inventory before export begins

**Post-Export Results Report** (`backup_results_<timestamp>.json`):
- Details success/failure for each file
- Lists export paths for all formats
- Includes error messages for failed exports

## Requirements

- Autodesk Fusion 360
- Python 3 (included with Fusion 360)

## Development

### Debug Mode

Enable debug mode for detailed logging:

1. Edit `config.py`
2. Set `DEBUG = True`
3. View logs in the **Text Command** window in Fusion 360

### Project Structure

```
UltimateFusionBackup/
├── UltimateFusionBackup.py       # Main entry point
├── config.py                      # Configuration settings
├── commands/
│   ├── backupCommand/            # Main backup functionality
│   ├── commandDialog/            # Sample dialog (template)
│   ├── paletteShow/              # Sample palette (template)
│   └── paletteSend/              # Sample palette send (template)
└── lib/
    └── fusionAddInUtils/         # Utility functions
```

### Adding Features

See `CLAUDE.md` for detailed development guidelines and architecture information.

## Troubleshooting

**Backup fails with "Could not open document" error:**
- Ensure you have permission to access the files
- Check that files aren't corrupted
- Try backing up a smaller scope first

**Output directory is empty:**
- Check the post-export results report for specific error messages
- Ensure you have write permissions to the output directory
- Verify at least one export format was selected

**Add-in doesn't appear in Fusion 360:**
- Verify the folder is in the correct add-ins directory
- Check that the folder name matches `UltimateFusionBackup`
- Restart Fusion 360
- Check for errors in the Text Command window

## Known Limitations

- Large backups may take significant time depending on file count and formats selected
- Fusion 360 must remain responsive during the backup process
- Some complex designs may fail to export in certain formats (errors will be logged in the results report)

## License

This project is provided as-is for use with Autodesk Fusion 360.

## Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

## Author

**erikbuild**

## Support

For issues, questions, or feature requests, please open an issue on the project repository.
