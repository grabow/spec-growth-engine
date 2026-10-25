"""GUI scenarios for the goal cockpit, each in its own process.

Same harness as tests/gui_scenarios.py and for the same reasons: a real Tk, every
window withdrawn so the suite never takes the screen, and `_settle` instead of
`update()`. What is driven here is the chain -- a goal in prose, a question
answered, a met goal extended -- with `orchestrate.py` replaced by a stub, so a
scenario tests the cockpit and not a model.

    python tests/goal_scenarios.py <name>     exit 0 ok, 1 failed, 77 no Tk
"""
import json
import pathlib
import time
import sys
import tempfile
import _tkinter
import tkinter as tk
from tkinter import ttk

TK_UNAVAILABLE = 77


def _settle(widget, limit: int = 500) -> None:
    widget.update_idletasks()
    taken = 0
    while taken < limit and widget.tk.dooneevent(_tkinter.DONT_WAIT):
        taken += 1


def _keep_off_the_screen() -> None:
    created = tk.Toplevel.__init__

    def __init__(self, *a, **kw):
        created(self, *a, **kw)
        self.withdraw()

    tk.Toplevel.__init__ = __init__


def _project(with_question: bool = False) -> pathlib.Path:
    """A real floor -- laid by groundwork, manuals and all -- a goal, and
    optionally a question a run left behind. Hand-writing the floor left the
    manuals out, and `blockers` rightly refused to start."""
    import groundwork
    root = pathlib.Path(tempfile.mkdtemp()) / "proj"
    root.mkdir()
    groundwork.apply(root, groundwork.plan({
        "system_id": "app", "container": "svc", "archetype": "python-uv-src",
        "invariants": list(groundwork.DEFAULT_INVARIANTS),
        "behaviours": "- counts words", "always": "", "by": "task scenarios",
    }))
    comp = root / "svc" / "words"
    comp.mkdir(parents=True)
    extra = ("decision_requests:\n  - target: ARCHITECTURE.md\n"
             "    proposal: 'ADR: the GUI uses tkinter.'\n    reason: a window is wanted\n"
             if with_question else "")
    comp.joinpath("SPEC.md").write_text(
        "---\nid: svc.words\nparent: svc\nkind: component\n"
        "contract: {purpose: y, provides: ['words(text) -> list[str]']}\ncode: []\n"
        f"{extra}status: implemented\n---\n# words\n", encoding="utf-8")
    return root


def _stub_orchestrate(outcome: str, rounds: int = 1) -> pathlib.Path:
    """A fake run: it writes the events the cockpit reads, then exits. The chain
    is what is under test, not what a model does inside a round."""
    path = pathlib.Path(tempfile.mkdtemp()) / "orchestrate.py"
    path.write_text(
        "import json, sys\n"
        f"for r in range(1, {rounds} + 1):\n"
        "    print(json.dumps({'type': 'sge.round', 'round': r}), flush=True)\n"
        f"print(json.dumps({{'type': 'sge.run', 'outcome': {outcome!r}, 'rounds': {rounds}, "
        "'why': '', 'review': []}), flush=True)\n",
        encoding="utf-8")
    return path


def _cockpit(root, *, outcome="done", proposals=None, replies=()):
    import appconfig
    import tkinter.simpledialog as sd
    appconfig.CONFIG_PATH = pathlib.Path(tempfile.mkdtemp()) / "cockpit.json"
    import goal_cockpit
    import extend
    from agent import planner

    errors: list[str] = []
    goal_cockpit.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    goal_cockpit.messagebox.askyesno = lambda *a, **k: True
    it = iter(replies)
    sd.askstring = lambda *a, **k: next(it)
    # P is never called for real: a scenario must not need a key or a network
    planner.propose_extensions = lambda task, provides, model=None: proposals
    # the run is a stub, and the chain must not keep starting new ones
    goal_cockpit.HERE = _stub_orchestrate(outcome).parent
    # every role counts as configured and the harness as installed: a scenario
    # must not pass only because a person's cockpit/.env is filled (conftest's
    # guard does not reach this process) -- nor fail in a clean checkout
    from agent import llm
    import shutil
    llm.missing = lambda role: []
    which, harnesses = shutil.which, set(llm.HARNESSES.values())
    shutil.which = lambda name, *a, **k: (f"/usr/bin/{name}" if name in harnesses
                                          else which(name, *a, **k))

    _keep_off_the_screen()
    try:
        c = goal_cockpit.GoalCockpit(str(root))
    except tk.TclError as exc:
        print(f"Tk cannot start here: {exc}")
        sys.exit(TK_UNAVAILABLE)
    c.withdraw()
    _settle(c)
    c.errors, c.proj, c.mod = errors, root, goal_cockpit
    return c


def _walk(w):
    yield w
    for ch in w.winfo_children():
        yield from walk_children(w)


def walk_children(w):
    yield w
    for ch in w.winfo_children():
        yield from walk_children(ch)


