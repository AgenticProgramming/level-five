"""The one module that starts git for the harness.

Every module that runs git runs it through here, so there is one statement of
how git's output is read and how its input is written, and it changes no byte
in either direction on any system.

What git writes is captured as bytes. A caller that asks for bytes is handed
exactly those bytes; a caller that asks for text is handed them decoded as
UTF-8 with no line ending translated, the caller saying what a byte that is
not UTF-8 becomes: `"surrogateescape"` keeps it, so a name read here and
handed back to git points at the same file, and `"replace"` turns it into a
replacement character, so the text can always be written into a message, a
plan or a prompt. Reading git's output through a text-mode pipe instead
turns every carriage return and line feed, and every carriage return on its
own, into a line feed on every system, so a file that really holds Windows
line endings loses them even on a Mac.

What a caller hands git is written as bytes. A caller handing text has it
encoded as UTF-8, a surrogate-escaped byte going back out as the byte it came
from. Writing git's input through a text-mode pipe instead turns every line
feed into a carriage return and a line feed on Windows, so git is handed a
patch that no longer matches the files and refuses it.

What git writes to its error stream always comes back as text a report can
write — decoded with replacement whatever the caller asked of the ordinary
output — because a report of git's words ends up in a run's records and on a
terminal, and a byte that is not UTF-8 kept in it stops the write. That
decoding is `git_words.error_output`'s, the module that states how the
harness reports git's words, so this module reads no error stream itself.

A command sent to a remote is started through `process_tree`, with its output
going to files and the environment `launching.remote_git_environment` gives,
and is waited on under a bound and stopped with everything it started when
the bound passes; see `bounded`.

Git is started through the `subprocess` module's own `run` and through
`process_tree.start`, looked up when each command is started, so a test that
watches or replaces either sees every git the harness starts. A git that
cannot be started raises the `OSError` the system gave, exactly as each
caller's own call did, so each caller decides what that means as it always
has. Nothing here asks which system it is on: bytes are bytes everywhere, so
this module is not part of the platform layer. It imports none of the modules
that call it and keeps no state.
"""
from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import git_words
import launching
import process_tree

#: The program every command here starts.
GIT = "git"

#: How a caller's text input is turned into the bytes git is handed: UTF-8,
#: a surrogate-escaped byte going back out as the byte it came from.
INPUT_ERRORS = "surrogateescape"


def command(root: Path | str, *args: str) -> list[str]:
    """The argument list that runs git with `args` in the repository at `root`."""
    return [GIT, "-C", str(root), *args]


def decoded(output: bytes | None, errors: str) -> str:
    """`output` as UTF-8 text with no line ending translated."""
    return (output or b"").decode("utf-8", errors=errors)


def _as_bytes(given: bytes | str | None) -> bytes | None:
    if given is None or isinstance(given, bytes):
        return given
    return given.encode("utf-8", errors=INPUT_ERRORS)


def run(
    argv: Sequence[str],
    *,
    input: bytes | str | None = None,
    as_bytes: bool = False,
    errors: str = "replace",
    cwd: Path | str | None = None,
) -> subprocess.CompletedProcess:
    """Start git with `argv`, wait for it, and hand back what it wrote.

    `argv` is the whole argument list, git's own name first, exactly as the
    caller would have started it. The answer's `stdout` is git's bytes where
    `as_bytes` is set and otherwise those bytes decoded as UTF-8 with `errors`
    deciding what a byte that is not UTF-8 becomes; no line ending is
    translated either way. Its `stderr` is text a report can always write.
    `input`, where given, reaches git as exactly the bytes given, or as the
    UTF-8 bytes of the text given.

    Raises the `OSError` the system gave where git cannot be started.
    """
    options: dict = {"capture_output": True}
    if input is not None:
        options["input"] = _as_bytes(input)
    if cwd is not None:
        options["cwd"] = cwd
    finished = subprocess.run(list(argv), **options)
    stdout = finished.stdout
    if not as_bytes:
        stdout = decoded(stdout, errors) if not isinstance(stdout, str) else stdout
    return subprocess.CompletedProcess(
        finished.args, finished.returncode, stdout,
        git_words.error_output(finished),
    )


def git(
    root: Path | str,
    *args: str,
    input: bytes | str | None = None,
    as_bytes: bool = False,
    errors: str = "replace",
) -> subprocess.CompletedProcess:
    """`run` with `git -C <root> <args>`; see `run`."""
    return run(command(root, *args), input=input, as_bytes=as_bytes,
               errors=errors)


@dataclass(frozen=True)
class Bounded:
    """What a command sent to a remote did under its bound.

    `returncode` is absent where the command never answered: it could not be
    started (`spawn_problem` says why, in the system's words) or it was still
    running when the bound passed (`timed_out`). `stdout` and `stderr` are what
    it managed to say, as text a report can always write.
    """

    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    spawn_problem: str = ""
    timed_out: bool = False


def _read_output(path: Path) -> str:
    """What a bounded command wrote to one of its output files, or "" where
    the file was never written."""
    try:
        return git_words.writable(path.read_bytes())
    except OSError:
        return ""


def bounded(argv: Sequence[str], *, bound: float, act: str = "git") -> Bounded:
    """Start one git command against a remote and wait on it under `bound`.

    The command is started through `process_tree.start` with its output going
    to files rather than pipes and the environment
    `launching.remote_git_environment` gives, so it can neither ask for a
    password at a terminal nor hold the wait open through a descendant that
    keeps the pipes. When the bound passes, everything it started is stopped
    through `process_tree.stop` and the process is reaped under the same
    bound. It raises on nothing: a spawn the system refuses, an expiry and an
    exit all come back as a `Bounded`. `act` names the scratch directory the
    output is written to, for whoever reads a listing of it.
    """
    with tempfile.TemporaryDirectory(prefix=f"l5-{act}-") as scratch:
        out_path = Path(scratch) / "stdout"
        err_path = Path(scratch) / "stderr"
        try:
            with open(out_path, "wb") as out, open(err_path, "wb") as err:
                process = process_tree.start(
                    list(argv),
                    stdout=out,
                    stderr=err,
                    env=launching.remote_git_environment(),
                )
        except OSError as problem:
            return Bounded(spawn_problem=" ".join(str(problem).split()))
        timed_out = False
        try:
            process.wait(timeout=bound)
        except subprocess.TimeoutExpired:
            timed_out = True
            process_tree.stop(process)
            # Reaped after the kill so the command does not linger as a zombie,
            # and reaped under a bound because a reap that could wait forever
            # would give back the very guarantee the kill just established.
            try:
                process.wait(timeout=bound)
            except subprocess.TimeoutExpired:
                pass
        stdout = _read_output(out_path)
        stderr = _read_output(err_path)
    if timed_out:
        return Bounded(stdout=stdout, stderr=stderr, timed_out=True)
    return Bounded(returncode=process.returncode, stdout=stdout, stderr=stderr)
