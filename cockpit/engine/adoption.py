"""Adoption: bring an existing codebase under the graph, with a BASELINE as its contract.

A graph grown by the method has intent first and code second. A codebase that
predates the graph has no such intent, and a contract written by reading the
code would only restate it (CONCEPT 7b). So adoption does not write one. It
records what the code DOES today, mechanically, and makes one promise about
the future:

    What the baseline holds does not change silently. Whoever changes a
    baseline test NAMES it, with its reason, in the contract of the node
    concerned (`contract.baseline_changes`); whoever breaks a name another
    node uses revises that node's contract -- IN THE SAME CHANGE, or the gate
    blocks. A revision made for another reason frees no test: a task that
    revises the contract anyway would free every test of the node.

The intent/evidence independence the gate needs then exists where it matters:
between the baseline at the moment of adoption and every change after it.

  plan(root)       the graph adoption would write: one node per directory that
                   holds source files, directories that import each other
                   merged into their common ancestor (a dependency cycle is a
                   HARD error, so they are one unit), `depends_on` from the
                   import edges. Deterministic, no model.
  apply(root, ..)  write the SPEC.md files, the baseline and the accepted state
  snapshot(..)     the baseline of the current tree
  check(..)        the rule above, for drift.run: [] or one error per group
  refresh(..)      on a passing gate, the current tree becomes the baseline

The baseline (<root>/.sge/adoption.json) holds, for nodes that carry `adopted`:

  tests     a fingerprint per function of every test file (helpers and fixtures
            too: a loosened helper loosens every test that uses it) and one
            for its module level (constants, the values a test is parametrized
            with); a whole-file fingerprint where the language is not parsed
            (all but Python)
  stated    the statements of `contract.baseline_changes` a passing gate has
            taken: each covers one change
  surface   the shape of every name another node imports from this one (its
            signature for a function, its public methods for a class). Broken
            means: a call that worked no longer does. A new optional parameter
            or a new method is an addition.
            Python only; elsewhere the test baseline is all there is.
  pins      which nodes a test file exercises: the owners of the non-test files
            it imports, else its own owner

Additions are free: a new test, a new name. A node stops being adopted when its
`adopted` field is removed -- when a contract was written for it that states
intent; from then on it is an ordinary node.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import frontmatter

from . import accepted, attribution, changeset, evidence, parser

_DIR, _FILE = ".sge", "adoption.json"
_GROUP_CAP = 5
CRITERION = ("The behaviour the baseline tests of this node hold at adoption "
             "(.sge/adoption.json) is kept; a change to one of them, or to a name "
             "another node uses, is stated here in the same change.")


class AdoptionError(ValueError):
    pass


def _path(root: str | Path) -> Path:
    return Path(root) / _DIR / _FILE


def adopted(root: str | Path) -> bool:
    return _path(root).is_file()


def load(root: str | Path) -> dict | None:
    path = _path(root)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


# ----------------------------------------------------------------- the plan ---
def scope_extensions(root: str | Path) -> set[str]:
    """The languages of this project: what its build manifests imply, else the
    scannable extensions that occur at all."""
    from . import drift           # drift imports this module; resolve at call time
    exts = drift._manifest_extensions(str(root))
    if exts:
        return exts
    return {p.suffix for p in Path(root).rglob("*")
            if p.is_file() and p.suffix in attribution._SCANNABLE
            and not evidence.is_excluded(p)}


def _segment(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", name).strip("_") or "x"


def _source_files(root: Path, exts: set[str], exclude: list[str]) -> list[Path]:
    """Every in-scope source file. `exclude` globs mean what a node's `excluded`
    means (evidence.resolve_globs), since that is where they are written."""
    dropped = set(evidence.resolve_globs(exclude, root))
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in exts or evidence.is_excluded(p):
            continue
        if p.relative_to(root).parts[0] == _DIR or str(p.resolve()) in dropped:
            continue
        out.append(p)
    return out


def _file_edges(files: list[str], root: Path) -> list[tuple[str, str]]:
    """Import edges between `files`, as the drift gate will see them."""
    owners = {f: {"_"} for f in files}
    edges = (evidence._ts_edges(files, owners) + evidence._jvm_edges(files, owners)
             + evidence._dart_edges(files, owners, root)
             + evidence._py_edges(files, owners, root)
             + evidence._go_edges(files, owners, root))
    return sorted(set(edges))


def _on_line(a: str, b: str) -> bool:
    """True when directory `a` is `b`, or one is an ancestor of the other."""
    if a == b or not a or not b:
        return True
    return a.startswith(b + "/") or b.startswith(a + "/")


def _cycles(nodes: set[str], edges: set[tuple[str, str]]) -> list[list[str]]:
    """Strongly connected components with more than one member (Tarjan, iterative)."""
    succ: dict[str, list[str]] = defaultdict(list)
    for a, b in sorted(edges):
        succ[a].append(b)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    out: list[list[str]] = []
    counter = 0
    for start in sorted(nodes):
        if start in index:
            continue
        work = [(start, iter(succ[start]))]
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on.add(start)
        while work:
            node, it = work[-1]
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(succ[nxt])))
                    break
                if nxt in on:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    comp = []
                    while True:
                        top = stack.pop()
                        on.discard(top)
                        comp.append(top)
                        if top == node:
                            break
                    if len(comp) > 1:
                        out.append(sorted(comp))
    return out


def _common_dir(dirs: list[str]) -> str:
    parts = [d.split("/") if d else [] for d in dirs]
    common = []
    for level in zip(*parts):
        if len(set(level)) != 1:
            break
        common.append(level[0])
    return "/".join(common)


def plan(root: str | Path, *, system_id: str | None = None,
         exclude: list[str] | None = None) -> dict:
    """The graph adoption would write. Raises AdoptionError when there is
    nothing to adopt or a graph is already there."""
    root = Path(root).resolve()
    exclude = list(exclude or [])
    present = [p for p in root.rglob("*") if p.is_file() and p.name == parser.SPEC_NAME
               and not evidence.is_excluded(p)]
    # a document that only shares the name (no front matter) is declared outside
    # the graph, visibly, in the root's `excluded`; a node file means a graph exists
    documents = sorted(p.relative_to(root).as_posix() for p in present
                       if not parser.has_front_matter(p))
    present = [p for p in present if parser.has_front_matter(p)]
    exclude += [d for d in documents if d not in exclude]
    if present:
        rel = ", ".join(str(p.relative_to(root)) for p in present[:5])
        raise AdoptionError(f"SPEC.md files already exist ({rel}): adoption writes a "
                            "graph where there is none. Grow the existing one.")
    exts = scope_extensions(root)
    paths = _source_files(root, exts, exclude)
    if not paths:
        raise AdoptionError("no source file of a recognised language under "
                            f"{root}: nothing to adopt")
    files = [str(p) for p in paths]
    home = {}
    for f in files:
        d = Path(f).parent.relative_to(root).as_posix()
        home[f] = "" if d == "." else d
    # a node per directory with files, and per ancestor directory (the tree needs
    # every level); "" is the root
    dirs: set[str] = {""}
    for d in home.values():
        while d:
            dirs.add(d)
            d = d.rpartition("/")[0]
    owner = dict(home)                        # file -> the directory node owning it
    absorbed: dict[str, set[str]] = defaultdict(set)   # node -> subtrees it swallowed
    merges: list[dict] = []
    edges = _file_edges(files, root)
    while True:
        cross = {(owner[a], owner[b]) for a, b in edges
                 if owner[a] != owner[b] and not _on_line(owner[a], owner[b])}
        comps = _cycles(dirs, cross)
        if not comps:
            break
        comp = comps[0]
        target = _common_dir(comp)
        members = [m for m in comp if m != target]
        merges.append({"into": target or ".", "directories": comp})
        for m in members:
            for d in sorted(dirs):
                if d == m or d.startswith(m + "/"):
                    dirs.discard(d)
                    absorbed.pop(d, None)
            absorbed[target] = {a for a in absorbed[target]
                                if not (a == m or a.startswith(m + "/"))} | {m}
            for f, o in owner.items():
                if o == m or o.startswith(m + "/"):
                    owner[f] = target
    cross = {(owner[a], owner[b]) for a, b in edges
             if owner[a] != owner[b] and not _on_line(owner[a], owner[b])}

    root_id = system_id or _segment(root.name)
    ids: dict[str, str] = {"": root_id}
    taken = {root_id}
    for d in sorted(dirs - {""}, key=lambda d: (d.count("/"), d)):
        parent_dir = d.rpartition("/")[0]
        seg = _segment(d.rpartition("/")[2])
        nid = seg if not parent_dir else f"{ids[parent_dir]}.{seg}"
        n = 2
        while nid in taken:
            nid = (seg if not parent_dir else f"{ids[parent_dir]}.{seg}") + f"_{n}"
            n += 1
        taken.add(nid)
        ids[d] = nid
    files_of: dict[str, list[str]] = defaultdict(list)
    for f, d in owner.items():
        files_of[d].append(f)
    nodes = []
    for d in sorted(dirs, key=lambda d: (d.count("/"), d)):
        own = files_of.get(d, [])
        globs: list[str] = []
        direct = sorted({Path(f).suffix for f in own if home[f] == d})
        globs += [f"{d + '/' if d else ''}*{ext}" for ext in direct]
        for sub in sorted(absorbed.get(d, ())):
            sub_exts = sorted({Path(f).suffix for f in own
                               if home[f] == sub or home[f].startswith(sub + "/")})
            globs += [f"{sub}/**/*{ext}" for ext in sub_exts]
        parent_dir = d.rpartition("/")[0] if d else None
        nodes.append({
            "id": ids[d], "dir": d,
            "parent": None if d == "" else ids[parent_dir],
            "kind": "system" if d == "" else ("container" if "/" not in d else "component"),
            "code": globs,
            "depends_on": sorted(ids[b] for a, b in cross if a == d),
            "children": sorted(ids[c] for c in dirs
                               if c and c.rpartition("/")[0] == d),
            "files": len(own),
        })
    return {"root": str(root), "extensions": sorted(exts), "exclude": exclude,
            "documents": documents,
            "nodes": nodes, "merges": merges, "files": len(files)}


# ---------------------------------------------------------------- applying ---
def _commit(root: Path) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def apply(root: str | Path, the_plan: dict, *, by: str) -> dict:
    """Write the planned graph, record the baseline, and start the accepted
    state. Returns {"nodes", "tests", "surface"} counts."""
    root = Path(root).resolve()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    mark = {"at": stamp, "by": by}
    commit = _commit(root)
    if commit:
        mark["commit"] = commit
    clash = [n["dir"] or "." for n in the_plan["nodes"]
             if ((root / n["dir"] / parser.SPEC_NAME) if n["dir"]
                 else root / parser.SPEC_NAME).exists()]
    if clash:
        raise AdoptionError("a document called SPEC.md is where a node's SPEC.md "
                            f"belongs ({', '.join(clash)}): rename it first")
    for n in the_plan["nodes"]:
        where = n["dir"] or "the project root"
        contract: dict = {
            "purpose": (f"Adopted as found: the code under {where}. No intent was "
                        "written for it; its baseline stands in for one."),
            "acceptance_criteria": [CRITERION],
        }
        design: dict = {"approach": "Not designed here: the structure is the one "
                                    "the code had when it was adopted."}
        if n["children"]:
            design["children"] = n["children"]
        meta: dict = {"id": n["id"], "parent": n["parent"], "kind": n["kind"],
                      "contract": contract, "design": design}
        if n["depends_on"]:
            meta["depends_on"] = n["depends_on"]
        if n["code"]:
            meta["code"] = n["code"]
        if n["kind"] == "system" and the_plan["exclude"]:
            meta["excluded"] = list(the_plan["exclude"])
        meta["adopted"] = dict(mark)
        meta["status"] = "implemented"
        body = (f"# {n['id']}\n\nAdopted, not grown: this node was written by "
                "`adopt` from code that already existed. Its contract is the "
                "baseline. Write the intent here when it is known, and remove "
                "`adopted` once the contract states it.")
        target = root / n["dir"] / parser.SPEC_NAME if n["dir"] else root / parser.SPEC_NAME
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(frontmatter.dumps(frontmatter.Post(body, **meta),
                                            sort_keys=False) + "\n", encoding="utf-8")
    nodes = parser.load_nodes(root)
    # the names other nodes use are part of what each node provides
    snap = snapshot(nodes, root)
    for nid, names in snap["surface"].items():
        if not names:
            continue
        post = frontmatter.load(nodes[nid]["_path"])
        post.metadata["contract"]["provides"] = sorted(names)
        Path(nodes[nid]["_path"]).write_text(
            frontmatter.dumps(post, sort_keys=False) + "\n", encoding="utf-8")
    nodes = parser.load_nodes(root)
    snap = snapshot(nodes, root)
    snap.update({"version": 1, "adopted": mark})
    _write(root, snap)
    accepted.accept_all(nodes, root, by=by)
    return {"nodes": len(nodes), "tests": len(snap["tests"]),
            "surface": sum(len(v) for v in snap["surface"].values())}


def _write(root: str | Path, data: dict) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# ------------------------------------------------------------- the baseline ---
def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _contract_fp(node: dict) -> str:
    return _hash(json.dumps(changeset.normalize(node).get("contract"), sort_keys=True,
                            default=str))


def _body_dump(fn: ast.AST) -> str:
    """A function's code, its docstring left out (rewording one changes no check)."""
    body = list(getattr(fn, "body", []))
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    clone = type(fn)(**{f: getattr(fn, f) for f in fn._fields if f != "body"}, body=body)
    return ast.dump(clone, annotate_fields=False, include_attributes=False)


_FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)
# The entry for what a test file holds OUTSIDE its functions: constants, the
# values a test is parametrized with, a module-wide marker. A list of fields a
# comparison leaves out is a constant; loosened there, no function changes.
MODULE = "<module>"


def _module_dump(tree: ast.Module) -> str:
    """A module's code outside its functions and methods, imports and docstrings
    left out: its assignments and statements, and those of its classes."""
    def outside(body: list) -> list[str]:
        out = []
        for n in body:
            if isinstance(n, _FUNC) or isinstance(n, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) \
                    and isinstance(n.value.value, str):
                continue
            if isinstance(n, ast.ClassDef):
                head = type(n)(**{f: getattr(n, f) for f in n._fields if f != "body"},
                               body=[])
                out.append(ast.dump(head, annotate_fields=False, include_attributes=False))
                out += outside(n.body)
            else:
                out.append(ast.dump(n, annotate_fields=False, include_attributes=False))
        return out
    return "\n".join(outside(tree.body))


# One parse per file and state: a gate reads the baseline's files several times
# (check, refresh, a name looked up again), and parsing is what costs.
_FACTS: dict[str, tuple[tuple[int, int], dict | None]] = {}


def _facts(path: str | Path) -> dict | None:
    """What adoption needs of a Python file -- {names, funcs, imports} -- or
    None when it cannot be read or parsed."""
    key = str(path)
    try:
        st = Path(key).stat()
    except OSError:
        return None
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _FACTS.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        tree = ast.parse(Path(key).read_text(encoding="utf-8", errors="ignore"))
    except (OSError, SyntaxError, ValueError):
        facts = None
    else:
        funcs = {}
        for n in tree.body:
            if isinstance(n, _FUNC):
                funcs[n.name] = _hash(_body_dump(n))
            elif isinstance(n, ast.ClassDef):
                for m in n.body:
                    if isinstance(m, _FUNC):
                        funcs[f"{n.name}.{m.name}"] = _hash(_body_dump(m))
        funcs[MODULE] = _hash(_module_dump(tree))
        imports = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports += [("import", 0, alias.name, []) for alias in n.names]
            elif isinstance(n, ast.ImportFrom):
                imports.append(("from", n.level, n.module or "",
                                [alias.name for alias in n.names]))
        facts = {"names": _py_names(tree), "funcs": funcs, "imports": imports}
    _FACTS[key] = (stamp, facts)
    return facts


