"""What the program makes of the lines, compared with a second reading in Python."""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

import reference
from home import Home, Record, codex_event, codex_user, enqueued, lines, queued, stamp, user

LETTERS = st.text(
    st.one_of(
        st.sampled_from('ab<>/"\\ \n\t\u00a0\u2028éÉß\U0001f600{}[]:,'),
        st.characters(exclude_categories=[]),
    ),
    max_size=12,
)
WORDS = st.one_of(
    LETTERS,
    st.sampled_from(
        [
            "",
            "Caveat: this",
            " <b>bold</b>",
            '{"task_id":"1"}',
            "[Request interrupted by user]",
            "<command-name>/review</command-name> <command-args>it all</command-args>",
            "<command-message>clear</command-message> <command-name>/clear</command-name>",
            "<command-name>",
            "say <command-name>/review</command-name>",
            "<bash-input>ls</bash-input>",
            "<bash-input>",
            "The user doesn't want this. To tell you how to proceed, the user said:\nuse a pot",
            "The user doesn't want this.\nthe user said:\n a cup \n\nNote: The user's next message",
        ]
    ),
)
ANYTHING = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.floats(allow_nan=False, allow_infinity=False),
        WORDS,
    ),
    lambda inner: st.one_of(
        st.lists(inner, max_size=3), st.dictionaries(LETTERS, inner, max_size=3)
    ),
    max_leaves=6,
)


def dictionary(**fields: Any) -> st.SearchStrategy[Record]:
    return st.fixed_dictionaries(fields)


