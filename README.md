# Ultimate Backup for Fusion

Export saved Autodesk Fusion designs to a local directory on macOS or Windows. Each run records the cloud versions it found, then reports which files it verified and which still need attention.

[Changelog](docs/CHANGELOG.md) · [Add-in manifest](UltimateBackupForFusion/UltimateBackupForFusion.manifest) · [Development notes](CLAUDE.md)

## installation

Use an up-to-date Autodesk Fusion with the [cloud folder picker](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_CloudFolderDialog.htm) and its bundled Python. Sign in and select the hub you want to back up.

**Upgrading?** Stop the add-in in **Scripts and Add-Ins** first. Move the previous copy outside `AddIns`. If you work from a checkout, follow the [linked installation steps](docs/migrations/2026-12-21-fusion-install-folder.md) instead. Restart Fusion if the list still shows a blank version or the ribbon shows a gear. Recheck **Run on Startup** after upgrading.

1. Copy just the [**UltimateBackupForFusion/**](UltimateBackupForFusion/) folder from inside the repository into your system's add-ins directory. Leave the tests, docs and development tools behind.

   | system | add-ins directory |
   |---|---|
   | macOS | `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/` |
   | Windows | `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\` |

2. Check that `AddIns/UltimateBackupForFusion/UltimateBackupForFusion.manifest` and `UltimateBackupForFusion.py` sit side by side. There should be only one `UltimateBackupForFusion` folder under `AddIns`.
3. Open **Scripts and Add-Ins** in Fusion. Under **Add-Ins**, select **UltimateBackupForFusion** and click **Run**. **Run on Startup** is optional.
4. In the **Design** workspace, open **Utilities**. The **Ultimate Backup** group sits beside **Add-Ins**.

## run a backup

<img src="UltimateBackupForFusion/commands/backupCommand/resources/64x64.png" alt="Run Backup" width="48" align="right">

1. Save edits and wait for uploads to finish. In **Design > Utilities > Ultimate Backup**, click **Run Backup**. Look for the blue cube with an orange download arrow. You can also choose **Run Backup** from the group's menu.
2. Select **Specific Folder** and click **Choose Fusion folder** for a first run. This includes all subfolders. **Single Project** covers one project. **All Projects in Active Hub** covers the projects available in the current hub.
3. **Fusion archive (F3D or F3Z)** and **STEP (AP242)** start checked. Select **STEP (AP214)** for CAD systems that need that protocol. Both STEP variants can be saved together. Expand **More formats** for the other 12 choices. A summary shows your additional selections when you collapse the group.
4. Click **Choose backup directory** and select a writable local directory with room for the exports. On macOS, use a volume that supports hard links, such as APFS, so exports can be published without overwriting files.
5. Click **Back up**. Leave the active design alone while Fusion exports it. You can cancel during the scan, between exports and while waiting for downloads. A cloud job already submitted to Autodesk may still finish after cancellation.
6. Review the totals and open the backup folder from the completion dialog. A cancelled run keeps the files already exported.

## export formats

The add-in checks each file before publishing it. These checks identify the format and catch common incomplete exports. Open representative files in the receiving application to confirm geometry, appearance and annotations.

| format | use | verification before publishing |
|---|---|---|
| F3D | editable Fusion archive of one saved version of a self-contained design | readable ZIP contents and entry checksums |
| F3Z | assembly with externally linked designs | selected root version, versioned parent-child links and integrity of embedded designs |
| STEP AP242 | 3D CAD data with support for product manufacturing information (PMI), such as dimensions and tolerances | AP242 schema, data and closing records |
| STEP AP214 | geometry, assemblies and colors for CAD exchange, including older readers | AP214 schema, data and closing records |
| 3MF | mesh with units for printing | package checksums, model and relationships |
| Inventor 2025 (cloud) | IPT part or Inventor assembly package | Inventor document type, allocation table bounds and ZIP checksums for packages |
| DWG and DXF (cloud) | whole 3D design for AutoCAD and other CAD tools | DWG header and trailer or DXF sections and end marker |
| FBX (cloud) | 3D scene interchange | binary header and footer |
| IGES | curves and surfaces | initial and terminal records |
| OBJ | mesh in the design's display units, with materials in the `_OBJ` directory | vertex, face, material and texture references |
| SAT and SMT | ACIS and Autodesk Shape Manager geometry | format header and corresponding end marker |
| SketchUp (cloud) | SKP model | SketchUp header, model signatures and closing bytes |
| STL | binary mesh for printing | positive triangle count and matching file size |
| USDZ | packaged scene for augmented reality | package checksums and USD layer header |

**Fusion selects the archive format automatically.** For linked assemblies, keep Fusion online and leave the active tab alone while it requests the archive. Autodesk packages each F3Z in the cloud and may send a download-ready email for each assembly.

Formats labeled **cloud** require Autodesk's online converters and the latest saved version. Availability depends on the Fusion license and the design. The add-in requests one conversion at a time. If a download times out after five minutes, local exports continue. The results report identifies the timed-out file and any remaining online exports, including F3Z, that were deferred. Check **Job Status** before retrying.

Both STEP variants, SAT and the online conversions use Fusion text commands that may change with a Fusion update. If a conversion fails, check the results report and use [File > Export](https://help.autodesk.com/view/fusion360/ENU/?contextId=TPD-DESIGN-EXPORT) for that format. For a linked design, verify that the archive is F3Z and includes its references.

The STEP translator uses a temporary name, `model.step`, inside the file header. Use the exported filename and JSON report to identify the design. Fusion can retain the last STEP protocol for other scripts that rely on its default.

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
        │   ├── design1_<timestamp>.AP242.step
        │   ├── design1_<timestamp>.AP214.step
        │   ├── design1_<timestamp>_OBJ/
        │   │   ├── mesh.obj
        │   │   └── mesh.mtl
        │   └── assembly_<timestamp>.f3z
        └── <Subfolder Name>/
            └── design3_<timestamp>.f3d
```

## check and recover a backup

| report | what to check |
|---|---|
| `backup_analysis_<timestamp>.json` | Inventory of saved versions, selected formats (`fusion` covers both archive types, `step242` is AP242 and `step` is AP214), scan errors and whether scanning was cancelled |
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
| Add `tests/UltimateBackupForFusionCheck` under **Scripts** in Fusion and click **Run** | Export a temporary solid in all ten local formats, compare OBJ and STL dimensions, check both STEP schemas and compare the volumes after importing F3D and both STEP files |
| Set `DEBUG = True` in `UltimateBackupForFusion/config.py` and restart the add-in | View details in the Text Commands window |

The Fusion check logs a pass or failure and the location of `UltimateBackupForFusionCheck.json` in the system temporary directory. For the following checks, select Python in **Text Commands** and substitute the absolute path to the checkout.

With the add-in running, check that **Run Backup** appears once, immediately after **Add-Ins** on **Utilities**, and is visible by default.

```python
import runpy; checks = runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py'); checks['check_ribbon']()
```

Stop the add-in in **Scripts and Add-Ins** and run `checks['check_blocked_start']()`. It checks that the button, empty group and command definition are gone, then temporarily reserves the command ID to verify that a failed start leaves no group. Start the add-in again and repeat `checks['check_ribbon']()`. Each check prints **PASS** on success.

To test all 15 choices together, open a saved, standalone, single-part design without unsaved edits. Run `checks['check_all_formats'](adsk.core.Application.get().activeDocument.dataFile)`. This requests five real Autodesk conversions, checks both JSON reports and removes the temporary exports when finished.

The optional online test below scans an Autodesk sample folder, tests export with the sample closed and open, and checks that a separate unsaved sketch survives. It also checks that a paused cloud conversion allows the F3D to finish.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['run']('cloud')
```

To test linked backups, open a saved assembly without unsaved edits and run this in the Python console. The test requests a real cloud export, verifies its links and checks that a blocked F3Z path preserves an existing file and allows STEP to succeed. It leaves the assembly open.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['check_linked_design'](adsk.core.Application.get().activeDocument.dataFile)
```

Paths in this table are relative to the [install folder](UltimateBackupForFusion/).

| path | purpose |
|---|---|
| `UltimateBackupForFusion.py` | start and stop the add-in |
| `commands/backupCommand/entry.py` | Fusion dialog, cloud inventory and document lifecycle |
| `backup.py` | scope validation, outcome totals and JSON reports |
| `backup_paths.py` | local file naming and export checks |
| `export_formats.py` | ordered choices, defaults, cloud labels and filename suffixes |
| `export_checks.py` | STEP protocols, file signatures and package integrity |
| `cloud_export.py` | saved design identifiers and download handling for online conversions |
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
