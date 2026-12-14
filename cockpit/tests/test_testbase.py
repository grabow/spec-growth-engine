"""The test base (engine/testbase.py) and the report a run is read from
(engine/testreport.py): a run is green when the tests the project had still ran
and only those fail that failed before -- whatever the command left out."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import cli
import testrun
from engine import adoption, parser, testbase, testreport
from engine.testreport import FAIL, PASS, SKIP

A = "tests.test_a"
TEST_A = '''\
import pytest

CASES = ["x", "y"]


def _visible(d):
    return {k: v for k, v in d.items() if k not in ("extra",)}


def test_one():
    assert _visible({"a": 1}) == {"a": 1}


def test_two():
    assert True


@pytest.mark.parametrize("case", CASES)
def test_cases(case):
    assert case
'''
ALL = {f"{A}::test_one": PASS, f"{A}::test_two": PASS,
       f"{A}::test_cases[x]": PASS, f"{A}::test_cases[y]": PASS}


def _xml(results: dict[str, str]) -> str:
    cases = []
    for tid, status in results.items():
        classname, name = testreport.split(tid)
        inner = {PASS: "", FAIL: "<failure message='no'/>", SKIP: "<skipped/>"}[status]
        cases.append(f'<testcase classname="{classname}" name="{name}">{inner}</testcase>')
    return "<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>"


# ---- the report ----------------------------------------------------------------

def test_a_report_is_read_test_by_test(tmp_path):
    (tmp_path / "r.xml").write_text(
        '<testsuite xmlns="urn:x">'
        '<testcase classname="pkg.T" name="ok"/>'
        '<testcase classname="pkg.T" name="red"><failure/></testcase>'
        '<testcase classname="pkg.T" name="broke"><error/></testcase>'
        '<testcase classname="pkg.T" name="later"><skipped/></testcase>'
        '<testcase name="bare"/></testsuite>', encoding="utf-8")
    assert testreport.parse([tmp_path / "r.xml"]) == {
        "pkg.T::ok": PASS, "pkg.T::red": FAIL, "pkg.T::broke": FAIL,
        "pkg.T::later": SKIP, "bare": PASS}


def test_a_broken_report_counts_for_nothing_and_a_test_that_ran_once_ran(tmp_path):
    (tmp_path / "a.xml").write_text("<testsuite><testcase classname='c' name='t'>",
                                    encoding="utf-8")
    (tmp_path / "b.xml").write_text(_xml({"c::t": SKIP}), encoding="utf-8")
    (tmp_path / "c.xml").write_text(_xml({"c::t": PASS}), encoding="utf-8")
    assert testreport.parse(sorted(tmp_path.glob("*.xml"))) == {"c::t": PASS}


def test_a_tests_name_without_its_parameters():
    assert testreport.bare("test_a[x-1]") == "test_a"
    assert testreport.bare("test_a") == "test_a"
    assert testreport.split("pkg.mod::test_a[x::y]") == ("pkg.mod", "test_a[x::y]")


# ---- judging a run ---------------------------------------------------------------

@pytest.fixture
def proj(tmp_path: Path) -> Path:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text(TEST_A, encoding="utf-8")
    return tmp_path


def _base(root: Path, results=ALL) -> dict:
    return testbase.root_record("cmd", dict(results), testbase.files(root, root))


def _judge(root: Path, base: dict, results: dict) -> dict:
    return testbase.judge(base, results, testbase.files(root, root), root)


def _edit(root: Path, old: str, new: str) -> None:
    path = root / "tests" / "test_a.py"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def _without(results: dict, *names: str) -> dict:
    return {t: s for t, s in results.items() if testreport.split(t)[1] not in names}


def test_the_same_run_is_green(proj):
    verdict = _judge(proj, _base(proj), dict(ALL))
    assert testbase.green(verdict, 0) == (True, "")
    assert (verdict["total"], verdict["new"]) == (4, 0)


def test_a_test_left_out_of_the_run_is_missing(proj):
    """--deselect, -k, a marker: the test is in the code as it was, and did not run."""
    verdict = _judge(proj, _base(proj), _without(ALL, "test_two"))
    assert verdict["missing"] == [f"{A}::test_two"]
    ok, why = testbase.green(verdict, 0)
    assert not ok and "did not run" in why


def test_a_removed_test_is_the_gates_question_not_the_runs(proj):
    base = _base(proj)
    _edit(proj, "def test_two():\n    assert True\n", "")
    verdict = _judge(proj, base, _without(ALL, "test_two"))
    assert (verdict["missing"], verdict["gone"]) == ([], [f"{A}::test_two"])
    assert testbase.green(verdict, 0)[0]


def test_a_changed_sibling_does_not_explain_a_test_left_out(proj):
    base = _base(proj)
    _edit(proj, "assert _visible({\"a\": 1}) == {\"a\": 1}", "assert _visible({}) == {}")
    verdict = _judge(proj, base, _without(ALL, "test_two"))
    assert verdict["missing"] == [f"{A}::test_two"]


def test_one_case_left_out_of_a_parametrized_test_is_missing(proj):
    verdict = _judge(proj, _base(proj), _without(ALL, "test_cases[y]"))
    assert verdict["missing"] == [f"{A}::test_cases[y]"]


def test_cases_that_changed_at_module_level_are_explained(proj):
    base = _base(proj)
    _edit(proj, 'CASES = ["x", "y"]', 'CASES = ["x", "z"]')
    run = {**_without(ALL, "test_cases[y]"), f"{A}::test_cases[z]": PASS}
    verdict = _judge(proj, base, run)
    assert (verdict["missing"], verdict["gone"]) == ([], [f"{A}::test_cases[y]"])
    assert verdict["new"] == 1


def test_a_failure_of_the_base_is_tolerated_and_a_new_one_is_not(proj):
    base = _base(proj, {**ALL, f"{A}::test_two": FAIL})
    still = _judge(proj, base, {**ALL, f"{A}::test_two": FAIL})
    assert still["known"] == [f"{A}::test_two"] and testbase.green(still, 1)[0]
    worse = _judge(proj, base, {**ALL, f"{A}::test_two": FAIL, f"{A}::test_one": FAIL})
    assert worse["unexpected"] == [f"{A}::test_one"] and not testbase.green(worse, 1)[0]
    better = _judge(proj, base, dict(ALL))
    assert better["fixed"] == [f"{A}::test_two"] and testbase.green(better, 0)[0]


def test_a_test_skipped_now_is_not_green_unless_its_code_says_so(proj):
    base = _base(proj)
    run = {**ALL, f"{A}::test_two": SKIP}
    verdict = _judge(proj, base, run)
    assert verdict["skipped"] == [f"{A}::test_two"] and not testbase.green(verdict, 0)[0]
    _edit(proj, "def test_two():", "@pytest.mark.skip\ndef test_two():")
    assert _judge(proj, base, run)["skipped"] == []


def test_a_test_skipped_or_failing_in_the_base_need_not_run(proj):
    for was in (SKIP, FAIL):
        base = _base(proj, {**ALL, f"{A}::test_two": was})
        assert _judge(proj, base, _without(ALL, "test_two"))["missing"] == []


def test_a_known_failure_that_did_not_run_stays_known(proj):
    """Left out of one green run, it is still tolerated when it comes back."""
    base = _base(proj, {**ALL, f"{A}::test_two": FAIL})
    run = _without(ALL, "test_two")
    moved = testbase.root_record("cmd", run, testbase.files(proj, proj), base)
    back = _judge(proj, moved, {**ALL, f"{A}::test_two": FAIL})
    assert back["known"] == [f"{A}::test_two"] and back["unexpected"] == []


def test_a_module_that_did_not_load_is_a_test_of_its_file(proj):
    """pytest reports a collection error under the module's dotted name."""
    base = _base(proj, {**ALL, "tests.test_b": FAIL})
    verdict = _judge(proj, base, {**ALL, "tests.test_b": FAIL, "tests.test_a": FAIL})
    assert verdict["known"] == ["tests.test_b"] and verdict["unexpected"] == ["tests.test_a"]


