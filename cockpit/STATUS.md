# Spec Growth Engine - Cockpit · Status

_Re-entry / handoff document._

> **How to read this.** The sections marked CHECKED are verified by
> `tests/test_docs_claims.py` on every test run: every module listed must exist,
> every existing module must be listed, every CLI command must be mentioned, and
> no test count may be hardcoded. The same file also holds AUTONOMY.md §4 and the
> glossary §3.2c, and `tests/test_glossary_behaviour.py` checks those claims by
> constructing the situation rather than by looking up a symbol. Everything else is prose and can rot -- the previous version of this file
> quoted a test count that had tripled since it was written, and listed none of
> the eight modules built after it. Numbers that drift are therefore replaced by
> the command that produces them.

## What it is

A deterministic spec engine, its CLI, and a desktop window (Tk) that shows a
project. The engine authors **no intent** and calls **no model** (it parses,
indexes, assembles, validates, records, and applies the rule of a run's
rounds). The roles that need a model -- a planner drafts SPEC.md from an
intent, a coder implements, a reviewer (H') judges the goal and briefs HARD
changes -- are subagents of the agent harness a run is started in (the plugin, `../skills/`),
each reached through a brief this engine writes. ASCII-based; `.md` extensions
stay but there is **no** markdown rendering (plain `tk.Text`).

## Setup

```sh
cd cockpit                   # from the repository root
uv sync --group dev          # --group dev installs pytest
uv run python app.py [SPEC_ROOT]     # the cockpit; default ./example
uv run pytest -q             # the test count lives here, not in this file
claude --plugin-dir ..               # in a project: /sge:goal, /sge:run, ...
```

- **Python 3.12**, pinned via `.python-version`. The GUI needs Tk: uv's CPython
  bundles it under the installation but Tcl looks inside the venv, so
  `app._locate_bundled_tcl()` points it at the right place before importing
  tkinter. Without that, `uv run python app.py` fails with "Can't find a
  usable init.tcl" while the libraries sit right there.
- Deps: `pyyaml`, `python-frontmatter`, `networkx`. No provider's client, no
  `.env`: nothing here reaches a model.
- **A brief per piece of work.** A command that needs P, C or H' writes a brief
  to `<root>/.sge/briefs/` and stops with `ASK <role> <brief>` (exit code 3);
  a fresh subagent of the harness answers it, and the same command, run again,
  goes on (agent/brief.py). Which model plays a role is the harness's setting.
- Non-secret settings in `cockpit.json` (git-ignored): last root, graph view
  state. Nothing about models.

## Modules — CHECKED

```text
engine/            deterministic, authors no intent
  parser.py        load SPEC.md + ARCHITECTURE.md; skip (and report) invalid YAML,
                   a SPEC.md with no id and a duplicate id -- none vanishes in silence
  gate.py          the commit gate: validate + drift; on a pass E clears what is at
                   SOFT or below -- one place for `cli.py gate`, the hook, a round
                   and the cockpit's Validate > Gate (which shows each pending change)
  search.py        find words in GOAL.md, ARCHITECTURE.md and every SPEC.md (find), and
                   where a quote starts, across YAML line wraps (locate) -- for
                   Find in Specs and for opening a gap H' names
  graph.py         ownership tree (parent) + dependency DAG (depends_on) + Spine + cycles
  context.py       Context(N): ARCHITECTURE + ancestor contracts (SHORT) + target (FULL)
                   + own code + dependency contracts
  validate.py      spec-side structure: orphan, undeclared dep, dep inside the ownership
                   line, missing contract, cycles; plus status/evidence (lifecycle)
                   and waiver issues (waivers)
  evidence.py      code evidence graph: TS/JS, Java/Kotlin, Dart, Python, Go imports ->
                   owners; owns EXCLUDED_DIRS, the one build-output exclusion list
  drift.py         the drift gate: code edges vs declared depends_on; language-aware
                   orphans; reports its scan scope and declared exclusions
  nodes.py         CRUD: new_node / delete_node (recursive) / bootstrap_root
  capability.py    capability registry: find, duplicates, claims (horizontal reuse axis)
  attribution.py   which test files exercise which node (per-node, not per build root)
  adoption.py      an existing codebase under the graph: a node per source directory,
                   import cycles merged, and a baseline (tests, used names): a test
                   changes only when a revision names it -- `cli.py adopt`
  testreport.py    a test run, test by test: what its JUnit XML report says
  testbase.py      the test base a run is judged against: the tests the project
                   had, and which failed before anything changed
  lifecycle.py     status lifecycle: make `verified` EARNED; evidence store; autonomy log
  autonomy.py      the delegation as code: its scope, its rule, and the switch
                   itself, on | off (the reviewer is injected -- the engine calls
                   no model)
  intents.py       the growth record: every intent a node was grown from, in order,
                   with its author (I or H) -- `.sge/intents.jsonl`, `cli.py intents`
  iteration.py     the rounds of a run: I's DONE/BLOCKED, the rule -- stop, or
                   go back to work with E's failures or the gaps H' names; what waits for H
                   is counted apart from the gaps, and a BLOCKED over a green floor
                   where only that is left ends `asking` -- and the facts H' checks
                   the goal by (specs, tests, pending changes)
  unsupervised.py  an unsupervised run: between rounds H' answers the decision
                   requests in H's place (an ADR naming H', which waits for H's
                   review as a HARD change to ARCHITECTURE.md) and decides what the
                   delegation lets it; `rework` says which answers send I back
  changeset.py     change set: which gate a SPEC.md change falls under (HARD/SOFT/AUTO/
                   NONE) + consumer impact: who uses it (depends_on, and an ancestor
                   whose code imports it -- ancestor_users), who mentions what was
                   removed, which evidence was recorded against the old contract;
                   and what changed, entry by entry (- before, + after), each part
                   under its own gate, HARD first; declared protected zones
                   (`protected: true`) become HARD on a breaking change
  accepted.py      the accepted state (.sge/accepted.json) a change set is
                   measured against: E accepts <= SOFT on a passing gate, H accepts
                   HARD; a pending HARD change blocks nothing but keeps its nodes
                   (and a broken contract's consumers) from `verified`; a REJECTED
                   one blocks the gate with H's reason
  assist.py        assisted HARD (AUTONOMY 5c) and the delegation: H' briefs a
                   pending HARD change (injected), H accepts/rejects/confirms/
                   overrules; with the delegation on, `decide` lets H' accept what
                   is in scope and migrated
  migration.py     E's precondition for the delegation: the node and every accepted consumer
                   tested (green, attributed) after a breaking change, and no
                   consumer still naming an operation the node no longer provides
  waivers.py    typed/owned/time-boxed deviations; expiry blocks (GOVERNANCE §8)
  decisions.py     decision requests: asking H for decisions above the asker
  inbox.py         H's inbox: list pending waivers/decisions and resolve them on disk
  index.py         generate project.index.json (graph + capabilities + edges + evidence)
agent/             the roles that need a model -- none is called from here
  brief.py         how a role is reached: `_call_tool` returns its answer or raises
                   Ask (a brief is written, the command stops, and is run again);
                   an answer is found by the question it was given for, so it is
                   never applied to a state it was not given for; `ask_text` for
                   work that is asked once (C)
  planner.py       role P: intent -> the fields of a SPEC.md (draft, revise,
                   compact), cleaned before a spec is built from them; proposals
                   for what a met goal could become next
  coder.py         role C: the brief for implementing one node in its build root
  reviewer.py      role H': check a run's goal against GOAL.md (the gaps, WHAT not
                   how; what waits for H, apart from them); brief a pending HARD
                   change (recommendation, risks, alternatives); answer a decision
                   request in H's place (an unsupervised run)
app.py             the Tk cockpit: a window on a project -- the node tree and
                   graph, every spec (editable by hand), the gate's reports,
                   Requests (H's decisions), the delegation switch, New Project.
                   It starts no run and calls no model
appconfig.py       persistent non-secret settings (cockpit.json)
groundwork.py      lay the floor of a NEW project: root, container + manifest from an
                   archetype, the invariants (four defaults + four questions), the
                   accepted state, the two manuals rendered for this project's paths,
                   and -- when a run is intended -- GOAL.md from the method's template
                   (spec-growth-engine/GOAL.template.md) and three answers. It records
                   the answers (.sge/groundwork.json), so like() lays the same floor
                   in another directory. plan() shows, apply() writes
extend.py          when a goal is met: the facts P proposes from (the goal and every
                   contract -- provides, invariants, acceptance criteria), P's
                   proposals, and the GOAL.md an extension would write -- appended,
                   never rewritten; proposes, never decides
rounds.py          a run's rounds, for a harness that drives it: start() marks where
                   H's review of a run begins; measure() the floor ONCE per state of
                   the project's files (a stamp), so a replayed command finds what
                   the first call measured; round_check() -- the stand-in (an
                   unsupervised run), the goal check bound to that state, the rule,
                   the round's lines and what I is told next; check() the goal check
                   without a round (done | gaps | asking | red | unchecked);
                   blockers() what a run still needs; after() H's homework at its end
cli.py             every command: validate | drift | gate | init (lay a floor; --like OLD) |
                   archetypes | roles (which model H asked the harness for, per
                   role -- noted in the log) | manuals (render them again) | round (--start: ready?;
                   --n: how a round ended) | check (E + H' against GOAL.md, no round) |
                   find (words in every spec, the goal and the architecture) |
                   compact (P: the same spec in fewer words; refused if a provides
                   name would go) | rename (a node and its subtree; every field
                   naming it follows, the code stays) | pending (H's inbox: waivers,
                   decisions, HARD changes, delegated) | answer (H: a waiver, a
                   decision request) | prepare | decide | accept | reject | delegate |
                   test | draft | revise | code | intents | extend | duplicates |
                   index | install-hook. main() turns a role's turn into
                   `ASK <role> <brief>` and exit code 3
layouts.py         per-container code-layout conventions (archetypes) and the build
                   manifest each one seeds -- one decision, two spellings, one source
specfix.py         auto-repair the recurring SPEC.md YAML breakage (unquoted `word: word`)
testrun.py         run the project's tests at the build root -> test evidence
```

## Surface

```text
Harness     the plugin (../plugin), in Claude Code:
            /sge:goal     a wish -> the questions it leaves open -> the floor + GOAL.md
            /sge:run      the intent author, in rounds; P, C, H' as subagents
                          (planner= coder= reviewer= name a model for one)
            /sge:decide   what waits for H, one at a time, and the answer recorded
            /sge:extend   a met goal: P proposes, H picks, GOAL.md grows
            /sge:check    does it meet GOAL.md, as it stands? no round, nothing changed
            /sge:show     open the cockpit on the project
            /sge:delegate the delegation, shown or set [on|off] -- user-invoked only
                          (disable-model-invocation): the agent cannot switch it
            subagents     sge:planner · sge:coder · sge:reviewer -- each started with
                          "Read <brief> and do what it says." and nothing else
GUI menus   Open     Open · New Project... (lays the floor) · New Project Like... ·
                     Refresh Manuals · Reload
            Node     Show Tree · New Node · Rename Node... (the plan first; the
                     subtree and every edge follow, the code stays) · Delete Node
            Arch     Edit Arch · Save Arch
            Spec     Load Spec · Save Spec · Find in Specs...
            Build    Build Context (a read-only preview of what C gets) ·
                     Run Tests · Edit Goal (GOAL.md)...
            Validate Requests... · Validate · Drift · Gate (both; on a pass E clears
                     SOFT, each shown with its diff) · Generate Index · Install Git Hook
            Registry Find Capability · Duplicates · Claim Capability
GUI extras  Find in Specs (Cmd+Shift+F): words in every spec, the goal and the
            architecture, a double-click opens the hit marked
            Cmd+F (macOS) / Ctrl+F in every text -- the editor, Guidance, Edit Goal,
            a report: every match marked and counted, Enter / Shift+Enter step
            through, Esc closes (FindBox)
            Requests (n): H's inbox -- grant/reject waivers, accept/resolve/reject
            decision requests, accept/reject pending HARD changes (with H''s
            brief, where `prepare` wrote one); nodes awaiting H are amber in the graph
            Target box: picking a node loads its SPEC.md (asks before an unsaved
            spec in the editor goes) · Save under the editor, with the node it
            writes to (a hand edit: recorded as H's, a HARD one asks first) ·
            the delegation switch (per project, on | off) · node graph window
            (zoom, collapse, dependency edges)
CLI         uv run python cli.py {validate|drift|gate|pending|test|duplicates|index|install-hook} [ROOT]
            uv run python cli.py accept ROOT ID... | --all [--by NAME]
            uv run python cli.py reject ROOT ID... --reason TEXT [--by NAME]
            uv run python cli.py answer ROOT waiver|decision NODE grant|accept|resolved|reject
                (H answers a waiver or a decision request without the window)
            uv run python cli.py delegate ROOT [on|off] [--by NAME]
            uv run python cli.py intents ROOT [ID]
            -- and the commands that ASK a role (exit code 3, then the same again):
            uv run python cli.py draft ROOT ID --parent P --kind K --intent TEXT      (P)
            uv run python cli.py revise ROOT ID --change TEXT                          (P)
            uv run python cli.py compact ROOT ID [--force]                             (P)
            uv run python cli.py extend ROOT [--must LINE... --always LINE...]         (P)
            uv run python cli.py code ROOT ID [ID ...] [--instruction TEXT]            (C)
            uv run python cli.py code ROOT ID --affected   (no ASK: the order to code in)
            uv run python cli.py prepare | decide [ROOT]                               (H')
            uv run python cli.py check ROOT [--task FILE]                              (H')
            uv run python cli.py round ROOT --start | --n N [--of M] [--unsupervised]
                                           [--blocked WHY]                             (H')
```

`gate` is the blocking one: it is what the installed pre-commit hook runs. Once a
project tracks an accepted state (`accept ROOT --all`), it is also the one checking
command that writes: a PASS accepts every change at SOFT or below. `pending` shows
the HARD changes waiting with their impact, delegable scope, migration and the H' brief;
`prepare` has H' write the briefs; `decide` (delegation on only) lets H' accept what is in
scope and migrated -- both through a brief a fresh reviewer answers, never the gate;
`accept` / `reject` / `answer` are H deciding, confirming or overruling; `delegate` is H
delegating; `test` records evidence.

Both reports state what they looked at, not only what they found -- a silent
pass is otherwise indistinguishable from a scan that never ran:

```text
validate   waivers: 1 open (api.pay), next expiry 2026-12-31
drift      scan scope: .ts (declared)   .py (from build manifests)
           excluded:   2 file(s) via 1 declaration(s)
```

## The two failure modes it exists to catch

```text
drift            specs and code disagree        -> drift gate
fake completion  status claims more than is true -> lifecycle gate
```

Both are deterministic and block regardless of the autonomy switches.

## Design decisions (standing)

```text
1. ASCII-based; .md format stays, no markdown rendering.
2. Engine headless, GUI a thin shell.
3. `code:` is always present. system/container own only their build manifest;
   a code-owning component never has `code: []`.
4. `code` globs are PROJECT-ROOT-relative -- spec tree and code tree are
   independent layouts (CONCEPT §7a).
5. The code LAYOUT is a container decision, seeded from layouts.py into the
   container's contract.invariants and carried down the Spine; component globs
   are derived from it, not improvised. The container's BUILD MANIFEST comes
   from the same archetype and is declared as the container's own code.
6. depends_on is a USAGE edge; never parent/ancestor/descendant/self.
   A parent importing its descendant's code is a REALIZATION edge, exempt.
7. Build root = nearest ancestor directory with a build manifest, found from
   the node's CODE (not from its SPEC.md).
8. Evidence lives in .sge/ (local, git-ignored); status lives in SPEC.md
   (committed). See "Known limits" below -- this has a real consequence.
9. A component owns its OWN TESTS. A test is the evidence the contract holds,
   and attribution credits an owned test without any import analysis. Where the
   tests live is part of the container's layout invariant (it differs per
   language), which is why layouts.py states it per entry.
10. A deviation from any rule is an WAIVER: typed, owned, time-boxed. Past its
   expiry it BLOCKS, so a deviation must be renewed deliberately or resolved.
   An open waiver keeps a node off `verified` and out of the done count.
11. A growth step is coded by ONE coder: `code ROOT A B C` gives one brief for
   every node the step changes. A brief names large code (> 1500 lines or > 20
   files) instead of copying it, and counts a long run of bare `file::name`
   provides (> 40) instead of listing it; a planner's revise holds those names
   back and puts them back (`removed_provides` drops one).
12. The whole suite runs ONCE per step, through `test`; C runs only the tests
   of its targets (the brief names them via attribution.py, or -- past 40
   files -- says to pick those of the modules it changes). `test` runs the
   command the project recorded (`test --command`, .sge/test.json), else the
   manifest's default and says so; it streams its output and stops a run past
   its timeout (default 30 min) without recording it. A manifest names the
   tool, not how a project runs its suite: a serial run with coverage outlasted
   a two-hour session where the project's own command took 14 minutes.
13. A test run is read from its REPORT, not from its command: where the
   command writes JUnit XML (`{report}` in it, or `--report`), `test` holds the
   run against the test base (testbase.py, measured by `test --baseline` on
   the untouched tree). Green: the tests of the base ran, and only those fail
   that failed in the base. So a command cannot go green by what it leaves out,
   and a test that was red before the work need not be deselected -- a run did
   exactly that to get evidence for `decide`. The agent measures the base once,
   on the adopted tree; after that the base and the command are H's to replace.
14. A baseline test changes only when a revision NAMES it. Any contract
   revision used to free every test of the node: a coder left two fields out
   of a parity helper under a revision the task needed anyway, and 14 hidden
   tests failed. A test file's module level has a fingerprint too (a list of
   left-out fields is a constant).
```

## Known limits (deliberate, and worth knowing)

```text
- Test evidence is recorded per BUILD ROOT. attribution.py additionally maps each
  test file to the nodes it exercises (by ownership or by import), and the gate
  WARNS when a `verified` node has no test attributed to it. It warns rather than
  blocks: attribution is static, so reflection, fixtures and subprocesses are
  invisible to it. Making `verified` provable needs runner coverage data.
  (LIFECYCLE.md §5a)
- Because evidence is local and status is committed, a fresh clone hard-fails
  every `verified` node until the tests are re-run. CI must RUN the tests before
  the gate; it cannot gate a bare checkout. (LIFECYCLE.md §5b)
- Protected zones are DECLARED (`protected: true`), not detected. An outward or
  high-stakes node nobody declared is still read SOFT; the change set names the
  gap, but acting on it is H's. (AUTONOMY.md §5b)
- The gate checks structure, ownership, imports and status evidence. It does NOT
  check behavioural invariants ("never parses .env") or build-system wiring
  (POM aggregation). Those need tests or human review.
- "Dependency bypasses contract" (importing another node's internal files) needs
  a public-surface marker that does not exist yet.
- Decision requests record questions above an agent's authority (ARCHITECTURE.md,
  a container's contract). The gate reports them and keeps the node off
  `verified`, but cannot see whether H changed the target before deleting the
  request -- the deletion is the resolution, git history the audit.
- Waivers have two states: anyone may REQUEST one (with a reason), only H
  GRANTS one (owner + expiry). The gate enforces the shape of both, but cannot
  see who wrote `state: granted`: what the planner answers is downgraded to a
  request, while for a coding agent editing YAML directly it is the manual's rule.
- The ROLES are separated by context, not by anything the engine can enforce:
  P, C and H' are fresh subagents because the intent author starts them so. An
  intent author that answers a brief itself, or tells a role more than "read
  the brief", breaks the separation, and only the harness's transcript shows it.
  Which MODEL plays a role is the harness's choice: where all four are one
  model, they share its blind spots (AUTONOMY.md §3, "Limits").
- A run's LOOP is not enforced either: the rule is applied when the intent
  author asks (`round`). One that stops without asking ends nothing, and its
  work is simply not judged. A hook of the harness that asks on its behalf when
  it stops would close this; none is built.
- There is deliberately no "not yet under spec" class, and adoption adds none:
  `cli.py adopt` puts EVERY source file under a node (engine/adoption.py). It
  writes no contract by reading the code -- the gate would then compare the code
  to a restatement of itself. The contract of an adopted node is its BASELINE:
  the test functions as they are and the names other nodes use. What the
  baseline holds changes only together with the contract of the node
  concerned; that is the one rule adoption adds to the gate. A changed test must
  be NAMED there (`contract.baseline_changes`: the test and why) -- a revision
  for another reason frees none, since a task that revises the contract anyway
  would free every test of the node -- and the statement is a HARD change that
  covers one change. It is mechanical and asks no model. Its limits: the
  used-name baseline is Python only (other languages hold tests, as whole
  files); whether a statement says the right thing is H's or H''s to judge; and
  directories that import each other become ONE node, so a tangled codebase
  adopts coarsely. Growing a new part inside an existing repository still needs
  none of this -- point the spec root at the subtree (CONCEPT §7b).
  The manuals of an adopted project name no container and no layout: code and
  tests stay where the project keeps them, and the test command is the one of
  the manifest at the root. A project's own `AGENTS.md` is kept; the manual
  lies beside it as `SGE-AGENTS.md` (groundwork.manual_file). A run in an
  adopted project has not been measured yet.
  `excluded` covers the permanent case (generated sources, project scripts,
  fixtures in the project's own language). It does NOT cover tests: a component
  owns its tests, and attribution credits it for them. (Glossary §3.2c)
- What `implemented` MEANS for a node owning no code is still unanswered. It is
  allowed and says little; the parent-may-not-be-ahead-of-its-children rule
  (LIFECYCLE §5-) only stops it from saying something untrue.
- The cockpit's GUI tests run each scenario in its own process
  (tests/gui_scenarios.py). Driven in-process under pytest the cockpit hung in
  Tk's update() after a Grant, while the same steps pass as a plain script; the
  cause was not isolated. A decision taken in that window is H's by convention --
  nothing mechanically ties a grant to a person.
- `kind` is a convention, not an enforced enum: `kind: banana` passes the gate.
  `status` by contrast has lifecycle.VALID_STATUS. (Glossary §3.2)
- The gate resists the two one-line ways to silence it (`excluded: ["**"]`,
  `code: ["**"]`), but it is not adversarially hardened in general. An agent
  graded on "gate: PASS" optimises the gate, not the spec -- so a green gate is
  evidence about the graph's SHAPE, never about whether the contracts are right.
- Bare/workspace-alias TS imports are not resolved (only relative specifiers).
- A node can be renamed (Node > Rename Node..., `cli.py rename`), not MOVED to
  another parent. dependents_of is shown only inside a change set (`draft`,
  `revise`, Save), not as a view of its own.
- A HARD change is never BLOCKED, only held: it stays pending and keeps its nodes
  from `verified`. That is deliberate (an unattended agent must keep working), and
  it means a project that never looks at `pending` accumulates them.
- Untracked projects (no `.sge/accepted.json`) get no HARD tracking at all -- the
  gate behaves exactly as before. Opting in is `accept ROOT --all`.
- `accept` / `reject` / `delegate` are not tied to a person: an agent can run them.
  The manual forbids it and the audit log records `by`; same trust level as test
  evidence.
- "migrated" trusts green consumer tests: an invariant tightened where no consumer
  test looks passes it. It is a precondition for the judgement of H', not a proof.
- A protected node raises the gate only for a BREAKING change: adding to a GIVEN
  container's contract is still additive and SOFT, and E accepts it. The agent
  manual's "do not edit the given files" is still the rule.
```

## Autonomy

Two switches, both built. The delegation (`delegate ROOT on`, then `decide`) lets
H' accept the pending HARD changes H delegated: a breaking change to a consumed
component contract that E found migrated. No statistics: it is H's act, bounded
by zones, the migration check by E and the overrule by H (AUTONOMY.md §3). The
run is an operating mode: an intent author working in rounds, on or
unsupervised.

Whoever writes a spec -- P at an intent author's request, or a person in an
editor -- the same classification runs against the ACCEPTED state
(engine/accepted.py): E accepts what is SOFT or below on every passing gate, a
HARD change stays pending until `accept`. 5c has H' prepare the pending HARD
changes (engine/assist.py; `prepare`, shown by `pending` and the Requests
window).

There was a third switch, the draft gate D0-D2, for specs drafted in the
cockpit. It went with drafting in the cockpit: a draft is P's, on disk, and
measured by the gate.
Canonical: [AUTONOMY.md](../spec-growth-engine/AUTONOMY.md), whose §4 is itself
checked by `tests/test_docs_claims.py`.

## Projects, and runs on them

A project lives in any directory. `/sge:goal` (or `cli.py init ROOT ...`, or
`New Project...` in the cockpit) lays its floor there -- root, container,
invariants, the accepted state, both manuals rendered for that directory, and
GOAL.md when a run is intended -- and records the answers
(`.sge/groundwork.json`). `init NEW --like OLD` lays the same floor elsewhere: a
second attempt at a task is a new directory, not the first one reset. A run is
started in the harness (`/sge:run`); what the engine keeps of it in the project
is the audit log (`.sge/autonomy.jsonl`: every round, goal check and decision),
the growth record (`.sge/intents.jsonl`), C's reports (`.sge/code/`) and, while
it works, the briefs (`.sge/briefs/`). The stream of what the agent did is the
harness's transcript. When the templates change, `cli.py manuals` renders a
project's copies again.

Runs 01-12 lived in `experiment/`, with their own scripts, tasks and protocol,
on the engine's own orchestrator and one endpoint per role; they are archived
outside this repository (run-NN.tar.gz), and the two papers describe that state
(the tag `v1-paper` is its last). What they were for still holds for every run: the
point is not whether the task gets finished. It is which blocks were RIGHT (the
method works) and which were WRONG (an engine bug), and whether anything wrong
reached a green gate.

## Open items (recommended order)

Each one is tagged with the layer it serves (README, SPEC-GROWTH-ENGINE 5):
**layer 1** keeps spec and code from diverging -- deterministic, enforceable;
**layer 2** is an agent-driven run, which uses layer 1 as its floor and its
witness. The rule this tag exists for: build in layer 2 only what a run needs or
what pays back into layer 1.

```text
1. [layer 2] THE LOOP, ENFORCED. The rule of a round is applied when the intent
   author asks. A hook of the harness (run `round` when the agent stops, and
   refuse the stop while it says NEXT) would make the loop the harness's, not
   the manual's. Not built; the plugin's `run` skill is all that makes it ask.

2. [layer 2] ANOTHER MODEL FOR H', GUARANTEED. The reviewer's definition asks
   for one (`model: opus`, agents/reviewer.md), which is another model
   only while the harness runs on something else. Nothing compares the two.
   Claude Code honours the field for a plugin's agent: with the session on
   Fable, the reviewer's messages came from Opus (checked once, on a trivial
   brief; a full goal check on it has not been run).

3. [layer 2] A SECOND HARNESS. The plugin is Claude Code's. The engine's side
   (ASK, exit code 3, the same command again) is harness-neutral, and the
   manuals describe it that way; a Codex or Gemini front end is skills and
   three agent definitions, not engine work.

4. [layer 1] FOLDER-RELATIVE GLOB HINT
   When a `code` glob matches nothing but WOULD match files if read relative to
   its own SPEC.md folder, say so. Catches the documented stumbling block
   (CONCEPT §7a) mechanically instead of as an orphan report pointing the wrong way.

5. [layer 1] tsconfig path-alias resolution, for workspace imports (@...).

6. [layer 2] WHAT A RUN PROMISED, since you last looked. A new node's contract is a
   SOFT change, so E clears it on the first green gate and H never has to read
   it: run 09 added 447 lines of promises that way. The gate levels measure
   BREAKAGE, and what was never promised cannot break. A digest -- new nodes,
   new `provides` -- would make the volume visible without blocking a run.

7. [layer 2] WHAT H' COULD NOT CHECK. The goal check reports gaps; it does not
   report which sentence of "Done means" it could not judge from specs and
   tests. That number is a measure of the task's quality, produced by the work
   itself, and GOAL.md is the one document nothing verifies (3.12).

8. [layer 2] THE COCKPIT FOLLOWS THE FILES. It shows what was there at the last
   Reload. Beside a run it should notice a round by itself.

9. [layer 2] A GOAL THAT TAKES SOMETHING BACK. An extension is appended; a line
   it contradicts ("no sound") stays until H edits GOAL.md by hand. /sge:extend
   says so when it sees one; nothing checks it.
```

## History

The bug log, the Hello-World end-to-end run and the earlier refactors are in the
git history, which does not rot. `git log --oneline` in this repository is the
record; this file describes the CURRENT state only.
