"""Answers a run holds from git's first answer until the run ends.

A run asks git many short questions, and a few of them have an answer nothing
the run does can change while it is held: where a tree's common git directory
and its repository's main working tree are, which remote answers for a branch
(between the acts that can change it, below), where a push to a remote lands,
and — through the pre-flight — the base's remote-tracking counterpart. This
module is where a run holds those answers, so each is asked of git once in each
such stretch of a run for each location, branch or remote it is asked about.

**The stretch is one run.** `run_story` carries `for_the_run`, which opens a
holding when the run starts and drops it on every way out: a completion, a
refusal, an escalation, a pause that ends the process, and an exception. A
pause that waits in place stays inside the run, so its answers are held across
the wait. A resume is a new run and asks again, including a second run in the
same process. Nothing outside an open run is held and nothing outside one reads
a held answer: there `held` asks every time, which is what planning, the status
command and the command that files queued briefs get. This follows the shape of
the coordinator's module state set once per run (`set_history_dir`,
`set_duration_estimates`) but ends with the run, because its answers are keyed
by paths that code outside a run also asks about.

**Held inside the lookups, not passed around them.** A lookup hands `held` the
question it would have asked of git, and the question answers with what git
said and whether git gave an answer at all. An answer git did not give — a
failure, a path that is not a repository — is not held, so the next reader
asks again and decides exactly as it would have with no holding. Each fact
therefore keeps the one function that asks git for it, and why each held answer
cannot change while it is held is written beside that function.

**Some acts end a holding early.** Where an act of the run could change an
answer of one kind, the run calls `forget` for that kind at the act, and the
next reader asks again. Two acts do this, both for which remote answers for a
branch, since each can write a branch's tracking setting: the run's cut of its
worktree, where `run_story` forgets it, and an agent's turn — an agent may run
`git branch`, whose `--set-upstream-to`, `--track` and `--unset-upstream`
write that setting. No answer of that kind is read between the cut and the
completion report's branch section, so the only agent turn that can come after
one is held is the post-story inspection, after which `_complete` forgets it.
"""
from __future__ import annotations

import functools
from collections.abc import Callable, Hashable
from typing import TypeVar

T = TypeVar("T")

#: The open run's held answers, keyed by (kind, key); None outside a run.
_holding: dict[tuple[str, Hashable], object] | None = None


def open_run() -> dict[tuple[str, Hashable], object] | None:
    """Open a holding for a run starting now, returning whatever it replaces.

    The holding starts empty, so a run never reads an answer an earlier run
    held. What it replaces is handed back for `drop_run` to restore, which is
    only ever something other than None where a run is started inside another.
    """
    global _holding
    previous = _holding
    _holding = {}
    return previous


def drop_run(previous: dict[tuple[str, Hashable], object] | None = None) -> None:
    """Drop the open run's holding, restoring what `open_run` replaced."""
    global _holding
    _holding = previous


def for_the_run(run: Callable[..., T]) -> Callable[..., T]:
    """Hold answers for the length of `run`, and drop them however it ends.

    The holding is dropped in a `finally`, so a return, an exception and a
    pause that returns to end the process all end it the same way.
    """

    @functools.wraps(run)
    def holding(*args, **kwargs) -> T:
        previous = open_run()
        try:
            return run(*args, **kwargs)
        finally:
            drop_run(previous)

    return holding


def held(kind: str, key: Hashable, ask: Callable[[], tuple[T, bool]]) -> T:
    """The answer of `kind` for `key`, asked of git at most once in a run.

    `ask` asks git and answers with what it found and whether git gave an
    answer. Outside a run it is asked every time. Inside one, the first answer
    git gives is held and every later reader is handed it; an answer git did
    not give is handed back unheld, so the next reader asks again.
    """
    if _holding is None:
        return ask()[0]
    slot = (kind, key)
    if slot in _holding:
        return _holding[slot]  # type: ignore[return-value]
    answer, given = ask()
    if given and _holding is not None:
        _holding[slot] = answer
    return answer


def holds(kind: str, key: Hashable) -> bool:
    """Whether the open run holds an answer of `kind` for `key` — that is, git gave one."""
    return _holding is not None and (kind, key) in _holding


def forget(*kinds: str) -> None:
    """Drop every held answer of the named kinds, so the next reader asks again."""
    if _holding is None:
        return
    for slot in [slot for slot in _holding if slot[0] in kinds]:
        del _holding[slot]
