#!/usr/bin/env python3
# ---
# name: post-edit-simplify-nudge
# description: suggests running /simplify after large edits (>50 lines)
# event: after-file-write
# can_deny: false
# ---
"""
PostToolUse hook for Edit / Write / MultiEdit / NotebookEdit.

After a substantial diff (>50 lines of new/changed content), nudges
claude to run the shipped /simplify skill which reviews the change for
reuse, quality, and efficiency. aligned with the claude 4.x "simplicity
bias" countermeasure — 4.x tends to pick a simple-custom implementation
over integrating an existing library; /simplify is the post-hoc check.

Input on stdin (PostToolUse schema):
  {
    "tool_name": "...",
    "tool_input": {...},
    "tool_response": {...}
  }

Output (when threshold hit):
  {
    "hookSpecificOutput": {
      "hookEventName": "PostToolUse",
      "additionalContext": "..."
    }
  }

Silent exit 0 otherwise. Nudge, never a block.
"""
from __future__ import annotations

import json
import sys

# threshold picked at 50 lines: typo fixes and one-line tweaks stay quiet,
# anything that's actually new code or a meaningful refactor triggers.
DIFF_THRESHOLD = 50


def count_new_lines(tool_name: str, tool_input: dict) -> int:
    """Approximate the number of new/changed lines this tool call emitted."""
    if tool_name == "Write":
        return (tool_input.get("content") or "").count("\n") + 1
    if tool_name == "Edit":
        new_s = tool_input.get("new_string") or ""
        return new_s.count("\n") + 1 if new_s else 0
    if tool_name == "MultiEdit":
        edits = tool_input.get("edits") or []
        total = 0
        for e in edits:
            if isinstance(e, dict):
                ns = e.get("new_string") or ""
                total += ns.count("\n") + (1 if ns else 0)
        return total
    if tool_name == "NotebookEdit":
        return (tool_input.get("new_source") or "").count("\n") + 1
    return 0


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    lines = count_new_lines(tool_name, tool_input)
    if lines < DIFF_THRESHOLD:
        sys.exit(0)

    context = (
        f"large diff just written ({lines} lines via {tool_name}). before "
        "claiming done, consider invoking the /simplify skill — it reviews "
        "the change for reuse of existing utilities, dead code, premature "
        "abstractions, and duplicated patterns. aligned with the claude "
        "4.x simplicity-bias counterpressure in .claude/rules/search-"
        "before-code.md."
    )

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": context,
        }
    }, separators=(",", ":")))


if __name__ == "__main__":
    main()
