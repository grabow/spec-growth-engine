# Autonomy — two switches: the delegation, the run

> Part of the **Spec Growth Engine** method. This document defines **how much of
> the human's judgement may be delegated to an LLM deputy (H′)**, switch by
> switch, and what had to exist before each could be switched on.
> Canonical roles: [SPEC-GROWTH-ENGINE.md §3.1](SPEC-GROWTH-ENGINE.md) ·
> gate levels: [§3.9](SPEC-GROWTH-ENGINE.md) · who may change what:
> [GOVERNANCE.md](GOVERNANCE.md).

## 0. Why this exists

The gates (HARD / SOFT / AUTO / NONE) say *how consequential* a change is.
They do not say *who* is allowed to clear them. In a one-person project with an
agent doing most of the typing, "the human decides everything" is a bottleneck;
"the agent decides everything" is how architectures rot silently.

Autonomy is set between those two with two switches, because two different
things can be delegated. Each is explicit, and neither moves on its own.

```text
gate level  = how much is at stake in this change        (property of the change)
autonomy    = how much of the deciding is delegated      (two switches, §2)
```

## 1. The invariant — true whatever the switches say

```text
The DETERMINISTIC FLOOR always runs and always BLOCKS.

  validate   structure, ownership, spine conformance
  drift      specs vs. real code (orphans, undeclared deps, missing globs)
  lifecycle  status vs. recorded test evidence (no fake completion)

H′ judges only what E CANNOT check: whether the goal is met, intent fidelity,
whether a breaking change is worth what it breaks. H′ NEVER overrides E.
Turning a switch up delegates judgement, it never lowers the floor.

Every H′ decision — cleared or escalated — is appended to .sge/autonomy.jsonl.
```

This is what makes the switches safe to turn: a wrong H′ decision can waste a
round, but it cannot merge a drifting or falsely-`verified` graph.