def _dialog(c, kind):
    return next((w for w in c.winfo_children()
                 if isinstance(w, kind)), None)


def _buttons(win):
    return {w.cget("text"): w for w in walk_children(win) if isinstance(w, ttk.Button)}


def _wait_for_run(c, seconds: float = 30.0) -> None:
    """Wait for the run to end, then let its last events through.

    `_settle` processes what is PENDING and returns at once, so a loop of
    settles outruns the subprocess and finds nothing. Real time has to pass:
    this sleeps in small steps, settling each time so the reader thread's
    `after` callbacks are delivered -- and stops at the first one that clears
    `_state`, which `_finished` does."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        _settle(c, 50)
        if c._state is None:
            # the chain opens its window on a 300ms timer -- give it the time and
            # settle, or a scenario reads the moment before the popup
            end = time.monotonic() + 1.5
            while time.monotonic() < end:
                _settle(c, 200)
                time.sleep(0.05)
            return
        time.sleep(0.05)
    print("FAILED: the run never finished")
    sys.exit(1)


def _check(ok, message):
    if not ok:
        print("FAILED:", message)
        sys.exit(1)


# ---------------------------------------------------------------- scenarios ---
def shows_the_goal_of_the_project():
    c = _cockpit(_project())
    _check("counts words" in c.task.get("1.0", "end"), c.task.get("1.0", "end"))
    _check("Ready" in c.said.get("1.0", "end"), c.said.get("1.0", "end"))


def refuses_an_empty_goal():
    c = _cockpit(_project())
    c.task.delete("1.0", "end")
    c.start()
    _settle(c)
    _check(any("Write what you want built" in e for e in c.errors), c.errors)


def a_met_goal_offers_an_extension():
    c = _cockpit(_project(), outcome="done",
                 proposals=[{"title": "count sentences", "why": "the next unit",
                             "must_do": ["counts sentences"], "always": []}])
    c.start()
    _wait_for_run(c)
    _settle(c)
    dialog = _dialog(c, c.mod.ExtendDialog)
    _check(dialog is not None, "no extension window opened")
    _settle(dialog)
    ticks = [w for w in walk_children(dialog) if isinstance(w, ttk.Checkbutton)]
    _check(len(ticks) == 1, f"{len(ticks)} proposal(s) offered")
    _check("count sentences" in ticks[0].cget("text"), ticks[0].cget("text"))


def an_extension_is_appended_to_the_goal():
    c = _cockpit(_project(), outcome="done",
                 proposals=[{"title": "sentences", "why": "", "must_do": ["counts sentences"],
                             "always": ["stays offline"]}])
    c.start()
    _wait_for_run(c)
    _settle(c)
    dialog = _dialog(c, c.mod.ExtendDialog)
    _settle(dialog)
    [w for w in walk_children(dialog) if isinstance(w, ttk.Checkbutton)][0].invoke()
    _settle(dialog)
    _buttons(dialog)["Extend the goal and run"].invoke()
    _settle(c)
    text = (c.proj / "GOAL.md").read_text(encoding="utf-8")
    _check("- counts words" in text, "the old goal was dropped")
    _check("- counts sentences" in text, text)
    _check("stays offline" in text, "the always line is missing")


def a_question_pops_up_instead_of_an_extension():
    c = _cockpit(_project(with_question=True), outcome="asking")
    c.start()
    _wait_for_run(c)
    _settle(c)
    _check(_dialog(c, c.mod.ExtendDialog) is None, "it offered to extend over a question")
    ask = _dialog(c, c.mod.AskDialog)
    _check(ask is not None, "no question window opened")
    _settle(ask)
    detail = ask.detail.get("1.0", "end")
    _check("ARCHITECTURE.md" in detail and "tkinter" in detail, detail)
    enabled = sorted(t for t, b in _buttons(ask).items() if not b.instate(["disabled"]))
    _check(enabled == ["Accept (record ADR)", "Later", "Reject"], enabled)


def answering_the_question_records_the_adr():
    c = _cockpit(_project(with_question=True), outcome="asking")
    c.start()
    _wait_for_run(c)
    _settle(c)
    ask = _dialog(c, c.mod.AskDialog)
    _buttons(ask)["Accept (record ADR)"].invoke()
    _settle(c)
    arch = (c.proj / "ARCHITECTURE.md").read_text(encoding="utf-8")
    _check("the GUI uses tkinter." in arch, arch)
    _check("- TODO" not in arch, "the placeholder outlived the first ADR")


def a_run_that_failed_stops_the_chain():
    c = _cockpit(_project(), outcome="blocked")
    c.start()
    _wait_for_run(c)
    _settle(c)
    _check(_dialog(c, c.mod.ExtendDialog) is None, "it offered to extend over a failure")
    _check(_dialog(c, c.mod.AskDialog) is None, "it asked over a failure")
    said = c.said.get("1.0", "end")
    _check("BLOCKED" in said and "yours to read" in said, said)


def stop_ends_the_chain_not_the_round():
    c = _cockpit(_project(), outcome="done", proposals=[{"title": "x", "why": "",
                                                         "must_do": ["y"], "always": []}])
    c.start()
    c.stop()
    _wait_for_run(c)
    _settle(c)
    _check(_dialog(c, c.mod.ExtendDialog) is None, "the chain went on after Stop")
    _check("stopped, as you asked" in c.said.get("1.0", "end"), c.said.get("1.0", "end"))


def p_unavailable_still_lets_h_write_a_line():
    from agent import planner
    c = _cockpit(_project(), outcome="done")
    planner.propose_extensions = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("no key configured"))
    c.start()
    _wait_for_run(c)
    _settle(c)
    dialog = _dialog(c, c.mod.ExtendDialog)
    _check(dialog is not None, "no extension window opened")
    _settle(dialog)
    _check("no key configured" in dialog.note.cget("text"), dialog.note.cget("text"))
    dialog.lines.insert("1.0", "counts paragraphs")
    _buttons(dialog)["Extend the goal and run"].invoke()
    _settle(c)
    _check("counts paragraphs" in (c.proj / "GOAL.md").read_text(encoding="utf-8"),
           "H's own line was not written")


def the_status_line_says_how_long_it_has_been_quiet():
    """The one number that separates working from hung: this session lost eight
    minutes to a silent run whose window said nothing but 'RUNNING'."""
    c = _cockpit(_project(), outcome="done")
    c.start()
    _settle(c, 50)
    c._tick()
    _settle(c, 50)
    text = c.status.cget("text")
    _check("RUNNING" in text and "last output" in text, text)
    _check("round 1/" in text, text)


def _with_pending_hard(root):
    """Track the project, then change the root's contract on disk, as a run would:
    a pending HARD change -- the question increment 3 of the Pong test left."""
    from engine import accepted, parser
    accepted.accept_all(parser.load_nodes(root), root, by="setup")
    spec = root / "SPEC.md"
    spec.write_text(spec.read_text().replace("purpose: 'TODO: one or two sentences.'",
                                             "purpose: counts words"))
    return root


def a_hard_change_pops_up_with_its_own_options():
    """It once fell into the decision branch, read a field a HARD change does not
    have, and left an empty window with nothing to press."""
    c = _cockpit(_with_pending_hard(_project()), outcome="asking")
    c.start()
    _wait_for_run(c)
    _settle(c)
    ask = _dialog(c, c.mod.AskDialog)
    _check(ask is not None, "no question window opened")
    _settle(ask)
    detail = ask.detail.get("1.0", "end")
    _check("CONTRACT CHANGE" in detail and "app" in detail and "H' brief" in detail, detail)
    enabled = sorted(t for t, b in _buttons(ask).items() if not b.instate(["disabled"]))
    _check(enabled == ["Accept change", "Later", "Reject"], enabled)


def accepting_the_hard_change_lets_the_chain_go_on():
    from engine import accepted, parser
    c = _cockpit(_with_pending_hard(_project()), outcome="asking")
    c.start()
    _wait_for_run(c)
    _settle(c)
    _buttons(_dialog(c, c.mod.AskDialog))["Accept change"].invoke()
    _settle(c)
    _check(not accepted.pending(parser.load_nodes(c.proj), c.proj), "still pending")
    _check(_dialog(c, c.mod.AskDialog) is None, "the window stayed open")
    _check(c._state is not None or "ANSWERED" in c.out.get("1.0", "end"),
           "the chain did not go on")


def rejecting_the_hard_change_needs_a_reason():
    from engine import accepted, parser
    c = _cockpit(_with_pending_hard(_project()), outcome="asking",
                 replies=("keep the placeholder",))
    c.start()
    _wait_for_run(c)
    _settle(c)
    _buttons(_dialog(c, c.mod.AskDialog))["Reject"].invoke()
    _settle(c)
    [change] = accepted.pending(parser.load_nodes(c.proj), c.proj)
    _check(change["rejected"], change)


SCENARIOS = {f.__name__: f for f in (
    shows_the_goal_of_the_project, refuses_an_empty_goal, a_met_goal_offers_an_extension,
    an_extension_is_appended_to_the_goal, a_question_pops_up_instead_of_an_extension,
    answering_the_question_records_the_adr, a_run_that_failed_stops_the_chain,
    stop_ends_the_chain_not_the_round, p_unavailable_still_lets_h_write_a_line,
    the_status_line_says_how_long_it_has_been_quiet,
    a_hard_change_pops_up_with_its_own_options,
    accepting_the_hard_change_lets_the_chain_go_on,
    rejecting_the_hard_change_needs_a_reason)}

if __name__ == "__main__":
    SCENARIOS[sys.argv[1]]()
    print("ok")