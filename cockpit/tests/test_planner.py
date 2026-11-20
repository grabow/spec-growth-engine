"""Pure helpers of the planner (no network / no API key needed)."""
import json

import pytest

from agent import planner
from tests.test_assist import _client_answering, _Resp


def test_clean_deps_removes_parent_and_self_and_dups():
    out = planner._clean_deps(["util", "api", "api.hello", "util"], "api.hello", "api")
    assert out == ["util"]  # parent (api) and self removed, dedup


def test_clean_deps_handles_none():
    assert planner._clean_deps(None, "x", "y") == []


def test_clean_code_only_for_code_owning_kinds():
    assert planner._clean_code(["*.py"], "component") == ["*.py"]
    assert planner._clean_code(["*.py"], "code") == []      # not a node kind
    assert planner._clean_code(["*.py"], "container") == []
    assert planner._clean_code(["*.py"], "system") == []


def test_clean_code_keeps_globs_drops_nonstrings_and_dups():
    out = planner._clean_code(["src/**/*.py", "", 123, "src/**/*.py", "a.py"], "component")
    assert out == ["src/**/*.py", "a.py"]  # '**' allowed; non-strings + dups removed


def test_spec_tool_design_exposes_approach_and_verification():
    # the Draft button can only emit fields the tool schema declares
    design_props = (
        planner.SPEC_TOOL["function"]["parameters"]["properties"]["design"]["properties"]
    )
    assert set(design_props) == {"approach", "verification"}
    assert design_props["verification"]["type"] == "array"
    assert design_props["verification"]["items"]["type"] == "string"


def _fake_client(arguments: dict):
    """P, played in-process: it answers with `arguments`."""
    return _client_answering(_Resp(json.dumps(arguments)))


def test_revise_preserves_status_and_identity(monkeypatch):
    current = (
        "---\nid: cli.x\nparent: cli\nkind: component\n"
        "contract:\n  provides:\n  - foo()\n"
        "code:\n- cli/x/**\nstatus: implemented\n---\n\nbody\n"
    )
    monkeypatch.setattr(planner, "_client", lambda *_: _fake_client({
        "contract": {"provides": ["foo()", "bar()"]},
        "design": {"approach": "a", "verification": ["unit test for foo"]},
        "depends_on": [], "code": ["cli/x/**"], "body": "new body",
    }))
    out = planner.revise_spec(current, "add bar()")
    assert "status: implemented" in out          # PRESERVED, not reset to specd
    assert "id: cli.x" in out and "kind: component" in out
    assert "bar()" in out                         # the change applied
    assert "cli/x/**" in out                      # untouched field carried through


def test_revise_keeps_status_specd_when_absent(monkeypatch):
    current = "---\nid: a\nparent: null\nkind: system\n---\n\nb\n"
    monkeypatch.setattr(planner, "_client", lambda *_: _fake_client({"contract": {}}))
    out = planner.revise_spec(current, "tweak")
    assert "status: specd" in out                 # default when the source had none


# ---- an answer that is no spec ---------------------------------------------------

_CURRENT = "---\nid: api.r\nparent: api\nkind: component\nstatus: implemented\n---\n\nr\n"


def _draft():
    return planner.draft_spec("refund a payment", "api.r", "api", "component")


def _revise():
    return planner.revise_spec(_CURRENT, "add refund(id)")


@pytest.mark.parametrize("call", [_draft, _revise])
def test_an_answer_without_a_spec_is_unavailable_with_the_reason(monkeypatch, call):
    monkeypatch.setattr(planner, "_client", lambda *_: _client_answering(_Resp(None, "stop")))
    with pytest.raises(RuntimeError, match="without a spec"):
        call()
