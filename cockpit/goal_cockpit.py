"""The goal cockpit: a goal in prose, and a chain of runs that works it off.

    uv run python goal_cockpit.py [PROJECT_DIR]

app.py is a workbench: a target node, Draft and Revise, the graph, the slider --
everything H needs to grow a graph by hand. This is the other end of the same
engine. H types what they want, presses Start, and watches. It asks only when it
must, and when the goal is met it offers what could come next.

What it adds is the CHAIN, not a second engine. A run is unattended and ends with
a verdict (engine/iteration.py): met, or a question nobody but H may answer.
extend.after_run holds the chain's rule, and is tested without a GUI:

    a request waits        ->  ask     a window with the question and the options;
                                       answering it starts the next run
    the goal is met        ->  extend  a window with P's proposals for what is next;
                                       choosing one appends it to GOAL.md and runs
    error, blocked, limit  ->  stop    the reason, in words, and the log

So a question never hangs a run: the run ends, H answers, the next one builds on
the answer (AUTONOMY.md -- waiting for H is not being blocked). H sees a window
either way, and the CHAIN, not the single run, is the unattended unit.

Everything it writes goes through the code the workbench uses: groundwork for the
floor, orchestrate for a run, engine/inbox for a decision, extend for the goal.
The only thing written here is the presentation.
"""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import app as workbench            # also points Tcl at the interpreter's own Tk
import extend
import groundwork
import layouts
import orchestrate
import runlog
from agent import planner
from engine import assist, autonomy, changeset, inbox, parser

MONO = workbench.MONO
HERE = Path(__file__).resolve().parent


def _fmt(seconds: float) -> str:
    return f"{int(seconds) // 60}m{int(seconds) % 60:02d}s"


