"""How a role that needs a MODEL is reached: through a brief, not an endpoint.

The engine calls no model and holds no key. The roles that need judgement --

  planner   P    intent -> SPEC.md                draft, revise, compact, extend
  coder     C    SPEC.md -> code                  code
  reviewer  H'   the goal check, the brief for a  round, check, prepare, decide,
                 HARD change, answers in H's      stand-in
                 place

-- are played by AGENTS OF THE HARNESS the intent author runs in: a subagent
started with nothing but a brief. What used to be one call to a provider is now
two steps of the same command:

  1. the command writes the brief to <root>/.sge/briefs/<role>-<key>.md and stops
     with `ASK <role> <path>` (exit 3);
  2. a fresh agent of that role reads the brief and writes its answer to the
     file the brief names;
  3. the SAME command, run again, finds the answer and goes on from there.

So every function that asks a role stays an ordinary function (`_call_tool`
returns the answer, or raises Ask), and what it does with the answer -- the
cleaning, the rules, the record -- is untouched by where the answer came from.

An answer is found by its KEY: by default a hash of the role, the question's
name and the whole prompt -- the same question asked of the same state. If the
project changed in between, the prompt differs, the key differs, and the role is
asked again: an answer is never applied to a state it was not given for. A
caller that knows better names the key itself (the goal check of a round, bound
to the state the floor was measured on).
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import yaml

ROLES = ("planner", "coder", "reviewer")
DIR = Path(".sge") / "briefs"
KEEP_DAYS = 3

_root: Path = Path(".")
_last: Path | None = None      # the answer file the last call read


class Ask(Exception):
    """A role has to answer first. `role`, `path` (the brief), `answer` (where the
    answer goes); the command that raised it is run again afterwards."""

    def __init__(self, role: str, path: Path, answer: Path, why: str = "") -> None:
        super().__init__(f"ASK {role} {path}")
        self.role, self.path, self.answer, self.why = role, path, answer, why


def use(root: str | Path) -> None:
    """The project the briefs of this process belong to."""
    global _root
    _root = Path(root).resolve()


def directory() -> Path:
    return _root / DIR


ROLES_FILE = Path(".sge") / "roles.json"


def asked_for(root: str | Path | None = None) -> dict[str, str]:
    """{role: model} as H asked for them in the harness (`cli.py roles`); {} when
    nothing was said. What was ASKED for: the engine cannot see what a harness
    gave."""
    path = Path(root).resolve() / ROLES_FILE if root is not None else _root / ROLES_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {r: str(m) for r, m in data.items() if r in ROLES and m} \
        if isinstance(data, dict) else {}


def ask_for(root: str | Path, models: dict[str, str]) -> Path:
    """Record which model H asked for per role -- or, with {}, that none was."""
    unknown = sorted(set(models) - set(ROLES))
    if unknown:
        raise ValueError(f"not a role that is asked: {', '.join(unknown)} "
                         f"(one of {', '.join(ROLES)})")
    path = Path(root).resolve() / ROLES_FILE
    if models:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(models, indent=1), encoding="utf-8")
    elif path.is_file():
        path.unlink()
    return path


def label(role: str) -> str:
    """Who played the role, for the audit log. The engine cannot know which model
    a harness gave its subagent, so it says what it knows: the role, that a
    subagent played it -- and which model H asked for, where H did."""
    model = asked_for().get(role)
    return f"{role} subagent" + (f" (asked for: {model})" if model else "")


def planner_model() -> str:
    return label("planner")


def reviewer_model() -> str:
    return label("reviewer")


def _client(role: str = "planner") -> str:
    """What a call is addressed to: the role. (It was a provider's client.)"""
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; one of {ROLES}")
    return role


def _key(role: str, name: str, prompt: str) -> str:
    return hashlib.sha256(f"{role}\0{name}\0{prompt}".encode("utf-8")).hexdigest()[:16]


def _prune(folder: Path) -> None:
    """Briefs are working files: what nobody answered or read for days goes."""
    limit = time.time() - KEEP_DAYS * 86400
    for path in folder.glob("*"):
        try:
            if path.is_file() and path.stat().st_mtime < limit:
                path.unlink()
        except OSError:
            pass


def _parse(text: str):
    """An answer as a mapping: JSON, or YAML (which JSON is a subset of), with or
    without a code fence around it. None when it is neither."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:])
    for load in (json.loads, yaml.safe_load):
        try:
            data = load(text)
        except Exception:  # noqa: BLE001 -- whatever the parser raises, it is no answer
            continue
        if isinstance(data, dict):
            return data
    return None


_HOW_JSON = (
    "\n\n---\n# HOW TO ANSWER\n"
    "Where the text above says to call `{name}`, do this instead: write that call's "
    "arguments as ONE JSON object to the file\n\n    @@ANSWER@@\n\n"
    "and then reply with the single line `WRITTEN`. Write nothing else to that file -- "
    "no prose around the object, no code fence. Do not create, change or delete any "
    "other file. The object's fields:\n\n{schema}\n"
)

_HOW_TEXT = (
    "\n\n---\n# HOW TO ANSWER\n"
    "When you are finished, write {what} to the file\n\n    @@ANSWER@@\n\n"
    "and then reply with the single line `WRITTEN`.\n"
)


def _ask(role: str, key: str, brief: str, suffix: str, why: str = "") -> Ask:
    folder = directory()
    folder.mkdir(parents=True, exist_ok=True)
    _prune(folder)
    path, answer = folder / f"{role}-{key}.md", folder / f"{role}-{key}.answer{suffix}"
    path.write_text(brief.replace("@@ANSWER@@", str(answer)), encoding="utf-8")
    return Ask(role, path, answer, why)


def _call_tool(client, tool: dict, prompt: str, *, model: str | None = None,
               role: str = "planner", key: str | None = None) -> tuple[dict, str | None]:
    """The role's answer to `prompt`, as the arguments of `tool` -- or Ask, when it
    has not answered yet. Returns (arguments, "stop"), as a provider's call did.

    An answer that is not a mapping, or lacks a field the form REQUIRES, is no
    answer: it is removed and the role is asked again, with the reason in the
    Ask. (A provider's function call enforced the form; a file does not, and a
    goal check without its `gaps` would otherwise read as "no gap".)"""
    if callable(getattr(client, "answer", None)):
        # a role played IN-PROCESS: an object that answers the question itself
        # (the tests' stand-ins) -- no brief, no second call
        data = client.answer(tool, prompt)
        return (data if isinstance(data, dict) else {}), "stop"
    role = client if isinstance(client, str) and client in ROLES else role
    name = tool["function"]["name"]
    key = key or _key(role, name, prompt)
    answer = directory() / f"{role}-{key}.answer.json"
    why = ""
    if answer.is_file():
        data = _parse(answer.read_text(encoding="utf-8"))
        required = tool["function"]["parameters"].get("required") or []
        lacking = [k for k in required if k not in (data or {})]
        if data is not None and not lacking:
            global _last
            _last = answer
            return data, "stop"
        answer.unlink()
        why = ("the answer in that file was not a JSON object" if data is None else
               f"the answer lacked the required field(s) {', '.join(lacking)}") \
            + " -- it has to be written again"
    schema = json.dumps(tool["function"]["parameters"], indent=1, ensure_ascii=False)
    how = _HOW_JSON.replace("{name}", name).replace("{schema}", schema)
    raise _ask(role, key, prompt + how, ".json", why)


def ask_text(role: str, name: str, prompt: str, what: str = "your answer") -> str:
    """A role's answer as plain text, for work that is not a form to fill in: C's
    report on what it built. Asked ONCE per `name`: the answer is consumed when it
    is read, so the next call with that name asks again -- coding a node a second
    time is a new piece of work, even with the same spec."""
    folder = directory()
    path, answer = folder / f"{role}-{name}.md", folder / f"{role}-{name}.answer.md"
    if answer.is_file() and path.is_file():
        text = answer.read_text(encoding="utf-8")
        answer.unlink()
        path.unlink()
        return text
    raise _ask(role, name, prompt + _HOW_TEXT.replace("{what}", what), ".md")


def discard_last() -> None:
    """Forget the answer the last call read: it was a mapping, but not one its
    caller could use (a spec without a contract, a verdict that is neither).
    Without this the same command would find the same useless answer for ever;
    with it, the next call asks the role again."""
    global _last
    if _last is not None and _last.is_file():
        _last.unlink()
    _last = None


def answered(role: str, name: str) -> bool:
    """Is a brief of that name out, and answered? (Then `ask_text` will not ask.)"""
    folder = directory()
    return ((folder / f"{role}-{name}.md").is_file()
            and (folder / f"{role}-{name}.answer.md").is_file())

