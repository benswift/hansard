"""What a session's file says, worked out a second time with Python's own JSON."""

import json
import re
from collections.abc import Iterator
from datetime import datetime
from typing import Any

COMMAND = re.compile(r"<command-name>(.*?)</command-name>", re.DOTALL)
ARGUMENTS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
SHELL = re.compile(r"<bash-input>(.*?)</bash-input>", re.DOTALL)
REFUSED = re.compile(r"the user said:\n(.*?)(?:\n\nNote: The user's next message|\Z)", re.DOTALL)
SURROGATE = re.compile("[\ud800-\udfff]")
# Unicode's white space. Python's own `strip` also takes four control characters.
SPACE = "\t\n\v\f\r \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000" + "".join(
    map(chr, range(0x2000, 0x200B))
)
HARNESS = ("<", "Caveat:", "[Request interrupted", "# AGENTS.md", '{"task_id":')

type Facts = dict[str, Any]


def valid(text: str) -> str:
    return SURROGATE.sub("\ufffd", text)


def text_of(value: Any) -> str | None:
    return valid(value) if isinstance(value, str) and value else None


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def mappings(value: Any) -> list[dict[str, Any]]:
    return [one for one in value if isinstance(one, dict)] if isinstance(value, list) else []


def strings(value: dict[str, Any]) -> list[str]:
    return [one for one in value.values() if isinstance(one, str)]


def moment(value: Any) -> int | None:
    try:
        return round(datetime.fromisoformat(value).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def typed(text: Any, by_person: bool | None = None) -> str | None:
    """What a person typed, if one did. The log can say so, or that it was a program."""
    bare = text.strip(SPACE) if isinstance(text, str) and by_person is not False else ""
    if bare.startswith("<command-"):
        if not (command := COMMAND.search(bare)):
            return None
        arguments = ARGUMENTS.search(bare)
        return f"{command[1]} {arguments[1] if arguments else ''}".strip(SPACE) or None
    if bare.startswith("<bash-input>"):
        return f"! {shell[1]}".strip(SPACE) if (shell := SHELL.search(bare)) else None
    return None if not bare or (bare.startswith(HARNESS) and not by_person) else bare


def refusal(text: Any) -> str | None:
    if not isinstance(text, str) or not text.startswith("The user doesn't want"):
        return None
    return said[1].strip(SPACE) if (said := REFUSED.search(text)) else None


def person(record: dict[str, Any]) -> bool | None:
    """Whether a person wrote something, if the log says so."""
    origin = mapping(record.get("origin"))
    return origin["kind"] == "human" if "kind" in origin else None


def heard(content: Any, kind: str, by_person: bool | None = None) -> Iterator[str | None]:
    if isinstance(content, str):
        yield typed(content, by_person)
    for part in mappings(content):
        if part.get("type") == kind:
            yield typed(part.get("text"), by_person)
        elif part.get("type") == "tool_result":
            yield refusal(part.get("content"))


def answers(result: Any) -> Iterator[str | None]:
    """What a person wrote instead of an agent's choices, or beside them."""
    questions = mapping(result).get("questions")
    if not questions or not isinstance(questions, list):
        return
    choices = [one for asked in mappings(questions) for one in mappings(asked.get("options"))]
    offered = [valid(one["label"]) for one in choices if isinstance(one.get("label"), str)]
    for answer in map(valid, strings(mapping(result.get("answers")))):
        left = answer
        for label in offered:
            left = left.replace(label, "") if label else left
        if answer not in offered and left.replace(",", "").strip(SPACE):
            yield typed(answer, True)
    for note in mapping(result.get("annotations")).values():
        yield typed(mapping(note).get("notes"), True)


def claude(record: dict[str, Any], facts: Facts) -> Iterator[str | None]:
    kind = record.get("type")
    for column, name in (("cwd", "cwd"), ("branch", "gitBranch"), ("version", "version")):
        facts[column] = facts[column] or text_of(record.get(name))
    if facts["interactive"] is None and (entry := text_of(record.get("entrypoint"))):
        facts["interactive"] = int(not entry.startswith("sdk"))
    if kind == "ai-title":
        facts["title"] = text_of(record.get("aiTitle")) or facts["title"]
    elif kind == "custom-title" and (name := text_of(record.get("customTitle"))):
        facts["name"] = name
        yield typed(name, True)
    elif kind == "queue-operation" and record.get("operation") == "enqueue":
        yield from heard(record.get("content"), "text")
    elif kind == "attachment":
        attached = mapping(record.get("attachment"))
        kinds = (attached.get("type"), attached.get("commandMode"))
        if kinds == ("queued_command", "prompt") and attached.get("isMeta") is not True:
            yield from heard(attached.get("prompt"), "text", person(attached))
    elif kind == "user":
        marks = ("isMeta", "isCompactSummary", "isSidechain")
        if not any(record.get(mark) is True for mark in marks):
            yield from heard(mapping(record.get("message")).get("content"), "text", person(record))
            yield from answers(record.get("toolUseResult"))


def codex(record: dict[str, Any], facts: Facts) -> Iterator[str | None]:
    payload = mapping(record.get("payload"))
    kinds = (record.get("type"), payload.get("type"))
    is_new = all(facts[name] is None for name in ("cwd", "version", "interactive"))
    if kinds[0] == "session_meta" and is_new:
        git = mapping(payload.get("git"))
        facts["cwd"] = text_of(payload.get("cwd"))
        facts["branch"] = text_of(git.get("branch"))
        facts["repository"] = text_of(git.get("repository_url"))
        facts["version"] = text_of(payload.get("cli_version"))
        facts["started"] = moment(payload.get("timestamp")) or facts["started"]
        origin = text_of(payload.get("originator"))
        facts["interactive"] = None if origin is None else int(origin != "codex_exec")
        if "subagent" in mapping(payload.get("source")):
            facts["interactive"] = 0
    elif kinds == ("response_item", "message") and payload.get("role") == "user":
        yield from heard(payload.get("content"), "input_text")
    elif kinds == ("event_msg", "user_message"):
        yield typed(payload.get("message"))


def read(data: bytes, agent: str = "claude") -> Facts:
    """The columns of a session, and its prompts."""
    names = ("cwd", "branch", "repository", "version", "interactive", "name", "title", "started")
    facts: Facts = dict.fromkeys(names)
    prompts: list[str] = []
    records = 0
    ended = None
    for line in data.split(b"\n"):
        try:
            record = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        records += 1
        if (at := moment(record.get("timestamp"))) is not None:
            facts["started"] = at if facts["started"] is None else facts["started"]
            ended = at
        heard_now = codex(record, facts) if agent == "codex" else claude(record, facts)
        prompts += [valid(text) for text in heard_now if text]
    facts["ended"] = ended
    facts["records"] = records
    facts["prompts"] = [] if facts["interactive"] == 0 else list(dict.fromkeys(prompts))
    return facts
