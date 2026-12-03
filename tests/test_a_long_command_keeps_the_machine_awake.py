"""Independent validation for story-256: the two long commands keep the
machine from idle sleep while they run.

A laptop left alone with a run could idle-sleep partway through it, stopping
the agent mid-turn. `l5-run` now holds the machine from idle sleep around the
run, and `l5-inspect` around the inspection: on macOS through `caffeinate`
holding idle sleep off until the harness process exits, and on Linux through
`systemd-inhibit` holding an idle inhibitor for as long as a command that ends
with the harness process lives. Either way the hold is tied to the harness
process's own id, so it lets go when that process exits however it exits, and
the command also stops it on its way out. Where nothing can hold the machine
the command proceeds and says so once. A closed lid still sleeps the machine;
nothing here holds the display; and planning holds nothing.

This module holds that criterion:

  * **the hold** — on macOS the hold keeps idle sleep off for as long as the
    process with this process's id lives; on Linux it is an idle inhibitor
    held for as long as a command lives, and that command, run for real
    against a process this module controls, ends once that process is killed;
  * **let go** — the hold is stopped on the way out of the block, whether the
    block returns or raises, and killed where asking it to stop is not
    enough;
  * **nothing to hold with** — on a platform with no mechanism the harness
    knows, where the mechanism is not installed, and where it cannot be
    started, the block still runs and one line on stderr says so;
  * **a hold that failed** — an inhibitor that started and had already ended
    with a failing status by the time the block ends held nothing, and one
    line on stderr says so, naming it and its status;
  * **the two commands** — `l5-run` holds the machine awake for the length of
    the run and `l5-inspect` for the length of the inspection, each tied to
    its own process and let go before it returns, and each proceeds saying so
    once where nothing can hold it;
  * **nobody else** — only those two take the hold: nothing in
    `orchestration/` does, so neither the run nor the inspection takes one
    from inside, and `l5-plan` does not.

No test here starts the real `caffeinate` or `systemd-inhibit`, or depends on
the power management of the machine it runs on: the hold is started through
the seams the module provides, as a stand-in that records what it was asked
to do, and the one command run for real is the part of the Linux hold that
waits for the harness process, run without the inhibitor around it. That run
is waited for under a limit that only stops a command that never ends from
holding up the suite; reaching it fails naming the limit, and it runs on macOS
and Linux only, since it is the POSIX half's own watcher. On macOS and Linux
`tests/conftest.py` puts stand-ins for both programs first on every test's
PATH, so a test that drives either command without these seams starts no real
inhibitor either.

Every absence asserted here sits beside a demonstration that the same reading
reports what it is there to catch:

  * "nothing said on stderr" where the hold is taken beside the one line said
    where it cannot be;
  * "the hold had not been let go during the run" beside the same reading
    after the command returned, when it had;
  * "nothing in orchestration/ and not l5-plan" beside the same scan over a
    copy of `l5-plan` with the call planted in it, which finds it.

Nothing here invokes a model, sleeps or reads a clock.
"""
from __future__ import annotations

import ast
import errno
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import keep_awake
from operating_system import POSIX
import plan_approval

from brief_key import STORY_OPTION

HARNESS_ROOT = conftest.HARNESS_ROOT
STORY_ID = conftest.SAMPLE_STORY_ID

#: What the block is called in the one line said where nothing can hold the
#: machine. This module's own.
WHAT = "a long command of this module's"

#: The limit on waiting for the one command run for real to end once the
#: process it waits for has been killed. It only stops one that never ends
#: from holding up the suite.
NEVER_ENDS = 120

MACOS, LINUX, ELSEWHERE = "darwin", "linux", "an-operating-system-of-its-own"


def installed(name: str) -> str:
    return f"/where/it/is/installed/{name}"


def nothing_installed(name: str) -> None:
    return None


class Hold:
    """A stand-in for the process holding idle sleep off: what it was started
    with, what it was told, and whether it has ended. `obeys` says whether
    being asked to stop is enough, or whether it has to be killed; `ended`,
    where given, is the status it has already ended with, unasked. Nothing
    here waits: a wait with a limit on one that will not stop answers at once
    that the limit passed, and a wait with none on one never told to stop is
    what a real one never returns from, so it fails."""

    def __init__(self, command, *, obeys: bool, ended: int | None = None):
        self.command = list(command)
        self.obeys = obeys
        self.signals: list[str] = []
        self.returncode = ended

    @property
    def let_go(self) -> bool:
        return self.returncode is not None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.signals.append("terminate")

    def kill(self):
        self.signals.append("kill")

    def wait(self, timeout=None):
        if "kill" in self.signals or (self.obeys and "terminate" in self.signals):
            self.returncode = -1
            return self.returncode
        if timeout is None:
            raise AssertionError("waited with no limit for a hold never told to stop")
        raise subprocess.TimeoutExpired(self.command, timeout)


