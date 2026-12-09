"""A run, in ROUNDS -- what is checked when the intent author stops, and what
that means (AUTONOMY.md: the run).

The intent author I is the agent of a harness (the plugin's /sge:run). It works,
stops, and asks the engine how the round ended:

  cli.py round ROOT --n 1 --of 5 [--unsupervised] [--blocked WHY]

E records the tests and runs the gate (`floor`); in an unsupervised run H'
answers, in H's place, what the graph asks (`stand_in`); on a green floor H'
checks the goal -- GOAL.md against the specs and the tests (`goal`). Then
engine/iteration.py decides, as it always did: the run is `done`, `asking`,
`blocked`, `unchecked`, at its `limit` -- or I goes back to work and is told
exactly what is missing. The rule is the engine's; the harness only obeys it.

H' is a subagent of the harness, reached through a brief (agent/brief.py): the
command stops with `ASK reviewer <brief>` and is run again when the answer is
there. So everything here can be REPLAYED: a second call must find what the
first one measured. Two things make that hold --

  the floor is measured once per state   `measure` keeps the result beside a
      stamp of the project's files and runs the tests again only when a file
      changed. (A test run prints timings; a goal check asked about the second
      run would never find the answer given for the first.)
  the goal check is bound to that stamp  its answer is looked up by the state it
      was given for, not by the wording of the facts.

Nothing is kept in memory between calls: a round's state is
<ROOT>/.sge/round.json, the measured floor <ROOT>/.sge/floor.json, and every
round is in the audit log (<ROOT>/.sge/autonomy.jsonl).
"""
from __future__ import annotations

import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from engine import adoption, autonomy, iteration, lifecycle, parser, unsupervised as unsup

STORE = Path(".sge")
AUDIT = STORE / "autonomy.jsonl"
_SKIP_DIRS = {"__pycache__", "node_modules", "venv", "target", "dist", "build"}
_BIG = 2_000_000


# ---- the floor, measured once per state ------------------------------------------

def floor(root: str) -> dict:
    """E's floor: record the tests (`cli.py test`), run the gate, and read the
    questions the graph is waiting on -- a green floor over an open decision
    request is not a finished run (engine/iteration.open_requests)."""
    import cli
    tests, gate = io.StringIO(), io.StringIO()
    with redirect_stdout(tests), redirect_stderr(tests):
        t = cli.cmd_test(root)
    with redirect_stdout(gate), redirect_stderr(gate):
        g = cli.cmd_gate(root)
    return {"tests": {"passed": t == 0, "text": tests.getvalue()},
            "gate": {"passed": g == 0, "text": gate.getvalue()},
            "requests": iteration.open_requests(parser.load_nodes(root)),
            "green": t == 0 and g == 0}


def stamp(root: str | Path) -> str:
    """The project's files, as one hash: every file outside dot-directories and
    build output, by path and content. Two calls agree exactly when nothing a
    spec, a test or the gate could see has changed in between."""
    root = Path(root)
    digest = hashlib.sha256()
    todo = [root]
    while todo:
        folder = todo.pop()
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for path in entries:
            if path.name.startswith(".") or path.name in _SKIP_DIRS:
                continue
            if path.is_dir():
                todo.append(path)
            elif path.is_file():
                try:
                    size = path.stat().st_size
                    body = (path.read_bytes() if size <= _BIG
                            else f"{size}:{path.stat().st_mtime_ns}".encode())
                except OSError:
                    continue
                digest.update(str(path.relative_to(root)).encode("utf-8") + b"\0")
                digest.update(hashlib.sha256(body).digest())
    return digest.hexdigest()


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def measure(root: str, check_floor=floor) -> tuple[dict, str]:
    """(the floor, the stamp it holds for). Measured anew only when a file changed
    since the last measurement -- the stamp is taken AFTER the tests ran, so what
    a test run leaves behind does not count as a change."""
    path = Path(root) / STORE / "floor.json"
    kept = _read_json(path)
    now = stamp(root)
    if kept.get("stamp") == now and isinstance(kept.get("floor"), dict):
        # the requests are read fresh: answering one changes a spec, and with it
        # the stamp -- but reading them is free, and never stale
        return kept["floor"], now
    fl = check_floor(root)
    now = stamp(root)
    _write_json(path, {"stamp": now, "floor": fl})
    return fl, now


# ---- the goal ----------------------------------------------------------------------