def test_entries(path: Path, rel: str) -> dict[str, str]:
    """The fingerprints of one test file, as the baseline keeps them: per
    function and for the module level (Python), else one for the file."""
    return _test_entries(path, rel)


def _test_entries(path: Path, rel: str) -> dict[str, str]:
    if path.suffix == ".py":
        facts = _facts(path)
        if facts is not None:
            return {f"{rel}::{name}": digest for name, digest in facts["funcs"].items()}
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    return {rel: _hash("\n".join(line.rstrip() for line in text.strip().splitlines()))}


def _signature(fn: ast.AST) -> str:
    a = fn.args
    return json.dumps([[x.arg for x in a.posonlyargs], [x.arg for x in a.args],
                       a.vararg.arg if a.vararg else None,
                       [x.arg for x in a.kwonlyargs],
                       a.kwarg.arg if a.kwarg else None, len(a.defaults),
                       [d is not None for d in a.kw_defaults]])


def _py_names(tree: ast.Module) -> dict[str, str]:
    """Every name a module binds at top level -> a fingerprint of its shape."""
    out: dict[str, str] = {}
    for n in tree.body:
        if isinstance(n, _FUNC):
            out[n.name] = "def " + _signature(n)
        elif isinstance(n, ast.ClassDef):
            methods = {m.name: _signature(m) for m in n.body if isinstance(m, _FUNC)
                       and (not m.name.startswith("_") or m.name in ("__init__", "__call__"))}
            bases = [ast.dump(b, annotate_fields=False, include_attributes=False)
                     for b in n.bases]
            out[n.name] = "class " + json.dumps([bases, methods], sort_keys=True)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in targets:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name):
                        out.setdefault(x.id, "name")
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for alias in n.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound != "*":
                    out.setdefault(bound, "name")
    return out


