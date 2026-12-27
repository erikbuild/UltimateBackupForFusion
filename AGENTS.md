# Ultimate Backup for Fusion

Ultimate Backup for Fusion runs inside Autodesk Fusion on macOS and Windows. It exports
designs in 15 selectable formats and optionally backs up uploads, drawings,
electronics projects and libraries. It writes JSON reports before and after export.

## apps

| path | app | stack | role |
|---|---|---|---|
| `UltimateBackupForFusion/` | Ultimate Backup for Fusion | Python, Fusion API | registers the backup command through `UltimateBackupForFusion.py` |

Fusion loads `UltimateBackupForFusion.manifest` from the add-in folder and supplies
the `adsk` modules. Use the installation and usage steps in [README.md](README.md)
to test the command in Fusion. The root [CLAUDE.md](CLAUDE.md) describes the add-in
lifecycle and event handler conventions.

Erik authorizes Codex to commit, merge, and push in this repository.

---

## how the agent config is wired

claude code is the single reader. `.claude/` holds the rules, skills, hook implementations
and commands; this file holds the project knowledge the config points back to.

| path | contents |
|---|---|
| `.claude/rules/*.md` | the rules below. path-scoped rules carry a `paths:` frontmatter |
| `.claude/skills/*/SKILL.md` | task-triggered playbooks |
| `.claude/hooks/*.py`, `*.sh` | the hook implementations that actually enforce things |
| `.claude/agents/*.md` | subagents dispatched for a scoped job, with their own tool list |
| `.claude/CLAUDE.md` | shim that imports this file |
| `.claude/commands/*.md` | slash commands |
| `.claude/settings.json` | hook registration + the permission allow/deny lists |
| `.erikbuild/required-gitignore.txt` | entries the repo's `.gitignore` must carry; read by `check-gitignore-coverage.sh` |
| `.erikbuild/scanner-pins.txt` | each scanner pin's version, release date and last review date; read by `check-scanner-pin-age.sh` |
| `.copier-answers.yml` | the installed kit version and install answers, written by copier - never edit by hand, commit it |

### rules (`.claude/rules/*.md`)

always active:

| file | covers |
|---|---|
| `engineering-standards.md` | research before writing, root-cause over patch, present candidates before picking, verify means the logical pass then the mechanical one |
| `search-before-code.md` | grep-before-edit contract, match existing patterns, blame-shift phrases the stop hook blocks. enforced by hooks, not advisory |
| `adversarial-review.md` | every non-trivial change is reviewed by an unbiased reviewer that did not write it, across six dimensions (security, design, usability, logic/flow, best practice + standards, sanity check). every claim carries a proof and a test, never a note |
| `feature-reach.md` | a feature is a capability on a concept, not a widget on one screen. inventory every surface that concept already appears on and decide each one, plus the obligations a capability owes unasked (permissions on every path, audit, erasure, search, export, realtime, i18n) |
| `git-discipline.md` | commit prefixes, body quality, commit-often, squash-before-push, hard rules (no force push, no `--no-verify`) |
| `writing-style.md` | prose rules for docs, comments, commit messages, readmes. lowercase, no em dashes, tables over paragraphs |
| `testing.md` | what must be tested, forbidden test shapes, "a green run is not done" |
| `security.md` | files the agent must never write, secret patterns the pre-commit hook blocks, docker security checklist, auth default-deny, TLS/headers/cookies |

path-scoped (load when the matching files are touched). these install per the stacks
answer at kit install time - one missing from `.claude/rules/` was deliberately not
installed:

| file | scope | covers |
|---|---|---|
| `security-supply-chain.md` | dep manifests, lockfiles, Dockerfiles | lockfile-first flow, version and digest pinning, OIDC over long-lived tokens |
| `ui-integration.md` | ui files (tsx/jsx/svelte/css/scss/html) | a change must read and integrate with the existing app: primitives, tokens, states, i18n, theme, density, and verified in a real browser |
| `frontend-structure.md` | components | folder-per-component layout, styles as native css, ssr constraints |
| `frontend-logging.md` | ts/svelte | the logger over `console`, cost discipline, what never to log, runtime level |
| `react.md` | react | re-render hygiene, effects, native platform over react complexity, accessibility |
| `react-data.md` | react | server vs client state, one flight per piece of data, stores, prop drilling |
| `svelte-5.md` | svelte | runes mode only, state management, reactivity patterns, props and composition |
| `svelte-data.md` | svelte | service → store → component layering, one flight per piece of data, effects are not a data layer |
| `svelte-testing.md` | svelte | every component gets tests, store tests are first-class, derived traps, memory leaks, performance budgets |
| `typescript.md` | ts | non-negotiable compiler options, banned types, the gates |
| `go-standards.md` | go | errors, context, logging, concurrency, interface design, chi, pgx |

