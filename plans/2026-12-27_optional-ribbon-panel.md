# optional ribbon panel

Let people move **Run Backup** into a toolbar panel on **Solid** that several add-ins can share. The option is off by default, so the button stays in **Ultimate Backup** on **Utilities**. The three settings and their values match Erik's other Fusion add-ins.

1. Add two failing checks. A unit test covers the shipped settings. A Fusion check starts a copy of the install folder as shipped, with a typing mistake in `config.json` and with the option on. Stopping must leave a shared panel in place while another button is in it.
2. Read `config.json` from the install folder when the add-in starts. Pick the panel there and clean the same one up on shutdown. Fall back to the group on Utilities when the file is missing or unreadable.
3. Update the README, lifecycle notes, development guide and changelog. Run the offline suite, the repository audits and the ribbon checks in Fusion.
4. Review the change with Codex and fix what it finds.
5. Release it as 1.3.0, following [the steps for 1.2.1](2026-12-23_release-1.2.1.md).
