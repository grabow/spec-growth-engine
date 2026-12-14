"""The context assembler: Context(N), the scoped bundle for the coding agent.

Context(N) = ARCHITECTURE.md
           + SpineContracts(root -> N)
           + N.fullSpec
           + Contracts(deps(N))      (one hop, contract only)
           + OwnCode(N)

A SLICE -- several nodes one growth step changes together -- gets one bundle:
the Spine of all of them, each target's full spec and code, and the contracts of
what they use outside the slice. One coder builds it in one go: coded node by
node, each coder met the half-built state the next node was to finish, and ran
the whole suite again.

Output is plain ASCII text (no markdown rendering needed).
"""
from __future__ import annotations

import glob
import re
from pathlib import Path

import yaml

from . import graph
from .evidence import EXCLUDED_DIRS, resolve_node_files

_MAX_CODE_FILES = 20
# Past this many lines a node's code is named, not copied: an adopted node can
# own thousands of lines, and a 1 MB brief is read with grep anyway.
_MAX_INLINE_LINES = 1500
# A `provides` entry that only names a symbol (`path::name`) and says nothing
# about it -- what adoption writes for every name another node uses. Past this
# many of them a contract shown for context lists them by count, not one by one.
_BARE = re.compile(r"^[^\s:]+::\S+$")
_MAX_BARE = 40


def _yaml(obj) -> str:
    # allow_unicode=False keeps the bundle strictly ASCII.
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=False).rstrip()


def bare_names(contract) -> list[str]:
    """The `provides` entries of a contract that only name a symbol."""
    provides = contract.get("provides") if isinstance(contract, dict) else None
    return [p for p in provides or [] if isinstance(p, str) and _BARE.match(p.strip())]


def held_back(contract) -> bool:
    """True when a contract carries so many bare names that a brief lists them
    by count (lean_contract)."""
    return len(bare_names(contract)) > _MAX_BARE


def lean_contract(contract, where: str = "its SPEC.md"):
    """The contract as a brief shows it: past _MAX_BARE bare names, those are
    replaced by one line that counts them and says where they are; every entry
    that says something stays. Anything else is returned as it is."""
    if not held_back(contract):
        return contract
    bare = set(bare_names(contract))
    out = dict(contract)
    out["provides"] = [p for p in contract["provides"] if p not in bare] + [
        f"(and {len(bare)} more names other code uses, each only `file::name` -- "
        f"listed in {where})"]
    return out


# Keys kept in an ancestor's short-form contract (a descendant only needs to know
# what the ancestor promises and which invariants it must preserve).
_SHORT_KEYS = ["purpose", "provides", "invariants"]


def _short_contract(contract, where: str = "its SPEC.md"):
    if not isinstance(contract, dict):
        return contract
    short = {k: contract[k] for k in _SHORT_KEYS if k in contract}
    return lean_contract(short, where) if short else {"note": "no provides/invariants declared"}


def _rel(path: str, project_root: str) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(project_root).resolve()))
    except ValueError:
        return path


def _spec_rel(node: dict, project_root: str) -> str:
    return _rel(node["_path"], project_root) if node.get("_path") else "its SPEC.md"