**No role is the engine's to call.** The engine holds no key and reaches no
model. The roles that need one -- the planner P, the coder C, the reviewer H′ --
are agents of the HARNESS the intent author runs in, each started fresh for one
piece of work, with a brief the engine wrote and nothing else (§3, "How a role
is reached"). What makes H′ independent is that it has seen neither the work nor
what its author says about it; which model a harness gives it is the harness's
business, and the audit log says only what the engine can know: the role.

## 2. The two switches

```text
THE DELEGATION -- who accepts a PENDING HARD change on disk (on | off)
  off              H does, every one.                                  (default)
  on               H′ may accept the HARD changes H delegated: a breaking change
                   to a consumed component contract, once E finds it migrated.
                   Zones, containers, ARCHITECTURE stay with H.

THE RUN -- how a project is operated (on | unsupervised; an operating mode)
  on               the intent author I is an agent: it derives node intents
                   from H's goal and has P and C do the rest. H sets the goal,
                   the zones and the delegation. What is above a node waits for
                   H: the run ends `asking`, H answers, a new run builds on it.
  unsupervised     as on, and nobody waits: between rounds H′ answers the
                   decision requests in H's place and decides what the
                   delegation lets it. H reviews every answer afterwards.
                   Needs the delegation on.
```

Reading it as a sentence: with the **delegation on** you draw the boundaries
and H′ decides the migrations inside them; with a **run** you say where you
want to go; with a run **unsupervised** you say where, and look afterwards at
what was decided on the way.

The delegation is a yes/no to one question: may H′ accept a pending HARD change
itself? A run is not a level at all: it is how a project is operated, with the
delegation wherever H left it.

**There was a third switch, the draft gate (D0..D2):** who clears a spec
*drafted in the cockpit* before it is saved -- H alone, H with H′'s review, or
H′ for a SOFT draft. It went with drafting in the cockpit. Specs are drafted by
P at the intent author's request, and what P writes is on disk and measured
like every other change: the gate clears SOFT and below, HARD waits for H
(§4, "the accepted state"). That is D2's line, drawn by E instead of H′ -- and
there is no draft left for a slider to stand in front of. H still writes a spec
by hand when H wants to: Save in the cockpit asks before a HARD change is
written, and calls no model.

## 3. Switch by switch

### How a role is reached — a brief, not an endpoint — *built* (`agent/brief.py`)

```text
A command that needs P, C or H' does not call it. It writes a BRIEF --
everything the role needs, and where its answer goes -- to
<root>/.sge/briefs/, and stops:

  ASK <role> <path of the brief>                       (exit code 3)

The intent author starts a FRESH agent of that role, whose whole prompt is
"Read <path> and do what it says.", and when it has answered runs the SAME
command again. It finds the answer and goes on.

P and H' answer a FORM (the fields of a spec; a verdict), as JSON, into the
        file the brief names. What they may not decide is not in the form, and
        what they write is cleaned by the engine before it reaches a file.
C       works in the project, inside the node's own files, and writes a report.

An answer belongs to the question it was given for: it is found by a key made
of the role, the question and the whole prompt. If the project changed in
between, the question is another one, and the role is asked again -- an answer
is never applied to a state it was not given for.
```

Two consequences. Every function that asks a role is an ordinary function --
it returns the answer or raises `Ask` -- so what happens to an answer is the
same whoever gave it, and testable without a model. And the separation of the
roles is no longer a matter of which endpoint is configured: it is a fresh
context per piece of work, which the intent author cannot fill with its own
view except by breaking the one rule its manual gives it -- add nothing to the
prompt.

### The delegation — H′ accepts delegated HARD changes (on | off) — *built*

```text
H′ may        accept a PENDING HARD change (engine/accepted.py) when ALL hold:
  scope       it is a breaking change to a COMPONENT's contract, HARD only
              because accepted nodes in the graph consume it
              (engine.autonomy.delegable_scope). Never: a protected zone (5b), a
              container or the root, ARCHITECTURE.md, a new node, a deletion,
              an id/kind/parent change, a waiver grant -- those stay H's.
  migrated    E finds the node and every accepted consumer tested AFTER the
              change -- green, with tests attributed to each, and no consumer
              still naming an operation the node no longer provides at all
              (engine.migration.check). A reworded entry that keeps its name --
              a new signature -- is not removed: consumers keep calling it, and
              their tests after the change show whether they call it right.
              This is GOVERNANCE §7's "one transaction over D + its consumers",
              checked.
  brief       H′'s fresh brief recommends accept, at confidence >=
              AUTO_ACCEPT_CONF (a guard, not a measurement).
H keeps       the zones and the switch itself; and every acceptance by H′ waits
              for H's review: confirm (accept) or OVERRULE (reject, with a
              reason) -- the node's accepted spec returns to what it was and the
              gate blocks until the node is restored (engine.accepted.overrule).
Where         `cli.py decide ROOT` -- an explicit step, never the gate, which
              stays offline and deterministic. The agent may run it; it cannot
              steer it: scope and migration are E's, and the brief is H''s --
              a fresh agent that sees the earlier brief on the node (so a
              cosmetic edit does not buy a fresh opinion blind).
Set by        H only: `cli.py delegate ROOT on` (<root>/.sge/autonomy.json),
              or the switch in the cockpit. Default off.
```

**Why no statistics.** The delegation could be framed as a grant earned by a measured track
record: how often H′ matched H. That was built once and removed. With the
numbers such a record would realistically hold, it proves little (0 errors in
30 cases bounds the error rate only below ~10%), it measures whether H′ predicts
H rather than whether it is right, and it rewards an H who accepts everything.
It is instead a DELEGATION: H decides to delegate, and the delegation is bounded
by structure -- zones H declares, a migration E checks, a recommendation H′
must make, and an overrule H can always issue. The log is there to be READ.

**The limit that remains.** Green consumer tests prove only what those tests
exercise: an invariant tightened where no consumer test looks passes "migrated".
That is why migration is a precondition for H′'s judgement and never a
substitute for it, and why the zones exist.

### The run (on | unsupervised) — *built as an operating mode*

```text
Earlier draft   "H′ derives the intent itself from a stated goal". Built otherwise:
                not the judge, but a role of its own -- I, the intent author
                (GOVERNANCE §1). A judge that writes the intent it judges is no
                judge.
I (an agent)    turns H's goal (GOAL.md) into a decomposition and a node-level
                intent per node -- and writes NO spec and NO code: it asks P
                (`cli.py draft | revise`) and C (`cli.py code`). It is the agent
                of a harness; its manual is ORCHESTRATOR.md.
P, C, H'        fresh agents of the same harness, one per piece of work, each
                reached through a brief (above).
E               the engine: `cli.py`. It measures, and it holds the rule.
H sets          the goal, the start state, the zones and the delegation -- and
                keeps everything above node level: root, containers,
                ARCHITECTURE.md.
Started by      the harness: the plugin's /sge:run, in any project directory.
                The engine does not start a run and does not drive one.
In rounds       the intent author works, then ASKS how the round ended:
                `cli.py round ROOT --n N` (cockpit/rounds.py). The rule that
                answers is engine/iteration.py (below).
```

**Rounds.** An agent stops when it believes it is done -- after a slice, after
a failure it gave up on, or because it is. "Work until the task is done" alone
made a run that stopped after one slice look like a finished one. So a run goes
in rounds, and after each one the intent author asks, and the engine checks:

```text
E     records the tests and runs the gate: the FLOOR. Measured once per state
      of the project's files (rounds.measure): asking twice about the same
      state does not run the tests twice, and gets the same answer.
H'    on a green floor only: checks GOAL.md -- every statement of what the
      system must do, what must always be true and what done means, however
      the task words them (SPEC-GROWTH-ENGINE.md 3.12) -- against what E
      computed: every node's spec, the tests, the pending HARD changes
      (agent/reviewer.check_goal). It names GAPS, one line each, WHAT is
      missing and never how to close it -- and, apart from them, what is
      WAITING: unmet only because it rests on a decision only H may make (an
      open request, a HARD change outside the delegation). A gap goes back to
      I; what waits does not, because I cannot close it. It does not see what
      I said about its own work, and it is asked about the gaps it named last
      round before it looks for new ones.
E     decides, deterministically (engine/iteration.py):

  the floor is red                   resume             with E's failures; H' is not asked
  floor green, H' names gaps         resume             with the gaps
  floor green, no gap, something     stop    asking     H answers; then a new run
    waits for H
  floor green, H' names no gap       stop    done
  floor green, no usable answer      stop    unchecked
    from H'
  a resume past the round limit      stop    limit      the open gaps are H's to read

  I said BLOCKED: <why>              measured all the same. Green, no gap, and
  (`round --blocked`)                something waits for H: `asking` -- waiting
                                     for H is not being blocked (run 12). Any
                                     other case: `blocked`, and H reads why.
```

`round` prints the round and then one of two things: `NEXT` -- what is missing,
which is the next round's work -- or `RUN <OUTCOME>`. The intent author's claim
(`DONE`, or `--blocked`) is never the verdict. In the goal check H' can keep a
run going, or let it end on a green floor -- it accepts nothing there, and every
run ends with H's review. (Unsupervised, H' also decides in H's place, between
rounds -- below.) A gap I thinks wrong is not argued round after round: I says
why with `--blocked`, and H decides. `MAX_ROUNDS` caps the cost; one round is a
run without rounds.

