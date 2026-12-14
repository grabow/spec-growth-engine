"""Headless Spec Growth Engine gate (CLI) + git pre-commit hook installer.

The cockpit GUI is for authoring; this CLI is the *blocking gate*: it runs the
deterministic engine checks (structure + code drift) and exits non-zero so a
git pre-commit hook can refuse a commit that drifts spec from code.

  uv run python cli.py validate [ROOT]      # spec-side structure (intent graph)
  uv run python cli.py drift    [ROOT]      # code drift (evidence vs depends_on)
  uv run python cli.py gate     [ROOT]      # validate + drift (the commit gate);
                                            # on PASS, E accepts changes <= SOFT
  uv run python cli.py pending  [ROOT]      # everything awaiting H: waivers, decisions,
                                            # HARD changes (impact + brief), delegated acceptances
  uv run python cli.py prepare  [ROOT]      # H' briefs each pending HARD change
  uv run python cli.py decide   [ROOT]      # delegation on: H' decides the HARD changes it may
  uv run python cli.py test     [ROOT]      # run the tests, record them as evidence
  uv run python cli.py test     ROOT --command "CMD {report}" [--at DIR] [--report PATH]
                                            # record the project's own test command
  uv run python cli.py test     ROOT --baseline   # measure the test base (untouched tree)
  uv run python cli.py delegate ROOT [on|off] [--by NAME]  # the delegation: who decides HARD
  uv run python cli.py draft    ROOT ID --parent P --kind K --intent TEXT  # P drafts a node
  uv run python cli.py revise   ROOT ID --change TEXT                      # P revises a spec
  uv run python cli.py code     ROOT ID [--instruction TEXT]               # C implements
  uv run python cli.py code     ROOT ID --affected   # ID and whoever uses it: the order
                                            # to code them in
  uv run python cli.py intents  ROOT [ID]   # the growth record: every intent, in order
  uv run python cli.py accept   ROOT ID... | --all [--by NAME]           # H accepts
  uv run python cli.py reject   ROOT ID... --reason TEXT [--by NAME]    # H rejects
  uv run python cli.py duplicates [ROOT]    # capability duplicate scan (advisory)
  uv run python cli.py init     ROOT --id ID --container NAME [--archetype KEY]
                                            # lay a floor: root, container, manifest,
                                            # invariants, and record it as accepted
  uv run python cli.py init     ROOT --like OLD   # the same floor again, elsewhere
  uv run python cli.py adopt    ROOT [--id ID] [--exclude GLOB...] [--dry-run] [--by NAME]
                                            # an EXISTING codebase: a node per source
                                            # directory, and a baseline as its contract
  uv run python cli.py archetypes           # the stacks a floor can be laid for
  uv run python cli.py roles    ROOT [ROLE=MODEL...] [--clear]   # which model H asked
                                            # the harness for, per role (for the log)
  uv run python cli.py manuals  ROOT        # re-render AGENTS.md / ORCHESTRATOR.md
  uv run python cli.py find     ROOT WORDS    # the words in GOAL.md, ARCHITECTURE.md and
                                            # every SPEC.md: where:line: text
  uv run python cli.py compact  ROOT ID [--force]   # P: the same spec in fewer words;
                                            # refused if a provides name would go
  uv run python cli.py rename   ROOT ID NEW [--by NAME]   # rename a node and its subtree;
                                            # its code stays where it is
  uv run python cli.py check    ROOT [--task FILE]   # does it meet GOAL.md? E measures,
                                            # H' checks the goal -- no round, nothing changed
  uv run python cli.py round    ROOT --start [--of M] [--unsupervised]   # ready for a run?
  uv run python cli.py round    ROOT --n N [--of M] [--unsupervised] [--blocked WHY]
                                            # how round N of a run ended: the floor, the
                                            # goal check, and what the rule says is next
  uv run python cli.py extend   ROOT        # P: what a met goal could become next
  uv run python cli.py extend   ROOT --must LINE... [--always LINE...]   # add it to GOAL.md
  uv run python cli.py answer   ROOT waiver|decision NODE grant|accept|resolved|reject
                                            # H answers a waiver or a decision request
  uv run python cli.py install-hook [ROOT] [--force]   # wire .git/hooks/pre-commit

ROOT defaults to the current directory. The gate is OFFLINE and deterministic
(no API key, no network) so it is fast and safe to run on every commit.

`gate` is the one checking command that WRITES: once a project tracks an accepted
state (.sge/accepted.json, engine/accepted.py), a passing gate records every
change at SOFT or below as accepted. A HARD change never blocks the gate -- it
stays pending, and keeps its nodes from `verified`, until `accept` records it.
`reject` turns it into a HARD error with H's reason -- the gate then blocks until
the node is restored or changed differently.

The engine calls no model and holds no key. The roles that need one -- the
planner P, the coder C, the reviewer H' -- are subagents of the harness the
intent author runs in, each reached through a brief (agent/brief.py). A command
that needs one of them stops with

  ASK <role> <path of the brief>            (exit code 3)

and is RUN AGAIN, unchanged, once a fresh agent of that role has answered the
brief: it finds the answer and goes on from there. `draft`, `revise`, `compact`
and `extend` ask P; `code` asks C; `prepare`, `decide`, `check` and `round` ask
H'. Everything else -- the gate above all -- asks nobody.

`prepare` has H' write a brief for each pending HARD change: a recommendation,
nothing more. `decide` works only under the delegation (`delegate ROOT on`, H's
act): it collects the pending changes H' may decide -- inside its scope, and
migrated (engine/migration.py) -- and lets H' accept them; the rest stays for H.
Every acceptance by H' can be confirmed (`accept`) or overruled (`reject`) by H.
`test` records evidence headless, which is what "migrated" is checked against.

`draft`, `revise` and `code` are how the INTENT AUTHOR (role I: the agent of the
harness, in a run) reaches P and C without writing a spec or a line of code
itself. `round` is how it learns what its work is worth: E measures, H' checks
the goal, and engine/iteration.py decides whether the run is over (rounds.py).
"""
from __future__ import annotations

import argparse
import getpass
import stat
import sys
from pathlib import Path

# Make `engine` importable no matter the caller's cwd (the git hook runs from the
# committing repo, not from this directory).
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from engine import (  # noqa: E402
    accepted, assist, autonomy, capability, changeset, drift, index as index_mod,
    migration, parser, validate,
)

HOOK_MARKER = "# spec-growth-engine pre-commit gate"


def _blocked(report: str) -> bool:
    """A report blocks iff its trailing gate line is BLOCK (stable convention)."""
    return "gate: BLOCK" in report


def _load(root: str) -> dict:
    return parser.load_nodes(root)


def cmd_validate(root: str) -> int:
    report = validate.run(_load(root), root)
    print(report)
    return 1 if _blocked(report) else 0


def cmd_drift(root: str) -> int:
    report = drift.run(_load(root), root)
    print(report)
    return 1 if _blocked(report) else 0


def cmd_gate(root: str) -> int:
    """The commit gate: structure AND code drift must both pass; on a pass, E
    clears what it may (engine/gate.py -- the cockpit's Validate > Gate too)."""
    from engine import gate
    result = gate.run(_load(root), root)
    print(gate.text(result))
    return 1 if result["blocked"] else 0


