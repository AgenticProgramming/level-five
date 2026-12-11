"""Independent validation for story-313 (brief #522): what an agent and a suite
print is on disk as they print it.

A run could not be watched as it went. Its agent's output reached its log only
when a buffer filled, minutes late on a live run, and its test suite's output
reached nothing until the suite had ended. Written from the story's acceptance
criteria rather than from the implementation:

  * **an agent's line** is in the run's log by the time the harness asks its
    agent for the next one. The agent is a stand-in whose output is handed
    over a line at a time, and which reads the log itself at the moment it is
    asked for another, so what is asserted is what the log held then and not
    what it held once the turn was over. The log holds what it always did. A
    line the disk refuses as it is handed over still stops the turn, naming
    the log;
  * **a suite's output** is in one file in the run's directory while the suite
    goes, whichever stream it prints on. The suite here prints on one stream
    and waits to be told to go on, and is told only once what it printed has
    been read back out of the file; then the same on the other. Every run of
    the suite is in that one file, each opened by a line saying when it
    began, the fresh-clone check's and the revert check's alike;
  * **the check itself** is untouched: its result, its record and the output
    file beside it are what they are for a command run and captured whole, with
    the copy made, refused and failing partway;
  * **an interrupt** still ends the suite before it goes on.

Nothing here invokes a model, sleeps or reads a clock. A suite that waits to be
told something waits at a socket, under a limit (`NEVER_TOLD`) that only fails
one nothing ever told, which is what it meets where its output is not copied
while it goes.
"""
from __future__ import annotations

import errno
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

import agent_runner
import conftest
import disk_faults
import harness_config
import process_tree
import schema_validator
import story_coordinator

import test_a_run_that_cannot_write_stops_with_the_reason as stops
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)
from test_clean_clone_check import ANNOUNCEMENT

#: The limit on a suite waiting to be told to go on, and on this module
#: waiting to hear from one. It only stops what nothing ever told, or never
#: started, from holding up the suite.
NEVER_TOLD = 120

#: The name a run's output file has beside the record of the check that made
#: it, as a caller of the clone runner derives it from its record's.
OUTPUT = story_coordinator.suite_output_file("a-check-of-this-modules.json")


# --------------------------------------------------------------------------
# An agent's output
# --------------------------------------------------------------------------

#: What an agent prints, a line at a time: records, a line that is not one, a
#: line holding characters other programs end a line at, one far longer than
#: any buffer, and a last one.
PRINTED = [
    json.dumps({"type": "system", "subtype": "init"}) + "\n",
    "a program wrote this to the same stream\n",
    json.dumps({"type": "assistant", "message": {
        "content": "one\u2028two\u0085three"}}, ensure_ascii=False) + "\n",
    json.dumps({"type": "user", "message": {"content": "x" * 300_000}}) + "\n",
    json.dumps({"type": "result", "result": "done"}) + "\n",
]


def an_agent_reading(log: Path, held: list[str]):
    """A stand-in for the agent's process, printing `PRINTED` a line at a
    time and keeping in `held` what the log holds each time it is asked for
    another, which the harness asks only once it has dealt with the last."""

    class Agent:
        def __init__(self, command, **keywords):
            self.stdin = io.StringIO()
            self.stdout = self.printing()

        def printing(self):
            for line in PRINTED:
                yield line
                held.append(log.read_bytes().decode("utf-8"))

        def wait(self, timeout=None) -> int:
            return 0

    return Agent


def a_turn(log: Path, cwd: Path) -> agent_runner.AgentResult:
    return agent_runner.run_agent("a prompt", stage="a-stage", cwd=cwd, log_path=log)


def test_each_line_an_agent_prints_is_in_the_log_once_the_harness_has_read_it(
        tmp_path, monkeypatch):
    """The log is an earlier turn's, and what it held stays ahead of this
    one's: the line that opens the turn and then every line as it was
    printed, nothing else."""
    log = tmp_path / "logs" / "a-run.log"
    log.parent.mkdir()
    earlier = "what an earlier turn wrote\n"
    log.write_text(earlier, encoding="utf-8", newline="\n")
    held: list[str] = []
    monkeypatch.setattr(agent_runner.subprocess, "Popen", an_agent_reading(log, held))

    result = a_turn(log, tmp_path)

    assert result.ok and result.result_text == "done"
    opening = f"\n{agent_runner.TURN_OPENING.format(stage='a-stage')}\n"
    assert held == [earlier + opening + "".join(PRINTED[:count])
                    for count in range(1, len(PRINTED) + 1)]
    assert log.read_bytes().decode("utf-8") == held[-1]


