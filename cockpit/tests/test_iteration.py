"""The rounds of a run (AUTONOMY.md: the run): I's claim, E's rule, the facts H'
checks the goal by, and the round check the intent author's harness calls
(rounds.py). The floor and H' are stubs here -- the suite never starts an agent
or reaches a model. graph_root: app > api > api.hello (depends_on util), util."""
import json
from pathlib import Path

import pytest

import rounds
from agent import reviewer
from engine import accepted, iteration, parser
from tests.test_assist import _client_answering, _Resp

REPO = Path(__file__).resolve().parents[2]


def _log(root):
    path = root / ".sge" / "autonomy.jsonl"
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()]


# ---- I's claim ------------------------------------------------------------------

@pytest.mark.parametrize("message,expected", [
    ("Slice 3 closed, tests green.\n\nDONE", ("DONE", "")),
    ("**DONE**", ("DONE", "")),
    ("`DONE`\n", ("DONE", "")),
    ("x\nBLOCKED: svc.cli needs a decision by H", ("BLOCKED", "svc.cli needs a decision by H")),
    ("The gate needs a waiver only H can grant.\nBLOCKED",
     ("BLOCKED", "The gate needs a waiver only H can grant.")),
    ("DONE with the first slice.\nNow the second.", (None, "")),   # only the last line
    ("Done.", (None, "")),                                            # the line is DONE
    ("", (None, "")),
    (None, (None, "")),
])
def test_the_claim_is_the_last_line(message, expected):
    assert iteration.claim(message) == expected


def test_the_manuals_teach_the_lines_the_rule_reads():
    """The claim is a convention between the manual and this parser: if one
    changes, the other must."""
    for manual in ("ORCHESTRATOR.template.md", "AGENTS.template.md"):
        text = (REPO / "spec-growth-engine" / manual).read_text(encoding="utf-8")
        section = text[text.index("## When you stop"):]
        assert "DONE                  the task is done" in section
        assert "BLOCKED: <reason>     you cannot go on honestly" in section
        assert "stalled" in section
    assert iteration.claim("DONE")[0] == "DONE"
    assert iteration.claim("BLOCKED: <reason>") == ("BLOCKED", "<reason>")


# ---- E's rule -------------------------------------------------------------------

@pytest.mark.parametrize("kw,outcome", [
    (dict(round_no=1, failed="codex exited with 1", worked=True), "error"),
    (dict(round_no=2, failed=None, worked=False), "stalled"),
    (dict(round_no=1, failed=None, worked=False), None),  # a first round: checked
    (dict(round_no=3, failed=None, worked=True), None),
])
def test_what_ends_a_run_before_the_floor(kw, outcome):
    """BLOCKED is not among them: E measures first (see the rule after the floor)."""
    round_no = kw.pop("round_no")
    step = iteration.stop_early(round_no, **kw)
    assert (step or {}).get("outcome") == outcome


_GAPS = {"gaps": ["Increment 3, hyphens -- no test for a--b"]}


@pytest.mark.parametrize("round_no,claimed,green,goal,expected", [
    (1, "DONE", False, None, ("resume", None)),               # DONE is a claim
    (5, "DONE", False, None, ("stop", "limit")),
    (1, None, True, {"gaps": []}, ("stop", "done")),          # the verdict, not the claim
    (1, "DONE", True, _GAPS, ("resume", None)),
    (5, "DONE", True, _GAPS, ("stop", "limit")),
    (1, "DONE", True, {"unavailable": "no key"}, ("stop", "unchecked")),
    (1, None, True, {"unavailable": "no key"}, ("resume", None)),
    (5, None, True, {"unavailable": "no key"}, ("stop", "limit")),
])
def test_the_rule_after_the_floor(round_no, claimed, green, goal, expected):
    step = iteration.decide(round_no, 5, claimed=claimed, floor_green=green, goal=goal)
    assert (step["next"], step["outcome"]) == expected


def test_the_limit_says_what_was_still_missing():
    step = iteration.decide(2, 2, claimed="DONE", floor_green=True, goal=_GAPS)
    assert step["why"] == "2 round(s), and H' found 1 gap(s)"


# ---- what I is told when it is sent back ----------------------------------------

