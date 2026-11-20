"""When a goal is met: what it could become next (`cli.py extend`).

groundwork.py walks a person into a project BEFORE the first run. This is what
comes AFTER one:

  facts(root)                   -> what the graph does now, for P to read
  suggest(root, planner)        -> P's proposals for what could come next
  plan(root, chosen)            -> the GOAL.md this WOULD write. Pure.
  apply(root, chosen)           -> writes it, and says what it did.

Like groundwork, it proposes and never decides: GOAL.md stays H's prose
(SPEC-GROWTH-ENGINE.md §3.12). An extension is appended to the goal's own
sections, so the next run is measured against the whole goal -- the old
statements included. Nothing already in GOAL.md is rewritten or removed: a
promise is not withdrawn because a new one arrives.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

MUST_DO = "## What it must do"
ALWAYS = "## What must always be true"

_CONTRACT_PARTS = (("provides", ""), ("invariants", " (always)"),
                   ("acceptance_criteria", " (accepted when)"))


def facts(root: str | Path) -> dict:
    """What P needs to propose a next step: the goal as it stands, and what the
    system does now -- read from the contracts, not from the code. All of each
    contract: a Pong score display stood in an invariant of the desktop, and P,
    shown only `provides`, proposed it as missing."""
    from engine import parser

    root = Path(root)
    task = ""
    path = root / "GOAL.md"
    if path.is_file():
        task = path.read_text(encoding="utf-8")
    provides: list[str] = []
    try:
        nodes = parser.load_nodes(root)
    except Exception:
        nodes = {}
    for nid in sorted(nodes):
        contract = nodes[nid].get("contract")
        if not isinstance(contract, dict):
            continue
        for part, label in _CONTRACT_PARTS:
            for line in contract.get(part) or []:
                provides.append(f"{nid}{label}: {line}")
    return {"task": task, "provides": provides}


def suggest(root: str | Path, planner, model: str | None = None) -> list[dict]:
    """P's proposals for what the goal could become next: [{title, why, must_do,
    always}]. Proposes, never writes. RuntimeError when P is unavailable, for
    the caller to say; an unusable answer is an empty list."""
    seen = facts(root)
    proposed = planner.propose_extensions(seen["task"], seen["provides"], model=model)
    return proposed or []


# ----------------------------------------------------------------- writing ---
@dataclass
class Chosen:
    """One extension as H confirmed it -- their words, after any editing."""
    title: str = ""
    must_do: list[str] = field(default_factory=list)
    always: list[str] = field(default_factory=list)


def plan(root: str | Path, chosen: list[Chosen] | Chosen) -> str:
    """The GOAL.md this would write. Pure, so a caller can show it first."""
    if isinstance(chosen, Chosen):
        chosen = [chosen]
    path = Path(root) / "GOAL.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else "# Task\n"
    must = [line for c in chosen for line in c.must_do if line.strip()]
    always = [line for c in chosen for line in c.always if line.strip()]
    text = _append(text, MUST_DO, must)
    return _append(text, ALWAYS, always)


def apply(root: str | Path, chosen: list[Chosen] | Chosen) -> Path:
    """Write the extended goal. The next run is measured against all of it."""
    path = Path(root) / "GOAL.md"
    path.write_text(plan(root, chosen), encoding="utf-8")
    return path


def _append(text: str, heading: str, lines: list[str]) -> str:
    """Append bullets to the end of one section, leaving every other line alone.
    A missing section is created at the end rather than guessed at."""
    if not lines:
        return text
    bullets = "\n".join(line if line.lstrip().startswith("- ") else f"- {line.strip()}"
                        for line in lines)
    if heading not in text:
        return text.rstrip("\n") + f"\n\n{heading}\n\n{bullets}\n"
    start = text.index(heading) + len(heading)
    end = text.find("\n## ", start)
    end = len(text) if end == -1 else end + 1
    body = text[start:end].rstrip("\n")
    # drop the placeholder a brand-new goal carries, so it does not outlive it
    kept = [l for l in body.splitlines() if l.strip() != "- TODO"]
    section = "\n".join(kept).rstrip("\n") + "\n" + bullets + "\n"
    rest = text[end:]
    # the body's trailing blank line was stripped with it: put the separator back
    # before the next heading, or the bullets run straight into it
    return text[:start] + section + ("\n" + rest if rest else "")
