# gitignore must not hide kit files

## what changed and why

`make preflight` now fails when a git ignore rule hides a kit-managed path
(`.claude/`, `.erikbuild/`, `scripts/`, `docs/`, `AGENTS.md`, `Makefile`,
`.copier-answers.yml`, `.editorconfig`, `.gitattributes`). copier update sees the
project through a git clone, so a kit file git cannot see is treated as user-deleted
and stripped from disk on the next update - the kit looks installed while its rules
and hooks are silently gone. the required gitignore list also gains the two `.claude`
entries that do belong in `.gitignore`.

## env / config

none.

## migration steps

per target repo, after updating the kit:

1. append to `.gitignore` (the coverage check names them if missing):
   - `.claude/settings.local.json`
   - `.claude/config-audit.log`
2. if `.gitignore` (or `.git/info/exclude`, or a global excludes file) has a rule
   matching a kit path - `.claude/` is the common one - remove or narrow it. the
   failing check prints the matching rule and its source file
3. if the payload was already stripped (`.claude/` exists but has no `CLAUDE.md`,
   `rules/`, `hooks/`), restore it with `uvx copier recopy`, then commit the
   restored files
4. `make preflight` must pass

## affected repos and files

every repo installed from this kit. files: `.gitignore`, and any kit files a
previous `copier update` stripped.

## rollback

pin the previous kit tag with `uvx copier update --vcs-ref <tag>`. not recommended -
the check only reports a state that is already breaking updates.
