---
name: extend
description: When a Spec Growth Engine project has met its goal -- have the planner propose what it could do next, let the user pick and edit, and append their choice to GOAL.md for the next run. Use after a run ends DONE, or when the user asks what the project could do next or wants to add to its goal.
argument-hint: "[what you want added, if you already know] [planner=MODEL]"
---

# The goal is met -- what next?

A project grows by its goal: the user adds what it should do next, and the next
run is measured against the WHOLE goal, the old statements included. The
planner proposes; the user picks, edits and decides. `GOAL.md` is theirs.

The engine is one command. Wherever this text says `sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

## 1. If the user already said what they want

Take `$ARGUMENTS` (or what they wrote) as the extension. Word it as lines a
reviewer can check -- one behaviour per line, concrete -- show them, and go to
step 4 when the user agrees.

## 2. Otherwise: have the planner propose

```sh
sge extend .
```

It stops with `ASK planner <path>`: start the plugin's `sge:planner` subagent
with exactly the sentence the command printed (`Read <path> and do what it
says.` -- nothing else), then run `sge extend .` again. If `$ARGUMENTS` names a
model for it (`planner=opus`), start it with that model, and run
`sge roles . planner=opus` first; otherwise start it without a model and run
`sge roles . --clear` first. (A `ROLE=MODEL` in the arguments is never part of
the wish.) It prints three to five
steps, each with the behaviours it would add (`must`) and what would have to
hold (`always`).

The planner sees the goal and the contracts, not the code. Before you show a
proposal, check it against what the project does already: drop one that is
there, and say that you did.

## 3. Let the user choose

Show each proposal with its reason and its lines. Ask which they want -- several
may be chosen -- with the question tool if this session has one. They may change
any line, drop one, or write their own.

If a new line contradicts one that is already in `GOAL.md` (the goal says "no
sound", the extension adds sound), say so: appending would leave both. The old
line is the user's to change -- ask, and edit `GOAL.md` only as they say.

## 4. Append their choice

```sh
sge extend . --must "<a behaviour>" --must "<another>" --always "<what must hold>"
```

One `--must` per line, exactly as the user confirmed them. Nothing already in
`GOAL.md` is rewritten. Show the user the goal as it reads now, and say that
`/sge:run` builds the difference. Do not start the run unless they asked for it.
