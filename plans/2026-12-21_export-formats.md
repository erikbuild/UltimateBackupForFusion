# Fusion export formats implementation plan

Implement the [approved design](../docs/superpowers/specs/2026-12-21-export-formats-design.md) with Python and the installed Fusion API. Use the existing inventory, per-format results and same-volume staging. Keep the list, labels, default selection and output naming together. No changes to hub access or installation.

## review focus

Check wrong STEP schemas, duplicate names, partial downloads, cancelled multi-format runs and attempts to export a different saved version. Keep all tests independent of private designs except the explicit live Amplify run.

## tasks

- [ ] Inspect a real AP214 header and try the AP242 route with a disposable solid. Record translator choices, companion files, cloud requirements and output signatures.
- [ ] In the offline tests and Fusion host check, demonstrate the missing choices, incorrect defaults and acceptance of wrong formats. Run each new test against the existing behavior first.
- [ ] Define the ordered formats, labels and separate STEP paths. In the backup command, show the top three and a collapsed group for the rest. Check both groups when validating a selection.
- [ ] Add local export dispatch and format checks. Exercise both STEP variants, dotted filenames, sidecars and invalid data. Use real Fusion exports in the host check and confirm the source document survives.
- [ ] Extend the private download workflow to the whole-design cloud formats. Pin the saved design, check cancellation and timeouts, and validate the actual result before publication. Test with a single approved Amplify part and check the output directory and JSON reports.
- [ ] Update the user guide, developer notes and changelog. Run the suite and audits, verify the dialog in Fusion, review the diff independently, merge and confirm the remote commit.

## review follow-up

- Test a stalled download, regional design identifiers and truncated Inventor and SketchUp files. Continue local backups after a cloud timeout and report every unavailable format. Preserve recovery guidance for a linked document that cannot open.
- Compare OBJ and STL coordinates in a real millimeter design. Pin rejection of bad packages and file signatures, check the dialog again and repeat the release checks.
