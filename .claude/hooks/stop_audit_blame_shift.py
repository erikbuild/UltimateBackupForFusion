#!/usr/bin/env python3
# ---
# name: stop-audit-blame-shift
# description: detects premature-stop and blame-shift phrases, forces agent to continue
# event: on-stop
# can_deny: true
# ---
"""
Stop hook: detects claude 4.x blame-shift / premature-stop phrases.

Reproduces laurenzo's 2026 monitor (173 hits in 17 days during a degraded
release window). When the final assistant turn contains one of the
documented phrases, returns a block decision that forces claude to keep
working instead of stopping.

Input on stdin (Stop hook schema):
  {
    "transcript_path": "...",
    "stop_hook_active": bool,   # true when we already blocked once this
                                 # turn; exit silently to avoid infinite loop
    ...
  }

Output on stdout (when blocking):
  {"decision": "block", "reason": "..."}

Silent exit 0 = let claude stop.
"""
from __future__ import annotations

import json
import re
import sys

# laurenzo's phrase set plus light variations. matched case-insensitive.
PATTERNS = [
    r"pre-existing issue",
    r"pre-existing bug",
    r"not caused by my changes",
    r"not related to my changes",
    r"not caused by (my|the) change",
    r"unrelated to (my|the) change",
    r"should i continue",
    r"would you like me to continue",
    r"good stopping point",
    r"natural stopping point",
    r"good place to stop",
    r"i'?ll stop here",
    r"let me know if you'?d? like",
    r"let me know if you want",
    r"feel free to (let me know|ask|reach out)",
]
COMPILED = [re.compile(p, re.IGNORECASE) for p in PATTERNS]


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    # don't loop: if we already blocked once this turn, let the stop proceed
    if data.get("stop_hook_active"):
        sys.exit(0)

    transcript_path = data.get("transcript_path") or ""
    if not transcript_path:
        sys.exit(0)

    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
            # look at the last few lines to catch the final assistant turn.
            # the transcript is one jsonl entry per message; 5 lines is
            # enough context to capture a text-emitting turn plus neighbours.
            tail = f.readlines()[-5:]
    except Exception:
        sys.exit(0)

    # extract assistant text from these lines. structure per entry:
    #   entry.message.content = [ {type: "text", text: "..."} , ... ]
    texts: list[str] = []
    for line in tail:
        try:
            entry = json.loads(line)
        except Exception:
            continue
        if entry.get("type") != "assistant":
            continue
        msg = entry.get("message") or {}
        content = msg.get("content") or []
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                t = block.get("text") or ""
                if t:
                    texts.append(t)

    haystack = "\n".join(texts)
    if not haystack:
        sys.exit(0)

    for pat in COMPILED:
        m = pat.search(haystack)
        if m:
            reason = (
                f"stop blocked: detected phrase /{pat.pattern}/ "
                f"matching \"{m.group(0)}\". documented claude 4.x "
                "premature-stop / blame-shift pattern (laurenzo 2026). "
                "complete the task, or name the specific external thing "
                "blocking you (which service is down, which credential is "
                "wrong, which decision needs the user). see "
                ".claude/rules/search-before-code.md "
                "\"blame-shift is not a stop condition\"."
            )
            print(json.dumps({"decision": "block", "reason": reason},
                             separators=(",", ":")))
            sys.exit(0)


if __name__ == "__main__":
    main()
