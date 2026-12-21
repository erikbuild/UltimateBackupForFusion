# changelog

## 2026-12-21

### added
- backup: the Fusion archive option automatically downloads and verifies F3Z packages for linked assemblies and flags any that still need manual export.

### changed
- In the Design workspace, use **Utilities > Ultimate Backup > Run Backup** to open the backup dialog.
- The add-in is named **Ultimate Backup for Fusion**. Use `UltimateBackupForFusion` for the [installation folder](../README.md#installation), Python entry point and manifest.

### fixed
- backup: select a Fusion folder directly, preserve open documents and saved versions, and identify incomplete exports, cancelled runs and linked assemblies that need F3Z.
