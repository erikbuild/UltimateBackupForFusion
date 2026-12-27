# changelog

## 2026-12-27

### added
- ribbon: set `use_custom_panel` to `true` in `config.json` to move **Run Backup** to a panel on **Solid** that several add-ins can share. The option is off by default, so the button stays in **Ultimate Backup** on **Utilities**. It also stays there if the file has a mistake, and Fusion's log names the problem.

### changed
- installation: [version 1.3.1](https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.3.1) includes the fix for the unpinned button in the [add-in ZIP](https://github.com/erikbuild/UltimateBackupForFusion/releases/download/v1.3.1/UltimateBackupForFusion-1.3.1.zip).
- installation: [version 1.3.0](https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.3.0) includes the toolbar panel option in the [add-in ZIP](https://github.com/erikbuild/UltimateBackupForFusion/releases/download/v1.3.0/UltimateBackupForFusion-1.3.0.zip). An update replaces `config.json`, so set the option again afterwards.

### fixed
- ribbon: **Run Backup** stays unpinned in the shared panel once someone unpins it. The add-in used to pin it again every time Fusion started. An update may still pin it again.

## 2026-12-23

### added
- backup: choose uploaded originals, drawings with PDF copies, electronics projects and libraries under **Include non-model files**. All four choices start unchecked. Resume and changed-only backups check the selected files and their archive members. See [how to restore each type](backup-guide.md#non-model-files).
- reports: drawings use the same file type whether exported, reused or skipped. Missing schematic and board entries explain when to resume a failed project or include an excluded project.

### changed
- installation: [version 1.2.1](https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.2.1) includes automatic retries for rate-limited scans in the [add-in ZIP](https://github.com/erikbuild/UltimateBackupForFusion/releases/download/v1.2.1/UltimateBackupForFusion-1.2.1.zip).
- installation: [version 1.2.0](https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.2.0) includes all four non-model options in the [add-in ZIP](https://github.com/erikbuild/UltimateBackupForFusion/releases/download/v1.2.0/UltimateBackupForFusion-1.2.0.zip). Fusion archives and STEP AP242 remain the defaults.
- installation: [version 1.1.0](https://github.com/erikbuild/UltimateBackupForFusion/releases/tag/v1.1.0) packages the add-in in a single folder. The installation guide links directly to the release ZIP.

### fixed
- backup: hub, project and folder scans automatically retry file and subfolder listings when Fusion limits requests. You can cancel during the wait. Retry waits total at most five minutes per scan. A listing that still fails keeps the backup incomplete.
- backup: skipping drawings and other non-design files no longer marks a successful design backup incomplete. Results list each skipped file's extension. A selection containing only those files shows **No Fusion designs found**.

## 2026-12-22

### added
- backup: check **Backup only if changed** to export missing formats and changed saved versions. Each dated folder includes an index of verified copies. Keep the earlier folders listed in that index.
- backup: the optional catch-up importer verifies a saved inventory, source manifest and export bytes before recording an independent comparison baseline.

### fixed
- backup: **Output Settings** displays the **Backup only if changed** label beside its checkbox. The reminder uses one line to leave room for the directory button.
- backup: Run Backup warns before exporting when it cannot verify an imported baseline. Resume skips the full export prompt when all files are present. You can cancel the final file check and resume it later.
- backup: F3Z exports can finish when Fusion treats a slash in the assembly name as a folder separator. The backup filename still uses an underscore.

## 2026-12-21

### added
- backup: choose **Resume interrupted backup** in Run Backup to check existing files and retry missing formats from the original inventory. Each verified export gets a progress checkpoint. If Fusion stops twice on one design, Resume sets it aside until a pass reaches the end of the inventory.
- The backup dialog offers all 15 Fusion design export choices. Fusion archive and STEP AP242 start checked. STEP AP214 has its own checkbox and filename. Expand **More formats** for the other 12 choices.
- backup: the Fusion archive option automatically downloads and verifies F3Z packages for linked assemblies and flags any that still need manual export.

### changed
- backup: after closing a design, the add-in lets Fusion process cleanup before opening the next one. Linked assemblies get more time. You can cancel during the pause.
- licensing: Ultimate Backup for Fusion is available under the GNU GPL, version 3 or later. The install folder includes the license, notice and the project's own Fusion event handlers.
- installation: version 1.0.0 installs from the [inner UltimateBackupForFusion folder](../README.md#installation). Look for the blue cube with an orange download arrow in the add-in list and on the ribbon.
- In the Design workspace, use **Utilities > Ultimate Backup > Run Backup** to open the backup dialog.
- The add-in is named **Ultimate Backup for Fusion**. Use `UltimateBackupForFusion` for the [installation folder](../README.md#installation), Python entry point and manifest.

### fixed
- backup: the completion dialog shows export failures and any missed folders together. Resume rejects malformed scan errors and identifies the entire OBJ folder to move aside for a mesh conflict.
- backup: assemblies with `zip` references named `.zip.f3d` can now finish automatically. The add-in checks their saved links, Fusion metadata and archive integrity.
- ribbon: stopping the add-in closes an open Run Backup dialog so you can start it again without restarting Fusion.
- backup: select a Fusion folder directly, preserve open documents and saved versions, and identify incomplete exports, cancelled runs and linked assemblies that need F3Z.
