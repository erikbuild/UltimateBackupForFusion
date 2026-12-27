# development and testing

Run the offline tests before testing inside Fusion. The host checks exercise real documents and translators using the add-in from this checkout.

[Installation](../README.md#installation) · [Link a checkout](migrations/2026-12-21-fusion-install-folder.md) · [Add-in lifecycle](../CLAUDE.md)

## local checks

| command or action | purpose |
|---|---|
| `make test` or `python3 -m unittest discover -s tests -v` | Run unit and filesystem integration tests outside Fusion |
| `make preflight` | Run the repository audits |
| Add `tests/UltimateBackupForFusionCheck` under **Scripts** in Fusion and click **Run** | Check event lifetimes, export a temporary solid in all ten local formats, verify that skipping a drawing keeps the run complete, compare OBJ and STL dimensions, check both STEP schemas and compare the volumes after importing F3D and both STEP files |
| Check `DEBUG = True` in `UltimateBackupForFusion/config.py` and restart the add-in | View details in the Text Commands window |

The Fusion check logs a pass or failure and the location of `UltimateBackupForFusionCheck.json` in the system temporary directory. For the following checks, select Python in **Text Commands** and substitute the absolute path to the checkout.

### ribbon and events

With the add-in running and `use_custom_panel` off, check that **Run Backup** appears once, immediately after **Add-Ins** on **Utilities**, and is visible by default.

```python
import runpy; checks = runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py'); checks['check_ribbon']()
```

Run `checks['check_events']()` to test event handling alone. The add-in callback should stop after cleanup while the dialog callback still receives the second event.

Stop the add-in in **Scripts and Add-Ins** and run `checks['check_blocked_start']()`. It checks that the dialog, button, empty group and command definition are gone, then temporarily reserves the command ID to verify that a failed start leaves no group. While the add-in is stopped, `checks['check_button_place']()` starts a temporary copy of it with each panel setting in `config.json` and finds the button. It also unpins the button, pins it again and checks that a restart of the copy keeps each choice. Start the add-in again, wait for the ribbon button to appear and repeat `checks['check_ribbon']()`. Each check prints **PASS** on success.

To test shutdown with the dialog open, click **Run Backup** and leave the dialog open. Stop the add-in from the Python console using its `Script` object's `stop()` method, then run `checks['check_ribbon'](False)`. Restart the add-in and confirm you can open and cancel the dialog.

### resume dialog

With the add-in running and the dialog closed, run these lines in the Python console to capture the next command's inputs.

```python
definition = adsk.core.Application.get().userInterface.commandDefinitions.itemById('erikbuild_UltimateBackupForFusion_backupCmd')
dialogs = []
capture = type('Capture', (adsk.core.CommandCreatedEventHandler,), {'notify': lambda self, args: dialogs.append(args.command.commandInputs)})()
definition.commandCreated.add(capture)
```

Open **Run Backup** and run `checks['check_format_dialog'](dialogs[-1])`. Check that **Backup only if changed** has a visible label and starts unchecked. Select it and confirm that the reminder and **Choose backup directory** button are both visible. Select STL under **More formats** and collapse the group. Choose **Resume interrupted backup** and run these lines while the dialog stays open.

```python
definition.commandCreated.remove(capture)
checks['check_resume_dialog'](dialogs.pop())
```

Expect **PASS**. Open and cancel the directory picker, then switch back to **All Projects in Active Hub**. Confirm STL and **Backup only if changed** are still selected and cancel the command.

## online checks

These checks contact Autodesk and may trigger export emails. Use designs you have permission to export.

To check automatic retries without exporting, pass a small, nonempty, unchanged Fusion DataFolder to `checks['check_scan_retries'](folder)`. This integration check replays the recorded file and subfolder errors once each, then reads live data. It compares the resulting inventory with a clean scan and checks that a long cooldown stops further listings.

Use **Run Backup** on a folder containing one standalone design and one drawing. After both default formats succeed, check the dialog for **Backup complete**, **Fully backed up: 1** and **Non-design files skipped: 1**. Resume that run and check the same counts. A folder containing only drawings should show **No Fusion designs found**.

Run `checks['check_changed_only']()` with **02-2D Strategies** closed. The check exports that Autodesk sample to a temporary directory, repeats the scan without opening any documents, removes the test STEP and confirms that only STEP is written on the next pass. Resume must reuse both formats without another open. The check keeps a disposable unsaved sketch active between passes, verifies its circle survives and closes it on exit.

To test all 15 choices together, open a saved, standalone, single-part design without unsaved edits. Run `checks['check_all_formats'](adsk.core.Application.get().activeDocument.dataFile)`. This requests five real Autodesk conversions, checks both JSON reports and removes the temporary exports when finished.

Close **02-2D Strategies** before this optional online test to exercise opening the Autodesk sample. The test scans the sample folder, exports with the sample closed and open, and checks that a separate unsaved sketch survives. It also checks that a paused cloud conversion allows the F3D to finish.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['run']('cloud')
```

The sample check removes one STEP file from a temporary run before writing a results report. Resume must restore it, preserve the F3D and other STEP file, and open no documents on a second pass. After two interrupted openings, Resume must defer the missing STEP for one pass, then restore it on the next attempt. Two more attempts must report a same-size edit as a conflict and leave the edited file untouched.

To test linked backups, open a saved assembly without unsaved edits and run this in the Python console. The test requests a real cloud export, verifies its filename and links and checks that resume preserves a changed F3Z while restoring a missing STEP file. It leaves the assembly open.

For nested delivery, use `check_linked_design(dataFile, require_slash=True)` with a name like `frame/left`. The check rejects a sample without a slash before it requests an export.

```python
import runpy; runpy.run_path('/path/to/tests/UltimateBackupForFusionCheck/UltimateBackupForFusionCheck.py')['check_linked_design'](adsk.core.Application.get().activeDocument.dataFile)
```

## checking non-model files

With only a clean blank tab open, pass `check_non_models(files, destination)` six saved DataFiles in the active hub and a fresh empty local directory. Use an uploaded PDF, a library, a drawing with its source available, a schematic, a board and their parent electronics project. This requests cloud archives. The check runs a full backup, Resume and a changed-only pass. Expect five direct outputs for six files, including two named members in the project F3Z. Use the [restore checks](backup-guide.md#non-model-files) in separate empty folders.

From a single clean blank tab, run `checks['check_library_safety'](library)` with a saved library DataFile. The check protects a previously opened library, cancels a staged export, checks the checkpoint before publication and confirms the temporary unsaved sketch survives. It closes its test tabs on exit.

## importing a catch-up index

Backups with an inventory and progress log work automatically. The optional [import script](../scripts/import_baseline.py) handles a separately verified catch-up snapshot with `Backup index.csv`, `backup.json`, `SHA256SUMS` and its original Fusion inventory. It requires an independently recorded SHA-256 digest of the manifest. Use Python 3.14 or later for embedded designs with Zstandard compression.

```sh
python3.14 -B scripts/import_baseline.py "/path/to/backups/Catch-up" "/path/to/inventory.jsonl" "$MANIFEST_SHA256"
```

The script checks the identities, counts, archive members and output bytes before publishing `backup_baseline.json` beside the catch-up folder. It refuses to replace an existing baseline. Keep the baseline with its source folders. Every changed-only lookup rechecks the requested files on disk.

## key files

Paths in this table are relative to the [install folder](../UltimateBackupForFusion/).

| path | purpose |
|---|---|
| `UltimateBackupForFusion.py` | start and stop the add-in |
| `config.json` | toolbar panel for the button |
| `*.unpinned` | present while the button is unpinned, written at shutdown and ignored by Git |
| `commands/backupCommand/entry.py` | Fusion dialog, cloud inventory and document lifecycle |
| `backup.py` | scope validation, outcome totals and JSON reports |
| `recovery.py` | progress checkpoints, inventory validation and file checks before resuming |
| `history.py` | earlier inventories and per-format checks for changed-only runs |
| `baseline.py` | read and verify copies recorded in an imported baseline |
| `backup_index.py` | direct recovery paths, dependencies and format counts |
| `backup_paths.py` | local file naming and export checks |
| `export_formats.py` | ordered choices, defaults, cloud labels and filename suffixes |
| `export_checks.py` | STEP protocols, file signatures and package integrity |
| `cloud_export.py` | saved design identifiers and download handling for online conversions |
| `commands/backupCommand/non_models.py` | uploaded originals and native drawing and electronics exports |
| `native_archive.py` | drawing and electronics relationships, PDF structure and library contents |
| `assembly_archive.py` | F3Z manifests, versioned links and nested file integrity |
| `events.py` | Fusion callback registration, cleanup and diagnostics |