_RED = {"tests": {"passed": False, "text": "FAIL  /w/svc  (uv run pytest): 1 failed\n"
                                          "      evidence recorded for: svc.words\n"},
        "gate": {"passed": False, "text": "HARD errors: 1\n  [x] orphan code: svc/x.py\n"
                                          "gate: BLOCK\n"},
        "green": False}
_GREEN = {"tests": {"passed": True, "text": "PASS  /w/svc  (uv run pytest): 40 passed\n"},
          "gate": {"passed": True, "text": "warnings: 1\n  [!] HARD CHANGE PENDING on svc.cli\n"},
          "green": True}


def test_a_red_floor_is_passed_on_line_by_line():
    text = iteration.resume_prompt(2, 5, _RED, None)
    assert text.startswith("ROUND 2 of at most 5.")
    assert "- FAIL  /w/svc  (uv run pytest): 1 failed" in text
    assert "- orphan code: svc/x.py" in text
    assert "evidence recorded" not in text


def test_the_gaps_are_passed_on_and_the_way_out_is_named():
    text = iteration.resume_prompt(3, 5, _GREEN, _GAPS)
    assert "- Increment 3, hyphens -- no test for a--b" in text
    assert "BLOCKED: <reason>" in text and "the line DONE" in text
    assert "never by hand" in text


# ---- the facts H' checks the goal by ----------------------------------------------

def _tests_in(root: Path, name="test_hello.py", body="def test_greets():\n    pass\n"):
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / name).write_text(body, encoding="utf-8")


def test_the_facts_hold_the_specs_the_tests_and_the_floor(graph_root):
    _tests_in(graph_root)
    (graph_root / ".venv" / "lib").mkdir(parents=True)
    (graph_root / ".venv" / "lib" / "test_vendored.py").write_text("x", encoding="utf-8")
    text = iteration.facts(parser.load_nodes(graph_root), graph_root, _GREEN, [graph_root])
    assert "THE FLOOR: green" in text
    assert "PASS  /w/svc  (uv run pytest): 40 passed" in text
    assert "HARD CHANGE PENDING on svc.cli" in text           # a warning, as a fact
    assert "--- api.hello" in text and "greet()" in text      # every node's frontmatter
    assert "_path" not in text                                 # not the parser's own keys
    assert "  test_greets" in text and "def test_greets" not in text   # an index
    assert "test_vendored" not in text                         # not what the engine excludes


def test_the_tests_are_an_index_of_names_and_what_their_docstrings_say(graph_root):
    """Source was shown once, up to 60 000 characters: a 105 KB brief, and a
    reviewer that ran out of room before its verdict."""
    _tests_in(graph_root, body='def test_one():\n    """A first line.\n\n    More."""\n'
                               '    assert 1 == 1\n\nasync def test_two():\n    pass\n')
    _tests_in(graph_root, name="paddle.test.ts", body="it('moves with the mouse', () => {})\n")
    text = iteration.facts(parser.load_nodes(graph_root), graph_root, _GREEN, [graph_root])
    assert "  test_one -- A first line.\n  test_two" in text
    assert "  moves with the mouse" in text
    assert "assert 1 == 1" not in text and "More." not in text


def test_the_facts_name_the_pending_hard_changes(graph_root):
    accepted.accept_all(parser.load_nodes(graph_root), graph_root, by="setup")
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("log()", "write(line)"),
                    encoding="utf-8")
    text = iteration.facts(parser.load_nodes(graph_root), graph_root, _GREEN, [])
    pending = text[text.index("PENDING HARD CHANGES"):text.index("THE TESTS")]
    assert "- util: breaking" in pending


# ---- H' checks the goal -----------------------------------------------------------

def test_h_prime_is_given_the_task_and_the_facts_not_the_claim(monkeypatch):
    requests = []
    answer = json.dumps({"summary": "one gap", "gaps": '["Done means, window -- no test"]'})
    monkeypatch.setattr(reviewer, "_client", lambda *_: _client_answering(
        _Resp(answer, "tool_calls"), requests=requests))
    result = reviewer.check_goal("# Task\n## Done means\n- a window", "THE FLOOR: green")
    assert result["gaps"] == ["Done means, window -- no test"]   # decoded, as GLM sends it
    prompt = requests[0]["messages"][0]["content"]
    assert "GOAL.md:\n# Task" in prompt and "FACTS (computed by the engine):" in prompt
    assert "WHAT I SAID" not in prompt and "max_tokens" not in requests[0]


