# keep Run Backup unpinned

Someone who unpins **Run Backup** in the shared toolbar panel finds it pinned again after a restart, because the add-in pins it at every start. Fusion stores only which buttons are pinned, so the add-in has to note an unpinned one itself.

1. Extend the ribbon check in Fusion. Unpin the button beside another pinned one, restart the add-in and expect it unpinned. Pin it, restart and expect it pinned. The check fails first.
2. At shutdown, leave an empty `<command id>.unpinned` file in the install folder if the button is unpinned, and remove the file if it's pinned. At startup, pin the button unless the file is there. A folder that can't be written must not keep the add-in from stopping.
3. Update the README, lifecycle notes, development guide and changelog. Run the offline suite, the repository audits and the ribbon check in Fusion.
4. Review the change with Codex and fix what it finds.
5. Release it as 1.3.1, following [the steps for 1.2.1](2026-12-23_release-1.2.1.md).
