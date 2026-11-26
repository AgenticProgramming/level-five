"""A planning or assist session is given its whole system prompt and its whole
request, whatever their length, on every system.

Windows caps a whole command line at 32,767 characters and Linux caps one
argument at 131,072 bytes. The planning prompt is far past the first, and a
brief's body may run to 65,536 characters, so neither can be trusted to a
command line. The planning and assist sessions are handed their system prompt
in a file written outside every working tree for that session alone, and a
request that would make the command line longer than the system allows
reaches the session as a sentence naming the file it was written to.

The decisions are made by `launching`, and tested here by naming each system
to it. The sessions themselves are run for real, with the shared fake Claude
Code recording what it was handed, and a request that reaches the entry point
on its own command line but is too long for the session's on the system
running the suite — so a session that put it on the command line could not
start at all.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

import conftest
import launching
from operating_system import POSIX, WINDOWS

from test_plan_commit import (
    L5_PLAN,
    PLANNED_WORKFLOW,
    STUB,
    bare_remote,
    make_planning,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_ASSIST = HARNESS_ROOT / "scripts" / "l5-assist"

#: Text carrying what a careless write would change: line endings, a
#: carriage return in the middle, and characters outside ASCII.
AWKWARD_TEXT = "first line\nsecond — café ✓\nthird\r\nlast\n"

#: A request longer than either system lets a command line, or one argument,
#: carry: the longer of the two limits, in characters, and more.
TOO_LONG = "x" * (max(launching.WINDOWS_COMMAND_LINE_LIMIT,
                      launching.POSIX_ARGUMENT_LIMIT) + 1)


def inside_a_working_tree(path: Path) -> bool:
    asked = subprocess.run(["git", "-C", str(path.parent), "rev-parse",
                            "--is-inside-work-tree"], capture_output=True, text=True)
    return asked.returncode == 0 and asked.stdout.strip() == "true"


def test_a_prompt_file_holds_the_prompt_byte_for_byte_outside_every_working_tree():
    path = launching.write_prompt_file(AWKWARD_TEXT, "planner")
    assert path.read_bytes() == AWKWARD_TEXT.encode("utf-8")
    assert Path(tempfile.gettempdir()).resolve() in path.resolve().parents
    assert not inside_a_working_tree(path)


def test_the_working_tree_check_sees_a_file_inside_one(target_root):
    # The control for the absence above: the same question asked of a file in
    # a repository answers that it is inside one.
    inside = target_root / "prompt.md"
    inside.write_text("x", encoding="utf-8")
    assert inside_a_working_tree(inside)


def test_each_session_is_given_a_prompt_file_of_its_own():
    first = launching.write_prompt_file("one", "planner")
    second = launching.write_prompt_file("two", "planner")
    assert first != second
    assert first.read_text(encoding="utf-8") == "one"


def test_a_prompt_file_that_cannot_be_written_is_refused_naming_its_path(
        tmp_path, monkeypatch):
    missing = tmp_path / "no such directory"
    monkeypatch.setattr(launching.tempfile, "mkdtemp", lambda **_: str(missing))
    with pytest.raises(OSError) as refused:
        launching.write_prompt_file("prompt", "planner")
    assert str(missing) in str(refused.value)


def test_a_windows_command_line_fits_only_below_the_windows_limit():
    program = "claude"
    under = [program, "x" * (launching.WINDOWS_COMMAND_LINE_LIMIT - len(program) - 2)]
    at = [program, "x" * (launching.WINDOWS_COMMAND_LINE_LIMIT - len(program) - 1)]
    assert len(subprocess.list2cmdline(at)) == launching.WINDOWS_COMMAND_LINE_LIMIT
    assert launching.fits_on_a_command_line(under, system=WINDOWS)
    assert not launching.fits_on_a_command_line(at, system=WINDOWS)


def test_a_posix_argument_fits_only_below_the_posix_limit_in_bytes():
    limit = launching.POSIX_ARGUMENT_LIMIT
    assert launching.fits_on_a_command_line(["claude", "x" * (limit - 1)], system=POSIX)
    assert not launching.fits_on_a_command_line(["claude", "x" * limit], system=POSIX)
    # Counted in bytes: two-byte characters reach the limit in half as many.
    assert not launching.fits_on_a_command_line(
        ["claude", "é" * (limit // 2 + 1)], system=POSIX)


def test_a_request_that_fits_is_handed_over_as_itself():
    for system in (WINDOWS, POSIX):
        assert launching.request_argument("plan a thing", ["claude", "-p"],
                                          system=system) == ("plan a thing", None)


def test_a_request_too_long_for_windows_is_handed_over_in_a_file_there_only():
    # Longer than a Windows command line, well inside a POSIX argument.
    request = "brief text " * (launching.WINDOWS_COMMAND_LINE_LIMIT // 10)
    handed, path = launching.request_argument(request, ["claude"], system=WINDOWS)
    assert path is not None
    assert handed == launching.REQUEST_IN_A_FILE.format(path=path)
    assert path.read_bytes() == request.encode("utf-8")
    assert not inside_a_working_tree(path)
    assert launching.request_argument(request, ["claude"], system=POSIX) == (request, None)


def recorder(tmp_path: Path, status: int = 0) -> tuple[Path, Path]:
    """A fake Claude Code that records its arguments, and where it records them."""
    log = tmp_path / "handed.json"
    script = tmp_path / "fake_claude.py"
    script.write_text(
        "import json, sys\n"
        f"open({str(log)!r}, 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))\n"
        f"sys.exit({status})\n",
        encoding="utf-8")
    return script, log


def the_request_it_was_handed(argument: str) -> str:
    """The request a session was handed: itself, or the file a sentence names."""
    opening, _, closing = launching.REQUEST_IN_A_FILE.partition("{path}")
    if argument.startswith(opening) and argument.endswith(closing):
        path = Path(argument[len(opening):len(argument) - len(closing)])
        return path.read_text(encoding="utf-8")
    return argument


def test_a_session_started_with_a_request_longer_than_any_argument_starts_and_gets_it(
        tmp_path):
    script, log = recorder(tmp_path)
    status = launching.run_session([sys.executable, str(script), "--flag"], TOO_LONG)
    assert status == 0
    handed = json.loads(log.read_text(encoding="utf-8"))
    assert handed[0] == "--flag"
    assert handed[-1] != TOO_LONG
    assert the_request_it_was_handed(handed[-1]) == TOO_LONG


def handed_in_a_file(argument: str) -> bool:
    opening, _, closing = launching.REQUEST_IN_A_FILE.partition("{path}")
    return argument.startswith(opening) and argument.endswith(closing)


def words_only_the_entry_point_can_carry(entry_point_argv: list[str]) -> list[str]:
    """Words that reach the entry point on its own command line, joined into
    a request the session's longer command line could not carry.

    On macOS and Linux, where one argument is bounded, each word is under the
    bound and the two joined are over it. On Windows, where the whole command
    line is bounded, the words bring the entry point's own line to just under
    the bound; the session's line adds Claude Code's flags and paths to the
    same words, and is over it.
    """
    if not conftest.ON_WINDOWS:
        each = launching.POSIX_ARGUMENT_LIMIT * 3 // 4
        return ["x" * each, "y" * each]
    room = (launching.WINDOWS_COMMAND_LINE_LIMIT - 1
            - len(subprocess.list2cmdline(entry_point_argv)) - 2)
    return ["x" * (room // 2), "y" * (room - room // 2)]


def test_the_planning_session_gets_its_prompt_in_a_file_and_a_request_of_any_length(
        tmp_path):
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning, upstream=True)
    stub = planning.bin_dir / "claude"
    stub.write_text(STUB, encoding="utf-8")
    argv = [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW]
    words = words_only_the_entry_point_can_carry(argv)
    ran = subprocess.run(
        [*argv, *words],
        cwd=planning.root, env=conftest.fake_claude_environment(stub, planning.env()),
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
    assert planning.log.is_file(), ran.stdout + ran.stderr
    handed = planning.session()["argv"][1:]
    assert "--append-system-prompt" not in handed
    prompt_file = Path(handed[handed.index("--append-system-prompt-file") + 1])
    assert prompt_file.read_text(encoding="utf-8").strip()
    assert not inside_a_working_tree(prompt_file)
    # The request was the developer's words joined, and the session was given
    # all of them in a file, since its command line could not carry them.
    assert handed_in_a_file(handed[-1])
    assert " ".join(words) in the_request_it_was_handed(handed[-1])


def test_the_assist_session_gets_its_prompt_in_a_file_its_question_whole_and_its_status(
        tmp_path):
    script, log = recorder(tmp_path, status=5)
    argv = [sys.executable, str(L5_ASSIST)]
    question = words_only_the_entry_point_can_carry(argv)
    ran = subprocess.run(
        [*argv, *question], cwd=tmp_path,
        env=conftest.fake_claude_environment(script), stdin=subprocess.DEVNULL,
        capture_output=True)
    # The session's own status is the one l5-assist ends with: on macOS and
    # Linux because the session replaced it, on Windows because it waited.
    assert ran.returncode == 5, ran.stderr
    handed = json.loads(log.read_text(encoding="utf-8"))
    prompt_file = Path(handed[handed.index("--append-system-prompt-file") + 1])
    assert prompt_file.read_text(encoding="utf-8").strip()
    assert not inside_a_working_tree(prompt_file)
    assert handed_in_a_file(handed[-1])
    assert the_request_it_was_handed(handed[-1]) == " ".join(question)
