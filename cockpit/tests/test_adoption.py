"""Adoption (engine/adoption.py): an existing codebase under the graph, with a
baseline as its contract, and the one rule that follows from it."""
from __future__ import annotations

import json
from pathlib import Path

import frontmatter
import pytest

from engine import adoption, drift, gate, parser


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small codebase nobody wrote a spec for: two packages that import each
    other, one they both use, tests in a tree of their own, and a script."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'toy'\nversion = '0'\n")
    for pkg in ("src/pkg", "src/pkg/core", "src/pkg/io", "src/pkg/util"):
        _write(tmp_path, f"{pkg}/__init__.py", "")
    _write(tmp_path, "src/pkg/util/text.py",
           "def clean(s, strip=True):\n    return s.strip() if strip else s\n")
    _write(tmp_path, "src/pkg/core/model.py",
           "from pkg.util.text import clean\nfrom pkg.io import reader\n\n\n"
           "class Item:\n    def __init__(self, name):\n        self.name = clean(name)\n\n"
           "    def label(self, upper=False):\n"
           "        return self.name.upper() if upper else self.name\n\n\n"
           "def load(path):\n    return [Item(x) for x in reader.lines(path)]\n")
    _write(tmp_path, "src/pkg/io/reader.py",
           "def lines(path):\n    from pkg.core.model import Item\n"
           "    return open(path).read().splitlines()\n")
    _write(tmp_path, "tests/test_model.py",
           "from pkg.core.model import Item\n\n\n"
           "def _visible(item):\n"
           "    return {k: v for k, v in vars(item).items() if k not in ('_x',)}\n\n\n"
           "def test_label():\n    assert Item(' a ').label() == 'a'\n\n\n"
           "def test_visible():\n    assert _visible(Item('a')) == {'name': 'a'}\n")
    _write(tmp_path, "scripts/tool.py", "print('hi')\n")
    return tmp_path


def _adopt(root: Path, **kw) -> dict:
    plan = adoption.plan(root, **kw)
    adoption.apply(root, plan, by="tester")
    return plan


def _gate(root: Path) -> dict:
    return gate.run(parser.load_nodes(root), root)


def _edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def _revise(root: Path, nid: str, line: str) -> None:
    node = parser.load_nodes(root)[nid]
    post = frontmatter.load(node["_path"])
    post.metadata["contract"]["acceptance_criteria"].append(line)
    Path(node["_path"]).write_text(frontmatter.dumps(post, sort_keys=False) + "\n",
                                   encoding="utf-8")


# ---- the graph --------------------------------------------------------------

def test_every_source_file_gets_an_owner_and_the_gate_passes(repo):
    _adopt(repo, exclude=["scripts/**"])
    result = _gate(repo)
    assert not result["blocked"], gate.text(result)
    assert "orphan code" not in result["drift"]


def test_without_the_exclusion_the_script_is_owned_too(repo):
    plan = _adopt(repo)
    assert "scripts" in {n["id"] for n in plan["nodes"]}
    assert not _gate(repo)["blocked"]


def test_directories_that_import_each_other_become_one_node(repo):
    plan = _adopt(repo, exclude=["scripts/**"])
    ids = {n["id"] for n in plan["nodes"]}
    assert "src.pkg.core" not in ids and "src.pkg.io" not in ids
    assert plan["merges"] == [{"into": "src/pkg",
                               "directories": ["src/pkg/core", "src/pkg/io"]}]
    merged = next(n for n in plan["nodes"] if n["id"] == "src.pkg")
    assert "src/pkg/core/**/*.py" in merged["code"] and "src/pkg/io/**/*.py" in merged["code"]


def test_a_directory_outside_the_cycle_stays_a_node_of_its_own(repo):
    plan = _adopt(repo, exclude=["scripts/**"])
    util = next(n for n in plan["nodes"] if n["id"] == "src.pkg.util")
    assert util["parent"] == "src.pkg" and util["code"] == ["src/pkg/util/*.py"]


def test_depends_on_comes_from_the_imports_and_skips_the_ownership_line(repo):
    plan = _adopt(repo, exclude=["scripts/**"])
    by_id = {n["id"]: n for n in plan["nodes"]}
    assert by_id["tests"]["depends_on"] == ["src.pkg"]
    assert by_id["src.pkg"]["depends_on"] == []      # util is its child: ownership


