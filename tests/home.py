"""A home folder with made-up logs in it, and the program to try on them."""

import json
import os
import sqlite3
import subprocess
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PROGRAM = Path(os.environ.get("HANSARD", Path(__file__).parent.parent / ".work/hansard-test"))
ZONE = "Australia/Sydney"

type Record = dict[str, Any]


@dataclass(frozen=True)
class Outcome:
    text: str
    errors: str
    status: int


def stamp(local: str) -> str:
    """A time in the zone that the tests run in, such as ``2026-12-03 14:05``, as agents write
    it."""
    moment = datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(ZONE)).astimezone(UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03}Z"


def lines(records: list[Record]) -> bytes:
    return "".join(json.dumps(record) + "\n" for record in records).encode()


def user(content: Any, **extra: Any) -> Record:
    return {"type": "user", "message": {"role": "user", "content": content}} | extra


def queued(prompt: Any, mode: str = "prompt", **extra: Any) -> Record:
    """Something that waited until the agent was ready for it."""
    return {
        "type": "attachment",
        "attachment": {"type": "queued_command", "commandMode": mode, "prompt": prompt} | extra,
    }


def enqueued(content: Any, operation: str = "enqueue") -> Record:
    """The other line that says that something waits."""
    return {"type": "queue-operation", "operation": operation, "content": content}


def codex_user(*texts: str) -> Record:
    content = [{"type": "input_text", "text": text} for text in texts]
    return {
        "type": "response_item",
        "payload": {"type": "message", "role": "user", "content": content},
    }


def codex_event(text: str) -> Record:
    return {"type": "event_msg", "payload": {"type": "user_message", "message": text}}


class Home:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.index = root / ".cache/hansard/index.db"
        (root / "claude-logs").mkdir(parents=True)

    def claude(
        self,
        uuid: str,
        records: list[Record],
        *,
        host: str = "desk",
        cwd: str = "/home/alex/projects/tea",
        when: str = "2026-12-03 14:05",
        entrypoint: str | None = "cli",
        tree: str = "claude-logs",
    ) -> Path:
        """Put a session of Claude Code in its place."""
        base: Record = {"cwd": cwd, "timestamp": stamp(when), "version": "2.1.0"}
        if entrypoint is not None:
            base["entrypoint"] = entrypoint
        path = self.root / tree / host / cwd.replace("/", "-") / f"{uuid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(lines([base | record for record in records]))
        return path

    def codex(
        self,
        name: str,
        records: list[Record],
        *,
        host: str = "desk",
        when: str = "2026-12-03 14:05",
        **meta: Any,
    ) -> Path:
        first = {
            "type": "session_meta",
            "timestamp": stamp(when),
            "payload": {
                "timestamp": stamp(when),
                "cwd": "/home/alex/projects/tea",
                "originator": "codex-tui",
                "cli_version": "0.90.0",
            }
            | meta,
        }
        path = self.root / "codex-logs" / host / "2026/12/03" / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(lines([first, *records]))
        return path

    def shipped(self, *hosts: str, at: float) -> None:
        """Say when hosts last copied their logs."""
        for host in hosts:
            folder = self.root / "claude-logs" / host
            folder.mkdir(parents=True, exist_ok=True)
            (folder / ".last-ship").write_text(f"{int(at)}\n")

    def environment(self) -> dict[str, str]:
        kept = {
            name: os.environ[name]
            for name in ("PATH", "CINCH_RC_DEBUG", "CINCH_LEAK_CHECK")
            if name in os.environ
        }
        return kept | {"HOME": str(self.root), "TZ": ZONE}

    def run(self, *words: str, **environment: str) -> Outcome:
        done = subprocess.run(
            [PROGRAM, *words],
            env=self.environment() | environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        return Outcome(done.stdout, done.stderr, done.returncode)

    def update(self, *words: str) -> str:
        """Bring the index up to date, with every host still sending its logs."""
        trees = [self.root / name for name in ("claude-logs", "codex-logs")]
        hosts = {host.name for tree in trees if tree.is_dir() for host in tree.iterdir()}
        self.shipped(*hosts, at=time.time())
        done = self.run("update", *words)
        assert (done.errors, done.status) == ("", 0), done
        return done.text

    def find(self, *words: str, **environment: str) -> list[list[str]]:
        """The lines of each session that a search finds."""
        done = self.run("find", "--from", "desk", *words, **environment)
        if done.status == 1:
            assert (done.text, done.errors) == ("", "hansard: there's no such session\n")
            return []
        assert (done.errors, done.status) == ("", 0), done
        return [entry.split("\n") for entry in done.text.rstrip("\n").split("\n\n")]

    def found(self, *words: str) -> list[str]:
        """The sessions that a search finds."""
        return [entry[-1].rstrip("'").split(" ")[-1] for entry in self.find(*words)]

    def rows(self, sql: str) -> list[tuple[Any, ...]]:
        with closing(sqlite3.connect(f"file:{self.index}?mode=ro", uri=True)) as database:
            return database.execute(sql).fetchall()

    def prompts(self) -> list[str]:
        return [text for (text,) in self.rows("SELECT text FROM prompt ORDER BY session, number")]
