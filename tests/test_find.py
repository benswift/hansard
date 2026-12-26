"""Searching for what was typed."""

import os
import shlex
import socket
import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from home import Home, Record, codex_user, stamp, user


@pytest.fixture
def tea(home: Home) -> Home:
    home.claude(
        "kettle",
        [
            user("is our kettle too small?"),
            {"type": "ai-title", "aiTitle": "Size of the kettle"},
            user([{"type": "tool_result", "content": "it holds 512ml"}]),
            user("ok, get a bigger one then"),
        ],
        when="2026-12-01 09:30",
    )
    home.claude(
        "cups",
        [user("a list of cups")],
        host="lap",
        cwd="/Users/alex/cups",
        when="2026-12-04 10:00",
    )
    home.claude("report", [user("the kettle and the bigger cups")], entrypoint="sdk-cli")
    home.codex(
        "rollout-2026-12-03T14-05-00-019feb7a-26bc-7381-bb87-bb3928675607",
        [codex_user("# AGENTS.md of the kettle", "mend the teapot")],
        when="2026-12-03 14:05",
    )
    home.update()
    return home


def test_the_terms_can_be_in_different_prompts(tea: Home) -> None:
    assert tea.find("kettle", "bigger") == [
        [
            "2026-12-01 09:30  desk  ~/projects/tea  Size of the kettle",
            "  > is our kettle too small?",
            "  > ok, get a bigger one then",
            "  cd /home/alex/projects/tea && claude --resume kettle",
        ]
    ]


def test_every_term_has_to_be_there(tea: Home) -> None:
    assert tea.found("kettle", "cups") == []


def test_a_prompt_with_several_terms_is_shown_once(tea: Home) -> None:
    ((_, *rest),) = tea.find("kettle", "small")
    assert rest[:-1] == ["  > is our kettle too small?"]


def test_only_what_a_person_typed_is_searched(tea: Home) -> None:
    assert tea.found("512ml") == []
    assert tea.found("agents.md") == []
    assert tea.found("the kettle and the bigger") == []


def test_a_session_on_another_machine(tea: Home) -> None:
    ((*_, command),) = tea.find("list")
    assert command == "  ssh -t lap 'cd /Users/alex/cups && claude --resume cups'"
    ((*_, command),) = tea.find("list", "--from", "lap")
    assert command == "  cd /Users/alex/cups && claude --resume cups"


def test_by_default_the_command_is_for_this_machine(home: Home) -> None:
    here = socket.gethostname().split(".")[0].lower()
    home.claude("one", [user("tea")], host=here)
    home.update()
    done = home.run("find", "tea")
    assert done.text.endswith("\n  cd /home/alex/projects/tea && claude --resume one\n")


def test_a_session_of_codex(tea: Home) -> None:
    assert tea.find("teapot")[0][-1] == (
        "  cd /home/alex/projects/tea && codex resume 019feb7a-26bc-7381-bb87-bb3928675607"
    )


def test_the_newest_come_first(home: Home) -> None:
    for day in (3, 1, 2):
        home.claude(f"day-{day}", [user("tea")], when=f"2026-12-0{day} 12:00")
    home.update()
    assert home.found("tea") == ["day-3", "day-2", "day-1"]
    assert home.found("tea", "-n", "2") == ["day-3", "day-2"]
    assert home.found("tea", "--limit=1") == ["day-3"]


def test_there_are_ten_unless_you_say(home: Home) -> None:
    for number in range(12):
        home.claude(f"s{number}", [user("tea")])
    home.update()
    assert len(home.found("tea")) == 10
    assert len(home.found("tea", "-n", "100")) == 12


def test_a_long_session_counts_for_each_of_its_days(home: Home) -> None:
    later: Record = {"timestamp": stamp("2026-12-04 16:20")}
    home.claude("long", [user("tea"), later], when="2026-12-01 09:30")
    home.claude("short", [user("tea")], when="2026-12-02 12:00")
    home.update()
    assert home.found("tea") == ["long", "short"]
    assert home.found("tea", "--since", "2026-12-04") == ["long"]
    assert home.found("tea", "--until", "2026-12-02") == ["long"]
    assert home.found("tea", "--since", "2026-12-05") == []
    heading = home.find("tea")[0][0]
    assert heading == "2026-12-01 09:30 to 2026-12-04 16:20  desk  ~/projects/tea"


def test_a_search_reads_what_is_new_first(tea: Home) -> None:
    tea.claude("saucer", [user("where's the saucer?")])
    assert tea.found("saucer") == ["saucer"]


def test_a_search_goes_on_without_the_logs(tea: Home) -> None:
    (tea.root / "claude-logs").rename(tea.root / "elsewhere")
    (tea.root / "codex-logs").rename(tea.root / "elsewhere-too")
    assert tea.found("teapot") == ["019feb7a-26bc-7381-bb87-bb3928675607"]


