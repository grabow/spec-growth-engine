"""A slice is coded by one coder from one brief, and briefs stay lean.

Run on an adopted project (one PR over four directory nodes): coded node by
node, four coders each met a half-built state and ran the whole suite; a
coder brief copied 21 000 lines of code, planner briefs 1 500 bare names; a
coder broke a SPEC.md's YAML and the engine only said "no node".
"""
import json
from pathlib import Path

import frontmatter

import cli
from agent import coder, planner
from engine import context, parser
from tests.conftest import write_spec
from tests.test_assist import _Resp, _client_answering

_NAMES = [f"pkg/mod.py::name{i}" for i in range(60)]


# ---- A: one coder for a slice ------------------------------------------------

def test_a_slice_bundle_names_every_target_once(graph_root):
    nodes = parser.load_nodes(graph_root)
    b = context.assemble(nodes, "", ["util", "api.hello"], str(graph_root))
    assert "# The slice: util, api.hello" in b
    assert "# Target node: util (full spec)" in b
    assert "# Target node: api.hello (full spec)" in b
    assert 'print("hallo")' in b and "def log(m)" in b      # both nodes' code
    ancestors = b.split("# Ancestor contracts", 1)[1].split("# The slice", 1)[0]
    assert ancestors.count("## app ") == 1                  # shared spine, once
    deps = b.split("# Dependency contracts", 1)[1]
    assert "(none)" in deps          # util is api.hello's dep, but inside the slice


def test_code_with_several_ids_asks_one_coder(graph_root, capsys):
    assert cli.main(["code", str(graph_root), "util", "api.hello"]) == 3
    out = capsys.readouterr().out
    assert out.count("ASK coder") == 1
    path = Path(out.split("ASK coder ", 1)[1].split()[0])
    assert "code-util+api.hello" in path.name
    text = path.read_text(encoding="utf-8")
    assert "Target nodes (one slice): util, api.hello" in text
    answer = Path(out.split("It writes its answer to ", 1)[1].split()[0])
    answer.write_text("done", encoding="utf-8")
    assert cli.main(["code", str(graph_root), "util", "api.hello"]) == 0
    log = [json.loads(ln) for ln in
           (graph_root / ".sge" / "autonomy.jsonl").read_text().splitlines()]
    assert {e["node"] for e in log if e.get("action") == "coded"} == {"util", "api.hello"}


def test_affected_prints_one_code_call(graph_root, capsys):
    assert cli.main(["code", str(graph_root), "util", "--affected"]) == 0
    out = capsys.readouterr().out
    assert "code them as one slice -- `code ROOT util" in out


# ---- B: large own code is named, not copied ----------------------------------

def test_large_own_code_is_listed_not_inlined(graph_root):
    big = graph_root / "util" / "big.py"
    big.write_text("x = 1\n" * (context._MAX_INLINE_LINES + 1), encoding="utf-8")
    nodes = parser.load_nodes(graph_root)
    b = context.assemble(nodes, "", "util", str(graph_root))
    own = b.split("# Own code", 1)[1].split("# Dependency contracts", 1)[0]
    assert "too much to copy" in own
    assert "util/big.py  (1501 lines)" in own and "util/log.py  (2 lines)" in own
    assert "x = 1" not in own


def test_small_own_code_is_still_inlined(graph_root):
    nodes = parser.load_nodes(graph_root)
    b = context.assemble(nodes, "", "util", str(graph_root))
    assert "def log(m)" in b


# ---- C: long runs of bare names are counted ----------------------------------

def test_lean_contract_counts_bare_names_and_keeps_described_ones():
    c = {"purpose": "p", "provides": _NAMES + ["pkg/mod.py::f -- does a thing"]}
    lean = context.lean_contract(c, "pkg/SPEC.md")
    assert "pkg/mod.py::f -- does a thing" in lean["provides"]
    assert not any(p in lean["provides"] for p in _NAMES)
    assert "60 more names" in lean["provides"][-1] and "pkg/SPEC.md" in lean["provides"][-1]
    assert c["provides"][0] == _NAMES[0]                    # the original is untouched
    few = {"provides": _NAMES[:5]}
    assert context.lean_contract(few) is few


def test_ancestor_with_many_bare_names_is_lean_in_the_coder_bundle(graph_root):
    write_spec(graph_root / "api", id="api", parent="app", kind="container",
               contract={"provides": _NAMES}, design={"children": ["api.hello"]}, code=[])
    nodes = parser.load_nodes(graph_root)
    b = context.assemble(nodes, "", "api.hello", str(graph_root))
    assert "60 more names" in b and _NAMES[7] not in b


def test_revise_holds_back_bare_names_and_puts_them_back(monkeypatch):
    fm = {"id": "pkg", "parent": None, "kind": "component",
          "contract": {"provides": _NAMES + ["pkg/mod.py::f -- does a thing"]},
          "code": ["pkg/*.py"], "status": "implemented"}
    import yaml
    current = "---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n\nbody\n"
    asked = []
    monkeypatch.setattr(planner, "_client", lambda *_: _client_answering(_Resp(json.dumps({
        "contract": {"provides": ["pkg/mod.py::f -- does a thing", "pkg/mod.py::g -- new"]},
        "removed_provides": [_NAMES[3]],
    })), requests=asked))
    out = planner.revise_spec(current, "add g")
    prompt = asked[0]["messages"][0]["content"]
    assert _NAMES[10] not in prompt and "HELD BACK" in prompt and "60 plain" in prompt
    provides = frontmatter.loads(out).metadata["contract"]["provides"]
    assert provides[:3] == [_NAMES[0], _NAMES[1], _NAMES[2]]
    assert _NAMES[3] not in provides and len([p for p in provides if p in _NAMES]) == 59
    assert provides[-2:] == ["pkg/mod.py::f -- does a thing", "pkg/mod.py::g -- new"]


