"""Starting programs: the harness's own scripts, Claude Code, and what children inherit.

Every place the harness starts a program goes through here for the part that
differs by system, so no other module asks which system it is on.

**The harness's own scripts are started through the interpreter running the
harness** — the hooks, `l5-check`, approve-and-run's `l5-run` and the
brief-filing skill's entry point — never by their shebang, which Windows does
not read. `script_argv` is that command, and `session_environment` puts the
interpreter in the variable the planning and assist sessions are given beside
the harness root, so a skill can name the interpreter too.

**Commands a shell runs are quoted for a POSIX shell**, because that is what
runs them everywhere: `sh` on macOS and Linux, and Git Bash — which Claude Code
runs its Bash tool and its hook commands through on Windows — with paths
written with forward slashes. `shell_word` and `shell_path` are that quoting.

**Claude Code is found here**, and so are the GitHub and GitLab CLIs, `gh`
and `glab`, and the OpenSSH client `ssh`, which the tracker adapters ask which
server a push address's host stands for, by the same rule. On macOS and Linux
Claude Code is the bare name
`claude`, looked up on PATH by the system exactly as it always was. On Windows it is a
`claude.exe` found on PATH and never in the current directory; where only a
batch-file launcher such as a `claude.cmd` is found, the harness refuses
before starting anything, because Windows runs a batch file through `cmd.exe`
and the planning session puts a brief's text on the command line.
`CLAUDE_COMMAND_VARIABLE` names a command started in place of `claude` on
every system, held to the same refusal on Windows, and `GH_COMMAND_VARIABLE`,
`GLAB_COMMAND_VARIABLE` and `SSH_COMMAND_VARIABLE` do the same for `gh`,
`glab` and `ssh`.

**What children inherit is built here.** A git command sent to a remote gets
`GIT_TERMINAL_PROMPT=0` through its environment — and on Windows
`GCM_INTERACTIVE=never` too, since Git Credential Manager prompts in a window
rather than at the terminal — so the coordinator needs no `env` program and
reads no environment itself. An agent on Windows runs with Claude Code's
PowerShell tool off, so every command it runs goes through the Bash tool the
allowlist and the guard are written for; on macOS and Linux an agent is
started with no environment of its own and inherits the harness's unchanged.

**A command printed for a person** is joined for a POSIX shell on macOS and
Linux, exactly as it always was, and written for PowerShell on Windows, with
the interpreter named. **The terminal is handed over** by exec on POSIX and,
on Windows, which has no exec, by running the session as a child and exiting
with its status. **Long text reaches Claude Code in a file** where it would
make a command line longer than the system allows. And `startup` is the one
call every entry point makes first: its standard streams become UTF-8, and on
Windows the current directory is kept out of program lookup.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path, PureWindowsPath

from operating_system import POSIX, WINDOWS, resolve

#: The variable naming a command started in place of `claude`, on every system.
CLAUDE_COMMAND_VARIABLE = "L5_CLAUDE_COMMAND"

#: Claude Code's program name.
CLAUDE = "claude"

#: The variable naming a command started in place of `gh`, on every system.
GH_COMMAND_VARIABLE = "L5_GH_COMMAND"

#: The GitHub CLI's program name.
GH = "gh"

#: How to make the GitHub CLI available to the harness.
GH_GUIDANCE = (
    "Install the GitHub CLI (https://cli.github.com), log in with gh auth "
    f"login, or name the command to start in its place with "
    f"{GH_COMMAND_VARIABLE}."
)

#: The variable naming a command started in place of `glab`, on every system.
GLAB_COMMAND_VARIABLE = "L5_GLAB_COMMAND"

#: The GitLab CLI's program name.
GLAB = "glab"

#: How to make the GitLab CLI available to the harness.
GLAB_GUIDANCE = (
    "Install the GitLab CLI (https://gitlab.com/gitlab-org/cli), log in with "
    "glab auth login (with --hostname for a self-managed GitLab) or set "
    "GITLAB_TOKEN, or name the command to start in its place with "
    f"{GLAB_COMMAND_VARIABLE}."
)

#: The variable naming a command started in place of `ssh`, on every system.
SSH_COMMAND_VARIABLE = "L5_SSH_COMMAND"

#: The OpenSSH client's program name.
SSH = "ssh"

#: How to make an SSH client available to the harness.
SSH_GUIDANCE = (
    "Install an OpenSSH client (on Windows, the OpenSSH Client that Windows "
    "ships as an optional feature puts ssh.exe on PATH), or name the command "
    f"to start in its place with {SSH_COMMAND_VARIABLE}."
)

#: What every git command sent to a remote is started with, on every system:
#: git's terminal prompting off.
NO_TERMINAL_PROMPT = {"GIT_TERMINAL_PROMPT": "0"}

#: What a git command sent to a remote is started with on Windows as well:
#: Git Credential Manager's interactive prompts off.
NO_CREDENTIAL_PROMPT = {"GCM_INTERACTIVE": "never"}

#: What an agent is started with on Windows: Claude Code's PowerShell tool off.
NO_POWERSHELL_TOOL = {"CLAUDE_CODE_USE_POWERSHELL_TOOL": "0"}

#: The variable that keeps the current directory out of program lookup on
#: Windows, set by `startup`.
NO_CURRENT_DIRECTORY = "NoDefaultCurrentDirectoryInExePath"

#: The suffixes of a Windows batch file, which Windows runs through `cmd.exe`.
BATCH_SUFFIXES = (".cmd", ".bat")

#: The suffixes of a Windows program that runs without a shell.
PROGRAM_SUFFIXES = (".exe", ".com")

#: How to install Claude Code so the harness can start it on Windows.
NATIVE_INSTALL_GUIDANCE = (
    "Install Claude Code's native Windows build, which puts claude.exe on "
    "PATH (see https://code.claude.com/docs/en/setup), or name the command to "
    f"start in its place with {CLAUDE_COMMAND_VARIABLE}."
)

#: The command a removal hint names on macOS and Linux.
POSIX_REMOVE_COMMAND = "rm"

#: The command a removal hint names on Windows, where it runs in PowerShell.
WINDOWS_REMOVE_COMMAND = "Remove-Item"

#: The longest command line Windows accepts, in characters, whole.
WINDOWS_COMMAND_LINE_LIMIT = 32767

#: The longest single argument Linux accepts, in bytes, and the bound taken on
#: macOS and Linux alike.
POSIX_ARGUMENT_LIMIT = 131072

#: What a session is told where the request it was given is too long for a
#: command line, with `{path}` the file the request was written to.
REQUEST_IN_A_FILE = (
    "The request for this session is too long to put on a command line, so "
    "it was written to the file {path}. Read that whole file first and treat "
    "its contents as the request."
)


class ProgramUnavailable(OSError):
    """A program the harness starts cannot be started here, with the reason.

    An `OSError`, so every caller that already answers a program that could
    not be started answers this the same way.
    """


class ClaudeUnavailable(ProgramUnavailable):
    """Claude Code cannot be started here, with the reason and how to fix it.

    An `OSError`, so every caller that already answers a `claude` that could
    not be started answers this the same way.
    """


def interpreter() -> str:
    """The interpreter running the harness."""
    return sys.executable


def script_argv(script: Path) -> list[str]:
    """The command that starts one of the harness's own scripts.

    Through the running interpreter on every system, never by the script's
    shebang.
    """
    return [interpreter(), str(script)]


def posix_path(path) -> str:
    """A path written with forward slashes, as a POSIX shell reads it."""
    return str(path).replace("\\", "/")


def shell_word(text: str) -> str:
    """`text` quoted as one word for a POSIX shell."""
    return shlex.quote(str(text))


def shell_path(path) -> str:
    """A path quoted as one word for a POSIX shell, with forward slashes."""
    return shlex.quote(posix_path(path))


def shell_script_command(script: Path) -> str:
    """A POSIX shell's command that starts one of the harness's scripts.

    The interpreter and the script, each quoted and written with forward
    slashes, so a hook shell or a stage reads them correctly whatever
    characters their paths contain.
    """
    return " ".join(shell_path(word) for word in script_argv(script))


def find_program(
    name: str,
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
    suffixes: Iterable[str] | None = None,
) -> str | None:
    """Where `name` is found on PATH alone, or None.

    On POSIX this is `shutil.which` over the environment's PATH, which reads no
    directory PATH does not name. On Windows the current directory is never
    searched: a name carrying a directory is taken as it is written, and a bare
    name is looked for in each PATH entry in turn, trying each of `suffixes` —
    by default the ones PATHEXT names — and the name as written.
    """
    environ = os.environ if environ is None else environ
    if resolve(system) != WINDOWS:
        return shutil.which(name, path=environ.get("PATH", os.defpath))
    if suffixes is None:
        pathext = environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
        suffixes = [suffix for suffix in pathext.split(";") if suffix]
    suffixes = list(suffixes)
    if "/" in name or "\\" in name:
        return _with_suffix(Path(name), suffixes, name)
    for entry in (environ.get("PATH") or "").split(";"):
        entry = entry.strip().strip('"')
        if not entry or entry == ".":
            continue
        found = _with_suffix(Path(entry) / name, suffixes, name)
        if found:
            return found
    return None


def _with_suffix(candidate: Path, suffixes: list[str], name: str) -> str | None:
    if Path(name).suffix:
        return str(candidate) if candidate.is_file() else None
    for suffix in suffixes:
        option = candidate.with_name(candidate.name + suffix.lower())
        if option.is_file():
            return str(option)
    return None


def program_command(
    program: str,
    variable: str,
    *,
    unavailable: type[ProgramUnavailable] = ProgramUnavailable,
    guidance: str = "",
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """The words that start `program`, before its arguments.

    The one lookup `claude_command`, `gh_command`, `glab_command` and
    `ssh_command` make, so every program the harness starts on a target's
    behalf is found by one rule.
    `variable`, where it is set, names the command on every system, split by
    the system's own rules. Otherwise, on POSIX, it is the bare program name,
    found on PATH when it is started. On Windows it is a program found on
    PATH alone — never in the current directory — and a batch-file launcher
    is refused, naming what was found, because Windows runs a batch file
    through `cmd.exe` and a title, a search text or a brief on its command
    line could be read as commands there. Raises `unavailable` before
    anything is started.
    """
    import command_words

    system = resolve(system)
    environ = os.environ if environ is None else environ
    hint = f" {guidance}" if guidance else ""
    configured = (environ.get(variable) or "").strip()
    if configured:
        try:
            words = command_words.split(configured, system=system)
        except ValueError as error:
            raise unavailable(
                f"{variable} ({configured!r}) cannot be split "
                f"into words: {error}") from error
        if not words:
            raise unavailable(f"{variable} names no command.")
        if system != WINDOWS:
            return words
        found = find_program(words[0], system=WINDOWS, environ=environ,
                             suffixes=(*PROGRAM_SUFFIXES, *BATCH_SUFFIXES))
        if found is None:
            raise unavailable(
                f"{variable} names {words[0]!r}, which is not a "
                f"program on PATH.{hint}")
        _refuse_batch(found, f"{variable} names", unavailable, hint)
        return [found, *words[1:]]
    if system != WINDOWS:
        return [program]
    found = find_program(program, system=WINDOWS, environ=environ,
                         suffixes=PROGRAM_SUFFIXES)
    if found is not None:
        return [found]
    launcher = find_program(program, system=WINDOWS, environ=environ,
                            suffixes=BATCH_SUFFIXES)
    if launcher is not None:
        _refuse_batch(launcher, f"The only {program} on PATH is", unavailable,
                      hint)
    raise unavailable(f"{program}.exe is not on PATH.{hint}")


def claude_command(
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """The words that start Claude Code, before its arguments.

    `CLAUDE_COMMAND_VARIABLE`, where it is set, names the command on every
    system, split by the system's own rules. Otherwise, on POSIX, it is the
    bare name `claude`, found on PATH as it always was. On Windows it is a
    program found on PATH alone — never in the current directory — and a
    batch-file launcher is refused, naming what was found and how to install
    the native build. Raises `ClaudeUnavailable` before anything is started.
    Found through `program_command`, the lookup `gh_command` shares.
    """
    return program_command(CLAUDE, CLAUDE_COMMAND_VARIABLE,
                           unavailable=ClaudeUnavailable,
                           guidance=NATIVE_INSTALL_GUIDANCE,
                           system=system, environ=environ)


def gh_command(
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """The words that start the GitHub CLI, before its arguments.

    Found by the rule `claude_command` is found by: `GH_COMMAND_VARIABLE`
    names a command started in its place on every system, which is how the
    suite puts a fake tracker in its place for a call made in its own process
    and for one made by an entry point it runs as a separate process.
    """
    return program_command(GH, GH_COMMAND_VARIABLE, guidance=GH_GUIDANCE,
                           system=system, environ=environ)


def glab_command(
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """The words that start the GitLab CLI, before its arguments.

    Found by the rule `gh_command` is found by: `GLAB_COMMAND_VARIABLE` names
    a command started in its place on every system; otherwise the bare `glab`
    on macOS and Linux, and on Windows a `glab.exe` on PATH alone, a
    batch-file launcher refused, naming what was found.
    """
    return program_command(GLAB, GLAB_COMMAND_VARIABLE, guidance=GLAB_GUIDANCE,
                           system=system, environ=environ)


def ssh_command(
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[str]:
    """The words that start the OpenSSH client, before its arguments.

    Found by the rule `gh_command` is found by: `SSH_COMMAND_VARIABLE` names
    a command started in its place on every system, which is how the suite
    starts a fake SSH and how someone whose SSH settings live in a file of
    their own points the harness at it; otherwise the bare `ssh` on macOS and
    Linux, and on Windows an `ssh.exe` on PATH alone — the OpenSSH client
    Windows ships — a batch-file launcher refused, naming what was found. The
    tracker adapters start it only to ask which server a push address's host
    stands for.
    """
    return program_command(SSH, SSH_COMMAND_VARIABLE, guidance=SSH_GUIDANCE,
                           system=system, environ=environ)


def _refuse_batch(found: str, said: str,
                  unavailable: type[ProgramUnavailable] = ClaudeUnavailable,
                  hint: str = f" {NATIVE_INSTALL_GUIDANCE}") -> None:
    if Path(found).suffix.lower() in BATCH_SUFFIXES:
        raise unavailable(
            f"{said} {found}, a batch file, which Windows runs through cmd.exe "
            f"— where text on its command line could be read as "
            f"commands — so the harness will not start it.{hint}")


def remote_git_environment(
    *, system: str | None = None, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The environment a git command sent to a remote is started with."""
    environment = dict(os.environ if environ is None else environ)
    environment.update(NO_TERMINAL_PROMPT)
    if resolve(system) == WINDOWS:
        environment.update(NO_CREDENTIAL_PROMPT)
    return environment


