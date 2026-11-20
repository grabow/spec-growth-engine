"""The reviewer (role H', the architect's deputy): what only judgement can say.

  check_goal          is anything GOAL.md asks for still missing?      a round, check
  brief_hard_change   the homework for a pending HARD change           prepare, decide
  answer_request      a decision request, answered in H's place        an unsupervised run

Each builds the question from facts the ENGINE computed and reads the answer
through agent/brief.py: a subagent of the harness, started with the brief and
nothing else -- it has seen neither the work nor what its author says about it.
The deterministic gates (validate / drift / lifecycle) stay the floor and run
regardless: H' never waves through a structurally broken spec.
"""
from __future__ import annotations

from .brief import _call_tool, _client, reviewer_model

_BRIEF_TOOL = {
    "type": "function",
    "function": {
        "name": "emit_brief",
        "description": "Prepare a pending HARD change for the human architect's decision.",
        "parameters": {
            "type": "object",
            "required": ["recommendation", "confidence", "summary", "risks", "alternatives"],
            "properties": {
                "recommendation": {"type": "string", "enum": ["accept", "reject"]},
                "confidence": {
                    "type": "number",
                    "description": "0.0 .. 1.0: how likely the human, having read this, "
                                   "decides as you recommend",
                },
                "summary": {"type": "string",
                            "description": "2-3 sentences: what changes, and why it matters"},
                "risks": {"type": "array", "items": {"type": "string"},
                          "description": "one line each; empty if none"},
                "alternatives": {"type": "array", "items": {"type": "string"},
                                 "description": "non-breaking or smaller ways to the same "
                                                "end; one line each; empty if none"},
            },
        },
    },
}

_BRIEF_GUIDE = (
    "You are H', preparing a HARD decision for the human architect. You do NOT decide: "
    "you do the homework so the human can decide in a minute. The engine has already "
    "computed the facts below -- the change set, the consumers, what they mention, the "
    "evidence recorded against the old contract. Trust them; do not recompute them. "
    "Judge what only judgement can:\n"
    "- necessity: does the change serve what this node is for (its purpose, criteria, "
    "prose), or is it churn?\n"
    "- blast radius: given the consumers and what they mention, what breaks, and what "
    "has to be migrated?\n"
    "- alternatives: is there a non-breaking way -- add the new operation next to the "
    "old one, deprecate then migrate, a decision request instead of editing a node "
    "that was given?\n"
    "- fit: does it respect ARCHITECTURE.md; for a new container, is the boundary real?\n"
    "- intent fidelity: where the node's INTENT HISTORY is given, does the change still "
    "serve what it was grown for -- or does it quietly drop an earlier promise?\n"
    "Recommend 'accept' or 'reject'. Calibrate confidence honestly: it is compared, "
    "decision by decision, with what the human actually decides. Call emit_brief."
)


def brief_hard_change(
    report: str,
    accepted_spec: str,
    current_spec: str,
    architecture: str = "",
    model: str | None = None,
) -> dict | None:
    """Return {recommendation, confidence, summary, risks, alternatives, model},
    or None for an answer without a usable brief. Raises agent.brief.Ask until
    H' has answered. Advisory: engine.assist stores the brief, H decides."""
    client = _client("reviewer")
    prompt = (
        f"{_BRIEF_GUIDE}\n\n"
        f"CHANGE SET (computed by the engine):\n{report}\n\n"
        f"ACCEPTED SPEC (before):\n{accepted_spec}\n\n"
        f"CURRENT SPEC.md (after):\n{current_spec}\n\n"
        f"ARCHITECTURE.md:\n{architecture or '(none)'}"
    )
    data, _ = _call_tool(client, _BRIEF_TOOL, prompt, model=model or reviewer_model(),
                         role="reviewer")
    return {**data, "model": model or reviewer_model()} if data else None


# ---- the goal of a run (AUTONOMY.md: the run): is anything still missing? -----------

