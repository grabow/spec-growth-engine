"""A round is REPLAYED around every question H' is asked (rounds.py): the command
stops with ASK, a reviewer answers, the same command runs again. So a second
call must find what the first one measured -- these tests hold that.
graph_root: app > api > api.hello (depends_on util), util."""
import json

import pytest

import cli
import rounds
from agent import brief
from engine import accepted, parser

_GREEN = {"tests": {"passed": True, "text": "PASS  /w  (pytest): 3 passed in 0.5s\n"},
          "gate": {"passed": True, "text": "gate: PASS\n"}, "green": True, "requests": []}


def _goal(root, text="# Goal\n\n## What it must do\n\n- greets\n"):
    (root / "GOAL.md").write_text(text, encoding="utf-8")
    for name in ("AGENTS.md", "ORCHESTRATOR.md"):
        (root / name).write_text("# manual\n", encoding="utf-8")
    return root


def _log(root, action):
    path = root / ".sge" / "autonomy.jsonl"
    if not path.is_file():
        return []
    return [e for e in map(json.loads, path.read_text(encoding="utf-8").splitlines())
            if e.get("action") == action]


# ---- the stamp, and the floor measured once per state --------------------------

def test_the_stamp_changes_with_a_file_and_only_with_one_the_checks_could_see(graph_root):
    before = rounds.stamp(graph_root)
    (graph_root / ".sge").mkdir(exist_ok=True)
    (graph_root / ".sge" / "evidence.json").write_text("{}")       # the engine's own notes
    (graph_root / "api" / "__pycache__").mkdir()
    (graph_root / "api" / "__pycache__" / "x.pyc").write_text("x")  # build output
    (graph_root / ".venv").mkdir()
    (graph_root / ".venv" / "pyvenv.cfg").write_text("x")
    assert rounds.stamp(graph_root) == before
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text() + "\nA word more.\n")
    assert rounds.stamp(graph_root) != before


def test_the_floor_is_measured_once_per_state(graph_root):
    calls = []
    floor = lambda root: calls.append(1) or dict(_GREEN)         # noqa: E731
    first, stamp = rounds.measure(str(graph_root), floor)
    again, same = rounds.measure(str(graph_root), floor)
    assert len(calls) == 1 and again == first and same == stamp
    (graph_root / "util" / "new.py").write_text("x = 1\n")
    _third, other = rounds.measure(str(graph_root), floor)
    assert len(calls) == 2 and other != stamp


def test_what_a_test_run_leaves_behind_is_not_a_change(graph_root):
    """The stamp is taken AFTER the tests ran: a suite that writes a report into
    the project must not make every replay measure -- and ask -- again."""
    calls = []

    def floor(root):
        calls.append(1)
        (graph_root / "report.txt").write_text(f"run {len(calls)}")
        return dict(_GREEN)
    rounds.measure(str(graph_root), floor)
    rounds.measure(str(graph_root), floor)
    assert len(calls) == 1


# ---- a round, replayed -----------------------------------------------------------

def _round(root, n=1, **kw):
    return rounds.round_check(str(root), "the goal", n, 5,
                              check_floor=lambda r: dict(_GREEN), **kw)


def test_a_round_stops_for_h_prime_and_goes_on_when_it_has_answered(graph_root):
    with pytest.raises(brief.Ask) as asked:
        _round(graph_root)
    ask = asked.value
    assert ask.role == "reviewer" and "You are H'" in ask.path.read_text(encoding="utf-8")
    assert not _log(graph_root, "round"), "an unanswered round is not a measured one"
    ask.answer.write_text(json.dumps({"summary": "one thing is missing",
                                      "gaps": ["greets -- no test"]}), encoding="utf-8")
    result = _round(graph_root)
    assert result["step"]["next"] == "resume" and "greets -- no test" in result["resume"]
    assert "H' says   one thing is missing" in result["text"]


def test_asking_twice_about_the_same_state_measures_and_records_it_once(graph_root):
    floors = []
    kw = dict(check_floor=lambda r: floors.append(1) or dict(_GREEN),
              check_goal=lambda root, task, fl, previous=(), key=None:
                  {"gaps": [], "waiting": [], "model": "m"})
    one = rounds.round_check(str(graph_root), "the goal", 1, 5, **kw)
    two = rounds.round_check(str(graph_root), "the goal", 1, 5, **kw)
    assert one["step"] == two["step"] and one["step"]["outcome"] == "done"
    assert len(floors) == 1
    assert len(_log(graph_root, "round")) == 1 and len(_log(graph_root, "goal-checked")) == 1


def test_the_goal_check_is_bound_to_the_state_not_to_the_wording(graph_root, monkeypatch):
    """The facts carry a test run's timings. An answer given for this state must
    be found again although a second measurement would have printed others."""
    keys = []

    def check_goal(root, task, fl, previous=(), key=None):
        keys.append(key)
        return {"gaps": []}
    _round(graph_root, check_goal=check_goal)
    _round(graph_root, check_goal=check_goal)
    assert keys[0] and keys[0] == keys[1] and keys[0].startswith("goal-")
    (graph_root / "util" / "new.py").write_text("x = 1\n")      # the author worked
    _round(graph_root, 2, check_goal=check_goal)
    assert keys[2] != keys[0]


