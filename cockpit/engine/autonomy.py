"""The delegation, as code: who decides a PENDING HARD change.

AUTONOMY.md defines the switches; this module is where the delegation becomes a
DECISION -- in the engine, so that what an agent does through the CLI is bound
by it, and not only what a person does in a window.

The engine authors no intent and calls no model. The reviewer (H') is INJECTED
as a plain callable, so given its answer the decision is deterministic, and
testable without a model.

  the delegation (on | off)     PENDING HARD changes: whether H' may accept the
                                ones in its scope (delegable_scope +
                                delegated_decide). A yes/no,
                                <root>/.sge/autonomy.json, set only by H
                                (`cli.py delegate`), default off.
  the run (off | on |           not here: the operating mode of a run
   unsupervised)                (engine/iteration.py, engine/unsupervised.py).

(There was a third switch, the draft gate D0..D2: who clears a spec drafted in
the cockpit before it is saved. Specs are drafted by P in the agent harness now,
and what P writes is measured like any other change -- SOFT is cleared by the
gate, HARD waits for H -- so there is nothing left for that switch to decide.)

The delegation is not a measured grant: nothing here counts how often H' was
right. Its safety is structural -- the zones stay H's, E must find the change
migrated, H' must recommend it, and H can overrule every acceptance afterwards
(engine.accepted.overrule).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import accepted, changeset, lifecycle

_DELEGATION_FILE = Path(".sge") / "autonomy.json"

# H' decides in H's place only when it is at least this sure (the delegation,
# and an unsupervised run's answers); below it the decision stays H's.
AUTO_ACCEPT_CONF = 0.6


def delegated(root: str | Path) -> bool:
    """Has H delegated pending HARD changes in this project? No, unless H said
    so. Anything unreadable reads as no -- a delegation must be stated, never
    inferred."""
    path = Path(root) / _DELEGATION_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("delegation") is True


def set_delegation(root: str | Path, on: bool, *, by: str) -> None:
    """H's act: delegate pending HARD changes to H', or take it back. Logged,
    like every decision about who decides."""
    if not isinstance(on, bool):
        raise ValueError("the delegation is on or off")
    path = Path(root) / _DELEGATION_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"delegation": on, "by": by,
                                "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=2) + "\n",
                    encoding="utf-8")
    lifecycle.log_autonomy(root, {"actor": "H", "by": by, "action": "delegation",
                                  "delegation": on})


def delegable_scope(change: dict) -> tuple[bool, str]:
    """May H' decide this pending HARD change at all? Everything H set as a zone,
    and every HARD reason other than "it breaks an accepted consumer", stays H's.
    What is left is exactly what migration can settle: a breaking change to a
    component's contract that nodes in the graph consume."""
    if change["node"] == accepted.ARCHITECTURE:
        return False, "ARCHITECTURE.md is H's"
    if change.get("protected"):
        return False, "declared protected (5b): H's"
    if change.get("new_node"):
        return False, "a new container or root is H's"
    if change.get("deleted"):
        return False, "a deletion is H's"
    if change.get("kind") != "component":
        return False, f"a {change.get('kind') or 'node of unknown kind'} is H's"
    other = [why for gate, why in change["reasons"]
             if gate == "HARD" and not why.startswith(changeset.BREAKING)]
    if other:
        return False, "HARD for a reason only H decides: " + "; ".join(other)
    if not (change.get("breaking") and change.get("consumers")):
        return False, "not a breaking change to a consumed contract"
    return True, "a breaking change to a consumed component contract"


def delegated_decide(change: dict, brief: dict | None, migrated: dict) -> tuple[bool, str]:
    """(accept?, why) for one pending HARD change under the delegation. `migrated` is
    engine.migration.check's answer, `brief` the fresh brief from H'."""
    ok, why = delegable_scope(change)
    if not ok:
        return False, why
    if change.get("rejected"):
        return False, "H rejected this change"
    if not migrated["migrated"]:
        return False, "not migrated: " + "; ".join(migrated["missing"])
    if not brief:
        return False, "no brief from H'"
    if brief.get("recommendation") != "accept":
        return False, f"H' recommends {brief.get('recommendation')}"
    conf = brief.get("confidence") or 0.0
    if conf < AUTO_ACCEPT_CONF:
        return False, f"H' is unsure (confidence {conf:.2f} < {AUTO_ACCEPT_CONF})"
    return True, f"H' accepts (confidence {conf:.2f}); E found the consumers migrated"