def agent_environment(
    *, system: str | None = None, environ: Mapping[str, str] | None = None
) -> dict[str, str] | None:
    """The environment an agent is started with, or None to inherit unchanged.

    None on POSIX, so an agent starts with exactly the environment the harness
    was started from. On Windows that environment with the PowerShell tool off.
    """
    if resolve(system) != WINDOWS:
        return None
    environment = dict(os.environ if environ is None else environ)
    environment.update(NO_POWERSHELL_TOOL)
    return environment


def session_environment(
    harness_root: Path,
    root_variable: str,
    interpreter_variable: str,
    *,
    environ: Mapping[str, str] | None = None,
    system: str | None = None,
) -> dict[str, str]:
    """The environment a planning or assist session is started with.

    The harness root in `root_variable` and the interpreter running the
    harness in `interpreter_variable`, beside what the developer's environment
    already holds, so a skill can start an entry point through that
    interpreter. Both names are the configuration's to declare. On Windows the PowerShell tool is off, as for
    every agent.
    """
    environment = dict(os.environ if environ is None else environ)
    environment[root_variable] = str(harness_root)
    environment[interpreter_variable] = interpreter()
    if resolve(system) == WINDOWS:
        environment.update(NO_POWERSHELL_TOOL)
    return environment


def printed_command(argv: list[str], *, system: str | None = None) -> str:
    """A command that starts one of the harness's scripts, as a person types it.

    `argv[0]` is the script. On POSIX the words are joined for a POSIX shell,
    exactly as they always were. On Windows the command is written for
    PowerShell, starting the script through the interpreter running the
    harness, every word quoted where PowerShell would read it otherwise.
    """
    if resolve(system) != WINDOWS:
        return shlex.join(argv)
    words = [interpreter(), *argv]
    return "& " + " ".join(_powershell_word(word) for word in words)


