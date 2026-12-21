# Ultimate Backup on the Utilities ribbon

In the Design workspace, put the existing backup icon in its own **Ultimate Backup** group on **Utilities**, next to **Add-Ins**. **Run Backup** opens the existing dialog. Keep the product name on backup progress and result messages, and keep the existing command ID and export behavior.

1. Check the live tab and panel IDs. Add a failing Fusion check for the group, button, icon promotion and absence of a duplicate in Add-Ins.
2. Create the panel through the Utilities tab, promote the command and remove the add-in's control and empty panel on shutdown. Leave the built-in panel and its controls intact.
3. Update the instructions and changelog. Test start, stop, restart and clicking the button in Fusion. Cancel without starting a cloud job, then run the local export and recovery check.
4. Review the change, run the offline suite and repository audits, then merge and verify the push.