def often(usual: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    """A field that nearly always holds what it should."""
    return st.integers(0, 9).flatmap(lambda dice: usual if dice else ANYTHING)


PART = often(
    st.one_of(
        dictionary(type=st.sampled_from(["text", "input_text", "image"]), text=often(WORDS)),
        dictionary(type=st.just("tool_result"), content=often(WORDS)),
    )
)
CONTENT = often(st.one_of(WORDS, st.lists(PART, max_size=3)))
MARK = st.sampled_from([True, False, None])
ORIGIN = st.sampled_from([{"kind": "human"}, {"kind": "peer"}, {}, None])
CHOICE = st.sampled_from(["Tea", "Tea, black", "Coffee", ""])
QUESTIONS = st.lists(dictionary(options=st.lists(dictionary(label=often(CHOICE)))), max_size=2)
ANSWERS = st.dictionaries(
    LETTERS,
    often(st.one_of(CHOICE, WORDS, st.lists(CHOICE, max_size=3).map(", ".join))),
    max_size=3,
)
NOTES = st.dictionaries(LETTERS, often(dictionary(notes=often(WORDS))), max_size=2)
ANSWERED = st.one_of(
    dictionary(questions=often(QUESTIONS), answers=often(ANSWERS), annotations=often(NOTES)),
    dictionary(answers=ANSWERS, questions=QUESTIONS),
    ANYTHING,
)
TIME = often(
    st.datetimes(min_value=datetime(1971, 1, 1)).map(
        lambda at: at.strftime("%Y-%m-%dT%H:%M:%S.") + f"{at.microsecond // 1000:03}Z"
    )
)
COMMON: dict[str, st.SearchStrategy[Any]] = {
    "timestamp": TIME,
    "cwd": st.one_of(WORDS, st.just("/home/alex/projects/tea")),
    "gitBranch": WORDS,
    "version": WORDS,
    "entrypoint": st.sampled_from(["cli", "cli", "cli", "sdk-cli", "", None]),
}
MARKS = {"isMeta": MARK, "isSidechain": MARK, "isCompactSummary": MARK, "origin": ORIGIN}
QUEUED = st.fixed_dictionaries(
    {
        "type": st.sampled_from(["queued_command", "queued_command", "other"]),
        "commandMode": st.sampled_from(["prompt", "prompt", "task-notification"]),
        "prompt": CONTENT,
    },
    optional={"isMeta": MARK, "origin": ORIGIN},
)
CLAUDE = st.one_of(
    st.fixed_dictionaries(
        {"type": st.just("user"), "message": often(dictionary(content=CONTENT))},
        optional=COMMON | MARKS | {"toolUseResult": ANSWERED},
    ),
    st.fixed_dictionaries({"type": st.just("attachment"), "attachment": often(QUEUED)}),
    st.fixed_dictionaries(
        {
            "type": st.just("queue-operation"),
            "operation": st.sampled_from(["enqueue", "enqueue", "remove"]),
            "content": CONTENT,
        }
    ),
    st.fixed_dictionaries({"type": st.just("ai-title"), "aiTitle": often(WORDS)}),
    st.fixed_dictionaries({"type": st.just("custom-title"), "customTitle": often(WORDS)}),
    st.dictionaries(
        st.one_of(LETTERS, st.sampled_from(["type", "cwd", "message"])), ANYTHING, max_size=4
    ),
)
META = st.fixed_dictionaries(
    {},
    optional={
        "timestamp": TIME,
        "cwd": often(WORDS),
        "cli_version": often(WORDS),
        "originator": st.sampled_from(["codex-tui", "codex-tui", "codex_exec", "", None]),
        "source": st.sampled_from(["cli", {"subagent": "review"}, {}, None]),
        "git": often(dictionary(branch=often(WORDS), repository_url=often(WORDS))),
    },
)
CODEX = st.one_of(
    dictionary(type=st.just("session_meta"), timestamp=TIME, payload=often(META)),
    dictionary(
        type=st.just("response_item"),
        payload=dictionary(
            type=st.sampled_from(["message", "message", "other"]),
            role=st.sampled_from(["user", "user", "assistant"]),
            content=CONTENT,
        ),
    ),
    dictionary(
        type=st.just("event_msg"),
        payload=dictionary(
            type=st.sampled_from(["user_message", "agent_message"]), message=often(WORDS)
        ),
    ),
    st.dictionaries(LETTERS, ANYTHING, max_size=3),
)
BROKEN = [b"", b"  ", b"null", b"[1, 2]", b'"text"', b"{", b'{"type": "user"', b"}", b"{]"]


@st.composite
def log(draw: st.DrawFn, record: st.SearchStrategy[Record]) -> bytes:
    """A log: nearly all of its lines are records, in one of the ways to write JSON."""
    written: list[bytes] = []
    for _ in range(draw(st.integers(1, 8))):
        if draw(st.integers(0, 9)) == 0:
            written.append(draw(st.sampled_from(BROKEN)))
            continue
        space = draw(st.sampled_from(["", " ", "\t"]))
        text = json.dumps(
            draw(record),
            ensure_ascii=draw(st.booleans()),
            separators=(f"{space},{space}", f"{space}:{space}"),
        )
        around = draw(st.sampled_from(["", " "]))
        written.append(f"{around}{text}{around}".encode("utf-8", "surrogatepass"))
    return b"\n".join(written) + draw(st.sampled_from([b"", b"\n"]))


def stored(home: Home) -> dict[str, Any]:
    names = (
        "cwd",
        "branch",
        "repository",
        "version",
        "interactive",
        "name",
        "title",
        "started",
        "ended",
        "records",
    )
    (row,) = home.rows(f"SELECT {', '.join(names)} FROM session")
    return dict(zip(names, row, strict=True)) | {"prompts": home.prompts()}


def write(path: Path, data: bytes, turn: int) -> None:
    """Write a file as another copy of it would be, with a time of its own."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (turn, turn))


AGENTS = {
    "claude": ("claude-logs/desk/tea", CLAUDE),
    "codex": ("codex-logs/desk/2026/12/03", CODEX),
}


@pytest.mark.parametrize("agent", AGENTS)
@given(st.data(), st.lists(st.floats(0, 1), max_size=3))
def test_reading_in_parts_agrees_with_reading_at_once_in_python(
    agent: str, data: st.DataObject, cuts: list[float]
) -> None:
    place, record = AGENTS[agent]
    whole = data.draw(log(record))
    with tempfile.TemporaryDirectory() as folder:
        home = Home(Path(folder) / "home")
        path = home.root / place / "one.jsonl"
        for turn, size in enumerate(sorted(int(cut * len(whole)) for cut in cuts)):
            write(path, whole[:size], turn)
            home.update()
        write(path, whole, 100)
        home.update()
        if whole:
            assert stored(home) == reference.read(whole, agent)
        else:
            assert home.rows("SELECT * FROM session") == []


def test_a_line_is_read_once_it_is_whole(home: Home) -> None:
    path = home.claude("one", [user("first"), user("second")])
    whole = path.read_bytes()
    write(path, whole[:-20], 1)
    home.update()
    assert home.prompts() == ["first"]
    write(path, whole, 2)
    home.update()
    assert home.prompts() == ["first", "second"]
    write(path, whole + b'{"type": "user", "message": {"content": "third"}}', 3)
    home.update()
    assert home.prompts() == ["first", "second", "third"]
    write(path, whole + b'{"type": "user", "message": {"content": "third"}}\n', 4)
    assert home.update().startswith("Read 1 new or changed sessions")
    assert home.prompts() == ["first", "second", "third"]
    assert home.rows("SELECT records FROM session") == [(3,)]


def test_an_empty_line_is_no_record(home: Home) -> None:
    path = home.claude("one", [])
    path.write_bytes(b"\n{}\n \n{\n}\n\n{}")
    home.update()
    assert home.rows("SELECT records FROM session") == [(2,)]


def test_what_was_typed_while_the_agent_worked_counts(home: Home) -> None:
    home.claude(
        "one",
        [
            queued("a text"),
            queued([{"type": "text", "text": "in parts"}], origin={"kind": "human"}),
            queued("<task-notification>done</task-notification>", mode="task-notification"),
            queued("from another agent", origin={"kind": "peer"}),
            queued("from a program", isMeta=True),
            enqueued("only in the queue"),
            enqueued("changed since", operation="popAll"),
            enqueued('{"task_id":"b1","description":"tea"}'),
            enqueued("<task-notification>done</task-notification>"),
        ],
    )
    home.update()
    assert home.prompts() == ["a text", "in parts", "only in the queue"]


def test_a_text_is_stored_once(home: Home) -> None:
    records = [enqueued("more tea"), queued("more tea"), user("more tea"), user("less tea")]
    path = home.claude("one", records)
    home.update()
    path.write_bytes(path.read_bytes() + lines([user("more tea"), user("no tea")]))
    home.update()
    assert home.prompts() == ["more tea", "less tea", "no tea"]


def test_the_log_knows_best_who_wrote_a_text(home: Home) -> None:
    home.claude(
        "one",
        [
            user("<b>tea</b>", origin={"kind": "human"}),
            user("Caveat: hot", origin={"kind": "human"}),
            user("<b>coffee</b>"),
            user("water", origin={"kind": "task-notification"}),
        ],
    )
    home.update()
    assert home.prompts() == ["<b>tea</b>", "Caveat: hot"]


def answered(answers: Record, **notes: str) -> Record:
    choices = [{"label": "Black tea"}, {"label": "Green tea"}]
    return user(
        [{"type": "tool_result", "content": "Your questions have been answered: …"}],
        toolUseResult={
            "questions": [{"question": "Which tea?", "options": choices}],
            "answers": answers,
            "annotations": {question: {"notes": note} for question, note in notes.items()},
        },
    )


def test_answers_in_a_persons_own_words_count(home: Home) -> None:
    home.claude(
        "one",
        [
            answered({"Which tea?": "Green tea"}),
            answered({"Which tea?": "Black tea, Green tea"}),
            answered({"Which tea?": "Green tea, but not too hot"}),
            answered({"Which tea?": "whatever is there"}, cup="the blue one"),
        ],
    )
    home.update()
    assert home.prompts() == ["Green tea, but not too hot", "whatever is there", "the blue one"]


def refused(words: str) -> Record:
    text = f"The user doesn't want to proceed with this tool use. {words}"
    return user([{"type": "tool_result", "is_error": True, "content": text}])


def test_what_a_person_said_to_turn_an_agent_down_counts(home: Home) -> None:
    asked = "To tell you how to proceed, the user said:\n"
    note = "\n\nNote: The user's next message may contain a correction or preference."
    home.claude(
        "one",
        [
            refused("STOP what you are doing and wait."),
            refused(f"{asked}boil the water first"),
            refused(f"{asked}use the pot,\n\nnot the kettle{note}"),
            user([{"type": "tool_result", "content": f"a file with: {asked}nothing"}]),
        ],
    )
    home.update()
    assert home.prompts() == ["boil the water first", "use the pot,\n\nnot the kettle"]


@pytest.mark.parametrize("mark", ["isMeta", "isCompactSummary", "isSidechain"])
def test_what_a_program_wrote_does_not_count(home: Home, mark: str) -> None:
    home.claude(
        "one",
        [
            user("typed"),
            user("not typed", **{mark: True}),
            user([{"type": "tool_result", "content": "output"}]),
            user([{"type": "text", "text": "<system-reminder>hello</system-reminder>"}]),
            user("[Request interrupted by user]"),
            user("Caveat: the messages below"),
        ],
    )
    home.update()
    assert home.prompts() == ["typed"]


def test_a_command_is_its_name_and_words(home: Home) -> None:
    home.claude(
        "one",
        [
            user(
                "<command-name>/review</command-name>\n<command-args>the last commit</command-args>"
            ),
            user("<command-message>clear</command-message><command-name>/clear</command-name>"),
            user("<bash-input>git status</bash-input>"),
            user("<bash-stdout>nothing to commit</bash-stdout>"),
        ],
    )
    home.update()
    assert home.prompts() == ["/review the last commit", "/clear", "! git status"]


def test_a_text_has_no_white_space_around_it(home: Home) -> None:
    home.claude(
        "one", [user("\u00a0 tea\n"), user("milk \u00a0\u3000\t"), user("\u00a0"), user("é")]
    )
    home.update()
    assert home.prompts() == ["tea", "milk", "é"]


def test_half_of_a_surrogate_pair_is_replaced(home: Home) -> None:
    path = home.claude("one", [])
    path.write_bytes(
        rb'{"type":"user","message":{"content":"a \ud83d b \ude00\ud83d\ude00 \u00e9\/\b\f"}}' b"\n"
    )
    home.update()
    assert home.prompts() == ["a \ufffd b \ufffd\U0001f600 é/\b"]


def test_bytes_that_are_not_text_are_replaced(home: Home) -> None:
    path = home.claude("one", [])
    path.write_bytes(b'{"type":"user","message":{"content":"caf\xe9 au lait"}}\n')
    home.update()
    assert home.prompts() == ["caf\ufffd au lait"]


def test_facts_of_a_session_of_claude_code(home: Home) -> None:
    extra: Record = {"gitBranch": "main"}
    path = home.claude(
        "one", [extra, {"timestamp": "2026-12-03T05:00:00Z"}], when="2026-12-03 14:05"
    )
    home.update()
    names = "path, agent, host, folder, uuid, cwd, project, branch, repository, version, interactive, records"
    (row,) = home.rows(f"SELECT {names}, ended - started, size FROM session")
    assert row == (
        "claude-logs/desk/-home-alex-projects-tea/one.jsonl",
        *("claude", "desk", "-home-alex-projects-tea", "one"),
        *("/home/alex/projects/tea", "~/projects/tea", "main", None, "2.1.0", 1, 2),
        *(115 * 60 * 1000, path.stat().st_size),
    )


def test_facts_of_a_session_of_codex(home: Home) -> None:
    uuid = "01a23c39-06e0-7a11-8b22-c0ffeec0ffee"
    home.codex(
        f"rollout-2026-12-03T14-05-00-{uuid}",
        [codex_user("# AGENTS.md instructions for tea", "fix the kettle"), {"type": "event_msg"}],
        git={"branch": "main", "repository_url": "https://example.org/tea.git"},
    )
    home.update()
    names = "agent, host, folder, uuid, project, branch, repository, version, interactive, records"
    assert home.rows(f"SELECT {names} FROM session") == [
        (
            *("codex", "desk", "2026/12/03", uuid, "~/projects/tea", "main"),
            *("https://example.org/tea.git", "0.90.0", 1, 3),
        )
    ]
    assert home.prompts() == ["fix the kettle"]


def test_a_session_that_went_on_from_another_is_its_own(home: Home) -> None:
    before = home.codex("before", [codex_user("tea")], cwd="/srv/before").read_bytes()
    path = home.codex("one", [], when="2026-12-04 10:00", cwd="/srv/one")
    path.write_bytes(path.read_bytes() + before)
    home.update()
    query = "SELECT cwd, started FROM session WHERE uuid = 'one'"
    started = datetime.fromisoformat(stamp("2026-12-04 10:00")).timestamp() * 1000
    assert home.rows(query) == [("/srv/one", started)]


def test_what_codex_only_has_as_an_event_counts(home: Home) -> None:
    home.codex("one", [codex_user("tea"), codex_event("tea"), codex_event("more tea")])
    home.update()
    assert home.prompts() == ["tea", "more tea"]


@pytest.mark.parametrize(
    ("cwd", "project"),
    [
        ("/home/alex/projects/tea", "~/projects/tea"),
        ("/Users/alex/projects/tea", "~/projects/tea"),
        ("/home/alex", "~"),
        ("/srv/tea", "/srv/tea"),
        ("/home", "/home"),
    ],
)
def test_a_project_has_one_name_on_every_machine(home: Home, cwd: str, project: str) -> None:
    home.claude("one", [user("tea")], cwd=cwd)
    home.update()
    assert home.rows("SELECT project FROM session") == [(project,)]


def test_who_ran_a_session(home: Home) -> None:
    home.claude("typed", [user("tea")])
    home.claude("run", [user("tea")], entrypoint="sdk-cli")
    home.claude("old", [user("tea")], entrypoint=None)
    home.codex("typed-too", [codex_user("tea")])
    home.codex("run-too", [codex_user("tea")], originator="codex_exec")
    home.codex("by-an-agent", [codex_user("tea")], source={"subagent": "review"})
    home.update()
    assert dict(home.rows("SELECT uuid, interactive FROM session")) == {
        "typed": 1,
        "run": 0,
        "old": None,
        "typed-too": 1,
        "run-too": 0,
        "by-an-agent": 0,
    }
    assert home.rows("SELECT count(*) FROM prompt") == [(3,)]
