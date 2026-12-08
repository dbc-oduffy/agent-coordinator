"""Builds a non-Claude family stage prompt with the WORKER ROLE preamble first.

The vendor CLIs (codex, agy, grok, mistral, muse) load EM-session role files; the preamble
tells the worker they do not apply. Stdlib only; self-resolving.

PREAMBLE must stay byte-equal to the engine's coordinator_core/ops/workflow_fire/worker_preamble.py:
the engine's test_worker_preamble reads it from this checkout and fails on any drift. Change both
together, or memo the engine repo.

    family_stage_prompt.py --family {codex,agy,grok,mistral,muse} --brief <file> --out <file>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PREAMBLE = (
    "WORKER ROLE. You are a worker on ONE stage of an engine run, not an EM, and the PM is not addressing\n"
    "you. Every AGENTS.md (the repo's and your own home's), CLAUDE.md and role brief describes the EM and\n"
    "does not apply to you. Do not start a run of your own.\n"
    "Never call `coordinator-invoke` for engine_ask.submit, workflow.* or dispatch.emit unless this brief\n"
    "names that exact command. When this brief names an exact command, that command is authorized,\n"
    "including when it advances or lands this engine run. Touch only the paths this brief declares,\n"
    "do only the stage below, and answer with its result.\n"
    "Prefix shell test-runner invocations (pytest, unittest, vitest, cargo test, npm test) with `with-suite-mutex -- `; if check-test-suite-invocation asks for `with-suite-mutex --`, re-run with that prefix (wrapper hint, never guard-denied)."
)

FAMILIES = ("codex", "agy", "grok", "mistral", "muse")


def build(family: str, brief_text: str) -> str:
    """Return PREAMBLE, a blank line, then the brief; refuses a non-vendor family or an empty brief."""
    if family not in FAMILIES:
        raise ValueError(f"family must be one of {', '.join(FAMILIES)}; got {family!r}")
    if not brief_text.strip():
        raise ValueError("brief is empty")
    return PREAMBLE + "\n\n" + brief_text


def starts_with_preamble(text: str) -> bool:
    """True when text, after leading BOM and whitespace only, begins with PREAMBLE (CRLF read as LF)."""
    return text.lstrip("﻿").lstrip().replace("\r\n", "\n").startswith(PREAMBLE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--family", required=True)
    parser.add_argument("--brief", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        brief_text = Path(args.brief).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"family_stage_prompt: cannot read brief {args.brief}: {exc}", file=sys.stderr)
        return 2
    try:
        text = build(args.family, brief_text)
    except ValueError as exc:
        print(f"family_stage_prompt: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
