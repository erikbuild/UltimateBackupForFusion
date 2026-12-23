# check changed-only backups in Fusion

1. Run the changed-only host check from a single clean startup tab. Compare the result with opening and closing the same Autodesk sample directly. Record whether Fusion retains the original document.
2. In the host check, use the existing disposable unsaved sketch as the active document. Keep the document identity and open-tab assertions for every pass and verify the sketch survives. Keep the shipping add-in unchanged.
3. In Fusion, verify both default exports, repeat reuse without opening the sample, replacement of just a missing STEP, and Resume. Check the checkbox, retention hint and Resume controls in the installed command. Remove observers and confirm no test documents remain.
4. Review the test change, run the offline tests and project gates, then merge and push. Leave the tagged release and the hub backups intact.
