# Spec Growth Engine - the engine, its CLI, and the cockpit

This directory is the runnable part of the Spec Growth Engine method: the
**engine** (deterministic checks over a graph of SPEC.md files), its **CLI**,
and the **cockpit** -- a desktop window that shows a project and is where you
decide what is yours. The method itself lives in `../spec-growth-engine/`.

The work -- writing specs, writing code, judging the result -- is not done here.
It is done in the **agent harness you already use** (Claude Code, with the
plugin at the repository's root): its agent is the intent author, and the planner, the
coder and the reviewer are fresh subagents it starts, each with a brief this
engine wrote. The engine calls no model and holds no key.

```text
../skills/   the harness side: /sge:goal  /sge:run  /sge:decide  /sge:extend
                               /sge:check  /sge:show  /sge:delegate, and the three subagents
cli.py       the engine side: every check, every record, every brief
app.py       the cockpit: tree, graph, specs, Requests -- it starts no run
```

**New here? Start with [QUICKSTART.md](QUICKSTART.md)** -- a project from a wish
to a game you can play -- and then [MANUAL.md](MANUAL.md): the skills and the
cockpit, step by step. This README is the reference behind both.

ASCII-based; `.md` file extensions are kept, but no markdown rendering is used
(plain `tk.Text`).

## Layout

```
engine/    deterministic tool core (authors NO intent, calls NO model)
  parser.py    load SPEC.md nodes + ARCHITECTURE.md
  graph.py     ownership tree (parent) + dependency DAG (depends_on) + Spine
  context.py   Context(N): ARCHITECTURE + Spine + node + dep-contracts + own code
  validate.py  structural checks (spec-side intent graph)
  evidence.py  code evidence graph (TS/JS/Java/Kotlin/Dart/Python imports -> owner nodes)
  drift.py     drift gate: code edges vs declared depends_on (no silent drift)
  lifecycle.py status lifecycle: `verified` requires test evidence (no fake completion)
  changeset.py change set: the gate a SPEC.md change falls under + consumer impact
  accepted.py  the accepted state a change set is measured against
  assist.py    assisted HARD: H' briefs a pending HARD change, H decides, the log keeps it
  autonomy.py  the delegation as code: its scope and its rule
  iteration.py the rule of a run's rounds: stop, or go back to work
  unsupervised.py  H' in H's place between rounds: requests answered, each an ADR
  index.py     generate project.index.json (graph + capabilities + edges + evidence)
  capability.py  registry view + search + duplicate detector + claims (reuse axis)
  nodes.py     node CRUD: create / delete SPEC.md, sync parent.children
agent/     the roles that need a model -- what each is asked, and what is done
           with its answer. None of them is called from here.
  brief.py     how a role is reached: a brief for a fresh agent of the harness,
               and the same command again once it has answered (ASK)
  planner.py   role P: intent -> the fields of a SPEC.md (draft, revise, compact),
               cleaned before a spec is written; proposals for a met goal
  reviewer.py  role H': the goal check, the brief of a HARD change, answers in
               H's place (an unsupervised run)
  coder.py     role C: the brief for implementing one node in its build root
rounds.py  a run's rounds: the floor measured once per state, the goal check,
           the rule applied -- what `cli.py round` and `check` do
cli.py     every command: the gate, the records, the roles' briefs
app.py     Tk cockpit: target picker + guidance + view/editor + Requests
groundwork.py  a project's floor: root, container, invariants, manuals, GOAL.md
extend.py  when a goal is met: what it could become next, appended to GOAL.md
layouts.py per-container code-layout conventions + build manifests (seeded per container)
specfix.py auto-repair the recurring SPEC.md YAML breakage on save
example/   a tiny demo spec graph (checkout / payment / data)
```

## Run

Python 3.12 (pinned via `.python-version`) and [uv](https://docs.astral.sh/uv/).
For a run: an agent harness that can start subagents -- Claude Code, with the
plugin.

```sh
git clone https://github.com/grabow/spec-growth-engine.git
cd spec-growth-engine/cockpit
uv sync --group dev   # --group dev installs pytest; without it the tests cannot run
uv run python app.py            # the cockpit, on ./example
uv run python app.py /path/to/your/spec/root
```

and, in the project you want built:

```sh
claude --plugin-dir /path/to/spec-growth-engine     # then /sge:goal, /sge:run
```

That is the plugin from this checkout. Installed from the marketplace
([`../PLUGIN.md`](../PLUGIN.md)) it is a copy of the whole repository, engine
included. Either way it finds this directory next to its `bin/`
(`../cockpit`); `SGE_ENGINE=/path/to/cockpit` points it elsewhere.

## Five ways to work on a project, and when each one asks you

Two choices, and they are independent. **How the floor is laid**: guided --
`/sge:goal`, or the cockpit's `New Project...`, which ask -- or bare: a root and
a thin `ARCHITECTURE.md` you fill in yourself. **Who works, and who decides
what**: by hand, step by step, or in a run -- and for a run the two switches,
the delegation and whether it is unsupervised. Every floor combines with every
way of working, so here they are, with the one thing that actually differs day
to day -- when you are asked, and whether it is BEFORE the tool acts or AFTER it
has.

```text
way of working           delegation  you are asked ...                     and it needs
-----------------------  ----------  ------------------------------------  ----------------------
by hand                  -           BEFORE a HARD change is saved         nothing: no agent, no
                                     (Save in the cockpit); never about a  model. You write the
                                     SOFT one -- the gate clears it.       specs, the gate checks.
step by step             off         BEFORE each step: you say which node  a harness; P and C as
                                     and what for, the agent asks P and    its subagents
                                     C. A HARD change waits for you.
a run                    off         AFTER the run: its decision requests  a harness; P, C and H'
                                     and its HARD changes (/sge:decide).   as its subagents;
                                     NEVER before it acts -- a run is      GOAL.md and the manuals
                                     unattended by definition.
a run                    on          as above, and AFTER H' accepted a     as above
                                     migrated breaking change: confirm or
                                     overrule. Still NEVER before it acts.
a run, unsupervised      on          AFTER the run, never during it: what  as above; the
                                     H' decided in your place -- the       delegation on
                                     requests it answered (as ADRs), the
                                     HARD changes it accepted -- to keep
                                     or take back. Yours still: GOAL.md,
                                     the zones you declared.
```

SOFT means the change adds something and breaks nothing -- a new component, a
new operation, a new criterion. HARD means it changes something others already
rely on, or something above a node, such as a container.

**By hand needs nothing.** Write the SPEC.md files yourself, in an editor or in
the cockpit, and the whole first layer works -- the gate, drift, test evidence,
the change set, the accepted state, a `verified` that has to be earned. No
agent, no model, no key. What the "needs" column names is what the HELP costs;
the engine itself costs nothing.

**Who clears a change.** Wherever a spec comes from, it is measured the same:

```text
a SOFT change   E, on a passing gate
a HARD change   you -- or, with the delegation on, H' for ONE narrow kind: a
                breaking change to a consumed component contract that E found
                migrated; you confirm or overrule it afterwards
```

**The floor does not change how a switch behaves** -- it changes what exists when
you start. A guided floor arrives with the container, its build manifest, the
invariants you answered for, the accepted state, the two manuals and the goal; a
bare one is a root and `- TODO`, and everything a switch measures against is
yours to write first. For a run that matters most: it needs GOAL.md and the
manuals, and on a bare floor nobody has written them (`cli.py init --does ...`
writes them; `cli.py round --start` says what is missing).

**The switches are not one ladder**, which is why the table says what each does and not which is higher:

```text
delegation  on | off, per project: who accepts a pending HARD change. When on,
            H' may, inside its scope, once E finds the consumers migrated. Set
            with `cli.py delegate ROOT on` or the switch in the cockpit.
run         on | unsupervised, and not a level at all: an operating mode. What
            is delegated is the AUTHORSHIP of intent, not a gate -- and H holds
            the boundaries either way. On, what is above a node waits for you
            and the run ends `asking`; unsupervised, H' answers it between
            rounds in your place, and you review every answer after the run.
            Unsupervised needs the delegation on -- which is why the table has
            no row for it with the delegation off.
```

**Asked after, in a run.** A run is unattended, so it cannot ask at the moment a
question comes up; it goes on credit, and you decide at the end:

```text
                asked before the code            asked after it (a run)
--------------  -------------------------------  ---------------------------------
you approve     you waited; the run stood still  nothing lost
you reject      no code was built in vain        the work built on it is taken
                                                 back -- the gate holds it until
                                                 then, the change set shows what
you have to be  there, during the run            there at the end
```

A run that asks early is not offered, on purpose: it would make you the run's
clock, and that is what working step by step already is. What you want decided
before any code, decide before the run -- in GOAL.md, or as an invariant or ADR
in ARCHITECTURE.md (AUTONOMY.md, "Asked after, not before").

(There was a third switch, a slider in this window: the draft gate D0-D2, for
specs drafted here. Specs are drafted by P in the harness now, and measured by
the gate like every other change.)

The switches themselves, with their limits, are in
[../spec-growth-engine/AUTONOMY.md](../spec-growth-engine/AUTONOMY.md).

### A run

`/sge:run [N] [unsupervised]` in the harness, in the project's directory. The
agent reads `ORCHESTRATOR.md` and `GOAL.md` and is the intent author; what the
engine contributes is three things.

```text
before         `cli.py round ROOT --start`: is the project ready? The goal, the
               two manuals, and -- unsupervised -- the delegation
               (rounds.blockers). A run that begins without them fails slowly,
               and the failure reads like the agent's.
in a round     the intent author asks P and C through `draft`, `revise` and
               `code`. Each stops with `ASK <role> <brief>` (exit code 3): a
               fresh subagent answers the brief, and the same command, run
               again, goes on (agent/brief.py).
after a round  `cli.py round ROOT --n N --of M`: E records the tests and runs the
               gate, H' checks GOAL.md against the specs and the tests (one more
               ASK), and the rule says `NEXT` -- what is missing, the next
               round's work -- or `RUN done | asking | blocked | unchecked |
               limit` (engine/iteration.py). When the run is over, H' also
               briefs every pending HARD change, so the homework is done when
               you look.
```

What the engine does NOT do: start the agent, hold its session, or stop it. The
harness does, and its transcript is the record of what the agent did. In the
project, every round, every goal check and every decision is in
`ROOT/.sge/autonomy.jsonl`; a role's briefs and answers are working files in
`ROOT/.sge/briefs/`, cleared after a few days; C's reports are kept in
`ROOT/.sge/code/`.

## Headless gate (CLI + git pre-commit hook)

`cli.py` is the *blocking gate*, and every other step of the method. The checks
are deterministic and offline, and exit non-zero so a commit that drifts spec
from code is refused.

```sh
uv run python cli.py validate [ROOT]     # spec-side structure (intent graph)
uv run python cli.py drift    [ROOT]     # code drift (evidence vs depends_on)
uv run python cli.py gate     [ROOT]     # validate + drift = the commit gate
uv run python cli.py test     [ROOT]     # run the tests, record them as evidence
uv run python cli.py test     ROOT --command "CMD" [--at DIR] [--timeout S] [--report PATH]  # record the project's own test command
uv run python cli.py test     ROOT --baseline [--by NAME]            # measure the test base on the untouched tree
uv run python cli.py pending  [ROOT]     # H's inbox, as the Requests window lists it
uv run python cli.py accept   ROOT ID... | --all [--by NAME]         # H accepts
uv run python cli.py reject   ROOT ID... --reason TEXT [--by NAME]  # H rejects
uv run python cli.py answer   ROOT waiver|decision NODE ACTION     # H answers a request
uv run python cli.py delegate ROOT [on|off] [--by NAME] # H: who decides pending HARD
uv run python cli.py draft    ROOT ID --parent P --kind K --intent TEXT  # P drafts a node   (ASK)
uv run python cli.py revise   ROOT ID --change TEXT                      # P revises a spec  (ASK)
uv run python cli.py compact  ROOT ID [--force]                          # P: fewer words    (ASK)
uv run python cli.py code     ROOT ID [--instruction TEXT]               # C implements      (ASK)
uv run python cli.py prepare  [ROOT]     # H' briefs each pending HARD change               (ASK)
uv run python cli.py decide   [ROOT]     # delegation on: H' decides the HARD changes it may (ASK)
uv run python cli.py check    ROOT       # does it meet GOAL.md? E measures, H' checks       (ASK)
uv run python cli.py round    ROOT --start | --n N [--of M] [--unsupervised] [--blocked WHY]  (ASK)
uv run python cli.py extend   ROOT [--must LINE... --always LINE...]     # what next?        (ASK)
uv run python cli.py duplicates [ROOT]   # capability duplicate scan (advisory)
uv run python cli.py index    [ROOT]     # generate project.index.json
uv run python cli.py init     ROOT --id ID --container NAME | --like OLD  # lay a floor
uv run python cli.py archetypes          # the stacks a floor can be laid for
uv run python cli.py roles    ROOT [ROLE=MODEL...] [--clear]  # which model H asked for, per role
uv run python cli.py manuals  ROOT       # render AGENTS.md / ORCHESTRATOR.md again
uv run python cli.py install-hook [ROOT] [--force]   # wire .git/hooks/pre-commit
```

**ASK.** The commands marked so need a role's judgement. They do not call a
model: they write a brief to `ROOT/.sge/briefs/`, print

```text
ASK <role> <path of the brief>
  Have a FRESH <role> agent answer it -- its whole prompt is:
      Read <path> and do what it says.
  It writes its answer to <path>.answer.json
  THEN run the same command again:  <the command>
```

and exit with code 3. Run again once the answer is there, they go on -- to their
result, or to the next ASK. An answer is found by a key made of the role, the
question and the whole prompt: if the project changed in between, it is another
question, and the role is asked again. Nothing else asks anybody: the gate, the
tests, `pending`, `accept` need no agent at all.

`install-hook` writes a `pre-commit` hook into the nearest `.git` repo that runs
`cli.py gate ROOT` via `uv run --project <cockpit>`. An undeclared cross-node
import (or any structural HARD error) then blocks the commit until the spec
gains the `depends_on` edge or the code drops the import -- no silent drift
reaches history. (Also available in the GUI: Validate > Install Git Hook.)
The gate is offline; `duplicates` is advisory and never blocks.

**HARD changes without a Save click.** An agent has P write SPEC.md files and
runs the gate, so there is no moment to ask anyone. Once a project tracks an
**accepted state** (`accept ROOT --all` records the current graph in
`.sge/accepted.json`; a laid floor starts with one), the gate measures every
node against it:

```text
change at SOFT or below    accepted by E on a passing gate (logged, actor E) --
                           Validate > Gate in the cockpit shows each with its diff
HARD change                PENDING: the gate still passes, but the node -- and
                           the consumers of a broken contract -- cannot be
                           `verified` until H runs `accept ROOT ID`
```

`pending ROOT` lists what waits, with the same consumer impact the cockpit shows.

**Assisted HARD.** `prepare ROOT` has H' (a fresh agent -- not the one whose
change it is) write a brief for each pending HARD change: what changes, the
risks, non-breaking alternatives, and a recommendation with a confidence. The
brief is bound to that exact change and goes stale if the node changes again.
H decides -- `accept`, or `reject --reason` -- and the log records the brief H
had. A REJECTED change blocks the gate with H's reason until the node is
restored (`pending` prints the accepted spec) or changed differently.

**Delegation: H delegates, H' decides inside the boundary.** `delegate ROOT on` (H only)
lets `decide ROOT` accept a pending HARD change when it is a breaking change to
a component contract that nodes in the graph consume, E finds it **migrated**
(the node and every consumer tested after the change, no consumer still naming
an operation the node no longer provides -- `test ROOT` records that evidence),
and the brief from H' recommends it. Protected zones, containers,
ARCHITECTURE.md, new nodes, deletions and structure changes are never decided
this way. Every acceptance by H' waits in `pending` and the Requests window for
H: `accept` confirms it, `reject --reason` overrules it (the node's accepted
spec goes back, the gate blocks until it is restored). Nothing counts how often
H' was right: it is a delegation, bounded by structure (AUTONOMY.md §3).
In the cockpit, Save measures against the same accepted state and records what
you saved. Without the file nothing is tracked.

## The cockpit

A window on a project: what is there, what state it is in, and what waits for
you. It starts no run and calls no model; `/sge:show` opens it from the harness,
and **Open > Reload** shows what a round changed.

Picking a node in the **Target node** box loads its `SPEC.md` into the editor.
If the editor holds a spec nobody saved -- a hand edit -- the cockpit asks
first; say no, and it stays, with the target back on the node it belongs to.

The GUI also has a graphical view of the SPEC graph. Use the **Tree...** button
next to the target selector or **Node > Show Tree**. Clicking a node selects it
as the target, double-clicking loads that node's `SPEC.md`.

It shows **both edge types**, because with more than one container the ownership
tree alone hides what matters:

```text
--------  solid    ownership ("consists of")  - the C4 tree, y = depth
....>     dashed   depends_on ("uses contract") - the DAG, lifted to the nearest
                   VISIBLE box, so a collapsed container still shows its coupling
red box   a node whose `parent` is not in the graph. It gets laid out at root
          level, where it would otherwise pass for a second system.
+n / -    collapse badge; n = descendants hidden behind this box
```

Subtrees **below container level are collapsed on open**, because the layout is
~230px per LEAF: three containers with four components each are ~3100px wide
(about 3.5 screens) expanded, ~1060px collapsed. **Expand All** / **Collapse
All** are in the button row.

Zoom is `40%`..`250%`: the **-** / **+** buttons, **Fit** (scales the current
graph into the window, never magnifying past 100%), **100%**, or
`Ctrl`/`Cmd`+wheel. Plain wheel scrolls, `Shift`+wheel scrolls sideways. Below
`70%` the `kind | status` line is dropped and long ids are ellipsised, so the
boxes stay readable. Fit bottoms out at `40%`; a very wide graph needs
collapsing, not more zoom.

Collapse state and zoom are **remembered per spec root** in `cockpit.json`
(`graph_view`, most recent 20 roots) and restored the next time you open that
project. Switching roots loads that root's own state; ids that no longer exist
are dropped on load.

**Requests (n)** — the button next to *Tree...* (also *Validate > Requests...*)
is the channel back to agents, and the same list `/sge:decide` goes through. An
agent that needs a deviation writes a waiver with `state: requested`; one that
needs a decision above it writes a `decision_requests` entry. Both land here,
and the count on the button is visible as soon as a project opens:

```text
waiver                   Grant...   owner + expiry, becomes state: granted
                         Reject     the node has to meet the rule
decision -> ARCHITECTURE Accept     recorded as a dated ADR, request removed
decision -> a node       Open target  edit that contract yourself, Save,
                         Resolved     then mark it resolved
any decision             Reject     optionally recorded as an ADR
HARD change (pending)    Accept change recorded as accepted; H''s brief, if one
                                       was prepared, is shown and logged
                         Reject...  with a reason; the gate blocks on it
```

The brief for a HARD change is H''s, and H' is a subagent of the harness:
`cli.py prepare` (the plugin's `/sge:decide`, and the end of every run) has it
written; this window shows it. A decision targeting a node is never applied
automatically: the proposal is prose, and merging it into a contract is the
judgement being asked for. Every action checks the request still says what the
list showed -- if an agent or an editor changed the file meanwhile, it refuses
rather than deciding the wrong one. After *Validate*, the guidance says how many
requests await you instead of just "validated", and nodes waiting on H are
outlined amber in the graph.

**Save** (under the editor; the bar there says which node it writes to) writes a
spec you edited by hand. The frontmatter is auto-repaired for the one recurring
YAML breakage (an unquoted `word: word` colon or leading backtick in a scalar):
the offending line is quoted, reported in Guidance (transparent, never silent).
The SAME healing runs **on load/reload** over any SPEC.md edited elsewhere, so a
node never silently vanishes from the tree; files it cannot auto-fix are
reported as broken/hidden. See `specfix.py`. The parser and the CLI **gate stay
strict** -- they BLOCK on invalid YAML; healing is an authoring-time convenience
in the cockpit only. They block, too, on a SPEC.md that parses but is no node --
one with no `id`, or an `id` another SPEC.md already has.
Before writing, Save computes the **change set** (`engine/changeset.py`): which
gate the change falls under and why, who uses this node, which of them mention a
removed operation, and which evidence was recorded against the old contract. A
**HARD** change set asks you to confirm with that report in front of you. Below
its reasons the report says WHAT changed, entry by entry (`-` before, `+`
after), each part under its own gate, HARD first. A save is recorded in the
growth record as your edit.

### Persistent settings (`cockpit.json`, git-ignored)

Non-secret settings persist in `cockpit.json`: `last_root` and `graph_view`. On
launch the cockpit reopens the **last working directory** (override with an
explicit path argument). Nothing about models is stored anywhere here: the
engine calls none.

## Choosing where the spec graph lives

**How the graph grows is the intent author's to decide** (role I): what each
node is for, in which order, how deep. The method says how -- iteratively, one
working vertical slice at a time, decomposing as far as is known and leaving
what would have to be guessed for the slice that needs it; every node on a
slice's path is real. The workflow, and why a guessed skeleton of fakes -- not
early drafting -- is the failure it avoids, is
[../spec-growth-engine/LIFECYCLE.md](../spec-growth-engine/LIFECYCLE.md) §6-§7.
An agent gets the same rule as its manual (ORCHESTRATOR.md); no gate can check
it, because which slice comes next is a judgement.

**Inside an existing repository**, point the root at the subtree you are growing
(`uv run python app.py /repo/apps/newthing`; a run is started in that
directory). The spec root is the scan root, so code elsewhere in the repository
is invisible to validate, drift and the gate -- no configuration, no exclusion
list.

**A whole existing codebase** is adopted, not grown: `uv run python cli.py adopt
/repo [--exclude 'scripts/**'] [--dry-run]`. It writes one node per directory
that holds source files (directories that import each other become one node),
`depends_on` from the imports, and a baseline -- today's test functions and the
names nodes use of each other -- to `.sge/adoption.json`. No model is asked and
no contract is invented. From then on the gate blocks a change to a baseline
test unless the contract of the node concerned NAMES it in the same change
(`contract.baseline_changes`: `tests`, `because` -- a revision made for another
reason frees no test, and a statement covers one change), and a break of a used
name unless that contract is revised. See CONCEPT §7b for what that does and
does not claim.

`test --baseline` measures the **test base** on the untouched tree
(`.sge/testbase.json`): every test of a full run and how it ended. From then on
`test` reads a run from its JUnit report (`{report}` in the recorded command,
or `--report PATH`) and holds it against the base: green when the tests of the
base ran and only those fail that failed in the base. A test the command leaves
out is a test that did not run; a test red before the work began need not be
taken out. A green run moves the base on. The agent measures the base once, on
the adopted tree; replacing it or the command afterwards is H's.

`adopt` also leaves the project ready for a run: it renders the manuals and
writes an empty `GOAL.md` (an existing one is kept). A project that has an
`AGENTS.md` of its own keeps it; the method's manual then lies beside it as
`SGE-AGENTS.md`, and the project's file gets a marked block that points there.
`extend ROOT --must "..."` then says what the project should do next, and a
run builds it.

The **tool** lives in this directory; your **spec graph** (the SPEC.md nodes)
can live anywhere. A directory with no root `SPEC.md` has zero nodes: lay a
floor first -- `/sge:goal`, `cli.py init`, or the cockpit's **New Project...**.

## Node management (you own the nodes)

Nodes are not fixed in the engine - they are your SPEC.md files. In a run P
writes them, at the intent author's request; here is what the cockpit and the
CLI offer you directly:

- **New Project...** - lays the FLOOR of a new project in one window and then
  opens the cockpit on it: the root node, one container with the code layout and
  the build manifest of the archetype you pick, the invariants, and the accepted
  state that every later change is measured against. The invariants are the
  point of the dialog: four defaults to keep or drop, then four questions the
  defaults cannot know (persistence, concurrency, network at run time, anything
  else). An answered question becomes ONE invariant line, in your words; nothing
  is written before you have seen what it would write. It also renders
  `ORCHESTRATOR.md` and `AGENTS.md` with THIS project's paths. Tick **"An AGENT
  will build this"** and it also asks the three things a goal states -- what it
  must do, what must always be true, what is out of scope -- and writes
  `GOAL.md` from them, through the method's template
  (`spec-growth-engine/GOAL.template.md`), with its own "Done means" filled in.
  A few words are not a goal a run can be checked against: `/sge:goal` asks what
  a wish leaves open before it words one. Headless: `cli.py init ROOT --id ID
  --container NAME [--archetype KEY] [--invariant LINE]... [--does LINE]...`.
- **New Project Like...** - lays the floor another project was laid with, in a
  new directory: the answers it recorded (`.sge/groundwork.json`) and its
  `GOAL.md` as it reads now. A second attempt at the same task is a new
  directory, not the first one reset. Headless: `cli.py init NEW --like OLD`.
- **Edit Goal (GOAL.md)...** (Build menu) - the goal of this project in an
  editor; only Save writes it. `/sge:extend` has P propose what a met goal
  could become next, and appends what you choose.
- **Refresh Manuals** - renders `AGENTS.md` and `ORCHESTRATOR.md` again from the
  method's templates, after they changed. The copies are generated: an edit to
  them belongs in the template. Headless: `cli.py manuals ROOT`.
- **New node** - opens a dialog: pick the **parent** (any existing node), a
  **segment** (the last id part), and a **kind** (`component` / `container` /
  `system`). There is no `code` kind: specs end at the component, which nests as
  deep as it needs to -- a file with a contract of its own is a sub-component
  owning that file, and its parent's glob gives the file up by itself (on one
  ownership line the most specific owner wins). The engine creates `<parent_dir>/<segment>/SPEC.md` as an
  empty skeleton and adds it to the parent's `design.children`. The id is
  `<segment>` under the system root, otherwise `<parent_id>.<segment>`.
  For a **container** you also pick a **Code layout** convention (`layouts.py`:
  Java/Maven, Python/uv, Node, Rust, Go, or freeform); it seeds that container's
  `contract.invariants` with its language + code-layout (the C4 tech boundary).
  A system can be polyglot -- each container picks its own; the Spine carries the
  convention down to that container's components. The same archetype also seeds
  the **build manifest** (`pyproject.toml`, `Cargo.toml`, `package.json`,
  `pom.xml`) and declares it as the container's `code`: the layout line says in
  prose where the package root is, the manifest says it again in the build tool's
  language, and seeding both from one entry is what keeps the two spellings of
  one decision in step. It is a FIRST file, never overwritten if one is already
  there, and C owns it from its first run -- it sits in the container's own `code`
  glob, so an agent run may change it through `code`, and it does NOT belong in the
  list of files given to such a run. Without a manifest there is no build root, and
  without a build root nothing records test evidence. Freeform seeds neither. Its
  spec is a skeleton: P fills it (`draft` refuses a node that exists -- `revise`
  it), or you write it here and Save.
- **Rename Node...** - a new last id part for the target node. It shows the plan
  first -- which ids change (the subtree follows: `core.sound.player.x` becomes
  `core.sound.loader.x`), which SPEC.md files move, which are rewritten -- and
  does nothing until you say yes. Every field that names a renamed id follows:
  `id`, `parent`, `depends_on`, `design.children`, a decision request's
  `target`. Only the SPEC.md files move; the code stays where it is, and its
  globs keep naming the same files -- to rename the code as well, `revise` the
  globs and have C move it (`code`). Prose that still names an old id (a spec's text,
  ARCHITECTURE.md, GOAL.md) is listed, not rewritten. The growth record gets a
  `renamed` entry, so a node's history does not end at its old name. A rename
  moves no promise, so what is kept per id follows it: the accepted state (the
  rename is no change set of its own; what was pending stays pending, under the
  new name) and the test evidence (the tests ran on the same code). Headless:
  `cli.py rename ROOT ID NEW`.
- **Delete node** - removes the node's SPEC.md (and its now-empty directory) and
  drops it from the parent's `children`. A node with children is refused unless
  you confirm a **recursive** delete (subtree, post-order). Any nodes that still
  `depends_on` the deleted one are reported as a warning.

Equivalent engine API (used by the GUI):

```python
from engine import parser, nodes
n = parser.load_nodes("example")
nid, path = nodes.new_node("api", "discount", "component", n)   # -> api.discount
n = parser.load_nodes("example")
plan = nodes.rename_plan("example", "api.discount", "rebate", n)  # what would change; nothing done
done = nodes.rename_node("example", "api.discount", "rebate", n)  # -> api.rebate
n = parser.load_nodes("example")
removed, dependents = nodes.delete_node("api.rebate", n)          # recursive=True for subtrees
```

**Find, in every text.** Cmd+F (macOS) or Ctrl+F opens a small find box for the
text that has the focus -- the editor, Guidance, Edit Goal, a report; with the
focus on a button, for the biggest text of that window. Every match is marked
and counted ("3 of 12"), Enter goes to the next, Shift+Enter to the previous,
Esc closes and clears the marks. Case does not matter, and read-only text (a
preview) is searched all the same.

**Find in Specs** (Spec menu, Cmd+Shift+F / Ctrl+Shift+F) - the same words in
GOAL.md, ARCHITECTURE.md and every SPEC.md at once: one line per hit -- where,
which line, the text -- and a double-click opens it with the words marked: a
spec in the editor (the Target box's rule: an unsaved spec there is not thrown
away unasked), GOAL.md in Edit Goal, ARCHITECTURE.md in the editor. For an old
name after a rename, a decision that has to be followed everywhere, a gap a
goal check named (`in core.window  line 54  "..."`).
Headless: `cli.py find ROOT WORDS`.

## The steps, and what each one does

In a run the intent author takes them, through the CLI; by hand, you do, in the
cockpit or an editor. They are the same steps.

1. **A node, and what it is for.** The intent: language and examples.
   `draft ID --parent P --kind K --intent TEXT` has P write the SPEC.md of a new
   node; `revise ID --change TEXT` has it change an existing one, keeping what
   the change does not mention (code globs, depends_on, design.verification, the
   status). P answers a FORM -- the fields of a spec -- and the engine builds
   the file: at the place the layout gives it, with `code` globs derived from
   the **owning container's** code-layout invariants (carried down the Spine),
   and with everything P may not decide left as it was. Why a revise changes
   what it changes, P says in a note of its own -- printed above the change set
   and kept in the growth record -- not in the spec: the prose describes the
   node as it is now. `compact ID` is the same spec in fewer words; it refuses
   to write one that lost a `provides` name unless `--force`.

   **What a spec says, and where.** Each thing once: `provides` what the node
   offers, `invariants` what always holds for IT, `error_behavior` how it fails,
   `acceptance_criteria` what the tests prove; `design.verification` only for HOW
   a criterion is checked where that is not obvious. What ARCHITECTURE.md or the
   ancestors say reaches the node anyway and is not repeated. The prose below
   the frontmatter: what the node is for and why it is shaped this way, in a few
   sentences. P is told all of this for every draft, revise and compaction.
2. **The change set** (`engine/changeset.py`) is printed with every spec P
   wrote, and shown before every Save: which gate the change falls under and
   why, who uses this node -- the nodes that `depends_on` it, and a parent
   component whose code imports it -- which of them mention a removed operation,
   and which evidence was recorded against the old contract. Its last line says
   what to re-code, in order (`code ID --affected` prints that order, as one
   `code` call for the slice).
3. **Build context** (cockpit, optional) - a read-only preview of the scoped
   bundle C gets: ARCHITECTURE.md (global invariants) + ancestor contracts
   (short) + target spec (full) + own code + dependency contracts (one hop). To
   change what C gets, change the spec (or ARCHITECTURE.md) -- an edit of the
   bundle would be recorded nowhere, and the gate would measure against
   something else.
4. **Code.** `code ID [ID ...] [--instruction TEXT]` has C implement the node
   within that bundle, in the node's build root, and report. Several ids are a
   slice: one coder and one bundle for every node a growth step changes. C's word is not the
   check: `test` and `gate` are.
5. **Validate** - spec-side structural check (intent graph). Does NOT run tests.
6. **Drift (code)** - code-side check: source imports vs declared `depends_on`.
   Import edges are detected per language: TS/JS (relative + require/dynamic),
   Java (`import a.b.C;` + wildcard), Kotlin (by package + top-level decl),
   Dart (relative/`part` + `package:<name>/...`), Python (`import a.b`,
   `from a.b import c`, relative `from .m import x`), Go (`import "mod/x"` and
   import blocks, resolved through the nearest `go.mod`; a package is a directory,
   so the edge goes to its owned non-test files). Edges to external/library
   code are ignored. Parent->child (ancestor->descendant) edges are realization,
   not dependencies.
   An undeclared cross-node import is a HARD error and blocks the gate. Orphan
   detection is language-aware: the scanned file extensions are the union of those
   the `code` globs declare (`*.py` -> `.py`) AND those implied by the project's
   build manifests (pom.xml -> `.java`, pyproject.toml -> `.py`, package.json ->
   `.ts/.js`, ...). The manifest source matters because a directory glob like
   `pkg/**` names no extension; without it, deleting or rewriting an owner could
   silently drop its code from the scan. `code` globs are **project-root-relative**
   (the spec's location is independent of where the code lives), e.g.
   `code: ["cli/src/main/java/app/**"]`.
   Ownership is best declared explicitly; the gate catches any file you forgot to list.
   **Gate** (Validate menu) - Validate and Drift together: the commit gate, as
   `cli.py gate` and the git hook run it. On a PASS, E clears every change at SOFT
   or below against the accepted state -- what a run or an editor outside the
   cockpit wrote; what you Save in the cockpit is accepted as you save it. The
   report (in the editor, read-only) shows each change it cleared with its diff;
   on a BLOCK nothing is cleared, and the report says which changes wait for a
   pass. HARD changes stay yours, in Requests. No tests, no model.
7. **Run tests** - runs the project's tests at the node's build root
   (`mvn`/`uv run pytest`/`cargo`/`gradle`/`npm`/`flutter` by manifest). The verdict
   is **recorded as test evidence** (`.sge/evidence.json`) for every node sharing that
   build root. This backs the status lifecycle: a node marked **`verified` without a
   passing evidence record is a HARD error** (no fake completion) -- the gate blocks
   until tests are (re)run or the status is lowered. A FAIL records `fail` -> also blocks
   `verified`. (`.sge/` is a local trust marker, best git-ignored.)
   Evidence is recorded per **build root**; `engine/attribution.py` additionally
   maps each test file to the nodes it exercises (it is owned by the node, or it
   imports code the node owns) and the gate **WARNS** when a `verified` node has
   no test attributed to it. It warns rather than blocks because attribution is
   static -- reflection, fixtures and subprocesses are invisible to it
   (LIFECYCLE.md 5a).
   Second limit (LIFECYCLE.md 5b): evidence is local while `status` is committed,
   so a fresh clone has no records and the gate blocks every `verified` node
   until the tests are re-run. CI must run the tests before the gate; it cannot
   gate a bare checkout.
8. **Generate Index** (Validate menu / `cli.py index`) - writes `project.index.json`:
   a deterministic snapshot of the spec graph + capabilities + ownership/dependency/
   code edges + each node's status & test evidence. Generated, never hand-authored.

9. **Does it meet the goal?** `check ROOT` (`/sge:check`): E runs the tests and
   the gate, and on a green floor H' checks the result against `GOAL.md` -- what
   a run's last round says, without a run. The verdict: **done** (green, no gap,
   nothing waits for you), **gaps** (with the list), **asking** (something waits
   -- a pending HARD change counts too), **red** (the failing tests and gate
   errors; H' is not asked) or **unchecked** (H' gave no usable answer). Each
   gap says where it sits: H' quotes a few words from the spec or GOAL.md that
   shows it, and the engine finds the line.

### Capability Registry (horizontal reuse axis)

The Spine gives vertical context ("what must I conform to?"). The **Registry**
gives the orthogonal answer ("what already exists that I could reuse?") so the
same capability is not built twice in unrelated branches. `Registry` menu:

- **Find Capability** - search existing `provides` contracts before building.
  Match -> `depends_on` it (REUSE); no match -> create a `shared` node so the
  next slice finds it. (Every `draft` hands P the registry for the same reason.)
- **Duplicates** - mechanical detector over the evidence graph. Combines
  contract-text similarity + signature shape + shared external dependency
  (e.g. two nodes that both `import pdfplumber` with a `path -> Text` surface).
  Skips ownership-line pairs (realization) and pairs already linked by
  `depends_on`. Surfaces high/medium clusters for human judgement.
- **Claim Capability** - register an intent-level claim before building; a
  matching open claim raises CONCURRENT-CAPABILITY-CREATION so two slices
  coordinate (one builds the shared node, the other depends on it). Claims live
  in `CAPABILITIES.claims.json` at the project root.

Similarity is lexical (token Jaccard). `find` and `duplicates` take an injected
re-ranker and judge, so a semantic layer can be put on top without the engine
calling a model; none is wired today.

Try the drift gate against the bundled fixture (has one deliberate violation):

```sh
uv run python -c "from engine import parser, drift; \
  n=parser.load_nodes('example-ts'); print(drift.run(n,'example-ts'))"
# -> undeclared dependency: checkout -> util ... gate: BLOCK
```

## Not yet implemented

- "Dependency bypasses contract" (importing another node's internal files):
  needs an explicit public-surface marker in the spec.
- Bare/workspace-alias TS import resolution (only relative TS specifiers are
  resolved; Java/Kotlin/Dart/Python use symbolic resolution against owned files).