def test_no_gap_is_a_met_goal(monkeypatch):
    monkeypatch.setattr(reviewer, "_client", lambda *_: _client_answering(
        _Resp(json.dumps({"summary": "met", "gaps": []}), "tool_calls")))
    assert reviewer.check_goal("t", "f")["gaps"] == []


def test_an_unreachable_reviewer_is_a_fact_not_a_crash(graph_root, monkeypatch):
    def refuse(*_a, **_k):
        raise RuntimeError("no API key for the reviewer")
    monkeypatch.setattr(reviewer, "check_goal", refuse)
    assert rounds.goal(str(graph_root), "t", _GREEN) == {
        "unavailable": "no API key for the reviewer"}


# ---- the floor --------------------------------------------------------------------

def test_the_floor_is_computed_without_writing_into_the_stream(graph_root, capsys):
    fl = rounds.floor(str(graph_root))
    assert fl["green"] and "spec-growth-engine gate: PASS" in fl["gate"]["text"]
    assert capsys.readouterr().out == ""       # stdout is the run's event stream


# ---- the rounds -------------------------------------------------------------------

class _Rounds:
    """Scripted floors and goals. Drives rounds.round_check round after round, the
    way the intent author's harness does: work, then ask how the round ended."""
    def __init__(self, root, floors=(), goals=()):
        self.root, self.floors_checked, self.goals_checked = root, 0, 0
        self.previous: list[list[str]] = []
        self.results: list[dict] = []
        self._floors, self._goals = iter(floors), iter(goals)

    def floor(self, root):
        self.floors_checked += 1
        return next(self._floors)

    def goal(self, root, task, fl, previous=(), key=None):
        self.goals_checked += 1
        self.previous.append(list(previous))
        return next(self._goals)

    def round(self, n, of=5, **kw):
        (self.root / "work.txt").write_text(f"round {n}")    # the author worked
        result = rounds.round_check(str(self.root), "the task", n, of,
                                    check_floor=self.floor, check_goal=self.goal, **kw)
        self.results.append(result)
        return result

    def __call__(self, max_rounds=5, blocked=None):
        n = 1
        while True:
            step = self.round(n, max_rounds, blocked=blocked)["step"]
            if step["next"] == "stop":
                return step["outcome"]
            n += 1


def test_gaps_send_i_back_to_work_until_the_goal_is_met(graph_root):
    run = _Rounds(graph_root, [_GREEN, _GREEN], [_GAPS, {"gaps": []}])
    assert run() == "done"
    first, second = run.results
    assert first["step"]["next"] == "resume"
    assert "ROUND 2 of at most 5" in first["resume"] and "no test for a--b" in first["resume"]
    assert "gap       " + _GAPS["gaps"][0] in first["text"]
    assert second["step"]["why"] == ("the floor is green, H' found no gap, and nothing "
                                     "waits for H")
    assert second["resume"] == ""
    logged = [e for e in _log(graph_root) if e["action"] == "round"]
    assert [(e["actor"], e["round"], e["next"]) for e in logged] == [
        ("E", 1, "resume"), ("E", 2, "stop")]


def test_a_goal_check_is_logged_with_who_made_it(graph_root):
    run = _Rounds(graph_root, [_GREEN], [{"gaps": ["a -- b"], "model": "a reviewer"}])
    run.round(1)
    [checked] = [e for e in _log(graph_root) if e["action"] == "goal-checked"]
    assert (checked["actor"], checked["by"], checked["gaps"]) == ("H'", "a reviewer", 1)


def test_blocked_over_a_red_floor_stops_without_asking_the_reviewer(graph_root):
    """E measures the floor even here (it is cheap and deterministic); on a red
    floor there is no goal to check, so H' is not asked."""
    run = _Rounds(graph_root, [_RED])
    assert run(blocked="ARCHITECTURE.md is H's") == "blocked"
    assert run.floors_checked == 1 and run.goals_checked == 0
    assert run.results[0]["step"]["why"] == "ARCHITECTURE.md is H's"