_GOAL_TOOL = {
    "type": "function",
    "function": {
        "name": "emit_goal_check",
        "description": "Name what the task still asks for and the run has not delivered.",
        "parameters": {
            "type": "object",
            "required": ["summary", "gaps"],
            "properties": {
                "summary": {"type": "string",
                            "description": "1-2 sentences: where the run stands against the task"},
                "gaps": {"type": "array", "items": {"type": "string"},
                         "description": "one line each: '<the criterion, in a few words of "
                                        "GOAL.md> -- <what is missing>'; only what the "
                                        "intent author can close; empty if none"},
                "waiting": {"type": "array", "items": {"type": "string"},
                            "description": "one line each: '<the criterion> -- <what only H "
                                           "may decide, that it rests on>'; statements unmet "
                                           "ONLY because they wait for H; empty if none"},
                "closed": {"type": "array", "items": {"type": "string"},
                           "description": "the gaps from the previous round that the facts now "
                                          "show met, copied verbatim; empty if none were given "
                                          "or none are closed"},
                "where": {"type": "array",
                          "description": "for each gap, every place that shows it -- so the "
                                         "human can open it; empty if there is no gap",
                          "items": {"type": "object", "required": ["gap", "in", "quote"],
                                    "properties": {
                                        "gap": {"type": "integer",
                                                "description": "which gap, counted from 1"},
                                        "in": {"type": "string",
                                               "description": "the id of the node whose spec "
                                                              "says it, or GOAL.md"},
                                        "quote": {"type": "string",
                                                  "description": "a few words copied VERBATIM "
                                                                 "from there, so they can be "
                                                                 "found"}}}},
            },
        },
    },
}

_GOAL_GUIDE = (
    "You are H', checking whether an orchestrated run has met its goal. The intent "
    "author has stopped; you decide one thing: whether something the task asks for is "
    "still missing. The engine has computed the facts below -- the floor (the tests pass "
    "and the gate passes), every node's spec, the pending HARD changes, the tests. Trust "
    "them; do not recompute them.\n"
    "For every gap, say in `where` where it sits -- the node whose spec shows it, or "
    "GOAL.md -- with a few words copied VERBATIM from there, so the human can open it.\n"
    "Go through GOAL.md statement by statement -- what the system must DO, what must "
    "ALWAYS be true, and what it says DONE means (SPEC-GROWTH-ENGINE.md 3.12). A task "
    "states these however it likes: often under headings such as 'What it must do', "
    "'What must hold' or 'Done means', sometimes as plain prose with no headings at "
    "all. Judge what is SAID, not where it stands. Name a GAP for each statement the "
    "facts show unmet:\n"
    "- a behaviour the task lists that no test exercises;\n"
    "- a promise the task makes or changes that no contract states, or a contract that "
    "still states the old one;\n"
    "- a node at a status the task does not allow;\n"
    "- a wish of the task that nothing in the graph serves.\n"
    "Not a gap: what the floor catches (it is green); style; a better design; anything "
    "the task does not ask for; a pending HARD change as such (it waits for a decision -- "
    "judge the contract it carries); what you merely cannot verify from the facts.\n"
    "WAITING, not a gap: a statement unmet ONLY because it rests on something the "
    "intent author may not decide -- an open decision request, a pending HARD change "
    "that only H may accept, a node held back from its status by one of them. Name it "
    "under `waiting`, with what it waits for. The intent author cannot close it, and "
    "sending it back for it only burns a round. If the author COULD close it -- the "
    "change is its to make, only not made yet -- it is a gap.\n"
    "Each gap in one line: the criterion, in a few words of GOAL.md, then what is "
    "missing. Say WHAT, never HOW -- how to close it is the intent author's. No gap "
    "and nothing waiting means the goal is met.\n"
    "Where gaps FROM THE PREVIOUS ROUND are given, answer for each one first: put it "
    "in `closed` if the facts now show it met, repeat it in `gaps` if they do not, or "
    "move it to `waiting` if all that is left of it waits for H. "
    "Only then look for new ones -- a run whose reviewer swaps its findings every round "
    "converges by exhaustion, not by agreement. Call emit_goal_check."
)


def check_goal(task: str, facts: str, previous: list[str] = (),
               model: str | None = None, key: str | None = None) -> dict | None:
    """Return {gaps, waiting, closed, summary, model} -- no gap and nothing waiting
    means the goal is met; `waiting` is what only H can move (a gap the intent
    author cannot close is not sent back to it) -- or
    None for an answer without a usable check. Raises agent.brief.Ask until H'
    has answered. It sees
    the task and E's facts, not what the intent author said about its own work:
    nobody marks their own work, and the judge is not primed by the claim.

    `previous` are the gaps this check named after the LAST round. Without them it
    has no memory and judges afresh every time: run 11 was sent back three times,
    each time for two different things, and converged only when the rounds ran out.
    Given them, it must say of each whether it is closed before it looks for new
    ones -- so progress is visible and a new finding has to stand next to the old."""
    from engine.assist import _items   # a list sent as a JSON string, as GLM does
    client = _client("reviewer")
    prompt = (
        f"{_GOAL_GUIDE}\n\n"
        f"GOAL.md:\n{task}\n\n"
        f"FACTS (computed by the engine):\n{facts}"
        + ("\n\nGAPS YOU NAMED AFTER THE PREVIOUS ROUND (answer for each):\n"
           + "\n".join(f"- {g}" for g in previous) if previous else "")
    )
    # `key` binds the answer to the state the floor was measured on (rounds.py):
    # the facts carry a test run's timings, and no two runs print the same
    data, _ = _call_tool(client, _GOAL_TOOL, prompt, model=model or reviewer_model(),
                         role="reviewer", **({"key": key} if key else {}))
    if not data:
        return None
    gaps = _items(data.get("gaps"))
    return {"gaps": gaps, "waiting": _items(data.get("waiting")),
            "closed": _items(data.get("closed")), "where": _where(data.get("where"), len(gaps)),
            "summary": str(data.get("summary", "")), "model": model or reviewer_model()}


