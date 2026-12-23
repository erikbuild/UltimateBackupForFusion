# backup guide

Use the [first backup walkthrough](../README.md#run-a-backup) to select a folder and start a run. This guide explains what each export contains and how to check the result.

[Export formats](#export-formats) · [Output structure](#output-structure) · [Backup index](#find-files-across-backups) · [Recovery](#check-and-recover-a-backup) · [Troubleshooting](#troubleshooting)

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

### non-model files

Expand **Include non-model files** and select the categories to protect. For an independent restore test, use a separate empty Fusion folder for each upload. Keep the original backup files until you have checked the copies.

| category | what the backup checks | how to restore and check |
|---|---|---|
| Uploaded files | A completed download and a checksum of the saved bytes. The timestamped folder preserves the portable original filename and suffix. | Open the file in its application or upload the original to Fusion. Compare the bytes after downloading it again. |
| Drawings | The drawing and linked model versions in the F3Z, plus the PDF header, cross-reference offset and trailer. | Upload the whole `.drawing.f3z`. Open the restored model first, then the drawing. Check sheets, views and model links. The project name in a title block can change in the destination project. Keep the PDF as a record of the original sheet. |
| Electronics projects | The project version and each linked board and schematic version in the F3Z. | Upload the whole `.electronics.f3z`. Open the project and check that the schematic and board link to each other. |
| Electronics libraries | The FLBR package, Fusion metadata and embedded library XML. | Upload the FLBR. Check symbols, footprints, devices and any [linked 3D models](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-upload-libraries-while-preserving-linked-3D-models-in-Autodesk-Fusion-Electronics.html). External models can depend on the original hub. |

A drawing can reference an earlier model version. The archive must match the drawing's saved links. A schematic or board counts as covered only if its exact version is inside a verified project package. If the project failed to export, resolve the error and resume. If it was outside the backup scope, include it in a fresh backup. Otherwise check the project's saved links.

The electronics check accepts linked schematics and boards. A project archive that also contains a 3D PCB model will be flagged for review. The drawing check also flags model files without a recorded link. Check the results for configured designs and keep any separate PDF that succeeded.

Close drawings and electronics documents and their linked tabs before starting. Fusion can show a dialog for a missing source drawing. Dismiss it to let the run record that failure. An uploaded file can take time to download, and Fusion may pause until it finishes.

### online conversions

The add-in chooses F3D for standalone designs and F3Z for linked assemblies. Keep Fusion online and leave the active tab alone during the request. Autodesk packages each F3Z in the cloud and may send a download-ready email for each assembly.

An assembly named `frame/left` appears as `frame_left` in the backup. If the name contains empty or dot-only path segments, use **File > Export** and choose a simple filename. On Windows, also use manual export for device names, colons, backslashes or invalid folder names.

Formats labeled **cloud** require Autodesk's online converters and the latest saved version. Availability depends on the Fusion license and the design. The add-in requests one conversion at a time. If a download times out after five minutes, local exports continue. The results report identifies the timed-out file and any remaining online exports, including F3Z, that were deferred. Check **Job Status** before [resuming](#resume-a-run).

### translator settings

Both STEP variants, SAT, FLBR and the online conversions use Fusion text commands that may change with a Fusion update. If a conversion fails, check the results report and use [File > Export](https://help.autodesk.com/view/fusion360/ENU/?contextId=TPD-DESIGN-EXPORT) for that format. For a linked design, verify that the archive is F3Z and includes its references.

The STEP translator uses a temporary name, `model.step`, inside the file header. Use the exported filename and JSON report to identify the design. Fusion can retain the last STEP protocol for other scripts that rely on its default.

## output structure

Each run gets a distinct folder. The add-in preserves the project and folder hierarchy, replaces unsafe filename characters and disambiguates duplicate names.

```
<Output Directory>/
└── <timestamp>/
    ├── backup_analysis_<timestamp>.json
    ├── backup_progress_<timestamp>.jsonl
    ├── backup_index_<timestamp>.json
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

## find files across backups

Check **Backup only if changed** under **Output Settings** and choose the parent directory that holds your dated backup folders. Choose only a directory you trust. If the add-in finds no backup history for this hub, it asks before starting a full export.

Each run scans the selected scope. The add-in matches the hub, design ID, saved version ID and requested format against earlier inventories and progress logs. It checks the actual files against their SHA-256 checksums, starting with the most recent match. Reading large backups can take time even if nothing needs exporting.

If the add-in cannot verify an imported `backup_baseline.json`, it can still reuse other verified backups. It asks before exporting any missing formats and records the warning in `history_error` in both the index and the results. Cancel and check the backup directory if you expected more matches.

| What changed | What happens |
|---|---|
| You renamed or moved a design without changing its saved version | The index shows the current name and location and points to the earlier export |
| You saved another version | Fusion exports the selected formats for that version |
| You added a format, lost a file or edited a copy | The add-in looks for another verified copy, then exports only missing formats. The earlier files stay untouched. |
| You selected a different project or folder | The index covers the current scope. Earlier backups outside it stay available. |
| You deleted a cloud design | Its local exports remain in their original folders |

To find a file, open `backup_index_<timestamp>.json` and search for its name or version ID. Read the format's `path` from the **parent backup directory**. For example, a path starting with `20261221_123456/` points into that dated folder. An entry with a `member` is part of a parent F3Z. Keep and restore the entire package, then locate the child inside the restored assembly or electronics project. Look for any special instructions in `note`.

**Keep the index and every folder in `required_folders` together with this run.** Move the whole backup directory as a unit. Before retiring earlier folders, make and verify an independent full backup of everything you want to keep with the checkbox off.

## check and recover a backup

| report | what to check |
|---|---|
| `backup_analysis_<timestamp>.json` | Inventory of saved versions, selected formats (`fusion` covers both archive types, `step242` is AP242 and `step` is AP214), scan errors and whether scanning was cancelled |
| `backup_progress_<timestamp>.jsonl` | Inventory checksum, design being opened, verified outputs and their checksums, file outcomes and close errors |
| `backup_index_<timestamp>.json` | Saved files, per-format status, relative paths, checksums and required folders. Counts show formats written, reused and outstanding. A cancelled scan has no index. |
| `backup_results_<timestamp>.json` | Actual formats, paths and sizes, version IDs, errors and skipped items. `total_f3z` counts verified archive files, `total_embedded` counts children stored inside parent packages and `total_requires_f3z` counts assemblies needing manual export |

- **Complete** means each file in a selected category has all its requested outputs. A project archive can cover several files. Files outside the selection are skipped. Check each skipped item's `extension` and `reason` in the results. Open a representative F3D in Fusion and check its geometry before relying on the backup.
- To restore an F3Z, use **Upload** in a separate, empty Fusion cloud folder. Wait for processing, open the restored assembly and check the linked components. [Fusion creates cloud copies during import](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_ImportManager_createFusionArchiveImportOptions.htm).
- **Incomplete** includes missing or partial exports, inaccessible folders and document close errors. Look for `error`, `errors`, `reason`, `close_error` and `requires_f3z` in the results.
- **Cancelled** counts unprocessed files from the inventory gathered so far. If an exchange file finished before you cancelled an F3Z download, the design counts as partially exported.
- **No Fusion designs found** means the scan found only non-design files. **No matching files** means the selected categories had no matches. **No files found** means the selected scope was empty.
- Before publishing the index, the add-in checks each file again. If you cancel during this check, the index marks unchecked copies as outstanding. [Resume the run](#resume-a-run) to verify them in place.
- A missing results report means the run is unconfirmed. Check disk space and permissions, then [resume the run](#resume-a-run). Keep the previous verified backup until you have checked its replacement.

The add-in exports the saved version identified during the scan. If a different version is open or there are unsaved edits, save or close the affected document and retry. The add-in leaves your open documents alone. Fusion can flag a drawing or electronics tab as modified the instant it opens. The add-in closes its own tabs before waiting for a cloud download and reports unexpected changes.

### when Fusion limits requests

During a hub, project or folder scan, the add-in retries a failed file or subfolder listing after 5, 15 and 45 seconds if Fusion reports a rate limit or a matching folder validation error. The progress dialog shows the wait and you can cancel.

If Fusion supplies a numeric `Retry-After` delay, the add-in honors the longer wait. Scanning stops if a wait would exceed two minutes, total retry waits would exceed five minutes, or Fusion requests another delay on the final attempt. Files already found can still be backed up.

A missing listing keeps the backup incomplete. Check the scan errors, wait a few minutes and start a fresh backup to include missed files. **Backup only if changed** can reuse verified copies. Resume keeps the original inventory.

## resume a run

1. Switch to the original hub. Check Fusion's **Job Status** for outstanding cloud requests before retrying. Wait for them to finish. A retry may send another export email.
2. In **Run Backup**, choose **Resume interrupted backup**, then **Choose backup directory**. Pick the dated folder containing the analysis and progress log. Only use a folder you trust. Its inventory determines which files Fusion will export.
3. Review the file count and formats and click **Back up**. Leave the folder and the active tab alone while Fusion works. You can cancel and resume again.
4. Check `backup_results_<timestamp>.json`. Reused exports have `reused: true`. Earlier reports and indexes stay in the same folder as `backup_previous_<timestamp>_<number>.json` and `backup_previous_index_<timestamp>_<number>.json`.

Resume uses the original **Backup only if changed** setting and rechecks the referenced files. For a fresh scan that includes more recent saves, select a hub, project or folder instead.

| condition | what happens |
|---|---|
| All files for a design match their recorded SHA-256 checksums | Resume skips opening the design. OBJ materials and textures count too. |
| A format is missing | Resume requests only the missing format for the inventoried version. A cloud converter that requires the latest version may refuse it. |
| A file changed, has no checkpoint or has conflicting archive types | The results flag a conflict and the existing output stays in place. Inspect it, move it aside if appropriate, then resume. Move the entire `_OBJ` folder for a mesh. |
| Fusion stopped twice on the same file | Resume sets its missing formats aside until a pass reaches the end of the inventory, even if another file interrupts the run. Look for `deferred: true`, check the file in Fusion, then resume again. |
| The original scan missed folders | Resume preserves scan errors. Start a fresh scan to include any omitted designs or later edits. |
| The scan was cancelled, the inventory changed or no usable log exists | Start a fresh backup. Keep the interrupted run for comparison. |

The add-in records the checksum of each verified export before putting it in its final location. If Fusion stops during that step, Resume checks the final copy or retries a missing one. Hidden folders beginning with `.fusion-export-` may contain unfinished files. Resume lists any it finds in `staging_folders` and leaves them alone. Use only the files listed as successful in the results.

Fusion gets a short pause to process cleanup after each document the add-in closes. An assembly gets extra time. Background work can still outlast the pause.

## troubleshooting

- If exports fail on a macOS drive, check that the destination supports hard links. Use an APFS volume for the backup, then copy the completed run to other storage.
- If the add-in is missing, check the folder name and nesting, restart Fusion and inspect Text Commands for load errors.
- If the command closes without starting a backup, reopen it. Fusion discards any pending request and lets you select the scope and destination again.
- If opening a design fails, confirm access, check that its upload finished and choose **Resume interrupted backup**.
- If an export fails on a deeply nested path, try a shorter destination and check the per-format error in the results.