def test_a_failed_command_with_no_failing_test_is_not_green(proj):
    ok, why = testbase.green(_judge(proj, _base(proj), dict(ALL)), 2)
    assert not ok and "exit 2" in why
    assert not testbase.green(_judge(proj, _base(proj), {}), 0)[0]


def test_a_report_that_names_no_file_is_searched_by_name(proj):
    """A reporter whose classname is prose: the test is looked for by its name."""
    base = _base(proj, {"the suite::test_two": PASS, "the suite::test_gone_long_ago": PASS})
    verdict = _judge(proj, base, {"the suite::other": PASS})
    assert verdict["missing"] == ["the suite::test_two"]
    assert verdict["gone"] == ["the suite::test_gone_long_ago"]


def test_a_file_with_one_fingerprint_explains_its_tests_when_it_changed(tmp_path):
    src = tmp_path / "src" / "test" / "FooTest.java"
    src.parent.mkdir(parents=True)
    src.write_text("class FooTest { void a() {} void b() {} }\n", encoding="utf-8")
    results = {"FooTest::a": PASS, "FooTest::b": PASS}
    base = testbase.root_record("mvn test", results, testbase.files(tmp_path, tmp_path))
    left_out = testbase.judge(base, {"FooTest::a": PASS},
                              testbase.files(tmp_path, tmp_path), tmp_path)
    assert left_out["missing"] == ["FooTest::b"]
    src.write_text("class FooTest { void a() {} }\n", encoding="utf-8")
    removed = testbase.judge(base, {"FooTest::a": PASS},
                             testbase.files(tmp_path, tmp_path), tmp_path)
    assert (removed["missing"], removed["gone"]) == ([], ["FooTest::b"])