def cmd_pending(root: str) -> int:
    """Everything awaiting H, as the cockpit's Requests window lists it: waivers
    requested, decisions requested, HARD change sets (with consumer impact and
    H's brief), and what H' accepted under the delegation. Headless, this used to show the HARD
    changes only -- a question the graph raised reached a person at a terminal
    just as a warning in `validate`, one screen further away than it should be.
    """
    from engine import decisions, inbox, waivers
    nodes = _load(root)
    for nid, exc in sorted(waivers.requested_waivers(nodes).items()):
        print(f"WAIVER requested on {nid}  ({exc.get('kind') or 'no kind'})")
        print(f"  reason: {str(exc.get('reason') or '').strip() or '(none given)'}")
        if exc.get("proposed_expiry"):
            print(f"  proposed expiry: {exc['proposed_expiry']}")
        print("  grant it in the cockpit (Requests), or write state/owner/expires "
              "into the spec yourself -- only H grants.")
        print(f"  or: answer ROOT waiver {nid} grant --expires YYYY-MM-DD | reject")
        print()
    for nid in sorted(nodes):
        for index, req in enumerate(decisions.requests_of(nodes[nid])):
            if not isinstance(req, dict) or not req.get("target"):
                continue
            print(f"DECISION requested by {nid}  ->  {req['target']}")
            print(f"  proposal: {str(req.get('proposal', '')).strip()}")
            print(f"  reason:   {str(req.get('reason', '')).strip()}")
            print("  yours to decide: change the target, then delete the request "
                  "(the cockpit does both in one click).")
            print(f"  or: answer ROOT decision {nid} --index {index} "
                  + ("accept | reject" if str(req["target"]).strip() == decisions.ARCHITECTURE
                     else "resolved | reject"))
            print()
    if not accepted.tracked(root):
        print("not tracked: no accepted state yet (`accept ROOT --all` starts one).")
        return 0
    waiting = accepted.pending(nodes, root)
    briefs = assist.load(root)
    delegation = autonomy.delegated(root)
    for c in waiting:
        print(changeset.report(c, changeset.impact(nodes, root, c)))
        rej = c["rejected"]
        if rej:
            print(f"REJECTED by {rej['by']} ({rej['at'][:10]}): {rej['reason']}")
            print("the accepted spec -- restore it, or change the node differently:")
            print("\n".join("  " + ln for ln in assist.sides(nodes, root, c)[0].splitlines()))
        else:
            in_scope, why = autonomy.delegable_scope(c)
            if in_scope:
                mig = migration.check(nodes, root, c)
                print("migrated: yes (every consumer tested after the change)" if mig["migrated"]
                      else "migrated: no -- " + "; ".join(mig["missing"]))
            print(f"delegable: {'yes' if in_scope else 'no'} ({why})")
            print(assist.format_brief(assist.brief_for(root, c, briefs),
                                      stale=assist.is_stale(root, c, briefs)))
        print()
    review = accepted.awaiting_review(root)
    if review:
        print("accepted by H' under the delegation, awaiting your review:")
        state = accepted.load(root) or {}
        for nid in review:
            rec = state["nodes"][nid]
            print(f"  {nid}  ({rec.get('at', '')[:16]}, {rec.get('by')})")
        print("  confirm: accept ROOT ID  |  overrule: reject ROOT ID --reason ...")
        print()
    open_ = [c["node"] for c in waiting if not c["rejected"]]
    if open_:
        print(f"{len(open_)} HARD change(s) await a decision: accept ROOT {' '.join(open_)}"
              "  |  reject ROOT ID --reason ..."
              + ("  |  delegated: decide ROOT" if delegation else ""))
    asked = [r for r in inbox.pending(nodes, root) if r["type"] in ("waiver", "decision")]
    if asked:
        print(f"{len(asked)} request(s) await you as well: "
              + ", ".join(f"{r['type']} on {r['node']}" for r in asked))
    elif not waiting and not review:
        print("nothing awaits your decision.")
    who = ("H' may accept HARD changes in its scope" if delegation
           else "pending HARD changes are H's")
    print(f"delegation: {'on' if delegation else 'off'} ({who})")
    return 0


def cmd_prepare(root: str) -> int:
    """H' briefs every pending HARD change that has no fresh brief -- one ASK per
    change, each answered by a fresh reviewer; the gate itself never asks."""
    nodes = _load(root)
    if not accepted.tracked(root):
        print("not tracked: nothing can be pending.")
        return 0
    reviewer = _h_prime()
    arch = parser.load_architecture(root)
    try:
        done = assist.prepare(nodes, root, lambda report, old, cur: reviewer.brief_hard_change(
            report, old, cur, architecture=arch))
    except RuntimeError as exc:
        print(f"H' unavailable: {exc}", file=sys.stderr)
        return 2
    if not done:
        print("nothing to prepare: " + ("every pending HARD change has a fresh brief."
                                        if accepted.pending(nodes, root)
                                        else "no HARD change is pending."))
        return 0
    failed = [nid for nid, brief in done if brief is None]
    for nid, brief in done:
        if brief:
            conf = brief["confidence"]
            print(f"prepared {nid}: H' recommends {brief['recommendation'].upper()}"
                  + (f" ({conf:.2f})" if conf is not None else ""))
    if failed:
        from agent import brief
        brief.discard_last()    # so the next `prepare` asks again
        print(f"H' gave no usable brief for {', '.join(failed)}. Run it again to ask "
              "anew.", file=sys.stderr)
        return 2
    return 0


def cmd_accept(root: str, ids: list[str], all_: bool, by: str | None) -> int:
    """H accepts the current state of the named nodes (or of everything)."""
    nodes = _load(root)
    by = by or getpass.getuser()
    if all_:
        n = accepted.accept_all(nodes, root, by=by)
        print(f"accepted the whole graph ({n} nodes + ARCHITECTURE.md) as {by}.")
        return 0
    if not ids:
        print("name the nodes to accept (see `pending ROOT`), or --all.", file=sys.stderr)
        return 2
    return _decide(nodes, root, ids, "accept", by)


def cmd_reject(root: str, ids: list[str], reason: str, by: str | None) -> int:
    """H rejects pending HARD changes; the gate blocks on them until they are gone."""
    if not ids:
        print("name the nodes to reject (see `pending ROOT`).", file=sys.stderr)
        return 2
    return _decide(_load(root), root, ids, "reject", by or getpass.getuser(), reason)


def _decide(nodes: dict, root: str, ids: list[str], decision: str, by: str,
            reason: str = "") -> int:
    try:
        done = assist.decide(nodes, root, ids, decision=decision, by=by, reason=reason)
    except (ValueError, accepted.Unreadable) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for d in done:
        brief = d["brief"]
        note = f" -- H' had recommended {brief['recommendation']}" if brief else ""
        print(f"{d['action']} {d['node']} as {by}{note}")
    return 0


def _targets(nodes: dict) -> set[str]:
    """What a decision request may point at: ARCHITECTURE.md or a node that
    exists. The planner drops anything else before it reaches the file, because
    only H (or H' in an unsupervised run) deletes a request, and a bad target is a
    HARD error (engine/decisions)."""
    from engine import decisions
    return set(nodes) | {decisions.ARCHITECTURE}


def _no_node(root: str, nid: str, hint: str = "") -> int:
    """`nid` is not in the graph. When a SPEC.md does not parse, that is the
    likely reason, and it is said: a node whose frontmatter broke vanishes from
    the graph, and "create it with `draft`" sent a run to rebuild a node that
    was only one unquoted colon away."""
    bad = parser.invalid_specs(root)
    if bad:
        print(f"error: no node {nid!r} -- {len(bad)} SPEC.md file(s) do not parse, and "
              "a node whose SPEC.md does not parse is not in the graph:", file=sys.stderr)
        for rel, msg in bad:
            print(f"  {rel}: {msg}", file=sys.stderr)
        print("Repair the frontmatter so it is valid YAML (a list item that holds ': ' "
              "must be quoted); then run this again.", file=sys.stderr)
    else:
        print(f"error: no node {nid!r}{hint}", file=sys.stderr)
    return 2


