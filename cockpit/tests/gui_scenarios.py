"""GUI scenarios for the Requests window, run as SEPARATE processes.

Why a subprocess per scenario: driven in-process under pytest, the cockpit hung
in Tk's update() right after a Grant, while the identical steps ran in under a
second as a plain script. A fresh interpreter per scenario sidestepped it, gives
each scenario its own Tk, and turns a hang into a timeout failure instead of a
frozen suite. See test_requests_window.py.

The hang itself is understood now, and gone: `update()` returns only when the
event queue runs dry, and after an action on a window that is not on screen it
never does. Nothing here calls it -- `_settle` takes the pending events one at a
time, with a limit (see below). That is what let the windows be WITHDRAWN: a
suite has no business taking the screen and the focus, once per scenario, from
whoever is running it.

    python tests/gui_scenarios.py <name>     exit 0 ok, 1 failed, 77 no Tk
"""
import sys
import tempfile
import pathlib
import _tkinter
import tkinter as tk
from tkinter import ttk

TK_UNAVAILABLE = 77


def _project() -> pathlib.Path:
    root = pathlib.Path(tempfile.mkdtemp()) / "proj"
    root.mkdir()
    (root / "ARCHITECTURE.md").write_text("# Architecture\n\n## Decisions (ADRs)\n- TODO\n")
    (root / "SPEC.md").write_text("---\nid: svc\nparent: null\nkind: container\n"
                                  "contract: {purpose: x}\ncode: []\nstatus: specd\n---\n# svc\n")
    (root / "gui").mkdir()
    (root / "gui" / "SPEC.md").write_text(
        "---\nid: svc.gui\nparent: svc\nkind: component\ncontract: {purpose: y}\ncode: []\n"
        "waiver:\n  state: requested\n  kind: known-gap\n  reason: choose() does not raise\n"
        "status: implemented\n---\n# gui\n")
    (root / "tkwin").mkdir()
    (root / "tkwin" / "SPEC.md").write_text(
        "---\nid: svc.tkwin\nparent: svc\nkind: component\ncontract: {purpose: w}\ncode: []\n"
        "decision_requests:\n  - {target: ARCHITECTURE.md, proposal: 'ADR: use tkinter.', reason: gui}\n"
        "status: implemented\n---\n# t\n")
    return root


def _settle(widget, limit: int = 500) -> None:
    """Process what is pending, and stop. `update()` is what a Tk test reaches
    for, and it is also what hung this module before (see the docstring): it
    returns only when the queue runs dry, and with the windows withdrawn it
    never does -- eight seconds of stack dumps end inside tkinter's update().
    `dooneevent(DONT_WAIT)` takes ONE event and returns 0 when none is left, so
    a bounded loop does the same work and cannot hang."""
    widget.update_idletasks()
    taken = 0
    while taken < limit and widget.tk.dooneevent(_tkinter.DONT_WAIT):
        taken += 1


def _keep_off_the_screen() -> None:
    """Every window the cockpit opens is created WITHDRAWN.

    The scenarios drive the real widgets, which needs a real Tk -- but a mapped
    Tk window on macOS jumps to the front and takes the focus from whoever is
    running the suite, once per scenario. Withdrawn widgets still lay out,
    report their text and fire their commands, which is all a scenario reads.
    (The two modal dialogs -- NewNode, NewProject -- call grab_set, which needs
    a viewable window; no Requests scenario opens one.)"""
    created = tk.Toplevel.__init__

    def __init__(self, *a, **kw):
        created(self, *a, **kw)
        self.withdraw()

    tk.Toplevel.__init__ = __init__


