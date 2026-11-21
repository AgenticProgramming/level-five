"""Offer to run the story a planning session just committed.

`l5-plan` commits the artifact its session wrote and pushes it, and the
script that just committed the artifact is the thing best placed to offer to
run it, so this module holds the mechanism: deciding whether there is a
terminal to ask at all, deciding run or skip from the developer's reply,
launching the run, and rendering the command a skipped run would have been
started with. A launch starts the story it was offered by its number, through
`--story`, because the offer knows exactly which story it means and a brief
split across stories must not turn the run the developer just chose into a
refusal; the command printed names the story the way every printed `l5-run`
command does, through `brief_key.run_arguments` — by its brief where the
caller passes its recorded key and knows of no other story carrying it, and by
`--story` otherwise.

Every function returns what happened rather than printing it, the way
`plan_commit` does, so `l5-plan`'s `report()` remains the one place the
developer-facing wording lives. Nothing here prompts, and nothing here decides
what the offer is worth: the script asks, this module answers.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import TextIO

import brief_key


def can_prompt(stream: TextIO) -> bool:
    """Whether there is a terminal on `stream` for the offer to be made to.

    Both halves of the offer ask this — the script, to decide whether to write
    the prompt at all, and `should_run` below, to decide whether to read — so it
    is answered here once rather than spelled in each. Two spellings of one
    question are two answers that can disagree.

    A stream that cannot say whether it is a terminal is treated as not one, the
    same one-directional bias the rest of the harness takes: the cost of
    answering no is a command printed instead of a prompt, and the cost of
    answering yes wrongly is a read that never returns.

    A terminal whose foreground process group is positively another one is not
    one to ask at either: this process is a background job there, and a read
    would have the shell stop it, which is a read that never returns by another
    route. Where the foreground group cannot be determined — a stream with no
    file descriptor, or a terminal that is not this process's controlling
    terminal, which is what a pseudo-terminal in a new session is — the answer
    is the one above, as it was before this check existed.
    """
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty):
        return False
    try:
        if not isatty():
            return False
    except ValueError:
        # A closed stream raises rather than answering. It is not a terminal.
        return False
    return not _in_the_background(stream)


def _in_the_background(stream: TextIO) -> bool:
    """Whether `stream`'s terminal positively has another foreground group.

    Answers False wherever that cannot be determined, so a caller falls back on
    the terminal answer alone.
    """
    try:
        foreground = os.tcgetpgrp(stream.fileno())
        own = os.getpgrp()
    except (AttributeError, OSError, ValueError):
        return False
    return foreground != own


def should_run(stream: TextIO) -> bool:
    """Whether the developer's reply on `stream` asks for the run to start.

    An empty line — Enter alone — runs it; any other reply skips. The reply is
    read once and never re-asked, so a developer who types something the offer
    does not recognise is not held at a prompt.

    A stream that is not a terminal skips *without reading*, and so does a read
    that reaches end of input, which is what keeps a scripted or cron
    invocation from blocking on a prompt nothing can answer.
    """
    if not can_prompt(stream):
        return False
    reply = stream.readline()
    if reply == "":
        return False
    return reply.strip() == ""


def run_script(harness_root: Path) -> Path:
    """The `l5-run` sibling of the `l5-plan` this offer was made from.

    The launch and the rendered command take the executable from here rather
    than each spelling it, so what is printed on the skip path is what the run
    path would have started.
    """
    return harness_root / "scripts" / "l5-run"


def _arguments(
    harness_root: Path,
    story_id: str,
    base: str | None,
    key: str = "",
    shared: bool = False,
) -> list[str]:
    argv = [
        str(run_script(harness_root)),
        *brief_key.run_arguments(story_id, key, shared=shared),
    ]
    if base is not None:
        argv += ["--base", base]
    return argv


def launch_run(
    harness_root: Path,
    story_id: str,
    base: str | None = None,
    cwd: Path | None = None,
) -> int:
    """Run the story as a child process, by its number, returning its status.

    The story is named by `--story` and its id, never by its brief: the offer
    knows exactly which story it means. No stdout, stderr or capture argument is passed at all, so the run inherits
    the terminal `l5-plan` was given and nothing buffers its output.

    `cwd` is the directory the run is started in, and it is what makes an
    accepted offer *continue* in the planning worktree rather than start
    somewhere else: `l5-run` finds the target repository by walking up from
    where it was started, so a run started in the worktree the plan was written
    and committed in is a run whose invoked tree already stands on the story
    branch, and it creates no second worktree and re-cuts no branch. With none
    the working directory is left alone, which is the directory `l5-plan` was
    started in and is what every caller got before this argument existed.
    """
    return subprocess.run(
        _arguments(harness_root, story_id, base),
        cwd=None if cwd is None else str(cwd),
    ).returncode


def run_command(
    harness_root: Path,
    story_id: str,
    base: str | None = None,
    key: str = "",
    shared: bool = False,
) -> str:
    """The command that runs the story, as it must be typed.

    The story is named by `brief_key.run_arguments`: by `key`, its recorded
    brief key, where one is given and `shared` does not say another story
    carries it too, and by `--story` and its id otherwise.

    The executable is the same one `launch_run` uses, made relative to the
    current directory when it lies beneath it and left absolute otherwise, so
    what is printed can be pasted back. A relative path that carries no
    separator is written with a leading `./`, because a bare name is looked up
    on PATH rather than in the current directory.

    Every argument is shell-quoted where it needs to be, so that splitting
    the printed command as a shell does yields exactly the arguments it was
    composed from: a key is whatever a tracker answered, and one holding a
    space, a `#` or a shell metacharacter must survive being pasted back.
    """
    argv = _arguments(harness_root, story_id, base, key, shared)
    argv[0] = _typed_path(Path(argv[0]))
    return shlex.join(argv)


def _typed_path(script: Path) -> str:
    try:
        relative = script.relative_to(Path.cwd())
    except ValueError:
        return str(script)
    text = str(relative)
    return text if os.sep in text else f".{os.sep}{text}"
