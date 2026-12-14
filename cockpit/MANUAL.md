# The manual: the skills in your harness, and the cockpit

> Part of the [Spec Growth Engine](../README.md). The shortest way in is
> [QUICKSTART.md](QUICKSTART.md); the reference behind this page is
> [README.md](README.md); the method is in
> [../spec-growth-engine/](../spec-growth-engine/SPEC-GROWTH-ENGINE.md).

Two places, with one job each:

```text
your agent harness   where the WORK happens: the intent author (the harness's
(Claude Code + the   agent), and the planner, the coder and the reviewer as
 plugin)             fresh subagents. Eight skills: /sge:goal /sge:adopt
                     /sge:run /sge:decide /sge:extend /sge:check /sge:show
                     /sge:delegate
the cockpit          where you LOOK and DECIDE: the node graph, every spec, the
(app.py)             gate's reports, the Requests that wait for you. It starts
                     no run and calls no model.
```

Between them sits the engine (`cli.py`): every check, every record, and the
rule that says whether a run is over. It calls no model either.

## Before you start

```sh
claude plugin install sge --marketplace grabow/spec-growth-engine
```

Then start `claude` in the directory of the project you want built. The plugin
brings the engine with it. If you work from a checkout of the repository
instead, start it as `claude --plugin-dir /path/to/spec-growth-engine`.

Nothing else is configured: there is no `.env`, no key and no endpoint. Which
model plays a role is your harness's setting.

## Part 1 -- Who is who

```text
H   you             the goal; what is above a node; every HARD change; waivers
I   the agent you   says what each node is for, in which order the graph grows.
    talk to         Writes NO spec and NO code.
P   a subagent      turns one intent into one SPEC.md
C   a subagent      implements the nodes one step changes, from their SPEC.md
H'  a subagent      checks the goal after every round; briefs a HARD change for
                    you; in an unsupervised run answers in your place
E   cli.py          the gate, the tests' record, the change set, the rule
```

Each subagent is started FRESH for one piece of work, with a brief the engine
wrote and nothing else -- it has not seen the conversation. You can watch this
in the harness: the agent runs a command, it prints `ASK planner <a file>`, the
agent starts a `planner` subagent with the one sentence "Read <the file> and do
what it says.", and then runs the same command again.

## Part 2 -- Walkthrough: a number-guessing game

### Step 1 -- A wish becomes a goal (/sge:goal)

```text
/sge:goal A number-guessing game for the terminal: the program picks a number from
1 to 100, I guess, it says higher or lower, and counts my guesses.
```

The agent asks what this leaves open -- at most four questions, each with
options: which stack (it lists the ones a floor can be laid for:
`python-uv-src`, `java-maven-single`, `node-react`, `rust-cargo`, `go-module`,
`freeform`),
what happens on an input that is no number, whether a game can be played again.
It does not ask how to split the program into components: that is the run's to
decide.

Then it shows the goal as lines a reviewer can check, and changes them until you
say it is yours. Only then it lays the floor (`cli.py init`):

```text
SPEC.md              the root node
game/SPEC.md         the container, with its code layout
game/pyproject.toml  the build manifest
ARCHITECTURE.md      the invariants that hold everywhere
AGENTS.md            the method, for an agent
ORCHESTRATOR.md      the intent author's manual, with this project's paths
GOAL.md              what a run is measured against
.sge/                the accepted state: every later change is measured against it
```

Read `GOAL.md` once more. It is the one document nothing verifies: a sentence
nobody can check there is worth nothing, and a behaviour nobody wrote down is
not built -- or is built by accident.

### Step 2 -- A run (/sge:run)

```text
/sge:run            at most 5 rounds
/sge:run 3          at most 3
```

What you see, in order:

```text
round --start       the engine: is the project ready? (the goal, the manuals)
ROUND 1/5           the agent starts working, slice by slice
draft game.rules    it says what the node is for -> ASK planner -> a subagent
                    writes the spec's fields -> the same command again builds
                    SPEC.md and prints the change set
gate                the specs must pass before any code
code game.rules     ASK coder -> a subagent implements the node and reports;
                    `code A B C` gives one coder all nodes the step changes
test, gate          the whole suite, once per step: recorded as evidence; the
                    gate again
round --n 1         "how did the round end?" -> the tests and the gate once
                    more, then ASK reviewer -> a subagent checks GOAL.md against
                    the specs and the tests
NEXT ...            something is missing: that is round 2's work -- or
RUN DONE ...        it is over
```