def _sig_ok(old: list, new: list) -> bool:
    """Does every call the old signature accepted still work with the new one?"""
    o_pos, o_args, o_var, o_kw, o_kwarg, o_ndef, o_kwdef = old
    n_pos, n_args, n_var, n_kw, n_kwarg, n_ndef, n_kwdef = new
    o_all, n_all = o_pos + o_args, n_pos + n_args
    if len(n_pos) > len(o_pos) or len(n_all) < len(o_all):
        return False                     # a keyword became positional-only / one went
    if n_all[len(o_pos):len(o_all)] != o_args:
        return False                     # a keyword-callable parameter moved or was renamed
    if len(n_all) - n_ndef > len(o_all) - o_ndef:
        return False                     # more positional parameters are required
    if (o_var and not n_var) or (o_kwarg and not n_kwarg):
        return False
    new_kw = dict(zip(n_kw, n_kwdef))
    if any(k not in new_kw for k in o_kw):
        return False
    old_required = {k for k, d in zip(o_kw, o_kwdef) if not d}
    return all(d or k in old_required for k, d in new_kw.items())


def _compatible(old: str, new: str | None) -> bool:
    """A pinned name is kept when it is still there and what worked still works:
    a new optional parameter or a new method is an addition, and additions are free."""
    if new is None:
        return False
    if old == new:
        return True
    try:
        if old.startswith("def ") and new.startswith("def "):
            return _sig_ok(json.loads(old[4:]), json.loads(new[4:]))
        if old.startswith("class ") and new.startswith("class "):
            (o_bases, o_methods), (n_bases, n_methods) = json.loads(old[6:]), json.loads(new[6:])
            return o_bases == n_bases and all(
                m in n_methods and _sig_ok(json.loads(sig), json.loads(n_methods[m]))
                for m, sig in o_methods.items())
    except (ValueError, TypeError):
        return False
    return False                          # the kind of thing changed (def <-> class <-> name)