def assemble(nodes: dict[str, dict], arch_md: str, target: str | list[str],
             project_root: str) -> str:
    targets = [target] if isinstance(target, str) else list(dict.fromkeys(target))
    unknown = [t for t in targets if t not in nodes]
    if unknown:
        return f"# ERROR\nUnknown node: {', '.join(unknown)}"
    out: list[str] = []

    # 1. ARCHITECTURE.md - global invariants (apply to every node)
    out.append("# ARCHITECTURE.md (global invariants, apply to every node)")
    out.append(arch_md.strip() or "(none)")

    # 2. Ancestor contracts - SHORT form (Spine, root -> ... -> parent), once
    #    for the whole slice
    ancestors: list[str] = []
    for t in targets:
        for a in graph.spine(nodes, t)[:-1]:
            if a not in ancestors and a not in targets:
                ancestors.append(a)
    ancestors.sort(key=lambda a: len(graph.spine(nodes, a)))
    out.append("\n# Ancestor contracts (Spine, short form)")
    if ancestors:
        for nid in ancestors:
            kind = nodes[nid].get("kind", "?")
            out.append(f"## {nid}  [{kind}]")
            out.append(_yaml({"contract": _short_contract(
                nodes[nid].get("contract", {}), _spec_rel(nodes[nid], project_root))}))
    else:
        out.append("(target is the root)")

    if len(targets) > 1:
        out.append("\n# The slice: " + ", ".join(targets))
        out.append("These nodes change together in this step. Implement them together, "
                   "each in its own files; what one provides, the others use.")

    for t in targets:
        n = nodes[t]
        # 3. Target SPEC - FULL (a long run of bare names is counted, not copied)
        out.append(f"\n# Target node: {t} (full spec)")
        spec = {k: v for k, v in n.items() if not k.startswith("_")}
        if isinstance(spec.get("contract"), dict):
            spec["contract"] = lean_contract(spec["contract"], _spec_rel(n, project_root))
        out.append(_yaml(spec))
        if n.get("_body"):
            out.append(n["_body"].strip())

        # 4. Own code
        files = _own_code(n, project_root, _carved_out(nodes, t, project_root))
        out.append(f"\n# Own code of {t}" if len(targets) > 1 else "\n# Own code")
        out.extend(_code_section(files, project_root))

    # 5. Dependency contracts - one hop, contract only, outside the slice
    deps: list[str] = []
    for t in targets:
        for d in nodes[t].get("depends_on") or []:
            if isinstance(d, str) and d not in deps and d not in targets:
                deps.append(d)
    out.append("\n# Dependency contracts (one hop, contract only)")
    if deps:
        for dep in deps:
            target_node = nodes.get(dep) or {}
            contract = target_node.get("contract", "(missing contract)")
            out.append(f"## {dep}")
            out.append(_yaml({"contract": lean_contract(
                contract, _spec_rel(target_node, project_root))}))
    else:
        out.append("(none)")

    return "\n".join(out)


def _lines(path: str) -> int:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def _code_section(files: list[str], project_root: str) -> list[str]:
    """The node's code: copied in when it is small, else named with its size --
    C reads what the task needs."""
    if not files:
        return ["(none yet)"]
    sizes = {f: _lines(f) for f in files}
    if len(files) > _MAX_CODE_FILES or sum(sizes.values()) > _MAX_INLINE_LINES:
        return [f"({len(files)} files, {sum(sizes.values())} lines -- too much to copy "
                "here. Read what the task needs; the files are:)"] + [
            f"  {_rel(f, project_root)}  ({sizes[f]} lines)" for f in files]
    out: list[str] = []
    for f in files:
        out.append(f"--- {f} ---")
        try:
            # errors="replace": C reads this bundle, not a parser. A byte
            # that is not UTF-8 is a strange character in one line, never a
            # crash -- run 07 died here on a .pyc a code glob had caught.
            out.append(Path(f).read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            out.append(f"(could not read: {exc})")
    return out


def _carved_out(nodes: dict[str, dict], nid: str, project_root: str) -> set[str]:
    """The files a descendant of `nid` owns: on one ownership line the most
    specific owner wins (evidence.ownership_map), so they are not `nid`'s own
    code, whatever its glob says."""
    return {f for d in nodes if d != nid and nid in graph.spine(nodes, d)
            for f in resolve_node_files(nodes[d], project_root)}


def _own_code(node: dict, project_root: str, carved: set[str] = frozenset()) -> list[str]:
    """The node's own source files. A recursive glob (`src/svc/textfile/**`)
    also catches what the build leaves behind -- `__pycache__/*.pyc` in run 07 --
    so the build-output directories the evidence scanner skips are skipped here
    too: a bundle of bytecode teaches C nothing and costs it its context. Files
    a descendant carved out (`carved`, resolved paths) are the descendant's."""
    base = Path(project_root)  # code globs are project-root-relative
    found: list[str] = []
    for pattern in node.get("code") or []:
        if isinstance(pattern, str):
            found += glob.glob(str(base / pattern), recursive=True)
    return sorted(f for f in found if Path(f).is_file()
                  and not EXCLUDED_DIRS & set(Path(f).relative_to(base).parts)
                  and str(Path(f).resolve()) not in carved)
