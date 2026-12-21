#!/usr/bin/env python3
# ---
# name: require-read-before-edit
# description: enforces read-before-edit contract from search-before-code.md
# event: before-file-write
# can_deny: true
# ---
"""
Logic for the require-read-before-edit PreToolUse hook.

Enforces .claude/rules/search-before-code.md:
  - existing file: must have been Read in this session before Edit
  - new file:      a Grep / Glob / Read must appear in the recent transcript

Targets the claude 4.x failure modes from laurenzo's 2026 tool-call
analysis (reads-per-edit collapsed 6.6 -> 2.0; 33.7% of edits had zero
prior read of the target file).

Reads the hook input JSON on stdin. Emits a deny-decision JSON on
stdout when the rule is broken. Silent exit 0 = allow.
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time

WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def emit_deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, separators=(",", ":")))
    sys.exit(0)


def norm(p: str) -> str:
    # normalize across shell / serialization layers:
    #   c:\Projects\...   -> c:/projects/...
    #   /c/Projects/...   -> /c/projects/...
    p = p.replace("\\", "/").lower()
    while "//" in p:
        p = p.replace("//", "/")
    return p


def scan_transcript(transcript_path: str) -> tuple[set[str], bool]:
    """Collect paths the agent demonstrably knows, plus whether any
    Grep/Glob/Read happened at all (for the new-file branch).

    Known = Read of the path, or a *successfully completed* write-tool
    call on it. A successful prior Edit/Write proves the agent had the
    file's content (the runtime enforces freshness per write); denied or
    failed attempts carry is_error on their tool_result and don't count.
    The whole transcript is scanned — a fixed tail window silently
    shrinks as the session grows and starts denying files the agent has
    worked with all along.
    """
    known: set[str] = set()
    has_any_search = False
    write_call_path: dict[str, str] = {}  # tool_use id -> normalized path
    read_call_path: dict[str, str] = {}
    search_ids: set[str] = set()
    failed_ids: set[str] = set()

    with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"tool_use"' not in line and '"tool_result"' not in line:
                continue
            try:
                entry = json.loads(line)
            except Exception:
                continue
            content = (entry.get("message") or {}).get("content") or []
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_result":
                    if block.get("is_error"):
                        failed_ids.add(block.get("tool_use_id") or "")
                    continue
                if btype != "tool_use":
                    continue
                name = block.get("name", "")
                if name in ("Grep", "Glob", "Read"):
                    search_ids.add(block.get("id") or "")
                rp = (block.get("input") or {}).get("file_path") or ""
                if not rp:
                    continue
                if name == "Read":
                    read_call_path[block.get("id") or ""] = norm(rp)
                elif name in WRITE_TOOLS:
                    write_call_path[block.get("id") or ""] = norm(rp)

    for use_id, path in {**write_call_path, **read_call_path}.items():
        if use_id and use_id not in failed_ids:
            known.add(path)
    has_any_search = any(use_id and use_id not in failed_ids for use_id in search_ids)
    return known, has_any_search


def session_transcripts(transcript_path: str) -> list[str]:
    """All transcript files for this session: the one we were handed, the main
    session transcript, and every subagent transcript.

    A subagent's Read lands in its own transcript at
    ``.../<sessionId>/subagents/agent-<id>.jsonl`` — NOT the main
    ``.../<sessionId>.jsonl`` the hook is usually handed. Scanning only the
    passed transcript denies every subagent edit. So union the whole session:
      - main session:  <sid>.jsonl        + <sid>/subagents/agent-*.jsonl
      - a subagent:    agent-*.jsonl siblings + the main <sid>.jsonl above it
    """
    paths = {transcript_path}
    d = os.path.dirname(transcript_path)

    # main-session transcript: ".../<sid>.jsonl" -> subagents at ".../<sid>/subagents/"
    if transcript_path.endswith(".jsonl"):
        sub = os.path.join(transcript_path[: -len(".jsonl")], "subagents")
        if os.path.isdir(sub):
            paths.update(glob.glob(os.path.join(sub, "agent-*.jsonl")))

    # subagent transcript: ".../<sid>/subagents/agent-*.jsonl"
    if os.path.basename(d) == "subagents":
        paths.update(glob.glob(os.path.join(d, "agent-*.jsonl")))
        main_tp = os.path.dirname(d) + ".jsonl"  # ".../<sid>" -> ".../<sid>.jsonl"
        paths.add(main_tp)

    return [p for p in paths if os.path.isfile(p)]


def scan_all(transcript_path: str) -> tuple[set[str], bool]:
    """scan_transcript across the whole session, unioning results."""
    known: set[str] = set()
    has_any_search = False
    for tp in session_transcripts(transcript_path):
        try:
            k, s = scan_transcript(tp)
        except Exception:
            continue
        known |= k
        has_any_search = has_any_search or s
    return known, has_any_search


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        # malformed input: fail-open rather than block the agent on infra
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    if tool_name not in WRITE_TOOLS:
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") or ""
    transcript_path = data.get("transcript_path") or ""

    if not file_path:
        sys.exit(0)
    if not transcript_path or not os.path.isfile(transcript_path):
        print("require-read-before-edit: transcript not readable, allowing",
              file=sys.stderr)
        sys.exit(0)

    # a healthy runtime flushes transcript entries per message, so when this
    # hook fires the file was written seconds ago. after a compaction resume
    # (observed on claude code 2.1.207) flushing can freeze — the file stops
    # at the resume point and no Read of the current turn is visible, denying
    # every legitimate edit. a frozen transcript proves nothing about what the
    # agent read, so fail open on stale data instead of hard-denying.
    # subagent transcripts keep flushing during the freeze, so scan_all below
    # still catches reads when the main file is merely lagging.
    try:
        if time.time() - os.path.getmtime(transcript_path) > 300:
            print("require-read-before-edit: transcript stale (>5m since "
                  "last flush), cannot verify reads — allowing",
                  file=sys.stderr)
            sys.exit(0)
    except OSError:
        sys.exit(0)

    normalized_target = norm(file_path)

    try:
        known, has_any_search = scan_all(transcript_path)
    except Exception:
        sys.exit(0)

    # the runtime flushes transcript entries asynchronously — a Read from
    # seconds ago may not be on disk yet when this hook fires. one bounded
    # retry absorbs that race instead of denying a legitimate edit.
    if os.path.isfile(file_path) and normalized_target not in known:
        time.sleep(2)
        try:
            known, has_any_search = scan_all(transcript_path)
        except Exception:
            sys.exit(0)

    if os.path.isfile(file_path):
        if normalized_target in known:
            sys.exit(0)
        emit_deny(
            f"no Read of {file_path} in this session. "
            "rule: .claude/rules/search-before-code.md — Edit on an existing "
            "file requires a prior Read. Read the file first; if the existing "
            "implementation already covers the concept, extend it rather than "
            "rewriting."
        )
    else:
        if has_any_search:
            sys.exit(0)
        emit_deny(
            f"about to create {file_path} but no Grep/Glob/Read in the last "
            "~50 tool calls. rule: .claude/rules/search-before-code.md — "
            "before writing new code, search for existing implementations. "
            "Grep for the concept, Glob for similar filenames, or Read a "
            "neighbour to match its shape. if a pattern already exists, "
            "extend it; if not, state why it doesn't fit in the commit body."
        )


if __name__ == "__main__":
    main()
