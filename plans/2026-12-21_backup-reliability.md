# Reliable Fusion backups

Keep the command, its three scopes and export formats, and the JSON inventory and results. Protect open work, export the exact selection and make incomplete backups obvious.

1. Reproduce the reported failure modes with regression tests. Run Python unit and filesystem integration tests through `make test`. Use a Fusion script to exercise real exports and reopen the archive.
2. Use Fusion's folder picker and project IDs. Build settings from each dialog, validate the selection, and dispatch the work on Fusion's main thread after the command transaction ends.
3. Keep project and folder ancestry and version identity from analysis through export. Reserve a fresh directory per run and safe, distinct paths for every file. Report inaccessible sources and unsupported files explicitly.
4. Protect documents that were already open. Close only documents opened for export, verify each output, and report full, partial, failed, skipped and unfinished work on completion or cancellation.
5. Verify the dialog, export formats and archive geometry in Fusion. Update installation, supported scope, limitations and recovery instructions. Review the diff, run tests, audits and Git hooks, then merge and verify the pushed revision.
