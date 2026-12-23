# link Ultimate Backup for Fusion from a checkout

The add-in lives in the inner `UltimateBackupForFusion/` folder. Fusion needs only that directory. For a standalone installation, follow the [copy instructions](../../README.md#installation).

## settings

| setting | action |
|---|---|
| add-in folder | select the directory containing both `UltimateBackupForFusion.manifest` and `UltimateBackupForFusion.py` |
| Run on Startup | note the current setting and restore it after linking |

## switch a linked checkout

1. Stop the add-in in **Scripts and Add-Ins**. If you linked the repository root through Fusion, unlink that entry. If you used a filesystem symlink in `AddIns`, move just the symlink outside `AddIns`. Keep the checkout in place.
2. Restart Fusion and search for **UltimateBackupForFusion**. If the inner folder is already listed, select it. Otherwise use **+** to select the inner folder.
3. Check that one entry shows the version in the [add-in manifest](../../UltimateBackupForFusion/UltimateBackupForFusion.manifest) and the expected full path. Click **Run** and open **Design > Utilities > Ultimate Backup > Run Backup**. Restore your startup preference.

## scope and rollback

This changes only the local Fusion registration. Backup folders, cloud designs and environment variables are unaffected. To roll back, stop the add-in, unlink the inner folder and restore the previous installation from its matching checkout revision.