def goal(root: str, task: str, fl: dict, previous: list[str] = (),
         key: str | None = None) -> dict:
    """H' checks the goal against the facts E computed. {"gaps", "closed",
    "waiting", "summary", "model"}, or {"unavailable": why}. `previous` are the
    gaps of the last round, which it must answer for before it looks for new ones
    (agent/reviewer.check_goal). Raises agent.brief.Ask until H' has answered."""
    import testrun
    from agent import reviewer
    nodes = parser.load_nodes(root)
    facts = iteration.facts(nodes, root, fl, testrun.build_roots(nodes, root))
    try:
        result = reviewer.check_goal(task, facts, previous, key=key)
    except RuntimeError as exc:
        return {"unavailable": str(exc)}
    if result is None:
        from agent import brief
        brief.discard_last()    # so asking again about this state asks H' again
        return {"unavailable": "H' gave no usable answer"}
    return result


def _log_goal(root: str, result: dict) -> None:
    lifecycle.log_autonomy(root, {"actor": "H'", "by": result.get("model"),
                                  "action": "goal-checked",
                                  "gaps": len(result.get("gaps") or []),
                                  "waiting": len(result.get("waiting") or []),
                                  "closed": len(result.get("closed") or [])})


CHECK_STEPS = ("E runs the tests -- the whole build -- and the gate",
               "H' reads GOAL.md against the result")


def check(root: str, task: str, *, check_floor=floor, check_goal=goal,
          progress=None) -> dict:
    """The goal check WITHOUT a round: what a run's last round would say about the
    project as it stands -- E measures, and on a green floor H' checks it against
    GOAL.md. Nothing is written but what the tests and the gate always record
    (the evidence, the SOFT changes E clears) and the audit log.

    {"verdict": red | gaps | asking | done | unchecked, "why", "failures", "gaps",
     "waiting", "closed", "summary", "requests", "model"}. `requests` is every
    thing waiting for H -- a pending HARD change and a waiver too, not only the
    decision requests a run stops on: `done` is to mean nothing waits for you."""
    from engine import inbox
    say = progress or (lambda _step: None)
    say(CHECK_STEPS[0])
    fl, now = measure(root, check_floor)
    waits = [f"{it['type']:8} {it['node']} -> {it['subject']}"
             for it in inbox.pending(parser.load_nodes(root), root)]
    out = {"failures": [], "gaps": [], "waiting": [], "closed": [], "summary": "",
           "requests": waits, "model": "", "where": []}
    if not fl["green"]:
        return {**out, "verdict": "red", "failures": iteration.failures(fl),
                "why": "the tests or the gate fail -- H' is not asked about a red floor"}
    say(CHECK_STEPS[1])
    gl = check_goal(root, task, fl, key=f"goal-{now[:20]}")
    if "unavailable" in gl:
        return {**out, "verdict": "unchecked",
                "why": f"the floor is green, but H' could not check the goal: "
                       f"{gl['unavailable']}"}
    _log_goal(root, gl)
    out.update(gaps=gl.get("gaps") or [], waiting=gl.get("waiting") or [],
               closed=gl.get("closed") or [], summary=gl.get("summary") or "",
               model=gl.get("model") or "",
               where=_located(root, gl.get("where") or []))
    if out["gaps"]:
        return {**out, "verdict": "gaps",
                "why": f"the floor is green, but H' names {len(out['gaps'])} gap(s) "
                       "against GOAL.md"}
    if waits or out["waiting"]:
        return {**out, "verdict": "asking",
                "why": "nothing is missing, but something waits for you"}
    return {**out, "verdict": "done",
            "why": "the tests and the gate pass, H' finds no gap, nothing waits for you"}


def _located(root: str, where: list[dict]) -> list[dict]:
    """H''s places for the gaps, each looked up (engine/search.locate): the file it
    names and the line the quoted words start on -- None when they are not there
    verbatim. A place naming no file is dropped."""
    from engine import search
    nodes = parser.load_nodes(root)
    out = []
    for w in where:
        at = search.locate(root, nodes, w["in"], w["quote"])
        if at is not None:
            out.append({**w, "file": at["file"], "line": at["line"]})
    return out


def location_line(loc: dict) -> str:
    """One place a gap sits, as check_text writes it."""
    at = f"line {loc['line']}" if loc.get("line") else "(not found verbatim)"
    return f"  in      {loc['in']}  {at}  \"{loc['quote']}\""


def check_text(result: dict) -> str:
    """The check, one line per finding -- for `cli.py check`."""
    lines = [f"CHECK     {result['verdict'].upper()} -- {result['why']}"]
    lines += [f"failing   {x}" for x in result["failures"]]
    for n, gap in enumerate(result["gaps"], 1):
        lines.append(f"gap       {gap}")
        lines += [location_line(w) for w in result.get("where") or [] if w["gap"] == n]
    lines += [f"waits H   {x}" for x in result["waiting"]]
    lines += [f"asks H    {x}" for x in result["requests"]]
    lines += [f"closed    {x}" for x in result["closed"]]
    if result["summary"]:
        lines.append(f"H' says   {result['summary']}")
    if result["model"]:
        lines.append(f"checked   by H' ({result['model']}) against GOAL.md")
    return "\n".join(lines)