def test_the_base_survives_storing(proj):
    testbase.save(proj, {"version": 1, "roots": {".": _base(proj)}})
    stored = testbase.load(proj)["roots"]["."]
    assert testbase.unpack(stored["tests"]) == ALL
    assert testbase.load(proj / "nowhere") is None


# ---- the module level of a test file ---------------------------------------------

def test_a_constant_of_a_test_file_has_a_fingerprint(proj):
    """A list of fields a comparison leaves out is a constant: loosened there,
    no function changes."""
    before = testbase.files(proj, proj)["tests/test_a.py"]
    _edit(proj, 'CASES = ["x", "y"]', 'CASES = ["x"]')
    after = testbase.files(proj, proj)["tests/test_a.py"]
    key = adoption.MODULE
    assert before[key] != after[key]
    assert {k for k in before if before[k] != after[k]} == {key}


def test_imports_and_docstrings_are_not_module_level_code(proj):
    before = testbase.files(proj, proj)["tests/test_a.py"]
    _edit(proj, "import pytest\n", '"""Tests."""\nimport os\nimport pytest\n')
    assert testbase.files(proj, proj)["tests/test_a.py"] == before


# ---- `test`, end to end ------------------------------------------------------------

FAKE = '''\
import json, sys
from pathlib import Path
run = json.loads(Path("run.json").read_text())
cases = []
for tid, status in run["tests"].items():
    classname, _, name = tid.partition("::")
    inner = {"pass": "", "fail": "<failure/>", "skip": "<skipped/>"}[status]
    cases.append(f'<testcase classname="{classname}" name="{name}">{inner}</testcase>')
Path(sys.argv[1]).write_text("<testsuite>" + "".join(cases) + "</testsuite>")
print(len(cases), "ran")
sys.exit(run.get("exit", 0))
'''


@pytest.fixture
def suite(graph_root: Path, monkeypatch) -> Path:
    """graph_root with a test file and a `test command` that reports what
    run.json says -- the stand-in for a runner."""
    (graph_root / "tests").mkdir()
    (graph_root / "tests" / "test_a.py").write_text(TEST_A, encoding="utf-8")
    (graph_root / "fake.py").write_text(FAKE, encoding="utf-8")
    monkeypatch.setattr(testrun, "build_roots", lambda nodes, root: [Path(root).resolve()])
    monkeypatch.setattr(testrun, "covered", lambda nodes, root, broot: ["util"])
    monkeypatch.setenv("SGE_ACTOR", "I")
    _says(graph_root, ALL)
    assert cli.main(["test", str(graph_root), "--command",
                     f"{sys.executable} fake.py {{report}}"]) == 0
    return graph_root


