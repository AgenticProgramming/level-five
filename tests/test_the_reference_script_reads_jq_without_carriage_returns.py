"""The reference tracker script reads no carriage return into anything it
takes from jq, in the template and in this repository's installed copy.

Windows' native jq ends every line it writes with CR LF, so every item of a
multi-line `jq -r` list but the last kept a CR that the shell does not strip:
the paths a query searches for among them. Both copies run jq with `-b`,
which writes the bytes as they are, wherever a one-time probe shows jq takes
it, and plain jq where it does not — a jq too old to know the switch runs as
it always did.

A stand-in jq stands for Windows' here, on every system: it writes CR LF
unless it is given `-b`. Told it is too old, it refuses `-b` and writes LF.
Each copy answers a query against the suite's stub tracker under it, and the
searches the stub recorded are read for a carriage return.

The probe defines nothing where there is no jq, so a machine without one is
still told so by each copy's own check for its tools: each copy is run with a
PATH holding the stub tracker alone.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

import command_words
import launching
from test_filed_query import (  # noqa: F401 - the shared stub tracker and its readers
    ASKED,
    AN_ENTRY,
    INSTALLED_SCRIPT,
    INTERPRETER,
    JQ,
    QUERY_JOB,
    STUB_ENVIRONMENT,
    TEMPLATE_SCRIPT,
    TRANSIENT_EXIT,
    asked,
    ledger_state,
    needs_jq,
    run_the_sync,
    stub_tracker,
)

#: The variables the stand-in reads: the real jq it hands the work to, the
#: file it records every call in, and whether it is a jq too old to know `-b`.
REAL_JQ_VARIABLE = "L5_REAL_JQ"
JQ_LOG_VARIABLE = "L5_JQ_LOG"
KNOWS_NO_BINARY_VARIABLE = "L5_JQ_KNOWS_NO_BINARY"

#: The switch both copies run jq with where jq takes it.
BINARY = "-b"

STAND_IN_JQ = f'''#!INTERPRETER
"""A stand-in jq. As Windows' native jq does, it ends every line it writes
with CR LF unless it is given {BINARY}. Told it is too old to know {BINARY}, it
refuses that switch and writes LF, as such a jq does on macOS and Linux."""
import json, os, subprocess, sys

words = sys.argv[1:]
with open(os.environ["{JQ_LOG_VARIABLE}"], "a", encoding="utf-8") as log:
    log.write(json.dumps(words) + "\\n")
binary = "{BINARY}" in words
too_old = bool(os.environ.get("{KNOWS_NO_BINARY_VARIABLE}"))
if binary and too_old:
    sys.stderr.write("jq: Unknown arguments: {BINARY}\\n")
    sys.exit(2)
ran = subprocess.run([os.environ["{REAL_JQ_VARIABLE}"],
                      *[word for word in words if word != "{BINARY}"]],
                     stdout=subprocess.PIPE)
written = ran.stdout.replace(b"\\r\\n", b"\\n")
if not binary and not too_old:
    written = written.replace(b"\\n", b"\\r\\n")
sys.stdout.buffer.write(written)
sys.stdout.flush()
sys.exit(ran.returncode)
'''

#: The line in both copies that runs jq with the switch, and the same line
#: without it, which the control below puts in its place.
RUNS_BINARY = f'jq() {{ command jq {BINARY} "$@"; }}'
RUNS_PLAIN = 'jq() { command jq "$@"; }'

COPIES = {"the template": TEMPLATE_SCRIPT, "the installed copy": INSTALLED_SCRIPT}


def under_the_stand_in(tmp_path: Path, monkeypatch, *, too_old: bool = False) -> tuple[Path, Path]:
    """The stub tracker and the stand-in jq first on PATH for the process.

    The query is put through `filed_query.query`, which launches its command
    with this process's environment. Answers the stub's ledger and the
    stand-in's record of its calls.
    """
    environment, ledger = stub_tracker(tmp_path)
    directory = tmp_path / "jq-bin"
    directory.mkdir()
    stand_in = directory / "jq"
    stand_in.write_text(
        STAND_IN_JQ.replace("INTERPRETER", launching.posix_path(sys.executable)),
        encoding="utf-8")
    stand_in.chmod(0o755)
    calls = tmp_path / "jq-calls.jsonl"
    for name in STUB_ENVIRONMENT:
        monkeypatch.setenv(name, environment[name])
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{environment['PATH']}")
    monkeypatch.setenv(REAL_JQ_VARIABLE, JQ)
    monkeypatch.setenv(JQ_LOG_VARIABLE, str(calls))
    if too_old:
        monkeypatch.setenv(KNOWS_NO_BINARY_VARIABLE, "1")
    else:
        monkeypatch.delenv(KNOWS_NO_BINARY_VARIABLE, raising=False)
    return ledger, calls


def query_through(script: Path, tmp_path: Path):
    """A question put to `script`'s query job about the paths the suite asks."""
    command = command_words.join([INTERPRETER, launching.posix_path(script), QUERY_JOB])
    return asked(command, tmp_path)


