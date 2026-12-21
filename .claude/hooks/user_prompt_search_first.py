#!/usr/bin/env python3
# ---
# name: user-prompt-search-first
# description: injects a search-first reminder when the user submits a coding prompt
# event: before-prompt
# can_deny: false
# ---
"""
UserPromptSubmit hook: injects a search-first reminder when the user's
prompt contains a coding verb.

Context: claude 4.x uses tools less often than 4.6 by default (anthropic
docs, 2026). on a coding prompt, pushing the agent to Grep / Read the
repo before writing is the highest-leverage nudge because the failure
mode is first-principles implementation.

Input on stdin (UserPromptSubmit schema):
  { "prompt": "...", "session_id": "...", ... }

Output (when matching):
  {
    "hookSpecificOutput": {
      "hookEventName": "UserPromptSubmit",
      "additionalContext": "..."
    }
  }

Silent exit 0 on non-coding prompts (or parse failures) — this is a
nudge, never a block.
"""
from __future__ import annotations

import json
import re
import sys

# rough set of "you are about to write code" verbs. case-insensitive.
CODING_VERBS = re.compile(
    r"\b(implement|add|build|write|create|fix|refactor|migrate|port|"
    r"extract|introduce|rewrite|design)\b",
    re.IGNORECASE,
)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    prompt = data.get("prompt") or ""
    if not prompt or not CODING_VERBS.search(prompt):
        sys.exit(0)

    # low-entropy reminder: keep short and stable so the prompt-prefix
    # cache isn't re-invalidated across similar prompts.
    context = (
        "coding-prompt detected. before writing new code: "
        "(1) Grep the repo for existing implementations of the concept. "
        "(2) if something close exists, extend it; if not, say why it "
        "doesn't fit. "
        "(3) the pretooluse hook will deny Edit/Write without a prior "
        "Read (existing file) or Grep/Glob/Read (new file). "
        "see .claude/rules/search-before-code.md."
    )

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }, separators=(",", ":")))


if __name__ == "__main__":
    main()