def _py_uses(files: list[str], owners: dict[str, str], root: Path
             ) -> tuple[dict[str, set[str]], set[str]]:
    """(names used across nodes per target file, files used as whole modules)."""
    py = [f for f in files if Path(f).suffix in (".py", ".pyi")]
    index = evidence._py_index(py)

    def absolute(parts: list[str]) -> Path | None:
        hit = index.get(tuple(parts))
        return Path(hit) if hit else None

    def relative(parts: list[str], base: Path) -> Path | None:
        return evidence._py_module_file_on_disk(parts, [base])
    used: dict[str, set[str]] = defaultdict(set)
    whole: set[str] = set()

    def foreign(importer: str, target: Path | None) -> str | None:
        t = str(target) if target else None
        if t and t in owners and t != importer and owners[t] != owners[importer]:
            return t
        return None

    for f in py:
        facts = _facts(f)
        if facts is None:
            continue
        for kind, level, name, names in facts["imports"]:
            if kind == "import":
                t = foreign(f, absolute(name.split(".")))
                if t:
                    whole.add(t)
                continue
            parts = name.split(".") if name else []
            if level:
                base = Path(f).parent
                for _ in range(level - 1):
                    base = base.parent
                find = lambda ps, base=base: relative(ps, base)   # noqa: E731
                init = base / "__init__.py"
                module = find(parts) if parts else (init.resolve() if init.is_file()
                                                    else None)
            else:
                find = absolute
                module = find(parts) if parts else None
            for alias in names:
                if alias == "*":
                    t = foreign(f, module)
                    if t:
                        whole.add(t)
                    continue
                sub = foreign(f, find([*parts, alias]))
                if sub:
                    whole.add(sub)
                    continue
                t = foreign(f, module)
                if t:
                    used[t].add(alias)
    return used, whole