What the engine no longer does: it does not start the intent author, resume its
session, or notice a round in which it only talked. The harness holds the
session, and the limit is that the rule is only applied when I asks -- an
intent author that stops without asking ends nothing, and its work is simply not
judged. The harness's own instructions (the plugin's `run` skill) are what make
it ask.

**The goal check, without a run.** The two instances that end every round --
E's floor, then H′ against GOAL.md -- are H's to call on their own, with no
round and nothing changed (rounds.check; `cli.py check ROOT`, the plugin's
/sge:check): after H worked through the requests, or changed something by hand.
Nothing is written but what the tests and the gate always record. Its verdict:

```text
  red        the tests or the gate fail -- H' is not asked about a red floor
  gaps       green, and H' names what GOAL.md asks for and the graph lacks --
             each with where it sits: a few words quoted from the spec or
             GOAL.md that shows it, found to the line (engine/search.locate)
  asking     green, no gap, and something waits for H -- ANY of it: a pending
             HARD change or a waiver too, not only the decision requests a run
             stops on, because `done` here is to mean nothing waits for you
  done       green, no gap, nothing waits
  unchecked  green, and H' gave no usable answer
```

**Asked after, not before.** A run is unattended by definition, so it cannot
ask at the moment a question comes up, and it goes on credit instead: a HARD
change stays pending against the accepted state (§4) and keeps its nodes from
`verified`; a decision request is recorded, and the work rests on its proposal
(SPEC-GROWTH-ENGINE.md 3.10a). H decides at the end:

