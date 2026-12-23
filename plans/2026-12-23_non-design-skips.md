# report design backup coverage

1. Replay the saved hub results without modifying the backup. Trace the status from the export outcomes to the results, index and Fusion dialog.
2. Test mixed inventories, selections with no designs and real errors. Keep the skip count and reasons visible. Require every design to succeed and every item to be accounted for. Preserve cancellation, scan and close errors.
3. Use the same completion status for fresh, changed-only and resumed runs. Explain the distinction in the backup guide and changelog. Leave existing reports and exports alone.
4. Verify the saved hub results in memory and test small real Fusion selections in temporary storage. Check the original tab, startup setting and reports. Run the suite, independent review and push gates before merging.

## review checks

1. Exercise the production file classification and the dialog summary in offline tests. Distinguish the raw `.design` extension from a Fusion design and confirm a skipped `.f3d` cannot report success.
2. Replay the inventoried extensions, verify the installed command and recheck the reports before pushing.
3. Exercise the command's drawing skip alongside the real solid in the local Fusion check. Confirm the check catches a missing extension in a scratch copy and document the visible dialog check.
