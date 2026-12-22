# Backup only if changed implementation plan

> Use the executing-plans or subagent-driven-development skill to work through each checkbox.

**Goal** Export just missing formats and changed saved versions. Every run should describe how to find its full selection.

**Architecture** Resolve existing checkpoints against the fresh inventory before opening a design. Keep an independent index of direct output paths alongside the results. Import the verified catch-up separately, with no private data in the repository.

**Tech stack** Fusion Python API, Python standard library and unittest.

**Spec** [Approved storage and verification design](../docs/superpowers/specs/2026-12-22-backup-only-if-changed-design.md)

## global constraints

- Full backups stay the default on macOS and Windows. Support all 15 selections.
- Never change source documents or earlier backups. Verify actual files before reuse.
- Use real files for offline tests and a small saved design for the Fusion check.

## review focus

1. A renamed design matches by ID. Another design with identical display fields must miss.
2. A checkpoint before publication, a redirected path or a damaged companion must miss.
3. A narrower run must not displace valid choices in another folder.
4. A cancelled or deferred design must keep gaps visible through Resume.
5. A parent archive can only cover its explicitly identified, verified member.

## 1. find verified copies

Files under `UltimateBackupForFusion/` include `history.py` and `recovery.py`. Test with `tests/test_history.py`.

- [ ] Write real inventory and checkpoint fixtures. Assert `pending == []` for a renamed, identical version and `pending == ['step242']` for one changed STEP file. Exercise review cases 1 to 3, wrong hub, mixed protocols, all formats and disabled mode.
- [ ] Run `python3 -B -m unittest tests.test_history` and confirm pending selections fail expectations.
- [ ] Build `History(run)` from matching sibling logs, excluding the active folder. Resolve `find(target, selection)` to a verified concrete outcome or no match, checking regular paths, hashes and companions. Use it only on pending selections in `RunProgress.remaining`. Keep current conflicts and deferrals intact. Save the mode as `changed_only`.
- [ ] Verify the same command passes. Commit tested matching logic.

## 2. import the catch-up snapshot

Files include `UltimateBackupForFusion/history.py`, a standalone utility outside the add-in under `scripts/` and `tests/test_baseline.py`.

- [ ] Test an exact inventory match, bad manifest or file hash, duplicate identities, traversal, redirects, wrong member version and wireframe notes. Assert refusal leaves no baseline.
- [ ] Run `python3 -B -m unittest tests.test_baseline` and see missing baseline support.
- [ ] Verify manifest digest, CSV, report, inventory and on-disk outputs. Publish a versioned baseline with relative paths, identities, per-file hashes, member names and notes without replacement. Feed verified matches to `History.find` after standard runs.
- [ ] Rerun the tests and commit the importer and baseline reader. Verify the real import separately after review.

## 3. present and recover a run

Files include `UltimateBackupForFusion/commands/backupCommand/entry.py`, `UltimateBackupForFusion/backup.py`, `tests/test_history.py` and `tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py`.

- [ ] Test index coverage, portable direct paths, interruptions, current conflicts, case 4 and Resume after removing a source. Add Fusion checks for the unchecked default, hidden option on Resume, zero opens on repeat and only the missing format regenerated.
- [ ] Confirm failure with `python3 -B -m unittest tests.test_history` and the host checks.
- [ ] Add the checkbox and retention hint, persist the mode in analysis, and offer full export or cancellation if no history exists. Include an atomic per-run index, required folders and counts of written, reused and outstanding formats. Preserve existing reports.
- [ ] Run the tests again. Update `README.md`, `docs/backup-guide.md`, `docs/development.md` and `docs/CHANGELOG.md`. Commit the working feature.

## 4. verify and deliver

- [ ] Run `make test`, `git diff --check` and the project gates. Review the net diff independently and fix reproducible findings with regression tests.
- [ ] Use the Fusion check with disposable outputs. Verify the original documents and changed-only dialog, including Resume.
- [ ] Import the approved baseline. Verify 2,034 native and 2,034 AP242 matches, including 24 parent members, using the saved inventory offline. Leave all earlier files intact.
- [ ] Squash development checkpoints, rerun gates, merge and push. Leave the tagged release intact.

## review follow-up

- [ ] Reproduce a damaged baseline with sibling history, a complete Resume with no siblings, and repeated hashing of a parent. Use real files and check the failed tests before changing the add-in.
- [ ] In `baseline.py`, `history.py` and `recovery.py`, distinguish an absent baseline from a rejected one. Ask before exporting uncovered formats, report rejected history and preserve current checkpoints.
- [ ] Share backup path checks in `backup_paths.py`. Use the selected root consistently and reject redirected descendants.
- [ ] Reuse verified parent digests within each pass only. Invalidate changed files and check the bytes again during indexing. Support cancellation during final verification.
- [ ] Recheck the real inventory, review the changes independently and repeat the release gates.