```text
                   asked before the code            asked after it (a run)
                   -------------------------------  ---------------------------------
H approves         H waited; the run stood still    nothing lost
H rejects          no code was built in vain        the work built on it is taken
                                                    back -- the gate holds it until
                                                    then, the change set shows what
H has to be        there, during the run            there at the end
```

Considered, and not built: a run that asks EARLY -- C refusing to implement a
node whose spec rests on an open request or an unaccepted HARD change, so that
the run ends `asking` before the code. It would make H the clock of the run.
And the expensive case does not need it -- a decision that would invalidate much
work is one H can see coming, and what H wants decided before any code, H
decides before the run: in GOAL.md (what must always be true, what is out of
scope) or as an invariant or ADR in ARCHITECTURE.md. What is still open when the
run starts is what nobody foresaw, and asking about it afterwards costs, at
worst, the work built on one proposal. Unsupervised is the third way: H′ answers
between rounds, H reviews afterwards (below).

A run breaks the rule that *agents author no intent*, for node-level intent
only; GOVERNANCE §6 states the exception and its bounds. It is an operating mode,
not a value anyone sets in `.sge/autonomy.json`.

**Unsupervised.** A supervised run stops at the first thing only H may decide
that nothing else can go on without -- and in practice that is early: runs 09,
11 and 12 ended with 2, 9 and 6 questions for H. Unsupervised
(`round --unsupervised`), H′ stands in for H between rounds
(engine/unsupervised.py):

```text
when the intent author asks how a round ended, before the goal is checked:
  requests    H′ answers each open decision request -- accepts or rejects it AS
              WORDED, never rewords it (agent/reviewer.answer_request) -- and
              the answer is recorded as an ADR naming H′, the request removed
              (engine.inbox.decide_in_hs_place). Unsure (confidence below
              AUTO_ACCEPT_CONF): the request stays open for H.
  delegated   H′ decides the pending HARD changes inside the delegation, as
              `cli.py decide` would.
then E:
  an answer the work must follow     resume   a rejection, an acceptance for a
  (engine.unsupervised.rework)                node -- or any answer, when I said
                                              BLOCKED: it waited for exactly that
  otherwise                          the rule above, with what H′ left open
                                     counted as waiting
```

Every answer stays H's to review, and nothing new was built to make it so: the
ADR is a change to ARCHITECTURE.md, which is HARD and outside the delegation, so
it waits in H's pending list until H accepts it -- or rejects it, and the gate
blocks until the work is taken back. An accepted request for a node is not
merged into that node: it is prose. The ADR authorises the change, and I makes
it through P -- which is what lets an unsupervised run change a file H gave it,
and only that change.

The run's closing lines list everything H′ decided in H's place, for H to
review: what the stand-in decided between rounds, and what H′ decided inside a
round because I asked for it -- `cli.py decide` under the delegation, in a
supervised run too. Both are read from the audit log, from where the run began
(`round --start`).

This is the second exception to *agents author no intent* (GOVERNANCE §6), and
the only one above a node: H′ chooses among answers it did not write. It is why
unsupervised is a setting of its own, chosen per run, and why it needs the
delegation on -- otherwise every HARD change piles up for H, and the run stands
in for H everywhere except where it matters most. What stays H's even here:
GOAL.md, the zones H declared, and every answer, afterwards.

**Limits.** Nothing but the manual keeps I from writing a spec or a file
itself, from answering a brief in a role's place, or from priming a role with
more than the one sentence: it runs in a harness with a shell. The harness's
transcript records every command and every agent it started, which is where a
breach would show. The roles are separated by context, not by model: a harness
that gives P, C and H' the model I runs on gives them its blind spots too.
And the agent's node intents are the one thing no gate checks -- H reads them
in the specs P wrote from them. The goal check is the reviewer's judgement, not
a proof: it reads the specs and the tests, not the behaviour, so a gap it misses
is found by H or not at all -- and a gap it invents costs a round, or ends the
run as BLOCKED.

## 4. What is implemented today

Every claim below names the code that backs it, and `tests/test_docs_claims.py`
fails if a named symbol does not exist or a quoted constant disagrees. This
section is therefore checkable, not merely written down (see 8).