def test_a_search_goes_on_after_a_file_that_it_cannot_read(tea: Home) -> None:
    if os.geteuid() == 0:
        pytest.skip("root can read everything")
    path = tea.claude("saucer", [user("where's the saucer?")])
    path.chmod(0)
    done = tea.run("find", "teapot")
    assert done.errors == f"{path}: permission denied\n"
    assert done.status == 0


def test_days_begin_at_midnight_here(home: Home) -> None:
    home.claude("late", [user("tea")], when="2026-12-01 23:59")
    home.claude("early", [user("tea")], when="2026-12-02 00:00")
    home.update()
    assert home.found("tea", "--since", "2026-12-02") == ["early"]
    assert home.found("tea", "--until", "2026-12-02") == ["late"]
    assert home.found("tea", "--since", "2026-12-01", "--until", "2026-12-03") == ["early", "late"]
    assert home.found("tea", "--days", "100000") == ["early", "late"]
    assert home.found("tea", "--days", "0") == []


def test_part_of_a_project_and_a_host(tea: Home) -> None:
    assert tea.found("e", "-p", "CUPS") == []
    assert tea.found("a", "-p", "CUPS") == ["cups"]
    assert tea.found("a", "--project", "projects/tea") == [
        "019feb7a-26bc-7381-bb87-bb3928675607",
        "kettle",
    ]
    assert tea.found("a", "--host", "lap") == ["cups"]


def test_the_session_that_searches_is_left_out(tea: Home) -> None:
    assert tea.find("teapot", CLAUDE_CODE_SESSION_ID="kettle") != []
    assert tea.find("kettle", CLAUDE_CODE_SESSION_ID="kettle") == []
    assert tea.find("kettle", "--skip", "cups", CLAUDE_CODE_SESSION_ID="kettle") != []


def test_letters_match_in_small_and_in_capitals(home: Home) -> None:
    home.claude("one", [user("Ein CAFÉ, ΑΒΓ")])
    home.update()
    for term in ("café", "CAFÉ", "Café", "αβγ", "ein"):
        assert home.found(term) == ["one"]
    assert home.found("cafe") == []


def test_a_term_can_go_over_the_end_of_a_line(home: Home) -> None:
    home.claude("one", [user("a cup\n   of\ttea")])
    home.update()
    assert home.find("CUP OF  tea")[0][1] == "  > a cup of tea"


def test_a_name_from_a_person_comes_before_a_title(home: Home) -> None:
    """It's something that they typed, so it can be found too."""
    title = {"type": "ai-title", "aiTitle": "About tea"}
    home.claude("one", [user("tea"), {"type": "custom-title", "customTitle": "The big one"}, title])
    home.update()
    assert home.find("tea")[0][0].endswith("  The big one")
    assert home.found("big one") == ["one"]
    assert home.found("about") == []


@pytest.mark.parametrize(
    ("before", "after", "shown"),
    [
        (0, 0, "kettle"),
        (70, 80, "é" * 70 + " kettle " + "ü" * 80),
        (0, 300, "kettle " + "ü" * 153 + "…"),
        (300, 0, "…" + "é" * 153 + " kettle"),
        (300, 300, "…" + "é" * 52 + " kettle " + "ü" * 100 + "…"),
    ],
)
def test_the_part_around_a_term_is_shown(home: Home, before: int, after: int, shown: str) -> None:
    home.claude("one", [user("é" * before + " kettle " + "ü" * after)])
    home.update()
    assert home.find("kettle")[0][1] == f"  > {shown}"


FOLDER = st.text(
    st.characters(codec="utf-8", exclude_characters="\0\n\r", exclude_categories=["Cc"]),
    max_size=20,
)


@given(FOLDER, st.booleans())
def test_the_command_leads_to_any_folder(name: str, elsewhere: bool) -> None:
    cwd = f"/srv/{name}"
    with tempfile.TemporaryDirectory() as folder:
        home = Home(Path(folder) / "home")
        home.claude("one", [user("tea")], cwd="/srv")
        path = home.claude("one", [user("tea", cwd=cwd)], cwd="/srv")
        assert path.exists()
        home.update()
        done = home.run("find", "tea", "--from", "lap" if elsewhere else "desk")
        words = shlex.split(done.text.split("\n")[2])
        if elsewhere:
            assert words[:3] == ["ssh", "-t", "desk"]
            words = shlex.split(words[3])
        assert words == ["cd", cwd, "&&", "claude", "--resume", "one"]


def test_there_has_to_be_an_index(home: Home) -> None:
    done = home.run("find", "tea")
    assert done.status == 1
    assert done.errors.startswith("hansard: there's no index yet. `hansard update` makes it")
    assert not home.index.exists()