def test_a_line_the_disk_refuses_as_it_is_handed_over_stops_the_turn_naming_the_log(
        tmp_path, monkeypatch):
    """A full disk refuses a line when it is handed to the file, which is
    now at every line rather than whenever a buffer fills. The turn stops
    with the system's words and the log's path, and the agent is stopped. Were
    the refusal not met, the agent would print all it has to and the turn
    would fail waiting for it, the system's words nowhere in why."""
    log = tmp_path / "a-run.log"
    agent = stops.agent_still_working(obeys=True)
    monkeypatch.setattr(agent_runner.subprocess, "Popen", agent)
    monkeypatch.setattr(process_tree, "stop", agent.stop_tree)

    class RefusesTheSecond:
        """The log as it is on a disk that has room for the line opening the
        turn and for nothing after it."""

        def __init__(self, handle):
            self._handle = handle
            self._flushed = 0

        def __getattr__(self, name):
            return getattr(self._handle, name)

        def flush(self):
            self._flushed += 1
            if self._flushed > 1:
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            self._handle.flush()

    monkeypatch.setattr(agent_runner, "open", lambda *arguments, **keywords:
                        RefusesTheSecond(open(*arguments, **keywords)), raising=False)

    with pytest.raises(OSError) as refused:
        a_turn(log, tmp_path)

    assert str(log) in str(refused.value)
    assert os.strerror(errno.ENOSPC) in str(refused.value)
    [started] = agent.started
    assert not started.alive


# --------------------------------------------------------------------------
# A suite's output, while the suite goes
# --------------------------------------------------------------------------

FIRST, SECOND, LAST = ("printed on the ordinary stream", "printed on the error stream",
                       "printed once told twice to go on")

#: A suite that prints on one stream and waits to be told to go on, then the
#: same on the other, so what it printed first is read back while it waits.
WAITS_TO_BE_TOLD = f"""\
import socket, sys
told = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
told.settimeout({NEVER_TOLD})
for stream, words in ((sys.stdout, {FIRST!r}), (sys.stderr, {SECOND!r})):
    print(words, file=stream, flush=True)
    if not told.recv(1):
        sys.exit("nothing told this suite to go on")
print({LAST!r}, flush=True)
"""


def a_program(directory: Path, name: str, source: str) -> Path:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return path


@pytest.fixture
def listening():
    """A socket a suite in another process connects to."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(NEVER_TOLD)
        yield server


def port_of(listening: socket.socket) -> str:
    return str(listening.getsockname()[1])


def the_suite(target: Path, tmp_path: Path, command: str,
              run_dir: Path) -> story_coordinator.CleanCloneResult:
    """The configured suite run in a fresh clone, as the two checks that run
    the whole of it run it: its output file named in the run's directory."""
    run_dir.mkdir(exist_ok=True)
    scratch = tmp_path / "scratch"
    try:
        return story_coordinator.run_clean_clone(
            target, command, None, scratch, output_path=run_dir / OUTPUT)
    finally:
        story_coordinator.remove_tree(scratch, ignore_errors=True)


