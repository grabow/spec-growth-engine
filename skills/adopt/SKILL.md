---
name: adopt
description: Bring an existing codebase under the Spec Growth Engine -- one node per source directory, written from the code as it is, with today's tests and the names the parts use of each other as the baseline. Use when the user wants to use the engine on a project that already has code and no SPEC.md, before /sge:extend and /sge:run.
argument-hint: "[--exclude GLOB ...]"
---

# An existing project, under the graph

`/sge:goal` starts a project from a wish. This is for code that is already
there. Nothing is invented: no model is asked, and no intent is written for
code nobody described. The graph is read from the directories and the imports;
the contract of every node is a BASELINE -- the tests as they are, and the names
other nodes use of it. From then on the gate holds one rule: what the baseline
holds changes only together with the contract of the node concerned.

The engine is one command. Wherever this text says `sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

## 1. Where

The project is the current directory. If it has a `SPEC.md` with front matter
at its root, it is under the graph already: say so, and point to `/sge:extend`
or `/sge:run`.

## 2. Show what it would write

```sh
sge adopt . --dry-run
```

It prints the nodes, the directories it merged because they import each other,
and any document called `SPEC.md` it will leave alone. Show that to the user.
Ask whether something should stay outside -- generated files, vendored code,
one-off scripts -- and pass each as `--exclude GLOB`. Tests are never excluded.

## 3. Adopt

```sh
sge adopt . [--exclude GLOB ...]
```

It writes a `SPEC.md` per node, the baseline (`.sge/adoption.json`), the
manuals and an empty `GOAL.md`, and runs the gate. A project that has an
`AGENTS.md` of its own keeps it: the method's manual then lies beside it as
`SGE-AGENTS.md`, and the project's file gets a short block that points there.

Report what was written and what the gate said. If the gate blocks, show its
report (`sge gate .`); do not edit a `SPEC.md` to make it pass.

## 4. What next

Nothing has been built or changed. Say that the next step is the user's:
`/sge:extend <what it should do next>` puts it into `GOAL.md`, and `/sge:run`
builds it. Do not start either unless they asked for it.
