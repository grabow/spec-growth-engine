"""The cockpit's main window, as what it is now: the place where H reads a
project and decides what is H's. It starts no run and calls no model -- the
work happens in the agent harness -- so these scenarios are about showing,
finding, saving by hand, and laying a floor.

Each scenario (tests/gui_scenarios.py) drives the actual Tk widgets in its own
process -- see that module for why a subprocess. Skipped where Tk cannot start.
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

COCKPIT = Path(__file__).resolve().parents[1]
SCENARIOS = COCKPIT / "tests" / "gui_scenarios.py"
TK_UNAVAILABLE = 77


def _names() -> list[str]:
    """The scenarios gui_scenarios.WINDOW lists -- read, not copied: a list kept
    here would fall behind the one there."""
    for node in ast.parse(SCENARIOS.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "WINDOW":
            return [elt.id for elt in node.value.elts]
    raise AssertionError("gui_scenarios.py has no WINDOW")


@pytest.mark.parametrize("scenario", _names())
def test_cockpit_window(scenario):
    env = dict(os.environ, PYTHONPATH=str(COCKPIT))
    try:
        run = subprocess.run([sys.executable, str(SCENARIOS), scenario], cwd=COCKPIT, env=env,
                             capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{scenario}: the cockpit hung (no result within 60s)")
    if run.returncode == TK_UNAVAILABLE:
        pytest.skip(run.stdout.strip())
    assert run.returncode == 0, f"{scenario}:\n{run.stdout}\n{run.stderr[-2000:]}"