### skills (`.claude/skills/*/SKILL.md`)

| skill | activates when |
|---|---|
| `adr-discipline` | a hard-to-reverse decision needs recording as a numbered ADR under `docs/decisions/` |
| `changelog-discipline` | editing `docs/CHANGELOG.md` / `docs/migrations/**`, or shipping a change a user or operator would notice |
| `config-and-env` | adding or changing env vars, `.env.example`, config loading |
| `docker-services` | editing `docker-compose*.yml` / `Dockerfile` / `docker/**` / kustomize / helm |
| `observability` | logging, `/health` and `/ready`, trace-id propagation, graceful shutdown, error envelope |
| `prometheus-instrumentation` | adding or modifying metrics, histograms, counters, gauges, cardinality |
| `scaffold-agents-md` | scaffolding this file in a fresh repo |
| `scaffold-readme` | scaffolding `README.md` |

### agents (`.claude/agents/*.md`)

| agent | does |
|---|---|
| `codex-reviewer` | the house judge for `adversarial-review.md`. forwards the change to the codex cli and returns its findings verbatim. if codex is not installed (wrapper exits 3) it reviews the change itself and opens with a banner saying the reviewer shares the author's blind spots. reviews, never fixes |

### commands (`.claude/commands/*.md`)

| command | does |
|---|---|
| `/audit` | repo-wide security audit: tracked content, gitignore coverage, secrets, docker baseline |
| `/preflight` | pre-commit safety check over the working tree |
| `/test` | run the suite, then verify the results independently |
| `/bootstrap-project` | interview that populates this file and scaffolds README |
| `/review` | adversarial review of the current change by the codex reviewer, across the six dimensions |

### hooks (`.claude/hooks/`)

these enforce; the rules describe. a denied tool call is the hook, not a suggestion.

| hook | fires on | does |
|---|---|---|
| `require_read_before_edit.py` | before edit/write | denies an edit to a file not read this session, and a new file with no prior search |
| `block-sensitive-writes.sh` | before edit/write | denies writes to `.env`, keys, credentials, dumps, git hooks |
| `block-dangerous-bash.sh` | before bash | denies `--no-verify`, force push, destructive resets and rm shapes |
| `user_prompt_search_first.py` | prompt submit | injects the grep-before-code reminder on coding prompts |
| `post_edit_commit_nudge.py` | after edit | warns as uncommitted files and time since last commit accumulate |
| `post_edit_simplify_nudge.py` | after edit | suggests the simplify pass on a large diff |
| `post_edit_docker_checklist.py` | after edit | reminds of the required service-block keys when compose or Dockerfiles change |
| `stop_audit_blame_shift.py` | stop | blocks stopping on "pre-existing issue", "should i continue", "good stopping point" |
| `post-bash-reminder.sh` | after bash | reminds to preflight on `git add` and to test before pushing on `git commit` |
| `audit-config-change.sh` | config change | appends a jsonl line to `.claude/config-audit.log` when claude code config changes mid-session |

### scripts (`scripts/`)

| script | does |
|---|---|
| `pre-commit`, `commit-msg`, `pre-push` | git hooks. `make install-hooks` installs commit-time gates; `make enable-push-gate` adds pre-push after the baseline passes |
| `audit/check-tracked-sensitive.sh` | fails on a tracked file that should never be in git |
| `audit/check-gitignore-coverage.sh` | fails when `.gitignore` is missing a required entry |
| `audit/check-secret-history.sh` | scans every commit for the patterns in `lib/secret-patterns.txt`; exits 2 when git cannot read all of history |
| `audit/check-env-example.sh` | fails when a var read by the code is missing from `.env.example` |
| `audit/check-docker-baseline.sh` | fails on a compose service missing the required security keys |
| `audit/check-scanner-pin-age.sh` | warns when a scanner pin was last reviewed over 180 days ago; fails on a missing or malformed `.erikbuild/scanner-pins.txt` |
| `codex-review.sh` | runs the adversarial review through the codex cli. resolves the strongest listed model at run time, applies `high` effort, feeds the brief from `adversarial-review.md`. `CODEX_REVIEW_MODEL` / `CODEX_REVIEW_EFFORT` override |
| `check-container-nonroot.sh` | fails on an image whose entrypoint runs as root |
| `check-image-pins.sh` | fails on a floating image tag |
| `check-npm-pins.sh` | exact-version pinning and lockfile integrity (ships with js stacks) |
| `install-{gitleaks,osv-scanner,trivy}.sh` | fetch and verify pinned scanner artifacts before installation |
| `install-semgrep.sh` | pulls and verifies the digest-pinned Semgrep container |
| `security-exemptions.json` | the paths where an otherwise-blocked file type is allowed (ORM migration dirs) |
| `lib/secret-patterns.txt` | the secret patterns, one regex per line, read by pre-commit, pre-push, the history scan and the env checker. no pattern may match its own list |
| `lib/project_files.py` | lists the project's own files: the regular files git tracks, plus the untracked ones it does not ignore. the env, image-pin and docker checkers audit that list, so gitignored content (upstream clones, caches) never fails them. exits 2 when the list cannot be vouched for, and a checker that gets 2 fails |