def _surface(files: list[str], owners: dict[str, str], root: Path
             ) -> dict[str, dict[str, str]]:
    used, whole = _py_uses(files, owners, root)
    out: dict[str, dict[str, str]] = defaultdict(dict)
    for f in sorted(set(used) | whole):
        facts = _facts(f)
        if facts is None:
            continue
        names = facts["names"]
        wanted = set(used.get(f, ()))
        if f in whole:
            wanted |= {n for n in names if not n.startswith("_")}
        rel = Path(f).relative_to(root).as_posix()
        for name in sorted(wanted):
            if name in names:        # a name resolved at run time is not pinned
                out[owners[f]][f"{rel}::{name}"] = names[name]
    return out


# -------------------------------------------- a changed test, named and reasoned ---
_WILD = set("*?[")


def stated(node: dict) -> tuple[list[dict], list[str]]:
    """The baseline test changes a node's contract states
    (`contract.baseline_changes`): ([{tests, because, hash}], what is wrong with
    the entries that say nothing usable). An entry names tests by their baseline
    key -- `tests/test_a.py::test_x`, `tests/test_a.py::Class.test_y`,
    `tests/test_a.py::<module>`, a whole file where files are held whole -- and
    may use a wildcard in the NAME (`tests/test_a.py::test_parse_*`), never in
    the file: "every test" is not a statement."""
    contract = node.get("contract")
    raw = contract.get(changeset.BASELINE_CHANGES) if isinstance(contract, dict) else None
    if raw is None:
        return [], []
    entries, wrong = [], []
    for i, item in enumerate(raw if isinstance(raw, list) else [raw], 1):
        if not isinstance(item, dict):
            wrong.append(f"entry {i} is not `tests:` and `because:`")
            continue
        tests = item.get("tests")
        tests = [tests] if isinstance(tests, str) else tests
        because = " ".join(str(item.get("because") or "").split())
        if not isinstance(tests, list) or not tests or not all(
                isinstance(t, str) and t.strip() for t in tests):
            wrong.append(f"entry {i} names no test")
            continue
        tests = sorted({t.strip() for t in tests})
        loose = [t for t in tests if _WILD & set(t.partition("::")[0])]
        if loose:
            wrong.append(f"entry {i} does not name a test file exactly: {', '.join(loose)}")
            continue
        if not because:
            wrong.append(f"entry {i} gives no `because`")
            continue
        entries.append({"tests": tests, "because": because,
                        "hash": _hash(json.dumps([tests, because]))})
    return entries, wrong


