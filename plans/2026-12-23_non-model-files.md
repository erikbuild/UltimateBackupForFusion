# Non-model files implementation plan

Follow [the design](../docs/superpowers/specs/2026-12-23-non-model-files-design.md) using Fusion Python and standard library modules. Run each focused unittest against the missing behavior first, then implement it and repeat. No test doubles or real hub identifiers in the repository.

## Inventory and recovery

- [x] Exercise opt-in routing, mixed and non-model-only selections, same-name files, extension preservation, and invalid progress rows. Add selection and output rules in export_formats.py.
- [x] Check recovery.py, history.py and backup_index.py with real files, including interrupted exports, corrupt copies and missing embedded members. Resolve project children by version in either order.
- [x] Check skipped versus requested coverage, partial drawing outcomes and cloud timeouts in backup.py.

## Native files and Fusion

- [x] Test archive type, path, version, metadata, embedded content, exact relationship and CRC checks in isolation. Keep the assembly rules intact.
- [x] Integrate the dialog and inventory in commands/backupCommand/entry.py. Exercise real direct downloads, drawing PDF and F3Z, electronics F3Z and local library FLBR. Check modified and unrelated tabs, cancellation and checkpoint ordering.
- [x] Restore a drawing, electronics project, library and upload under Personal. Check the imported content and relationship targets against the originals. Record any host limitations.
- [x] Run changed-only and Resume, inspect the installed command and update the usage guide and changelog. Run make test and repository gates.

## Fusion verification and delivery

On Fusion 2707.1.38 for macOS, the six-file run wrote five files and verified two embedded members. Resume and changed-only reused all five outputs. Cancelling after staging a library left no published file. An open library and an unrelated unsaved sketch survived.

| restored copy | observed result |
|---|---|
| uploaded PDF | identical SHA-256 after download |
| drawing and model | one sheet with four views and one solid body. At 150 dpi only the project name in the title block changed. |
| electronics project | three parts, three elements and two signals. Both directions of the schematic and board links matched the archive. |
| library | three symbols, one package and one device set |

An invisible drawing stalled during export testing. Opening the restored drawing directly also stalled in the drawing engine. After restarting Fusion, opening the restored model first succeeded. Windows and a full hub run remain untested for these categories.

Merge and push after independent review and the final checks. Leave the 1.1.0 release intact.
