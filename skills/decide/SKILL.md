---
name: decide
description: Put what a Spec Growth Engine project is waiting on in front of the user -- pending HARD contract changes, decision requests, requested waivers, what the reviewer decided in their place -- one at a time with its options, and record exactly their answer. Use when a run ends with something waiting, or when the user asks what waits for them or wants to answer a request.
argument-hint: "[an answer given up front, e.g. 'accept game.match'] [reviewer=MODEL]"
---

# What waits for the user, and their answer

Some decisions in a Spec Growth Engine project belong to the human architect, H
-- here: the user. A changed promise that others rely on, a decision above the
node that needs it, a deviation from a rule. Your job is to put each one in
front of the user so they can decide in one step, and then to record exactly
what they answered. **You never answer in their place** -- not when the answer
looks obvious, not when a run is waiting, not when the change was yours.

The engine is one command. Wherever this text says `sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

## 1. Read what waits

Run `sge pending .` in the project root and read all of it. If it says nothing
awaits a decision, say so and stop.

## 2. Have H' do the homework for a HARD change

A pending HARD change is easier to decide with a second opinion that is not
yours. If `pending` shows one without a brief (`H' brief: none yet`, or
`STALE`), run `sge prepare .`

It stops with `ASK reviewer <path>`: start the plugin's `sge:reviewer` subagent
with exactly the sentence the command printed (`Read <path> and do what it
says.` -- nothing else), then run `sge prepare .` again; repeat until it no
longer asks. If `$ARGUMENTS` names a model for it (`reviewer=opus`), pass that
model with each start and tell the engine first (`sge roles . reviewer=opus`);
otherwise start it without a model -- its definition decides -- and run
`sge roles . --clear`. Then read `sge pending .` once more: it now shows what H'
recommends. If you cannot start a subagent, go on without a brief and say so.

## 3. Show one item at a time

For each item, in the order `pending` lists them, tell the user in plain words:

- **what kind** it is, and **which node** asks;
- **what would change** -- for a HARD change the `+`/`-` lines of the contract,
  shortened only if they are long; for a decision request its proposal and
  reason; for a waiver the rule it deviates from, its reason and proposed expiry;
- **who is affected** -- the consumers `pending` names, and whether it says
  `migrated: yes`;
- **what H' recommends**, with its confidence and its risks, where there is a
  brief. Do not add a recommendation of your own: in a run you are the author
  of the change.

Then ask, with the question tool if this session has one, with these options:

```text
HARD change                 Accept  |  Reject (a reason is needed)  |  Later
accepted by H' (delegated)  Confirm |  Overrule (a reason is needed) |  Later
decision -> ARCHITECTURE.md Accept (recorded as an ADR)  |  Reject  |  Later
decision -> a node          I have changed it  |  Reject  |  Later
                            -- a proposal in prose is never merged into a
                            contract automatically. If the user tells you to
                            make the change, do it as they say (`sge revise`,
                            through the planner), then record `resolved`.
waiver                      Grant (until when?)  |  Reject  |  Later
```

If this session has no way to ask (it is not interactive), print the items with
their options and stop. The user answers in their next message.

If `$ARGUMENTS` holds an answer given up front, it is the user's answer for the
item it names -- show that item in two lines and record the answer. If it does
not name an item unambiguously, ask.

## 4. Record the answer -- the exact commands

```text
HARD, accept / confirm     sge accept . NODE
HARD, reject / overrule    sge reject . NODE --reason "the user's reason, their words"
decision, accept           sge answer . decision NODE accept --index N
decision, changed          sge answer . decision NODE resolved --index N
decision, reject           sge answer . decision NODE reject --index N
waiver, grant              sge answer . waiver NODE grant --expires YYYY-MM-DD
waiver, reject             sge answer . waiver NODE reject
```

`NODE` and `N` are the ones `pending` printed. The answer is recorded under the
login name; add `--by "NAME"` only when the user says who decides. "Later" is an
answer: record nothing and go to the next item. Silence is not an answer.

If a command refuses -- the node changed since it was shown, the request is no
longer there -- do not retry it blindly: run `sge pending .` again and show the
user what is there now.

## 5. Afterwards

Run `sge pending .` once more and say what is still open, and nothing more: do
not close with a `DONE` line. If the user rejected something, the gate now
blocks until the work is taken back -- say so; the next `/sge:run` starts with
exactly that.
