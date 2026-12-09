"""The coder (role C): implement one node within its context bundle.

C is a subagent of the harness: `task` is the brief it gets -- the bundle E
assembled (engine/context.py: the node's spec, the contracts it depends on, its
own code, ARCHITECTURE.md), where to work, and the rules of the job. It works in
the project itself and reports what it did (agent/brief.ask_text).

Build-root detection (Model B): C works in the nearest ancestor directory that
holds a build manifest (pom.xml / pyproject.toml / Cargo.toml / go.mod / package.json /
pubspec.yaml / Gradle), so `mvn` / `uv` / `cargo` / `go` / `npm` / `flutter` work even
when the target node is a sub-package. For loose scripts (no manifest) it is the
node's own directory.
"""
from __future__ import annotations

from pathlib import Path

# Build manifests that mark a project/build root, per ecosystem.
BUILD_MANIFESTS = {
    "pom.xml",                                                   # Maven (Java)
    "build.gradle", "build.gradle.kts",                         # Gradle (Java/Kotlin)
    "settings.gradle", "settings.gradle.kts",
    "pyproject.toml", "setup.py",                              # Python (uv/pip)
    "Cargo.toml",                                              # Rust
    "go.mod",                                                  # Go
    "pubspec.yaml",                                            # Dart / Flutter
    "package.json",                                           # JS / Node / React
}

_TASK = (
    "\n\n# TASK\n"
    "You are C, the coder. Implement the target node ONLY within the context above "
    "(its `code` globs). Build the active path for real (no fakes on it). Work in the "
    "build root named above and use the project's tool (mvn / uv / cargo / go / gradle / "
    "npm / flutter) to build and test: the node's tests must be green when you stop. "
    "Update the node's SPEC.md in the SAME step (contract / depends_on / status). Do "
    "not touch files outside the target node's scope. If the spec cannot be met as "
    "written, do not bend the code to hide it: say so in your report.\n"
    "MEMORY: if you discover durable operational knowledge while building or testing "
    "(tool paths, setup steps, error workarounds), append a brief note to `AGENT-NOTES.md` "
    "in the build root so future runs are faster. AGENT-NOTES.md is a SPEED-UP ONLY -- not "
    "a spec, not a contract; never put intent there. Durable toolchain decisions "
    "(language, build tool) belong in ARCHITECTURE.md instead."
)

REPORT = ("a short report: the files you created or changed, the test command you ran "
          "and its last line, and anything in the spec you could not meet as written")


def find_build_root(start_dir: str | Path, project_root: str | Path | None) -> Path:
    """Nearest ancestor of `start_dir` (up to and incl. `project_root`) that holds a
    build manifest. Falls back to `start_dir` itself if none is found (loose scripts).
    """
    start_dir = Path(start_dir).resolve()
    chain = [start_dir, *start_dir.parents]
    if project_root is not None:
        root = Path(project_root).resolve()
        bounded = chain[: chain.index(root) + 1] if root in chain else [start_dir]
    else:
        bounded = [start_dir]
    for d in bounded:  # closest to the start first
        if any((d / m).is_file() for m in BUILD_MANIFESTS):
            return d
    return start_dir


def build_root_for_node(node: dict, project_root: str) -> Path:
    """The build root for a node, derived from where its CODE lives (not its spec).

    Code globs are project-root-relative, so the spec can sit anywhere; we start the
    build-root search at the directory of the node's first owned file, falling back
    to the node's spec dir / project root when it owns no code yet.
    """
    from engine import evidence  # local import: agent -> engine (no cycle)

    files = evidence.resolve_node_files(node, project_root)
    start = Path(files[0]).parent if files else Path(node.get("_dir", project_root))
    return find_build_root(start, project_root)


def task(bundle: str, node_id: str, node: dict | None = None,
         project_root: str | None = None, instruction: str | None = None) -> str:
    """C's brief: the bundle, where to work, the intent author's instruction if
    there is one, and the rules of the job."""
    cwd = str(build_root_for_node(node, project_root)) if (node and project_root) else None
    said = f"\n\n# INSTRUCTION FROM THE INTENT AUTHOR\n{instruction}" if instruction else ""
    return f"{bundle}{said}\n\n(Target node: {node_id}; build root: {cwd}){_TASK}"
