import pytest

import testrun


@pytest.mark.parametrize("manifest,expected", [
    ("pom.xml", ["mvn", "-q", "test"]),
    ("build.gradle.kts", ["gradle", "test"]),
    ("Cargo.toml", ["cargo", "test"]),
    ("go.mod", ["go", "test", "./..."]),
    ("package.json", ["npm", "test"]),
])
def test_command_selection(tmp_path, manifest, expected):
    (tmp_path / manifest).write_text("x", encoding="utf-8")
    assert testrun.test_command(tmp_path) == expected


def test_python_uses_uv_pytest(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    assert testrun.test_command(tmp_path) == ["uv", "run", "pytest"]


def test_flutter_vs_dart(tmp_path):
    (tmp_path / "pubspec.yaml").write_text("name: x\nflutter:\n  sdk: flutter\n", encoding="utf-8")
    assert testrun.test_command(tmp_path) == ["flutter", "test"]
    (tmp_path / "pubspec.yaml").write_text("name: x\ndependencies:\n  args: ^2.0.0\n", encoding="utf-8")
    assert testrun.test_command(tmp_path) == ["dart", "test"]


def test_gradlew_preferred_when_present(tmp_path):
    (tmp_path / "build.gradle").write_text("x", encoding="utf-8")
    (tmp_path / "gradlew").write_text("#!/bin/sh\n", encoding="utf-8")
    cmd = testrun.test_command(tmp_path)
    assert cmd[0].endswith("gradlew") and cmd[1] == "test"


def test_no_manifest_returns_none(tmp_path):
    assert testrun.test_command(tmp_path) is None


# --- the project's own test command, and a bounded run ---------------------------

def test_a_recorded_command_wins_over_the_manifests_default(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    assert testrun.test_command(tmp_path, tmp_path) == ["uv", "run", "pytest"]
    key = testrun.record_command(tmp_path, tmp_path, "uv run pytest -n auto --no-cov")
    assert key == "."
    assert testrun.test_command(tmp_path, tmp_path) == ["uv", "run", "pytest", "-n", "auto",
                                                       "--no-cov"]
    # without the project root, only the manifest speaks
    assert testrun.test_command(tmp_path) == ["uv", "run", "pytest"]


def test_a_command_is_recorded_per_build_root(tmp_path):
    sub = tmp_path / "server"
    sub.mkdir()
    (sub / "go.mod").write_text("module x\n", encoding="utf-8")
    assert testrun.record_command(tmp_path, sub, "go test -short ./...") == "server"
    assert testrun.test_command(sub, tmp_path) == ["go", "test", "-short", "./..."]
    assert testrun.recorded_command(tmp_path, tmp_path) is None


def test_the_timeout_is_recorded_and_defaults(tmp_path):
    assert testrun.timeout(tmp_path) == testrun.DEFAULT_TIMEOUT
    testrun.record_command(tmp_path, tmp_path, "make test", timeout=900)
    assert testrun.timeout(tmp_path) == 900
    with pytest.raises(ValueError):
        testrun.record_command(tmp_path, tmp_path, "   ")


def test_a_bounded_run_streams_and_reports_the_last_line(tmp_path):
    import io
    out = io.StringIO()
    code, last = testrun.run_bounded(["sh", "-c", "echo one; echo; echo two 1>&2"],
                                     tmp_path, 30, out)
    assert (code, last) == (0, "two")
    assert "one" in out.getvalue() and "two" in out.getvalue()


def test_a_run_past_its_limit_is_stopped_with_what_it_started(tmp_path):
    import io
    import time
    started = time.monotonic()
    code, _ = testrun.run_bounded(["sh", "-c", "sleep 30 & sleep 30"], tmp_path, 1,
                                  io.StringIO())
    assert code is None
    assert time.monotonic() - started < 10