The coder runs only the tests of what it changes; the one run of the whole
suite is `test`. It prints as it goes and is stopped after 30 minutes (Step 10
says how to change that), so a suite that hangs does not hang the run.

The agent's own "done" is a claim. The run is done when the floor is green, the
reviewer finds no gap, and nothing waits for you.

How a run ends:

```text
done        green, no gap, nothing waits
asking      green, no gap, but something waits for you -> Step 3
limit       the rounds are used up with gaps still open: they are listed
blocked     the agent says it cannot go on, and why: yours to read
unchecked   the reviewer gave no usable answer: the work stands unjudged
```

### Step 3 -- What waits for you (/sge:decide)

Three kinds of thing are yours and nobody else's:

```text
a HARD change        a promise others rely on was changed. It blocks nothing --
                     the run went on -- but the node and its consumers cannot be
                     `verified` until you accept it. In an adopted project a
                     changed test is one too: `baseline_changes` names the test
                     and says why (Step 10). Read the reason: does the change
                     make the old test wrong, or does the test just check less?
a decision request   a node needs a decision ABOVE it: an invariant for
                     ARCHITECTURE.md, or the contract of a node the agent may
                     not grow. The work assumed an answer and says so.
a waiver             a node asks to deviate from a rule, with a reason and an
                     expiry.
```

`/sge:decide` shows them one at a time: what would change (the `+` and `-`
lines), who is affected, and what the reviewer recommends -- it has a fresh
subagent write that brief first (`prepare`). You answer Accept, Reject (with a
reason) or Later, and the answer is recorded under your name. A rejected change
blocks the gate until the work is taken back: the next run starts with exactly
that.

The agent never answers for you. `accept`, `reject`, `answer` and `delegate`
are your acts; it runs them only with your answer in hand.

### Step 4 -- Look at it (/sge:show)

`/sge:show` opens the cockpit on the project.

![The node graph](docs/manual/11-node-graph.png)

**Tree...** shows the graph: solid lines are ownership, dashed arrows are
`depends_on`. A click selects a node, a double-click loads its `SPEC.md` into
the editor. **Requests (n)** is the list `/sge:decide` goes through; you can
answer there too. **Open > Reload** shows what a round changed -- the window
does not follow the files by itself.

### Step 5 -- Is it done? (/sge:check)

After you answered what waited, or changed something by hand: `/sge:check` is a
run's last round without the run. The tests, the gate, and on a green floor the
reviewer against `GOAL.md` -- nothing is changed. It says `DONE`, or names each
gap with the place it sits (`in game.rules  line 31  "..."`).

### Step 6 -- What next? (/sge:extend)

A project grows by its goal. `/sge:extend` has the planner propose three to
five steps -- each with the behaviours it would add -- or takes what you say you
want. You pick and edit; the lines are APPENDED to `GOAL.md`, and the next
`/sge:run` is measured against the whole goal, the old statements included. If a
new line contradicts an old one ("no sound" -- and now sound), the old line is
yours to change.

### Step 7 -- The rules that hold everywhere (ARCHITECTURE.md)

Invariants reach every node: the planner sees them with every spec, the coder
with every node. What you want decided before any code, write there (cockpit:
**Arch > Edit Arch**, or any editor) -- or in `GOAL.md`. A run is unattended and
cannot ask at the moment a question comes up; what is still open when it starts
is asked afterwards.

### Step 8 -- The two switches

```text
the delegation   off (default): every HARD change waits for you.
                 on: the reviewer may accept ONE narrow kind itself -- a
                 breaking change to a component's contract, once the engine
                 finds the node and every consumer tested after it. You confirm
                 or overrule each one afterwards. Zones (`protected: true`),
                 containers and ARCHITECTURE.md stay yours.
                 You set it: /sge:delegate on (or off; without a word it
                 shows how it stands), or the switch in the cockpit, or
                 `cli.py delegate ROOT on`. The agent cannot: the skill
                 only runs when you type it.
unsupervised     /sge:run unsupervised -- needs the delegation on. Between
                 rounds the reviewer answers the decision requests in your
                 place, each as an ADR in ARCHITECTURE.md that waits for your
                 review: accept it to keep it, reject it to take it back.
```