def _lean(nodes: dict, nid: str, root: str):
    """A node's contract as a planner's brief shows it for context: a long run
    of plain `file::name` entries is counted, not copied (context.lean_contract)."""
    from engine import context
    return context.lean_contract(nodes[nid].get("contract"),
                                 context._spec_rel(nodes[nid], root))


def _h_prime():
    """The reviewer (H') -- prepare, decide, check and round."""
    from agent import reviewer
    return reviewer


def _write_spec(root: str, nodes: dict, nid: str, text: str, path: Path, *,
                actor: str, by: str, action: str, intent: str, note: str = "") -> int:
    """Write what P produced, the way the cockpit's Save does: repair the YAML,
    show the change set against the accepted state, log who wrote it -- and
    record the intent it was grown from (engine/intents.py)."""
    import specfix
    from engine import intents, lifecycle
    text, _fixes = specfix.repair_frontmatter(text)
    try:
        before = accepted.before(root)
    except accepted.Unreadable:
        before = None
    assessed = changeset.assess(nodes, root, nid, text, before=before)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")
    gate = assessed[0]["gate"] if assessed else None
    lifecycle.log_autonomy(root, {"actor": actor, "by": by, "action": action, "node": nid,
                                  "gate": gate})
    intents.record(root, nid, action, intent, by=by, gate=gate, note=note)
    print(f"{action} {nid} -> {path}  (by {actor}: {by})")
    if note:
        print(f"P's note: {note}")
    print(changeset.report(*assessed) if assessed
          else "the result does not parse as a SPEC.md -- validate will say why")
    return 0


def cmd_draft(root: str, nid: str, parent: str, kind: str, intent: str) -> int:
    """P turns an intent into the SPEC.md of a NEW node. The node's place follows
    the layout rule (engine/nodes.py): its folder is the parent's folder plus the
    last segment of its id. The parent's SPEC.md is not touched."""
    from engine import nodes as nodeops
    nodes = _load(root)
    if nid in nodes:
        print(f"error: {nid} exists -- change its spec with `revise`", file=sys.stderr)
        return 2
    if parent not in nodes:
        print(f"error: no parent node {parent!r}", file=sys.stderr)
        return 2
    segment = nid.rsplit(".", 1)[-1]
    expected = nodeops.compute_id(nodes[parent], segment)
    if expected != nid:
        print(f"error: a child {segment!r} of {parent} has the id {expected!r}", file=sys.stderr)
        return 2
    from agent import brief as llm, planner
    # the Spine: every ancestor's contract. The planner's prompt derives the
    # node's code globs from the container's layout invariants "shown in the
    # ancestor contracts" -- given nothing, it guessed them (and C had to
    # correct svc/src/stats/** to svc/src/svc/stats/**).
    from engine import graph
    spine = {a: _lean(nodes, a, root) for a in graph.spine(nodes, parent)}
    try:
        text = planner.draft_spec(intent, nid, parent, kind, spine,
                                  architecture=parser.load_architecture(root),
                                  capabilities=capability.build_registry(nodes),
                                  targets=_targets(nodes))
    except RuntimeError as exc:
        llm.discard_last()      # an unusable answer must not be found again
        print(f"P's answer could not be used: {exc}", file=sys.stderr)
        return 2
    path = Path(nodes[parent]["_dir"]) / segment / parser.SPEC_NAME
    return _write_spec(root, nodes, nid, text, path, actor="P", by=llm.planner_model(),
                       action="drafted", intent=intent)


def cmd_revise(root: str, nid: str, change: str) -> int:
    """P changes an existing SPEC.md per a change request, keeping what the
    request does not touch (status, code globs, waivers, requests)."""
    nodes = _load(root)
    if nid not in nodes:
        return _no_node(root, nid, " -- create it with `draft`")
    from agent import brief as llm, planner
    from engine import graph, nodes as nodeops
    path = Path(nodes[nid]["_path"])
    # the same view the draft had, plus who relies on this node: growing an
    # existing node is where additive-or-breaking is decided
    spine = {a: _lean(nodes, a, root) for a in graph.spine(nodes, nid)[:-1]}
    try:
        text, note = planner.revise_spec(path.read_text(encoding="utf-8"), change,
                                         architecture=parser.load_architecture(root),
                                         spine=spine,
                                         consumers=nodeops.dependents_of(nodes, nid),
                                         targets=_targets(nodes), with_note=True)
    except RuntimeError as exc:
        llm.discard_last()      # an unusable answer must not be found again
        print(f"P's answer could not be used: {exc}", file=sys.stderr)
        return 2
    return _write_spec(root, nodes, nid, text, path, actor="P", by=llm.planner_model(),
                       action="revised", intent=change, note=note)


def cmd_compact(root: str, nid: str, force: bool = False) -> int:
    """P says the same spec in fewer words (planner.compact_spec) and it is written
    like a revise -- unless a `provides` name went missing on the way: then nothing
    is written and the lost names are said (--force writes all the same)."""
    nodes = _load(root)
    if nid not in nodes:
        return _no_node(root, nid)
    from agent import brief as llm, planner
    from engine import graph
    path = Path(nodes[nid]["_path"])
    current = path.read_text(encoding="utf-8")
    spine = {a: _lean(nodes, a, root) for a in graph.spine(nodes, nid)[:-1]}
    try:
        text, note = planner.compact_spec(current, parser.load_architecture(root),
                                          spine=spine)
    except RuntimeError as exc:
        llm.discard_last()      # an unusable answer must not be found again
        print(f"P's answer could not be used: {exc}", file=sys.stderr)
        return 2
    lost = planner.lost_promises(current, text)
    if lost and not force:
        print(f"not written: compacting dropped {', '.join(lost)} from provides -- every "
              "promise must survive (--force writes it all the same)", file=sys.stderr)
        return 2
    print(f"{len(current.splitlines())} -> {len(text.splitlines())} lines")
    return _write_spec(root, nodes, nid, text, path, actor="P", by=llm.planner_model(),
                       action="compacted", intent="the same spec in fewer words", note=note)


def cmd_intents(root: str, nid: str | None) -> int:
    """The growth record: every intent a node (or the graph) was grown from."""
    from engine import intents
    entries = intents.history(root, nid)
    if nid is None:
        for node in sorted({e["node"] for e in entries}):
            print(f"{node}:")
            print("\n".join("  " + ln for ln in intents.format_history(
                [e for e in entries if e["node"] == node]).splitlines()))
        if not entries:
            print("(no recorded intent)")
    else:
        print(intents.format_history(entries))
    return 0


