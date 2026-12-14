"""A test run, test by test: what a JUnit XML report says.

The exit code of a test command says one thing -- something failed, or nothing
did. It does not say WHICH tests ran. A command that leaves a failing test out
exits green. So where a run writes a report, the engine reads the run from the
report and not from the command (engine/testbase.py holds what it is judged
against).

JUnit XML is what the runners share: pytest (--junitxml), Maven Surefire, Gradle,
Jest (jest-junit), Go (gotestsum), Cargo (nextest).

  parse(paths)   {test id: "pass" | "fail" | "skip"} over every report file
  split(id)      (classname, name)
  bare(name)     a test's name without its parameters: `test_a[x-1]` -> `test_a`
"""
from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree

PASS, FAIL, SKIP = "pass", "fail", "skip"
_SEP = "::"
_PARAMS = re.compile(r"\[.*\]$", re.DOTALL)
# a test in two report files (a suite run in parts) ran if it ran in one of them
_RANK = {FAIL: 2, PASS: 1, SKIP: 0}


def test_id(classname: str, name: str) -> str:
    return f"{classname}{_SEP}{name}" if classname else name


def split(tid: str) -> tuple[str, str]:
    classname, sep, name = tid.partition(_SEP)
    return (classname, name) if sep else ("", classname)


def bare(name: str) -> str:
    return _PARAMS.sub("", name) or name


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _status(case: ElementTree.Element) -> str:
    kinds = {_local(child.tag) for child in case}
    if kinds & {"failure", "error"}:
        return FAIL
    if "skipped" in kinds:
        return SKIP
    return PASS


def parse(paths: list[str | Path]) -> dict[str, str]:
    """Every test of the report files, with how it ended. A file that is not
    readable XML counts for nothing: a run that died while writing it is then
    short of tests, and is judged so."""
    out: dict[str, str] = {}
    for path in paths:
        try:
            root = ElementTree.parse(str(path)).getroot()
        except (OSError, ElementTree.ParseError):
            continue
        for case in root.iter():
            if _local(case.tag) != "testcase":
                continue
            tid = test_id(case.get("classname") or "", case.get("name") or "")
            if not tid:
                continue
            status = _status(case)
            if tid not in out or _RANK[status] > _RANK[out[tid]]:
                out[tid] = status
    return out
