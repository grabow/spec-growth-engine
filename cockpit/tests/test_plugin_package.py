"""The plugin as it is installed: one marketplace, one plugin, the engine inside.

`claude plugin install sge --marketplace grabow/spec-growth-engine` copies what
the marketplace entry's `source` names and nothing else. The engine is not part
of a harness: if the copy does not carry `cockpit/`, every skill's first command
fails on the user's machine and on none of ours. These tests hold the parts of
that packaging that a move of a directory would silently break.
"""
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MANIFEST = REPO / ".claude-plugin"


def _json(name):
    return json.loads((MANIFEST / name).read_text(encoding="utf-8"))


def test_the_marketplace_offers_the_plugin_as_the_whole_repository():
    plugin, market = _json("plugin.json"), _json("marketplace.json")
    entries = [e for e in market["plugins"] if e["name"] == plugin["name"]]
    assert len(entries) == 1
    # the whole repository: a narrower source would leave the engine behind
    assert entries[0]["source"] == "./"


def test_the_engine_is_where_the_wrappers_look_for_it():
    for name, entry in (("sge", "cli.py"), ("sge-show", "app.py")):
        wrapper = REPO / "bin" / name
        assert os.access(wrapper, os.X_OK), f"bin/{name} is not executable"
        found = re.search(r'ENGINE="\$\{SGE_ENGINE:-\$HERE/([^}"]+)\}"',
                          wrapper.read_text(encoding="utf-8"))
        assert found, f"bin/{name} no longer says where the engine is"
        assert (wrapper.parent / found.group(1) / entry).is_file()


def test_every_skill_and_role_is_where_the_harness_reads_it():
    skills = sorted(p.parent.name for p in (REPO / "skills").glob("*/SKILL.md"))
    assert skills == ["adopt", "check", "decide", "delegate", "extend", "goal", "run", "show"]
    agents = sorted(p.stem for p in (REPO / "agents").glob("*.md"))
    assert agents == ["coder", "planner", "reviewer"]


def test_only_the_user_can_run_the_skill_that_sets_the_delegation():
    # H's switch: a skill the agent could invoke would be the agent's switch
    head = (REPO / "skills" / "delegate" / "SKILL.md").read_text(encoding="utf-8")
    head = head.split("---")[1]
    assert "disable-model-invocation: true" in head
    for name in ("run", "decide", "check", "extend", "goal", "show", "adopt"):
        text = (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert "sge delegate . on" not in text or "is H's switch" in text, name


def test_the_install_line_names_this_plugin_and_this_marketplace():
    plugin, market = _json("plugin.json"), _json("marketplace.json")
    repo = plugin["repository"].removeprefix("https://github.com/")
    line = f"claude plugin install {plugin['name']} --marketplace {repo}"
    for doc in ("README.md", "PLUGIN.md", "cockpit/QUICKSTART.md", "cockpit/MANUAL.md"):
        assert line in (REPO / doc).read_text(encoding="utf-8"), doc
    # the two-step form, for a harness that has no --marketplace
    assert (f"claude plugin install {plugin['name']}@{market['name']}"
            in (REPO / "PLUGIN.md").read_text(encoding="utf-8"))


def test_the_export_carries_every_part_of_the_plugin():
    publish = REPO / "publish.py"
    if not publish.is_file():
        return                          # in the export itself: nothing to export
    text = publish.read_text(encoding="utf-8")
    listed = re.search(r"PUBLISH = \((.*?)\)", text, re.S).group(1)
    for part in (".claude-plugin/", "skills/", "agents/", "bin/", "cockpit/"):
        assert f'"{part}"' in listed, f"{part} is not exported"
