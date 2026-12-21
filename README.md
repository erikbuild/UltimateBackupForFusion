# Ultimate Backup for Fusion

Export saved Autodesk Fusion designs to a local directory on macOS or Windows. Each run records the cloud versions it found, then reports which files it verified and which still need attention.

[Changelog](docs/CHANGELOG.md) · [Add-in manifest](UltimateBackupForFusion.manifest) · [Development notes](CLAUDE.md)

## installation

Use an up-to-date Autodesk Fusion with the [cloud folder picker](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_CloudFolderDialog.htm) and its bundled Python. Sign in and select the hub you want to back up.

If you already have this add-in installed under a different name, stop it in **Scripts and Add-Ins** and move its folder outside the add-ins directory before installing. Recheck **Run on Startup** after the rename.

1. Copy the contents of this checkout into a folder named `UltimateBackupForFusion` in the appropriate add-ins directory. The folder name must match `UltimateBackupForFusion.py` and `UltimateBackupForFusion.manifest`. Both files belong directly inside it.

   | system | add-ins directory |
   |---|---|
   | macOS | `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/` |
   | Windows | `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\` |

2. Open **Scripts and Add-Ins** in Fusion. Under **Add-Ins**, select **UltimateBackupForFusion** and click **Run**. **Run on Startup** is optional.
3. In the **Design** workspace, open **Utilities**. The **Ultimate Backup** group sits beside **Add-Ins**.

## run a backup

1. Save edits and wait for uploads to finish. In **Design > Utilities > Ultimate Backup**, click the blue gear icon for **Run Backup**. You can also choose **Run Backup** from the group's menu.
2. Select **Specific Folder** and click **Choose Fusion folder** for a first run. This includes all subfolders. **Single Project** covers one project. **All Projects in Active Hub** covers the projects available in the current hub.
3. Select **Fusion archive (F3D or F3Z)** for editable designs. Add STEP or STL if needed. Click **Choose backup directory** and select a writable local directory with room for the exports. On macOS, use a volume that supports hard links, such as APFS, so exports can be published without overwriting files.
4. Click **Back up**. Fusion checks for cancellation during the scan, between designs and while waiting for F3Z downloads. A cloud job already submitted to Autodesk may still finish after cancellation.
5. Review the totals and open the backup folder from the completion dialog. A cancelled run keeps the files already exported.

| format | use | verification before publishing |
|---|---|---|
| F3D | editable Fusion archive of one saved version of a self-contained design | readable ZIP contents and entry checksums |
| F3Z | assembly with externally linked designs | selected root version, versioned parent-child links and integrity of embedded designs |
| STEP | solid geometry for other CAD tools | opening and closing exchange markers |
| STL | binary mesh for printing | positive triangle count and matching file size |

**Fusion selects the archive format automatically.** For linked assemblies, keep Fusion online and leave the active tab alone while it requests the archive. Autodesk packages each F3Z in the cloud and may send a download-ready email for each assembly.

The add-in waits up to five minutes per archive. It uses an [undocumented Fusion text command](https://forums.autodesk.com/t5/fusion-api-and-scripts-forum/is-it-possible-to-export-an-assembly-via-api/td-p/9769981) that could change with a Fusion update. If the download fails or the references do not match, open the named design and use **File > Export** to save a [Fusion archive with external references](https://help.autodesk.com/view/fusion360/ENU/?contextId=TPD-DESIGN-EXPORT). Verified STEP and STL files remain available.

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
        │   └── assembly_<timestamp>.f3z
        └── <Subfolder Name>/
            └── design3_<timestamp>.f3d
```

## check and recover a backup

| report | what to check |
|---|---|
| `backup_analysis_<timestamp>.json` | Inventory of saved versions, selected formats (`fusion` covers both archive types), scan errors and whether scanning was cancelled |
| `backup_results_<timestamp>.json` | Actual formats, paths and sizes, version IDs, errors and skipped items. `total_f3z` counts verified assemblies and `total_requires_f3z` counts assemblies needing manual export |

- **Complete** means every inventoried file exported in every requested format. Open a representative F3D in Fusion and check its geometry before relying on the backup.
- To restore an F3Z, use **Upload** in a separate, empty Fusion cloud folder. Wait for processing, open the restored assembly and check the linked components. [Fusion creates cloud copies during import](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_ImportManager_createFusionArchiveImportOptions.htm).
- **Incomplete** includes partial exports, unsupported files such as drawings, inaccessible folders and document close errors. Look for `error`, `errors`, `reason`, `close_error` and `requires_f3z` in the results.
- **Cancelled** counts unprocessed files from the inventory gathered so far. If an exchange file finished before you cancelled an F3Z download, the design counts as partially exported. **No files found** means the selected scope was empty.
- A missing results report means the run is unconfirmed. Check disk space and permissions and repeat the backup. Keep the previous verified backup until you have checked its replacement.

The add-in exports the saved version identified during the scan. If a different version is open or there are unsaved edits, save or close the affected document and retry. The add-in leaves your open documents alone and only closes unmodified documents it opened itself.

## development

| command or action | purpose |
|---|---|
| `make test` or `python3 -m unittest discover -s tests -v` | Run unit and filesystem integration tests outside Fusion |
| `make preflight` | Run the repository audits |
| Add `tests/UltimateBackupForFusionCheck` under **Scripts** in Fusion and click **Run** | Export a temporary solid in all three formats, reimport the F3D and check its volume |
| Set `DEBUG = True` in `config.py` and restart the add-in | View details in the Text Commands window |

The Fusion check logs a pass or failure and the location of `UltimateBackupForFusionCheck.json` in the system temporary directory. For the following checks, select Python in **Text Commands** and substitute the absolute path to the checkout.

With the add-in running, check that **Run Backup** appears once, immediately after **Add-Ins** on **Utilities**, and is visible by default.

```python
import runpy; checks = runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py'); checks['check_ribbon']()
```

Stop the add-in in **Scripts and Add-Ins** and run `checks['check_blocked_start']()`. It checks that the button, empty group and command definition are gone, then temporarily reserves the command ID to verify that a failed start leaves no group. Start the add-in again and repeat `checks['check_ribbon']()`. Each check prints **PASS** on success.

The optional online test scans an Autodesk sample folder, tests export with the sample closed and open, and checks that a separate unsaved sketch survives.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['run']('cloud')
```

To test linked backups, open a saved assembly without unsaved edits and run this in the Python console. The test requests a real cloud export, verifies its links and checks that a blocked F3Z path preserves an existing file and allows STEP to succeed. It leaves the assembly open.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['check_linked_design'](adsk.core.Application.get().activeDocument.dataFile)
```

| path | purpose |
|---|---|
| `UltimateBackupForFusion.py` | start and stop the add-in |
| `commands/backupCommand/entry.py` | Fusion dialog, cloud inventory and document lifecycle |
| `backup.py` | scope validation, outcome totals and JSON reports |
| `backup_paths.py` | local file naming and export checks |
| `assembly_archive.py` | F3Z manifests, versioned links and nested file integrity |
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