def cmd_code(root: str, nids: str | list[str], instruction: str | None) -> int:
    """C implements one node -- or a SLICE, several nodes one growth step changes
    together -- from one context bundle (engine/context.py), in the build root. C
    is a subagent: the first call writes its brief and stops with ASK; the
    second, when C has written its report, records the work and keeps the report
    in <root>/.sge/code/. A slice is one coder: coded node by node, every coder
    met the half-built state the next node was to finish and ran the whole suite
    again."""
    import time
    from agent import brief, coder
    from engine import context, lifecycle
    nids = [nids] if isinstance(nids, str) else list(dict.fromkeys(nids))
    nodes = _load(root)
    missing = [n for n in nids if n not in nodes]
    if missing:
        return _no_node(root, missing[0])
    name = "code-" + "+".join(nids)
    bundle = "" if brief.answered("coder", name) else \
        context.assemble(nodes, parser.load_architecture(root), nids, root)
    tests = "" if brief.answered("coder", name) else _slice_tests(nodes, root, nids)
    report = brief.ask_text("coder", name,
                            coder.task(bundle, nids, nodes, root, instruction, tests),
                            what=coder.REPORT)
    log = Path(root) / ".sge" / "code" / f"{'+'.join(nids)}-{time.strftime('%Y%m%dT%H%M%S')}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(report, encoding="utf-8")
    for nid in nids:
        lifecycle.log_autonomy(root, {"actor": "C", "by": brief.label("coder"),
                                      "action": "coded", "node": nid})
    print(report.rstrip())
    print(f"\nC finished; its report is in {log}")
    print("C's word is not the check: run `test` and `gate`.")
    return 0


def _slice_tests(nodes: dict, root: str, nids: list[str]) -> str:
    """The brief's section on the slice's tests: the test files that exercise its
    nodes (engine/attribution) and the command to run them with. C runs these,
    never the whole suite -- `test` runs that once, after C."""
    import testrun
    from agent import coder
    from engine import attribution
    try:
        by_node = attribution.attribute(nodes, root)
    except Exception:  # attribution is a refinement, never a blocker
        by_node = {}
    files = sorted({t for nid in nids for t in by_node.get(nid, ())})
    rel = []
    for t in files:
        try:
            rel.append(Path(t).resolve().relative_to(Path(root).resolve()).as_posix())
        except ValueError:
            rel.append(str(t))
    command = None
    for nid in nids:
        cmd = testrun.test_command(coder.build_root_for_node(nodes[nid], root), root)
        if cmd:
            command = " ".join(cmd)
            break
    return coder.tests_section(rel, command)


def cmd_code_affected(root: str, nid: str) -> int:
    """The node and whoever uses it -- its consumers by depends_on and the
    ancestors whose code imports it -- in the order to code them: what a node
    uses first (changeset.affected). It codes nothing itself: the intent author
    has them coded as one slice -- one `code` with all of them, one coder."""
    from engine import changeset
    nodes = _load(root)
    if nid not in nodes:
        return _no_node(root, nid)
    order = changeset.affected(nodes, root, nid)
    print("affected, in order: " + ", ".join(order))
    print("code them as one slice -- `code ROOT " + " ".join(order) + "` -- then `test` "
          "and `gate`.")
    return 0


def cmd_decide(root: str) -> int:
    """Under the delegation: H' decides every pending HARD change in its scope that E found
    migrated. The gate never does this; it stays offline."""
    nodes = _load(root)
    if not accepted.tracked(root):
        print("not tracked: nothing can be pending.")
        return 0
    reviewer = _h_prime()
    arch = parser.load_architecture(root)
    try:
        done = assist.delegated(nodes, root, lambda report, old, cur: reviewer.brief_hard_change(
            report, old, cur, architecture=arch))
    except ValueError as exc:
        print(str(exc))
        return 0
    except RuntimeError as exc:
        print(f"H' unavailable: {exc}", file=sys.stderr)
        return 2
    if not done:
        print("nothing to decide: no HARD change is pending.")
    for d in done:
        print(f"{d['action']:10} {d['node']}: {d['reason']}")
    return 0


def _test_setup(root: str, command: str | None, at: str, limit: int | None,
                report: str | None) -> int:
    """`test --command` / `--report`: record how the project runs its suite and
    where the run leaves its report. Runs nothing."""
    import testrun
    from engine import intents, testbase
    where = (Path(root) / at).resolve()
    if not where.is_dir():
        print(f"error: no directory {where}", file=sys.stderr)
        return 2
    if testbase.load(root) is not None and intents.author() != "H":
        print("error: a test base was measured with the recorded command "
              f"({testbase.path(root)}). The command and the base belong together: "
              "replacing either is H's.", file=sys.stderr)
        return 2
    try:
        if command is not None:
            key = testrun.record_command(root, where, command, limit)
            if report is None:
                testrun.forget_report(root, where)   # the old place was the old command's
        else:
            key = testrun.key(where, root)
        if report is not None:
            testrun.record_report(root, where, report)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if command is not None:
        print(f"recorded: `test` runs `{command.strip()}` at {key}"
              + (f", for at most {limit} s" if limit else "")
              + f" ({testrun.CONFIG})")
    if report is not None:
        print(f"recorded: the run's report is read from {report.strip()} at {key}")
    _, pattern, _ = testrun.with_report(where, root)
    if pattern is None:
        print("note: this command names no report, so a run can only be read from its "
              "exit code and no base can be measured. Have it write a JUnit XML report: "
              f"put `{testrun.REPORT_SLOT}` where the file name goes "
              f"(pytest: `--junitxml={testrun.REPORT_SLOT}`), or name the place with "
              "`--report PATH`.")
    return 0


