# ── setup ──────────────────────────────────────────────────────
# install-hooks installs commit-time gates without replacing unknown hooks.
# pre-push is staged separately and activates only after the baseline passes.
# prepush-ready checks the working tree, then runs pre-push as the installed
# hook would against HEAD, so a gate that would block every push is caught here.

.PHONY: install-hooks enable-push-gate preflight prepush-ready test install-gitleaks install-osv-scanner install-semgrep install-trivy

install-hooks:
	@for h in pre-commit commit-msg; do \
		bash scripts/install-hook.sh "$$h" || exit 1; \
	done
	@bash scripts/remove-prior-pre-push.sh

prepush-ready: preflight
	bash scripts/pre-push --working-tree
	bash scripts/pre-push </dev/null

enable-push-gate: prepush-ready
	bash scripts/install-hook.sh pre-push

# ── checks ─────────────────────────────────────────────────────
# audit scripts are discovered by glob: a new scripts/audit/check-*.sh
# needs no registration here.

preflight:
	@fail=0; \
	for s in scripts/audit/check-*.sh; do \
		echo "── $$s"; \
		bash "$$s" || fail=1; \
	done; \
	exit $$fail

# ── tests ──────────────────────────────────────────────────────
# discovered by glob: tests/test-*.sh needs no registration here. the
# tests directory is kit-internal (copier never installs it), so in a
# target with no tests/ this reports nothing found and exits 0

test:
	@found=0; fail=0; \
	for t in tests/test-*.sh; do \
		[ -f "$$t" ] || continue; \
		found=1; echo "── $$t"; \
		bash "$$t" || fail=1; \
	done; \
	[ "$$found" -eq 1 ] || echo "no tests/test-*.sh found (ok)"; \
	exit $$fail

# ── scanner installers ─────────────────────────────────────────

install-gitleaks:
	bash scripts/install-gitleaks.sh

install-osv-scanner:
	bash scripts/install-osv-scanner.sh

install-semgrep:
	bash scripts/install-semgrep.sh

install-trivy:
	bash scripts/install-trivy.sh
