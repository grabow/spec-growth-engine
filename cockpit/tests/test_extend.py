"""After a run: the chain's rule, and extending the goal (extend.py)."""
import json

import pytest

import extend
from agent import planner
from extend import Chosen


# ---- the chain's rule --------------------------------------------------------

def test_a_question_comes_before_a_met_goal():
    """A graph resting on an unanswered question is not finished, however green."""
    nxt = extend.after_run("done", pending=2)
    assert (nxt.action, nxt.pending) == ("ask", 2)
    assert "2 request(s)" in nxt.why


def test_what_h_prime_decided_is_asked_about_too():
    nxt = extend.after_run("done", review=3)
    assert nxt.action == "ask" and "in your place" in nxt.why


def test_a_met_goal_offers_to_grow():
    assert extend.after_run("done").action == "extend"


def test_asking_with_nothing_pending_still_offers_to_grow():
    """The question was answered while the run ended: nothing to ask about."""
    nxt = extend.after_run("asking", pending=0)
    assert nxt.action == "extend"


@pytest.mark.parametrize("outcome", ["error", "blocked", "stalled", "limit", "unchecked"])
def test_a_run_that_did_not_finish_stops_the_chain(outcome):
    nxt = extend.after_run(outcome)
    assert nxt.action == "stop" and nxt.why


def test_a_question_is_asked_even_when_the_run_failed():
    """The failure is H's to read, but an open question is H's to answer first."""
    assert extend.after_run("error", pending=1).action == "ask"


# ---- what P gets to read -----------------------------------------------------

def _project(root):
    (root / "GOAL.md").write_text("# Task\n\n## What it must do\n\n- counts words\n",
                                  encoding="utf-8")
    (root / "SPEC.md").write_text(
        "---\nid: svc\nparent: null\nkind: container\ncontract: {purpose: x}\n"
        "code: []\nstatus: specd\n---\n# svc\n", encoding="utf-8")
    (root / "words").mkdir()
    (root / "words" / "SPEC.md").write_text(
        "---\nid: svc.words\nparent: svc\nkind: component\n"
        "contract: {purpose: y, provides: ['words(text) -> list[str]']}\n"
        "code: []\nstatus: implemented\n---\n# words\n", encoding="utf-8")
    return root


def test_facts_read_the_goal_and_what_the_contracts_promise(tmp_path):
    seen = extend.facts(_project(tmp_path))
    assert "counts words" in seen["task"]
    assert seen["provides"] == ["svc.words: words(text) -> list[str]"]


def test_facts_show_p_the_whole_contract_not_only_provides(tmp_path):
    """The Pong score display stood in an invariant; P never saw it, and proposed
    the scoreboard as missing."""
    root = _project(tmp_path)
    spec = root / "words" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace(
        "provides: ['words(text) -> list[str]']",
        "provides: ['words(text) -> list[str]'], invariants: ['the count is shown'], "
        "acceptance_criteria: ['an empty text gives 0']"), encoding="utf-8")
    assert extend.facts(root)["provides"] == [
        "svc.words: words(text) -> list[str]",
        "svc.words (always): the count is shown",
        "svc.words (accepted when): an empty text gives 0"]


def test_facts_survive_a_directory_that_is_no_project(tmp_path):
    seen = extend.facts(tmp_path)
    assert seen == {"task": "", "provides": []}


def test_suggest_passes_the_facts_on_and_returns_what_p_proposed(tmp_path):
    _project(tmp_path)
    seen = {}

    class FakePlanner:
        @staticmethod
        def propose_extensions(task, provides, model=None):
            seen.update(task=task, provides=provides)
            return [{"title": "count sentences", "why": "w", "must_do": ["x"], "always": []}]

    out = extend.suggest(tmp_path, FakePlanner)
    assert out[0]["title"] == "count sentences"
    assert "counts words" in seen["task"] and seen["provides"][0].startswith("svc.words")


def test_suggest_turns_an_unusable_answer_into_no_proposals(tmp_path):
    class FakePlanner:
        @staticmethod
        def propose_extensions(task, provides, model=None):
            return None

    assert extend.suggest(tmp_path, FakePlanner) == []


# ---- writing the extended goal ----------------------------------------------