def cmd_test(root: str, command: str | None = None, at: str = ".",
             limit: int | None = None, report: str | None = None,
             baseline: bool = False, by: str | None = None) -> int:
    """Run the project's tests at every build root and record them as evidence
    (what the cockpit's Run Tests does). This is what `migrated` is checked
    against, and what `verified` needs -- headless, nothing else records it.

    With --command (and --report) it runs nothing: it records the project's own
    test command for the build root `at` (.sge/test.json), the way the project
    runs its suite -- a manifest only says which tool -- and where the run
    leaves its JUnit report.

    A run streams its output and is stopped, and recorded as nothing, once it
    outlasts the timeout. Where it writes a report it is read from the report,
    test by test, against the test base (engine/testbase.py): green when the
    tests of the base ran and only those fail that failed in the base. With
    --baseline the run MEASURES that base, on the untouched tree."""
    import time
    import testrun
    from engine import intents, testbase, testreport
    if command is not None or report is not None:
        return _test_setup(root, command, at, limit, report)
    nodes = _load(root)
    roots = testrun.build_roots(nodes, root)
    if not roots:
        print("no build root with a recognised test command.")
        return 0
    actor = intents.author()
    base = testbase.load(root)
    state = ""
    if baseline:
        if base is not None and actor != "H":
            print(f"error: a test base exists ({testbase.path(root)}). Measuring it "
                  "again is H's: what fails in a new base is tolerated from then on.",
                  file=sys.stderr)
            return 2
        changed = testbase.tree_changes(root)
        if changed and actor != "H":
            shown = ", ".join(changed[:5]) + (f" (+{len(changed) - 5} more)"
                                              if len(changed) > 5 else "")
            print("error: the tree is not the adopted one any more -- changed: "
                  f"{shown}. A base is measured before anything changes; on a changed "
                  "tree it is H's to measure.", file=sys.stderr)
            return 2
        state = ("the adopted tree" if changed == [] else
                 "a tree the engine could not compare" if changed is None else
                 "a changed tree, on H's word")
        without = [str(r) for r in roots if testrun.with_report(r, root)[1] is None]
        if without:
            print(f"error: no report to measure from at {', '.join(without)}. Record a "
                  f"command that writes one: `test ROOT --command \"... "
                  f"{testrun.REPORT_SLOT} ...\"`, or its place with `--report`.",
                  file=sys.stderr)
            return 2
    limit = limit or testrun.timeout(root)
    failed = stopped = False
    measured: dict[str, dict] = {}
    for build_root in roots:
        cmd, pattern, own = testrun.with_report(build_root, root)
        key = testrun.key(build_root, root)
        shown = " ".join(testrun.test_command(build_root, root))
        if testrun.recorded_command(build_root, root) is None:
            print(f"(no recorded test command for {build_root}: running the manifest's "
                  f"default. If the project runs its suite another way -- in parallel, "
                  f"without coverage -- record that once: `test ROOT --command \"...\"`)")
        testrun.clear_report(pattern, own)
        print(f"running `{shown}` in {build_root} (stopped after {limit} s)", flush=True)
        started, since = testrun.now(), time.time()
        code, tail = testrun.run_bounded(cmd, build_root, limit)
        if code is None:
            stopped = True
            print(f"TIMEOUT  {build_root}  ({shown}): stopped after {limit} s; "
                  "nothing recorded. Record a faster command (`test ROOT --command`) "
                  "or a longer limit (`--timeout`).")
            continue
        results = testrun.read_report(pattern, own, since)
        detail: list[str] = []
        if baseline:
            passed = bool(results)
            if passed:
                measured[key] = testbase.root_record(shown, results,
                                                     testbase.files(root, build_root))
                count = {st: sum(1 for v in results.values() if v == st)
                         for st in (testreport.PASS, testreport.FAIL, testreport.SKIP)}
                tail = (f"{len(results)} test(s) measured -- {count['pass']} pass, "
                        f"{count['fail']} fail, {count['skip']} skipped")
                red = sorted(t for t, v in results.items() if v == testreport.FAIL)
                if red:
                    detail = [f"      {len(red)} fail on this tree and are tolerated "
                              "from now on:"] + [f"        {t}" for t in red[:testbase.CAP]]
            else:
                tail = "the run wrote no report: nothing measured"
        else:
            passed, summary, detail = testrun.verdict(root, build_root, code, results, shown)
            tail = summary or tail
        failed |= not passed
        covered = testrun.record(nodes, root, build_root, passed, shown, started)
        label = "BASE" if baseline and passed else "PASS" if passed else "FAIL"
        print(f"{label}  {build_root}  ({shown}): {tail}")
        for line in detail:
            print(line)
        print(f"      evidence recorded for: {', '.join(covered) or '(no node)'}")
    if baseline and measured and not (failed or stopped):
        mark = testbase.stamp(by or getpass.getuser(), state, root)
        mark["actor"] = actor
        testbase.save(root, {"version": 1, "measured": mark, "roots": measured})
        print(f"test base written: {testbase.path(root)} (measured on {state})")
    return 3 if stopped else (1 if failed else 0)


def cmd_manuals(root: str) -> int:
    """Re-render AGENTS.md and ORCHESTRATOR.md for this project from the method's
    templates -- after the templates changed, or the container did. The manuals
    are generated: an edit to them is lost here, which is why it belongs in the
    template."""
    import groundwork
    try:
        written = groundwork.write_manuals(root)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for name, state in written:
        print(f"{name}: {state}")
    return 0


def cmd_rename(root: str, node_id: str, new: str, by: str | None) -> int:
    """Rename a node and its subtree (engine/nodes.rename_node): every field that
    names it follows, its SPEC.md files move, its code stays where it is."""
    import getpass
    from engine import nodes as nodeops
    try:
        result = nodeops.rename_node(root, node_id, new, _load(root),
                                     by=by or getpass.getuser())
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(nodeops.rename_text(result))
    return 0


def cmd_find(root: str, query: str) -> int:
    """Words in GOAL.md, ARCHITECTURE.md and every SPEC.md -- the cockpit's Find in
    Specs: one `where:line: text` per hit. 0 when found, 1 when not."""
    from engine import search
    hits = search.find(root, _load(root), query)
    for hit in hits:
        print(f"{hit['where']}:{hit['line']}: {hit['text']}")
    return 0 if hits else 1


def cmd_check(root: str, task: str | None) -> int:
    """Does the project meet its goal, as it stands? E runs the tests and the gate,
    and on a green floor H' checks the result against GOAL.md -- no round, no
    file changed (rounds.check). 0 only for `done`."""
    import rounds
    path = Path(task) if task else Path(root) / "GOAL.md"
    if not path.is_file():
        print(f"no goal to check against: {path} does not exist", file=sys.stderr)
        return 2
    import time
    start = time.monotonic()

    def progress(step: str) -> None:            # it takes a while; say what it is doing
        n = rounds.CHECK_STEPS.index(step) + 1
        print(f"[{n}/{len(rounds.CHECK_STEPS)}] {step} ...  "
              f"({time.monotonic() - start:.0f}s)", file=sys.stderr, flush=True)
    result = rounds.check(str(Path(root).resolve()), path.read_text(encoding="utf-8"),
                          progress=progress)
    print(rounds.check_text(result))
    return 0 if result["verdict"] == "done" else 1


def cmd_round(root: str, task: str | None, n: int, of: int, unsupervised: bool,
              blocked: str | None, start: bool = False) -> int:
    """How round N of a run ended (rounds.round_check): E measures the floor, H'
    -- in an unsupervised run -- answers in H's place, H' checks the goal on a
    green floor, and the rule decides. Prints the round, then either what the
    intent author has to do next or how the run ended. 0 when the run is `done`,
    1 for any other end, 4 when the intent author goes back to work.

    `--start`, before the first round's work: is the project ready for a run
    (rounds.blockers), and from where does H's review of this run count?"""
    import rounds
    root = str(Path(root).resolve())
    path = Path(task) if task else Path(root) / "GOAL.md"
    missing = rounds.blockers(root, path, unsupervised=unsupervised)
    if missing:
        print("not ready for a run:\n" + "\n".join(f"  {m}" for m in missing),
              file=sys.stderr)
        return 2
    if start:
        rounds.start(root)
        print(f"ready: round 1 of at most {of}"
              + (", unsupervised (H' answers in H's place, between rounds)"
                 if unsupervised else "") + f". The goal is {path}.")
        return 0
    result = rounds.round_check(root, path.read_text(encoding="utf-8"), n, of,
                                unsupervised=unsupervised, blocked=blocked)
    step = result["step"]
    if step["next"] == "resume":
        print(result["text"])
        print("\nNEXT -- the run is not over:\n" + result["resume"])
        return 4
    closing = rounds.after(root)      # may ask H' once more: then nothing is printed yet
    print(result["text"])
    print(f"\nRUN {step['outcome'].upper()} after {n} round(s): {step['why']}")
    for line in result["review"]:
        print(f"review    {line}   (H' decided it in H's place -- H accepts or rejects)")
    for line in closing:
        print(f"after     {line}")
    # the rule counts the QUESTIONS the work rests on; a pending HARD change or a
    # requested waiver is a decision about work already done -- it ends no run,
    # but it is H's all the same, and the run's last word must not hide it
    from engine import inbox
    waits = inbox.pending(_load(root), root)
    for it in waits:
        print(f"pending   {it['type']:8} {it['node']} -> {it['subject']}")
    if waits:
        print(f"{len(waits)} item(s) wait for H's decision (`pending` shows them in full).")
    return 0 if step["outcome"] == "done" else 1


