# check changed-only backups in Fusion

1. Run the changed-only host check from a single clean startup tab. Compare the result with opening and closing the same Autodesk sample directly. Record whether Fusion retains the original document.
2. In the host check, use the existing disposable unsaved sketch as the active document. Keep the document identity and open-tab assertions for every pass and verify the sketch survives. Keep the shipping add-in unchanged.
3. In Fusion, verify both default exports, repeat reuse without opening the sample, replacement of just a missing STEP, and Resume. Check the checkbox, retention hint and Resume controls in the installed command. Remove observers and confirm no test documents remain.
4. Review the test change, run the offline tests and project gates, then merge and push. Leave the tagged release and the hub backups intact.

## checkbox label

1. Reproduce the missing label in the running dialog. Check the layout property as well as the name in the Fusion host test. Confirm the test fails on the unlabeled input.
2. Use the same two-column layout as the export checkboxes. Reload the add-in and inspect the label, hint and scope changes in the real dialog.
3. Run the sample check against the installed command, check startup and cleanup, and review the label correction before shipping.

## directory picker

1. With the checkbox selected, check whether the default dialog still shows the directory button. Verify a one-row retention reminder in the host check.
2. Fit the reminder on one line and keep the recovery index guidance in the tooltip. Verify the button and hint together, then open and cancel the folder picker.
