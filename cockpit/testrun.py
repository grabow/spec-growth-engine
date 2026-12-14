"""Test runner: execute a node's project tests to produce the evidence that
acceptance criteria need (the `implemented -> verified` gate).

Picks the test command from the build manifest at the node's build root (reusing
the same build-root detection as the coder), runs it there, and streams output.
This is deterministic (no AI): it only selects and launches the project's own
test command.
"""
from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from agent.coder import build_root_for_node
from engine import attribution, lifecycle, testbase, testreport


# What the project says about its tests (<root>/.sge/test.json):
#   {"commands": {"<build root, relative to the project root>": "<command>"},
#    "timeout": <seconds>}
# A manifest only says which tool a project uses, not how it runs its suite --
# in parallel, without coverage, with a marker. The project's own command, once
# recorded, is the one `test` runs.
CONFIG = Path(".sge") / "test.json"
DEFAULT_TIMEOUT = 1800   # seconds: a run that outlasts it is stopped, not recorded


def _config(project_root: str | Path) -> dict:
    try:
        data = json.loads((Path(project_root) / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _key(build_root: str | Path, project_root: str | Path) -> str:
    """A build root as the config names it: relative to the project root."""
    try:
        rel = Path(build_root).resolve().relative_to(Path(project_root).resolve())
    except ValueError:
        return str(Path(build_root).resolve())
    return rel.as_posix() or "."


def recorded_command(build_root: str | Path, project_root: str | Path) -> list[str] | None:
    """The command the project recorded for `build_root`, if it recorded one."""
    cmd = (_config(project_root).get("commands") or {}).get(_key(build_root, project_root))
    return shlex.split(cmd) if isinstance(cmd, str) and cmd.strip() else None


def record_command(project_root: str | Path, build_root: str | Path, command: str,
                   timeout: int | None = None) -> str:
    """Record the project's own test command for `build_root` (and, if given, the
    time a run may take). Returns the key it was recorded under."""
    if not shlex.split(command):
        raise ValueError("an empty test command")
    cfg = _config(project_root)
    key = _key(build_root, project_root)
    cfg.setdefault("commands", {})[key] = command.strip()
    if timeout is not None:
        if timeout <= 0:
            raise ValueError("the timeout must be a positive number of seconds")
        cfg["timeout"] = timeout
    path = Path(project_root) / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return key


# --- the report a run writes --------------------------------------------------
# A run is read from its JUnit XML report where it writes one (engine/testreport,
# engine/testbase): the exit code does not say which tests ran. The command names
# the report itself -- `{report}` in it is a file the engine picks and reads --
# or the project says where its runner puts it (`reports` in .sge/test.json: a
# path or glob, relative to the build root).
REPORT_SLOT = "{report}"
_KNOWN_REPORTS = {            # where a manifest's default command leaves its reports
    "mvn": "target/surefire-reports/TEST-*.xml",
    "gradle": "build/test-results/test/*.xml",
    "gradlew": "build/test-results/test/*.xml",
}


def _report_file(build_root: str | Path, project_root: str | Path) -> Path:
    slug = "".join(c if c.isalnum() else "-" for c in _key(build_root, project_root)).strip("-")
    return (Path(project_root).resolve() / ".sge" / "tmp"
            / f"test-report-{slug or 'root'}.xml")


def with_report(build_root: str | Path, project_root: str | Path
                ) -> tuple[list[str] | None, str | None, bool]:
    """(the command to run, the glob its report is read from or None, whether the
    engine owns the report file). The recorded command with `{report}` filled in;
    the recorded place; for a manifest's default, the place its runner is known
    to use -- pytest is told to write one."""
    cmd = test_command(build_root, project_root)
    if cmd is None:
        return None, None, False
    own = _report_file(build_root, project_root)
    if any(REPORT_SLOT in part for part in cmd):
        return [part.replace(REPORT_SLOT, str(own)) for part in cmd], str(own), True
    place = (_config(project_root).get("reports") or {}).get(_key(build_root, project_root))
    if isinstance(place, str) and place.strip():
        return cmd, str(Path(build_root) / place.strip()), False
    if recorded_command(build_root, project_root) is None:
        if cmd[-1] == "pytest":
            return [*cmd, f"--junitxml={own}"], str(own), True
        known = _KNOWN_REPORTS.get(Path(cmd[0]).name)
        if known:
            return cmd, str(Path(build_root) / known), False
    return cmd, None, False


def report_files(pattern: str | None, since: float) -> list[Path]:
    """The report files a run wrote: those the glob names that are not older
    than the run. A report left by an earlier run is not this run's."""
    import glob
    if not pattern:
        return []
    out = []
    for name in sorted(glob.glob(pattern)):
        try:
            if Path(name).stat().st_mtime >= since - 1:
                out.append(Path(name))
        except OSError:
            pass
    return out


def record_report(project_root: str | Path, build_root: str | Path, place: str) -> None:
    """Record where the command leaves its JUnit report (a path or glob,
    relative to the build root)."""
    if not place.strip():
        raise ValueError("an empty report path")
    cfg = _config(project_root)
    cfg.setdefault("reports", {})[_key(build_root, project_root)] = place.strip()
    path = Path(project_root) / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def forget_report(project_root: str | Path, build_root: str | Path) -> None:
    cfg = _config(project_root)
    if (cfg.get("reports") or {}).pop(_key(build_root, project_root), None) is not None:
        (Path(project_root) / CONFIG).write_text(json.dumps(cfg, indent=2) + "\n",
                                                 encoding="utf-8")


def key(build_root: str | Path, project_root: str | Path) -> str:
    """A build root as the engine's records name it: relative to the project root."""
    return _key(build_root, project_root)


def timeout(project_root: str | Path) -> int:
    """How long one run may take before `test` stops it (seconds)."""
    value = _config(project_root).get("timeout")
    return value if isinstance(value, int) and value > 0 else DEFAULT_TIMEOUT


def test_command(build_root: str | Path, project_root: str | Path | None = None
                 ) -> list[str] | None:
    """The project's test command at `build_root`: the one it recorded
    (.sge/test.json), else the default for the manifest present there."""
    if project_root is not None:
        recorded = recorded_command(build_root, project_root)
        if recorded:
            return recorded
    return default_command(build_root)


def default_command(build_root: str | Path) -> list[str] | None:
    """The default test command for the manifest present in `build_root`."""
    p = Path(build_root)
    if (p / "pom.xml").is_file():
        return ["mvn", "-q", "test"]
    if any((p / m).is_file() for m in
           ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")):
        gradlew = p / "gradlew"
        return [str(gradlew) if gradlew.is_file() else "gradle", "test"]
    if (p / "pyproject.toml").is_file() or (p / "setup.py").is_file():
        return ["uv", "run", "pytest"]
    if (p / "Cargo.toml").is_file():
        return ["cargo", "test"]
    if (p / "go.mod").is_file():
        return ["go", "test", "./..."]
    if (p / "pubspec.yaml").is_file():
        text = (p / "pubspec.yaml").read_text(encoding="utf-8", errors="ignore")
        return ["flutter", "test"] if "flutter" in text else ["dart", "test"]
    if (p / "package.json").is_file():
        return ["npm", "test"]
    return None


def covered(nodes: dict[str, dict], project_root: str, build_root: str | Path) -> list[str]:
    """The nodes a run at `build_root` covers: every node whose build root it is."""
    return sorted(k for k, nd in nodes.items()
                  if str(build_root_for_node(nd, project_root)) == str(build_root))


def record(nodes: dict[str, dict], project_root: str, build_root: str | Path,
           passed: bool, command: str, started: str) -> list[str]:
    """Record a finished run as test evidence for every node it covers, with the
    test files attributed to each (engine.attribution). Shared by the cockpit's
    Run Tests and `cli.py test`. Returns the covered node ids."""
    ids = covered(nodes, project_root, build_root)
    if ids:
        try:
            tests_by_node = attribution.attribute(nodes, project_root)
        except Exception:  # attribution is a refinement, never a blocker
            tests_by_node = None
        lifecycle.record_evidence(project_root, ids, "pass" if passed else "fail", command,
                                  str(build_root), tests_by_node=tests_by_node, at=started)
    return ids


def now() -> str:
    """The evidence timestamp format (local time, seconds)."""
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def build_roots(nodes: dict[str, dict], project_root: str) -> list[Path]:
    """Every distinct build root with a test command -- what `cli.py test` runs."""
    roots = {build_root_for_node(nd, project_root) for nd in nodes.values()}
    return sorted(r for r in roots if test_command(r, project_root) is not None)


def project_env() -> dict[str, str]:
    """The environment a PROJECT's tools get: the cockpit's own, minus its virtual
    environment. The cockpit runs in a uv venv of its own; handed on, VIRTUAL_ENV
    made every `uv run` in the project warn that it does not match -- with the
    cockpit's path in it -- in every test run and every session of C."""
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)
    return env


def clear_report(pattern: str | None, own: bool) -> None:
    """Before a run: the engine's own report file is gone, its directory there."""
    if own and pattern:
        Path(pattern).parent.mkdir(parents=True, exist_ok=True)
        Path(pattern).unlink(missing_ok=True)


def read_report(pattern: str | None, own: bool, since: float) -> dict[str, str] | None:
    """After a run: its tests, or None when the command names no report."""
    if not pattern:
        return None
    results = testreport.parse(report_files(pattern, since))
    if own:
        Path(pattern).unlink(missing_ok=True)
    return results


def verdict(project_root: str | Path, build_root: str | Path, code: int,
            results: dict[str, str] | None, shown: str) -> tuple[bool, str, list[str]]:
    """(green?, the summary or "" when the runner's last line says it, the lines
    worth showing) of a finished run -- the ONE judgement, for `cli.py test` and
    the cockpit's Run Tests: against the test base where there is one, else by
    the exit code. A green run moves the base on."""
    base = testbase.load(project_root)
    base_root = ((base or {}).get("roots") or {}).get(_key(build_root, project_root))
    if base_root is None:
        red = sorted(t for t, v in (results or {}).items() if v == testreport.FAIL)
        detail = ([f"      {len(red)} fail:"] + [f"        {t}" for t in red[:testbase.CAP]]
                  if red else [])
        detail.append("      (no test base: this run is read from its exit code. "
                      + ("The command names no report: see `test ROOT --command`)"
                         if results is None else
                         "Measure one before the code changes: `test ROOT --baseline`)"))
        return code == 0, "", detail
    if not results:
        return False, ("the run wrote no report; with a test base, a run is read from "
                       "its report"), []
    files_now = testbase.files(project_root, build_root)
    judged = testbase.judge(base_root, results, files_now, project_root)
    passed, why = testbase.green(judged, code)
    if passed:                                   # a green run is the base from here on
        base["roots"][_key(build_root, project_root)] = testbase.root_record(
            shown, results, files_now, base_root)
        testbase.save(project_root, base)
    return passed, (f"{judged['total']} test(s) ran, {judged['new']} new"
                    + (f" -- {why}" if why else "")), testbase.lines(judged)


def run_tests(node: dict, project_root: str
              ) -> tuple[subprocess.Popen, Path, str, Callable[[int], tuple]]:
    """Run the project's tests at the node's build root (the cockpit's Run Tests).

    Returns (streamable Popen, build_root, the command as recorded, finish):
    `finish(exit code)`, called once the run has ended, is its `verdict`. Raises
    ValueError if no recognized build manifest is found.
    """
    root = build_root_for_node(node, project_root)
    cmd, pattern, own = with_report(root, project_root)
    if cmd is None:
        raise ValueError(f"no recognized build manifest in {root}; cannot run tests")
    shown = " ".join(test_command(root, project_root))
    clear_report(pattern, own)
    since = time.time()
    proc = subprocess.Popen(
        cmd, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        env=project_env(),
    )

    def finish(code: int) -> tuple[bool, str, list[str]]:
        return verdict(project_root, root, code, read_report(pattern, own, since), shown)

    return proc, root, shown, finish


def run_bounded(cmd: list[str], cwd: str | Path, limit: int, out=None) -> tuple[int | None, str]:
    """Run `cmd` in `cwd`, streaming its output (stdout and stderr) to `out` as it
    comes -- a log shows progress, not silence until the end -- and stop it, with
    everything it started, once it has run `limit` seconds. Returns (exit code,
    last non-empty line); the exit code is None when the run was stopped."""
    out = out or sys.stdout
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace",
                            env=project_env(), start_new_session=True)
    stopped = threading.Event()

    def stop() -> None:
        stopped.set()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    timer = threading.Timer(limit, stop)
    timer.start()
    last = ""
    try:
        for line in proc.stdout:  # type: ignore[union-attr]
            out.write(line)
            out.flush()
            if line.strip():
                last = line.strip()
        proc.wait()
    finally:
        timer.cancel()
    return (None if stopped.is_set() else proc.returncode), last
