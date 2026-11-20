"""What is left of the cockpit's part in the autonomy switches: the node tree it
shows, the audit log, Save's HARD confirm, and the delegation switch. (The draft
gate D0..D2 went with drafting: specs are drafted by P in the agent harness.)"""
import json

import pytest

import app
from engine import autonomy, lifecycle


def test_node_tree_children_orders_ownership_tree():
    nodes = {
        "api.hello": {"parent": "api"},
        "app": {"parent": None},
        "orphan": {"parent": "missing"},
        "api": {"parent": "app"},
        "data": {"parent": "app"},
    }
    children = app._node_tree_children(nodes)
    assert children[""] == ["app", "orphan"]
    assert children["app"] == ["api", "data"]
    assert children["api"] == ["api.hello"]
    assert children["api.hello"] == []


def test_node_graph_layout_places_root_above_children():
    nodes = {
        "api.hello": {"parent": "api"},
        "app": {"parent": None},
        "api": {"parent": "app"},
        "data": {"parent": "app"},
    }
    positions, edges = app._node_graph_layout(nodes)
    assert ("app", "api") in edges
    assert ("api", "api.hello") in edges
    assert positions["app"][1] < positions["api"][1] < positions["api.hello"][1]
    assert positions["data"][1] == positions["api"][1]


def test_log_autonomy_appends_jsonl(tmp_path):
    lifecycle.log_autonomy(str(tmp_path), {"node": "a", "draft_gate": 2, "action": "auto-saved"})
    lifecycle.log_autonomy(str(tmp_path), {"node": "b", "draft_gate": 2,
                                           "action": "escalated", "reason": "low confidence"})
    lines = (tmp_path / ".sge" / "autonomy.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    r0, r1 = json.loads(lines[0]), json.loads(lines[1])
    assert r0["node"] == "a" and r0["action"] == "auto-saved" and "at" in r0
    assert r1["reason"] == "low confidence"


class _Cockpit:
    """Just enough of app.Cockpit to save a spec without Tk."""
    _assess = app.Cockpit._assess
    _persist_spec = app.Cockpit._persist_spec
    _record_accepted = app.Cockpit._record_accepted

    def __init__(self, root):
        self.root_dir, self.arch, self.view = str(root), "", None
        self.config_data, self.target = {}, {}
        self.reload_nodes()

    def _set(self, *_):
        pass

    def reload_nodes(self):
        from engine import parser
        self.nodes = parser.load_nodes(self.root_dir)


def _log(root):
    path = root / ".sge" / "autonomy.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---- manual Save: a HARD change set asks H first (every level) ----------------

class _SaveCockpit(_Cockpit):
    save_spec = app.Cockpit.save_spec

    def __init__(self, root, nid, text):
        super().__init__(root)
        self.guidance, self._nid, self._text, self.said = "guidance", nid, text, ""

    def _target(self):
        return self._nid

    def _get(self, _widget):
        return self._text

    def _set(self, widget, text=""):
        if widget == "guidance":
            self.said = text


@pytest.mark.parametrize("answer", [False, True])
def test_save_asks_before_writing_a_hard_change(graph_root, monkeypatch, answer):
    asked = []
    monkeypatch.setattr(app.messagebox, "askyesno",
                        lambda title, msg: asked.append(msg) or answer)
    spec = graph_root / "util" / "SPEC.md"
    before = spec.read_text(encoding="utf-8")
    cockpit = _SaveCockpit(graph_root, "util", before.replace("log()", "write(line)"))
    cockpit.save_spec()
    [question] = asked
    assert "consumed by api.hello" in question
    assert ("write(line)" in spec.read_text(encoding="utf-8")) is answer
    assert cockpit.said.startswith("Wrote" if answer else "Not saved.")


def test_save_does_not_ask_about_a_soft_change(graph_root, monkeypatch):
    monkeypatch.setattr(app.messagebox, "askyesno",
                        lambda *_: pytest.fail("a SOFT change needs no confirmation"))
    spec = graph_root / "util" / "SPEC.md"
    cockpit = _SaveCockpit(graph_root, "util", spec.read_text(encoding="utf-8")
                           .replace("log()", "log()\n  - flush()"))
    cockpit.save_spec()
    assert "flush()" in spec.read_text(encoding="utf-8")
    assert "change set util: SOFT" in cockpit.said


# ---- with an accepted state: the cockpit measures against it, and records ----

def _track(root):
    from engine import accepted, parser
    accepted.accept_all(parser.load_nodes(root), root, by="setup")


def _agent_breaks_util(root):
    """What an agent does headless: edit the file, no Save, no dialog."""
    spec = root / "util" / "SPEC.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("log()", "write(line)"),
                    encoding="utf-8")