def searched(ledger: Path) -> list[str]:
    return ledger_state(ledger)["searches"]


def jq_calls(calls: Path) -> list[list[str]]:
    return [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]


def carriage_returns(searches: list[str]) -> list[str]:
    """The searches holding a carriage return."""
    return [one for one in searches if "\r" in one]


def searched_for_every_path(searches: list[str]) -> bool:
    return all(any(path in one for one in searches) for path in ASKED)


@needs_jq
@pytest.mark.parametrize("copy", sorted(COPIES))
def test_a_jq_that_writes_cr_lf_puts_no_carriage_return_into_what_the_script_searches(
        copy, tmp_path, monkeypatch):
    ledger, calls = under_the_stand_in(tmp_path, monkeypatch)

    answer = query_through(COPIES[copy], tmp_path)

    assert answer.answered, answer.reason
    searches = searched(ledger)
    assert searched_for_every_path(searches), searches
    assert carriage_returns(searches) == []
    assert all(BINARY in words for words in jq_calls(calls))


@needs_jq
def test_the_same_jq_run_without_the_switch_puts_a_carriage_return_there(
        tmp_path, monkeypatch):
    # The control for the checks above: the template with its jq run plain,
    # under the same stand-in, reads the CR Windows' jq writes into a value it
    # took from jq — the query fails on it, or searches for it — so the checks
    # above are looking where that would show.
    source = TEMPLATE_SCRIPT.read_text(encoding="utf-8")
    assert RUNS_BINARY in source
    plain = tmp_path / "plain" / TEMPLATE_SCRIPT.name
    plain.parent.mkdir()
    plain.write_text(source.replace(RUNS_BINARY, RUNS_PLAIN), encoding="utf-8")
    ledger, _calls = under_the_stand_in(tmp_path, monkeypatch)

    answer = query_through(plain, tmp_path)

    searches = searched(ledger)
    assert not answer.answered or carriage_returns(searches), (answer, searches)
    assert "\r" in answer.reason or carriage_returns(searches), (answer, searches)


@needs_jq
@pytest.mark.parametrize("copy", sorted(COPIES))
def test_a_jq_too_old_for_the_switch_runs_as_it_always_did(copy, tmp_path, monkeypatch):
    ledger, calls = under_the_stand_in(tmp_path, monkeypatch, too_old=True)

    answer = query_through(COPIES[copy], tmp_path)

    assert answer.answered, answer.reason
    searches = searched(ledger)
    assert searched_for_every_path(searches), searches
    assert carriage_returns(searches) == []
    made = jq_calls(calls)
    # The one probe asked for the switch; nothing the script did after it did.
    assert [words for words in made if BINARY in words] == [made[0]]
    assert len(made) > 1


# --------------------------------------------------------------------------
# A machine with no jq is told so
# --------------------------------------------------------------------------

#: What each copy's check for its tools says where jq is not found.
JQ_MISSING = "jq is not on PATH"

#: The shell the copies are run under, as a path, resolved while PATH still
#: finds it: below it is started with a PATH holding no directory a jq is in,
#: where its name alone would not be found either.
SHELL = INTERPRETER if os.path.isabs(INTERPRETER) else shutil.which(INTERPRETER)


def holding_no_jq(environment: dict) -> str:
    """A PATH holding the stub tracker's directory and nothing else.

    `gh` is found there, so the check for the tools gets as far as jq, and no
    jq is: the stub tracker writes only a `gh`. Nothing either job starts
    before that check is a program a PATH would be searched for.
    """
    return environment["PATH"].split(os.pathsep, 1)[0]


@pytest.mark.parametrize("copy", sorted(COPIES))
def test_a_query_with_no_jq_on_path_fails_saying_jq_is_missing(copy, tmp_path, monkeypatch):
    environment, _ledger = stub_tracker(tmp_path)
    for name in STUB_ENVIRONMENT:
        monkeypatch.setenv(name, environment[name])
    monkeypatch.setenv("PATH", holding_no_jq(environment))

    command = command_words.join([SHELL, launching.posix_path(COPIES[copy]), QUERY_JOB])
    answer = asked(command, tmp_path)

    assert answer.answered is False
    assert JQ_MISSING in answer.reason, answer.reason


@pytest.mark.parametrize("copy", sorted(COPIES))
def test_a_sync_with_no_jq_on_path_is_transient_and_says_jq_is_missing(copy, tmp_path):
    environment, _ledger = stub_tracker(tmp_path)
    environment["PATH"] = holding_no_jq(environment)

    result = run_the_sync(COPIES[copy], tmp_path, environment, key="k-no-jq",
                          payload=AN_ENTRY, interpreter=SHELL)

    # A later sweep on a machine that has jq files the entry, so the entry
    # stays pending rather than failing for good.
    assert result.returncode == TRANSIENT_EXIT, (result.returncode, result.stderr)
    assert JQ_MISSING in result.stderr, result.stderr
