# sge — the Spec Growth Engine in your agent harness

The harness side of the method, for Claude Code: `skills/`, `agents/`, `bin/`
and `.claude-plugin/` at the root of this repository. The engine (`cockpit/`)
checks, records and holds the rule; the plugin is how an agent and its
subagents play the roles.

```text
/sge:goal [wish]             a wish -> the questions it leaves open -> the
                             project's floor and GOAL.md
/sge:adopt [--exclude GLOB]  code that is already there -> a node per source
                             directory, today's tests as the baseline, the
                             project's own test command and the test base, the
                             manuals and an empty GOAL.md
/sge:run [N] [unsupervised] [ROLE=MODEL ...]
                             work GOAL.md off in at most N rounds (default 5):
                             you are the intent author, a planner and a coder
                             are fresh subagents, the engine and a reviewer
                             check every round
/sge:decide [answer]         what waits for you -- HARD changes, decision
                             requests, waivers -- one at a time; records your
                             answer
/sge:extend [wish]           a met goal: the planner proposes, you pick,
                             GOAL.md grows
/sge:check                   does it meet GOAL.md, as it stands? nothing changed
/sge:show                    open the cockpit on the project
/sge:delegate [on|off]       the delegation: may the reviewer accept a narrow
                             kind of HARD change in your place? Only you can
                             run it; the agent cannot
```

## Who is who

| role | what it does | here |
|---|---|---|
| H, the human architect | the goal; what is above a node; every HARD change | you, in the chat |
| I, the intent author | what each node is for, how the graph grows; no spec, no code | the harness's agent (`skills/run`) |
| P, the planner | one intent -> the fields of one SPEC.md | `agents/planner.md`, started fresh per spec |
| C, the coder | the SPEC.md of every node a step changes -> code and tests | `agents/coder.md`, started fresh per step |
| H′, the reviewer | the goal check; the brief for a HARD change; answers in H's place (unsupervised) | `agents/reviewer.md`, started fresh per question |
| E, the engine | the gate, the evidence, the change set, the rule of a round | `bin/sge` -> `../cockpit/cli.py` |

## How a role is reached

The engine calls no model. A command that needs a role writes a brief and stops:

```text
$ sge draft . game.rules --parent game --intent "..."
ASK planner /path/to/project/.sge/briefs/planner-3f2a....md
  Have a FRESH planner agent answer it -- its whole prompt is:
      Read /path/to/project/.sge/briefs/planner-3f2a....md and do what it says.
  It writes its answer to /path/to/project/.sge/briefs/planner-3f2a....answer.json
  THEN run the same command again:  draft . game.rules --parent game --intent ...
```

The agent starts the `sge:planner` subagent with exactly that sentence -- and
nothing else: the brief is complete, and a role primed by the intent author is
not independent of it -- then runs the same command again. It finds the answer
and goes on. `code` asks the coder the same way; `round`, `check`, `prepare`
and `decide` ask the reviewer.

What the engine guarantees: a brief holds what the role needs and nothing of
the conversation; an answer is only ever applied to the state it was given for;
what a planner may not decide is not in the form it fills in. What it cannot
guarantee: that the agent adds nothing to the prompt, or that it asks how a
round ended at all. Those are the skill's instructions, and the harness's
transcript is where a breach would show.

## Install

It needs [uv](https://docs.astral.sh/uv/) and Claude Code.

```sh
claude plugin install sge --marketplace grabow/spec-growth-engine
```

On a Claude Code older than 2.1.275, in two steps:

```sh
claude plugin marketplace add grabow/spec-growth-engine
claude plugin install sge@spec-growth-engine
```

The plugin is the whole repository, so the installed copy carries the engine:
`bin/sge` runs `cockpit/cli.py` next to it (or the engine `SGE_ENGINE` points
to), in an environment `uv` builds there on first use. From a checkout, without
installing: `claude --plugin-dir /path/to/spec-growth-engine`.

Then `/sge:goal` in an empty directory, or `/sge:run` in a project that has its
floor. Nothing is configured: no `.env`, no key, no endpoint. Which model plays
a role is the harness's setting: the planner and the coder run on the model the
harness was started with.

**You can name the model per role**, for the three subagents:

```text
/sge:run reviewer=opus
/sge:run 3 unsupervised planner=fable coder=sonnet reviewer=opus
/sge:check reviewer=opus        /sge:decide reviewer=opus        /sge:extend planner=opus
```

The agent then starts that subagent with that model, every time, and tells the
engine (`sge roles`), so the audit log reads `reviewer subagent (asked for:
opus)`. That is what was ASKED for: the engine cannot see what a harness gave,
and passing the model is the skill's instruction -- the harness's transcript
shows whether it was done. The intent author's own model is the session's
(`claude --model ...`, `/model`); no skill can change it.

**The reviewer asks for another model.** `agents/reviewer.md` says `model:
opus`, so that H' is not the model whose work it judges -- when the harness runs
on anything else. A definition can only name a model, not "another one than the
author's": start the harness on Opus and author and reviewer are the same model
again, separated by context alone. Then change that line. Models of one vendor
are also kin: this is more independence than one model twice, and less than a
reviewer from elsewhere.

## What is not here

- a hook that asks how a round ended when the agent stops -- the loop is the
  skill's instruction, not the harness's rule;
- a reviewer that is GUARANTEED to be another model than the author: the
  definition names one (see above), it cannot compare;
- any harness but Claude Code. The engine's side -- `ASK`, exit code 3, the same
  command again -- is harness-neutral, and the manuals it renders into a project
  describe it that way.
