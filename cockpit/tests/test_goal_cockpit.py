"""The goal cockpit's chain, driven through the real widgets.

Each scenario runs in its own process (tests/goal_scenarios.py), with
orchestrate.py replaced by a stub that emits the events a run emits: what is
under test is the chain -- ask, extend, stop -- not what a model does inside a
round. Skipped where Tk cannot start.
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

COCKPIT = Path(__file__).resolve().parents[1]
SCENARIOS = COCKPIT / "tests" / "goal_scenarios.py"
TK_UNAVAILABLE = 77

def _names() -> list[str]:
    """The scenarios as goal_scenarios.SCENARIOS lists them -- read, not imported
    (importing it starts nothing, but a copied list here once fell behind it)."""
    tree = ast.parse(SCENARIOS.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SCENARIOS":
            return [elt.id for elt in node.value.generators[0].iter.elts]
    raise AssertionError("goal_scenarios.py has no SCENARIOS")


NAMES = _names()


@pytest.mark.parametrize("scenario", NAMES)
def test_goal_cockpit(scenario):
    env = dict(os.environ, PYTHONPATH=str(COCKPIT))
    try:
        run = subprocess.run([sys.executable, str(SCENARIOS), scenario], cwd=COCKPIT,
                             env=env, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{scenario}: the goal cockpit hung (no result within 90s)")
    if run.returncode == TK_UNAVAILABLE:
        pytest.skip(run.stdout.strip())
    assert run.returncode == 0, f"{scenario}:\n{run.stdout}\n{run.stderr[-2000:]}"