class GoalCockpit(tk.Tk):
    def __init__(self, root_arg: str | None = None) -> None:
        super().__init__()
        self.title("Spec Growth Engine - goal cockpit")
        self.geometry("1040x780")
        self.root_dir = str(Path(root_arg).resolve()) if root_arg else ""
        self._state: dict | None = None
        self._stopping = False
        self._rounds = 5
        self._build()
        if self.root_dir:
            self.dir_var.set(self.root_dir)
            self._project_chosen()

    # ------------------------------------------------------------- building ---
    def _build(self) -> None:
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Project folder:").pack(side="left")
        self.dir_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.dir_var).pack(side="left", fill="x",
                                                       expand=True, padx=4)
        ttk.Button(top, text="Browse...", command=self._browse).pack(side="left")

        body = ttk.Frame(self, padding=(8, 0, 8, 8))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="What do you want built? In your own words:").pack(anchor="w")
        self.task = ScrolledText(body, height=8, wrap="word", font=MONO)
        self.task.pack(fill="x", pady=(2, 6))

        row = ttk.Frame(body)
        row.pack(fill="x")
        self.start_button = ttk.Button(row, text="Start", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(row, text="Stop after this run", command=self.stop,
                                      state="disabled")
        self.stop_button.pack(side="left", padx=4)
        ttk.Label(row, text="   rounds per run:").pack(side="left")
        self.rounds_var = tk.StringVar(value=str(self._rounds))
        ttk.Spinbox(row, from_=1, to=20, width=4,
                    textvariable=self.rounds_var).pack(side="left")
        self.unsupervised = tk.BooleanVar(value=False)
        self.unsup_box = ttk.Checkbutton(
            row, text="H' also answers inside a run (needs the delegation)",
            variable=self.unsupervised)
        self.unsup_box.pack(side="left", padx=(12, 0))

        self.status = ttk.Label(body, anchor="w", font=MONO)
        self.status.pack(fill="x", pady=(6, 0))
        self.said = ScrolledText(body, height=5, wrap="word", font=MONO)
        self.said.pack(fill="x", pady=(2, 6))
        ttk.Label(body, text="The run, as it happens:").pack(anchor="w")
        self.out = ScrolledText(body, wrap="none", font=MONO)
        self.out.pack(fill="both", expand=True, pady=(2, 0))

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(title="Project folder", parent=self)
        if chosen:
            self.dir_var.set(chosen)
            self.root_dir = chosen
            self._project_chosen()

    # --------------------------------------------------------------- showing ---
    def _say(self, text: str) -> None:
        self.said.delete("1.0", "end")
        self.said.insert("1.0", text)

    def _log(self, text: str) -> None:
        self.out.insert("end", text)
        self.out.see("end")

    def _project_chosen(self) -> None:
        """Say what this folder is, and whether a run could start in it."""
        root = Path(self.root_dir)
        if not (root / "SPEC.md").is_file():
            self._say("This folder is not a project yet. Write the goal above and press "
                      "Start -- it will offer to lay the floor first (a root, a container "
                      "for your stack, the invariants that hold everywhere).")
            self.unsup_box.configure(state="disabled")
            self.unsupervised.set(False)
            return
        goal = root / "GOAL.md"
        if goal.is_file() and not self.task.get("1.0", "end").strip():
            self.task.insert("1.0", goal.read_text(encoding="utf-8"))
        delegated = autonomy.delegated(self.root_dir)
        self.unsup_box.configure(state="normal" if delegated else "disabled")
        if not delegated:
            self.unsupervised.set(False)
        missing = [m for m in orchestrate.blockers(self.root_dir) if "no goal" not in m]
        self._say("\n".join(["Something is missing before a run:", *(f"  {m}" for m in missing)])
                  if missing else "Ready. Press Start.")

    # ----------------------------------------------------------------- start ---
    def start(self) -> None:
        if self._state is not None:
            self._say("A run is in progress. 'Stop after this run' ends the chain.")
            return
        self.root_dir = (self.dir_var.get() or "").strip()
        if not self.root_dir or not Path(self.root_dir).is_dir():
            messagebox.showerror("No folder", "Pick a project folder first.", parent=self)
            return
        prose = self.task.get("1.0", "end").strip()
        if not prose:
            messagebox.showerror("No goal", "Write what you want built.", parent=self)
            return
        try:
            self._rounds = max(1, int(self.rounds_var.get()))
        except ValueError:
            self._rounds = 5
        if not (Path(self.root_dir) / "SPEC.md").is_file():
            if not self._lay_floor(prose):
                return
        elif not (Path(self.root_dir) / "GOAL.md").is_file():
            extend.apply(self.root_dir, extend.Chosen(must_do=prose.splitlines()))
        missing = orchestrate.blockers(self.root_dir, unsupervised=self.unsupervised.get())
        if missing:
            messagebox.showerror("Not ready for a run", "\n".join(missing), parent=self)
            return
        self._stopping = False
        self._run()

    def _lay_floor(self, prose: str) -> bool:
        """A folder with no root is not a project. Offer the same floor the
        workbench lays, rather than failing slowly in the first round."""
        dialog = FloorDialog(self, prose)
        self.wait_window(dialog)
        if not dialog.result:
            return False
        try:
            done = groundwork.apply(self.root_dir, groundwork.plan(dialog.result))
        except (ValueError, OSError) as exc:
            messagebox.showerror("The floor could not be laid", str(exc), parent=self)
            return False
        self._log("===== FLOOR =====\n" + "".join(f"  {line}\n" for line in done))
        self._project_chosen()
        return True

    # ----------------------------------------------------------------- chain ---
    def _run(self) -> None:
        task = str(Path(self.root_dir) / "GOAL.md")
        prompt = ("Read GOAL.md and the manuals in this project and work the goal off, "
                  "following the method exactly.")
        argv = [sys.executable, str(HERE / "orchestrate.py"), self.root_dir,
                "--task", task, "--max-rounds", str(self._rounds),
                *(["--unsupervised"] if self.unsupervised.get() else []), prompt]
        try:
            proc = subprocess.Popen(argv, cwd=self.root_dir, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1)
        except OSError as exc:
            self._say(f"The run could not start: {exc}")
            return
        self._state = {"proc": proc, "round": 0, "outcome": None, "why": "",
                       "review": [], "start": time.monotonic(), "queue": queue.Queue(),
                       "last": time.monotonic(), "step": ""}
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self._log(f"\n===== RUN   at most {self._rounds} round(s)   pid {proc.pid} =====\n")
        self._say("A run is in progress. It is unattended: it writes specs through P and "
                  "code through C, and E and H' check every round.\n"
                  "If it needs a decision only you may make, a window opens here.")
        threading.Thread(target=self._read, args=(proc.stdout, self._state),
                         daemon=True).start()
        self._pump()
        self._tick()

    def stop(self) -> None:
        """End the CHAIN, not the round. The run in progress finishes its work and
        its record: killing it mid-round would leave specs written and the tests
        unrecorded, which is the one state the gate cannot tell from drift."""
        self._stopping = True
        self.stop_button.configure(state="disabled")
        self._say("The chain stops when this run ends -- it is finishing its round.")

    def _read(self, stream, st: dict) -> None:
        """Read the run's stream in a thread and QUEUE what it says.

        Nothing here touches a widget. Tk is not thread-safe, and `after` from a
        worker thread is unsupported: without a running mainloop it raises
        outright (`main thread is not in main loop`), which is how the scenarios
        found it. The queue is drained by `_pump`, on the Tk thread.
        """
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:   # stderr, merged in: it belongs in the log verbatim
                st["queue"].put(("log", line.rstrip("\n") + "\n"))
                continue
            for text in runlog.lines(event) or []:
                st["queue"].put(("log", text + "\n"))
            if event.get("type") == "sge.round":
                st["queue"].put(("round", event.get("round") or 0))
            elif runlog.outcome(event):
                st["queue"].put(("outcome", (runlog.outcome(event), event.get("why") or "",
                                             event.get("review") or [])))
        st["proc"].wait()
        st["queue"].put(("ended", None))

    def _pump(self) -> None:
        """Drain what the reader queued, on the Tk thread. ~12/s is faster than
        anyone reads and slower than it costs anything."""
        st = self._state
        if st is None:
            return
        try:
            while True:
                kind, payload = st["queue"].get_nowait()
                if kind == "log":
                    self._log(payload)
                    st["last"] = time.monotonic()
                    if payload.startswith(("$ ", "ROUND", "say ")):
                        st["step"] = payload.strip()[:72]
                elif kind == "round":
                    st["round"] = payload or st["round"]
                elif kind == "outcome":
                    st["outcome"], st["why"], st["review"] = payload
                elif kind == "ended":
                    self._finished(st)
                    return
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def _tick(self) -> None:
        """~1/s: which round, how long, and HOW LONG SINCE ANYTHING HAPPENED.

        The idle time is the one number that separates working from hung. A run
        is unattended and a model can go quiet for minutes, so silence alone
        says nothing -- but silence with a number on it does, and a long one
        turns the line amber rather than leaving it reassuringly green.
        """
        st = self._state
        if st is None or st["proc"].poll() is not None:
            return
        idle = time.monotonic() - st["last"]
        self.status.configure(
            foreground="#b06000" if idle > 180 else "#0a7d00",
            text=f"RUNNING  round {max(st['round'], 1)}/{self._rounds}   "
                 f"pid {st['proc'].pid}   elapsed {_fmt(time.monotonic() - st['start'])}   "
                 f"last output {_fmt(idle)} ago"
                 + (f"   |  {st['step']}" if st["step"] else ""))
        self.after(1000, self._tick)

    def _finished(self, st: dict) -> None:
        rc = st["proc"].returncode
        outcome = st["outcome"] or ("done" if rc == 0 else "error")
        self._state = None
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self._log(f"===== RUN {outcome.upper()}   after {st['round']} round(s), "
                  f"exit {rc} =====\n")
        self.status.configure(
            foreground="#000000" if outcome in ("done", "asking") else "#b00000",
            text=f"{outcome.upper()}   after {st['round']} round(s)")
        try:
            nodes = parser.load_nodes(self.root_dir)
            pending = inbox.pending(nodes, self.root_dir)
        except Exception as exc:    # a question must never be lost to a read error
            pending = []
            self._log(f"(the graph could not be read: {type(exc).__name__}: {exc})\n")
        nxt = extend.after_run(outcome, len(pending), len(st["review"]))
        said = f"Run {outcome.upper()}. {nxt.why}" + (f"\nWhy: {st['why']}" if st["why"] else "")
        self._say(said)
        if self._stopping:
            self._say(said + "\n\nThe chain is stopped, as you asked.")
            return
        if nxt.action == "ask":
            self.after(300, self._ask, pending)
        elif nxt.action == "extend":
            self.after(300, self._offer_extension)

    # ----------------------------------------------------------- the question ---
    def _ask(self, pending: list[dict]) -> None:
        """What only H may decide. The window reports back when it closes; the
        chain goes on from there rather than blocking the loop with wait_window,
        which would freeze the log and the clock behind the dialog."""
        AskDialog(self, self.root_dir, on_done=self._answered)

    def _answered(self, _result=None) -> None:
        try:
            left = inbox.pending(parser.load_nodes(self.root_dir), self.root_dir)
        except Exception:
            left = [1]
        if left:
            self._say(f"{len(left)} request(s) are still open, so the chain waits. "
                      "Press Start when you have answered them.")
            return
        self._log("===== ANSWERED =====\n")
        self._run()

    # ---------------------------------------------------------- the extension ---
    def _offer_extension(self) -> None:
        ExtendDialog(self, self.root_dir, on_done=self._extension_chosen)

    def _extension_chosen(self, chosen: list | None) -> None:
        if not chosen:
            self._say("The goal is met, and nothing more was chosen. Write what you "
                      "want next above and press Start whenever you like.")
            return
        extend.apply(self.root_dir, chosen)
        self.task.delete("1.0", "end")
        self.task.insert("1.0", (Path(self.root_dir) / "GOAL.md").read_text(encoding="utf-8"))
        self._log("===== GOAL EXTENDED =====\n")
        self._run()


class FloorDialog(tk.Toplevel):
    """The floor of a new project: the stack, and the invariants that hold
    everywhere. groundwork.plan decides what is written; this only asks."""

    def __init__(self, parent: GoalCockpit, prose: str) -> None:
        super().__init__(parent)
        self.title("Lay the floor")
        self.transient(parent)
        self.result: dict | None = None
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="This folder is not a project yet. Two things are needed:",
                  font=MONO).pack(anchor="w", pady=(0, 8))

        ttk.Label(frame, text="The stack (it decides the code layout):").pack(anchor="w")
        self.stack = tk.StringVar(value="python-uv-src")
        box = ttk.Combobox(frame, state="readonly", width=46,
                           values=[label for _, label in layouts.labels()])
        self._keys = [key for key, _ in layouts.labels()]
        box.current(self._keys.index("python-uv-src"))
        box.pack(anchor="w", pady=(2, 8))
        self.box = box

        ttk.Label(frame, text="Container name (one word, the deployable):").pack(anchor="w")
        self.container = tk.StringVar(value="app")
        ttk.Entry(frame, textvariable=self.container, width=24).pack(anchor="w", pady=(2, 8))

        ttk.Label(frame, text="What must hold EVERYWHERE -- one per line. "
                              "These are the defaults; edit them:").pack(anchor="w")
        self.invariants = ScrolledText(frame, height=7, wrap="word", font=MONO)
        self.invariants.insert("1.0", "\n".join(groundwork.DEFAULT_INVARIANTS))
        self.invariants.pack(fill="both", expand=True, pady=(2, 8))

        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Button(bar, text="Lay the floor", command=self._ok).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        self._prose = prose

    def _ok(self) -> None:
        container = (self.container.get() or "app").strip().replace(" ", "_")
        invariants = [l.strip() for l in self.invariants.get("1.0", "end").splitlines()
                      if l.strip()]
        self.result = {
            "system_id": "app" if container != "app" else "system",
            "container": container,
            "archetype": self._keys[self.box.current()],
            "invariants": invariants,
            "behaviours": self._prose,
            "always": "",
            "by": "goal cockpit",
        }
        self.destroy()