```text
claim                                       backed by
------------------------------------------- ---------------------------------
a role is asked through a brief             agent.brief._call_tool
work is asked for once (C's report)         agent.brief.ask_text
the command stops with ASK, and is replayed cli.main
which gate a SPEC.md change falls under     engine.changeset.classify
who the change reaches (5a)                 engine.changeset.impact
HARD change on manual Save -> confirm       app.Cockpit.save_spec
changes vs. the accepted state              engine.accepted.changes
E accepts <= SOFT on a passing gate         engine.accepted.clear
the gate, one place: validate+drift, then E engine.gate.run
H accepts a HARD change                     engine.accepted.accept
a pending HARD change holds `verified`      engine.accepted.issues
H rejects: the gate blocks, with the reason engine.accepted.reject
H answers a waiver or a decision request    cli.cmd_answer
5c: H' briefs a pending HARD change         agent.reviewer.brief_hard_change
5c: the brief, bound to the change          engine.assist.prepare
5c: H decides; the log records the brief    engine.assist.decide
delegation: the scope H delegates          engine.autonomy.delegable_scope
delegation: the rule                        engine.autonomy.delegated_decide
delegation: migrated, E's precondition      engine.migration.check
delegation: the step, `cli.py decide`       engine.assist.delegated
delegation: read, old form included         engine.autonomy.delegated
delegation: switched by H                   engine.autonomy.set_delegation
delegation: H switches it in the cockpit    app.Cockpit._on_delegation
delegation: H overrules an acceptance by H' engine.accepted.overrule
test evidence, `cli.py test`                cli.cmd_test
run: P drafts a node for I                  cli.cmd_draft
run: P revises a spec for I                 cli.cmd_revise
run: C implements a node for I              cli.cmd_code
run: what it needs before it can start      rounds.blockers
run: where H's review of it begins          rounds.start
run: the floor, measured once per state     rounds.measure
run: how a round ended                      rounds.round_check
run: H' checks the goal against GOAL.md     agent.reviewer.check_goal
run: the rule -- stop, or resume            engine.iteration.decide
run: what waits for H, apart from the gaps  engine.iteration.waiting
run: H's homework when it is over           rounds.after
goal check without a run: E, then H'        rounds.check
unsupervised: H' answers a request          agent.reviewer.answer_request
unsupervised: every open request answered   engine.unsupervised.answer
unsupervised: recorded as an ADR H reviews  engine.inbox.decide_in_hs_place
unsupervised: which answers send I back     engine.unsupervised.rework
unsupervised: H's place, between rounds     engine.unsupervised.stand_in
declared protected zone (5b)                engine.changeset._protected_above
what a met goal could become next           extend.suggest
audit log                                   engine.lifecycle.log_autonomy
```

```text
constants (quoted here, checked against the code)
engine.autonomy.AUTO_ACCEPT_CONF = 0.6
engine.iteration.MAX_ROUNDS = 5
```

So: **the delegation is a switch per project, for pending HARD changes; a run is
an operating mode (the harness starts it: /sge:run), on or unsupervised, not a
level anyone sets. There is no third switch: a draft is written by P and
measured by the gate.**

### The honest size of it

```text
The switches are read at few places, and their entire effect is:

  the delegation        when on, `cli.py decide` -- or the same step between the
  (on | off)            rounds of an unsupervised run -- may accept a pending
                        HARD change inside delegable_scope that E found
                        migrated and H' recommends.
  the run               an agent authors node intent, in rounds; unsupervised,
  (on | unsupervised)   H' also answers its decision requests between rounds,
                        each as an ADR H reviews.

Everything else -- validate, drift, lifecycle, the change set, the accepted
state, the capability registry, the duplicate report, test evidence, the index,
the commit hook -- ignores both and behaves identically whatever they say.
```

### The accepted state