class Spawn:
    """The seam a hold is started through, starting a `Hold` instead of a
    process, or refusing as the operating system would where `fails`. Where
    `ended` is given, the hold it starts has already ended with that status,
    as an inhibitor that started and then failed has."""

    def __init__(self, *, obeys: bool = True, fails: OSError | None = None,
                 ended: int | None = None):
        self.obeys = obeys
        self.fails = fails
        self.ended = ended
        self.started: list[Hold] = []

    def __call__(self, command, **keywords):
        if self.fails is not None:
            raise self.fails
        hold = Hold(command, obeys=self.obeys, ended=self.ended)
        self.started.append(hold)
        return hold


def held_command(command: list[str]) -> list[str]:
    """The command an inhibitor holds for as long as it lives: what follows
    the inhibitor's own name and options."""
    rest = command[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[1:]
    return rest


# --------------------------------------------------------------------------
# The hold
# --------------------------------------------------------------------------


def test_on_macos_the_hold_keeps_idle_sleep_off_while_this_process_lives(capsys):
    """On macOS the hold is `caffeinate` keeping idle sleep off, and waiting
    for the process with this process's own id: so it lets go when the
    harness process exits however it exits. It is held while the block runs,
    let go when it ends, and nothing is said.

    The control for "nothing said" is the one line said where nothing can
    hold the machine, below."""
    spawn = Spawn()
    with keep_awake.held_awake(WHAT, system=POSIX, platform=MACOS, which=installed,
                               spawn=spawn) as hold:
        [started] = spawn.started
        assert hold is started
        assert not started.let_go
    command = started.command
    assert Path(command[0]).name == "caffeinate"
    assert "-i" in command
    assert command[command.index("-w") + 1] == str(os.getpid())
    assert started.let_go
    assert capsys.readouterr().err == ""


@conftest.posix_only(
    "keep_awake", "the Linux hold's watcher, a POSIX shell polling a process id "
    "with kill -0; the Windows hold is tested in "
    "tests/test_a_long_command_keeps_a_windows_machine_awake.py")
def test_on_linux_the_hold_is_an_idle_inhibitor_held_until_this_process_ends(
        capsys):
    """On Linux the hold is `systemd-inhibit` holding an idle inhibitor for as
    long as the command it is handed lives. That command, run for real —
    without the inhibitor around it — against a process this module controls
    in place of the harness's, is still running while that process lives and
    ends on its own once it is killed, before the block is left: so the hold
    is tied to the harness process's own id and lets go when it exits,
    however it exits."""
    harness_process = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read()"],
        stdin=subprocess.PIPE)
    commands: list[list[str]] = []

    def running_the_held_command(command, **keywords):
        commands.append(list(command))
        return subprocess.Popen(held_command(command), **keywords)

    try:
        with keep_awake.held_awake(WHAT, system=POSIX, pid=harness_process.pid,
                                   platform=LINUX, which=installed,
                                   spawn=running_the_held_command) as hold:
            assert hold.poll() is None
            harness_process.kill()
            harness_process.wait()
            try:
                assert hold.wait(timeout=NEVER_ENDS) == 0
            except subprocess.TimeoutExpired:
                hold.kill()
                raise AssertionError(
                    f"the held command had not ended {NEVER_ENDS}s after the "
                    f"process it waits for was killed")
    finally:
        if harness_process.poll() is None:
            harness_process.kill()
            harness_process.wait()
        harness_process.stdin.close()

    [command] = commands
    assert Path(command[0]).name == "systemd-inhibit"
    assert "--what=idle" in command
    assert str(harness_process.pid) in " ".join(held_command(command))
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("obeys", [True, False],
                         ids=["stops when asked", "has to be killed"])
@pytest.mark.parametrize("ends", ["returns", "raises"])
def test_the_hold_is_let_go_on_the_way_out_however_the_block_ends(
        obeys, ends):
    """The block returns, or raises, and on the way out the hold is stopped
    and waited for — killed where asking it to stop was not enough — and a
    raise goes on out of the block unchanged."""
    spawn = Spawn(obeys=obeys)

    class Ended(Exception):
        pass

    try:
        with keep_awake.held_awake(WHAT, system=POSIX, platform=MACOS, which=installed,
                                   spawn=spawn):
            if ends == "raises":
                raise Ended()
    except Ended:
        assert ends == "raises"

    [hold] = spawn.started
    assert hold.let_go
    assert hold.signals[0] == "terminate"
    assert ("kill" in hold.signals) == (not obeys)