def test_a_red_floor_is_sent_back_without_asking_h_prime(graph_root):
    run = _Rounds(graph_root, [_RED, _GREEN], [{"gaps": []}])
    assert run() == "done"
    assert run.goals_checked == 1                     # only for the green floor
    assert "orphan code: svc/x.py" in run.results[0]["resume"]
    assert "floor=RED" in run.results[0]["text"]
    assert "failing   " in run.results[0]["text"]


def test_the_round_limit_ends_a_run_that_never_meets_the_goal(graph_root):
    run = _Rounds(graph_root, [_GREEN, _GREEN], [_GAPS, _GAPS])
    assert run(max_rounds=2) == "limit"
    assert len(run.results) == 2
    assert _GAPS["gaps"][0] in run.results[-1]["text"]   # H reads what is open


def test_one_round_is_a_run_without_rounds(graph_root):
    run = _Rounds(graph_root, [_GREEN], [_GAPS])
    assert run(max_rounds=1) == "limit" and len(run.results) == 1


# ---- a question the work rests on ------------------------------------------------

_ASKS = ["app -> ARCHITECTURE.md: notes are stored as one NDJSON file"]


@pytest.mark.parametrize("goal,requests,expected", [
    ({"gaps": []}, _ASKS, ("stop", "asking")),          # green, no gap, a question
    ({"gaps": []}, [], ("stop", "done")),
    (_GAPS, _ASKS, ("resume", None)),                    # a gap is work; work first
])
def test_an_open_decision_request_is_not_a_finished_run(goal, requests, expected):
    step = iteration.decide(1, 5, claimed="DONE", floor_green=True, goal=goal,
                            requests=requests)
    assert (step["next"], step["outcome"]) == expected


def test_the_asking_outcome_names_the_question(graph_root):
    step = iteration.decide(1, 5, claimed=None, floor_green=True, goal={"gaps": []},
                            requests=_ASKS)
    assert _ASKS[0] in step["why"]


def test_the_floor_reads_the_questions_the_graph_raises(graph_root):
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace(
        "code:", "decision_requests:\n- target: ARCHITECTURE.md\n"
                 "  proposal: log output goes to stderr\n  reason: nothing says where\ncode:"),
        encoding="utf-8")
    fl = rounds.floor(str(graph_root))
    assert fl["requests"] == ["util -> ARCHITECTURE.md: log output goes to stderr"]


def test_a_pending_hard_change_is_not_a_question(graph_root):
    """It is a decision about work already done, and its own diff shows it."""
    accepted.accept_all(parser.load_nodes(graph_root), graph_root, by="setup")
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("log()", "write(line)"),
                    encoding="utf-8")
    assert iteration.open_requests(parser.load_nodes(graph_root)) == []


def test_the_facts_tell_the_reviewer_what_is_being_asked(graph_root):
    """So H' does not report an open question as a gap of its own."""
    nodes = parser.load_nodes(graph_root)
    nodes["util"]["decision_requests"] = [
        {"target": "ARCHITECTURE.md", "proposal": "p", "reason": "r"}]
    text = iteration.facts(nodes, graph_root, _GREEN, [])
    assert "DECISION REQUESTS THE GRAPH RAISED" in text
    assert "util -> ARCHITECTURE.md: p" in text


def test_the_manual_tells_the_intent_author_what_to_do_with_one():
    manual = (REPO / "spec-growth-engine" / "ORCHESTRATOR.template.md").read_text(
        encoding="utf-8")
    section = manual[manual.index("## When a decision is above you"):]
    section = section[:section.index("## When you stop")]
    assert "add a decision request to ARCHITECTURE.md" in section
    assert "GRANTS nothing" in section
    assert "ASSUMES the decision" in section          # go on, and say so
    assert "shape depends on it" in section           # unless: BLOCKED
    assert "asking" in section


# ---- the reviewer's memory between rounds (run 11) ---------------------------
#
# Run 11 was sent back three times, each time for two DIFFERENT things, and
# converged only when it ran out of rounds. The check had no memory: it was
# handed the task and the facts every round and judged afresh, so a closed gap
# left no trace and a new one never had to stand next to the old.