class AskDialog(tk.Toplevel):
    """The questions a run left behind, with the options that answer them.

    The same decisions as the workbench's Requests window, through the same
    engine/inbox calls -- shown one at a time, because here the only thing
    standing between H and the next run is this answer."""

    def __init__(self, parent: GoalCockpit, root_dir: str, on_done=None) -> None:
        super().__init__(parent)
        self.on_done = on_done
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.title("Something waits for your decision")
        self.transient(parent)
        self.geometry("860x520")
        self.root_dir = root_dir
        self.items: list[dict] = []
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        self.heading = ttk.Label(frame, anchor="w", font=MONO)
        self.heading.pack(fill="x")
        self.detail = ScrolledText(frame, height=14, wrap="word", font=MONO)
        self.detail.pack(fill="both", expand=True, pady=(6, 8))
        self.bar = ttk.Frame(frame)
        self.bar.pack(fill="x")
        self.buttons: dict[str, ttk.Button] = {
            "grant": ttk.Button(self.bar, text="Grant...", command=self._grant),
            "accept": ttk.Button(self.bar, text="Accept (record ADR)", command=self._accept),
            "accept_hard": ttk.Button(self.bar, text="Accept change", command=self._accept_hard),
            "resolved": ttk.Button(self.bar, text="I changed it", command=self._resolved),
            "reject": ttk.Button(self.bar, text="Reject", command=self._reject),
        }
        for b in self.buttons.values():
            b.pack(side="left", padx=(0, 4))
        ttk.Button(self.bar, text="Later", command=self._close).pack(side="right")
        self._refresh()

    def _close(self) -> None:
        done, self.on_done = self.on_done, None
        self.destroy()
        if done:
            done(None)

    # -- reading
    def _nodes(self) -> dict:
        return parser.load_nodes(self.root_dir)

    def _refresh(self) -> None:
        try:
            self.items = inbox.pending(self._nodes(), self.root_dir)
        except Exception as exc:
            self._show(f"The graph could not be read: {exc}")
            return
        if not self.items:
            self._close()
            return
        it = self.items[0]
        self.heading.configure(text=f"{len(self.items)} waiting   -   {it['type']} on "
                                    f"{it['node']}")
        for key, button in self.buttons.items():
            button.state(["disabled"])
        if it["type"] == "waiver":
            self._show(
                f"A node asks to DEVIATE from a rule.\n\n"
                f"node:     {it['node']}\nkind:     {it['subject']}\n"
                f"expiry it proposes: {it.get('proposed_expiry') or '-'}\n\n"
                f"Reason:\n  {it['text']}\n\n"
                "Grant    you accept the deviation, with your name and an expiry.\n"
                "Reject   the node has to meet the rule after all.")
            for key in ("grant", "reject"):
                self.buttons[key].state(["!disabled"])
        elif it["type"] == "HARD":
            # a contract change that breaks a consumer: what changed, who is hit,
            # and what H' made of it -- the same picture the workbench gives
            nodes = self._nodes()
            self._show(
                f"A CONTRACT CHANGE that breaks what others rely on.\n\n"
                + changeset.report(it["change"], changeset.impact(nodes, self.root_dir,
                                                                  it["change"]))
                + "\n\n" + assist.format_brief(it["brief"], stale=it["stale"])
                + "\n\nAccept change   it becomes the accepted contract.\n"
                  "Reject          with a reason: the gate blocks until the node is\n"
                  "                restored or changed differently.")
            for key in ("accept_hard", "reject"):
                self.buttons[key].state(["!disabled"])
        else:
            to_arch = it["subject"] == "ARCHITECTURE.md"
            self._show(
                f"A node needs a DECISION that is above it.\n\n"
                f"asked by: {it['node']}\nabout:    {it['subject']}\n\n"
                f"Proposal:\n  {it['text']}\n\nReason:\n  {it.get('reason', '')}\n\n"
                + ("Accept   recorded as a dated ADR in ARCHITECTURE.md.\n"
                   if to_arch else
                   "I changed it   press this after you have edited that contract\n"
                   "               yourself -- a proposal in prose is never merged\n"
                   "               into a contract automatically.\n")
                + "Reject   you decide against it; it is recorded as an ADR.")
            for key in (("accept", "reject") if to_arch else ("resolved", "reject")):
                self.buttons[key].state(["!disabled"])

    def _show(self, text: str) -> None:
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)

    # -- acting
    def _act(self, action) -> None:
        try:
            action()
        except ValueError as exc:
            messagebox.showerror("Not done", str(exc), parent=self)
        self._refresh()

    def _grant(self) -> None:
        import datetime as dt
        import getpass
        from tkinter import simpledialog
        it = self.items[0]
        owner = simpledialog.askstring("Grant", f"Who accepts the risk on {it['node']}?",
                                       initialvalue=getpass.getuser(), parent=self)
        if owner is None:
            return
        default = it.get("proposed_expiry") or (dt.date.today()
                                                + dt.timedelta(days=90)).isoformat()
        expires = simpledialog.askstring("Grant", "Until when (YYYY-MM-DD)? After that it "
                                                  "blocks the gate:",
                                         initialvalue=default, parent=self)
        if expires is None:
            return
        self._act(lambda: inbox.grant_waiver(self._nodes(), it["node"], owner, expires))

    def _accept(self) -> None:
        it = self.items[0]
        self._act(lambda: inbox.accept_decision(self._nodes(), self.root_dir, it["node"],
                                                it["index"], it["text"]))

    def _accept_hard(self) -> None:
        import getpass
        it = self.items[0]
        self._act(lambda: assist.decide(self._nodes(), self.root_dir, [it["node"]],
                                        decision="accept", by=getpass.getuser(),
                                        expected={it["node"]: it["fingerprint"]}))

    def _resolved(self) -> None:
        it = self.items[0]
        if not messagebox.askyesno("Resolved", f"Have you changed {it['subject']} as you "
                                               "decided?", parent=self):
            return
        self._act(lambda: inbox.resolve_decision(self._nodes(), it["node"], it["index"],
                                                 it["text"]))

    def _reject(self) -> None:
        it = self.items[0]
        if it["type"] == "waiver":
            self._act(lambda: inbox.reject_waiver(self._nodes(), it["node"]))
            return
        if it["type"] == "HARD":
            import getpass
            from tkinter import simpledialog
            reason = simpledialog.askstring(
                "Reject", f"Why is the change on {it['node']} rejected? The agent reads "
                          "this in the gate.", parent=self)
            if not reason:
                return
            self._act(lambda: assist.decide(self._nodes(), self.root_dir, [it["node"]],
                                            decision="reject", by=getpass.getuser(),
                                            reason=reason,
                                            expected={it["node"]: it["fingerprint"]}))
            return
        self._act(lambda: inbox.reject_decision(self._nodes(), self.root_dir, it["node"],
                                                it["index"], it["text"], record=True))