```text
An agent has P write SPEC.md files and runs the gate. There is no Save to ask
at: the gate applies the gate levels as GOVERNANCE §3 defines them -- SOFT is
auto-approved when the policy checks pass, HARD waits.

Measured against     .sge/accepted.json -- each node's spec as last accepted,
                     and ARCHITECTURE.md (glossary §3.9b)
E                    on a PASSING gate, accepts every change at SOFT or below --
                     `cli.py gate`, the git hook, the cockpit's Validate > Gate
                     (its report shows each change it cleared, with its diff),
                     and inside a goal check and every round of a run
H                    accepts HARD: `cli.py accept ROOT ID` (the plugin's
                     /sge:decide), the cockpit's Requests window, or Save in the
                     cockpit (which measures against the same state, so a HARD
                     change an agent left pending is part of what H is asked
                     about)
H' (delegation on)   accepts HARD inside delegable_scope: `cli.py decide ROOT` (§3)
pending HARD         blocks nothing -- the agent keeps working -- but the node and
                     the consumers of a broken contract cannot be `verified`, and
                     progress does not count them. `cli.py pending` lists them.
evidence             `cli.py test ROOT` records it, stamped with the run's START
                     -- what "migrated" is checked against
untracked            no file, no tracking: exactly the behaviour before it.
```

### Not wired to any switch

```text
duplicate consolidation   capability.duplicates is a REPORT (cockpit
                          "Registry > Duplicates", cli.py duplicates). It tells
                          a human to consolidate; H' never clears it, whatever
                          the switches say. An earlier version of this document
                          claimed an auto-clear for it. There never was one.
```

The delegation lives in `<root>/.sge/autonomy.json` as `{"delegation": true |
false, "by", "at"}`.

## 5. What the delegation needed before it could be built

Three things were missing, in dependency order. All three are built, and so is
the delegation on top of them (§3).

### 5a. Change-set and consumer impact — *built* (`engine/changeset.py`)

```text
Problem   "breaking contract change" is a HARD gate, but nothing computed WHO
          breaks -- nor even WHETHER a change was HARD. An approved draft that
          removed an operation its consumer calls, and one that created a new
          container, were saved without anyone being asked: nothing but a
          keyword scan stood between a draft and the disk.
Built     classify: the gate a proposed SPEC.md falls under, with every reason.
            new container / root, id / kind / parent, root contract,
            waiver grant                                           -> HARD
            breaking contract change (provides removed or reworded,
            any other promise changed)   -> HARD if a node uses it -- by
                                            depends_on, or an ancestor whose
                                            code imports it -- or the node is a
                                            container/system; else SOFT (nobody
                                            can break yet)
            provides only added, criteria, code globs, new component -> SOFT
            depends_on, status                                     -> AUTO
            design, prose, a waiver request                        -> NONE
          impact: the consumers -- the nodes that depend_on it, and the
            ancestors whose code imports its code (changeset.ancestor_users:
            a parent uses its sub-component along the ownership line, where no
            depends_on may name it) -- which of them MENTION a removed
            operation (spec + owned code), and which evidence was recorded
            against the old contract.
          next: what to re-code, in order -- the node, then whoever uses it,
            what a node uses first (changeset.affected) -- then the whole
            build. `cli.py code ROOT ID --affected` names that order; they
            are coded as one slice (one `code` call, one coder), then
            `test` and `gate`.
          diff: what changed, entry by entry (- before, + after), for every
            contract key and the SOFT and AUTO fields, each part under its
            own gate, HARD first -- the change takes the highest. Design and
            prose, which gate nothing, stay out.
Wired     `draft` and `revise` print the report of what P wrote; the gate
          clears SOFT and leaves HARD pending; Save in the cockpit asks H to
          confirm a HARD one with the report in front of it. Same report
          whatever the switches say.
Limits    - "breaking" is read off TEXT and fails safe: an invariant cannot be
            told apart as tightened or widened, so any change to one breaks --
            which is why the report shows the entries: H reads which.
          - "which expectations the diff violates" is approximated by a name
            search. A consumer is listed whenever it DECLARES the dependency; a
            mention is extra evidence, no mention is not proof of safety.
          - held, not blocked: a HARD change stays pending against
            the accepted state (§4) and keeps its nodes from `verified`; it is
            never refused. Stale evidence is named but not invalidated, and
            GOVERNANCE §7's "BLOCK until migrated" is not built.
```

### 5b. Protected zones, declared instead of guessed — *built* (`engine/changeset.py`)