def test_the_reviewer_is_asked_about_the_gaps_it_named_last_round(monkeypatch):
    requests = []
    answer = json.dumps({"summary": "s", "gaps": ["b -- still missing"],
                         "closed": ["a -- was missing"]})
    monkeypatch.setattr(reviewer, "_client", lambda *_: _client_answering(
        _Resp(answer, "tool_calls"), requests=requests))
    result = reviewer.check_goal("t", "f", ["a -- was missing", "b -- still missing"])
    prompt = requests[0]["messages"][0]["content"]
    assert "GAPS YOU NAMED AFTER THE PREVIOUS ROUND" in prompt
    assert "- a -- was missing" in prompt
    assert result["closed"] == ["a -- was missing"] and result["gaps"] == ["b -- still missing"]


def test_the_first_round_asks_about_nothing(monkeypatch):
    requests = []
    monkeypatch.setattr(reviewer, "_client", lambda *_: _client_answering(
        _Resp(json.dumps({"summary": "s", "gaps": []}), "tool_calls"), requests=requests))
    assert reviewer.check_goal("t", "f")["closed"] == []
    # the guide mentions previous gaps in the abstract; the SECTION must be absent
    assert "GAPS YOU NAMED" not in requests[0]["messages"][0]["content"]


def test_the_guide_judges_what_is_said_not_where_it_stands():
    """A task may be plain prose: naming the headings would make the check
    depend on a shape GOAL.md is not required to have (3.12)."""
    guide = reviewer._GOAL_GUIDE
    assert "however it likes" in guide and "no headings at all" in guide
    assert "Judge what is SAID, not where it stands" in guide
    assert "SPEC-GROWTH-ENGINE.md 3.12" in guide
    assert "converges by exhaustion, not by agreement" in guide


def test_the_round_carries_last_round_s_gaps_into_the_next_check(graph_root):
    run = _Rounds(graph_root, [_GREEN, _GREEN],
                  [_GAPS, {"gaps": [], "closed": _GAPS["gaps"]}])
    assert run() == "done"
    assert run.previous == [[], _GAPS["gaps"]]          # round 1 has none, round 2 has them
    assert "closed    " + _GAPS["gaps"][0] in run.results[1]["text"]


def test_an_unusable_answer_does_not_erase_what_was_named(graph_root):
    """Its silence is not agreement: the next check still gets the open gaps."""
    run = _Rounds(graph_root, [_GREEN, _GREEN, _GREEN],
                  [_GAPS, {"unavailable": "H' gave no usable answer"},
                   {"gaps": [], "closed": []}])
    assert run.round(1)["step"]["next"] == "resume"
    assert run.round(2)["step"]["outcome"] == "unchecked"
    run.round(3)
    assert run.previous == [[], _GAPS["gaps"], _GAPS["gaps"]]


def test_a_blocked_run_still_has_its_floor_measured(graph_root):
    """Run 12 stopped for H with 561 tests green and a passing gate, and the
    round record said nothing about it: BLOCKED skipped the floor. It still
    stops -- E measures first, and H' checks the goal on the green floor."""
    run = _Rounds(graph_root, [_GREEN], [_GAPS])
    assert run(blocked="the store rule is H's") == "blocked"
    assert run.floors_checked == 1 and run.goals_checked == 1
    assert "claim=BLOCKED  floor=green" in run.results[0]["text"]


# ---- waiting for H is not being blocked, and not a gap (runs 11 and 12) ---------
#
# Run 12 said BLOCKED over a green floor and six questions for H: it was waiting.
# Run 11 was sent back three times for a root it could not move: H' reported as a
# gap what only H could close. Both are the same distinction, drawn in two places.

_WAITS = {"gaps": [], "waiting": ["the root is verified -- rests on the HARD change "
                                  "to svc, which is H's"]}


