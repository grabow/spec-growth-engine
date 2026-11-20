"""The engine's commands as a HARNESS reaches them (the plugin's skills): a role
that needs a model is asked through a brief -- the command stops with ASK and is
run again -- and H answers a waiver or a decision request without the cockpit's
window. The round itself is in test_rounds.py.
graph_root: app > api > api.hello (depends_on util), util."""
import json

import frontmatter

import cli
from engine import intents
from tests.conftest import write_spec


def _goal(root, text="# Goal\n\n## What it must do\n\n- greets\n"):
    (root / "GOAL.md").write_text(text, encoding="utf-8")
    return root


def _asked(capsys):
    """(role, brief path, answer path) of the ASK a command just printed."""
    out = capsys.readouterr().out
    first = out.splitlines()[0].split()
    assert first[0] == "ASK", out
    [line] = [ln for ln in out.splitlines() if "It writes its answer to " in ln]
    return first[1], first[2], line.split("It writes its answer to ", 1)[1].strip()


def _write(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data if isinstance(data, str) else json.dumps(data))


# ---- P: a draft is two calls of the same command -------------------------------

_STORE = {"contract": {"provides": ["keep(item)"], "acceptance_criteria": ["an item kept "
          "is there after a restart"]}, "depends_on": [], "code": ["api/store/*.py"],
          "body": "Keeps items."}


def test_draft_asks_the_planner_and_writes_the_spec_when_it_has_answered(graph_root, capsys):
    argv = ["draft", str(graph_root), "api.store", "--parent", "api",
            "--intent", "keep items for later"]
    assert cli.main(argv) == 3
    role, brief, answer = _asked(capsys)
    assert role == "planner"
    text = open(brief, encoding="utf-8").read()
    assert "keep items for later" in text                  # the intent, as written
    assert "emit_spec" in text and '"contract"' in text    # the form P fills in
    spec = graph_root / "api" / "store" / "SPEC.md"
    assert not spec.exists(), "nothing is written before P answered"
    _write(answer, _STORE)
    assert cli.main(argv) == 0
    meta = frontmatter.loads(spec.read_text(encoding="utf-8")).metadata
    assert meta["id"] == "api.store" and meta["parent"] == "api"     # the engine's, not P's
    assert meta["contract"]["provides"] == ["keep(item)"] and meta["status"] == "specd"
    assert "drafted api.store" in capsys.readouterr().out
    [step] = intents.history(graph_root, "api.store")
    assert (step["action"], step["intent"], step["by"]) == (
        "drafted", "keep items for later", "planner subagent")


def test_a_planner_s_answer_for_another_intent_is_not_used(graph_root, capsys):
    """The answer belongs to the question: the same node asked for with other
    words is another question, and P is asked again."""
    base = ["draft", str(graph_root), "api.store", "--parent", "api", "--intent"]
    cli.main(base + ["keep items for later"])
    _write(_asked(capsys)[2], _STORE)
    assert cli.main(base + ["count the visitors"]) == 3
    assert not (graph_root / "api" / "store" / "SPEC.md").exists()


def test_revise_goes_the_same_way(graph_root, capsys):
    argv = ["revise", str(graph_root), "util", "--change", "add flush()"]
    assert cli.main(argv) == 3
    role, brief, answer = _asked(capsys)
    assert role == "planner" and "add flush()" in open(brief, encoding="utf-8").read()
    _write(answer, {"contract": {"provides": ["log()", "flush()"]},
                    "change_note": "flush() is new; nothing else changes"})
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "revised util" in out and "P's note: flush() is new" in out
    assert "flush()" in (graph_root / "util" / "SPEC.md").read_text(encoding="utf-8")


# ---- C: work is asked for once, and its report is its record --------------------

def test_code_asks_the_coder_and_records_its_report(graph_root, capsys):
    argv = ["code", str(graph_root), "api.hello", "--instruction", "keep it small"]
    assert cli.main(argv) == 3
    role, brief, answer = _asked(capsys)
    assert role == "coder"
    text = open(brief, encoding="utf-8").read()
    assert "You are C, the coder" in text and "Target node: api.hello" in text
    assert "INSTRUCTION FROM THE INTENT AUTHOR\nkeep it small" in text
    assert "greet()" in text                               # the bundle: the node's contract
    _write(answer, "changed api/hello/hello.py; `uv run pytest`: 3 passed")
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "3 passed" in out and "C's word is not the check" in out
    [log] = (graph_root / ".sge" / "code").glob("api.hello-*.log")
    assert "3 passed" in log.read_text(encoding="utf-8")
    assert cli.main(argv) == 3, "coding the node again is a new piece of work"


