# Ultimate Fusion Backup

Export saved Autodesk Fusion designs to a local directory on macOS or Windows. Each run records the cloud versions it found, then reports which files it verified and which still need attention.

[Changelog](docs/CHANGELOG.md) · [Add-in manifest](UltimateFusionBackup.manifest) · [Development notes](CLAUDE.md)

## installation

Use an up-to-date Autodesk Fusion with the [cloud folder picker](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_CloudFolderDialog.htm) and its bundled Python. Sign in and select the hub you want to back up.

1. Copy the contents of this checkout into a folder named `UltimateFusionBackup` in the appropriate add-ins directory. The folder name must match `UltimateFusionBackup.py` and `UltimateFusionBackup.manifest`. Both files belong directly inside it.

   | system | add-ins directory |
   |---|---|
   | macOS | `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/` |
   | Windows | `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\` |

2. Open **Scripts and Add-Ins** in Fusion. Under **Add-Ins**, select **UltimateFusionBackup** and click **Run**. **Run on Startup** is optional.
3. In the Design workspace, find **Ultimate Fusion Backup** in the utilities panel alongside **Scripts and Add-Ins**.

## run a backup

1. Save edits and wait for uploads to finish. Leave any unrelated work open.
2. Select **Specific Folder** and click **Choose Fusion folder** for a first run. This includes all subfolders. **Single Project** covers one project. **All Projects in Active Hub** covers the projects available in the current hub.
3. Select one or more formats and click **Choose backup directory**. Use a writable local directory with room for the exports.
4. Click **Back up**. Fusion checks for cancellation while scanning and between designs. The current export can take time to finish.
5. Review the totals and open the backup folder from the completion dialog. A cancelled run keeps the files already exported.

| format | use | verification before publishing |
|---|---|---|
| F3D | editable Fusion archive of one saved version of a self-contained design | readable ZIP contents and entry checksums |
| STEP | solid geometry for other CAD tools | opening and closing exchange markers |
| STL | binary mesh for printing | positive triangle count and matching file size |

**Linked assemblies need a separate F3Z archive.** When F3D is selected, the results flag each affected design with `requires_f3z`. Open each one in Fusion and use **File > Export** to save a [Fusion archive with external references](https://help.autodesk.com/view/fusion360/ENU/?contextId=TPD-DESIGN-EXPORT). STEP and STL can still succeed, but neither preserves editable Fusion history.

## output structure

Each run gets a distinct folder. The add-in preserves the project and folder hierarchy, replaces unsafe filename characters and disambiguates duplicate names.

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

## check and recover a backup

| report | what to check |
|---|---|
| `backup_analysis_<timestamp>.json` | Inventory of saved versions, selected formats, scan errors and whether scanning was cancelled |
| `backup_results_<timestamp>.json` | Run status, totals, version IDs, per-format paths and sizes, errors and skipped items |

- **Complete** means every inventoried file exported in every requested format. Open a representative F3D in Fusion and check its geometry before relying on the backup.
- **Incomplete** includes partial exports, unsupported files such as drawings, inaccessible folders and document close errors. Look for `error`, `errors`, `reason`, `close_error` and `requires_f3z` in the results.
- **Cancelled** counts unprocessed files from the inventory gathered so far. **No files found** means the selected scope was empty.
- A missing results report means the run is unconfirmed. Check disk space and permissions and repeat the backup. Keep the previous verified backup until you have checked its replacement.

The add-in exports the saved version identified during the scan. If a different version is open or there are unsaved edits, save or close the affected document and retry. The add-in leaves your open documents alone and only closes unmodified documents it opened itself.

## development

| command or action | purpose |
|---|---|
| `make test` or `python3 -m unittest discover -s tests -v` | Run unit and filesystem integration tests outside Fusion |
| `make preflight` | Run the repository audits |
| Add `tests/FusionBackupCheck` under **Scripts** in Fusion and click **Run** | Export a temporary solid in all three formats, reimport the F3D and check its volume |
| Set `DEBUG = True` in `config.py` and restart the add-in | View details in the Text Commands window |

The Fusion check logs a pass or failure and the location of `FusionBackupCheck.json` in the system temporary directory. For the optional online test, select Python in **Text Commands** and substitute the absolute path to the checkout below. This scans an Autodesk sample folder, tests export with the sample closed and open, and checks that a separate unsaved sketch survives.

```python
import runpy; runpy.run_path('/path/to/tests/FusionBackupCheck/FusionBackupCheck.py')['run']('cloud')
```

To test the F3Z warning, open a saved linked assembly and run the following check in the same Python console. It uses an intentionally unavailable temporary destination and leaves the assembly open.

```python
runpy.run_path('/path/to/tests/FusionBackupCheck/FusionBackupCheck.py')['check_linked_design'](adsk.core.Application.get().activeDocument.dataFile)
```

| path | purpose |
|---|---|
| `UltimateFusionBackup.py` | start and stop the add-in |
| `commands/backupCommand/entry.py` | Fusion dialog, cloud inventory and document lifecycle |
| `backup.py` | scope validation, outcome totals and JSON reports |
| `backup_paths.py` | local file naming and export checks |
| `lib/fusionAddInUtils/` | Autodesk event and logging utilities |

## troubleshooting

- If the add-in is missing, check the folder name and nesting, restart Fusion and inspect Text Commands for load errors.
- If the command closes without starting a backup, reopen it. Fusion discards any pending request and lets you select the scope and destination again.
- If opening a design fails, confirm access, check that its upload finished and retry just its folder.
- If an export fails on a deeply nested path, try a shorter destination and check the per-format error in the results.

## License

This project is provided as-is for use with Autodesk Fusion 360.

## Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

## Author

**erikbuild**

## Support

For issues, questions, or feature requests, please open an issue on the project repository.
