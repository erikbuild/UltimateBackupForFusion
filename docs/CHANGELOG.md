# changelog

## 2026-12-21

### added
- The backup dialog offers all 15 Fusion design export choices. Fusion archive and STEP AP242 start checked. STEP AP214 has its own checkbox and filename. Expand **More formats** for the other 12 choices.
- backup: the Fusion archive option automatically downloads and verifies F3Z packages for linked assemblies and flags any that still need manual export.

### changed
- installation: version 1.0.0 installs from the [inner UltimateBackupForFusion folder](../README.md#installation). Look for the blue cube with an orange download arrow in the add-in list and on the ribbon.
- In the Design workspace, use **Utilities > Ultimate Backup > Run Backup** to open the backup dialog.
- The add-in is named **Ultimate Backup for Fusion**. Use `UltimateBackupForFusion` for the [installation folder](../README.md#installation), Python entry point and manifest.

### fixed
- backup: select a Fusion folder directly, preserve open documents and saved versions, and identify incomplete exports, cancelled runs and linked assemblies that need F3Z.
