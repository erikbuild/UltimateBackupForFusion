<p align="center">
  <img src="UltimateBackupForFusion/AddInIcon.svg" width="96" alt="">
</p>
<h1 align="center">Ultimate Backup for Fusion</h1>
<p align="center">
  Back up Autodesk Fusion projects to your computer, with editable archives and STEP files in one run.
</p>
<p align="center">
  <a href="https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.3.0"><img alt="Version 1.3.0" src="https://img.shields.io/badge/version-1.3.0-1761bf"></a>
  <a href="#installation"><img alt="Autodesk Fusion" src="https://img.shields.io/badge/Autodesk-Fusion-f58a1f"></a>
  <a href="#installation"><img alt="macOS and Windows" src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows-1463c6"></a>
  <a href="#license"><img alt="License GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-22845a"></a>
</p>
<p align="center">
  <a href="#installation">Install</a> ·
  <a href="#run-a-backup">Run a backup</a> ·
  <a href="docs/backup-guide.md#check-and-recover-a-backup">Restore files</a> ·
  <a href="docs/CHANGELOG.md">Changelog</a>
</p>

![Run Backup in Fusion beside a blue and orange coupling, with Home/Test selected and Fusion archive and STEP AP242 checked](docs/screenshots/run-backup.png)

Choose a folder, a project or the entire active hub. The add-in preserves your folder structure, checks each export and records the saved version of each file. Each run has its own timestamped folder.

## installation

Use an up-to-date Autodesk Fusion with the [cloud folder picker](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_CloudFolderDialog.htm). Fusion includes the Python runtime.

1. [Download UltimateBackupForFusion-1.3.0.zip](https://github.com/erikbuild/UltimateBackupForFusion/releases/download/v1.3.0/UltimateBackupForFusion-1.3.0.zip) and unzip it. Copy the **UltimateBackupForFusion** folder into the directory for your system.

   | system | add-ins directory |
   |---|---|
   | macOS | `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/` |
   | Windows | `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\` |

2. Check that `UltimateBackupForFusion.manifest` and `UltimateBackupForFusion.py` sit together directly inside `AddIns/UltimateBackupForFusion/`. Keep the whole folder intact, including `LICENSE` and `NOTICE`.
3. In Fusion, open **Design > Utilities > Add-Ins > Scripts and Add-Ins**. Select **UltimateBackupForFusion** under **Add-Ins** and click **Run**. Enable **Run on Startup** to keep the button available whenever you open Fusion.

To put the button in its own toolbar panel instead, **ERIKBUILD** on the **Solid** tab, set `use_custom_panel` to `true` in `UltimateBackupForFusion/config.json` and restart the add-in. An update replaces that file, so set it again afterwards. You can unpin the button there as long as another one stays pinned. It stays unpinned when Fusion restarts, but an update may pin it again.

<details>
<summary>Upgrading or running from a checkout?</summary>

Stop the add-in first and move the previous copy outside `AddIns`. Restart Fusion if the list still shows a blank version or the ribbon shows a gear. Recheck **Run on Startup** after upgrading. Developers can [link the checkout](docs/migrations/2026-12-21-fusion-install-folder.md) to avoid maintaining a second copy.

</details>

## run a backup

Save your edits, wait for uploads to finish and confirm the active hub. In **Design > Utilities > Ultimate Backup**, click the blue cube with the orange arrow or choose **Run Backup** from the group menu.

![Fusion Utilities ribbon with the Ultimate Backup group beside Add-Ins](docs/screenshots/utilities.png)

1. For a small first run, change **All Projects in Active Hub** to **Specific Folder** and click **Choose Fusion folder**. The backup includes subfolders. If the picker is unavailable, **Single Project** lets you choose a whole project from a list.
2. Keep the two default formats or expand **More formats** for 12 additional options. You can select both STEP variants in the same run.
3. Click **Choose backup directory** and pick a writable folder with enough free space. On macOS, use a volume that supports hard links, such as APFS.
4. For repeat backups, you can check **Backup only if changed** under **Output Settings**. Leave it unchecked for a full, independent backup.
5. Click **Back up** and leave Fusion's active tab alone while it exports. Open the backup folder from the completion dialog to check the results.

### include non-model files

In **Run Backup**, expand **Include non-model files** and choose the categories you want. All four start unchecked.

| select | files saved |
|---|---|
| Uploaded files | Original PDFs, images, ZIPs, Gerbers and other downloadable files |
| Drawings | Editable F3Z with linked models and a separate PDF of all sheets |
| Electronics projects | F3Z with linked schematics and boards |
| Electronics libraries | Native FLBR files |

Close the related tabs before starting. To back up only these categories, clear the design formats. **Backup only if changed** and **Resume interrupted backup** cover these files too. See [how to restore each type](docs/backup-guide.md#non-model-files).

### back up only changes

Choose the same backup directory each time. The add-in scans for saved versions and checks earlier exports on disk. If you add STEP AP214 to a selection that already has verified Fusion and STEP AP242 copies, only AP214 needs exporting.

**Keep the dated folders together.** The new folder contains the changed or missing exports and a [complete index](docs/backup-guide.md#find-files-across-backups) pointing to every verified copy. When nothing changed, Fusion can finish without opening any designs.

### resume an interrupted backup

Open **Run Backup**, select **Resume interrupted backup** and choose the dated folder inside your backup directory. Check the saved format choices and click **Back up**. The add-in checks existing files against its progress log, retries missing formats at the original saved versions and leaves changed files untouched.

Use a run you created on the active hub. If Fusion stopped during a cloud export, check **Job Status** before resuming. A cancelled scan or a run without a progress log needs a fresh backup. [See how checkpoints and conflicts work](docs/backup-guide.md#resume-a-run).

## export formats

| choice | what you get | default |
|---|---|---|
| Fusion archive | An editable F3D for a standalone design or an F3Z package for an assembly with external links | On |
| STEP AP242 | CAD exchange with support for manufacturing annotations such as dimensions and tolerances | On |
| STEP AP214 | Geometry, assemblies and colors for CAD systems that expect AP214 | Off |

<details>
<summary>Show all 15 choices in Fusion</summary>

<p align="center">
  <img src="docs/screenshots/formats.png" width="480" alt="Expanded More formats group showing 3MF, Inventor, DWG, DXF, FBX, IGES, OBJ, SAT, SketchUp, SMT, STL and USDZ">
</p>

</details>

F3Z and formats marked **cloud** use Autodesk's online services and may trigger export emails. If you cancel, completed files stay on disk and submitted jobs may still finish. See the [format and verification guide](docs/backup-guide.md#export-formats) for file checks, timeouts and translator limitations.

## check your backup

Open `backup_results_<timestamp>.json` for file paths, errors and any assemblies that need a manual F3Z export. The companion `backup_analysis_<timestamp>.json` lists the saved versions found during the scan. **A missing results report means the run is unconfirmed.**

Open a sample F3D in Fusion before relying on the backup. To restore a linked assembly, upload its F3Z into an empty Fusion folder and check the restored links. [See the recovery steps](docs/backup-guide.md#check-and-recover-a-backup).

[Troubleshooting](docs/backup-guide.md#troubleshooting) · [Report an issue](https://github.com/erikbuild/UltimateBackupForFusion/issues) · [Development and testing](docs/development.md)

## license

Copyright © 2025–2026 Erik Reynolds. Ultimate Backup for Fusion is licensed under the [GNU General Public License, version 3 or later](LICENSE) ([GPL-3.0-or-later](UltimateBackupForFusion/NOTICE)). Autodesk Fusion is a separate application and supplies the Python API.