def test_save_asks_about_a_hard_change_an_agent_left_pending(graph_root, monkeypatch):
    """On disk the edit is a typo fix (NONE). Against the accepted state it still
    carries the agent's unaccepted removal of log() -- that is what H must see."""
    _track(graph_root)
    _agent_breaks_util(graph_root)
    asked = []
    monkeypatch.setattr(app.messagebox, "askyesno",
                        lambda title, msg: asked.append(msg) or True)
    text = (graph_root / "util" / "SPEC.md").read_text(encoding="utf-8")
    cockpit = _SaveCockpit(graph_root, "util", text.rstrip() + "\nTypo fixed.\n")
    cockpit.save_spec()
    [question] = asked
    assert "log()" in question and "ACCEPTED state" in question
    assert "Recorded as accepted by H" in cockpit.said
    from engine import accepted, parser
    assert accepted.pending(parser.load_nodes(graph_root), graph_root) == []


# ---- the delegation switch in the cockpit ----------------------------------------
#
# The delegation acts on PENDING HARD changes and is a per-project switch; a run
# is not a level at all. (There was a slider beside it: the draft gate.)

def test_the_cockpit_has_no_draft_gate_left():
    import inspect
    build = inspect.getsource(app.Cockpit.__init__)
    assert "autonomy_scale" not in build and "DRAFT_MAX" not in build
    assert not hasattr(autonomy, "DRAFT_MAX")
    assert "self.delegation_box" in build, "the delegation switch stays"


class _DelegationCockpit:
    """Just enough of app.Cockpit to work the delegation switch without Tk."""
    _on_delegation = app.Cockpit._on_delegation
    _render_delegation = app.Cockpit._render_delegation

    class _Var:
        def __init__(self, value=False):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class _Label:
        def __init__(self):
            self.text = ""

        def config(self, text):
            self.text = text

    def __init__(self, root, wanted):
        self.root_dir = str(root)
        self.delegation = self._Var()
        self.delegation_box, self.delegation_label = object(), self._Label()
        self.guidance, self.said = object(), ""
        self._render_delegation()
        self.delegation.set(wanted)

    def _set(self, _where, text):
        self.said = text


def test_h_delegates_from_the_cockpit_and_it_is_recorded(graph_root, monkeypatch):
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *a, **k: True)
    cockpit = _DelegationCockpit(graph_root, True)
    cockpit._on_delegation()
    assert autonomy.delegated(graph_root)
    assert _log(graph_root)[-1]["action"] == "delegation" and _log(graph_root)[-1]["actor"] == "H"
    assert "H' may accept" in cockpit.delegation_label.text
    assert "Requests" in cockpit.said


def test_a_declined_delegation_changes_nothing(graph_root, monkeypatch):
    asked = []
    monkeypatch.setattr(app.messagebox, "askyesno",
                        lambda *a, **k: asked.append(a) or False)
    cockpit = _DelegationCockpit(graph_root, True)
    cockpit._on_delegation()
    assert asked, "delegating must be asked for, once"
    assert not autonomy.delegated(graph_root) and cockpit.delegation.get() is False


def test_taking_it_back_is_not_asked_about(graph_root, monkeypatch):
    autonomy.set_delegation(graph_root, True, by="setup")
    monkeypatch.setattr(app.messagebox, "askyesno",
                        lambda *a, **k: pytest.fail("revoking needs no confirmation"))
    cockpit = _DelegationCockpit(graph_root, False)
    cockpit._on_delegation()
    assert not autonomy.delegated(graph_root)
    assert "yours" in cockpit.delegation_label.text


def test_the_switch_shows_what_the_project_says_not_what_was_clicked(graph_root):
    """`cli.py delegate` and a run's setup write the same file; opening a project
    must read it."""
    autonomy.set_delegation(graph_root, True, by="cli")
    cockpit = _DelegationCockpit(graph_root, False)
    cockpit._render_delegation()
    assert cockpit.delegation.get() is True
