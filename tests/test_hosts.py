"""Noticing that a host has stopped sending its logs."""

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from home import ZONE, Home, stamp, user

DAY = 86400
# The tests run hansard in ZONE, where the date can differ from this machine's.
TODAY = datetime.now(ZoneInfo(ZONE))
NOW = TODAY.strftime("%Y-%m-%d %H:%M")
OLD = "2020-01-01 11:00"
ADVICE = "What copies the logs has probably stopped there\n"


def complaint(home: Home, *words: str) -> str:
    done = home.run("update", *words)
    assert done.text.startswith("Read ")
    assert done.status == (1 if done.errors else 0)
    return done.errors


def test_a_host_that_nobody_uses_is_fine_while_it_reports(home: Home) -> None:
    home.claude("one", [user("tea")], host="shed", when=OLD)
    home.shipped("shed", at=time.time())
    assert complaint(home) == ""


def test_a_host_that_stopped_is_reported_in_spite_of_new_sessions(home: Home) -> None:
    home.claude("one", [user("tea")], host="lap", when=NOW)
    home.shipped("lap", at=time.time() - 30 * DAY)
    assert complaint(home).startswith("hansard: nothing has come in 7 days from lap (last ship 2")


def test_without_a_report_the_newest_session_counts(home: Home) -> None:
    home.claude("one", [user("tea")], host="old", when="2019-01-01 11:00")
    home.claude("two", [user("tea")], host="old", when=OLD)
    home.claude("three", [user("tea")], host="desk", when=NOW)
    assert complaint(home) == (
        f"hansard: nothing has come in 7 days from old (newest session {OLD}). {ADVICE}"
    )


def test_a_long_session_counts_until_its_end(home: Home) -> None:
    home.claude("one", [user("tea"), {"timestamp": stamp(NOW)}], when=OLD)
    assert complaint(home) == ""


def test_a_host_with_nothing_to_show_is_reported(home: Home) -> None:
    (home.root / "codex-logs/new").mkdir(parents=True)
    (home.root / "claude-logs/.hidden").mkdir()
    home.shipped("ghost", at=time.time() - 30 * DAY)
    errors = complaint(home)
    assert "new (no last ship and no session with a time)" in errors
    assert "ghost (last ship " in errors
    assert "hidden" not in errors


@pytest.mark.parametrize(("days", "reported"), [(1, False), (0, True), (-1, True)])
def test_a_host_that_is_away_is_left_out_until_its_day(
    home: Home, days: int, reported: bool
) -> None:
    home.claude("one", [user("tea")], host="lap", when=OLD)
    away = home.root / ".local/state/host-away"
    away.mkdir(parents=True)
    (away / "lap").write_text(f"{TODAY.date() + timedelta(days=days)}\n")
    assert ("lap (newest session" in complaint(home)) == reported


def test_a_day_that_is_not_a_date_is_an_error(home: Home) -> None:
    home.claude("one", [user("tea")], host="lap", when=NOW)
    away = home.root / ".local/state/host-away"
    away.mkdir(parents=True)
    (away / "lap").write_text("soon\n")
    assert complaint(home) == f"hansard: {away}/lap should have a date in it, such as 2030-01-31\n"


def test_how_many_days_are_too_many(home: Home) -> None:
    home.shipped("lap", at=time.time() - 3 * DAY)
    assert complaint(home, "--stale-days", "4") == ""
    assert "nothing has come in 2 days from lap" in complaint(home, "--stale-days=2")