@pytest.mark.parametrize("floor_green,goal,requests,expected", [
    (True, {"gaps": []}, _ASKS, "asking"),         # it only waited: say so
    (True, _WAITS, [], "asking"),                   # H' named what waits for H
    (True, {"gaps": []}, [], "blocked"),            # nothing visible waits: H reads why
    (True, _GAPS, _ASKS, "blocked"),                # a disputed gap: H decides
    (True, {"unavailable": "no key"}, _ASKS, "blocked"),
    (False, None, _ASKS, "blocked"),                # a red floor is not waiting
])
def test_blocked_is_asking_when_all_that_is_left_waits_for_h(floor_green, goal, requests,
                                                             expected):
    step = iteration.decide(1, 5, claimed="BLOCKED", floor_green=floor_green, goal=goal,
                            requests=requests, why="the store rule is H's")
    assert (step["next"], step["outcome"]) == ("stop", expected)
    if expected == "blocked":
        assert step["why"] == "the store rule is H's"
    else:
        assert step["why"].startswith("the intent author said BLOCKED, but nothing is "
                                      "missing that it could close")


def test_what_waits_for_h_is_not_sent_back_as_a_gap():
    step = iteration.decide(1, 5, claimed="DONE", floor_green=True, goal=_WAITS)
    assert (step["next"], step["outcome"]) == ("stop", "asking")
    assert _WAITS["waiting"][0] in step["why"]


def test_run_12_ends_asking_with_its_floor_on_record(graph_root):
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace(
        "code:", "decision_requests:\n- target: ARCHITECTURE.md\n"
                 "  proposal: log output goes to stderr\n  reason: nothing says where\ncode:"),
        encoding="utf-8")
    run = _Rounds(graph_root, [_GREEN], [{"gaps": [], "waiting": []}])
    assert run(blocked="5 requests, 1 waiver") == "asking"
    text = run.results[0]["text"]
    assert "claim=BLOCKED  floor=green" in text
    assert "asks H    util -> ARCHITECTURE.md: log output goes to stderr" in text


def test_the_goal_check_names_what_waits_apart_from_the_gaps(monkeypatch):
    answer = json.dumps({"summary": "s", "gaps": [], "waiting": ["w -- rests on svc"]})
    monkeypatch.setattr(reviewer, "_client", lambda *_: _client_answering(
        _Resp(answer, "tool_calls")))
    assert reviewer.check_goal("t", "f")["waiting"] == ["w -- rests on svc"]
    guide = " ".join(reviewer._GOAL_GUIDE.split())
    assert "WAITING, not a gap" in guide and "only burns a round" in guide
    assert "move it to `waiting`" in guide


def test_the_manual_does_not_send_a_waiting_run_into_blocked():
    manual = " ".join((REPO / "spec-growth-engine" / "ORCHESTRATOR.template.md")
                      .read_text(encoding="utf-8").split())
    assert "STOP NORMALLY: say what waits" in manual
    assert "Waiting for H is not being blocked" in manual


# ---- the goal check: a run's last word, without the run --------------------------

def _check(root, floor_result, goal_result=None, steps=None):
    asked = []

    def goal(r, task, fl, previous=(), key=None):
        asked.append(task)
        return goal_result
    # a floor is measured once per state of the project (rounds.measure): a
    # second check with another floor is a check of another state
    stamp = root / "work.txt"
    stamp.write_text(stamp.read_text() + "." if stamp.exists() else ".")
    result = rounds.check(str(root), "# Task", check_floor=lambda r: floor_result,
                          check_goal=goal,
                          progress=steps.append if steps is not None else None)
    return result, asked


def test_the_check_says_each_step_as_it_starts(graph_root):
    """It takes a while -- H' is a model call -- so it says what it is doing; on a
    red floor H' is not asked, and the second step is not announced."""
    steps = []
    _check(graph_root, _RED, steps=steps)
    assert steps == [rounds.CHECK_STEPS[0]]
    steps.clear()
    _check(graph_root, _GREEN, {"gaps": [], "waiting": [], "closed": [], "model": "m"},
           steps=steps)
    assert steps == list(rounds.CHECK_STEPS)


def test_the_check_on_a_red_floor_does_not_ask_h_prime(graph_root):
    result, asked = _check(graph_root, _RED)
    assert result["verdict"] == "red" and not asked
    assert "orphan code: svc/x.py" in result["failures"]
    assert rounds.check_text(result).startswith("CHECK     RED -- ")