# ---- before a run, and H' in H's place ---------------------------------------------

def blockers(root: str | Path, task: str | Path | None = None,
             unsupervised: bool = False) -> list[str]:
    """What is missing before a run can start, checked instead of assumed: a run
    without its goal or its manuals fails slowly and in a way that reads like the
    agent's fault. Empty list = ready. An unsupervised run also needs the
    delegation on: without it every HARD change piles up for H, and the run
    stands in for H everywhere except where it matters most."""
    root = Path(root)
    out = []
    if not (root / "SPEC.md").is_file():
        out.append(f"no spec root: {root}/SPEC.md is missing (the plugin's /sge:goal, "
                   "or cli.py init)")
    goal_file = Path(task) if task else root / "GOAL.md"
    if not goal_file.is_file():
        out.append(f"no goal: {goal_file} is missing -- it is what H' checks the run against")
    import groundwork
    for name, who in (("ORCHESTRATOR.md", "the intent author"),
                      ("AGENTS.md", "the method")):
        # a project that keeps its own file of that name has the manual beside it
        manual = groundwork.manual_file(root, name)
        if not manual.is_file() or (manual.name == name == "AGENTS.md"
                                    and adoption.adopted(root)
                                    and not groundwork.is_generated(manual)):
            out.append(f"no manual for {who}: {root}/{name} is missing "
                       f"(`cli.py manuals ROOT` renders both)")
    if unsupervised and not autonomy.delegated(root):
        out.append("the delegation is off: an unsupervised run needs it on "
                   "(H's act: `/sge:delegate on` in the harness, the switch in "
                   "the cockpit, or `cli.py delegate ROOT on`)")
    return out


def stand_in(root: str, task: str) -> dict:
    """H' in H's place, between two rounds of an unsupervised run: it answers the
    open decision requests and decides the pending HARD changes inside the
    delegation (engine/unsupervised.stand_in)."""
    from agent import reviewer
    arch = parser.load_architecture(root)
    return unsup.stand_in(
        root,
        lambda req, asker, spec, target: reviewer.answer_request(
            req, asker, spec, target, task=task, architecture=arch),
        lambda report, old, cur: reviewer.brief_hard_change(report, old, cur,
                                                            architecture=arch))


def _audit_size(root: str) -> int:
    path = Path(root) / AUDIT
    return path.stat().st_size if path.exists() else 0


def _audit_since(root: str, offset: int) -> list[dict]:
    path = Path(root) / AUDIT
    if not path.exists():
        return []
    with path.open("rb") as fh:
        fh.seek(offset)
        raw = fh.read().decode("utf-8", "replace")
    out = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            out.append(entry)
    return out


def _answered_since(root: str, offset: int) -> list[dict]:
    """The decision requests H' answered in H's place since `offset` of the audit
    log, as engine.unsupervised.answer reports them. Read from the log, not kept
    in memory: a round is replayed around every question H' is asked, and what it
    answered three calls ago must still send the intent author back to work."""
    out = []
    for e in _audit_since(root, offset):
        action = str(e.get("action", ""))
        if e.get("actor") == "H'" and action.startswith("request-"):
            out.append({"node": e.get("node"), "target": e.get("target"),
                        "proposal": e.get("proposal"),
                        "decision": action[len("request-"):],
                        "reason": e.get("reason") or "", "by": e.get("by")})
    return out


def _review_lines(root: str, offset: int) -> list[str]:
    """What H' decided in H's place since `offset` -- for H to review."""
    out = []
    for e in _audit_since(root, offset):
        if e.get("actor") != "H'":
            continue
        action = str(e.get("action", ""))
        if action.startswith("request-"):
            out.append(f"{action[len('request-'):]}: {e.get('node')} -> "
                       f"{e.get('target')}: {e.get('proposal')}")
        elif action == "accepted":
            out.append(f"accepted under the delegation: {e.get('node')}"
                       if e.get("gate") == "HARD"
                       else f"accepted by H' ({e.get('gate')}): {e.get('node')}")
    return out


# ---- one round ----------------------------------------------------------------------

def start(root: str) -> None:
    """A run begins: remember where the audit log stands, so that everything H'
    decides from here on -- between rounds, and inside them at the intent
    author's request (`decide`, under the delegation) -- reaches H's review when
    the run ends. Called before the first round's work (`round --start`)."""
    here = _audit_size(root)
    _write_json(Path(root) / STORE / "round.json",
                {"n": 0, "gaps": [], "audit": here, "run_audit": here})


