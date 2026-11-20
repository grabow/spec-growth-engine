"""The roles that need a model, kept apart from the engine (which calls none).

planner  -> P:  an intent -> the fields of a SPEC.md
coder    -> C:  a SPEC.md and its context bundle -> code
reviewer -> H': the goal check, the brief for a HARD change, answers in H's place
brief    -> how each of them is reached: a brief for a subagent of the harness
"""

__all__ = ["brief", "planner", "coder", "reviewer"]