Whatever they say, the gate runs and blocks: a switch delegates judgement, it
never lowers the floor.

### Step 9 -- By hand, when you want to

Nothing forces a run. You can tell the agent, node by node, what you want
("draft a component game.score under game that keeps the best result"), and it
asks the planner and the coder for exactly that. Or write a spec yourself: load
it in the cockpit, edit, **Save** -- a HARD change asks before it is written --
and **Validate > Gate**. The gate, drift and the test evidence need no agent at
all.

### Step 10 -- Code that is already there (/sge:adopt)

`/sge:goal` starts from nothing. A project that already has code is ADOPTED
instead: start `claude` in its directory and say

```text
/sge:adopt
```

It shows first what it would write (`sge adopt . --dry-run`): one node per
directory that holds source files, directories that import each other merged
into one, `depends_on` from the imports. You say what stays outside --
generated or vendored code, one-off scripts; never tests. Then it writes a
`SPEC.md` per node, the manuals and an empty `GOAL.md`, and runs the gate.

No model is asked and no intent is invented. The contract of an adopted node
is its BASELINE (`.sge/adoption.json`): the test functions as they are, and the
names other nodes use of it. From then on the gate holds one rule: what the
baseline holds does not change silently.

```text
a test is edited     the contract of its node must NAME the test, with the
or removed           reason, in the same change:
                       baseline_changes:
                       - tests: ["tests/test_level.py::test_label"]
                         because: PASSWORD is called UNLOCKED now
                     A helper, a fixture and a constant in a test file count
                     as tests. That the contract was revised for another reason
                     frees no test, and an entry covers one change.
a used name breaks   the contract of its node must be revised and say so
tests, names added   nothing needed
```

The planner writes the entry on the agent's word; it is a HARD change, so it
waits for you (Step 3). The gate sees THAT a test changed and that a reason is
given -- whether the reason is true is yours to judge.

**How the project runs its tests.** The engine knows the tool from the build
file, not how the project runs its suite. `/sge:adopt` looks for the project's
own command -- its CI, a Makefile, its docs -- shows it to you, and records it
(`.sge/test.json`):

```sh
sge test . --command "uv run pytest -n auto --junitxml={report}" --timeout 1800
```

It is one command, without a shell. `{report}` is where the run writes its
JUnit XML report; a runner with a fixed place for it is told by `--report PATH`
instead. `--timeout` is in seconds.

**The test base.** Before anything changes, the suite runs once:

```sh
sge test . --baseline
```

It keeps which tests there are and which fail today (`.sge/testbase.json`).
From then on a run is judged test by test, not by the exit code:

```text
PASS    every test that passed in the base ran, and nothing fails but what
        failed there ("fail as in the base (tolerated)")
FAIL    a test fails that did not fail in the base -- or one is NOT RUN or
        SKIPPED although nobody changed it: left out of the command
```

A test that was edited or removed is not the run's question but the gate's: it
must be named, as above.

So a test that was red before does not block the work, and a run cannot turn
green by leaving a test out. A passing run moves the base on: new tests are held
from then on. Without a report, or without a base, only the exit code counts,
and `test` says so.

The agent measures the base once, on the untouched code. After that the base
and the command are yours, because what fails in a new base is tolerated from
then on. To replace them -- the project changed its test command, or test
cases that come from a data directory went away -- run it yourself, from the
engine's `cockpit/` directory (`sge` speaks for the agent and is refused):

```sh
uv run python cli.py test ROOT --command "..."
uv run python cli.py test ROOT --baseline
```

If the project has an `AGENTS.md` of its own, it stays: the method's manual
lies beside it as `SGE-AGENTS.md`, and the project's file gets a short marked
block pointing there. What next is the same as for a met goal: `/sge:extend`
with what it should do, then `/sge:run`.

## Part 3 -- Reference

### The skills