def _names(entry: dict, key: str) -> bool:
    import fnmatch
    for pattern in entry["tests"]:
        file, sep, name = pattern.partition("::")
        k_file, _, k_name = key.partition("::")
        if file != k_file:
            continue
        if not sep or fnmatch.fnmatchcase(k_name, name):
            return True
    return False


def snapshot(nodes: dict[str, dict], root: str | Path) -> dict:
    """The baseline of the tree as it is: {contracts, tests, surface, stated}."""
    root = Path(root).resolve()
    ev = evidence.build_evidence(nodes, root)
    owners = {f: next(iter(ns)) for f, ns in ev["owners"].items() if len(ns) == 1}
    files = sorted(owners)
    imports: dict[str, set[str]] = defaultdict(set)
    for a, b in ev["edges"]:
        imports[a].add(b)
    tests: dict[str, dict] = {}
    for f in files:
        if not attribution.is_test_file(Path(f).relative_to(root)):
            continue
        pins = sorted({owners[t] for t in imports.get(f, ())
                       if t in owners
                       and not attribution.is_test_file(Path(t).relative_to(root))})
        pins = pins or [owners[f]]
        rel = Path(f).relative_to(root).as_posix()
        for key, digest in _test_entries(Path(f), rel).items():
            tests[key] = {"hash": digest, "pins": pins}
    said = {nid: sorted(e["hash"] for e in stated(n)[0]) for nid, n in nodes.items()}
    return {"contracts": {nid: _contract_fp(n) for nid, n in nodes.items()},
            "tests": tests,
            "surface": {nid: names for nid, names in _surface(files, owners, root).items()},
            # the statements a passing gate has taken: each covers ONE change
            "stated": {nid: hashes for nid, hashes in said.items() if hashes}}


# ----------------------------------------------------------------- the rule ---
def _whom(who: list[str]) -> tuple[str, str]:
    if len(who) == 1:
        return who[0], "its contract"
    return "one of " + ", ".join(who), "that node's contract"


def _shown(keys: list[str]) -> str:
    more = f" (+{len(keys) - _GROUP_CAP} more)" if len(keys) > _GROUP_CAP else ""
    return ", ".join(keys[:_GROUP_CAP]) + more


def _group(kind: str, keys: list[str], who: list[str]) -> str:
    whom, where = _whom(who)
    return (f"baseline {kind} changed without a contract revision of {whom}: "
            f"{_shown(keys)} -- say in {where} what changes, or restore it")


def _unnamed(keys: list[str], who: list[str], used: bool) -> str:
    whom, where = _whom(who)
    field = f"`contract.{changeset.BASELINE_CHANGES}`"
    if used:
        return (f"baseline test(s) changed again, named only by a statement an earlier "
                f"gate already took: {_shown(keys)} -- state THIS change in a new entry "
                f"of {field} of {whom}, or restore it")
    return (f"baseline test(s) changed that no revision names: {_shown(keys)} -- name "
            f"each in {field} of {whom} (`tests`, and `because`: what the test held and "
            f"why that no longer applies), or restore it")


