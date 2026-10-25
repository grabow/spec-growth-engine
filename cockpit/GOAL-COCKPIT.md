# Spec Growth Engine - Goal Cockpit

The goal cockpit is the second application in this repository. The cockpit
(`app.py`) is a workbench: you pick a node, write what it is for, draft and
revise its `SPEC.md`, and watch the graph grow under your hands. The goal cockpit
is the other end of the same engine: you write what you want built, in your own
words, press **Start**, and watch.

```sh
cd cockpit
uv run python goal_cockpit.py [PROJECT_DIR]
```

## Two applications, one engine

```text
                  cockpit (app.py)                goal cockpit (goal_cockpit.py)
you write         the intent of each node         the goal, once (GOAL.md)
specs come from   P, node by node, at your gate   the agent I and P, inside a run
you are asked     at every draft (D0-D2)          only when a run cannot go on
the unit of work  one node                        a CHAIN of runs
what it is for    growing a graph by hand,        having an agent build it,
                  seeing every step               answering only what is yours
```

Both write through the same code -- `groundwork` lays the floor, `orchestrate`
runs, `engine/inbox` records a decision, `extend` grows the goal -- and both are
held by the same deterministic gate. The goal cockpit adds no second engine and
no second set of rules; it adds the chain. A project started in one opens in the
other.

## What happens when you press Start

```text
no SPEC.md yet      -> it offers to lay the floor first: a root, a container for
                       your stack, the invariants that hold everywhere
no GOAL.md yet      -> your words become GOAL.md
then                -> a run: I writes the node intents, P the specs, C the code;
                       E tests and gates; on a green floor H' checks the goal
```

A run is unattended and ends with a verdict. What the chain does next is one
rule, in `extend.after_run`, and is tested without a GUI:

```text
a request waits        ->  ask     a window with the question and the options;
                                   answering it starts the next run
the goal is met        ->  extend  a window with P's proposals for what could
                                   come next; choosing one appends it to GOAL.md
                                   and starts the next run
error, blocked, limit  ->  stop    the reason, in words, and the log
```

So a question never hangs a run: the run ends, you answer, and the next run
builds on the answer. The chain, not the single run, is the unattended unit.

## The goal only grows

An extension is appended to the sections of `GOAL.md` it belongs to. Nothing
already in it is rewritten or removed, so every later run is measured against
the whole goal, the old statements included: a promise is not withdrawn because
a new one arrives. `GOAL.md` stays your prose -- P proposes, you choose.

## Settings in the window

- **rounds per run** -- how many rounds one run may take before it stops at
  `limit`.
- **H' also answers inside a run** -- the run is unsupervised: the reviewer H'
  answers what it is allowed to answer, and its decisions wait for your review
  after the run. Only available once the delegation is switched on for the
  project (in the cockpit, or `spec-growth-engine/AUTONOMY.md`).
- **Stop after this run** -- the run finishes its round, and the chain ends.

## Requirements

The same as for agent runs in the cockpit: the Codex CLI for the agents I and C,
and an endpoint for each of P, H', I and C in `cockpit/.env` -- see
[README.md](README.md#models-endpoints-and-keys-cockpitenv).