def test_a_new_run_does_not_inherit_the_last_run_s_gaps(graph_root):
    seen = []

    def check_goal(root, task, fl, previous=(), key=None):
        seen.append(list(previous))
        return {"gaps": ["a -- b"]}
    _round(graph_root, 3, check_goal=check_goal)           # some earlier run's third round
    rounds.start(str(graph_root))
    (graph_root / "util" / "new.py").write_text("x = 1\n")
    _round(graph_root, 1, check_goal=check_goal)
    assert seen == [[], []]


# ---- the same, through the command ------------------------------------------------

def _answer(capsys, data):
    """What a reviewer does: read where the answer goes, and write it."""
    out = capsys.readouterr().out
    assert out.startswith("ASK "), out
    [line] = [ln for ln in out.splitlines() if "It writes its answer to " in ln]
    path = line.split("It writes its answer to ", 1)[1].strip()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data if isinstance(data, str) else json.dumps(data))
    return out


def test_check_asks_h_prime_and_run_again_says_the_verdict(graph_root, capsys):
    _goal(graph_root)
    argv = ["check", str(graph_root)]
    assert cli.main(argv) == 3
    said = _answer(capsys, {"summary": "all there", "gaps": []})
    assert "ASK reviewer " in said and "Read " in said and "and do what it says." in said
    assert f"THEN run the same command again:  check {graph_root}" in said
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert out.startswith("CHECK     DONE") and "checked   by H' (reviewer subagent)" in out


def test_a_run_through_the_command_two_rounds_to_done(graph_root, capsys):
    _goal(graph_root)
    root = str(graph_root)
    assert cli.main(["round", root, "--start", "--of", "3"]) == 0
    assert "ready: round 1 of at most 3" in capsys.readouterr().out
    one = ["round", root, "--n", "1", "--of", "3"]
    assert cli.main(one) == 3
    _answer(capsys, {"summary": "s", "gaps": ["greets -- no test exercises it"]})
    assert cli.main(one) == 4                                   # back to work
    out = capsys.readouterr().out
    assert "ROUND 1/3   claim=DONE  floor=green  gaps=1  -> resume" in out
    assert "NEXT -- the run is not over:" in out and "ROUND 2 of at most 3" in out
    (graph_root / "api" / "hello" / "test_hello.py").write_text("def test_greets():\n    pass\n")
    two = ["round", root, "--n", "2", "--of", "3"]
    assert cli.main(two) == 3
    brief_text = _answer(capsys, {"summary": "met", "gaps": [],
                                  "closed": ["greets -- no test exercises it"]})
    assert "ASK reviewer" in brief_text
    assert cli.main(two) == 0
    out = capsys.readouterr().out
    assert "RUN DONE after 2 round(s)" in out
    assert "closed    greets -- no test exercises it" in out
    assert "after     decide    the delegation is off" in out


def test_the_reviewer_is_reminded_of_its_gaps_in_the_next_round_s_brief(graph_root, capsys):
    _goal(graph_root)
    root = str(graph_root)
    cli.main(["round", root, "--n", "1"])
    _answer(capsys, {"summary": "s", "gaps": ["greets -- no test exercises it"]})
    cli.main(["round", root, "--n", "1"])
    capsys.readouterr()
    (graph_root / "util" / "new.py").write_text("x = 1\n")
    assert cli.main(["round", root, "--n", "2"]) == 3
    out = capsys.readouterr().out
    path = out.split()[2]
    text = open(path, encoding="utf-8").read()
    assert "GAPS YOU NAMED AFTER THE PREVIOUS ROUND" in text
    assert "- greets -- no test exercises it" in text


def test_a_red_floor_asks_nobody(ts_root, capsys):
    # ts_root: checkout imports util without declaring it -> the gate blocks
    _goal(ts_root)
    assert cli.main(["round", str(ts_root), "--n", "1"]) == 4
    out = capsys.readouterr().out
    assert "floor=RED" in out and "checkout -> util" in out and "ASK" not in out


def test_after_a_run_h_prime_briefs_what_waits_for_h(graph_root, capsys):
    """The homework for H: a pending HARD change gets its brief when the run ends
    -- one more ASK, and the same command again."""
    _goal(graph_root)
    accepted.accept_all(parser.load_nodes(graph_root), graph_root, by="setup")
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("log()", "write(line)"))
    argv = ["round", str(graph_root), "--n", "1"]
    assert cli.main(argv) == 3
    _answer(capsys, {"summary": "s", "gaps": [], "waiting": []})
    assert cli.main(argv) == 3                                   # now the brief
    said = _answer(capsys, {"recommendation": "reject", "confidence": 0.8,
                            "summary": "it breaks api.hello", "risks": [], "alternatives": []})
    assert "ASK reviewer" in said
    cli.main(argv)
    out = capsys.readouterr().out
    assert "prepared util: H' recommends REJECT (0.80)" in out
    # a pending HARD change ends no run (it is no question the work rests on),
    # but the run's last word names it: it is H's
    assert "pending   HARD     util -> " in out
    assert "1 item(s) wait for H's decision" in out
    cli.main(["pending", str(graph_root)])
    assert "H' recommends: REJECT" in capsys.readouterr().out