def round_check(root: str, task: str, n: int, of: int = iteration.MAX_ROUNDS, *,
                unsupervised: bool = False, blocked: str | None = None,
                check_floor=floor, check_goal=goal, stand_in_h=stand_in) -> dict:
    """How round `n` of at most `of` ended, after the intent author stopped.

    {"step": engine.iteration's decision, "floor", "goal", "answered", "review",
     "text": the round as lines, "resume": what I is told when it goes on}.
    Raises agent.brief.Ask while H' still has something to answer; the same call
    again goes on from there (see the module's note on replay)."""
    path = Path(root) / STORE / "round.json"
    state = _read_json(path)
    if state.get("n") != n:
        carried = state if state.get("n") == n - 1 else {}     # the round before, or `start`
        here = _audit_size(root)
        state = {"n": n, "named": carried.get("gaps") or [],
                 "audit": carried.get("audit", here) if n == 1 else here,
                 "run_audit": carried.get("run_audit", here)}
        _write_json(path, state)
    mode = "unsupervised" if unsupervised else "on"
    claimed, why = ("BLOCKED", blocked) if blocked else ("DONE", "")

    answered: list[dict] = []
    if unsupervised:
        stood = stand_in_h(root, task)
        # what H' answered in an EARLIER call of this round is in the audit log
        # (the round is replayed around every question it is asked); what it
        # answered -- or left -- in this one is in `stood`
        answered = _answered_since(root, state["audit"])
        seen = {(a["node"], a["target"], a["proposal"]) for a in answered}
        answered += [a for a in stood["answered"]
                     if (a["node"], a["target"], a["proposal"]) not in seen]
    rework = unsup.rework(answered, claimed) if unsupervised else []

    fl, now = measure(root, check_floor)
    requests = iteration.open_requests(parser.load_nodes(root))
    gl = None
    if fl["green"] and not rework:
        gl = check_goal(root, task, fl, state["named"], key=f"goal-{now[:20]}")
    step = iteration.decide(n, of, claimed=claimed, floor_green=fl["green"], goal=gl,
                            requests=requests, why=why or "", rework=rework)
    gaps = (gl or {}).get("gaps") or []
    if state.get("logged") != now:
        if gl and "unavailable" not in gl:
            _log_goal(root, gl)
        lifecycle.log_autonomy(root, {"actor": "E", "action": "round", "mode": mode,
                                      "round": n, "claim": claimed, "floor": fl["green"],
                                      "gaps": len(gaps), "next": step["next"],
                                      "outcome": step["outcome"]})
        state.update(logged=now, gaps=gaps if gl and "unavailable" not in gl
                     else state["named"])
        _write_json(path, state)

    lines = [f"ROUND {n}/{of}   claim={claimed}  floor={'green' if fl['green'] else 'RED'}  "
             f"gaps={len(gaps)}  -> {step['next']}"
             + (f" {step['outcome']}" if step["outcome"] else "") + f": {step['why']}"]
    if not fl["green"]:
        lines += [f"failing   {x}" for x in iteration.failures(fl)]
    where = _located(root, (gl or {}).get("where") or [])
    for i, gap in enumerate(gaps, 1):
        lines.append(f"gap       {gap}")
        lines += [location_line(w) for w in where if w["gap"] == i]
    lines += [f"waits H   {x}" for x in (gl or {}).get("waiting") or []]
    lines += [f"asks H    {x}" for x in requests]
    lines += [f"closed    {x}" for x in (gl or {}).get("closed") or []]
    if (gl or {}).get("summary"):
        lines.append(f"H' says   {gl['summary']}")
    lines += [f"decided   {a['decision']}: {a['node']} -> {a['target']}: {a['proposal']}"
              for a in answered]
    review = _review_lines(root, state["run_audit"]) if step["next"] == "stop" else []
    resume = (iteration.resume_prompt(n + 1, of, fl, gl, answered)
              if step["next"] == "resume" else "")
    return {"step": step, "floor": fl, "goal": gl, "answered": answered,
            "review": review, "text": "\n".join(lines), "resume": resume}


def after(root: str) -> list[str]:
    """What E and H' do once a run is over, whatever its outcome: let H' decide
    what the delegation lets it, and have H' brief every pending HARD change
    without a fresh brief, so H finds the homework done. One line per step.
    Raises agent.brief.Ask while H' still has a change to brief."""
    import cli
    out = []
    for name, step in (("decide", cli.cmd_decide), ("prepare", cli.cmd_prepare)):
        if name == "decide" and not autonomy.delegated(root):
            out.append("decide    the delegation is off: pending HARD changes are H's")
            continue
        said = io.StringIO()
        with redirect_stdout(said), redirect_stderr(said):
            step(root)
        lines = [ln.strip() for ln in said.getvalue().splitlines() if ln.strip()]
        out += [f"{name:9} {ln}" for ln in lines[-6:]] or [f"{name:9} (nothing to say)"]
    return out