the audit scripts are discovered by glob (`scripts/audit/check-*.sh`), so a new one needs no
registration. run them with `make preflight`; wire the same glob into the CI security job.

---

## shared memory

the durable record of decisions that a future reader cannot reconstruct from the code. one
dated line each, newest first, per area.

apply the two-search test: **if a future reader could find it with two greps, leave it out.**
installed a dep, added a log line, fixed a typo - the diff shows those. what belongs here is
the decision, the constraint that forced it, the alternative rejected, and the measurement
nobody will repeat.

```
- 2026-05-02 - chose symspell-rs over fst because we need edit-distance suggestions. fst is
  faster but only does exact lookups. owner's call.
```

changelogs are owned per app (`apps/*/docs/CHANGELOG.md`); this section is for cross-app
decisions.

<!-- add entries below -->

- 2026-12-27 - Fusion 2707.1.38 on macOS stores only which buttons are pinned
  in each panel, so at startup an unpinned button looks like a new one. Leave
  a note at shutdown instead, where `isPromoted` still read right while Fusion
  quit. In a panel whose buttons have icons, Fusion also keeps at least one of
  them pinned. After the last one was unpinned, it pinned the first button on
  the next event. Run Backup is alone in its own group, so it can only be
  unpinned in a shared panel.

- 2026-12-23 - On macOS, Fusion 2707.1.38 logged 16 HTTP 429 responses
  to folder content reads across two hub scans. Python reported ten
  `InternalValidationError : status.isOk() && files` failures and six
  ending in `&& folders`. A successful subfolder read one second later
  still left 83 files out. Retry each collection before walking its entries.

- 2026-12-23 - Fusion 2707.1.38 on macOS stalled in waitForOpenToComplete
  when opening a drawing invisibly. Closing the last library tab cancelled
  a visible progress dialog. Opening non-model tabs visibly and suspending
  progress during synchronous tab changes let six sample files finish.
  For the restored drawing, opening the restored model first yielded four
  views. At 150 dpi the only changed pixels were the project name.

- 2026-12-22 - Fusion 2707.1.38 on macOS marked an F3Z job complete
  without delivering a file for a name containing a slash. Creating the
  parent in private staging before the request yielded a nested archive
  in 18 seconds. The selected version and all three saved links matched.

- 2026-12-21 - Three Fusion 2707.1.38 assembly packages contained five
  references marked `zip` with matching `.zip.f3d` download names. Each
  had both design markers at the ZIP root. All 20 saved links matched the
  live documents. Require that exact label and suffix pair for this variant.

- 2026-12-21 - In Fusion 2707.1.38 on macOS, the last of 43 opens overlapped
  a disposal worker after closing a linked design. That worker aborted in
  DocumentCloseContext::dispose while the main thread exported STEP. The
  first 22 opens with a cancellable pause showed no overlap. Fusion gives
  no guarantee that a background worker has finished when close returns.

- 2026-12-21 - Fusion 2707.1.38 on macOS listed both an AddIns symlink and
  its resolved path after restart. Hiding the duplicate lasted one session.
  Moving the symlink out of AddIns and keeping the direct checkout registration
  left one running command. Use one installation route per checkout.

- 2026-12-21 - In Fusion 2707.1.23 on macOS, the Python STEP exporter inherited
  the last protocol chosen by the desktop translator. The same solid produced
  AP242 after `NuClientCommands.ExportCmd` with `/UseAP242` and AP214 without
  the flag. Use the desktop command for both and verify FILE_SCHEMA. The Python
  SAT exporter returned false on a box. The desktop command wrote ACIS data.

- 2026-12-21 - Restoring three F3Z assemblies into empty cloud folders reproduced
  all 23 links. One configuration resolved through Fusion's system project.
  Its occurrence's `configuredDataFile` pointed to the restored design. Keep the
  configured design in the package even when it has no incoming XREF.

- 2026-12-21 - Fusion 2707.1.23 on macOS returned success for a linked archive
  request through ExportManager but produced a standalone F3D. The undocumented
  `data.fileExport f3z` command returned in under three seconds and delivered the
  three archives in 32 to 49 seconds. Verify the saved root and versioned links.

- 2026-12-21 - Fusion 2707.1.23 on macOS delivered a custom event even when
  `fireCustomEvent` returned false. The callback consumes the pending selection.
  Clearing it on that return value dropped the entire backup.
