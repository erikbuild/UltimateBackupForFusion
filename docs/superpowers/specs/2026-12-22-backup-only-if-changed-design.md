# Backup only if changed

Reduce Fusion document opens and cloud conversions across backups. After each
scan, export just the saved versions and requested formats that lack a verified
copy. Give the user one index for finding everything in the selected scope.

See the [backup guide](../../backup-guide.md) for full backups and recovery.

## approaches

| Storage | Tradeoff |
|---|---|
| Changed files and a complete index | Erik chose this to save space across platforms. Keep all referenced folders together. |
| Self-contained dated folders | Easier to move separately. Local copies take more space on filesystems without cloning. |

## running a backup

- Add **Backup only if changed** to Run Backup, initially unchecked for hub,
  project and folder backups. Explain that earlier folders must stay together
  under the selected backup directory. Leave full exports as the default.
- Scan the selected scope each time. Compare against verified exports in
  sibling backup folders under that directory, newest matching copy first.
  A narrower run must not hide usable copies from a broader one.
- If no matching history exists for this hub, offer to start a full backup
  or cancel before opening a document. With zero changes, write reports and
  the index without opening designs or requesting cloud exports.
- **Resume interrupted backup** retains the saved mode, inventory and format
  choices. Preserve current-run conflicts, cancellation and crash deferrals.
  Recheck earlier copies when resuming. Never substitute a later saved version.

## deciding what to export

Match hub, Fusion file ID, exact saved version ID and requested format. Names,
folder moves and timestamps do not establish a change. Limit coverage to saved
designs and their saved references. Keep exclusions and scan errors visible.

| State | Action |
|---|---|
| Verified match | Record the actual file location and SHA-256. Skip Fusion entirely if all choices match. |
| Different saved version or design | Export every requested format for that version. |
| Missing format or damaged copy | Try another matching copy, then export just the missing format. |
| Prior design absent from the scan | Leave earlier backups untouched. Include only the current scope in the index. |

Check bytes before reuse, including every OBJ companion. Keep STEP AP214 and
AP242 distinct, retain concrete F3D or F3Z and Inventor part or package paths.
Use the existing inventory and matching progress log to reconstruct each
direct export path, even for an interrupted run. A checkpoint can precede
publication, so require the published bytes to match. Ignore results-only
folders, unsafe paths, redirected directories and mismatched identities.
Never modify an earlier backup.

## index and recovery

Write a complete, readable index in each dated folder, including full runs.
List the current project, folder, name, identity, version and each selected
format with its outcome. Use direct paths relative to the backup directory,
including member names for embedded designs. Moving the entire directory
together must keep the index usable. Avoid chains through earlier indexes.

Distinguish exports written, verified copies reused and outstanding work in
the results and completion message. Name the folders needed for recovery.
An interrupted or partial run must show gaps. Never count a missing copy as
covered. Keep a progress record for each verified export so Resume can rebuild
the index after interruption.

## first comparison

Propose a one-time local import of the verified catch-up index paired with
its original Fusion inventory. Check the recorded digest of the checksum
manifest and its entries for the CSV and report. Match the report's hub,
counts and each CSV version ID to exactly one inventory design, then verify
the native and STEP bytes against their recorded hashes. Write a separate
baseline under the backup directory only after all checks pass. Keep private
paths and hub data outside the add-in and repository.

Only the baseline's explicitly recorded native members qualify for reuse
inside a parent F3Z. Verify the archive, the exact member and its saved
version. Show how to locate that member in the index. Never infer coverage
for other children or present a parent as a standalone export of its child.
Reject ambiguous matches and preserve special export notes, including
wireframe STEP provenance.

## verification

Exercise all formats, colliding names, moved folders, changed versions, mixed
scopes, unsafe or missing data, cancellation and Resume with real files.
In Fusion, back up a small saved sample twice, then remove one test output
and repeat. Verify zero document opens on the unchanged pass and a single
replacement on the last pass. Preserve user documents and cloud originals.
Check the imported baseline locally without running another hub export.
