"""Start the story a planning session just committed, or say how to run it.

`l5-plan` commits the artifact its session wrote and pushes it, and the
approval menu that ended the session has already said whether to run the story
now: approve and run starts it, approve and exit does not. So this module holds
the mechanism both answers need: deciding whether there is a terminal to ask
at all, launching the run, and rendering the command a run started later is
started with. A launch starts the story by its number, through `--story`,
because the choice was made about exactly that story and a brief split across
stories must not turn the run the developer just chose into a refusal; the
command printed names the story the way every printed `l5-run` command does,
through `brief_key.run_arguments` — by its brief where the caller passes its
recorded key and knows of no other story carrying it, and by `--story`
otherwise. Beside it is the command that goes back to a planning session that
ended with a draft and no story, `l5-plan --resume`, named the same way.

Every function returns what happened rather than printing it, the way
`plan_commit` does, so `l5-plan`'s `report()` remains the one place the
developer-facing wording lives. Nothing here prompts and nothing here reads a
reply: the approval menu is `plan_approval`'s and the reading of its answers
`plan_mandate`'s.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import TextIO

import brief_key
import launching
import requester
import terminal_input


def can_prompt(stream: TextIO) -> bool:
    """Whether there is a terminal on `stream` for a person to be asked at.

    Everything that asks a person asks this first — the approval menu, before
    it shows anything, and its reader, before it reads, and the scripts, to
    decide whether to stamp, to propose a workflow or to list stories at all —
    so it is answered here once rather than spelled in each. Two spellings of
    one question are two answers that can disagree.

    A stream that cannot say whether it is a terminal is treated as not one, the
    same one-directional bias the rest of the harness takes: the cost of
    answering no is a command printed instead of a menu, and the cost of
    answering yes wrongly is a read that never returns.

    A terminal whose foreground process group is positively another one is not
    one to ask at either: this process is a background job there, and a read
    would have the shell stop it, which is a read that never returns by another
    route. Where the foreground group cannot be determined — a stream with no
    file descriptor, or a terminal that is not this process's controlling
    terminal, which is what a pseudo-terminal in a new session is — the answer
    is the one above, as it was before this check existed. Whether this
    process is a background job is `terminal_input`'s question, because it is
    asked differently on each system; a Windows process never is one. Whether
    the stream is a terminal at all is `terminal_input`'s question too, because
    Windows answers yes for the null device and the answer must be corrected
    there; a closed stream, or one with no `isatty`, is not one.
    """
    if not terminal_input.is_terminal(stream):
        return False
    return not terminal_input.in_the_background(stream)


def run_script(harness_root: Path) -> Path:
    """The `l5-run` sibling of the `l5-plan` the approval was made in.

    The launch and the rendered command take the executable from here rather
    than each spelling it, so what is printed after approve and exit is what
    approve and run would have started.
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
    requested_by: str | None = None,
) -> int:
    """Run the story as a child process, by its number, returning its status.

    The story is named by `--story` and its id, never by its brief: approve
    and run was chosen about exactly that story. No stdout, stderr or capture
    argument is passed at all, so the run inherits the terminal `l5-plan` was
    given and nothing buffers its output.

    `requested_by` is the identity given to the `l5-plan` process that
    approves and runs, with `requester.OPTION`, passed on to the run as that
    same option so the run records it as given. Where none was given nothing
    is passed, and the run reads git itself and records git as the source. It
    reaches the run as one argument of the list, never through a shell, so it
    arrives exactly as given on every system. The command `run_command` prints
    for a person to type carries none, because whoever types it is the one
    asking.

    `cwd` is the directory the run is started in, and it is what makes approve
    and run *continue* in the planning worktree rather than start
    somewhere else: `l5-run` finds the target repository by walking up from
    where it was started, so a run started in the worktree the plan was written
    and committed in is a run whose invoked tree already stands on the story
    branch, and it creates no second worktree and re-cuts no branch. With none
    the working directory is left alone, which is the directory `l5-plan` was
    started in and is what every caller got before this argument existed.

    `l5-run` is started through the interpreter running `l5-plan`, never by
    its shebang, so the launch is the same on every system.
    """
    script, *arguments = _arguments(harness_root, story_id, base)
    if requested_by is not None:
        arguments += [requester.OPTION, requested_by]
    return subprocess.run(
        [*launching.script_argv(Path(script)), *arguments],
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
    space, a `#` or a shell metacharacter must survive being pasted back. The
    shell is the one the developer types into, so the words are joined by
    `launching.printed_command`: for a POSIX shell on macOS and Linux, and for
    PowerShell on Windows, through the interpreter running the harness.
    """
    argv = _arguments(harness_root, story_id, base, key, shared)
    argv[0] = _typed_path(Path(argv[0]))
    return launching.printed_command(argv)


def plan_script(harness_root: Path) -> Path:
    """The `l5-plan` a kept planning session is gone back to through."""
    return harness_root / "scripts" / "l5-plan"


def go_back_command(
    harness_root: Path,
    story_id: str,
    base: str | None = None,
    key: str = "",
    shared: bool = False,
) -> str:
    """The command that goes back to a kept planning session, as it is typed.

    Composed beside `run_command` and on its terms: the story is named by
    `brief_key.run_arguments` — by `key` where one is given and `shared` does
    not say another story carries it, by `--story` and its id otherwise — after
    `--resume`, with `--base` ahead of it where the session was planned with
    one, and the executable is written the way `run_command` writes its own, so
    what is printed can be pasted back.
    """
    argv = [str(plan_script(harness_root))]
    if base is not None:
        argv += ["--base", base]
    argv += ["--resume", *brief_key.run_arguments(story_id, key, shared=shared)]
    argv[0] = _typed_path(Path(argv[0]))
    return launching.printed_command(argv)


def _typed_path(script: Path) -> str:
    try:
        relative = script.relative_to(Path.cwd())
    except ValueError:
        return str(script)
    text = str(relative)
    return text if os.sep in text else f".{os.sep}{text}"