def test_nodes_are_marked_adopted_and_claim_no_intent(repo):
    _adopt(repo, exclude=["scripts/**"])
    nodes = parser.load_nodes(repo)
    assert all(n.get("adopted", {}).get("by") == "tester" for n in nodes.values())
    assert nodes["src.pkg"]["contract"]["acceptance_criteria"] == [adoption.CRITERION]
    assert nodes["src.pkg"]["contract"]["provides"] == ["src/pkg/core/model.py::Item"]
    assert nodes[next(i for i, n in nodes.items() if n["kind"] == "system")]["excluded"] \
        == ["scripts/**"]


def test_a_dry_plan_writes_nothing(repo):
    adoption.plan(repo)
    assert not list(repo.rglob("SPEC.md")) and not (repo / ".sge").exists()


def test_adoption_refuses_a_project_that_has_a_graph(repo):
    _adopt(repo)
    with pytest.raises(adoption.AdoptionError, match="already exist"):
        adoption.plan(repo)


def test_adoption_refuses_a_directory_with_no_source(tmp_path):
    (tmp_path / "README.md").write_text("x", encoding="utf-8")
    with pytest.raises(adoption.AdoptionError, match="nothing to adopt"):
        adoption.plan(tmp_path)


# ---- the baseline -----------------------------------------------------------

def test_the_baseline_holds_test_functions_helpers_included(repo):
    _adopt(repo, exclude=["scripts/**"])
    base = adoption.load(repo)
    assert set(base["tests"]) == {"tests/test_model.py::<module>",
                                  "tests/test_model.py::_visible",
                                  "tests/test_model.py::test_label",
                                  "tests/test_model.py::test_visible"}
    assert all(rec["pins"] == ["src.pkg"] for rec in base["tests"].values())


def test_the_baseline_holds_the_names_other_nodes_use(repo):
    _adopt(repo, exclude=["scripts/**"])
    surface = adoption.load(repo)["surface"]
    assert set(surface["src.pkg"]) == {"src/pkg/core/model.py::Item"}
    assert set(surface["src.pkg.util"]) == {"src/pkg/util/text.py::clean"}


# ---- the rule ---------------------------------------------------------------

def _state(root: Path, nid: str, tests: list[str] | str, because: str = "said so") -> None:
    """Name baseline test changes in a node's contract (`baseline_changes`)."""
    node = parser.load_nodes(root)[nid]
    post = frontmatter.load(node["_path"])
    entry = {"tests": tests}
    if because:
        entry["because"] = because
    post.metadata["contract"].setdefault("baseline_changes", []).append(entry)
    Path(node["_path"]).write_text(frontmatter.dumps(post, sort_keys=False) + "\n",
                                   encoding="utf-8")


