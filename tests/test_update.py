"""Keeping the index up to date."""

import os
import shutil
import signal
import sqlite3
import subprocess
import time
from contextlib import closing

import pytest

from home import PROGRAM, Home, lines, user


def test_only_what_changed_is_read(home: Home) -> None:
    home.claude("one", [user("tea")])
    path = home.claude("two", [user("coffee")])
    place = home.index
    assert (
        home.update() == f"Read 2 new or changed sessions and dropped 0. There are 2 in {place}\n"
    )
    assert (
        home.update() == f"Read 0 new or changed sessions and dropped 0. There are 2 in {place}\n"
    )
    path.write_bytes(path.read_bytes() + lines([user("milk")]))
    assert (
        home.update() == f"Read 1 new or changed sessions and dropped 0. There are 2 in {place}\n"
    )
    path.unlink()
    assert (
        home.update() == f"Read 0 new or changed sessions and dropped 1. There are 1 in {place}\n"
    )
    assert home.prompts() == ["tea"]


@pytest.mark.parametrize("change", ["shorter", "longer", "same size"])
def test_a_file_that_was_written_anew_is_read_from_the_start(home: Home, change: str) -> None:
    path = home.claude("one", [user("a cup of tea"), user("more tea")])
    home.update()
    records = {
        "shorter": [user("coffee")],
        "longer": [user("a cup of milk"), user("more milk"), user("still more milk")],
        "same size": [user("a cup of TEA"), user("more TEA")],
    }[change]
    home.claude("one", records)
    os.utime(path, (1, 1))
    home.update()
    assert home.prompts() == [record["message"]["content"] for record in records]
    assert home.rows("SELECT records FROM session") == [(len(records),)]


def test_an_empty_file_is_no_session(home: Home) -> None:
    path = home.claude("one", [])
    assert home.update().startswith("Read 0 new")
    path.write_bytes(lines([user("tea")]))
    assert home.update().startswith("Read 1 new")


def test_only_files_where_sessions_are_count(home: Home) -> None:
    path = home.claude("one", [user("tea")])
    below = path.with_suffix("") / "subagents/agent.jsonl"
    below.parent.mkdir(parents=True)
    below.write_bytes(lines([user("a subagent's")]))
    (path.parent / "notes.md").write_text("notes")
    home.update()
    assert home.prompts() == ["tea"]


def test_other_files_in_a_tree_are_ignored(home: Home) -> None:
    home.shipped("desk", at=time.time())
    (home.root / "claude-logs/analytics.db").write_bytes(b"something else")
    (home.root / "claude-logs/desk/notes.jsonl").write_bytes(lines([user("tea")]))
    assert home.run("update").errors == ""
    assert home.prompts() == []


def test_an_archive_is_only_read_on_request_and_stays(home: Home) -> None:
    home.claude("new", [user("tea")])
    home.claude("old", [user("coffee")], tree="zed-logs")
    home.update()
    assert home.prompts() == ["tea"]
    home.update("--archive")
    assert home.rows("SELECT uuid, agent FROM session ORDER BY uuid") == [
        ("new", "claude"),
        ("old", "zed"),
    ]
    assert home.update().startswith("Read 0 new or changed sessions and dropped 0.")
    shutil.rmtree(home.root / "zed-logs")
    assert home.update("--archive").startswith("Read 0 new or changed sessions and dropped 1.")


def test_an_index_of_another_version_is_made_again(home: Home) -> None:
    home.claude("one", [user("tea")])
    home.update()
    with closing(sqlite3.connect(home.index)) as database:
        database.executescript(
            """
            DROP TABLE prompt;
            CREATE TABLE "an ""odd"" one" (session INTEGER REFERENCES session);
            INSERT INTO "an ""odd"" one" SELECT id FROM session;
            PRAGMA user_version = 99;
            """
        )
    assert home.run("find", "tea").errors.startswith("hansard: there's no index yet.")
    assert home.update().startswith("Read 1 new")
    assert home.prompts() == ["tea"]


