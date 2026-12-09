---
name: goal
description: Start a new Spec Growth Engine project from what the user wants built -- ask what is still open, lay the project's floor (root, container, invariants, manuals) and write GOAL.md, the goal a run is measured against. Use when the user describes something to build and the folder has no SPEC.md yet, or asks to set up a project for /sge:run.
argument-hint: "[what you want built, in your own words]"
---

# From a wish to a goal a run can be measured against

A run builds what `GOAL.md` says, and a reviewer checks the result against it
statement by statement. A sentence nobody can check is worth nothing there, and
a behaviour nobody wrote down is not built -- or is built by accident. So before
the first run, the goal is talked through with the user. It stays THEIR goal:
you ask and you word, they decide.

The engine is one command. Wherever this text says `sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

## 1. Where

The project is the current directory. If it already has a `SPEC.md`, it has a
floor: do not lay a second one. Say so, and point to `/sge:extend` (the goal is
met, what next?) or `/sge:run`.

If it has no `SPEC.md` but does have code, this is not the way in: a floor is
laid for a project that starts here. Say so, and point to `/sge:adopt`.

## 2. Ask what the wish leaves open

Start from `$ARGUMENTS`, or ask what they want built. Then ask only what you
cannot settle yourself and what changes what gets built -- at most four
questions, each with concrete options where you can offer them:

- **the stack**: `sge archetypes` lists the ones a floor can be laid for; offer
  the fitting ones.
- **what a user does and sees**: the behaviours that are easy to assume and
  easy to miss. What starts it? What does the user see while it runs -- a score,
  a result, an error? What ends it, and what happens then?
- **what must always hold**, whatever is done: survives a restart, works
  offline, never loses an entry.
- **what is deliberately NOT wanted**, when the wish invites it.

Do not ask how it should be split into components: that is the run's to decide.

## 3. Word the goal, and show it

Write the statements as lines the reviewer can check, in the user's words where
they gave them: one behaviour per line, concrete -- what the user does, what the
system does in response, its numbers and limits. Say WHAT, never HOW: no
modules, classes or files.

One line belongs in every goal whose result a user starts: that it starts, and
that a test proves it by starting the real program the way the user does, with
nothing replaced. A green test suite over stand-ins once declared a game done
that would not open.

Show the user the lines -- "What it must do", "What must always be true", "Out
of scope" -- and change them until they say it is their goal.

## 4. Lay the floor

```sh
sge init . --id <a short id for the system> --container <the container's name> \
    --archetype <key> --purpose "<one or two sentences>" \
    --does "<a behaviour>" --does "<another>" \
    --always "<what must always hold>" --not-this "<what is out of scope>"
```

One `--does` per behaviour, one `--always` per line, as the user confirmed them.
This writes the root, the container with its code layout, `ARCHITECTURE.md` with
the invariants, the manuals (`AGENTS.md`, `ORCHESTRATOR.md`) and `GOAL.md`, and
records all of it as the accepted state. Run `sge gate .` -- it must pass.

## 5. Hand over

Tell the user what was written, show `GOAL.md` once more, and say that
`/sge:run` builds it. Do not start the run yourself unless they asked for it.