def test_what_a_suite_prints_on_either_stream_is_in_one_file_while_the_suite_goes(
        target_root, tmp_path, monkeypatch, listening):
    run_dir = tmp_path / "run"
    copy = run_dir / story_coordinator.SUITE_COPY
    program = a_program(tmp_path, "waits.py", WAITS_TO_BE_TOLD)
    real = story_coordinator.SuiteCopy.add
    told: list[socket.socket] = []
    read_back: list[str] = []

    def add(self, piece: bytes) -> None:
        """Copy a piece as ever, and tell the suite to go on once the words
        it is waiting behind are in the file."""
        real(self, piece)
        held = copy.read_text(encoding="utf-8")
        for words in (FIRST, SECOND):
            if words in held and words not in read_back:
                read_back.append(words)
                if not told:
                    told.append(listening.accept()[0])
                told[0].sendall(b".")

    monkeypatch.setattr(story_coordinator.SuiteCopy, "add", add)
    try:
        result = the_suite(target_root, tmp_path, conftest.interpreter_command(
            program, port_of(listening)), run_dir)
    finally:
        for connection in told:
            connection.close()

    assert result.exit_code == 0, result.output_tail
    assert read_back == [FIRST, SECOND]
    held = copy.read_text(encoding="utf-8")
    assert [held.count(words) for words in (FIRST, SECOND, LAST)] == [1, 1, 1]


#: The line each run of the suite opens its part of the file with, and when it
#: says the run began.
OPENING = re.compile(re.escape(story_coordinator.SUITE_BEGAN).replace(
    re.escape("{when}"), "(?P<when>.+)"))


def openings(copy: str) -> list[int]:
    """Where in a copy's lines each run of the suite opens, each one a line of
    its own naming a moment that can be read back."""
    found = [(index, OPENING.fullmatch(line))
             for index, line in enumerate(copy.split("\n"))]
    for _, opening in found:
        if opening:
            time.strptime(opening["when"], story_coordinator.HISTORY_TIMESTAMP_FORMAT)
    return [index for index, opening in found if opening]


def test_each_run_of_the_suite_is_opened_by_a_line_saying_when_it_began(
        target_root, tmp_path):
    """Two runs, each leaving its last line unfinished, in the one file, after
    the half a line a run killed before them left: each opening is still a
    line of its own, and what each run printed stands beneath its own."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / story_coordinator.SUITE_COPY).write_text(
        "half a line a killed run left", encoding="utf-8")
    for words in ("what the first run printed", "what the second run printed"):
        program = a_program(tmp_path, "unfinished.py",
                            f"import sys\nsys.stdout.write({words!r})\n")
        assert the_suite(target_root, tmp_path, conftest.interpreter_command(program),
                         run_dir).exit_code == 0

    copy = (run_dir / story_coordinator.SUITE_COPY).read_text(encoding="utf-8")

    first, second = openings(copy)
    lines = copy.split("\n")
    assert lines[:first] == ["half a line a killed run left"]
    assert lines[first + 1:second] == ["what the first run printed"]
    assert lines[second + 1:] == ["what the second run printed", ""]


def test_a_run_copies_every_whole_suite_run_it_makes_the_revert_checks_among_them(
        target_root, harness, capsys):
    """A run whose writing stage edits outside its confinement, so the revert
    check runs the suite as well as the check before the verifier does. Each
    is announced in the run's history, and the file holds that many runs,
    each with what the configured command printed."""
    ran = stops.run(target_root, harness,
                    stops.Runner(target_root, governed_edit=True), capsys)
    assert ran.code == 0, ran.err
    announced = [entry["artifacts"] for entry in stops.history_of(target_root)
                 if entry["event"] == ANNOUNCEMENT]
    assert len(set(map(str, announced))) > 1, announced

    copy = (stops.run_dir_of(target_root) / story_coordinator.SUITE_COPY).read_text(
        encoding="utf-8")

    opened = openings(copy)
    assert len(opened) == len(announced)
    lines = copy.split("\n")
    command = harness_config.load_config(target_root)["test_command"]
    _, _, printed = command.partition(" ")
    assert [lines[index + 1].strip() for index in opened] == [printed] * len(opened)


# --------------------------------------------------------------------------
# The check itself
# --------------------------------------------------------------------------

#: A suite that fails, printing on both streams by turns far more than a pipe
#: holds: line endings of both kinds, a byte that is not UTF-8, a character
#: that is not ASCII and a last line left unfinished on each.
FAILS_AT_LENGTH = r"""
import sys
out, err = sys.stdout.buffer, sys.stderr.buffer
out.write(b"ended as Windows ends a line\r\n")
out.write("café ".encode("utf-8") + b"\xff\n")
for number in range(4000):
    out.write(b"ordinary output, line %d\n" % number)
    out.flush()
    err.write(b"error output, line %d\r\n" % number)
    err.flush()
