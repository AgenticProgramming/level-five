"""The Bash guard reads a command however Windows or a POSIX shell writes it,
reads its payload as UTF-8, and stays deny-only and fail-open; the stop check
reads its payload the same way.

On Windows an agent's Bash tool runs through Git Bash, where a program may be
named by a Windows path, with backslashes, or with its `.exe` suffix, and a
configured test command may be written with backslashes where the agent types
forward slashes, or the other way round. The guard names a command by the
program it starts however it is spelt, compares suite words without regard to
the separator, and reads the hook payload as UTF-8 whatever the locale says —
so a payload carrying a word outside ASCII is still read rather than dropped.
A payload it cannot read still yields no decision, and it never allows.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
from test_a_stage_can_check_its_own_outputs import (  # noqa: F401 - fixtures used by name
    SUBJECT_NAME,
    configured_workflow,
    harness_root,
    one_stale,
    run_hook,
    stop_payload,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
GUARD_PATH = HARNESS_ROOT / "hooks" / "bash_guard.py"


guard = conftest.load_hook(GUARD_PATH.name)

#: A locale that cannot read a word outside ASCII, which is what a payload
#: read in the locale's encoding rather than as UTF-8 would meet.
ASCII_LOCALE = {"PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}


@pytest.mark.parametrize("command", [
    r"C:\Windows\System32\rm.exe -rf build",
    "rm.exe -rf build",
    "rm.EXE -rf build",
    r"'C:\Program Files\Git\usr\bin\rm.exe' -rf build",
    "/usr/bin/rm -rf build",
])
def test_a_mutating_program_is_recognised_however_its_name_is_written(command):
    assert guard.offence(command) is not None, command


@pytest.mark.parametrize("command", [
    r'"C:\Program Files\Git\cmd\git.exe" commit -m wip',
    r"C:\Git\cmd\git.Exe push origin main",
])
def test_a_git_that_mutates_is_recognised_whatever_its_path_and_suffix(command):
    reason = guard.offence(command)
    assert reason is not None and "git" in reason, command


@pytest.mark.parametrize("command", [
    r"C:\Windows\System32\findstr.exe word file",
    r'"C:\Program Files\Git\cmd\git.exe" status',
    r"C:\tools\cat.exe notes.txt",
])
def test_a_read_only_program_written_for_windows_draws_nothing(command):
    # The control for the recognitions above: the same spellings of a command
    # that changes nothing are left to the allowlist.
    assert guard.offence(command) is None, command


SUITES = [
    (".venv/Scripts/python -m pytest tests/ -q",
     r".venv\Scripts\python.exe -m pytest tests\ -q"),
    (r".venv\Scripts\python.exe -m pytest tests\ -q",
     ".venv/Scripts/python -m pytest tests/ -q"),
    ("tools/run checks/", r"tools\run.exe checks\ "),
]


@pytest.mark.parametrize("configured,typed", SUITES)
def test_the_suite_is_recognised_whichever_separator_either_side_wrote(configured, typed):
    suite = guard.configured_command([configured])
    assert guard.offence(typed, suite) is not None, (configured, typed)


@pytest.mark.parametrize("configured,typed", SUITES)
def test_a_single_test_by_either_separator_is_not_the_suite(configured, typed):
    suite = guard.configured_command([configured])
    narrowed = typed.replace("tests\\", "tests\\test_one.py").replace(
        "checks\\", "checks\\one").replace("tests/", "tests/test_one.py")
    assert guard.offence(narrowed, suite) is None, narrowed


def run_guard(payload: bytes, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GUARD_PATH), *arguments], input=payload,
                          capture_output=True, env={**os.environ, **ASCII_LOCALE})


def payload_for(command: str) -> bytes:
    return json.dumps({"tool_input": {"command": command}},
                      ensure_ascii=False).encode("utf-8")


def test_the_guard_reads_a_payload_outside_ascii_whatever_the_locale_says():
    ran = run_guard(payload_for("rm -rf caf\u00e9/ \u2713"))
    assert ran.returncode == 0
    decision = json.loads(ran.stdout.decode("utf-8"))
    assert decision["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_the_ascii_locale_would_not_read_that_payload_as_text():
    # The control: the locale the guard ran under cannot decode those bytes,
    # so a guard reading its payload in the locale's encoding would have
    # decided nothing.
    child = subprocess.run(
        [sys.executable, "-c", "import sys; sys.stdin.read()"],
        input=payload_for("rm caf\u00e9"), capture_output=True,
        env={**os.environ, **ASCII_LOCALE})
    assert child.returncode != 0


@pytest.mark.parametrize("payload", [b"\xff\xfe not utf-8", b"", b"[1, 2]",
                                     b'{"tool_input": "rm -rf /"}'])
def test_a_payload_the_guard_cannot_read_draws_no_decision(payload):
    ran = run_guard(payload)
    assert ran.returncode == 0 and ran.stdout == b""


def test_the_guard_never_allows_anything():
    for command in ("ls", r"C:\tools\cat.exe x", "rm.exe -rf build"):
        ran = run_guard(payload_for(command))
        assert b'"allow"' not in ran.stdout


def test_the_stop_check_reads_a_payload_outside_ascii_whatever_the_locale_says(
        harness_root, one_stale):
    hook = harness_root / "hooks" / "stop_check.py"
    payload = stop_payload(note="caf\u00e9 \u2713")
    ran = subprocess.run([sys.executable, str(hook), str(one_stale), SUBJECT_NAME],
                         input=payload.encode("utf-8"), capture_output=True,
                         env={**os.environ, **ASCII_LOCALE})
    assert ran.returncode == 0, ran.stderr
    assert json.loads(ran.stdout.decode("utf-8"))["decision"] == "block"


def test_the_stop_check_decides_nothing_on_a_payload_that_is_not_utf8(
        harness_root, one_stale):
    hook = harness_root / "hooks" / "stop_check.py"
    ran = subprocess.run([sys.executable, str(hook), str(one_stale), SUBJECT_NAME],
                         input=b"\xff\xfe", capture_output=True)
    assert ran.returncode == 0 and ran.stdout == b""
    # The control: the same run, given a payload it can read, does block.
    assert run_hook(harness_root, one_stale, SUBJECT_NAME, stop_payload()).stdout.strip()
