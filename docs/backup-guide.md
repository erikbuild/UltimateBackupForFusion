# backup guide

Use the [first backup walkthrough](../README.md#run-a-backup) to select a folder and start a run. This guide explains what each export contains and how to check the result.

[Export formats](#export-formats) · [Output structure](#output-structure) · [Recovery](#check-and-recover-a-backup) · [Troubleshooting](#troubleshooting)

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

### online conversions

The add-in chooses F3D for standalone designs and F3Z for linked assemblies. Keep Fusion online and leave the active tab alone during the request. Autodesk packages each F3Z in the cloud and may send a download-ready email for each assembly.

Formats labeled **cloud** require Autodesk's online converters and the latest saved version. Availability depends on the Fusion license and the design. The add-in requests one conversion at a time. If a download times out after five minutes, local exports continue. The results report identifies the timed-out file and any remaining online exports, including F3Z, that were deferred. Check **Job Status** before retrying.

### translator settings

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

## troubleshooting

- If exports fail on a macOS drive, check that the destination supports hard links. Use an APFS volume for the backup, then copy the completed run to other storage.
- If the add-in is missing, check the folder name and nesting, restart Fusion and inspect Text Commands for load errors.
- If the command closes without starting a backup, reopen it. Fusion discards any pending request and lets you select the scope and destination again.
- If opening a design fails, confirm access, check that its upload finished and retry just its folder.
- If an export fails on a deeply nested path, try a shorter destination and check the per-format error in the results.