def check(nodes: dict[str, dict], root: str | Path) -> list[str]:
    """HARD errors of the adoption rule; [] when the project is not adopted.

    A changed or removed baseline test passes only when a revision NAMES it: an
    entry of `contract.baseline_changes` in one of the nodes it pins, that no
    earlier gate has taken. That a contract was revised says nothing about its
    tests -- a revision the task needs anyway would free every one of them."""
    try:
        base = load(root)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"adoption baseline unreadable: {exc} -- repair it, or delete it to "
                "stop holding the baseline"]
    if base is None:
        return []
    cur = snapshot(nodes, root)
    live = {nid for nid, n in nodes.items() if n.get("adopted")}
    revised = {nid for nid in set(base["contracts"]) | set(nodes)
               if cur["contracts"].get(nid) != base["contracts"].get(nid)}
    errors: list[str] = []
    said: dict[str, list[dict]] = {}
    for nid in sorted(live):
        said[nid], wrong = stated(nodes[nid])
        errors += [f"{nid}: contract.{changeset.BASELINE_CHANGES} -- {w}" for w in wrong]
    taken = base.get("stated") or {}

    def named(key: str, pins: list[str]) -> str:
        """'new' when a fresh statement names the test, 'used' when only one a
        gate already took does, '' when none does."""
        found = ""
        for nid in pins:
            for entry in said.get(nid, ()):
                if _names(entry, key):
                    if entry["hash"] not in taken.get(nid, ()):
                        return "new"
                    found = "used"
        return found

    by_pins: dict[tuple[tuple[str, ...], bool], list[str]] = defaultdict(list)
    for key, rec in sorted(base["tests"].items()):
        now = cur["tests"].get(key)
        if now and now["hash"] == rec["hash"]:
            continue
        pins = [p for p in rec["pins"] if p in live]
        if not pins:
            continue
        how = named(key, pins)
        if how == "new":
            continue
        by_pins[(tuple(pins), how == "used")].append(key + ("" if now else " (removed)"))
    errors += [_unnamed(keys, list(pins), used)
               for (pins, used), keys in sorted(by_pins.items())]
    for nid, names in sorted(base["surface"].items()):
        if nid not in live or nid in revised:
            continue
        now = cur["surface"].get(nid, {})
        # a name nobody uses any more is no longer in the current surface: look it
        # up in the file itself before calling it removed
        gone = [k for k, h in sorted(names.items())
                if not _compatible(h, now.get(k) or _name_now(root, k))]
        if gone:
            errors.append(_group("name(s) other nodes use", gone, [nid]))
    return errors


def _name_now(root: str | Path, key: str) -> str | None:
    rel, _, name = key.partition("::")
    facts = _facts(Path(root) / rel)
    return facts["names"].get(name) if facts else None


def refresh(nodes: dict[str, dict], root: str | Path) -> bool:
    """On a PASSING gate the tree as it is becomes the baseline: revisions were
    stated, additions are pinned from now on. True when something changed."""
    base = load(root)
    if base is None:
        return False
    cur = snapshot(nodes, root)
    # a name pinned at adoption stays pinned while it exists unchanged, whoever
    # still imports it
    for nid, names in base["surface"].items():
        if nid not in nodes:
            continue
        for key, digest in names.items():
            now = _name_now(root, key)
            if key not in cur["surface"].get(nid, {}) and now is not None:
                cur["surface"].setdefault(nid, {})[key] = now
    new = {**base, **cur}
    if new == base:
        return False
    _write(root, new)
    return True


def summary(nodes: dict[str, dict], root: str | Path) -> str:
    """One line for the drift header."""
    try:
        base = load(root)
    except (OSError, json.JSONDecodeError):
        return "UNREADABLE (see HARD errors)"
    if base is None:
        return "none"
    live = sum(1 for n in nodes.values() if n.get("adopted"))
    return (f"{live} adopted node(s); baseline of {len(base['tests'])} test function(s), "
            f"{sum(len(v) for v in base['surface'].values())} used name(s)")