def _cockpit(replies=()):
    import app
    import appconfig
    import tkinter.simpledialog as sd
    appconfig.CONFIG_PATH = pathlib.Path(tempfile.mkdtemp()) / "cockpit.json"  # never the real one
    errors = []
    app.messagebox.askyesno = lambda *a, **k: True
    app.messagebox.askyesnocancel = lambda *a, **k: True
    app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    it = iter(replies)
    sd.askstring = lambda *a, **k: next(it)
    root = _project()
    _keep_off_the_screen()
    try:
        c = app.Cockpit(str(root))
    except tk.TclError as exc:
        print(f"Tk cannot start here: {exc}")
        sys.exit(TK_UNAVAILABLE)
    c.withdraw()          # the main window, before the first update maps it
    _settle(c)
    c.errors, c.proj = errors, root
    return c


def _window(c):
    c.show_requests()
    _settle(c)
    win = [w for w in c.winfo_children() if isinstance(w, tk.Toplevel)][-1]

    def walk(w):
        yield w
        for ch in w.winfo_children():
            yield from walk(ch)

    tree = next(w for w in walk(win) if isinstance(w, ttk.Treeview))
    buttons = {w.cget("text"): w for w in walk(win) if isinstance(w, ttk.Button)}
    return tree, buttons


def _check(ok, message):
    if not ok:
        print("FAILED:", message)
        sys.exit(1)


def badge():
    """Regression: the first reload ran before the button existed, so a freshly
    opened project showed plain 'Requests' whatever was waiting."""
    c = _cockpit()
    _check(c.requests_button.cget("text") == "Requests (2)", c.requests_button.cget("text"))


def validate():
    c = _cockpit()
    c.run_validate()
    text = c.guidance.get("1.0", "end")
    _check("2 request(s) await YOUR decision" in text, text)


def grant():
    import frontmatter
    c = _cockpit(replies=("hartwig", "2099-01-01"))
    tree, buttons = _window(c)
    tree.selection_set(tree.get_children()[0])
    _settle(c)
    buttons["Grant..."].invoke()
    _settle(c)
    w = frontmatter.load(c.proj / "gui" / "SPEC.md").metadata["waiver"]
    _check((w["state"], w["owner"], w["expires"]) == ("granted", "hartwig", "2099-01-01"), w)
    _check(c.requests_button.cget("text") == "Requests (1)", c.requests_button.cget("text"))


def invalid_grant():
    import frontmatter
    c = _cockpit(replies=("hartwig", "soon"))
    tree, buttons = _window(c)
    tree.selection_set(tree.get_children()[0])
    _settle(c)
    buttons["Grant..."].invoke()
    _settle(c)
    _check(any("not a date" in e for e in c.errors), c.errors)
    state = frontmatter.load(c.proj / "gui" / "SPEC.md").metadata["waiver"]["state"]
    _check(state == "requested", state)


def stale():
    """A list gone stale on disk must not decide a request H never looked at."""
    c = _cockpit()
    tree, buttons = _window(c)
    tree.selection_set(tree.get_children()[1])
    _settle(c)
    spec = c.proj / "tkwin" / "SPEC.md"
    spec.write_text(spec.read_text().replace("use tkinter", "use Qt"))
    buttons["Accept (record ADR)"].invoke()
    _settle(c)
    _check(any("changed on disk" in e for e in c.errors), c.errors)
    _check("tkinter" not in (c.proj / "ARCHITECTURE.md").read_text(), "ADR written from a stale list")


def _pending_hard(c):
    """Track the project, then change the root's contract the way an agent would
    (on disk, no Save): a pending HARD change on `svc`, third in the list."""
    from engine import accepted, parser
    accepted.accept_all(parser.load_nodes(c.proj), c.proj, by="setup")
    spec = c.proj / "SPEC.md"
    spec.write_text(spec.read_text().replace("purpose: x", "purpose: z"))
    c.reload_nodes()
    _settle(c)


def _select_hard(c, tree):
    [row] = [i for i in tree.get_children() if tree.item(i, "values")[0] == "HARD"]
    tree.selection_set(row)
    _settle(c)