def test_code_refuses_a_node_that_does_not_exist(graph_root, capsys):
    assert cli.main(["code", str(graph_root), "api.nothing"]) == 2
    assert "no node 'api.nothing'" in capsys.readouterr().err


# ---- what a met goal could become next -------------------------------------------

def test_extend_has_p_propose_and_h_s_choice_is_appended(graph_root, capsys):
    _goal(graph_root)
    assert cli.main(["extend", str(graph_root)]) == 3
    role, brief, answer = _asked(capsys)
    assert role == "planner"
    text = open(brief, encoding="utf-8").read()
    assert "- greets" in text and "api.hello: greet()" in text      # the goal, and what is there
    _write(answer, {"extensions": [{"title": "Say goodbye", "why": "it only greets",
                                    "must_do": ["`bye NAME` prints a farewell"]}]})
    assert cli.main(["extend", str(graph_root)]) == 0
    out = capsys.readouterr().out
    assert "1. Say goodbye  --  it only greets" in out and "must    `bye NAME`" in out
    assert "farewell" not in (graph_root / "GOAL.md").read_text(), "it proposes, it never writes"
    assert cli.main(["extend", str(graph_root), "--must", "`bye NAME` prints a farewell",
                     "--always", "no output without a name"]) == 0
    goal = (graph_root / "GOAL.md").read_text(encoding="utf-8")
    assert "- greets\n- `bye NAME` prints a farewell" in goal
    assert "## What must always be true\n\n- no output without a name" in goal


# ---- the gate asks nobody ----------------------------------------------------------

def test_the_commands_that_check_never_ask(graph_root, capsys):
    for command in ("validate", "drift", "gate", "test", "pending"):
        assert cli.main([command, str(graph_root)]) in (0, 1), command
    assert "ASK" not in capsys.readouterr().out
    assert not (graph_root / ".sge" / "briefs").exists()


# ---- answer -------------------------------------------------------------------

def _ask(root, target="ARCHITECTURE.md"):
    write_spec(root / "api" / "hello", id="api.hello", parent="api", kind="component",
               contract={"provides": ["greet()"], "invariants": ["prints hallo"],
                         "acceptance_criteria": ["greet prints hallo"]},
               depends_on=["util"], code=["api/hello/*.py"],
               decision_requests=[{"target": target, "proposal": "ADR: greetings are German.",
                                   "reason": "the examples are"}])


def test_pending_says_how_to_answer_without_a_window(graph_root, capsys):
    _ask(graph_root)
    cli.main(["pending", str(graph_root)])
    assert "answer ROOT decision api.hello --index 0 accept | reject" in capsys.readouterr().out


def test_accepting_a_decision_records_the_adr_and_removes_the_request(graph_root, capsys):
    _ask(graph_root)
    assert cli.main(["answer", str(graph_root), "decision", "api.hello", "accept",
                     "--index", "0"]) == 0
    assert "greetings are German." in (graph_root / "ARCHITECTURE.md").read_text()
    cli.main(["pending", str(graph_root)])
    assert "DECISION requested" not in capsys.readouterr().out


def test_rejecting_a_decision_is_recorded_unless_told_otherwise(graph_root):
    _ask(graph_root)
    assert cli.main(["answer", str(graph_root), "decision", "api.hello", "reject",
                     "--index", "0", "--no-record"]) == 0
    assert "German" not in (graph_root / "ARCHITECTURE.md").read_text()


def test_a_request_about_a_node_is_not_accepted_into_its_contract(graph_root, capsys):
    """Prose is never merged into a contract: H changes the target, then `resolved`."""
    _ask(graph_root, target="util")
    assert cli.main(["answer", str(graph_root), "decision", "api.hello", "accept",
                     "--index", "0"]) == 2
    assert "edit that contract" in capsys.readouterr().err
    assert cli.main(["answer", str(graph_root), "decision", "api.hello", "resolved",
                     "--index", "0"]) == 0


def test_an_answer_to_a_request_that_is_not_there_is_refused(graph_root, capsys):
    assert cli.main(["answer", str(graph_root), "decision", "api.hello", "accept",
                     "--index", "0"]) == 2
    assert "no decision request #0" in capsys.readouterr().err


