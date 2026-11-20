---
name: check
argument-hint: "[reviewer=MODEL]"
description: Check whether a Spec Growth Engine project meets its GOAL.md as it stands -- the engine measures the floor (tests, gate), an independent reviewer checks the goal -- without changing anything. Use when the user asks whether the project is done, what is still missing, or wants a verdict without a run.
---

# Does it meet its goal, as it stands?

Nothing is built here and nothing is changed: the engine measures, a reviewer
judges, and you report. The engine is one command -- wherever this text says
`sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

1. Run `sge check .` in the project root. It runs the tests and the gate first.
   On a red floor it says what fails, and the reviewer is not asked.

2. On a green floor it stops with `ASK reviewer <path>`. Start the plugin's
   `sge:reviewer` subagent with exactly the sentence the command printed --
   `Read <path> and do what it says.` -- and nothing else: no word on what you
   think of the project. Then run `sge check .` again. If `$ARGUMENTS` names a
   model for it (`reviewer=opus`), start it with that model and run
   `sge roles . reviewer=opus` before step 1; otherwise start it without a model
   -- its definition decides -- and run `sge roles . --clear` before step 1.

3. Report what it printed, in plain words:

   ```text
   CHECK DONE        the tests and the gate pass, H' finds no gap, nothing waits
   CHECK GAPS        each `gap` line, with the place it names (`in ... line N`)
   CHECK ASKING      nothing is missing, but something waits for the user:
                     the `asks H` and `waits H` lines -- /sge:decide answers them
   CHECK RED         the `failing` lines: the floor comes first
   CHECK UNCHECKED   the reviewer gave no usable answer
   ```

Do not add a verdict of your own, and do not start fixing: a gap is closed by a
run (`/sge:run`), a question by the user (`/sge:decide`).