def hard_accept():
    """H' briefed the change in the harness (`prepare`) -> the brief is shown ->
    Accept change: accepted, and the log records the brief H had in front of it."""
    import json
    from engine import accepted, assist, parser
    c = _cockpit()
    _pending_hard(c)
    _check(c.requests_button.cget("text") == "Requests (3)", c.requests_button.cget("text"))
    assist.prepare(parser.load_nodes(c.proj), c.proj, lambda report, old, cur: {
        "recommendation": "accept", "confidence": 0.9, "summary": "purpose reworded",
        "risks": [], "alternatives": [], "model": "stub"})
    tree, buttons = _window(c)
    _check("Prepare (H')" not in buttons, "the cockpit calls no model: no Prepare here")
    _select_hard(c, tree)
    win = [w for w in c.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    shown = [w.get("1.0", "end") for w in _walk(win) if isinstance(w, tk.Text)]
    _check(any("H' recommends: ACCEPT" in t for t in shown), shown)
    buttons["Accept change"].invoke()
    _settle(c)
    _check(not c.errors, c.errors)
    _check(accepted.pending(parser.load_nodes(c.proj), c.proj) == [], "still pending")
    last = json.loads((c.proj / ".sge" / "autonomy.jsonl").read_text().splitlines()[-1])
    _check((last["action"], last["brief"]["recommendation"]) == ("accepted", "accept"), last)
    _check(c.requests_button.cget("text") == "Requests (2)", c.requests_button.cget("text"))


def hard_reject():
    """Reject with a reason: the change leaves H's inbox, and the gate blocks on it."""
    from engine import parser, validate
    c = _cockpit(replies=("keep the purpose",))
    _pending_hard(c)
    tree, buttons = _window(c)
    _select_hard(c, tree)
    buttons["Reject..."].invoke()
    _settle(c)
    _check(not c.errors, c.errors)
    report = validate.run(parser.load_nodes(c.proj), str(c.proj))
    _check("HARD CHANGE REJECTED on svc" in report and "keep the purpose" in report, report)
    _check(c.requests_button.cget("text") == "Requests (2)", c.requests_button.cget("text"))


def new_project_scrolls():
    """The New Project form is taller than a laptop screen once the goal fields
    are open: it scrolls, its buttons stay outside the scrolled part, and
    opening the goal scrolls the new fields into view."""
    import app
    c = _cockpit()
    app.GroundworkDialog.grab_set = lambda self: None     # modal needs a viewable window
    d = app.GroundworkDialog(c, str(c.proj))
    _settle(d)
    canvas = d._canvas
    _check(int(canvas.cget("height")) <= d.winfo_screenheight() - 200,
           "the form is taller than the screen allows")
    buttons = [w for w in _walk(d) if isinstance(w, ttk.Button)
               and w.cget("text") in ("Lay the floor", "Cancel")]
    _check(len(buttons) == 2, "the buttons are gone")
    _check(not any(str(b).startswith(str(canvas)) for b in buttons),
           "the buttons scroll away with the form")
    d.wants_run.set(True)
    d._toggle_goal()
    _settle(d)
    _check(d.goal_frame.winfo_manager() == "grid", "the goal fields did not open")
    top, bottom = canvas.yview()
    _check(bottom == 1.0, f"the goal fields are not scrolled into view: {canvas.yview()}")
    d.wants_run.set(False)
    d._toggle_goal()
    _check(d.goal_frame.winfo_manager() == "", "the goal fields did not close")
    d._cancel()


def new_project_over_a_floor_keeps_the_dialog():
    """A floor is laid once. Over an existing one the dialog says so -- and
    stays open, so what was typed, and what P proposed, is not lost -- and it
    names the way to change the goal of a project that exists."""
    import app
    c = _cockpit()
    app.GroundworkDialog.grab_set = lambda self: None
    said = []
    app.messagebox.showerror = lambda title, msg, **k: said.append(msg)
    d = app.GroundworkDialog(c, str(c.proj))          # c.proj has a root already
    d.wants_run.set(True)
    d._toggle_goal()
    d.goal["behaviours"].insert("1.0", "A pong game against a bot.")
    d._ok()
    _check(d.result is None, "a floor was offered over an existing one")
    _check(said and "already holds a root node" in said[0], str(said))
    _check("Edit Goal (GOAL.md)" in said[0], "the way to change the goal is not named")
    _check(d.winfo_exists(), "the dialog closed and took the input with it")
    _check("A pong game" in d.goal["behaviours"].get("1.0", "end"), "the input is gone")
    d._cancel()


def open_target_loads_the_contract():
    """A decision request for a node: Open target loads that node's spec and says
    what is asked and how to resolve it -- H changes the contract and saves."""
    c = _cockpit()
    gui = c.proj / "gui" / "SPEC.md"
    gui.write_text(gui.read_text().replace(
        "status: implemented",
        "decision_requests:\n  - {target: svc, proposal: 'svc offers a graphical interface.', "
        "reason: the task asks for one}\nstatus: implemented"), encoding="utf-8")
    c.reload_nodes()
    tree, buttons = _window(c)
    item = next(i for i in tree.get_children() if "svc.gui" in str(tree.item(i, "values"))
                and "decision" in str(tree.item(i, "values")).lower())
    tree.selection_set(item)
    _settle(c)
    buttons["Open target"].invoke()
    _settle(c)
    said = c.guidance.get("1.0", "end")
    _check("Proposal from svc.gui for svc:" in said
           and "svc offers a graphical interface." in said, said)
    _check("Resolved" in said and "Save" in said, said)
    _check("id: svc\n" in c.view.get("1.0", "end"), "svc's spec is not in the editor")
    _check(c.target.get() == "svc", c.target.get())
    _check(str(c.save_button.cget("text")) == "Save", "no Save in the main window")


def picking_a_target_loads_its_spec():
    """The Target box works like a double-click in the graph: pick a node and its
    SPEC.md is in the editor. A spec nobody saved is not thrown away unasked --
    declined, the target goes back to the node the draft belongs to."""
    import app
    c = _cockpit()
    gui = (c.proj / "gui" / "SPEC.md").read_text()
    c.target.set("svc.gui")
    c.target.event_generate("<<ComboboxSelected>>")
    _settle(c)
    _check(c.view.get("1.0", "end").strip() == gui.strip(), "svc.gui's spec was not loaded")
    # Save acts on the editor, so it sits under it -- and says where it writes
    editor_pane = c.view.master.master
    for button in (c.save_button,):
        _check(button.master.master is editor_pane, f"{button.cget('text')} is not under "
                                                    "the editor")
    _check(button.master.pack_info()["side"] == "bottom", "the editor's bar is not below it")
    _check(c.target_var.get() == "svc.gui", "the bar does not show the target")

    # the view is as on disk: nothing to lose, no question
    asked = []
    app.messagebox.askyesno = lambda *a, **k: asked.append(a) or False
    c.target.set("svc")
    c.target.event_generate("<<ComboboxSelected>>")
    _settle(c)
    _check(not asked, "asked although nothing was unsaved")
    _check("id: svc\n" in c.view.get("1.0", "end"), "svc's spec was not loaded")

    # an unsaved revision of svc; picking svc.gui asks, and No keeps it
    draft = c.view.get("1.0", "end").strip().replace("purpose: x", "purpose: changed")
    c._set(c.view, draft)
    c.target.set("svc.gui")
    c.target.event_generate("<<ComboboxSelected>>")
    _settle(c)
    _check(len(asked) == 1, f"asked {len(asked)} time(s)")
    _check(c.view.get("1.0", "end").strip() == draft, "the unsaved spec was discarded")
    _check(c.target.get() == "svc", f"the target stayed {c.target.get()}")

    # Yes discards it and loads the pick
    app.messagebox.askyesno = lambda *a, **k: True
    c.target.set("svc.gui")
    c.target.event_generate("<<ComboboxSelected>>")
    _settle(c)
    _check(c.view.get("1.0", "end").strip() == gui.strip(), "svc.gui's spec was not loaded")


def rename_node_shows_the_plan_first():
    """Node > Rename Node: the plan is shown before anything moves; a no leaves
    everything as it was, a yes renames, and the cockpit follows the node."""
    import app
    c = _cockpit(replies=["window", "screen"])          # the new last id part, twice
    asked = []
    app.messagebox.askyesno = lambda title, msg, **k: asked.append(msg) or False
    c.target.set("svc.tkwin")
    c.rename_node()
    _check(asked and "svc.tkwin  ->  svc.window" in asked[0], f"no plan shown: {asked}")
    _check((c.proj / "tkwin" / "SPEC.md").exists(), "a no still renamed it")

    app.messagebox.askyesno = lambda *a, **k: True
    c.rename_node()
    _check("svc.screen" in c.nodes and "svc.tkwin" not in c.nodes, sorted(c.nodes))
    _check(c.target.get() == "svc.screen", f"the target is {c.target.get()}")
    _check("id: svc.screen" in c.view.get("1.0", "end"), "the renamed spec is not loaded")
    said = c.guidance.get("1.0", "end")
    _check("renamed   svc.tkwin -> svc.screen" in said and "code      untouched" in said,
           said)


def find_in_any_text():
    """Cmd+F / Ctrl+F finds in a text: every match marked, the current one counted,
    Enter and Shift+Enter step through, read-only text too, Esc clears the marks.
    With the focus on a button it searches the biggest text of that window."""
    import types
    import app
    c = _cockpit()
    _check(c.bind_class("Text", c.find_key), "no find key on text widgets")
    c._preview("alpha beta\nAlpha gamma\nnothing\nALPHA")      # read-only, too
    box = app.FindBox.show(c.view)
    box.var.set("alpha")
    _check(box.count.cget("text") == "1 of 3", box.count.cget("text"))
    _check(len(c.view.tag_ranges("find")) == 6, "not every match is marked")
    box.next()
    box.next()
    _check(box.count.cget("text") == "3 of 3", box.count.cget("text"))
    box.next()
    _check(box.count.cget("text") == "1 of 3", "next does not wrap around")
    box.prev()
    _check(box.count.cget("text") == "3 of 3", "prev does not wrap around")
    _check(app.FindBox.show(c.view) is box, "a second Cmd+F opened a second box")
    box.var.set("zebra")
    _check(box.count.cget("text") == "not found", box.count.cget("text"))
    box.close()
    _check(not c.view.tag_ranges("find") and not c.view.tag_ranges("find_current"),
           "closing left marks behind")

    (c.proj / "GOAL.md").write_text("# Task\n\nfind me here\n", encoding="utf-8")
    c.edit_goal()
    _settle(c)
    win = [w for w in c.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    button = next(w for w in _walk(win) if isinstance(w, ttk.Button))
    c._find_in_window(types.SimpleNamespace(widget=button))
    box = app.FindBox._open.get(str(win._editor))
    _check(box is not None, "Cmd+F on a button did not search the window's editor")
    box.var.set("find me")
    _check(box.count.cget("text") == "1 of 1", box.count.cget("text"))


def find_in_specs_opens_the_place():
    """Find in Specs lists every line holding the words -- specs and GOAL.md -- and a
    double-click opens it, marked; so does a place named by node, line and words
    (what a goal check prints for a gap)."""
    c = _cockpit()
    (c.proj / "GOAL.md").write_text("# Task\n\n- the window is drawn with tkinter\n",
                                    encoding="utf-8")
    win = c.find_in_specs("tkinter")
    rows = {win._tree.item(i, "values")[0]: i for i in win._tree.get_children()}
    _check({"GOAL.md", "svc.tkwin"} <= set(rows), f"hits: {sorted(rows)}")

    win._tree.focus(rows["svc.tkwin"])
    win._open()
    _check("id: svc.tkwin" in c.view.get("1.0", "end"), "the spec was not opened")
    marked = c.view.tag_ranges("find_current")
    _check(marked and "tkinter" in c.view.get(marked[0], marked[1]).lower(),
           "the words are not marked")

    win._tree.focus(rows["GOAL.md"])
    win._open()
    goal = [w for w in c.winfo_children() if getattr(w, "_editor", None)][-1]
    _check(goal._editor.tag_ranges("find_current"), "GOAL.md opened without the mark")

    spec = c.proj / "gui" / "SPEC.md"
    line = next(n for n, t in enumerate(spec.read_text().splitlines(), 1) if "choose()" in t)
    _check(c._reveal("svc.gui", line, "choose() does not raise"), "the place did not open")
    marked = c.view.tag_ranges("find_current")
    _check(marked and c.view.get(marked[0], marked[1]).startswith("choose()"),
           "the quoted words are not marked")


def gate_clears_soft_and_shows_what():
    """Validate > Gate: both checks; on a pass E clears what is at SOFT or below,
    and the report in the editor shows each cleared change with its diff."""
    import app
    from engine import accepted
    c = _cockpit()
    accepted.accept_all(c.nodes, str(c.proj), by="setup")
    gui = c.proj / "gui" / "SPEC.md"
    gui.write_text(gui.read_text().replace("contract: {purpose: y}",
                                           "contract: {purpose: y, provides: [choose()]}"),
                   encoding="utf-8")                        # an addition: SOFT
    c.run_gate()
    said = c.guidance.get("1.0", "end")
    _check("GATE PASS -- E cleared 1 change(s) at SOFT or below: svc.gui (SOFT)" in said, said)
    report = c.view.get("1.0", "end")
    _check("cleared by E on this PASS:" in report and "+ choose()" in report, report[-600:])
    _check(str(c.view.cget("state")) == "disabled", "the report is editable")
    c.run_gate()
    _check("nothing was pending at SOFT or below" in c.guidance.get("1.0", "end"),
           c.guidance.get("1.0", "end"))


def edit_goal_writes_only_on_save():
    """For a project that exists: GOAL.md in an editor, written only by Save."""
    c = _cockpit()
    task = c.proj / "GOAL.md"
    task.write_text("# Task\n\na game like pong\n\n## What it must do\n\n"
                    "- A pong game against a bot.\n", encoding="utf-8")
    c.edit_goal()
    _settle(c)
    win = [w for w in c.winfo_children() if isinstance(w, tk.Toplevel)
           and w.title().startswith("Goal - ")][-1]
    _check(not hasattr(win, "_suggest"), "the cockpit calls no model: no proposal here")
    _check("A pong game against a bot." in win._editor.get("1.0", "end"), "the goal is not shown")
    win._editor.insert("end", "- arrow keys move the paddle\n")
    _check("arrow keys" not in task.read_text(encoding="utf-8"), "saved before Save")
    win._save()
    _check("arrow keys move the paddle" in task.read_text(encoding="utf-8"), "not saved")


def _walk(w):
    yield w
    for ch in w.winfo_children():
        yield from _walk(ch)


REQUESTS = (badge, validate, grant, invalid_grant, stale, hard_accept, hard_reject)
WINDOW = (new_project_scrolls, edit_goal_writes_only_on_save,
          new_project_over_a_floor_keeps_the_dialog, open_target_loads_the_contract,
          picking_a_target_loads_its_spec, rename_node_shows_the_plan_first,
          find_in_any_text, find_in_specs_opens_the_place, gate_clears_soft_and_shows_what)
SCENARIOS = {f.__name__: f for f in REQUESTS + WINDOW}

if __name__ == "__main__":
    SCENARIOS[sys.argv[1]]()
    print("ok")
