# Spec Growth Engine

**Say what you want. An agent builds it. A gate that cannot be talked into
anything checks it.**

[Install](#install) · [Build your first program](#build-your-first-program) ·
[How it works](#how-it-works) · [Skills](#choose-a-skill) ·
[Manual](cockpit/MANUAL.md) · [Papers](#papers)

The Spec Growth Engine is a plugin for Claude Code and a small engine behind
it. You describe a goal in your own words. An agent grows the program toward it
as a graph of specifications -- a **planner** writes each spec, a **coder** each
part's code, a **reviewer** that has seen neither the work nor what its author
says about it checks the result against your goal -- and a deterministic
**gate** blocks whatever does not hold. **You** decide what is yours to decide,
and nothing else.

<img src="cockpit/docs/quickstart/07-pong.png" width="420" alt="Pong, grown from a goal of a few lines">

## Install

You need [uv](https://docs.astral.sh/uv/) and
[Claude Code](https://claude.com/claude-code).

```sh
claude plugin install sge --marketplace grabow/spec-growth-engine
```

Then start `claude` in the directory of your project -- an empty one, for a new
project. A project that already has code is brought in with `/sge:adopt`.

No API key is configured anywhere: the engine calls no model. The agent and
its helpers run on the model your Claude Code runs on.

## Build your first program

**Say what you want**

```text
/sge:goal Pong on the desktop: one player with the mouse against a bot, first to 5 wins.
```

The agent asks what your wish leaves open -- the stack, what the player sees,
what happens after a win -- and writes the goal as lines that can be checked.
When you agree, it sets the project up: `GOAL.md`, the first specs, the rules
that hold everywhere.

**Let it run**

```text
/sge:run
```

The agent works in rounds: a spec for each part, then its code and tests. After
every round the engine runs the tests and the gate, and a fresh reviewer checks
your goal statement by statement. What is missing becomes the next round. The
run ends when the tests are green, the reviewer finds no gap, and nothing waits
for you -- not when the agent says so.

**Decide what is yours**

```text
/sge:decide
```

If the run changed something other parts rely on, or needs a decision above
its own level, it does not decide it. You are shown what would change, who is
affected and what the reviewer recommends, and you answer: accept, reject, or
later.

**Play**

```sh
cd game && uv run pong
```

**Grow it**

```text
/sge:extend
```

The planner proposes what the program could do next; you pick. Your choice is
added to `GOAL.md`, and the next `/sge:run` builds the difference -- measured
against the whole goal, the old statements included.

## How it works

| Role | What it knows | What it does |
|---|---|---|
| **You** | The goal and what matters | Say what you want; decide every change others rely on. |
| **The agent** | Your goal and the whole project | Says what each part is for, and in which order the program grows. Writes no spec and no code. |
| **Planner** | One brief, nothing of the conversation | Turns one intent into one specification. |
| **Coder** | One brief, nothing of the conversation | Implements one part from its specification, with its tests. |
| **Reviewer** | One brief, nothing of the conversation | Checks the result against your goal; recommends on breaking changes. |
| **Engine** | The files | Runs the tests and the gate, records the evidence, and decides whether a run is over. Calls no model. |

Planner, coder and reviewer are fresh subagents: each is started for one piece
of work with a brief the engine wrote, and nothing else. That is what makes the
reviewer's verdict its own. The gate is not a model's opinion at all: it checks
that the code matches the specs, that nothing grew outside them, and that
"done" is backed by recorded test results.

## Choose a skill

You can use each skill when you need it.

| Skill | Use it to… |
|---|---|
| `/sge:goal` | Turn a wish into a goal that can be checked, and set a project up. |
| `/sge:adopt` | Bring code that is already there under the engine, as it is: a part per source folder, today's tests as its contract. A change that edits an existing test must then name that test in the part's contract, with the reason. |
| `/sge:run` | Build toward the goal, in rounds. `/sge:run 3` limits the rounds; `/sge:run reviewer=opus` names a model for a helper. |
| `/sge:decide` | See what waits for your decision, and answer it. |
| `/sge:extend` | Add to a goal that is met: the planner proposes, you pick. |
| `/sge:check` | Ask whether the project meets its goal as it stands. Nothing is changed. |
| `/sge:show` | Open the cockpit: the graph of parts, every spec, what waits for you. |
| `/sge:delegate on` | Let the reviewer accept a narrow kind of contract change in your place; you review each one afterwards. `off` takes it back. Needed for `/sge:run unsupervised`. Only you can run it. |

<img src="cockpit/docs/manual/11-node-graph.png" width="520" alt="The cockpit's node graph">

## Without an agent

The gate is a complete tool by itself -- offline, deterministic, no model:

```sh
git clone https://github.com/grabow/spec-growth-engine.git
cd spec-growth-engine/cockpit
uv run python cli.py gate /path/to/project          # do specs and code agree?
uv run python cli.py install-hook /path/to/project  # ...on every commit
```

## Learn more

- [Quick start](cockpit/QUICKSTART.md): the first program, step by step.
- [Manual](cockpit/MANUAL.md): every skill, the two switches for how much is
  delegated, and the cockpit.
- [The plugin](PLUGIN.md): how the helpers are started, and what that
  does and does not guarantee.
- [Reference](cockpit/README.md): every command of the engine.
- [The method](spec-growth-engine/SPEC-GROWTH-ENGINE.md): the specification
  graph, the gates, who may decide what.
- [Status](cockpit/STATUS.md): what is built, what is not, and the known limits.

## Papers

- **The method** -- Hartwig Grabowski. *The Spec Growth Engine: Spec-Anchored,
  Code-Coupled, Drift-Enforced Architecture for AI-Assisted Software
  Development.* [arXiv:2606.27045](https://arxiv.org/abs/2606.27045), 2026.
- **The first implementation** -- Hartwig Grabowski. *Implementing the Spec
  Growth Engine: Preventing Spec-Code Divergence, and Growing the Spec with
  Agents.* [arXiv:2610.11725](https://arxiv.org/abs/2610.11725), 2026.

The papers describe the method and its first implementation, in which the
engine drove the run itself and each role had its own model endpoint. That
state is tagged: `git checkout v1-paper`. Here the roles are subagents of
Claude Code and the engine calls no model. The method is the same; how a role
is reached is not.

## Status

A research prototype, in active development. The engine is covered by a test
suite. The form described here -- a plugin, with the roles as subagents -- is
new and has so far been used only on small increments of one small project.
Expect the interfaces to change.

## License and author

Licensed under the [Apache License 2.0](LICENSE).

Hartwig Grabowski, Hochschule Offenburg --
hartwig.grabowski@hs-offenburg.de --
ORCID [0009-0001-4300-2626](https://orcid.org/0009-0001-4300-2626)
