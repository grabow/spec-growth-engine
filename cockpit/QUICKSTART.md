# Quick start: from a wish to a program, in your agent harness

> Part of the [Spec Growth Engine](../README.md). The skills and the cockpit step
> by step: [MANUAL.md](MANUAL.md).

You say what you want. The harness's agent grows a graph of specifications
toward it -- a planner writes each spec, a coder each node's code, both as
fresh subagents -- and after every round the engine's gate and an independent
reviewer say what is missing. You are asked what only you may decide.

It needs [uv](https://docs.astral.sh/uv/) and Claude Code.

**1. Install the plugin, and start the harness** in an empty directory:

```sh
claude plugin install sge --marketplace grabow/spec-growth-engine
mkdir ~/pong && cd ~/pong
claude
```

(Code that is already there is not laid from a wish: start `claude` in its
directory and say `/sge:adopt` -- [MANUAL.md](MANUAL.md), Step 10. Then
`/sge:extend` says what it should do next, and step 3 below builds it.)

**2. Say what you want built.**

```text
/sge:goal Pong on the desktop: one player with the mouse against a bot, first to 5 wins.
```

The agent asks what the wish leaves open -- the stack, what the player sees
while the game runs, what happens after a win -- words the goal as lines a
reviewer can check, and shows them to you. When you agree it lays the floor:
the root, a container `game` with its build manifest, `ARCHITECTURE.md` with
the invariants, the manuals (`AGENTS.md`, `ORCHESTRATOR.md`) and `GOAL.md`:

```markdown
## What it must do

- A Pong game on the desktop: one player steers with the mouse against a simple
  bot. First to 5 points wins.
- The score of both sides is shown while the game runs.
- ...

## What must always be true

- The game starts with `uv run pong` from the build root and opens its window. A
  test proves it by starting the real program that way -- with the real toolkit,
  nothing replaced -- and confirming its window appears.
```

(`GOAL.md` also gets the method's standard *Done means*.) The last line is not
decoration: a green test suite over stand-ins once declared a game done that
would not open.

**3. Let it run.**

```text
/sge:run
```

You see the rounds go by: the agent says what a node is for (`draft`,
`revise`), a `planner` subagent writes the spec, the gate checks it, a `coder`
subagent implements it (`code`), the tests run. When the agent thinks the work
is done it asks the engine (`round`): the tests are recorded, the gate runs, and
a `reviewer` subagent -- which has seen neither the work nor what the agent
says about it -- checks `GOAL.md` statement by statement. Then the engine, not
the agent, says how it ended -- for example:

```text
ROUND 1/5   claim=DONE  floor=green  gaps=1  -> resume: H' found 1 gap(s)
gap       The score of both sides is shown -- no test exercises it
NEXT -- the run is not over: ...
```

or

```text
RUN DONE after 2 round(s): the floor is green, H' found no gap, and nothing waits for H
```

**4. Decide what is yours.** A run that changed a promise another node relies
on, or needs a decision above its nodes, does not decide it: it ends with that
waiting, and `/sge:decide` puts it in front of you -- what would change, who is
affected, what the reviewer recommends -- with Accept, Reject or Later.

**5. Play** -- from the project directory:

```sh
cd game && uv run pong
```

![Pong](docs/quickstart/07-pong.png)

(The picture is from an earlier run of the same wish; yours will look like what
your goal says.)

**6. Grow it.** `/sge:extend` has the planner propose what the program could
do next; you pick, the lines are appended to `GOAL.md`, and the next
`/sge:run` builds the difference -- measured against the whole goal, the old
statements included.

To look at what was built: `/sge:show` opens the cockpit on the project -- the
node graph, every spec, what waits for you.

![The node graph](docs/manual/11-node-graph.png)

A run is a real model run: another one grows a different graph, takes more or
fewer rounds, and may end asking instead of done.