CANNOT = {
    "a platform with no mechanism the harness knows": dict(
        platform=ELSEWHERE, which=installed, spawn=Spawn()),
    "the mechanism is not installed": dict(
        platform=MACOS, which=nothing_installed, spawn=Spawn()),
    "the mechanism cannot be started": dict(
        platform=MACOS, which=installed,
        spawn=Spawn(fails=OSError(errno.EACCES, os.strerror(errno.EACCES)))),
}


@pytest.mark.parametrize("case", list(CANNOT))
def test_where_nothing_can_hold_the_machine_the_block_runs_and_says_so_once(
        capsys, case):
    """Nothing can hold the machine awake. The block runs all the same, with
    no hold, and exactly one line on stderr says so, naming the command —
    and, where the mechanism could not be started, the operating system's
    words. Nothing is said on stdout."""
    seams = dict(CANNOT[case])
    ran = []
    with keep_awake.held_awake(WHAT, system=POSIX, **seams) as hold:
        ran.append(hold)
    assert ran == [None]
    assert seams["spawn"].started == []
    captured = capsys.readouterr()
    assert captured.out == ""
    [line] = captured.err.splitlines()
    assert WHAT in line
    if seams["spawn"].fails is not None:
        assert seams["spawn"].fails.strerror in line


#: The status the inhibitor that failed ended with: any failing status, this
#: module's own.
FAILED_WITH = 71


@pytest.mark.parametrize("platform", [MACOS, LINUX])
def test_a_hold_whose_inhibitor_had_already_failed_is_said_once(capsys, platform):
    """The inhibitor starts, and by the time the block ends it has already
    ended with a failing status — `systemd-inhibit` unable to reach the
    system bus, say — so the machine was never held. Before the block is
    left, exactly one line on stderr says so, naming the command, the
    inhibitor and the status it ended with; nothing is said on stdout.

    A hold still running when the block ends, and one never started, say
    exactly what the cases above find them saying: nothing, and the one line
    that nothing can hold the machine."""
    spawn = Spawn(ended=FAILED_WITH)
    with keep_awake.held_awake(WHAT, system=POSIX, platform=platform, which=installed,
                               spawn=spawn) as hold:
        [started] = spawn.started
        assert hold is started
    captured = capsys.readouterr()

    assert captured.out == ""
    [line] = captured.err.splitlines()
    assert WHAT in line
    assert started.command[0] in line
    assert str(FAILED_WITH) in re.findall(r"\d+", line)


# --------------------------------------------------------------------------
# The two commands
# --------------------------------------------------------------------------


def drive_l5_run(monkeypatch, target: Path, during) -> int:
    """`l5-run` driven through its `main`, naming the sample story, with the
    run-time approval letting it go on and the run replaced by `during`."""
    script = conftest.load_script("l5-run", name="l5_run_kept_awake")
    monkeypatch.setattr(script.plan_approval, "approve_waiting_plan",
                        lambda *args, **keywords: plan_approval.Outcome(True))

    def run_story(story_id, harness_root, target_root, runner=None,
                  start_stage=None, base=None, question=None, requested_by=None):
        during()
        return 0

    monkeypatch.setattr(script.story_coordinator, "run_story", run_story)
    monkeypatch.setattr(sys, "argv", ["l5-run", STORY_OPTION, STORY_ID])
    monkeypatch.chdir(target)
    return script.main()


def drive_l5_inspect(monkeypatch, target: Path, during) -> int:
    """`l5-inspect` driven through its `main` as a dry run, with the
    inspection replaced by `during`."""
    script = conftest.load_script("l5-inspect", name="l5_inspect_kept_awake")

    def inspect(target_root, config, harness_root, *, arguments, dry_run):
        during()
        return script.inspection.Report(dry_run=dry_run)

    monkeypatch.setattr(script.inspection, "inspect", inspect)
    monkeypatch.setattr(sys, "argv", ["l5-inspect", "--dry-run"])
    monkeypatch.chdir(target)
    return script.main()


COMMANDS = {"l5-run": drive_l5_run, "l5-inspect": drive_l5_inspect}


