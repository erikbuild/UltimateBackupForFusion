# Hub backup reliability and recovery

Keep verified output safe across Fusion interruptions. During a full hub run the host aborted in its document disposal worker after closing a linked assembly while the main thread was translating the next design. The crash report identifies the failing worker. It does not establish that any particular design is corrupt.

1. Compare Fusion's log and native crash stack with the inventory and actual files. Preserve the original report, confirm the active hub, recheck failed folders and retain each saved version.
2. Resume this run using the installed release's export routines. Independently validate existing outputs, skip completed formats, preserve open documents and record each remaining operation and outcome. Allow cleanup between documents. Reconcile the inventory and exports after completion.
3. Pin failure cases with offline tests and a real host check. Reduce overlap at document handoff, keep the command responsive to cancellation, and preserve useful progress and diagnostic context if the host exits. Keep normal report semantics and never claim a partial run completed.
4. Test with real Fusion documents, assess whether cleanup still overlaps, and document recovery and remaining limits. Run the suite, independent review, repository checks and commit the scoped changes. Leave the published release intact.

## approved design

In **Run Backup**, choose **Resume interrupted backup** from the scope menu, then choose the dated run folder. Use the active hub and the original inventory, saved versions and formats. Skip a verified file only if its contents match the checkpoint. Retry missing files. Report conflicting files and leave them untouched. A cancelled scan needs a fresh inventory.

The export loop stays on Fusion's main thread. After closing an owned document, process events during a cancellable pause of 0.5 seconds, or 2.5 seconds for linked designs. This reduces overlap with background cleanup. It cannot establish that a native worker finished. Keep the normal checks for unsaved edits, cloud timeouts and cancelled work.

## implementation plan

Use Python's standard library and the supplied Fusion API on macOS and Windows. Keep the real hub recovery separate from development and keep hub identifiers and names out of the repository. Checkpoints add local disk writes and a content hash pass. Resume may request missing online formats again.

1. [ ] In `tests/test_recovery.py`, exercise real temporary run directories. Confirm failure before adding `UltimateBackupForFusion/recovery.py`. Bind an append-only progress log to the analysis, validate hub, scan state and timestamp, and rebuild target paths from the full ordered inventory. Test truncated writes, corrupt inputs, duplicate names, links and a second interruption. Run `python3 -B -m unittest discover -s tests -p test_recovery.py`.
2. [ ] Test content changes, missing outputs, OBJ companions, Inventor ZIPs, both native suffixes and both STEP schemas. Share path construction with the exporter. Record verified output checksums before closing each design. Fail safely on a checkpoint write error. Preserve the previous results when writing a resumed report.
3. [ ] Add handoff and cancellation tests, then integrate the pause after successful owned closes in `commands/backupCommand/entry.py`. Record which version is being opened. Skip Fusion access for complete targets and merge reused outcomes with attempted formats. Keep original scan errors and report all conflicts. Stop if the hub changes.
4. [ ] Add real checks to `tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py` for the scope menu, a closed sample, a second interruption, restored missing files and untouched edits. Wire the menu, folder picker and validation into the existing command. Check the original tab and document set after each run.
5. [ ] Document the workflow, limitations and checks. Run `make test`, `make preflight`, the push gate, independent review and Fusion host checks. Commit each verified unit with its tests and release note. Merge and push the reviewed changes.

## linked design evidence

Three saved assemblies reproduced the same rejection on a second cloud request. Each package has a linked object typed `zip` with a `.zip.f3d` name, Fusion metadata and matching versioned links. Pin that case and rejection of unrelated ZIP files in `tests/test_assembly_archive.py` before changing `assembly_archive.py`. Verify the returned packages against the open documents' reference graphs, publish only validated files and keep the existing STEP results.

## recovery review

1. Pin the remaining filesystem guards and live command checks. Exercise damaged reports, a replaced log, symlinked folders, material files, interrupted designs and preserved results.
2. Hash verified staging files and flush the checkpoint immediately before publication. Keep the existing no-replace publish. Mark temporary export directories clearly and report leftovers without removing them.
3. After two unfinished openings of the same item, keep its verified formats and report a failure for missing formats on the next pass. Continue the rest in inventory order. A subsequent explicit resume can retry the isolated design.
4. Check both sides of publication with real files. Rerun the host checks, local suite, mutation checks and independent review before merging.

## interrupted recovery passes

1. Reproduce a second interruption after skipping a design. Keep deferred work isolated through cancellations and crashes until the full inventory has been visited. Identify the affected design in the confirmation.
2. Exercise checkpoint order and temporary names through real file operations and the Fusion host check, including an Inventor package and a refused checkpoint.
3. Test interrupted mesh publication and concurrent scan and export errors. Provide recovery instructions for the affected directory and surface the reason for an interruption before scan errors.
4. Test the final completion message with both kinds of errors, reject malformed error entries before creating a log and exercise the production paths for writing deferrals and assigning Inventor destinations. Check the deferred outcome in the Fusion sample run.