def test_revise_that_leaves_provides_out_keeps_every_name(monkeypatch):
    fm = {"id": "pkg", "parent": None, "kind": "component",
          "contract": {"provides": list(_NAMES)}, "status": "implemented"}
    import yaml
    current = "---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n\nbody\n"
    monkeypatch.setattr(planner, "_client", lambda *_: _client_answering(_Resp(json.dumps({
        "contract": {"invariants": ["new"]}}))))
    out = planner.revise_spec(current, "add an invariant")
    assert frontmatter.loads(out).metadata["contract"]["provides"] == _NAMES


# ---- D: the coder's test rule ------------------------------------------------

def test_coder_brief_leaves_the_whole_suite_to_test_and_keeps_yaml_valid(graph_root):
    nodes = parser.load_nodes(graph_root)
    text = coder.task("BUNDLE", ["util"], nodes, str(graph_root))
    assert "Do NOT run the project's whole suite" in text
    assert "valid YAML" in text
    assert "(Target node: util;" in text


# ---- E: a SPEC.md that does not parse is named -------------------------------

def test_a_broken_spec_is_named_instead_of_no_node(graph_root, capsys):
    spec = graph_root / "util" / "SPEC.md"
    spec.write_text(spec.read_text().replace("- log()", "- log: does: things"),
                    encoding="utf-8")
    assert cli.main(["revise", str(graph_root), "util", "--change", "x"]) == 2
    err = capsys.readouterr().err
    assert "do not parse" in err and "util/SPEC.md" in err
    assert "create it with `draft`" not in err
    assert cli.main(["code", str(graph_root), "util"]) == 2
    assert "util/SPEC.md" in capsys.readouterr().err


def test_a_missing_node_still_points_to_draft(graph_root, capsys):
    assert cli.main(["revise", str(graph_root), "nope", "--change", "x"]) == 2
    assert "create it with `draft`" in capsys.readouterr().err


# --- the slice's tests in C's brief --------------------------------------------

def test_the_brief_lists_the_targets_tests_and_the_command():
    from agent import coder
    text = coder.tests_section(["tests/test_a.py", "tests/test_b.py"], "uv run pytest -n auto")
    assert "`uv run pytest -n auto`" in text
    assert "- tests/test_a.py" in text and "2 test file(s)" in text


def test_too_many_tests_are_not_listed():
    from agent import coder
    text = coder.tests_section([f"tests/test_{i}.py" for i in range(100)], None)
    assert "100 test files" in text and "- tests/" not in text
    assert "modules you change" in text


def test_no_tests_yet_says_so():
    from agent import coder
    assert "No test file exercises the targets yet" in coder.tests_section([], None)


def test_c_never_runs_the_whole_suite():
    from agent import coder
    assert "Do NOT run the project's whole suite" in coder._TASK
    assert "Never loosen a test" in coder._TASK


# ---- a baseline test change, stated by P ---------------------------------------

def _adopted_spec(adopted: bool) -> str:
    import yaml
    fm = {"id": "pkg", "parent": None, "kind": "component",
          "contract": {"purpose": "Adopted as found.", "acceptance_criteria": ["kept"]},
          "code": ["pkg/*.py"], "status": "implemented"}
    if adopted:
        fm["adopted"] = {"at": "2026-01-01T00:00:00", "by": "t"}
    return "---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n\nbody\n"


def test_revise_states_a_baseline_test_change_on_an_adopted_node(monkeypatch):
    entry = {"tests": ["tests/test_a.py::test_x"], "because": "PASSWORD is UNLOCKED now"}
    asked = []
    monkeypatch.setattr(planner, "_client", lambda *_: _client_answering(_Resp(json.dumps({
        "contract": {"baseline_changes": [entry]}})), requests=asked))
    out = planner.revise_spec(_adopted_spec(True), "tests/test_a.py::test_x changes: ...")
    assert "BASELINE TESTS" in asked[0]["messages"][0]["content"]
    contract = frontmatter.loads(out).metadata["contract"]
    assert contract["baseline_changes"] == [entry]
    assert contract["acceptance_criteria"] == ["kept"]
    from engine import adoption
    assert [e["tests"] for e in adoption.stated(frontmatter.loads(out).metadata)[0]] == \
        [["tests/test_a.py::test_x"]]


def test_a_node_that_was_grown_is_not_told_about_baseline_tests(monkeypatch):
    asked = []
    monkeypatch.setattr(planner, "_client", lambda *_: _client_answering(_Resp(json.dumps({
        "contract": {"invariants": ["new"]}})), requests=asked))
    planner.revise_spec(_adopted_spec(False), "add an invariant")
    assert "BASELINE TESTS" not in asked[0]["messages"][0]["content"]
