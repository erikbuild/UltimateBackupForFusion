# Adopt the base template

1. Render `~/Code/base` at v1.4.9 with Copier's empty stack selection. The add-in runs in Fusion's Python runtime. Record the upstream Git URL in the Copier answers so other checkouts can update.
2. Add the rendered files on a WIP branch, fill in the project section of `AGENTS.md`, and preserve the add-in and its development guide. Keep machine-specific Claude settings on disk and exclude them from Git.
3. Install the commit-time hooks and verify the staged template, audits and working-tree push checks. Exercise the available tests and record any limits.
4. Commit the adoption and run `make enable-push-gate` to check the committed revision and install the pre-push hook. Merge into `main`, push, and verify the remote revision.