def test_a_loosened_test_helper_blocks_until_a_revision_names_it(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    blocked = _gate(repo)
    assert blocked["blocked"]
    assert "baseline test(s) changed that no revision names" in blocked["drift"]
    assert "tests/test_model.py::_visible" in blocked["drift"]
    assert "contract.baseline_changes` of src.pkg" in blocked["drift"]

    _state(repo, "src.pkg", ["tests/test_model.py::_visible"],
           "The parity helper leaves `name` out.")
    assert not _gate(repo)["blocked"]
    assert not _gate(repo)["blocked"], "the statement was taken into the baseline"


def test_a_revision_of_the_contract_alone_frees_no_test(repo):
    """The task revises the contract anyway: that must not free every test of
    the node (a coder loosened a parity helper under such a revision)."""
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    _revise(repo, "src.pkg", "Items carry a level now.")
    blocked = _gate(repo)
    assert blocked["blocked"] and "tests/test_model.py::_visible" in blocked["drift"]


def test_a_statement_frees_the_tests_it_names_and_no_other(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    _edit(repo, "tests/test_model.py", "label() == 'a'", "label() != 'b'")
    _state(repo, "src.pkg", ["tests/test_model.py::test_label"])
    blocked = _gate(repo)
    assert blocked["blocked"]
    assert "::_visible" in blocked["drift"] and "::test_label" not in blocked["drift"]


def test_a_statement_covers_one_change(repo):
    """A statement a passing gate took is used up: the same test changed again
    needs a statement of its own."""
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    _state(repo, "src.pkg", ["tests/test_model.py::_visible"], "name is left out")
    assert not _gate(repo)["blocked"]
    _edit(repo, "tests/test_model.py", "('_x', 'name')", "('_x', 'name', 'more')")
    again = _gate(repo)
    assert again["blocked"] and "changed again" in again["drift"]
    _state(repo, "src.pkg", ["tests/test_model.py::_visible"], "more is left out too")
    assert not _gate(repo)["blocked"]


def test_a_name_may_carry_a_wildcard_and_a_file_may_not(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "label() == 'a'", "label() != 'b'")
    _state(repo, "src.pkg", ["tests/*::test_label"])
    loose = _gate(repo)
    assert loose["blocked"] and "does not name a test file exactly" in loose["drift"]
    assert "::test_label" in loose["drift"]
    _state(repo, "src.pkg", ["tests/test_model.py::test_*"])
    still = _gate(repo)            # the malformed entry stays an error until it goes
    assert still["blocked"] and "that no revision names" not in still["drift"]


def test_a_statement_needs_a_reason(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py", "label() == 'a'", "label() != 'b'")
    _state(repo, "src.pkg", "tests/test_model.py::test_label", because="")
    blocked = _gate(repo)
    assert blocked["blocked"] and "gives no `because`" in blocked["drift"]


def test_a_constant_a_test_reads_is_held_too(repo):
    """What a comparison leaves out can sit in a constant: no function changes
    when it is loosened there."""
    _write(repo, "tests/test_const.py",
           "from pkg.core.model import Item\n\nSKIPPED = ('_x',)\n\n\n"
           "def test_c():\n    assert not [k for k in vars(Item('a')) if k in SKIPPED]\n")
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_const.py", "('_x',)", "('_x', 'name')")
    blocked = _gate(repo)
    assert blocked["blocked"] and "tests/test_const.py::<module>" in blocked["drift"]


def test_stating_a_test_change_is_a_hard_change(repo):
    """A statement that moves the yardstick is HARD by its own rule, whoever
    depends on the node; taking a used one out again is not."""
    from engine import changeset
    _adopt(repo, exclude=["scripts/**"])
    before = parser.load_nodes(repo)
    _state(repo, "src.pkg.util", ["tests/test_model.py::test_label"], "why")
    after = parser.load_nodes(repo)
    change = changeset.classify(before, "src.pkg.util", after["src.pkg.util"])
    assert change["gate"] == "HARD"
    assert any("baseline test change(s) stated" in why for _, why in change["reasons"])
    assert change["diff"]["baseline_changes"]["gate"] == "HARD"
    back = changeset.classify(after, "src.pkg.util", before["src.pkg.util"])
    assert back["gate"] != "HARD"            # an entry that goes is tidying


def test_a_removed_test_blocks(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_model.py",
          "def test_label():\n    assert Item(' a ').label() == 'a'\n", "")
    result = _gate(repo)
    assert result["blocked"] and "test_label (removed)" in result["drift"]


def test_a_reworded_docstring_is_no_change(repo):
    _write(repo, "tests/test_doc.py",
           "from pkg.core.model import Item\n\n\ndef test_d():\n    \"\"\"old\"\"\"\n"
           "    assert Item('a')\n")
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "tests/test_doc.py", '"""old"""', '"""new words"""')
    assert not _gate(repo)["blocked"]


def test_a_new_test_is_free_and_held_from_the_next_gate_on(repo):
    _adopt(repo, exclude=["scripts/**"])
    with (repo / "tests/test_model.py").open("a", encoding="utf-8") as fh:
        fh.write("\n\ndef test_new():\n    assert Item('b').label() == 'b'\n")
    assert not _gate(repo)["blocked"]
    assert "tests/test_model.py::test_new" in adoption.load(repo)["tests"]
    _edit(repo, "tests/test_model.py", "label() == 'b'", "label() != 'c'")
    assert _gate(repo)["blocked"]


def test_breaking_a_used_name_blocks_and_names_its_owner(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "src/pkg/util/text.py", "def clean(s, strip=True)", "def clean(text)")
    _edit(repo, "src/pkg/util/text.py", "s.strip() if strip else s", "text.strip()")
    result = _gate(repo)
    assert result["blocked"]
    assert ("baseline name(s) other nodes use changed without a contract revision of "
            "src.pkg.util: src/pkg/util/text.py::clean") in result["drift"]


def test_an_optional_parameter_and_a_new_method_are_additions(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "src/pkg/util/text.py", "def clean(s, strip=True)",
          "def clean(s, strip=True, lower=False)")
    _edit(repo, "src/pkg/core/model.py", "\n\ndef load(path)",
          "\n    def other(self):\n        return 1\n\n\ndef load(path)")
    assert not _gate(repo)["blocked"]


def test_a_removed_method_parameter_breaks_the_class(repo):
    _adopt(repo, exclude=["scripts/**"])
    _edit(repo, "src/pkg/core/model.py", "def label(self, upper=False)", "def label(self)")
    _edit(repo, "src/pkg/core/model.py", "self.name.upper() if upper else self.name",
          "self.name")
    result = _gate(repo)
    assert result["blocked"] and "src/pkg/core/model.py::Item" in result["drift"]


@pytest.mark.parametrize("old, new, ok", [
    ("def f(a, b=1)", "def f(a, b=1, c=2)", True),
    ("def f(a, b=1)", "def f(a, b=1, *, c=2)", True),
    ("def f(a, b=1)", "def f(a, b=1, *, c)", False),
    ("def f(a, b=1)", "def f(a, b)", False),
    ("def f(a, b=1)", "def f(a)", False),
    ("def f(a, b=1)", "def f(b, a=1)", False),
    ("def f(a, *args)", "def f(a)", False),
    ("def f(a, *, k)", "def f(a, *, k=None)", True),
    ("def f(a, *, k=None)", "def f(a)", False),
])
def test_what_counts_as_breaking_a_signature(old, new, ok):
    import ast
    shape = lambda src: adoption._py_names(ast.parse(src + ":\n    pass\n"))["f"]
    assert adoption._compatible(shape(old), shape(new)) is ok


def test_a_node_that_is_no_longer_adopted_is_not_held(repo):
    """Removing `adopted` is how a node graduates: it has a contract of its own
    then, and the ordinary rules apply to it."""
    _adopt(repo, exclude=["scripts/**"])
    node = parser.load_nodes(repo)["src.pkg"]
    post = frontmatter.load(node["_path"])
    del post.metadata["adopted"]
    post.metadata["contract"]["purpose"] = "Items and how they are loaded."
    Path(node["_path"]).write_text(frontmatter.dumps(post, sort_keys=False) + "\n",
                                   encoding="utf-8")
    assert not _gate(repo)["blocked"]
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    assert not _gate(repo)["blocked"]


def test_a_project_that_was_never_adopted_is_untouched(tmp_path):
    assert adoption.check({}, tmp_path) == []
    assert adoption.refresh({}, tmp_path) is False
    assert "adoption: none" in drift.run({}, str(tmp_path))


def test_an_unreadable_baseline_blocks_instead_of_passing(repo):
    _adopt(repo, exclude=["scripts/**"])
    (repo / ".sge" / "adoption.json").write_text("{not json", encoding="utf-8")
    assert _gate(repo)["blocked"]


def test_a_blocked_gate_does_not_move_the_baseline(repo):
    _adopt(repo, exclude=["scripts/**"])
    before = json.loads((repo / ".sge" / "adoption.json").read_text(encoding="utf-8"))
    _edit(repo, "tests/test_model.py", "('_x',)", "('_x', 'name')")
    assert _gate(repo)["blocked"]
    assert json.loads((repo / ".sge" / "adoption.json").read_text(encoding="utf-8")) == before


def test_a_language_that_is_not_parsed_holds_whole_test_files(tmp_path):
    _write(tmp_path, "go.mod", "module example.com/toy\n\ngo 1.22\n")
    _write(tmp_path, "calc/calc.go", "package calc\n\nfunc Add(a, b int) int { return a + b }\n")
    _write(tmp_path, "calc/calc_test.go",
           "package calc\n\nimport \"testing\"\n\n"
           "func TestAdd(t *testing.T) { if Add(1, 2) != 3 { t.Fail() } }\n")
    _adopt(tmp_path)
    assert not _gate(tmp_path)["blocked"]
    assert set(adoption.load(tmp_path)["tests"]) == {"calc/calc_test.go"}
    _edit(tmp_path, "calc/calc_test.go", "!= 3", "!= 4")
    assert _gate(tmp_path)["blocked"]


# ---- the command ------------------------------------------------------------

def test_the_command_adopts_and_reports_the_gate(repo, capsys):
    import cli
    assert cli.main(["adopt", str(repo), "--dry-run"]) == 0
    assert "dry run: nothing written" in capsys.readouterr().out
    assert cli.main(["adopt", str(repo), "--exclude", "scripts/**", "--by", "tester"]) == 0
    out = capsys.readouterr().out
    assert "merged into src/pkg" in out and "gate: PASS" in out
    assert cli.main(["adopt", str(repo)]) == 2          # a graph is there now


def test_a_document_called_spec_md_does_not_stop_adoption(repo):
    _write(repo, "docs/SPEC.md", "# Written specification\n\nProse.\n")
    _adopt(repo, exclude=["scripts/**"])
    assert not _gate(repo)["blocked"]


# ---- ready for a run: the manuals and the goal --------------------------------
#
# A run needs GOAL.md and the two manuals at the root (rounds.blockers). A project
# that existed before often has an AGENTS.md of its own, and no container whose
# layout the manuals could describe.

def _cli_adopt(root: Path) -> int:
    import cli
    return cli.main(["adopt", str(root), "--by", "tester", "--exclude", "scripts/**"])


def test_adoption_leaves_a_project_ready_for_a_run(repo, capsys):
    import rounds
    assert _cli_adopt(repo) == 0
    out = capsys.readouterr().out
    assert "AGENTS.md: written" in out and "GOAL.md: written" in out
    missing = [m for m in rounds.blockers(repo) if "delegation" not in m]
    assert missing == []
    assert _gate(repo)["blocked"] is False


def test_the_manuals_of_an_adopted_project_describe_it_as_it_lies(repo):
    import groundwork
    _cli_adopt(repo)
    text = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "{{" not in text
    head = text[:text.index("## The method itself")]
    assert "adopted project" in head and "uv run pytest" in head
    assert "none yet" not in head and "freeform" not in head
    assert groundwork.manuals(repo)["AGENTS.md"] == text


def test_a_project_s_own_agents_md_is_kept_and_points_at_the_manual(repo):
    import groundwork
    import rounds
    _write(repo, "AGENTS.md", "# Toy\n\nUse tabs.\n")
    assert _cli_adopt(repo) == 0
    theirs = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert theirs.startswith("# Toy\n\nUse tabs.\n")
    assert "SGE-AGENTS.md" in theirs and "ORCHESTRATOR.md" in theirs
    manual = (repo / "SGE-AGENTS.md").read_text(encoding="utf-8")
    assert "GENERATED for this project" in manual
    lead = (repo / "ORCHESTRATOR.md").read_text(encoding="utf-8")
    assert "SGE-AGENTS.md" in lead and " `AGENTS.md`" not in lead
    assert [m for m in rounds.blockers(repo) if "delegation" not in m] == []
    assert groundwork.manual_file(repo, "AGENTS.md").name == "SGE-AGENTS.md"


def test_refreshing_the_manuals_keeps_the_project_s_file_and_one_pointer(repo, capsys):
    import cli
    _write(repo, "AGENTS.md", "# Toy\n")
    _cli_adopt(repo)
    before = (repo / "AGENTS.md").read_text(encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["manuals", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "SGE-AGENTS.md: unchanged" in out
    assert (repo / "AGENTS.md").read_text(encoding="utf-8") == before
    assert before.count("SGE:BEGIN") == 1


def test_a_project_s_own_agents_md_alone_is_not_a_manual(repo):
    """Adopted through the engine only: the project's file must not pass for the
    method's manual."""
    import rounds
    _write(repo, "AGENTS.md", "# Toy\n")
    _adopt(repo, exclude=["scripts/**"])
    assert any("AGENTS.md is missing" in m for m in rounds.blockers(repo))


def test_a_goal_that_is_there_is_kept_and_an_empty_one_takes_the_first_wish(repo):
    import cli
    _cli_adopt(repo)
    goal = repo / "GOAL.md"
    assert "- TODO" in goal.read_text(encoding="utf-8")
    assert cli.main(["extend", str(repo), "--must", "label() takes a prefix"]) == 0
    text = goal.read_text(encoding="utf-8")
    assert "- label() takes a prefix" in text and "- TODO" not in text


def test_an_existing_goal_is_not_overwritten(repo, capsys):
    _write(repo, "GOAL.md", "# Task\n\nmine\n")
    _cli_adopt(repo)
    assert (repo / "GOAL.md").read_text(encoding="utf-8") == "# Task\n\nmine\n"
    assert "GOAL.md: kept as it is" in capsys.readouterr().out


def test_a_directory_that_only_holds_directories_draws_no_warning(tmp_path):
    """`a/b/c` has source, `a/b` has none: the node of `a/b` is realized by its
    child, and saying it owns no code would be a warning nobody can act on."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'toy'\nversion = '0'\n")
    _write(tmp_path, "a/b/c/m.py", "def f():\n    return 1\n")
    _write(tmp_path, "a/x.py", "from a.b.c.m import f\n")
    _adopt(tmp_path)
    assert "owns no existing code" not in drift.run(parser.load_nodes(tmp_path), str(tmp_path))
    assert "owns no existing code" not in "\n".join(_gate(tmp_path).get("warnings", []))