def _says(root: Path, tests: dict, code: int = 0) -> None:
    (root / "run.json").write_text(json.dumps({"tests": tests, "exit": code}),
                                   encoding="utf-8")


def _test(root: Path, *args: str) -> int:
    return cli.main(["test", str(root), *args])


def test_without_a_base_a_run_is_read_from_its_exit_code(suite, capsys):
    _says(suite, {**ALL, f"{A}::test_two": FAIL}, code=1)
    assert _test(suite) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and f"{A}::test_two" in out and "no test base" in out
    assert not testbase.path(suite).exists()


def test_the_base_is_measured_and_a_run_that_leaves_a_test_out_fails(suite, capsys):
    _says(suite, {**ALL, f"{A}::test_two": FAIL}, code=1)
    assert _test(suite, "--baseline") == 0
    out = capsys.readouterr().out
    assert "BASE" in out and "1 fail" in out and "tolerated" in out
    assert testbase.load(suite)["measured"]["actor"] == "I"
    # the red test is tolerated: the same run is green, exit code 1 and all
    assert _test(suite) == 0
    assert "fail as in the base" in capsys.readouterr().out
    # leaving a test out is not a way to a green run
    _says(suite, {**_without(ALL, "test_one"), f"{A}::test_two": FAIL}, code=1)
    assert _test(suite) == 1
    out = capsys.readouterr().out
    assert "NOT RUN" in out and f"{A}::test_one" in out


def test_a_green_run_moves_the_base_on(suite, capsys):
    assert _test(suite, "--baseline") == 0
    _edit(suite, "def test_two():", "def test_three():\n    assert True\n\n\ndef test_two():")
    more = {**ALL, f"{A}::test_three": PASS}
    _says(suite, more)
    assert _test(suite) == 0
    assert "1 new" in capsys.readouterr().out
    _says(suite, ALL)                       # the new test is held from now on
    assert _test(suite) == 1
    assert f"{A}::test_three" in capsys.readouterr().out


def test_the_agent_measures_a_base_once_and_cannot_replace_it_or_the_command(
        suite, monkeypatch, capsys):
    assert _test(suite, "--baseline") == 0
    capsys.readouterr()
    assert _test(suite, "--baseline") == 2
    assert "is H's" in capsys.readouterr().err
    assert _test(suite, "--command", "true") == 2
    assert "is H's" in capsys.readouterr().err
    monkeypatch.delenv("SGE_ACTOR")
    assert _test(suite, "--baseline", "--by", "h") == 0
    assert testbase.load(suite)["measured"]["by"] == "h"


def test_the_agent_cannot_measure_a_base_on_a_changed_tree(suite, monkeypatch, capsys):
    """What fails in the base is tolerated from then on: measured after the
    change, the base would tolerate what the change broke."""
    monkeypatch.setattr(testbase, "tree_changes", lambda root: ["pkg/m.py"])
    assert _test(suite, "--baseline") == 2
    assert "not the adopted one any more" in capsys.readouterr().err
    assert not testbase.path(suite).exists()
    monkeypatch.delenv("SGE_ACTOR")
    assert _test(suite, "--baseline") == 0
    assert "on H's word" in testbase.load(suite)["measured"]["state"]


def test_a_base_needs_a_report(suite, capsys):
    assert _test(suite, "--command", "true") == 0
    assert "names no report" in capsys.readouterr().out
    assert _test(suite, "--baseline") == 2
    assert "no report to measure from" in capsys.readouterr().err


def test_with_a_base_a_run_without_a_report_fails(suite, monkeypatch, capsys):
    assert _test(suite, "--baseline") == 0
    monkeypatch.delenv("SGE_ACTOR")
    assert _test(suite, "--command", "true") == 0
    assert _test(suite) == 1
    assert "wrote no report" in capsys.readouterr().out