def _where(value, gaps: int) -> list[dict]:
    """The places H' says each gap sits -- {gap, in, quote}, the gap counted from 1.
    Whatever is not that shape, or points past the gaps, is dropped: a location is
    a help for opening the gap, never a reason to fail the check."""
    out = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            gap = int(item.get("gap"))
        except (TypeError, ValueError):
            continue
        where, quote = str(item.get("in") or "").strip(), str(item.get("quote") or "").strip()
        if 1 <= gap <= gaps and where and quote:
            out.append({"gap": gap, "in": where, "quote": quote})
    return out


# ---- an unsupervised run: H' answers a decision request in H's place --------------

_ANSWER_TOOL = {
    "type": "function",
    "function": {
        "name": "emit_answer",
        "description": "Accept or reject a decision request, in the human architect's place.",
        "parameters": {
            "type": "object",
            "required": ["decision", "reason", "confidence"],
            "properties": {
                "decision": {"type": "string", "enum": ["accept", "reject"]},
                "reason": {"type": "string",
                           "description": "1-3 sentences, for H, who reviews this answer "
                                          "afterwards and for the intent author, who acts "
                                          "on it: why this answer"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            },
        },
    },
}

_ANSWER_GUIDE = (
    "You are H', the architect's deputy, in an UNSUPERVISED run: nobody is watching, "
    "and a node has asked for a decision above it -- an invariant in ARCHITECTURE.md, "
    "or the contract of a node the intent author may not grow (the root, a container, "
    "a file H gave it). You answer in H's place. H reviews every answer afterwards and "
    "can take it back; until then the run builds on it.\n"
    "Decide the proposal AS WORDED: accept it, or reject it. You do not reword it and "
    "you do not propose another -- if a different answer would be right, reject and say "
    "which, and the intent author asks again.\n"
    "Judge it as H would:\n"
    "- need: does the task (GOAL.md) actually require it, or could the node do without "
    "reaching above itself?\n"
    "- fit: is it consistent with ARCHITECTURE.md and the target's contract, or does it "
    "quietly change a boundary H drew?\n"
    "- reach: an invariant binds every node; a container's contract is a public promise. "
    "The wider the reach, the higher the bar.\n"
    "- reversibility: prefer the answer that is cheaper to take back.\n"
    "Calibrate confidence honestly: below 0.6 your answer is not used, and the request "
    "waits for H. Call emit_answer."
)


def answer_request(request: dict, asker: str, asker_spec: str, target_text: str,
                   task: str = "", architecture: str = "",
                   model: str | None = None) -> dict | None:
    """Return {decision: accept | reject, reason, confidence, model}, or None for an
    answer without a usable decision. Raises agent.brief.Ask until H' has
    answered, as the other calls do. It decides the proposal as worded and authors nothing
    new; engine.unsupervised records the answer, and H reviews it."""
    client = _client("reviewer")
    prompt = (
        f"{_ANSWER_GUIDE}\n\n"
        f"THE REQUEST (raised by {asker}):\n"
        f"  target:   {request.get('target')}\n"
        f"  proposal: {str(request.get('proposal', '')).strip()}\n"
        f"  reason:   {str(request.get('reason', '')).strip()}\n\n"
        f"THE TARGET, as it stands:\n{target_text or '(empty)'}\n\n"
        f"THE ASKING NODE's SPEC.md:\n{asker_spec}\n\n"
        f"ARCHITECTURE.md:\n{architecture or '(none)'}\n\n"
        f"GOAL.md:\n{task or '(not given)'}"
    )
    data, _ = _call_tool(client, _ANSWER_TOOL, prompt, model=model or reviewer_model(),
                         role="reviewer")
    if not data or data.get("decision") not in ("accept", "reject"):
        return None
    try:
        confidence = float(data.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    return {"decision": data["decision"], "reason": str(data.get("reason", "")).strip(),
            "confidence": confidence, "model": model or reviewer_model()}