def cmd_extend(root: str, must: list[str], always: list[str]) -> int:
    """What a met goal could become next. Without --must: P proposes three to
    five steps (extend.suggest) -- it proposes, H picks. With --must (and
    --always): those lines are appended to GOAL.md; the old statements stay, so
    the next run is measured against the whole goal (extend.apply)."""
    import extend
    from agent import planner
    if must or always:
        path = extend.apply(root, extend.Chosen(must_do=must, always=always))
        print(f"extended {path}: +{len(must)} under 'What it must do', "
              f"+{len(always)} under 'What must always be true'")
        return 0
    proposals = extend.suggest(root, planner)
    if not proposals:
        from agent import brief
        brief.discard_last()    # so the next `extend` asks again
        print("P had no usable proposal. Run it again to ask anew.")
        return 1
    for i, item in enumerate(proposals, 1):
        print(f"{i}. {item['title']}" + (f"  --  {item['why']}" if item["why"] else ""))
        for line in item["must_do"]:
            print(f"     must    {line}")
        for line in item["always"]:
            print(f"     always  {line}")
    return 0


def cmd_answer(root: str, kind: str, node: str, action: str, index: int | None,
               by: str | None, expires: str | None, record: bool) -> int:
    """H answers a requested waiver or a decision request -- what the cockpit's
    Requests window does, through the same engine/inbox calls. (A pending HARD
    change is answered with `accept` / `reject`.) It is H's act: an agent runs
    it only with H's answer in hand, never on its own judgment."""
    from engine import decisions, inbox
    nodes = _load(root)
    try:
        if kind == "waiver":
            if action == "grant":
                if not expires:
                    raise ValueError("a grant needs --expires YYYY-MM-DD")
                inbox.grant_waiver(nodes, node, by or getpass.getuser(), expires)
                print(f"granted the waiver on {node} until {expires}, owned by "
                      f"{by or getpass.getuser()}.")
            elif action == "reject":
                inbox.reject_waiver(nodes, node)
                print(f"rejected the waiver on {node}: it has to meet the rule.")
            else:
                raise ValueError("a waiver is answered with grant or reject")
            return 0
        requests = decisions.requests_of(nodes.get(node) or {})
        if index is None or not 0 <= index < len(requests):
            raise ValueError(f"{node} has no decision request #{index} "
                             f"(see `pending`; it has {len(requests)})")
        proposal = str(requests[index].get("proposal", "")).strip()
        if action == "accept":
            inbox.accept_decision(nodes, root, node, index, proposal)
            print(f"accepted: recorded as an ADR in ARCHITECTURE.md -- {proposal}")
        elif action == "resolved":
            inbox.resolve_decision(nodes, node, index, proposal)
            print(f"resolved: the request of {node} is removed (you changed its target).")
        elif action == "reject":
            inbox.reject_decision(nodes, root, node, index, proposal, record=record)
            print(f"rejected the request of {node}"
                  + (", recorded as an ADR." if record else "."))
        else:
            raise ValueError("a decision request is answered with accept, resolved "
                             "or reject")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_delegate(root: str, state: str | None, by: str | None) -> int:
    """Show the delegation, or -- H's act -- turn it on or off."""
    if state is None:
        on = autonomy.delegated(root)
        print(f"delegation {'on' if on else 'off'}: "
              + ("H' may accept pending HARD changes in its scope (decide)"
                 if on else "pending HARD changes are H's"))
        return 0
    on = state == "on"
    autonomy.set_delegation(root, on, by=by or getpass.getuser())
    print(f"delegation turned {state} by {by or getpass.getuser()}.")
    return 0


def cmd_roles(root: str, pairs: list[str], clear: bool) -> int:
    """Which model H asked the harness for, per role -- so the audit log can say
    it. `roles ROOT planner=fable reviewer=opus` records it, `--clear` that none
    was named, and without either it shows what is recorded. The engine starts
    no model with this: it is what was ASKED for, noted beside the role."""
    from agent import brief
    if pairs or clear:
        models = {}
        for pair in pairs:
            role, sep, model = pair.partition("=")
            if not sep or not role.strip() or not model.strip():
                print(f"error: {pair!r} is not role=model", file=sys.stderr)
                return 2
            models[role.strip()] = model.strip()
        try:
            brief.ask_for(root, models)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    asked = brief.asked_for(root)
    for role in brief.ROLES:
        print(f"{role:9} {asked.get(role) or '(not named: its definition, or the session, decides)'}")
    return 0


def cmd_archetypes() -> int:
    """The stacks a floor can be laid for: `init --archetype KEY` (layouts.py)."""
    import layouts
    for key, label in layouts.labels():
        print(f"{key:22} {label}")
    return 0


def cmd_init(root: str, system_id: str, container: str, archetype: str, purpose: str,
             invariants: list[str], by: str | None, behaviours: list[str],
             always: list[str], out_of_scope: list[str], like: str | None = None) -> int:
    """Lay the floor of a NEW project (groundwork.py): the root, one container
    with its layout and build manifest, the invariants, and the accepted state.
    The guided version is the cockpit's; this one takes the answers as flags, so
    it scripts and so the steps have a door that needs no window. With `like`, the
    answers are those recorded when OLD's floor was laid, and GOAL.md is OLD's."""
    import groundwork
    if like:
        try:
            actions = groundwork.like(like, by=by)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    elif not (system_id and container):
        print("error: --id and --container are needed (or --like OLD)", file=sys.stderr)
        return 2
    else:
        lines = list(groundwork.DEFAULT_INVARIANTS) + list(invariants or [])
        actions = groundwork.plan({"system_id": system_id, "purpose": purpose,
                                   "container": container, "archetype": archetype,
                                   "invariants": lines, "by": by or getpass.getuser(),
                                   "behaviours": "\n".join(behaviours),
                                   "always": "\n".join(always),
                                   "out_of_scope": "\n".join(out_of_scope)})
    try:
        for said in groundwork.apply(root, actions):
            print(said)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    goal = (Path(root) / "GOAL.md").is_file()
    print("\nThe floor is laid, and the manuals name this project. What grows on it "
          "is not this command's business:\n"
          + ("  a run      -> read GOAL.md once more, then /sge:run in your agent harness"
             if goal else
             "  a run      -> write GOAL.md next to the root, then /sge:run"))
    return 0


def cmd_adopt(root: str, system_id: str | None, exclude: list[str], dry_run: bool,
              by: str | None) -> int:
    """Bring an existing codebase under the graph (engine/adoption.py): one node
    per directory that holds source files, `depends_on` from the imports, and a
    baseline -- today's tests and the names nodes use of each other -- as the
    contract. No model is asked and no intent is invented; from here on, what
    the baseline holds changes only with a contract revision."""
    from engine import adoption, gate
    try:
        the_plan = adoption.plan(root, system_id=system_id, exclude=exclude)
    except adoption.AdoptionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    nodes = the_plan["nodes"]
    print(f"adopt {the_plan['root']}: {the_plan['files']} source file(s) "
          f"({', '.join(the_plan['extensions'])}) -> {len(nodes)} node(s)")
    for doc in the_plan["documents"]:
        print(f"  {doc}: a document, not a node -- named in the root's `excluded`")
    for merge in the_plan["merges"]:
        print(f"  merged into {merge['into']}: {', '.join(d or '.' for d in merge['directories'])} "
              "(they import each other; a dependency cycle is one unit)")
    for n in nodes:
        deps = f"  -> {', '.join(n['depends_on'])}" if n["depends_on"] else ""
        print(f"  {n['kind']:9} {n['id']:40} {n['files']:4} file(s){deps}")
    if dry_run:
        print("dry run: nothing written")
        return 0
    counts = adoption.apply(root, the_plan, by=by or getpass.getuser())
    print(f"written: {counts['nodes']} SPEC.md, baseline of {counts['tests']} test "
          f"function(s) and {counts['surface']} used name(s) (.sge/adoption.json), "
          "accepted state started")
    import groundwork
    try:
        for line in groundwork.adopted_floor(root):
            print(f"  {line}")
    except (FileNotFoundError, ValueError) as exc:
        print(f"the manuals could not be rendered: {exc}", file=sys.stderr)
    import testrun
    for build_root in testrun.build_roots(_load(root), root):
        if testrun.recorded_command(build_root, root) is None:
            print(f"tests at {build_root}: `{' '.join(testrun.test_command(build_root))}`, "
                  "the manifest's default -- record how the project runs its suite: "
                  "`test ROOT --command \"...\"`")
    print("test base: not measured -- `test ROOT --baseline` runs the suite once, now "
          "that nothing has changed, and keeps which tests there are and which fail")
    result = gate.run(_load(root), root)
    print(f"gate: {'BLOCK' if result['blocked'] else 'PASS'}"
          + ("  (run `gate` for the report)" if result["blocked"] else ""))
    if not result["blocked"]:
        print("next: say what it should do -- `extend ROOT --must \"...\"` (/sge:extend) -- "
              "then a run (/sge:run)")
    return 1 if result["blocked"] else 0


