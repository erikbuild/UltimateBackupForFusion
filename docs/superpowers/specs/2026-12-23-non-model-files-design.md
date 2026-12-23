# Non-model files in Run Backup

Erik chose four independent categories in Run Backup and asked for live restore tests. Keep the 15 design choices and their defaults. The collapsed Include non-model files group starts unchecked. Users can also clear the design choices and select only other files.

## Approaches

A separate download script would miss the add-in's Resume and changed-only checks. Converting all inputs to exchange formats would lose editable data and links. Use the existing inventory, staging and history for each requested output. Preserve uploaded files by their original names, pair a drawing archive with a PDF, verify each electronics project's native archive and the saved children it actually contains, and export libraries locally as FLBR.

## Recovery

Use exact saved version IDs and checksums. Track each schematic and board in the index even if it appears before its project or shares a name. Flag any requested file without a verified copy. Intentional exclusions are normal. Never save over cloud data or discard an edited tab. Check the results by importing representative copies into isolated folders in the previously selected Personal project. Do not run another whole-hub backup or publish a release as part of this change.