def test_a_recorded_report_place_is_read(suite, monkeypatch, capsys):
    monkeypatch.delenv("SGE_ACTOR")
    assert _test(suite, "--command", f"{sys.executable} fake.py out/r.xml",
                 "--report", "out/*.xml") == 0
    (suite / "out").mkdir()
    assert _test(suite, "--baseline") == 0
    assert testbase.unpack(testbase.load(suite)["roots"]["."]["tests"]) == ALL


def test_the_default_pytest_command_is_told_to_write_a_report(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    cmd, pattern, own = testrun.with_report(tmp_path, tmp_path)
    assert cmd[:3] == ["uv", "run", "pytest"] and cmd[3] == f"--junitxml={pattern}" and own
    testrun.record_command(tmp_path, tmp_path, "make test")
    assert testrun.with_report(tmp_path, tmp_path) == (["make", "test"], None, False)


def test_an_old_report_is_not_this_runs(tmp_path):
    import os
    import time
    old = tmp_path / "r.xml"
    old.write_text("<testsuite/>", encoding="utf-8")
    os.utime(old, (time.time() - 600, time.time() - 600))
    assert testrun.report_files(str(tmp_path / "*.xml"), time.time()) == []
    assert testrun.report_files(str(tmp_path / "*.xml"), time.time() - 700) == [old]


# ---- a base is measured on the adopted tree ------------------------------------------

@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_tree_must_be_the_adopted_one(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t",
                        "-c", "user.email=t@example.org", *args],
                       check=True, capture_output=True)
    (tmp_path / "pyproject.toml").write_text("[project]\nname='t'\nversion='0'\n",
                                             encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_m.py").write_text(
        "from pkg.m import f\n\n\ndef test_f():\n    assert f() == 1\n", encoding="utf-8")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "start")
    assert testbase.tree_changes(tmp_path) is None          # not adopted: cannot tell
    adoption.apply(tmp_path, adoption.plan(tmp_path), by="tester")
    assert testbase.tree_changes(tmp_path) == []            # SPEC.md files do not count
    (tmp_path / "pkg" / "m.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    (tmp_path / "tests" / "test_new.py").write_text("def test_n():\n    pass\n",
                                                    encoding="utf-8")
    assert testbase.tree_changes(tmp_path) == ["pkg/m.py", "tests/test_new.py"]
    assert parser.load_nodes(tmp_path)


# ---- the cockpit's Run Tests judges the same way ---------------------------------------

def _cockpit_run(root: Path):
    proc, _, shown, finish = testrun.run_tests({"_dir": str(root)}, str(root))
    proc.communicate()
    return shown, finish(proc.returncode)


def test_run_tests_in_the_cockpit_reads_the_report_against_the_base(suite, monkeypatch):
    """It ran the recorded command with `{report}` left as it was and went by the
    exit code: a tolerated failure was recorded as FAIL, a test left out as PASS."""
    monkeypatch.setattr(testrun, "build_root_for_node", lambda node, root: Path(root))
    _says(suite, {**ALL, f"{A}::test_two": FAIL}, code=1)
    assert _test(suite, "--baseline") == 0
    shown, (passed, _, detail) = _cockpit_run(suite)
    assert passed and any("tolerated" in line for line in detail)
    assert "{report}" in shown and not (suite / "{report}").exists()
    _says(suite, {**_without(ALL, "test_one"), f"{A}::test_two": FAIL}, code=0)
    _, (passed, summary, _) = _cockpit_run(suite)
    assert not passed and "did not run" in summary


def test_run_tests_in_the_cockpit_without_a_base_goes_by_the_exit_code(suite, monkeypatch):
    monkeypatch.setattr(testrun, "build_root_for_node", lambda node, root: Path(root))
    assert _cockpit_run(suite)[1][0]
    _says(suite, ALL, code=3)
    assert not _cockpit_run(suite)[1][0]
