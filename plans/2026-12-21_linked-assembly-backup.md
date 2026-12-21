# Linked assembly backups

The Fusion archive option should save a self-contained design as F3D and a linked assembly as F3Z. Keep STEP and STL independent. Preserve the inventoried version, the user's tabs and the existing manual recovery instructions.

1. Write failing tests for archive selection, deferred file delivery, cancellation, timeouts, corrupt or mismatched archives and report totals. Include the real add-in path in the Fusion test.
2. Give each linked assembly a private empty download directory. Activate only the intended saved version, capture its reference graph, and ask Fusion to package it. Handle one cloud request at a time, process Fusion events during the wait, and stop waiting on cancellation or timeout.
3. Verify the root, parent and child versions, embedded designs and archive integrity before publishing. Record the actual format and path, or explain any failure and how to export manually. Keep successful exchange files and restore the original tab.
4. Test the command in Fusion against the selected designs. Compare the results to the saved versions and linked components. Keep any cloud restore in a separately designated location.
5. Update the user guide, change log and project notes. Review the implementation, run the test and security checks, merge and confirm the pushed commit.