@pytest.mark.parametrize("goal,verdict", [
    ({"gaps": ["no test for a--b"], "waiting": [], "closed": [], "model": "m"}, "gaps"),
    ({"gaps": [], "waiting": ["the root contract is H's"], "closed": [], "model": "m"},
     "asking"),
    ({"gaps": [], "waiting": [], "closed": ["a--b is tested"], "model": "m"}, "done"),
    ({"unavailable": "no key"}, "unchecked"),
])
def test_the_check_on_a_green_floor_is_h_primes_verdict(graph_root, goal, verdict):
    result, asked = _check(graph_root, _GREEN, goal)
    assert asked == ["# Task"] and result["verdict"] == verdict
    text = rounds.check_text(result)
    assert text.startswith(f"CHECK     {verdict.upper()} -- ")
    for gap in goal.get("gaps") or []:
        assert f"gap       {gap}" in text


def test_done_means_nothing_waits_not_even_a_pending_hard_change(graph_root):
    """A run stops `asking` only on a decision request; the check is H's own look,
    so ANYTHING waiting for H -- here a decision request -- keeps it from `done`."""
    spec = graph_root / "api" / "hello" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace(
        "\n---", "\ndecision_requests:\n  - {target: ARCHITECTURE.md, proposal: 'ADR: x.', "
                 "reason: y}\n---", 1), encoding="utf-8")
    result, _ = _check(graph_root, _GREEN, {"gaps": [], "waiting": [], "closed": [],
                                            "model": "m"})
    assert result["verdict"] == "asking"
    assert any("api.hello -> ARCHITECTURE.md" in r for r in result["requests"])


def test_cli_check_says_done_with_0_and_needs_a_goal(tmp_path, monkeypatch, capsys):
    import cli
    assert cli.main(["check", str(tmp_path)]) == 2                  # no GOAL.md
    (tmp_path / "GOAL.md").write_text("# Task", encoding="utf-8")
    verdicts = iter(["done", "gaps"])
    def check(root, task, progress=None):
        for step in rounds.CHECK_STEPS:
            progress(step)
        return {"verdict": next(verdicts), "why": "w", "failures": [], "gaps": [],
                "waiting": [], "closed": [], "summary": "", "requests": [], "model": ""}
    monkeypatch.setattr(rounds, "check", check)
    assert cli.main(["check", str(tmp_path)]) == 0
    assert cli.main(["check", str(tmp_path)]) == 1
    said = capsys.readouterr()
    assert "CHECK     GAPS -- w" in said.out
    assert "[2/2] H' reads GOAL.md against the result ..." in said.err   # it said so


def test_a_gap_says_where_it_sits_and_the_line_it_starts_on(graph_root):
    """H' quotes a few words from where a gap sits; the check looks them up, so
    the human can open the place -- and says so when the words are not there."""
    from agent import reviewer
    where = reviewer._where([{"gap": 1, "in": "api.hello", "quote": "greet prints hallo"},
                             {"gap": 1, "in": "util", "quote": "words that are not there"},
                             {"gap": 1, "in": "no.such.node", "quote": "x"},
                             {"gap": 7, "in": "util", "quote": "past the gaps"},
                             {"gap": "one", "in": "util"}, "not a dict"], gaps=1)
    assert [w["in"] for w in where] == ["api.hello", "util", "no.such.node"]
    goal = {"gaps": ["greet -- says hallo, the task wants hello"], "waiting": [],
            "closed": [], "model": "m", "where": where}
    result, _ = _check(graph_root, _GREEN, goal)
    assert [w["in"] for w in result["where"]] == ["api.hello", "util"]  # no file: dropped
    found, missing = result["where"]
    spec = (graph_root / "api" / "hello" / "SPEC.md").read_text(encoding="utf-8")
    assert "greet prints hallo" in spec.splitlines()[found["line"] - 1]
    text = rounds.check_text(result)
    assert (f'gap       greet -- says hallo, the task wants hello\n'
            f'  in      api.hello  line {found["line"]}  "greet prints hallo"') in text
    assert '  in      util  (not found verbatim)  "words that are not there"' in text
