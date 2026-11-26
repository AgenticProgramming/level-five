"""On Windows a long command holds the machine from idle sleep while it runs,
lets go when it ends however it ends, and says so once where it cannot.

`keep_awake.held_awake` holds idle sleep off for the life of the process that
asks. On Windows that is `SetThreadExecutionState`, asked to hold the system
continuously for the calling thread, which Windows lets go of when the thread
or the process ends; the block also asks Windows to let go on the way out.
Where Windows will not hold it, or cannot be asked, the command proceeds and
says so once on stderr, as it does on macOS and Linux.

The Windows half runs on every machine here, given a stand-in for the call;
on Windows the call itself is made.
"""
from __future__ import annotations

import threading

import pytest

import conftest
import keep_awake
from operating_system import WINDOWS

WHAT = "a long command of this module's"
HOLD = keep_awake.ES_CONTINUOUS | keep_awake.ES_SYSTEM_REQUIRED
LET_GO = keep_awake.ES_CONTINUOUS


class ExecutionState:
    """A stand-in for `SetThreadExecutionState`, recording each ask and its thread."""

    def __init__(self, answer: int = 1, raises: Exception | None = None):
        self.answer, self.raises = answer, raises
        self.asked: list[tuple[int, int]] = []

    def __call__(self, flags: int) -> int:
        self.asked.append((flags, threading.get_ident()))
        if self.raises is not None:
            raise self.raises
        return self.answer

    @property
    def flags(self) -> list[int]:
        return [flags for flags, _ in self.asked]


class NeverSpawned:
    def __call__(self, *arguments, **options):
        raise AssertionError("no inhibitor process is started on Windows")


def held(state: ExecutionState, *, raising: Exception | None = None):
    with keep_awake.held_awake(WHAT, system=WINDOWS,
                               which=lambda name: f"/bin/{name}",
                               spawn=NeverSpawned(), execution_state=state) as hold:
        assert state.flags == [HOLD]
        if raising is not None:
            raise raising
        return hold


def test_windows_is_asked_to_hold_the_machine_while_the_block_runs_and_to_let_go(capsys):
    state = ExecutionState()
    assert held(state) is None
    assert state.flags == [HOLD, LET_GO]
    # Asked and let go on one thread, which is the thread Windows holds it for.
    assert len({thread for _, thread in state.asked}) == 1
    assert capsys.readouterr().err == ""


def test_the_hold_is_let_go_when_the_block_ends_by_raising():
    state = ExecutionState()
    with pytest.raises(KeyboardInterrupt):
        held(state, raising=KeyboardInterrupt())
    assert state.flags == [HOLD, LET_GO]


@pytest.mark.parametrize("state", [ExecutionState(answer=0),
                                   ExecutionState(raises=OSError("kernel32"))],
                         ids=["refused", "cannot be asked"])
def test_where_windows_will_not_hold_it_the_block_runs_and_says_so_once(capsys, state):
    assert held(state) is None
    # Nothing was held, so nothing is let go.
    assert state.flags == [HOLD]
    captured = capsys.readouterr()
    assert captured.out == ""
    [line] = captured.err.splitlines()
    assert WHAT in line


@conftest.windows_only("SetThreadExecutionState, which only Windows has")
def test_on_windows_the_execution_state_is_held_and_let_go_for_real(capsys):
    with keep_awake.held_awake(WHAT) as hold:
        assert hold is None
    assert capsys.readouterr().err == ""