```text
Problem   high-stakes detection was a keyword scan over the intent and the draft
          ("secret", "auth", "token", ...), matched on word boundaries
          (engine.autonomy.ZONE_PATTERNS). It failed in BOTH directions:
          - FALSE ALARM: "a spec authoring tool", "authentic", "tokenize" and
            "schematic" all escalated, each one silently.
          - MISS: a crypto or persistence component using none of these words.
          The deterministic gate had the same blind spot from the other side: a
          breaking contract change to a component that nothing in the graph
          depends on read SOFT, even when its real consumers sit OUTSIDE the
          graph. Run 03 hit it -- svc.cli's promise changed, no in-graph consumer
          existed, E accepted it, and H never saw it.
Built     `protected: true` in a SPEC.md marks a node -- and, because the walk
          goes up `parent`, its whole SUBTREE -- as H's to clear: a boundary
          whose consumers may sit outside the graph (a CLI, an API, a file
          format), or a high-stakes node (auth, persistence, payment).
          engine.changeset derives `change['protected']` from the spec and the
          BEFORE graph (a marking removed in the same edit still counts, fail
          safe), and two consumers read it:
            - a BREAKING contract change to a protected node is HARD, exactly
              like a container's (engine.changeset._contract_diff); deleting one
              is HARD too. So E no longer auto-accepts it.
            - it is outside the delegation (engine.autonomy.delegable_scope):
              H' may not accept it, whatever its brief says.
          Declaring protection is SOFT; REMOVING it is HARD -- a guard only ever
          tightens on its own.
Where     `changeset.classify` is the one place, so the gate, Save and the
          briefs all see the same gate.
Limits    - this is a DECLARATION, not a detector: an undeclared outward
            component is still read SOFT. The change set no longer stays SILENT
            about it -- it says "nothing depends on it and it is not declared
            protected: if its consumers sit outside the graph, add
            `protected: true`" -- and acting on that is H's. The keyword scan's
            false alarms are gone; so is its accidental coverage.
          - `protected` states the CONSEQUENCE (a BREAKING change here is H's,
            in this node and everything below it -- additions, a status and
            prose clear as usual; the zone raises the gate, it does not freeze
            the node), not the
            reason. Why the node is protected -- outward surface, high stakes,
            or both -- belongs in its prose.
```

### 5c. Assisted-HARD as the intermediate step — *built* (`engine/assist.py`)

```text
Idea      before H′ CLEARS a HARD gate, let it PREPARE one: the change set, the
          affected consumers, the risks, the alternatives, the recommendation —
          and a single Approve / Reject for the human.
Value     the human keeps the decision and loses the homework. With the
          delegation on, the brief is also what H' acts on, inside the scope H
          delegated (§3).
Built     prepare   H' (agent.reviewer.brief_hard_change, injected) gets the
                    engine's facts -- change set, consumers, mentions, stale
                    evidence -- and both specs, and returns a brief:
                    recommendation (accept | reject), confidence, summary, risks,
                    alternatives. Bound to the change's FINGERPRINT (accepted +
                    current spec): once the node changes again it is STALE.
          decide    H accepts, or rejects WITH A REASON. The log records the
                    brief H had (recommendation, confidence) -- as a fact; nothing
                    counts it. Every brief is logged when it is prepared.
          reject    bound to the fingerprint, a HARD error: the gate BLOCKS with
                    H's reason until the node is restored or changed otherwise.
                    It is how H's "no" reaches an unattended agent.
Where     cli.py prepare | pending | accept | reject (the plugin's
          /sge:decide), and the cockpit's Requests window (Accept change /
          Reject... -- it shows the brief, it does not ask for one). Every run
          ends with `prepare` (rounds.after), so the homework is done when H
          looks.
Limits    - H' sees specs and the change set, not the code: "does the consumer
            really use it" is the engine's name search, not a reading by H'.
          - a track record ("how often H' matched H") was built here once and
            removed: the delegation is H's act, not a measured grant (§3).
```

Order: **5a → 5c → 5b**, all done. 5a is pure computation and paid off
immediately; 5c builds directly on it; 5b replaced the keyword guard once a human
was no longer in the loop on every HARD gate -- and closed the headless hole
where an outward component with no in-graph consumer was auto-accepted.

## 6. Audit trail