def test_a_waiver_is_granted_with_an_end_or_rejected(graph_root, capsys):
    def request():
        write_spec(graph_root / "util", id="util", parent="app", kind="component",
                   contract={"provides": ["helper()"]}, code=["util/*.py"],
                   waiver={"state": "requested", "kind": "frontier-stub",
                           "reason": "the mail server is not there yet"})
    request()
    assert cli.main(["answer", str(graph_root), "waiver", "util", "grant"]) == 2
    assert "--expires" in capsys.readouterr().err
    assert cli.main(["answer", str(graph_root), "waiver", "util", "grant",
                     "--expires", "2999-01-01", "--by", "ada"]) == 0
    spec = (graph_root / "util" / "SPEC.md").read_text()
    assert "state: granted" in spec and "owner: ada" in spec
    request()
    assert cli.main(["answer", str(graph_root), "waiver", "util", "reject"]) == 0
    assert "waiver" not in (graph_root / "util" / "SPEC.md").read_text()


# ---- an answer nobody can use is not found a second time ---------------------------

def test_a_planner_s_answer_that_is_not_the_form_is_asked_for_again(graph_root, capsys):
    argv = ["draft", str(graph_root), "api.store", "--parent", "api", "--intent", "keep items"]
    cli.main(argv)
    _write(_asked(capsys)[2], {"body": "I would rather discuss this."})    # no contract
    assert cli.main(argv) == 3
    out = capsys.readouterr().out
    assert "the answer lacked the required field(s) contract" in out
    assert not (graph_root / "api" / "store" / "SPEC.md").exists()
    _write([ln.split("It writes its answer to ", 1)[1].strip() for ln in out.splitlines()
            if "It writes its answer to " in ln][0], _STORE)
    assert cli.main(argv) == 0


def test_a_goal_check_that_is_not_the_form_does_not_read_as_no_gap(graph_root, capsys):
    """A verdict without its `gaps` is no verdict. It once read as "the reviewer
    found nothing", and a run ended DONE on an answer that said nothing."""
    for name in ("GOAL.md", "AGENTS.md", "ORCHESTRATOR.md"):
        (graph_root / name).write_text("# x\n", encoding="utf-8")
    argv = ["round", str(graph_root), "--n", "1"]
    cli.main(argv)
    _write(_asked(capsys)[2], {"verdict": "fine by me"})
    assert cli.main(argv) == 3
    out = capsys.readouterr().out
    assert "ASK reviewer" in out and "lacked the required field(s) summary, gaps" in out
    assert "RUN DONE" not in out


def test_a_spec_the_engine_cannot_build_from_is_discarded_and_asked_for_again(graph_root,
                                                                              capsys,
                                                                              monkeypatch):
    """The form was kept, the content is still no spec: the answer goes, so the
    same command does not fail on it for ever."""
    from agent import planner
    argv = ["draft", str(graph_root), "api.store", "--parent", "api", "--intent", "keep items"]
    cli.main(argv)
    _write(_asked(capsys)[2], _STORE)
    real = planner.draft_spec
    monkeypatch.setattr(planner, "draft_spec", lambda *a, **k: (real(*a, **k), (_ for _ in ())
                        .throw(RuntimeError("P answered without a spec")))[1])
    assert cli.main(argv) == 2
    assert "P's answer could not be used" in capsys.readouterr().err
    monkeypatch.setattr(planner, "draft_spec", real)
    assert cli.main(argv) == 3, "the unusable answer must not be found again"


# ---- which model H asked for, beside the role -------------------------------------

def test_the_log_names_the_model_h_asked_for(graph_root, capsys):
    """The engine cannot see which model a harness gave a subagent; it can note
    which one H asked for (`/sge:run reviewer=opus`)."""
    assert cli.main(["roles", str(graph_root), "planner=fable", "reviewer=opus"]) == 0
    out = capsys.readouterr().out
    assert "planner   fable" in out and "reviewer  opus" in out and "coder     (not named" in out
    argv = ["draft", str(graph_root), "api.store", "--parent", "api", "--intent", "keep items"]
    cli.main(argv)
    _write(_asked(capsys)[2], _STORE)
    cli.main(argv)
    [step] = intents.history(graph_root, "api.store")
    assert step["by"] == "planner subagent (asked for: fable)"
    capsys.readouterr()
    assert cli.main(["roles", str(graph_root), "--clear"]) == 0
    assert "fable" not in capsys.readouterr().out
    assert not (graph_root / ".sge" / "roles.json").exists()


def test_only_a_role_that_is_asked_can_be_given_a_model(graph_root, capsys):
    assert cli.main(["roles", str(graph_root), "intent=opus"]) == 2
    assert "not a role that is asked: intent" in capsys.readouterr().err
    assert cli.main(["roles", str(graph_root), "opus"]) == 2
    assert "is not role=model" in capsys.readouterr().err
