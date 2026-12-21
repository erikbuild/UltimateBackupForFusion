# installable add-in

Make `UltimateBackupForFusion/` the single folder to copy into Fusion's AddIns directory. Keep the command ID, project name, settings and export behavior intact. The repository root holds the documentation, tests, development tools and the installable folder. Erik chose 1.0.0 for the first manifest version.

## implementation

1. Pin the inner folder, matching entry point, manifest version, icons and independent imports in installation tests. Run them against the checkout before moving the files.
2. Stop the idle add-in. Move its Python modules, command, utilities, manifest and artwork into the inner folder. Point the host check and offline tests at it.
3. Draw a faceted blue design cube with a download arrow in SVG. Render transparent artwork for the small menu and large ribbon buttons, including high-density screens. Update installation and upgrade instructions.
4. Check the package in isolation, retarget the existing macOS link and verify registration, artwork, version, dialog and local export in Fusion. Run offline tests, audits and independent review before merging and pushing.