```text
/sge:goal [wish]            a wish -> questions -> GOAL.md + the floor
/sge:adopt [--exclude G]    existing code -> a node per source directory,
                            today's tests as the baseline, the project's test
                            command and the test base, empty GOAL.md
/sge:run [N] [unsupervised] the intent author, in at most N rounds (default 5)
/sge:decide [answer]        what waits for you, one at a time; records the answer
/sge:extend [wish]          a met goal: proposals, your choice, appended
/sge:check                  does it meet GOAL.md, as it stands?
/sge:show                   open the cockpit on the project
/sge:delegate [on|off]      the delegation: show it, or set it -- only you can
```

Which model plays a role: the intent author is the session's (`claude --model
...`). For the three subagents you may say it per call -- `planner=`, `coder=`,
`reviewer=` with the harness's short names:

```text
/sge:run 3 planner=fable coder=sonnet reviewer=opus
/sge:check reviewer=opus
```

Unnamed, the planner and the coder run on the session's model and the reviewer
on `opus` (its definition asks for it, so that it is not the model whose work
it judges -- unless the session itself runs on Opus).

### The cockpit: the main window

```text
Target node    pick a node: its SPEC.md is loaded into the editor (an unsaved
               edit there is not thrown away unasked)
Tree...        the node graph: zoom, collapse, both edge types
Requests (n)   what waits for you; the count is there as soon as a project opens
Delegation     the switch: may H' accept HARD changes in its scope?
Guidance       what the last action said
View / Editor  a spec, a report, a preview; Save writes the spec of the node
               the bar names
```

### Open

```text
Open                 another project directory
New Project...       lay a floor: root, container, invariants, manuals, GOAL.md
New Project Like...  the floor another project was laid with, in a new directory
Refresh Manuals      render AGENTS.md and ORCHESTRATOR.md again from the templates
                     (SGE-AGENTS.md, where the project keeps an AGENTS.md of its own)
Reload               read the files again -- after a round
```

### Node

```text
Show Tree        the node graph
New Node         an empty skeleton under a parent (a container also picks its
                 code layout and gets its build manifest)
Rename Node...   the plan first: which ids change, which files move
Delete Node      the SPEC.md; a subtree only when you confirm it
```

### Arch

```text
Edit Arch / Save Arch   ARCHITECTURE.md in the editor
```

### Spec

```text
Load Spec / Save Spec   the target's SPEC.md; Save computes the change set and
                        asks before a HARD one
Find in Specs...        words in every spec, GOAL.md and ARCHITECTURE.md
                        (Cmd+Shift+F); Cmd+F finds in the text that has the focus
```

### Build

```text
Build Context           a read-only preview of what C gets for the target
Run Tests               the tests at the target's build root, recorded as evidence;
                        judged as `sge test` does -- against the test base, if
                        there is one (Step 10)
Edit Goal (GOAL.md)...  the goal in an editor; only Save writes it
```

### Validate

```text
Requests...        the same window as the button
Validate           the spec-side structure
Drift              code vs. declared depends_on; orphans
Gate               both -- the commit gate; on a pass E clears SOFT changes and
                   shows each with its diff
Generate Index     project.index.json
Install Git Hook   the gate as a pre-commit hook
```

### Registry

```text
Find Capability    what already exists that could be reused
Duplicates         probable duplicate capabilities, for your judgement
Claim Capability   say you are about to build one, so two slices do not
```

### The Requests window

```text
waiver                    Grant... (owner, expiry)  |  Reject
decision -> ARCHITECTURE  Accept (recorded as an ADR)  |  Reject
decision -> a node        Open target (edit the contract, Save)  |  Resolved  |  Reject
HARD change               Accept change  |  Reject... (a reason)
accepted by H'            Accept change (confirm)  |  Reject... (overrule)
```

The brief for a HARD change is shown when one was prepared; the cockpit does not
ask for one -- `/sge:decide` does, and so does the end of every run.

## Where to read on

- [README.md](README.md) -- every command, the change set, drift, test evidence.
- [../spec-growth-engine/AUTONOMY.md](../spec-growth-engine/AUTONOMY.md) -- the
  switches, how a role is reached, and what remains a matter of trust.
- [../spec-growth-engine/LIFECYCLE.md](../spec-growth-engine/LIFECYCLE.md) --
  how a graph grows: slices, and why a guessed skeleton is the failure.
- [../PLUGIN.md](../PLUGIN.md) -- the plugin itself.