```text
.sge/autonomy.jsonl    append-only, one JSON object per decision
                       the accepted state (§4) and the delegation (§3):
                       { at, actor: E | H' | H, by, node, gate,
                         action: cleared (E) | accepted (H, H') | rejected (H)
                                 | overruled (H),
                         reason (rejected, overruled, H' delegated),
                         brief: {recommendation, confidence} | null }
                       { at, actor: H', by, action: briefed, node, fingerprint,
                         recommendation, confidence }
                       { at, actor: H, by, action: delegation,
                         delegation: true | false }
                       { at, actor: P, by, action: drafted | revised | compacted,
                         node, gate }                  (cli.py draft | revise)
                       { at, actor: C, by, action: coded, node }
                       a run's rounds:
                       { at, actor: H', by, action: goal-checked, gaps,
                         waiting, closed }             (counts)
                       { at, actor: H', by, action: request-accepted |
                         request-rejected, node, target, proposal, confidence,
                         reason }                      (an unsupervised run)
                       { at, actor: E, action: round, mode: on | unsupervised,
                         round, claim, floor, gaps, next: resume | stop,
                         outcome: done | asking | blocked | unchecked | limit
                                  | null }
                       { at, actor: H, by, action: accepted-all, nodes }

`by` is, for H, a name; for P, C and H' what the engine can know -- "planner
subagent", "coder subagent", "reviewer subagent" -- and, where H named a model
for the role when starting the run, which one was ASKED for ("reviewer subagent
(asked for: opus)", `cli.py roles`). Which model a harness actually gave the
role is in the harness's own record, not here.
```

Next to it, `.sge/intents.jsonl` is the GROWTH record: every intent a node was
drafted or revised from, with its author (I or H) -- the steps of which the
specs are the result (engine/intents.py, `cli.py intents`). H' reads a node's
history when it prepares a HARD change on it.

One use: reading, after the fact, what was decided while you were not looking --
above all what H' accepted under the delegation, which waits for your confirmation or
overrule (`cli.py pending`, the Requests window), and, after an unsupervised run,
every request H' answered in your place: the ADRs it wrote wait in the same
list, as a pending change to ARCHITECTURE.md. The log is read, not scored:
nothing in the engine counts it.

## 7. Where it is set

```text
Delegation      pending HARD changes, on | off: <root>/.sge/autonomy.json, set
                only by H -- `cli.py delegate ROOT on|off`, or the cockpit's
                switch (asked for once; revocable) -- default off. It says who
                accepts a HARD change already on disk, in THIS project
CLI / gate      the gate applies SOFT auto-approve / HARD pending (§4) whatever
                the switches say and never asks a role; `decide` (delegation
                on), `prepare`, `check` and `round`, and for the intent author
                `draft`, `revise` and `code`, are the steps that do -- each
                through a brief (§3)
A run           on | unsupervised, chosen when it is started: the plugin's
                /sge:run [unsupervised], which carries `--unsupervised` on every
                `round`. Unsupervised needs the delegation on. Which model plays
                I, P, H', C is the harness's setting, not the engine's; the
                round limit is `--of` (default engine.iteration.MAX_ROUNDS);
                how the run ended is what the last `round` printed, and in the
                audit log
```

## 8. This document is not covered by the drift gate

Worth saying out loud, because it is the method's own blind spot.

```text
validate / drift / lifecycle compare SPEC.md intent against real code --
IN THE TARGET PROJECT. There is no spec graph over the METHOD itself, so
nothing watches these documents. The guard has no guard.
```

Consequence: a section here can be detailed, cite real function names, and still
be wrong in its central claim -- which is exactly what happened. Section 4 once
described an auto-clear for duplicate consolidation that was never built,
while correctly naming the draft-gate functions around it.
Precision about the parts is not evidence about the whole.

What exists instead, as a partial substitute:

```text
cockpit/tests/test_docs_claims.py
   - every code symbol named in 4 must resolve
   - every constant quoted in 4 must equal the value in app.py
   A renamed function or a changed threshold fails the test suite.
```

What it does NOT cover -- read 4 with this in mind:

```text
- a claim that names no symbol (prose is unchecked)
- a feature that exists but is not wired up the way the text implies:
  the symbol resolves, the sentence around it can still be false
- sections 3, 5, 6, 7, and every other method document
```

Trust 4 on names and numbers. Verify anything else against the code.