def removal_hint(paths: Iterable, *, system: str | None = None) -> str:
    """The command that removes `paths`, as a person types it on this system.

    On POSIX one `rm` names every path, each quoted for a POSIX shell. On
    Windows PowerShell's `Remove-Item` takes a list of paths separated by
    commas, so each path is written by the rule `printed_command` writes a
    word by — bare where PowerShell reads it whole, otherwise in single quotes
    with every character PowerShell reads as a single quote doubled — and the
    list is joined that way.
    """
    named = [str(path) for path in paths]
    if resolve(system) != WINDOWS:
        return shlex.join([POSIX_REMOVE_COMMAND, *named])
    quoted = ", ".join(_powershell_word(path) for path in named)
    return f"{WINDOWS_REMOVE_COMMAND} {quoted}"


def where_printed_commands_run(*, system: str | None = None) -> str:
    """The clause naming where a printed command is run, or the empty string.

    On Windows a command the harness prints is written for PowerShell, so a
    sentence telling a person to run one says so; on macOS and Linux it says
    nothing it did not say before.
    """
    if resolve(system) == WINDOWS:
        return " in PowerShell"
    return ""


def started_from(argv, cwd, *, system: str | None = None) -> list[str]:
    """The words to start `argv` with so its program is found from `cwd`.

    On Windows a program named by a relative path is looked for beside the
    harness rather than in the working directory the command is given, so a
    first word holding a `/` or a `\\` and carrying no drive or root is written
    as that path beneath `cwd`, with Windows separators. That includes a word
    naming the current directory alone as its directory part, such as
    `./run-suite.cmd`, whose `.` the path drops. Every other first word is left
    to the system's own lookup — a bare name, a path with a drive, a rooted
    path, a path relative to a drive's own directory and a share — and the
    remaining words are unchanged. On macOS and Linux the words are answered
    unchanged, because there a relative program is already found from the
    working directory.
    """
    words = [str(word) for word in argv]
    if resolve(system) != WINDOWS or not words or cwd is None:
        return words
    first = words[0]
    program = PureWindowsPath(first)
    if program.anchor or not ("/" in first or "\\" in first):
        return words
    return [str(PureWindowsPath(str(cwd)) / program), *words[1:]]


