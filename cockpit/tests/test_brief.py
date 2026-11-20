"""How a role that needs a model is reached (agent/brief.py): a brief for a fresh
agent of the harness, and the same call again once it has answered."""
import json
import os
import time

import pytest

from agent import brief

TOOL = {"type": "function", "function": {
    "name": "emit_verdict", "description": "d",
    "parameters": {"type": "object", "required": ["verdict"],
                   "properties": {"verdict": {"type": "string"}}}}}


@pytest.fixture(autouse=True)
def _here(tmp_path):
    brief.use(tmp_path)
    yield
    brief.use(".")


def _asked(prompt="the question", role="reviewer", **kw):
    with pytest.raises(brief.Ask) as caught:
        brief._call_tool(brief._client(role), TOOL, prompt, **kw)
    return caught.value


def test_a_question_becomes_a_brief_and_stops_the_call(tmp_path):
    ask = _asked()
    assert ask.role == "reviewer" and ask.path.parent == tmp_path / ".sge" / "briefs"
    text = ask.path.read_text(encoding="utf-8")
    assert text.startswith("the question")
    assert "write that call's arguments as ONE JSON object" in text
    assert str(ask.answer) in text and '"verdict"' in text      # where, and which fields
    assert "Do not create, change or delete any other file" in text
    assert not ask.answer.exists()


def test_the_same_call_again_finds_the_answer(tmp_path):
    ask = _asked()
    ask.answer.write_text(json.dumps({"verdict": "approve"}), encoding="utf-8")
    assert brief._call_tool("reviewer", TOOL, "the question") == ({"verdict": "approve"}, "stop")


@pytest.mark.parametrize("written", [
    '```json\n{"verdict": "approve"}\n```',          # a fence around it
    "verdict: approve\n",                             # YAML, which JSON is a subset of
])
def test_an_answer_is_read_however_a_role_wrote_the_mapping(written):
    _asked().answer.write_text(written, encoding="utf-8")
    assert brief._call_tool("reviewer", TOOL, "the question")[0] == {"verdict": "approve"}


def test_an_answer_that_is_no_mapping_is_asked_for_again():
    ask = _asked()
    ask.answer.write_text("I approve of this.", encoding="utf-8")
    again = _asked()
    assert not ask.answer.exists(), "the unusable answer must not be found a second time"
    assert "not a JSON object" in again.why


def test_an_answer_that_leaves_out_a_required_field_is_asked_for_again():
    """The form is the engine's to hold: a provider's function call did, a file
    does not."""
    ask = _asked()
    ask.answer.write_text('{"confidence": 0.9}', encoding="utf-8")
    again = _asked()
    assert not ask.answer.exists()
    assert "lacked the required field(s) verdict" in again.why


def test_an_answer_its_caller_cannot_use_can_be_discarded():
    ask = _asked()
    ask.answer.write_text('{"verdict": "perhaps"}', encoding="utf-8")
    brief._call_tool("reviewer", TOOL, "the question")
    brief.discard_last()
    assert not ask.answer.exists()
    _asked()                                          # asked again, not answered again


def test_an_answer_is_never_applied_to_a_state_it_was_not_given_for():
    """The key is the question as asked. A project that changed in between asks
    a different question, and the old answer is not its answer."""
    _asked("the spec says A").answer.write_text('{"verdict": "approve"}', encoding="utf-8")
    other = _asked("the spec says B")
    assert not other.answer.exists()
    assert brief._call_tool("reviewer", TOOL, "the spec says A")[0] == {"verdict": "approve"}


def test_a_caller_may_bind_the_answer_to_something_better_than_the_wording():
    """The goal check's facts carry a test run's timings: no two runs print the
    same, so its answer is bound to the state the floor was measured on."""
    ask = _asked("85 passed in 1.03s", key="goal-abc")
    ask.answer.write_text('{"verdict": "approve"}', encoding="utf-8")
    assert brief._call_tool("reviewer", TOOL, "85 passed in 0.97s",
                            key="goal-abc")[0] == {"verdict": "approve"}


def test_two_roles_asked_the_same_thing_do_not_share_an_answer():
    _asked(role="reviewer").answer.write_text('{"verdict": "approve"}', encoding="utf-8")
    assert not _asked(role="planner").answer.exists()


def test_only_the_three_roles_can_be_asked():
    with pytest.raises(ValueError, match="unknown role"):
        brief._client("intent")


def test_work_is_asked_for_once_and_its_report_is_consumed():
    """C's report on a node: coding the same node again is a new piece of work,
    even with the same spec -- so the answer does not outlive its reading."""
    with pytest.raises(brief.Ask) as first:
        brief.ask_text("coder", "code-api.hello", "implement it", what="a short report")
    text = first.value.path.read_text(encoding="utf-8")
    assert "write a short report to the file" in text and str(first.value.answer) in text
    assert not brief.answered("coder", "code-api.hello")
    first.value.answer.write_text("done: 3 tests pass", encoding="utf-8")
    assert brief.answered("coder", "code-api.hello")
    assert brief.ask_text("coder", "code-api.hello", "implement it") == "done: 3 tests pass"
    with pytest.raises(brief.Ask):
        brief.ask_text("coder", "code-api.hello", "implement it")


def test_a_role_can_be_played_in_process():
    """An object that answers the question itself: no brief, no second call."""
    class Deputy:
        @staticmethod
        def answer(tool, prompt):
            return {"verdict": prompt.upper()}
    assert brief._call_tool(Deputy, TOOL, "approve") == ({"verdict": "APPROVE"}, "stop")
    assert not brief.directory().exists()


def test_briefs_nobody_touched_for_days_are_cleared_away():
    old = _asked("an old question")
    stale = time.time() - (brief.KEEP_DAYS + 1) * 86400
    os.utime(old.path, (stale, stale))
    _asked("a new question")
    assert not old.path.exists()


def test_who_played_a_role_is_what_the_engine_can_know():
    assert brief.planner_model() == "planner subagent"
    assert brief.reviewer_model() == "reviewer subagent"
