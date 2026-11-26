"""The harness starts its own scripts, and Claude Code, the same way on every
system, and gives each child the environment its system needs.

Windows reads no shebang, runs a batch file through `cmd.exe`, looks in the
current directory before PATH for a bare program name, has no `exec`, and
offers Claude Code a PowerShell tool the Bash guard never sees. So, on every
system: the harness's own scripts start through the interpreter running the
harness; a command a hook shell or a stage runs is quoted for the POSIX shell
that runs it, Git Bash's on Windows, with forward slashes. On Windows Claude
Code is a program found on PATH alone, a batch launcher is refused before
anything starts, and `L5_CLAUDE_COMMAND` is held to the same refusal; an agent
runs with the PowerShell tool off; and the terminal is handed over to a child
whose exit status this process ends with. On macOS and Linux an agent starts
with the environment the harness was started from, unchanged, and Claude Code
is the bare name `claude` as it always was.

The decisions are tested on every machine by naming the system to
`launching`. What only Windows does — keeping the current directory out of a
program lookup the system makes — is tested on Windows, where it can be.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import agent_runner
import conftest
import launching
import operating_system
import output_check
import plan_run_offer
from operating_system import POSIX, WINDOWS

HARNESS_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = HARNESS_ROOT / "orchestration"

#: A path that a POSIX shell would misread unquoted: a space, a quote, a
#: dollar sign and Windows separators.
AWKWARD = r"C:\Program Files\it's $here\l5-check"


def posix_shell_words(command: str) -> list[str]:
    """The words a POSIX shell reads `command` as, by the POSIX rules `shlex` implements."""
    return shlex.split(command)


# --------------------------------------------------------------------------
# The harness's own scripts, through the interpreter, quoted for a POSIX shell.
# --------------------------------------------------------------------------


def test_a_harness_script_is_started_through_the_running_interpreter():
    script = HARNESS_ROOT / "scripts" / "l5-run"
    assert launching.script_argv(script) == [sys.executable, str(script)]


def test_a_command_a_shell_runs_is_read_as_its_words_whatever_its_paths_hold(monkeypatch):
    monkeypatch.setattr(launching, "interpreter", lambda: r"C:\Python 3.10\python.exe")
    command = launching.shell_script_command(Path(AWKWARD))
    assert posix_shell_words(command) == [
        "C:/Python 3.10/python.exe", AWKWARD.replace("\\", "/")]


def test_the_l5_check_grant_permits_exactly_the_command_the_stage_is_told_to_run(
        tmp_path, monkeypatch):
    awkward_root = tmp_path / "it's a $harness"
    run_dir = tmp_path / "runs with space" / "story-900"
    monkeypatch.setattr(launching, "interpreter", lambda: r"C:\Python 3.10\python.exe")
    told = output_check.command_line(awkward_root, run_dir, "tester")
    grant = output_check.grant(awkward_root)
    opening, closing = "Bash(", ":*)"
    assert grant.startswith(opening) and grant.endswith(closing)
    prefix = grant[len(opening):-len(closing)]
    # Claude Code's `Bash(prefix:*)` permits a command beginning with the prefix.
    assert told.startswith(prefix + " ")
    assert posix_shell_words(told) == [
        "C:/Python 3.10/python.exe",
        launching.posix_path(output_check.entry_point(awkward_root)),
        launching.posix_path(run_dir),
        "tester",
    ]


def a_harness_root_at(root: Path) -> Path:
    """The shipped hooks copied under `root`, so their paths carry what `root` does."""
    hooks = root / "hooks"
    hooks.mkdir(parents=True)
    for name in ("settings.json", agent_runner.GUARD_NAME, agent_runner.STOP_NAME):
        shutil.copyfile(HARNESS_ROOT / "hooks" / name, hooks / name)
    return root


def hook_commands(settings: str) -> dict[str, str]:
    declared = json.loads(settings)["hooks"]
    return {event: entries[0]["hooks"][0]["command"]
            for event, entries in declared.items()}


def test_each_hook_command_starts_its_hook_through_the_interpreter_as_a_posix_shell_reads_it(
        tmp_path):
    root = a_harness_root_at(tmp_path / "it's a $harness")
    run_dir = tmp_path / "a run dir"
    commands = hook_commands(agent_runner.guard_settings(
        root, suite_command="python -m pytest 'tests/'", run_dir=run_dir,
        stage="tester"))
    guard = posix_shell_words(commands["PreToolUse"])
    assert guard == [launching.posix_path(sys.executable),
                     launching.posix_path(root / "hooks" / agent_runner.GUARD_NAME),
                     "python -m pytest 'tests/'"]
    stop = posix_shell_words(commands[agent_runner.STOP_EVENT])
    assert stop[:2] == [launching.posix_path(sys.executable),
                        launching.posix_path(root / "hooks" / agent_runner.STOP_NAME)]
    assert stop[2:] == [str(run_dir), "tester"]


def a_posix_shell() -> str:
    """The POSIX shell hook commands run in: `sh` on macOS and Linux, Git Bash's on Windows.

    Git for Windows is a documented prerequisite there, so its shell missing is
    a machine the harness does not support rather than a reason to skip.
    """
    found = shutil.which("sh") or shutil.which("bash")
    assert found, "no POSIX shell on PATH; on Windows, Git for Windows provides one"
    return found


def test_the_guard_runs_from_its_hook_command_in_a_posix_shell_whatever_its_path_holds(
        tmp_path):
    # The rendered command, handed to a real POSIX shell exactly as the hook
    # runner hands it, starts the copied guard, which reads its payload and
    # denies a mutating command. A shell that misread the path would start
    # nothing, and the guard says nothing at all on a payload it cannot read.
    root = a_harness_root_at(tmp_path / "it's a $harness")
    command = hook_commands(agent_runner.guard_settings(root))["PreToolUse"]
    payload = json.dumps({"tool_input": {"command": "rm -rf build"}})
    ran = subprocess.run([a_posix_shell(), "-c", command], input=payload.encode("utf-8"),
                         capture_output=True)
    assert ran.returncode == 0, ran.stderr
    decision = json.loads(ran.stdout.decode("utf-8"))
    assert decision["hookSpecificOutput"]["permissionDecision"] == "deny"
    # The control: a read-only command through the same shell draws nothing.
    quiet = subprocess.run(
        [a_posix_shell(), "-c", command],
        input=json.dumps({"tool_input": {"command": "ls"}}).encode("utf-8"),
        capture_output=True)
    assert quiet.returncode == 0 and quiet.stdout == b""


def test_l5_check_runs_from_the_command_line_a_stage_is_told_in_a_posix_shell(tmp_path):
    run_dir = tmp_path / "it's a run" / "story-900"
    command = output_check.command_line(HARNESS_ROOT, run_dir, "tester")
    ran = subprocess.run([a_posix_shell(), "-c", command], capture_output=True)
    said = (ran.stdout + ran.stderr).decode("utf-8", errors="replace")
    assert ran.returncode != 0
    # The run directory reached l5-check whole, so its report can name it.
    assert "it's a run" in said, said


def test_approve_and_run_starts_l5_run_through_the_interpreter(monkeypatch, tmp_path):
    started = []

    def record(argv, **_):
        started.append(list(argv))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(plan_run_offer.subprocess, "run", record)
    plan_run_offer.launch_run(HARNESS_ROOT, "story-900")
    [argv] = started
    assert argv[:2] == launching.script_argv(plan_run_offer.run_script(HARNESS_ROOT))


# --------------------------------------------------------------------------
# Claude Code: found as always on POSIX; on Windows a program on PATH only,
# a batch launcher refused, and L5_CLAUDE_COMMAND on every system.
# --------------------------------------------------------------------------


def a_program(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / name
    program.write_bytes(b"")
    return program


def windows_name(suffix: str) -> str:
    return f"{launching.CLAUDE}{suffix}"


EXE = launching.PROGRAM_SUFFIXES[0]
CMD = launching.BATCH_SUFFIXES[0]


def test_on_posix_claude_is_the_bare_name_looked_up_as_always(tmp_path):
    assert launching.claude_command(system=POSIX, environ={"PATH": str(tmp_path)}) == [
        launching.CLAUDE]


def test_on_posix_the_override_names_the_command_split_by_posix_rules(tmp_path):
    named = f"{shlex.quote(str(tmp_path / 'my claude'))} --flag"
    assert launching.claude_command(
        system=POSIX, environ={launching.CLAUDE_COMMAND_VARIABLE: named}) == [
        str(tmp_path / "my claude"), "--flag"]


def test_on_windows_claude_is_the_program_found_on_path(tmp_path):
    empty, holding = tmp_path / "empty", tmp_path / "bin"
    empty.mkdir()
    program = a_program(holding, windows_name(EXE))
    environ = {"PATH": f"{empty};{holding}"}
    assert launching.claude_command(system=WINDOWS, environ=environ) == [str(program)]


def test_on_windows_a_claude_in_the_current_directory_is_never_started(
        tmp_path, monkeypatch):
    here = tmp_path / "repository"
    a_program(here, windows_name(EXE))
    monkeypatch.chdir(here)
    elsewhere = tmp_path / "bin"
    elsewhere.mkdir()
    for path in (f"{elsewhere}", f".;{elsewhere}", ""):
        with pytest.raises(launching.ClaudeUnavailable):
            launching.claude_command(system=WINDOWS, environ={"PATH": path})
    # The control: the same program on PATH is found.
    assert launching.claude_command(system=WINDOWS, environ={"PATH": str(here)})


def test_on_windows_a_batch_launcher_alone_is_refused_naming_it_and_the_native_build(
        tmp_path):
    launcher = a_program(tmp_path / "npm", windows_name(CMD))
    with pytest.raises(launching.ClaudeUnavailable) as refused:
        launching.claude_command(system=WINDOWS, environ={"PATH": str(launcher.parent)})
    said = str(refused.value)
    assert str(launcher) in said
    assert launching.NATIVE_INSTALL_GUIDANCE in said
    assert isinstance(refused.value, OSError)


def test_on_windows_the_program_is_preferred_to_a_batch_launcher_beside_it(tmp_path):
    a_program(tmp_path / "npm", windows_name(CMD))
    program = a_program(tmp_path / "native", windows_name(EXE))
    environ = {"PATH": f"{tmp_path / 'npm'};{tmp_path / 'native'}"}
    assert launching.claude_command(system=WINDOWS, environ=environ) == [str(program)]


def test_on_windows_no_claude_at_all_is_refused_with_the_install_guidance(tmp_path):
    with pytest.raises(launching.ClaudeUnavailable) as refused:
        launching.claude_command(system=WINDOWS, environ={"PATH": str(tmp_path)})
    assert launching.NATIVE_INSTALL_GUIDANCE in str(refused.value)


def test_on_windows_the_override_names_a_program_and_its_arguments(tmp_path):
    program = a_program(tmp_path / "tools", "python" + EXE)
    named = command_line_of([str(program), r"C:\fakes\claude.py"])
    assert launching.claude_command(
        system=WINDOWS, environ={launching.CLAUDE_COMMAND_VARIABLE: named,
                                 "PATH": ""}) == [str(program), r"C:\fakes\claude.py"]


def command_line_of(words: list[str]) -> str:
    return subprocess.list2cmdline(words)


def test_on_windows_the_override_is_held_to_the_same_refusal(tmp_path):
    launcher = a_program(tmp_path / "npm", windows_name(CMD))
    with pytest.raises(launching.ClaudeUnavailable) as refused:
        launching.claude_command(system=WINDOWS, environ={
            launching.CLAUDE_COMMAND_VARIABLE: str(launcher), "PATH": ""})
    assert str(launcher) in str(refused.value)
    with pytest.raises(launching.ClaudeUnavailable):
        launching.claude_command(system=WINDOWS, environ={
            launching.CLAUDE_COMMAND_VARIABLE: "nothing-by-this-name", "PATH": str(tmp_path)})


def test_the_shared_fake_claude_is_a_command_the_running_system_starts(tmp_path):
    # The fake every module stands in for Claude Code with: named through the
    # override and started through the interpreter, on whichever system this is.
    script = tmp_path / "fake_claude.py"
    script.write_text("import sys\nprint(' '.join(sys.argv[1:]))\n", encoding="utf-8")
    environ = conftest.fake_claude_environment(script)
    words = launching.claude_command(environ=environ)
    ran = subprocess.run([*words, "-p", "hello"], capture_output=True, text=True,
                         encoding="utf-8")
    assert ran.stdout.strip() == "-p hello"


def test_on_windows_a_bare_name_with_a_directory_is_taken_as_written(tmp_path):
    program = a_program(tmp_path / "tools", "git" + EXE)
    assert launching.find_program(str(tmp_path / "tools" / "git"), system=WINDOWS,
                                  environ={"PATH": ""}) == str(program)
    assert launching.find_program("git", system=WINDOWS, environ={"PATH": ""}) is None


# --------------------------------------------------------------------------
# What each child inherits.
# --------------------------------------------------------------------------

DEVELOPER = {"PATH": "/usr/bin", "CLAUDE_CODE_OAUTH_TOKEN": "a-token", "HOME": "/home/me"}


def test_a_remote_git_command_has_prompting_off_on_every_system():
    for system in operating_system.SYSTEMS:
        environment = launching.remote_git_environment(system=system, environ=DEVELOPER)
        assert DEVELOPER.items() <= environment.items()
        assert launching.NO_TERMINAL_PROMPT.items() <= environment.items()


def test_a_remote_git_command_on_windows_has_credential_manager_prompts_off_too():
    windows = launching.remote_git_environment(system=WINDOWS, environ=DEVELOPER)
    assert launching.NO_CREDENTIAL_PROMPT.items() <= windows.items()
    # The control: POSIX gets no such setting, where no Credential Manager asks.
    posix = launching.remote_git_environment(system=POSIX, environ=DEVELOPER)
    assert not set(launching.NO_CREDENTIAL_PROMPT) & set(posix)


def test_an_agent_on_posix_inherits_the_harness_environment_unchanged():
    assert launching.agent_environment(system=POSIX, environ=DEVELOPER) is None


def test_an_agent_on_windows_runs_with_the_powershell_tool_off():
    environment = launching.agent_environment(system=WINDOWS, environ=DEVELOPER)
    assert DEVELOPER.items() <= environment.items()
    assert launching.NO_POWERSHELL_TOOL.items() <= environment.items()


def test_a_session_is_given_the_harness_root_and_the_interpreter_beside_it():
    for system in operating_system.SYSTEMS:
        environment = launching.session_environment(
            HARNESS_ROOT, "ROOT_VARIABLE", "INTERPRETER_VARIABLE",
            environ=DEVELOPER, system=system)
        assert environment["ROOT_VARIABLE"] == str(HARNESS_ROOT)
        assert environment["INTERPRETER_VARIABLE"] == sys.executable
        assert DEVELOPER.items() <= environment.items()
        powershell = launching.NO_POWERSHELL_TOOL.items() <= environment.items()
        assert powershell == (system == WINDOWS)


class StartedCli:
    """Enough of Popen for `run_agent`, recording what it was started with."""

    started: list[tuple[list[str], dict]] = []

    def __init__(self, cmd, **options):
        StartedCli.started.append((list(cmd), options))
        self.stdin = open(os.devnull, "w")
        self.stdout = iter([json.dumps({"type": "result", "result": "done"}) + "\n"])
        self.returncode = 0

    def poll(self):
        return 0

    def wait(self, timeout=None):
        self.stdin.close()
        return 0


def started_agent(monkeypatch, tmp_path, system: str) -> tuple[list[str], dict]:
    StartedCli.started = []
    monkeypatch.setattr(operating_system, "running", lambda: system)
    monkeypatch.setattr(agent_runner.subprocess, "Popen", StartedCli)
    # On Windows the program found on PATH; it is never run, the stand-in is.
    program = a_program(tmp_path / "bin", windows_name(EXE))
    monkeypatch.setenv("PATH", str(program.parent))
    monkeypatch.delenv(launching.CLAUDE_COMMAND_VARIABLE, raising=False)
    agent_runner.run_agent("prompt", stage="tester", cwd=tmp_path,
                           log_path=tmp_path / "agent.log")
    [started] = StartedCli.started
    return started


def test_a_stage_invocation_on_windows_runs_claude_exe_with_the_powershell_tool_off(
        monkeypatch, tmp_path):
    argv, options = started_agent(monkeypatch, tmp_path, WINDOWS)
    assert argv[0] == str(tmp_path / "bin" / windows_name(EXE))
    assert launching.NO_POWERSHELL_TOOL.items() <= options["env"].items()


def test_a_stage_invocation_on_posix_starts_claude_with_no_environment_of_its_own(
        monkeypatch, tmp_path):
    argv, options = started_agent(monkeypatch, tmp_path, POSIX)
    assert argv[0] == launching.CLAUDE
    assert "env" not in options


# --------------------------------------------------------------------------
# A command printed for a person, and handing over the terminal.
# --------------------------------------------------------------------------

PRINTED = ["/work/level five/scripts/l5-run", "--story", "story-900", "--base", "it's"]


def test_a_printed_command_on_posix_is_joined_exactly_as_it_always_was():
    assert launching.printed_command(PRINTED, system=POSIX) == shlex.join(PRINTED)


def test_a_printed_command_on_windows_is_written_for_powershell_naming_the_interpreter(
        monkeypatch):
    monkeypatch.setattr(launching, "interpreter", lambda: r"C:\Python310\python.exe")
    printed = launching.printed_command(
        [r"C:\work\level five\scripts\l5-run", "--story", "story-900", "it's"],
        system=WINDOWS)
    # PowerShell's call operator, then each word, quoted where PowerShell would
    # read it otherwise: single quotes, with a quote inside doubled.
    assert printed == (r"& C:\Python310\python.exe 'C:\work\level five\scripts\l5-run' "
                       r"--story story-900 'it''s'")


def test_the_run_command_l5_plan_prints_is_the_layers_printed_command(monkeypatch):
    for system in operating_system.SYSTEMS:
        monkeypatch.setattr(operating_system, "running", lambda system=system: system)
        printed = plan_run_offer.run_command(HARNESS_ROOT, "story-900")
        if system == POSIX:
            assert posix_shell_words(printed)[1:] == ["--story", "story-900"]
        else:
            assert printed.startswith("& ")
            assert launching.interpreter() in printed


def retype_hint_said(monkeypatch, capsys, system: str) -> str:
    """What l5-plan says when a one-word request followed by an option could
    not be fetched as a brief: the command that plans the whole line as text."""
    monkeypatch.setattr(operating_system, "running", lambda: system)
    l5_plan = conftest.load_script("l5-plan")
    l5_plan.refuse_fetch("464", "no such brief", given_bare=True,
                         options_after=["--resume", "it's"])
    return capsys.readouterr().err


def test_the_retype_hint_on_posix_is_joined_for_a_posix_shell_as_it_always_was(
        monkeypatch, capsys):
    said = retype_hint_said(monkeypatch, capsys, POSIX)
    assert shlex.join(["l5-plan", "464 --resume it's"]) in said


def test_the_retype_hint_on_windows_is_written_for_powershell_naming_the_interpreter(
        monkeypatch, capsys):
    # Every command printed for a person to type is the layer's printed form,
    # which on Windows is PowerShell's call operator and the interpreter.
    said = retype_hint_said(monkeypatch, capsys, WINDOWS)
    assert "& " in said and launching.interpreter() in said, said


def test_on_posix_the_terminal_is_handed_over_by_exec(monkeypatch):
    replaced = []

    def execvp(file, argv):
        replaced.append((file, list(argv)))
        raise SystemExit(0)

    monkeypatch.setattr(launching.os, "execvp", execvp)
    with pytest.raises(SystemExit):
        launching.hand_over(["claude", "--resume"], system=POSIX)
    assert replaced == [("claude", ["claude", "--resume"])]


def test_on_windows_the_session_runs_as_a_child_and_this_process_ends_with_its_status():
    # A real child, which Windows' half starts on any system: no exec is made,
    # so this test's own process survives to read the status it exits with.
    child = [sys.executable, "-c", "import sys; sys.exit(7)"]
    with pytest.raises(SystemExit) as ended:
        launching.hand_over(child, system=WINDOWS)
    assert ended.value.code == 7
    with pytest.raises(SystemExit) as ended:
        launching.hand_over([sys.executable, "-c", "pass"], system=WINDOWS)
    assert ended.value.code == 0


# --------------------------------------------------------------------------
# The start-up call: UTF-8 streams everywhere, and on Windows no program
# found in the current directory.
# --------------------------------------------------------------------------


def run_python(code: str, **environment: str) -> subprocess.CompletedProcess:
    prelude = f"import sys; sys.path.insert(0, {str(ORCHESTRATION)!r}); "
    return subprocess.run([sys.executable, "-c", prelude + code], capture_output=True,
                          env={**os.environ, **environment})


def test_startup_makes_the_standard_streams_utf8_whatever_the_locale_says():
    started = run_python("import launching; launching.startup(); print('caf\\u00e9')",
                         PYTHONIOENCODING="ascii")
    assert started.returncode == 0, started.stderr
    assert started.stdout.decode("utf-8").splitlines() == ["caf\u00e9"]
    # The control: the same child without the call cannot write the word.
    plain = run_python("print('caf\\u00e9')", PYTHONIOENCODING="ascii")
    assert plain.returncode != 0


def test_startup_on_windows_keeps_the_current_directory_out_of_program_lookup(monkeypatch):
    # Set and then removed through monkeypatch, so whatever the call below
    # sets is taken away again when the test ends.
    monkeypatch.setenv(launching.NO_CURRENT_DIRECTORY, "")
    monkeypatch.delenv(launching.NO_CURRENT_DIRECTORY)
    launching.startup(system=POSIX)
    assert launching.NO_CURRENT_DIRECTORY not in os.environ
    launching.startup(system=WINDOWS)
    assert os.environ.get(launching.NO_CURRENT_DIRECTORY)


@conftest.windows_only("CreateProcess searching the current directory for a bare name")
def test_on_windows_a_program_planted_in_the_current_directory_is_not_the_one_started(
        tmp_path):
    # A copy of a system program, named git.exe, planted where a repository's
    # root would hold one. With the start-up call made, `git` is the real git
    # on PATH; without it, Windows would start the planted one.
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    shutil.copyfile(system32 / "whoami.exe", tmp_path / ("git" + EXE))
    asked = ("import subprocess; r = subprocess.run(['git', '--version'], "
             "capture_output=True, text=True); print(r.stdout.strip())")
    protected = subprocess.run(
        [sys.executable, "-c",
         f"import sys; sys.path.insert(0, {str(ORCHESTRATION)!r}); "
         f"import launching; launching.startup(); {asked}"],
        cwd=tmp_path, capture_output=True, text=True)
    assert protected.stdout.startswith("git version"), protected.stdout
    unprotected_environment = {key: value for key, value in os.environ.items()
                               if key != launching.NO_CURRENT_DIRECTORY}
    unprotected = subprocess.run([sys.executable, "-c", asked], cwd=tmp_path,
                                 capture_output=True, text=True,
                                 env=unprotected_environment)
    assert not unprotected.stdout.startswith("git version"), unprotected.stdout