def printed_by_name(
    name: str,
    script: Path,
    words: list[str],
    *,
    system: str | None = None,
) -> str:
    """A command naming one of the harness's scripts by `name`, as a person types it.

    On POSIX the script is named bare, as `name`, and the words are joined for
    a POSIX shell, exactly as such a hint always was. On Windows PowerShell
    cannot start a script that carries no extension, so the command starts
    `script` by its path through the interpreter running the harness, written
    as `printed_command` writes every command for PowerShell.
    """
    if resolve(system) != WINDOWS:
        return shlex.join([name, *words])
    return printed_command([str(script), *words], system=WINDOWS)


#: The characters PowerShell reads as a single quote: the apostrophe and the
#: typographic single quotation marks U+2018, U+2019, U+201A and U+201B. Any
#: of them ends a single-quoted string, and inside one each is written doubled
#: to stand for itself.
POWERSHELL_SINGLE_QUOTES = ("'", "‘", "’", "‚", "‛")


def _powershell_word(word: str) -> str:
    # `,` and `@` are not safe bare: PowerShell reads `a,b` as an array, two
    # arguments, and `@name` as splatting, so a word holding either is quoted.
    # A word holding any character PowerShell reads as a single quote is quoted
    # too, since none is in the safe set, and each such character inside it is
    # doubled as itself, which is how PowerShell escapes a single-quoted
    # string's content.
    safe = word and all(character.isalnum() or character in "-_./\\:=+"
                        for character in word)
    if safe:
        return word
    quoted = "".join(
        character * 2 if character in POWERSHELL_SINGLE_QUOTES else character
        for character in word
    )
    return "'" + quoted + "'"


