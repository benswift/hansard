"""The words that the program takes."""

import subprocess
from pathlib import Path

import pytest

from home import PROGRAM, Home


def test_help_goes_where_results_go(home: Home) -> None:
    for words in (["help"], ["--help"], ["find", "--help"], ["update", "-h"]):
        done = home.run(*words)
        assert done.text.startswith("hansard keeps a record of what people typed")
        assert (done.errors, done.status) == ("", 0)


def test_output_that_cannot_be_written_is_an_error(home: Home) -> None:
    full = Path("/dev/full")
    if not full.exists():
        pytest.skip("only Linux has a device that's always full")
    with full.open("w") as output:
        done = subprocess.run(
            [PROGRAM, "help"],
            env=home.environment(),
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    assert "standard output" in done.stderr
    assert done.returncode != 0


@pytest.mark.parametrize(
    ("words", "errors"),
    [
        (["search"], "there's no command search"),
        (["find"], "find needs a word to look for"),
        (["find", "tea", "--colour"], "there's no option --colour"),
        (["find", "tea", "-n", "few"], "--limit needs a number, not few"),
        (["find", "tea", "-n", "9" * 20], f"--limit can't be {'9' * 20}"),
        (["find", "tea", "--since"], "--since needs a value"),
        (["find", "tea", "--since", "today"], "--since needs a date such as 2026-12-01, not today"),
        (["find", "tea", "--s", "x"], "--s could be --since or --skip"),
        (["update", "--archive=yes"], "--archive takes no value"),
    ],
)
def test_what_it_does_not_understand(home: Home, words: list[str], errors: str) -> None:
    done = home.run(*words)
    assert done.errors == f"hansard: {errors}. See `hansard help`\n"
    assert (done.text, done.status) == ("", 2)


def test_nothing_at_all(home: Home) -> None:
    done = home.run()
    assert done.errors.startswith("hansard keeps a record")
    assert (done.text, done.status) == ("", 2)


def test_it_needs_a_home(home: Home) -> None:
    environment = home.environment()
    del environment["HOME"]
    done = subprocess.run(
        [PROGRAM, "update"], env=environment, capture_output=True, text=True, check=False
    )
    assert (done.stderr, done.returncode) == ("hansard: HOME isn't set. See `hansard help`\n", 2)


def test_the_version(home: Home) -> None:
    assert home.run("--version").text == "hansard 0.1.0\n"