out.write(b"the last of the ordinary output")
err.write(b"the last of the error output")
sys.exit(3)
"""


def nothing_in_the_way(copy: Path):
    return disk_faults.Disk()


def a_directory_in_its_place(copy: Path):
    copy.mkdir(parents=True)
    return disk_faults.Disk()


def a_disk_that_fills_at_its_second_write(copy: Path):
    return disk_faults.Disk(disk_faults.nth(2, disk_faults.on(copy, disk_faults.WRITE)))


COPIES = {
    "made": nothing_in_the_way,
    "refused": a_directory_in_its_place,
    "failing partway": a_disk_that_fills_at_its_second_write,
}


@pytest.mark.parametrize("copied", list(COPIES))
def test_the_checks_result_record_and_output_file_are_the_same_whatever_the_copy_does(
        target_root, tmp_path, monkeypatch, copied):
    """Each against the command run and captured whole, which is how the
    check ran it before there was a copy: the exit status, and the two
    streams' text one after the other."""
    program = a_program(tmp_path, "fails.py", FAILS_AT_LENGTH)
    whole = subprocess.run([sys.executable, str(program)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
    output = whole.stdout + whole.stderr
    assert whole.returncode == 3
    assert "ended as Windows ends a line\ncafé \ufffd\n" in output
    run_dir = tmp_path / "run"
    copy = run_dir / story_coordinator.SUITE_COPY
    disk = COPIES[copied](copy)

    with disk.installed(monkeypatch):
        result = the_suite(target_root, tmp_path,
                           conftest.interpreter_command(program), run_dir)

    record = result.as_record()
    assert schema_validator.validate(
        record, schema_validator.load_schema("clean-clone-result")) == []
    assert record["ran"] is True and record["exit_code"] == whole.returncode
    assert record["output_tail"] == output[-story_coordinator.CLEAN_CLONE_OUTPUT_TAIL:]
    assert "reason" not in record
    assert Path(record["output_path"]) == run_dir / OUTPUT
    assert (run_dir / OUTPUT).read_bytes().decode("utf-8") == output

    # What became of the copy is what the case is.
    if copied == "refused":
        assert copy.is_dir()
        return
    held = copy.read_bytes()
    complete = all(line in held for line in (
        b"ordinary output, line 3999\n", b"error output, line 3999\r\n",
        b"the last of the ordinary output", b"the last of the error output"))
    assert complete == (copied == "made")
    assert bool(disk.refused) == (copied == "failing partway")


#: A suite that says it has started and then waits to be told something that
#: never comes, so that only being ended from outside ends it.
WAITS_FOR_GOOD = f"""\
import socket, sys
told = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
told.settimeout({NEVER_TOLD})
told.recv(1)
"""


def test_an_interrupted_run_ends_its_suite_before_it_goes_on(
        target_root, tmp_path, monkeypatch, listening):
    """The interrupt lands while the harness waits for a suite that has
    started and will not end by itself. By the time it goes on out of the
    check the suite's process has gone, which is the end of the connection it
    held open: were it still there, reading from it would meet the limit."""
    program = a_program(tmp_path, "waits.py", WAITS_FOR_GOOD)
    held: list[socket.socket] = []

    class Interrupted(threading.Thread):
        """What the harness waits on while its suite goes: the first wait on
        one is interrupted once the suite has started."""

        def join(self, timeout: float | None = None) -> None:
            if held:
                return super().join(timeout)
            held.append(listening.accept()[0])
            raise KeyboardInterrupt

    # In place of the coordinator's own name for it alone, so that nothing
    # else waiting on a thread meanwhile is interrupted.
    known = dict(vars(threading), Thread=Interrupted)
    monkeypatch.setattr(story_coordinator, "threading", types.SimpleNamespace(**known))

    with pytest.raises(KeyboardInterrupt):
        the_suite(target_root, tmp_path, conftest.interpreter_command(
            program, port_of(listening)), tmp_path / "run")

    [connection] = held
    with connection:
        connection.settimeout(NEVER_TOLD)
        try:
            assert connection.recv(1) == b""
        except ConnectionResetError:
            # How Windows says the process at the other end was ended.
            pass