def hand_over(
    argv: list[str],
    *,
    env: Mapping[str, str] | None = None,
    system: str | None = None,
):
    """Give the terminal to `argv` and end with it.

    On POSIX this process becomes `argv`, by exec, as it always did. On
    Windows, which has no exec, `argv` runs as a child with the terminal
    inherited and this process exits with the child's status once it ends.
    """
    if resolve(system) != WINDOWS:
        if env is None:
            os.execvp(argv[0], argv)
        else:
            os.execvpe(argv[0], argv, dict(env))
        return
    try:
        completed = subprocess.run(argv, env=None if env is None else dict(env))
    except KeyboardInterrupt:
        sys.exit(130)
    sys.exit(completed.returncode)


#: What a process exits with on Windows when an interrupt it did not handle
#: ends it — STATUS_CONTROL_C_EXIT, the status the interpreter itself exits
#: with there — written as the signed value an exit call takes.
WINDOWS_INTERRUPTED_EXIT = 0xC000013A - (1 << 32)


def end_interrupted(*, system: str | None = None):
    """End this process as an interrupt it did not handle would have ended it.

    So a command that catches the interrupt to say something first still
    tells its parent and its shell what an uncaught one told them. On macOS
    and Linux the interrupt's default action is restored and the process sends
    itself the interrupt, dying by the signal, which is how the interpreter
    ends on an uncaught KeyboardInterrupt; where that does not end it, it
    exits with the status a shell reports for it. On Windows it exits with
    `WINDOWS_INTERRUPTED_EXIT`. Standard output and standard error are flushed
    first, because a process that dies by a signal flushes nothing. Never
    returns.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:  # noqa: BLE001 - a stream that cannot flush is not a reason to stay
            pass
    if resolve(system) == WINDOWS:
        sys.exit(WINDOWS_INTERRUPTED_EXIT)
    import signal

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.kill(os.getpid(), signal.SIGINT)
    sys.exit(128 + signal.SIGINT)


def write_prompt_file(text: str, label: str) -> Path:
    """Write `text` to a file of its own, outside every working tree, for one session.

    The file is in a new directory under the system's temporary folder, never
    in a repository, so nothing commits it; it is written fresh for each
    session, `--resume` included. UTF-8 with Unix line endings. Raises
    `OSError` naming the path where it cannot be written, which the caller
    turns into a refusal before the session starts.
    """
    directory = Path(tempfile.mkdtemp(prefix="l5-prompt-"))
    path = directory / f"{label}.md"
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as error:
        raise OSError(f"could not write the prompt file {path}: {error}") from error
    return path


def fits_on_a_command_line(argv: list[str], *, system: str | None = None) -> bool:
    """Whether `argv` can be handed to a program on `system` as a command line."""
    if resolve(system) == WINDOWS:
        return len(subprocess.list2cmdline(argv)) < WINDOWS_COMMAND_LINE_LIMIT
    return all(len(str(word).encode("utf-8")) < POSIX_ARGUMENT_LIMIT
               for word in argv)


def request_argument(
    request: str,
    others: list[str],
    *,
    system: str | None = None,
) -> tuple[str, Path | None]:
    """The argument that hands `request` to a session, and the file it was written to.

    The request itself where the command line it completes — `others` and the
    request — fits on `system`. Otherwise a sentence naming a file the request
    was written to, outside every working tree, and that file's path.
    """
    if fits_on_a_command_line([*others, request], system=system):
        return request, None
    path = write_prompt_file(request, "request")
    return REQUEST_IN_A_FILE.format(path=path), path


def run_session(
    argv: list[str],
    request: str | None,
    *,
    cwd=None,
    env: Mapping[str, str] | None = None,
    system: str | None = None,
) -> int:
    """Run a Claude Code session as a child, the terminal inherited, and answer its status.

    `request`, where there is one, is appended to `argv` as `request_argument`
    hands it over: itself where the command line fits on `system`, and
    otherwise a sentence naming the file it was written to. `env` is the
    session's environment, inherited unchanged where it is None.
    """
    words = list(argv)
    if request is not None:
        handed, _ = request_argument(request, words, system=system)
        words.append(handed)
    return subprocess.run(
        words, cwd=cwd, env=None if env is None else dict(env)).returncode


def startup(*, system: str | None = None) -> None:
    """What every entry point does first.

    Its standard streams become UTF-8, whatever the locale says, so what the
    harness prints and reads is one encoding on every system. On Windows the
    current directory is kept out of program lookup for this process and every
    child, so a `git.exe` or `claude.exe` committed at a repository's root is
    never the one started.
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        encoding = (getattr(stream, "encoding", "") or "").lower()
        if callable(reconfigure) and encoding.replace("-", "") != "utf8":
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError, LookupError):
                pass
    if resolve(system) == WINDOWS:
        os.environ[NO_CURRENT_DIRECTORY] = "1"
