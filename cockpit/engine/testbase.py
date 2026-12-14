"""The test base: what a test run is judged against.

A run is green when the tests the project HAD still run and only those fail
that failed before anyone changed anything. Both are measured, not declared:

  the base   <root>/.sge/testbase.json -- every test of a full run on the
             untouched tree, with how it ended (pass, fail, skip), and a
             fingerprint of every test file. `test --baseline` measures it.

  a run      is read from its report (engine/testreport.py), test by test:

    unexpected   fails, and did not fail in the base               -> not green
    missing      passed in the base, not in the run, and its code
                 is as it was: it was left out, not removed        -> not green
    skipped      passed in the base, skipped now, code as it was   -> not green
    known        failed in the base, fails still                   -> tolerated
    fixed        failed in the base, passes now
    gone         in the base, not in the run, and its code changed
                 or went: the gate's question (a changed baseline
                 test is a contract change), not the run's

So a command cannot make a run green by what it leaves out: `--deselect`, a
`-k` expression, a marker and a sub-directory all show up as tests that did not
run. And a test that was red before the work began does not have to be taken
out of the command to get a green run.

A green run moves the base on: its tests are the base from then on (a new test
is held, a fixed one stays fixed).

"Its code is as it was" is read from the fingerprints. For a Python test it is
the test function's own; a parametrized test that lost only some of its cases
is also explained by a changed helper or module-level value of its file (the
cases come from there). A sibling test that changed explains nothing. Where a
file has one fingerprint (all but Python), a changed file explains its tests.
Limit: cases generated from another file (a data directory, a conftest) that
change with the test file untouched read as "left out" -- H measures the base
again.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from . import adoption, attribution, testreport
from .testreport import FAIL, PASS, SKIP

_FILE = Path(".sge") / "testbase.json"
_SHORT = {PASS: "p", FAIL: "f", SKIP: "s"}
_LONG = {v: k for k, v in _SHORT.items()}
CAP = 20   # names shown per group


def path(root: str | Path) -> Path:
    return Path(root) / _FILE


def load(root: str | Path) -> dict | None:
    """The base, or None when none was measured (or it cannot be read)."""
    try:
        data = json.loads(path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("roots"), dict) else None


def save(root: str | Path, data: dict) -> None:
    p = path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    # compact: the base of a real suite holds every test and every test function
    p.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n",
                 encoding="utf-8")


def pack(results: dict[str, str]) -> dict[str, dict[str, str]]:
    """{id: status} as it is stored: {classname: {name: p|f|s}}."""
    out: dict[str, dict[str, str]] = {}
    for tid, status in results.items():
        classname, name = testreport.split(tid)
        out.setdefault(classname, {})[name] = _SHORT[status]
    return out


def unpack(stored: dict) -> dict[str, str]:
    return {testreport.test_id(classname, name): _LONG.get(mark, PASS)
            for classname, names in (stored or {}).items()
            for name, mark in names.items()}


def files(project_root: str | Path, build_root: str | Path) -> dict[str, dict[str, str]]:
    """{test file, relative to the project root: {name: fingerprint}} for every
    test file under `build_root` -- the fingerprints adoption keeps: per function
    and for the module level (Python), else one for the file, under the name ""."""
    root = Path(project_root).resolve()
    out: dict[str, dict[str, str]] = {}
    for f in attribution.find_test_files(Path(build_root).resolve()):
        try:
            rel = Path(f).resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        out[rel] = {key.partition("::")[2]: digest
                    for key, digest in adoption.test_entries(Path(f), rel).items()}
    return out


def root_record(command: str, results: dict[str, str], files_now: dict,
                before: dict | None = None) -> dict:
    """What is kept of a build root: the run's tests and the test files as they
    are. `before` is the base this run moves on: a test that failed there and
    did not run now stays known -- it is tolerated when it comes back."""
    kept = {t: FAIL for t, was in unpack((before or {}).get("tests")).items()
            if was == FAIL and t not in results}
    return {"command": command, "tests": pack({**kept, **results}), "files": files_now}


# ------------------------------------------------------------------ judging ---
def _index(rels) -> dict[str, list[str]]:
    """Every dotted tail of a test file's path -> the files it names:
    `pkg/tests/test_a.py` answers to `test_a`, `tests.test_a`, `pkg.tests.test_a`."""
    index: dict[str, list[str]] = {}
    for rel in sorted(rels):
        parts = Path(rel).with_suffix("").parts
        for i in range(len(parts)):
            index.setdefault(".".join(parts[i:]), []).append(rel)
    return index


def _file_of(classname: str, index: dict[str, list[str]]) -> tuple[str | None, str]:
    """The test file a report's classname names, and what is left of the
    classname (a test class): the longest leading part that is a file."""
    parts = classname.split(".") if classname else []
    for k in range(len(parts), 0, -1):
        hit = index.get(".".join(parts[:k]))
        if hit:
            return hit[0], ".".join(parts[k:])
    return None, ""


def _helpers(entries: dict[str, str]) -> dict[str, str]:
    """A file's fingerprints that are not tests: helpers, fixtures, module level."""
    return {k: v for k, v in entries.items()
            if not k.rpartition(".")[2].lower().startswith("test")}