def cmd_duplicates(root: str) -> int:
    """Advisory: surface probable duplicate capabilities (lexical, never blocks)."""
    dups = capability.duplicates(_load(root), root)
    if not dups:
        print("no probable duplicate capabilities found.")
        return 0
    print(f"probable duplicate capabilities: {len(dups)}")
    for d in dups:
        print(f"  [{d['confidence'].upper()} {d['score']:.2f}] {d['a']} ~ {d['b']}")
        for r in d["reasons"]:
            print(f"      - {r}")
    return 0


def cmd_index(root: str) -> int:
    """Generate project.index.json (spec graph + capabilities + edges + evidence)."""
    path = index_mod.write_index(root)
    print(f"wrote {path}")
    return 0


def _find_git_dir(root: Path) -> Path | None:
    """Nearest ancestor containing a `.git` directory (a normal, non-worktree repo)."""
    for base in [root, *root.parents]:
        git = base / ".git"
        if git.is_dir():
            return git
    return None


def cmd_install_hook(root: str, force: bool = False) -> int:
    root_abs = Path(root).resolve()
    git_dir = _find_git_dir(root_abs)
    if git_dir is None:
        print(f"error: no git repository found at or above {root_abs}", file=sys.stderr)
        print("       run 'git init' there first.", file=sys.stderr)
        return 2
    hooks = git_dir / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "pre-commit"
    if hook.exists() and HOOK_MARKER not in hook.read_text(encoding="utf-8", errors="ignore") \
            and not force:
        print(f"error: {hook} exists and is not ours. Re-run with --force to overwrite.",
              file=sys.stderr)
        return 2
    script = (
        "#!/bin/sh\n"
        f"{HOOK_MARKER}\n"
        "# Auto-generated. Refuses a commit when spec and code have drifted.\n"
        f'exec uv run --project "{_HERE}" python "{_HERE / "cli.py"}" gate "{root_abs}"\n'
    )
    hook.write_text(script, encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"installed pre-commit gate: {hook}")
    print(f"  -> runs: cli.py gate {root_abs}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one command. A command that needs a role's answer first stops with
    `ASK <role> <brief>` and exit code 3 (agent/brief.py); run it again once a
    fresh agent of that role has answered."""
    import shlex
    from agent import brief
    try:
        return _main(argv)
    except brief.Ask as ask:
        again = " ".join(shlex.quote(a) for a in (sys.argv[1:] if argv is None else argv))
        print(f"ASK {ask.role} {ask.path}")
        if ask.why:
            print(f"  ({ask.why})")
        print(f"  Have a FRESH {ask.role} agent answer it -- its whole prompt is:\n"
              f"      Read {ask.path} and do what it says.\n"
              f"  It writes its answer to {ask.answer}\n"
              f"  THEN run the same command again:  {again}")
        return 3


def _main(argv: list[str] | None = None) -> int:
    from agent import brief
    p = argparse.ArgumentParser(prog="spec", description="Spec Growth Engine gate")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "drift", "gate", "duplicates", "index"):
        sp = sub.add_parser(name)
        sp.add_argument("root", nargs="?", default=".")
    sub.add_parser("archetypes")
    sp = sub.add_parser("adopt")
    sp.add_argument("root")
    sp.add_argument("--id", dest="system_id", help="the root node's id (default: the directory's name)")
    sp.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                    help="files left outside the graph, as the root's `excluded`")
    sp.add_argument("--dry-run", action="store_true", help="show the graph, write nothing")
    sp.add_argument("--by", help="who adopts (default: the login name)")
    sp = sub.add_parser("roles")
    sp.add_argument("root")
    sp.add_argument("pairs", nargs="*", metavar="ROLE=MODEL",
                    help="planner | coder | reviewer = the model H asked for")
    sp.add_argument("--clear", action="store_true", help="no model was named")
    sp = sub.add_parser("init")
    sp.add_argument("root")
    sp.add_argument("--id", dest="system_id", help="the root node's id")
    sp.add_argument("--container", help="the first container's name")
    sp.add_argument("--like", metavar="OLD",
                    help="lay the floor OLD was laid with: its recorded answers, and "
                         "its GOAL.md as it reads now")
    sp.add_argument("--archetype", default="python-uv-src",
                    help="code layout + build manifest (cockpit/layouts.py)")
    sp.add_argument("--purpose", default="", help="one or two sentences: what this is")
    sp.add_argument("--invariant", dest="invariants", action="append", default=[],
                    help="one line that holds everywhere; repeatable (the four "
                         "defaults are always written)")
    sp.add_argument("--by", help="who laid it (default: the login name)")
    sp.add_argument("--does", dest="behaviours", action="append", default=[],
                    help="a behaviour the system must have; repeatable. Giving any "
                         "of these (or --always) also writes GOAL.md, the goal a run "
                         "is measured against")
    sp.add_argument("--always", action="append", default=[],
                    help="something that must hold across all behaviours; repeatable")
    sp.add_argument("--not-this", dest="out_of_scope", action="append", default=[],
                    help="out of scope: what nobody should grow; repeatable")
    sp = sub.add_parser("manuals")
    sp.add_argument("root")
    sp = sub.add_parser("find")
    sp.add_argument("root")
    sp.add_argument("query", help="words to find, case ignored")
    sp = sub.add_parser("compact")
    sp.add_argument("root")
    sp.add_argument("id")
    sp.add_argument("--force", action="store_true",
                    help="write even if a provides name went missing")
    sp = sub.add_parser("rename")
    sp.add_argument("root")
    sp.add_argument("id", help="the node to rename")
    sp.add_argument("new", help="its new LAST id part (or the whole new id)")
    sp.add_argument("--by", help="who renames it (default: the OS user)")
    sp = sub.add_parser("check")
    sp.add_argument("root")
    sp.add_argument("--task", help="the goal (default: ROOT/GOAL.md)")
    sp = sub.add_parser("answer")
    sp.add_argument("root")
    sp.add_argument("kind", choices=("waiver", "decision"))
    sp.add_argument("node")
    sp.add_argument("action", choices=("grant", "accept", "resolved", "reject"))
    sp.add_argument("--index", type=int, help="which decision request (see `pending`)")
    sp.add_argument("--by", help="who answers (default: the login name)")
    sp.add_argument("--expires", help="a granted waiver's end, YYYY-MM-DD")
    sp.add_argument("--no-record", dest="record", action="store_false",
                    help="reject a decision request without an ADR")
    sp = sub.add_parser("round")
    sp.add_argument("root")
    sp.add_argument("--n", type=int, help="which round just ended, from 1")
    sp.add_argument("--start", action="store_true",
                    help="before the first round: is the project ready for a run?")
    sp.add_argument("--of", type=int, default=5, help="rounds at most (default 5)")
    sp.add_argument("--task", help="the goal (default: ROOT/GOAL.md)")
    sp.add_argument("--unsupervised", action="store_true",
                    help="H' answers decision requests between rounds, in H's place "
                         "(needs the delegation on)")
    sp.add_argument("--blocked", metavar="WHY",
                    help="the intent author says it cannot go on, and why")
    sp = sub.add_parser("extend")
    sp.add_argument("root")
    sp.add_argument("--must", action="append", default=[],
                    help="a behaviour to add under 'What it must do' (repeatable)")
    sp.add_argument("--always", action="append", default=[],
                    help="a line to add under 'What must always be true' (repeatable)")
    sp = sub.add_parser("install-hook")
    sp.add_argument("root", nargs="?", default=".")
    sp.add_argument("--force", action="store_true")
    sp = sub.add_parser("pending")
    sp.add_argument("root", nargs="?", default=".")
    sp = sub.add_parser("accept")
    sp.add_argument("root")
    sp.add_argument("ids", nargs="*", help="node ids, or ARCHITECTURE.md")
    sp.add_argument("--all", dest="all_", action="store_true",
                    help="accept the whole current graph (how a project starts tracking)")
    sp.add_argument("--by", help="who accepts (default: the login name)")
    sp = sub.add_parser("reject")
    sp.add_argument("root")
    sp.add_argument("ids", nargs="*", help="node ids, or ARCHITECTURE.md")
    sp.add_argument("--reason", required=True,
                    help="why -- the agent reads it in the gate's HARD error")
    sp.add_argument("--by", help="who rejects (default: the login name)")
    sp = sub.add_parser("prepare")
    sp.add_argument("root", nargs="?", default=".")
    sp = sub.add_parser("decide")
    sp.add_argument("root", nargs="?", default=".")
    sp = sub.add_parser("test")
    sp.add_argument("root", nargs="?", default=".")
    sp.add_argument("--command", help="record the project's own test command "
                    "(runs nothing); one command, no shell")
    sp.add_argument("--at", default=".", help="with --command: the build root it is "
                    "for, relative to ROOT (default: ROOT)")
    sp.add_argument("--timeout", type=int, help="seconds a run may take (with "
                    "--command: recorded)")
    sp.add_argument("--report", help="record where the command leaves its JUnit XML "
                    "report: a path or glob, relative to the build root (runs nothing)")
    sp.add_argument("--baseline", action="store_true",
                    help="measure the test base: run the suite on the untouched tree "
                    "and keep which tests there are and which fail")
    sp.add_argument("--by", help="with --baseline: who measures (default: the login name)")
    sp = sub.add_parser("draft")
    sp.add_argument("root")
    sp.add_argument("id")
    sp.add_argument("--parent", required=True)
    sp.add_argument("--kind", default="component", choices=("component", "container"))
    sp.add_argument("--intent", required=True, help="what the node is for, with examples")
    sp = sub.add_parser("revise")
    sp.add_argument("root")
    sp.add_argument("id")
    sp.add_argument("--change", required=True, help="what to change in the spec, and why")
    sp = sub.add_parser("intents")
    sp.add_argument("root")
    sp.add_argument("id", nargs="?")
    sp = sub.add_parser("code")
    sp.add_argument("root")
    sp.add_argument("id", nargs="+",
                    help="the node -- or every node of a slice: one coder builds them together")
    sp.add_argument("--instruction", help="a note for C beyond the spec")
    sp.add_argument("--affected", action="store_true",
                    help="the node AND whoever uses it: the order to code them in "
                         "(changeset.affected)")
    sp = sub.add_parser("delegate")
    sp.add_argument("root")
    sp.add_argument("state", nargs="?", choices=("on", "off"))
    sp.add_argument("--by", help="who sets it (default: the login name)")

    args = p.parse_args(argv)
    brief.use(getattr(args, "root", None) or ".")
    if args.cmd == "validate":
        return cmd_validate(args.root)
    if args.cmd == "drift":
        return cmd_drift(args.root)
    if args.cmd == "gate":
        return cmd_gate(args.root)
    if args.cmd == "duplicates":
        return cmd_duplicates(args.root)
    if args.cmd == "index":
        return cmd_index(args.root)
    if args.cmd == "adopt":
        return cmd_adopt(args.root, args.system_id, args.exclude, args.dry_run, args.by)
    if args.cmd == "archetypes":
        return cmd_archetypes()
    if args.cmd == "roles":
        return cmd_roles(args.root, args.pairs, args.clear)
    if args.cmd == "init":
        return cmd_init(args.root, args.system_id, args.container, args.archetype,
                        args.purpose, args.invariants, args.by, args.behaviours,
                        args.always, args.out_of_scope, like=args.like)
    if args.cmd == "manuals":
        return cmd_manuals(args.root)
    if args.cmd == "find":
        return cmd_find(args.root, args.query)
    if args.cmd == "compact":
        return cmd_compact(args.root, args.id, args.force)
    if args.cmd == "rename":
        return cmd_rename(args.root, args.id, args.new, args.by)
    if args.cmd == "check":
        return cmd_check(args.root, args.task)
    if args.cmd == "answer":
        return cmd_answer(args.root, args.kind, args.node, args.action, args.index,
                          args.by, args.expires, args.record)
    if args.cmd == "round":
        if args.of < 1 or (not args.start and (args.n or 0) < 1):
            print("error: say which round ended (--n, from 1) or --start; --of is at "
                  "least 1", file=sys.stderr)
            return 2
        return cmd_round(args.root, args.task, args.n or 0, args.of, args.unsupervised,
                         args.blocked, args.start)
    if args.cmd == "extend":
        return cmd_extend(args.root, args.must, args.always)
    if args.cmd == "install-hook":
        return cmd_install_hook(args.root, args.force)
    if args.cmd == "pending":
        return cmd_pending(args.root)
    if args.cmd == "accept":
        return cmd_accept(args.root, args.ids, args.all_, args.by)
    if args.cmd == "reject":
        return cmd_reject(args.root, args.ids, args.reason, args.by)
    if args.cmd == "prepare":
        return cmd_prepare(args.root)
    if args.cmd == "decide":
        return cmd_decide(args.root)
    if args.cmd == "test":
        return cmd_test(args.root, args.command, args.at, args.timeout, args.report,
                        args.baseline, args.by)
    if args.cmd == "delegate":
        return cmd_delegate(args.root, args.state, args.by)
    if args.cmd == "draft":
        return cmd_draft(args.root, args.id, args.parent, args.kind, args.intent)
    if args.cmd == "revise":
        return cmd_revise(args.root, args.id, args.change)
    if args.cmd == "code":
        if args.affected:
            if len(args.id) != 1:
                print("error: --affected takes one node", file=sys.stderr)
                return 2
            return cmd_code_affected(args.root, args.id[0])
        return cmd_code(args.root, args.id, args.instruction)
    if args.cmd == "intents":
        return cmd_intents(args.root, args.id)
    return 2  # pragma: no cover


if __name__ == "__main__":
    sys.exit(main())