def test_the_database_of_another_program_is_left_alone(home: Home) -> None:
    home.claude("one", [user("tea")])
    other = home.root / "other.db"
    with closing(sqlite3.connect(other)) as database:
        database.executescript("CREATE TABLE precious (thing TEXT)")
    before = other.read_bytes()
    for words in (["update"], ["find", "tea"]):
        done = home.run(*words, HANSARD_INDEX=str(other))
        assert done.errors == f"hansard: {other} is another program's database\n"
        assert done.status == 1
    assert other.read_bytes() == before
    other.write_text("not a database at all, but a text that's long enough to look at\n" * 20)
    assert home.run("update", HANSARD_INDEX=str(other)).errors == (
        "hansard: the index: file is not a database\n"
    )


def test_the_index_is_only_for_its_owner(home: Home) -> None:
    home.claude("one", [user("tea")])
    home.update()
    assert home.index.stat().st_mode & 0o777 == 0o600


def test_an_index_that_cannot_be_made_is_an_error(home: Home) -> None:
    if os.geteuid() == 0:
        pytest.skip("root can write everywhere")
    home.claude("one", [user("tea")])
    locked = home.root / "locked"
    locked.mkdir(mode=0o500)
    for place, errors in (
        (locked / "index.db", f"{locked}/index.db: permission denied"),
        (locked / "more/index.db", f"the folder {locked}/more can't be made"),
    ):
        done = home.run("update", HANSARD_INDEX=str(place))
        assert (done.text, done.errors, done.status) == ("", f"hansard: {errors}\n", 1)


def test_an_update_goes_on_after_a_file_that_it_cannot_read(home: Home) -> None:
    if os.geteuid() == 0:
        pytest.skip("root can read everything")
    path = home.claude("one", [user("tea")])
    home.claude("two", [user("coffee")])
    path.chmod(0)
    done = home.run("update", "--stale-days", "100000")
    assert done.errors == f"{path}: permission denied\n"
    assert done.text.startswith("Read 1 new or changed sessions")
    assert done.status == 1
    path.chmod(0o600)
    assert home.update().startswith("Read 1 new or changed sessions")
    assert sorted(home.prompts()) == ["coffee", "tea"]


def test_a_folder_that_cannot_be_read_does_not_lose_its_sessions(home: Home) -> None:
    if os.geteuid() == 0:
        pytest.skip("root can read everything")
    path = home.claude("one", [user("tea")])
    home.update()
    path.parent.chmod(0)
    done = home.run("update")
    path.parent.chmod(0o700)
    assert done.errors == f"hansard: {path.parent}: permission denied\n"
    assert done.status == 1
    assert home.prompts() == ["tea"]


@pytest.mark.parametrize("before", ["no index", "another version"])
def test_updates_at_the_same_time(home: Home, before: str) -> None:
    for number in range(40):
        home.claude(f"s{number:02}", [user(f"tea {number}")])
    if before == "another version":
        home.update()
        with closing(sqlite3.connect(home.index)) as database:
            database.execute("PRAGMA user_version = 99")
    command = [PROGRAM, "update", "--stale-days", "100000"]
    running = [
        subprocess.Popen(
            command, env=home.environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        for _ in range(6)
    ]
    for process in running:
        _, errors = process.communicate(timeout=60)
        assert (errors, process.returncode) == (b"", 0)
    assert sorted(home.prompts()) == sorted(f"tea {number}" for number in range(40))


def test_without_logs_the_index_stays_as_it_is(home: Home) -> None:
    message = "hansard: there are no logs here, neither in ~/claude-logs nor in ~/codex-logs\n"
    home.claude("one", [user("tea")])
    home.update()
    (home.root / "claude-logs").rename(home.root / "elsewhere")
    done = home.run("update")
    assert (done.text, done.errors, done.status) == ("", message, 1)
    assert home.prompts() == ["tea"]
    home.index.unlink()
    assert home.run("update").errors == message
    assert not home.index.exists()


def test_an_update_that_was_stopped_can_be_finished(home: Home) -> None:
    for number in range(200):
        home.claude(f"s{number:03}", [user(f"cup {cup}") for cup in range(20)])
    for wait in (0.002, 0.005, 0.01, 0.02):
        process = subprocess.Popen(
            [PROGRAM, "update"],
            env=home.environment(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(wait)
        process.send_signal(signal.SIGKILL)
        process.wait()
    home.update()
    assert home.rows("SELECT count(*), sum(records) FROM session") == [(200, 4000)]
    assert home.rows("SELECT count(*) FROM prompt") == [(4000,)]
    assert home.rows("PRAGMA integrity_check") == [("ok",)]