def judge(base_root: dict, results: dict[str, str], files_now: dict,
          project_root: str | Path) -> dict:
    """A run against the base of its build root (the module docstring's groups),
    each a sorted list of test ids, plus `total` and `new` counts."""
    base = unpack(base_root.get("tests"))
    old_files = base_root.get("files") or {}
    index = _index(set(old_files) | set(files_now))
    present = {(testreport.split(t)[0], testreport.bare(testreport.split(t)[1]))
               for t in results}
    texts: dict[str, str] = {}

    def named_somewhere(name: str) -> bool:
        word = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])")
        for rel in files_now:
            if rel not in texts:
                try:
                    texts[rel] = (Path(project_root) / rel).read_text(
                        encoding="utf-8", errors="ignore")
                except OSError:
                    texts[rel] = ""
            if word.search(texts[rel]):
                return True
        return False

    def explained(tid: str, partial: bool) -> bool:
        classname, name = testreport.split(tid)
        fn = testreport.bare(name)
        rel, rest = _file_of(classname, index)
        if rel is None and not classname:     # a module that did not load: its name
            rel, rest = _file_of(name, index)
            fn = ""
        if rel is None:                       # a report that names no file
            return not named_somewhere(fn)
        old, new = old_files.get(rel), files_now.get(rel)
        if old is None or new is None:        # the file is new, or gone
            return True
        if old == new:
            return False
        key = f"{rest + '.' if rest and fn else rest}{fn}"
        if key not in old:                    # one fingerprint for the file
            return True
        if old[key] != new.get(key):
            return True
        return partial and _helpers(old) != _helpers(new)

    out: dict = {k: [] for k in ("unexpected", "known", "fixed", "missing", "skipped", "gone")}
    for tid, status in results.items():
        was = base.get(tid)
        if status == FAIL:
            out["known" if was == FAIL else "unexpected"].append(tid)
        elif status == PASS and was == FAIL:
            out["fixed"].append(tid)
    for tid, was in base.items():
        if was != PASS:
            continue    # skipped: it did not run in the base either. Failing: it
                        # is tolerated, so leaving it out gains a run nothing
        now = results.get(tid)
        classname, name = testreport.split(tid)
        if now is None:
            partial = (classname, testreport.bare(name)) in present
            out["gone" if explained(tid, partial) else "missing"].append(tid)
        elif now == SKIP and not explained(tid, True):
            out["skipped"].append(tid)
    for group in out.values():
        group.sort()
    out["total"] = len(results)
    out["new"] = sum(1 for t in results if t not in base)
    return out


def green(verdict: dict, code: int | None) -> tuple[bool, str]:
    """Is the run green, and if not, the one-line reason."""
    if not verdict["total"]:
        return False, "the report names no test"
    for group, why in (("unexpected", "test(s) fail that did not fail in the base"),
                       ("missing", "test(s) of the base did not run"),
                       ("skipped", "test(s) that ran in the base are skipped")):
        if verdict[group]:
            return False, f"{len(verdict[group])} {why}"
    if code not in (0, None) and not verdict["known"]:
        return False, (f"the command failed (exit {code}) though the report names no "
                       "failing test")
    return True, ""


def lines(verdict: dict) -> list[str]:
    """The groups worth a line, with the first names of each."""
    labels = (("unexpected", "FAIL, not failing in the base"),
              ("missing", "NOT RUN, though in the base and unchanged"),
              ("skipped", "SKIPPED, though they ran in the base"),
              ("known", "fail as in the base (tolerated)"),
              ("fixed", "failed in the base, pass now"),
              ("gone", "of the base no longer exist as they were (the gate's question)"))
    out = []
    for group, label in labels:
        ids = verdict[group]
        if not ids:
            continue
        out.append(f"      {len(ids)} {label}:")
        out += [f"        {t}" for t in ids[:CAP]]
        if len(ids) > CAP:
            out.append(f"        ... and {len(ids) - CAP} more")
    return out


# ---------------------------------------------------- measuring: on what tree ---
def tree_changes(root: str | Path) -> list[str] | None:
    """Source and test files that differ from the adopted state -- what must be
    empty for the tree to be the one a base is measured on. None when it cannot
    be told (not adopted, no commit recorded, no git)."""
    try:
        base = adoption.load(root)
    except (OSError, ValueError):
        return None
    commit = ((base or {}).get("adopted") or {}).get("commit")
    if not commit:
        return None
    names: set[str] = set()
    for args in (["diff", "--name-only", commit, "--"],
                 ["ls-files", "--others", "--exclude-standard"]):
        try:
            run = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                                 text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        if run.returncode != 0:
            return None
        names.update(line.strip() for line in run.stdout.splitlines() if line.strip())
    exts = adoption.scope_extensions(root)
    return sorted(n for n in names
                  if Path(n).suffix in exts or attribution.is_test_file(n))


def stamp(by: str, state: str, root: str | Path) -> dict:
    mark = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "by": by, "state": state}
    commit = adoption._commit(Path(root))
    if commit:
        mark["commit"] = commit
    return mark