def holding_through(monkeypatch, which):
    """Have every hold the commands take go through the module's own
    `held_awake` on macOS, started as a stand-in, with `which` saying what is
    installed: the command's process id and everything else as the command
    passes them. The POSIX half is named where the command names no system,
    so the same half is driven on every machine; the command's call is the
    same on Windows, and the Windows half it reaches there is tested in
    tests/test_a_long_command_keeps_a_windows_machine_awake.py."""
    spawn = Spawn()
    real = keep_awake.held_awake

    def held_awake(what, **keywords):
        keywords.setdefault("system", POSIX)
        return real(what, platform=MACOS, which=which, spawn=spawn, **keywords)

    monkeypatch.setattr(keep_awake, "held_awake", held_awake)
    return spawn


@pytest.mark.parametrize("name", list(COMMANDS))
def test_each_long_command_holds_the_machine_awake_for_the_length_of_its_work(
        target_root, monkeypatch, capsys, name):
    """Each command, driven through its `main`: while the run or the
    inspection is under way exactly one hold has been taken and not let go,
    tied to the command's own process; by the time the command returns it has
    been let go; and nothing is said on stderr.

    The control for "not let go during the work" is the same reading once
    the command has returned."""
    spawn = holding_through(monkeypatch, installed)
    during: list[list[bool]] = []
    capsys.readouterr()

    code = COMMANDS[name](monkeypatch, target_root,
                          lambda: during.append([hold.let_go
                                                 for hold in spawn.started]))

    assert code == 0
    assert during == [[False]]
    [hold] = spawn.started
    assert hold.command[hold.command.index("-w") + 1] == str(os.getpid())
    assert hold.let_go
    assert name not in capsys.readouterr().err


@pytest.mark.parametrize("name", list(COMMANDS))
def test_each_long_command_proceeds_where_nothing_can_hold_the_machine(
        target_root, monkeypatch, capsys, name):
    """Nothing is installed that can hold the machine. Each command still does
    its work, and says so once on stderr, naming itself."""
    spawn = holding_through(monkeypatch, nothing_installed)
    during: list[bool] = []
    capsys.readouterr()

    code = COMMANDS[name](monkeypatch, target_root, lambda: during.append(True))

    assert code == 0
    assert during == [True]
    assert spawn.started == []
    assert len([line for line in capsys.readouterr().err.splitlines()
                if name in line]) == 1


# --------------------------------------------------------------------------
# Nobody else takes the hold
# --------------------------------------------------------------------------


HOLD = keep_awake.held_awake.__name__


def callers_of_the_hold(paths) -> list[str]:
    """The files among `paths` whose code calls the hold, by any route that
    names it."""
    found = []
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr == HOLD)
                    or (isinstance(node.func, ast.Name) and node.func.id == HOLD)):
                found.append(Path(path).relative_to(HARNESS_ROOT).as_posix()
                             if Path(path).is_relative_to(HARNESS_ROOT)
                             else Path(path).name)
                break
    return sorted(found)


def shipped_code() -> list[Path]:
    """Every Python file the harness ships under `scripts/` and
    `orchestration/`: the entry points, which carry no suffix and say they
    are Python on their first line, and the modules they import."""
    scripts = sorted(
        path for path in (HARNESS_ROOT / "scripts").iterdir()
        if path.is_file() and "python" in path.read_text(
            encoding="utf-8", errors="replace").partition("\n")[0])
    return scripts + sorted((HARNESS_ROOT / "orchestration").glob("*.py"))


def test_only_l5_run_and_l5_inspect_take_the_hold():
    """Among the entry points and the modules they import, exactly `l5-run`
    and `l5-inspect` call the hold: nothing in `orchestration/` does, so
    neither the run nor the inspection — the one a run makes before its
    judging stage included — takes one from inside, and `l5-plan`'s interview
    holds nothing.

    The control is the next case, where the same scan finds the call planted
    in a copy of `l5-plan`."""
    shipped = shipped_code()
    assert HARNESS_ROOT / "scripts" / "l5-plan" in shipped
    assert callers_of_the_hold(shipped) == ["scripts/l5-inspect", "scripts/l5-run"]


def test_the_same_scan_finds_the_hold_planted_in_l5_plan(tmp_path):
    """The control for the scan above: a copy of `l5-plan` with the hold
    called around its `main` is found by the same scan."""
    source = (HARNESS_ROOT / "scripts" / "l5-plan").read_text(encoding="utf-8")
    planted = tmp_path / "l5-plan"
    planted.write_text(
        source + f"\n\ndef planted():\n    with keep_awake.{HOLD}('l5-plan'):\n"
                 f"        return main()\n", encoding="utf-8")
    assert callers_of_the_hold([planted]) == ["l5-plan"]