class ExtendDialog(tk.Toplevel):
    """The goal is met: what next? P proposes, H picks and edits.

    Nothing is written until H presses the button, and what is written is
    appended to GOAL.md: the old statements stay, so the next run is measured
    against the whole goal (extend.plan)."""

    def __init__(self, parent: GoalCockpit, root_dir: str, on_done=None) -> None:
        super().__init__(parent)
        self.on_done = on_done
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.title("The goal is met - what next?")
        self.transient(parent)
        self.geometry("900x620")
        self.root_dir = root_dir
        self.result: list[extend.Chosen] = []
        self._vars: list[tuple[tk.BooleanVar, dict]] = []
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="The run met the goal. These are P's proposals for what the "
                              "system could do next -- pick any, edit the lines, or write "
                              "your own.", wraplength=840).pack(anchor="w")
        self.list_frame = ttk.Frame(frame)
        self.list_frame.pack(fill="x", pady=(8, 8))
        ttk.Label(frame, text="What it must do next (one behaviour per line):").pack(anchor="w")
        self.lines = ScrolledText(frame, height=10, wrap="word", font=MONO)
        self.lines.pack(fill="both", expand=True, pady=(2, 8))
        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        self.go = ttk.Button(bar, text="Extend the goal and run", command=self._ok)
        self.go.pack(side="right")
        ttk.Button(bar, text="Stop here", command=self._close).pack(side="right", padx=4)
        self.note = ttk.Label(bar, text="asking P ...", foreground="#5f5e5a")
        self.note.pack(side="left")
        self.after(50, self._load)

    def _load(self) -> None:
        try:
            proposals = extend.suggest(self.root_dir, planner)
        except RuntimeError as exc:
            self.note.configure(text=f"P is not available: {exc}. Write your own lines.")
            return
        except Exception as exc:
            self.note.configure(text=f"P could not be asked: {type(exc).__name__}: {exc}")
            return
        if not proposals:
            self.note.configure(text="P had no usable proposal. Write your own lines.")
            return
        self.note.configure(text=f"{len(proposals)} proposal(s) -- tick to add their lines.")
        for item in proposals:
            var = tk.BooleanVar(value=False)
            text = item["title"] + (f"  --  {item['why']}" if item["why"] else "")
            ttk.Checkbutton(self.list_frame, text=text, variable=var,
                            command=self._compose).pack(anchor="w")
            self._vars.append((var, item))

    def _compose(self) -> None:
        """The ticked proposals, as editable lines. H's own edits are kept: only
        lines that came from an unticked proposal are removed."""
        current = [l for l in self.lines.get("1.0", "end").splitlines() if l.strip()]
        from_proposals = {line for _, item in self._vars
                          for line in item["must_do"] + item["always"]}
        kept = [l for l in current if l.strip("- ").strip() not in
                {p.strip("- ").strip() for p in from_proposals}]
        wanted = [line for var, item in self._vars if var.get()
                  for line in item["must_do"]]
        self.lines.delete("1.0", "end")
        self.lines.insert("1.0", "\n".join(kept + wanted))

    def _ok(self) -> None:
        must = [l.strip() for l in self.lines.get("1.0", "end").splitlines() if l.strip()]
        if not must:
            messagebox.showerror("Nothing chosen", "Tick a proposal or write a line.",
                                 parent=self)
            return
        always = [line for var, item in self._vars if var.get() for line in item["always"]]
        titles = ", ".join(item["title"] for var, item in self._vars if var.get())
        self.result = [extend.Chosen(title=titles, must_do=must, always=always)]
        self._close()

    def _close(self) -> None:
        done, self.on_done = self.on_done, None
        result = self.result
        self.destroy()
        if done:
            done(result)


if __name__ == "__main__":
    GoalCockpit(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()