def test_an_extension_is_appended_and_the_old_goal_kept(tmp_path):
    _project(tmp_path)
    extend.apply(tmp_path, Chosen(title="sentences", must_do=["counts sentences"]))
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert "- counts words" in text          # a promise is not withdrawn
    assert "- counts sentences" in text
    assert text.index("counts words") < text.index("counts sentences")


def test_plan_writes_nothing(tmp_path):
    _project(tmp_path)
    before = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    extend.plan(tmp_path, Chosen(must_do=["counts sentences"]))
    assert (tmp_path / "GOAL.md").read_text(encoding="utf-8") == before


def test_bullets_are_not_double_dashed(tmp_path):
    _project(tmp_path)
    extend.apply(tmp_path, Chosen(must_do=["- already a bullet"]))
    assert "- - already" not in (tmp_path / "GOAL.md").read_text(encoding="utf-8")


def test_always_lines_land_in_their_own_section(tmp_path):
    _project(tmp_path)
    extend.apply(tmp_path, Chosen(must_do=["x"], always=["stays offline"]))
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert extend.ALWAYS in text
    assert text.index("stays offline") > text.index(extend.ALWAYS)


def test_a_section_that_follows_is_left_intact(tmp_path):
    (tmp_path / "GOAL.md").write_text(
        "# Task\n\n## What it must do\n\n- counts words\n\n## Out of scope\n\n- a GUI\n",
        encoding="utf-8")
    extend.apply(tmp_path, Chosen(must_do=["counts sentences"]))
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert "## Out of scope\n\n- a GUI" in text
    assert text.index("counts sentences") < text.index("## Out of scope")


def test_the_brand_new_placeholder_does_not_outlive_the_first_extension(tmp_path):
    (tmp_path / "GOAL.md").write_text("# Task\n\n## What it must do\n\n- TODO\n",
                                      encoding="utf-8")
    extend.apply(tmp_path, Chosen(must_do=["counts words"]))
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert "- TODO" not in text and "- counts words" in text


def test_several_extensions_at_once_all_land(tmp_path):
    _project(tmp_path)
    extend.apply(tmp_path, [Chosen(must_do=["a"]), Chosen(must_do=["b"])])
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert "- a" in text and "- b" in text


def test_an_extension_with_nothing_in_it_changes_nothing(tmp_path):
    _project(tmp_path)
    before = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    extend.apply(tmp_path, Chosen(title="empty", must_do=[], always=[]))
    assert (tmp_path / "GOAL.md").read_text(encoding="utf-8") == before


def test_the_blank_line_before_the_next_heading_survives(tmp_path):
    """Found on the first real extension: the bullets ran straight into
    `## Done means`, because the section's trailing blank line was stripped."""
    (tmp_path / "GOAL.md").write_text(
        "# Task\n\n## What it must do\n\n- counts words\n\n## Done means\n\n- green\n",
        encoding="utf-8")
    extend.apply(tmp_path, Chosen(must_do=["counts sentences"]))
    text = (tmp_path / "GOAL.md").read_text(encoding="utf-8")
    assert "- counts sentences\n\n## Done means" in text, repr(text)


# P's real answer, not a stand-in for propose_extensions: the steps come back as
# OBJECTS, and a decoder that made them strings once dropped every one of them.
_STEP = {"title": "Score readouts", "why": "the score is not on screen",
         "must_do": ["each side's score is drawn"], "always": []}


@pytest.mark.parametrize("sent", [
    [_STEP],
    json.dumps([_STEP]),                                    # an array inside a string
], ids=["array", "json-string"])
def test_p_s_steps_survive_the_decoding(monkeypatch, sent):
    monkeypatch.setattr(planner, "_client", lambda role: object())
    monkeypatch.setattr(planner, "_call_tool",
                        lambda *a, **k: ({"extensions": sent}, "tool_calls"))
    got = planner.propose_extensions("# Task", ["a game"])
    assert got == [{"title": "Score readouts", "why": "the score is not on screen",
                    "must_do": ["each side's score is drawn"], "always": []}]


def test_a_step_with_nothing_observable_is_dropped(monkeypatch):
    empty = dict(_STEP, must_do=[])
    monkeypatch.setattr(planner, "_client", lambda role: object())
    monkeypatch.setattr(planner, "_call_tool",
                        lambda *a, **k: ({"extensions": [empty, "noise"]}, "tool_calls"))
    assert planner.propose_extensions("# Task") is None
