"""Independent validation for story-234: the planning interview and the assist
session start in the permission mode the target's configuration declares for
them.

The harness opens a session at the developer's terminal from `l5-plan`, for
the planning interview, and from `l5-assist`. Both used to start in one fixed
permission mode, which asks about every shell command. A target can now name
the mode both start in under `interactive_permission_mode`. A target that
names nothing gets the mode both started in before, and sees no new output. A named mode is passed to Claude Code as written, and each script
says which mode it asked for, and that the setting chose it, before its session
starts. A value written as a list is refused before anything happens. The short
turn `l5-plan` runs first to propose a workflow keeps a mode of its own, which
the script declares beside the reason it is fixed.

Written from the story's acceptance criteria rather than from the
implementation. That a named mode reaches both command lines, and that the
proof of it goes red once the key stops being read, is the key's proof in
`tests/test_config_keys_are_obeyed.py`, and is not repeated here. What this
module holds is the rest:

  * **the one reading.** `harness_config.interactive_permission_mode` is pure
    over a configuration, so what it answers for an absent, empty, named and
    listed value is asked of it directly.
  * **a target that names nothing.** A real `l5-plan` and a real `l5-assist`,
    in a target whose configuration is absent the key or leaves it empty, and
    an `l5-assist` started outside any target: each command line carries the
    default the harness declares, and nothing new is printed.
  * **a value written as a list.** `l5-plan` refuses it before it fetches a
    brief, reserves an id, cuts a worktree or starts `claude`, and `l5-assist`
    refuses it before it starts its session. Each refusal names the key and
    every value.
  * **the printed line.** A target naming a mode gets one line from each
    script naming the mode and the key, before its session starts. For
    `l5-assist` that is observed across a real exec into a pipe, which is where
    a line left unflushed is lost.
  * **the classifying turn.** Whatever the key names, that turn carries the
    mode `scripts/l5-plan` declares for it, declared once, at module level,
    with its reason beside it.
  * **who reads the key and what it does not reach.** It is read in one module
    under `orchestration/` and in no script, and the Inspector's invocation
    goes on carrying `permission_mode` whatever the key names. That stage
    invocations do too is held by `permission_mode`'s own proof, whose fixture
    varies this key as well.

No permission mode is written here as an expectation. The default is read off
`harness_config`, where it is declared. The classifying turn's mode is read off
the script's declaration. Every mode a target names is one this module invents,
and none of them is a mode Claude Code accepts, because nothing here starts a
real session.

Every absence asserted here carries a demonstration that the same reading
reports the violation it exists to catch:

  * "a target naming nothing is told nothing new" sits beside the same
    sessions in a target naming a mode, where the same reading finds the line;
  * "a configuration naming nothing has no problem" sits beside the same
    reading of a list, which has one;
  * "a refused `l5-plan` claimed, cut and started nothing" sits beside the same
    invocation in a target naming one mode, which starts a session in a
    worktree, and beside the same target once a claim and a worktree are made
    in it by hand, where the same readings report both;
  * "the refusal came before the brief fetch" sits beside the same invocation
    naming one mode, which reaches the fetch and is refused there instead;
  * "a refused `l5-assist` started no session" sits beside the same launch
    naming one mode, which does;
  * "the line survives `l5-assist`'s exec" is not an absence, but a pipe that
    kept every line would pass it whatever the launcher did, so it sits beside
    a copy of the launcher that does not flush, whose line the same reading
    finds gone;
  * "the classifying turn's mode is spelled once" sits beside a constructed
    script spelling it again at the call site, which the same reading reports;
  * "no script reads the key" sits beside a constructed module that does,
    which the same scan reports.

Nothing here invokes a model. Every `claude` is the stub
`tests/test_workflow_proposal.py` puts on PATH, and an in-process assist launch
stands in for `os.execvp` the way the assist modules beside this one do. No
commit graph of this repository is read: every repository here is built under a
temporary directory.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import filed_query
import harness_config
from test_config_keys_are_obeyed import (
    PERMISSION_MODE_FLAG,
    keys_read_in,
    mode_carried_by,
    sources_to_scan,
)
from test_inspection import configuration, inspecting
from test_plan_commit import remote_refs
from test_planning_declares_how_hard_it_thinks import (
    CLASSIFYING_MODE_DECLARATION,
    THE_REQUEST,
    a_session,
    comment_block_above,
    declared_string,
    is_a_reason,
    loads_of,
)
from test_the_assist_agent_files_a_brief import ASSIST_LAUNCHER, launching
from test_workflow_proposal import (  # noqa: F401 - planning_harness is a
    ADDING,                           # fixture this module's cases request
    STUB_STDOUT,
    build_planning,
    invocations,
    plan_without_a_terminal,
    planning_harness,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The entry points that open a session at the developer's terminal, reached
#: as paths: `l5-assist` because it is run as a child here, so that its exec is
#: real, and `l5-plan` because the classifying turn's declaration is read out
#: of its source.
SCRIPTS_DIR = HARNESS_ROOT / "scripts"
PLAN_SCRIPT = "l5-plan"
ASSIST_SCRIPT = SCRIPTS_DIR / ASSIST_LAUNCHER


# --------------------------------------------------------------------------
# The key, the modes the harness declares, and the modes this module invents
# --------------------------------------------------------------------------

#: The key, and the mode both sessions start in where a target names none, both
#: read off the one module that reads the key rather than written here.
KEY = harness_config.INTERACTIVE_PERMISSION_MODE_KEY
DEFAULT_MODE = harness_config.DEFAULT_INTERACTIVE_PERMISSION_MODE


def classifying_mode() -> str:
    """The mode `scripts/l5-plan` declares for its classifying turn, read off
    the declaration rather than written here."""
    return declared_string(plan_source(), CLASSIFYING_MODE_DECLARATION)


def plan_source() -> str:
    return (SCRIPTS_DIR / PLAN_SCRIPT).read_text(encoding="utf-8")


#: A mode a target names. Invented, so no harness default and no Claude Code
#: release can be the reason a command line carries it.
A_NAMED_MODE = "xyzzyNamedForTheTerminal"

#: What a target writes as a list. More than one entry, so a refusal naming the
#: value is seen to name all of it rather than whichever entry it happened to
#: read.
LISTED_MODES = ("xyzzyFirstListedMode", "xyzzySecondListedMode")

# A command line carrying an invented mode can only have read it from the
# target if no invented mode is one the harness declares, and a refusal names
# every listed value only if each of them can be told apart.
assert not {A_NAMED_MODE, *LISTED_MODES} & {DEFAULT_MODE, classifying_mode()}, \
    "an invented mode is one the harness declares"
assert len({A_NAMED_MODE, *LISTED_MODES}) == 1 + len(LISTED_MODES), \
    "the invented modes are not all different from one another"

#: How each of those is written in a target's configuration, appended to the
#: shared planning target's file as written. The empty entry is the key with
#: nothing after it, which the configuration loader reads as an empty list.
NAMING_A_MODE = f"{KEY}: {A_NAMED_MODE}\n"
LEAVING_IT_EMPTY = f"{KEY}:\n"
WRITTEN_AS_A_LIST = f"{KEY}:\n" + "".join(f"  - {mode}\n" for mode in LISTED_MODES)

#: The configurations a target naming nothing may have: the key absent, and
#: the key written with nothing after it.
NAMING_NOTHING = {"absent": "", "empty": LEAVING_IT_EMPTY}

#: The brief key the fetch-ordering case plans from. The shared planning target
#: configures no command to fetch a brief with, so a fetch that is reached is
#: refused for that, naming the command's key.
A_BRIEF_KEY = "xyzzy-brief-1"


def lines_naming(printed: str, *words: str) -> list[str]:
    """Every line of `printed` that names all of `words`.

    The line a script prints is matched by what it must name, the mode and the
    key, rather than by its wording, which is the script's to choose.
    """
    return [line for line in printed.splitlines()
            if all(word in line for word in words)]


def assisted(target, script: Path = ASSIST_SCRIPT) -> subprocess.CompletedProcess:
    """A real `l5-assist`, started in `target`, with the stub `claude` first on
    PATH. `script` is this repository's unless a probe hands its own.

    Its streams are pipes rather than a terminal, so its stdout is block
    buffered: a line it printed and did not flush before replacing itself with
    `claude` is discarded with the process, and is not in what this returns.
    `PYTHONUNBUFFERED` is taken out of the environment it inherits for that
    reason, because a developer's shell setting it would make every line reach
    the pipe whether it was flushed or not.
    """
    environment = target.env()
    environment.pop("PYTHONUNBUFFERED", None)
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=target.root, env=environment, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=120)


#: What `l5-assist` loads from the harness root beside it: the modules it
#: imports, the prompt it renders and the shared partial in it, the schemas
#: and the workflow definitions that prompt is rendered against.
LOADED_BESIDE_IT = ("orchestration", "prompts", "schemas", "workflows")

#: Where the launcher asks for its announcement to be flushed, and what the
#: probe below writes there instead.
FLUSHED, UNFLUSHED = "flush=True", "flush=False"


def a_launcher_that_does_not_flush(tmp_path: Path) -> Path:
    """A copy of `l5-assist` that prints its announcement without flushing it,
    in a harness root of its own.

    The copy is a file rather than a link, because the launcher finds its
    harness root from its own resolved path. Everything else it loads is
    linked, since nothing here edits any of it. The anchor must occur exactly
    once, so a launcher that moved its flush fails here as itself rather than
    yielding a probe identical to what it was copied from.
    """
    root = tmp_path / "unflushed-harness"
    (root / "scripts").mkdir(parents=True)
    source = ASSIST_SCRIPT.read_text(encoding="utf-8")
    assert source.count(FLUSHED) == 1, source
    probe = root / "scripts" / ASSIST_LAUNCHER
    probe.write_text(source.replace(FLUSHED, UNFLUSHED), encoding="utf-8")
    for name in LOADED_BESIDE_IT:
        (root / name).symlink_to(HARNESS_ROOT / name)
    return probe


def launched_in(monkeypatch, where: Path) -> list[str]:
    """What an in-process `l5-assist` started in `where` hands `claude`, read
    by standing in for its exec as the assist modules do."""
    monkeypatch.chdir(where)
    return launching(monkeypatch, [ASSIST_LAUNCHER])[1]["args"]


def worktrees_of(target) -> str:
    return target.git("worktree", "list", "--porcelain").stdout


def branches_of(target) -> str:
    return target.git("branch", "--format=%(refname:short)").stdout


def left_behind(target) -> tuple:
    """Everything an `l5-plan` invocation could leave in a target and its
    remote: the refs on the remote, where a reservation is pushed; the
    worktrees and the local branches; and the state of the working tree."""
    return (remote_refs(target.remote), worktrees_of(target),
            branches_of(target), target.status())


# ==========================================================================
# The one reading
# ==========================================================================


@pytest.mark.parametrize("config", [{}, {KEY: ""}, {KEY: []}],
                         ids=["absent", "empty", "an empty list"])
def test_a_configuration_naming_nothing_reads_as_the_default(config):
    """Absent, empty and an empty list all mean the target named nothing: the
    default, not named, and no problem.

    The control for "no problem" is the same reading of a list with entries at
    the end, which has one.
    """
    read = harness_config.interactive_permission_mode(config)
    assert read.mode == DEFAULT_MODE
    assert read.named is False
    assert not read.problems

    listed = harness_config.interactive_permission_mode(
        {KEY: list(LISTED_MODES)})
    assert listed.problems


def test_a_named_mode_is_read_exactly_as_written():
    """The harness keeps no list of modes, so a name Claude Code would refuse
    is passed through as written and left for Claude Code to refuse."""
    read = harness_config.interactive_permission_mode({KEY: A_NAMED_MODE})
    assert read.mode == A_NAMED_MODE
    assert read.named is True
    assert not read.problems


def test_a_list_with_entries_is_a_problem_naming_the_key_and_every_value():
    """A list cannot be one argument on a command line. The problem names the
    key and the whole value, and the reading is not named, so no script would
    announce a mode it is about to refuse."""
    read = harness_config.interactive_permission_mode({KEY: list(LISTED_MODES)})
    said = "\n".join(read.problems)
    assert KEY in said
    for mode in LISTED_MODES:
        assert mode in said
    assert read.named is False


# ==========================================================================
# A target that names nothing
# ==========================================================================


@pytest.mark.parametrize("declares", list(NAMING_NOTHING.values()),
                         ids=list(NAMING_NOTHING))
def test_l5_plan_in_a_target_naming_nothing_starts_both_turns_as_before(
        declares, tmp_path, planning_harness):
    """Both of `l5-plan`'s invocations carry the mode they carried before the
    key existed, and the script says nothing about a mode.

    The interview's mode is the default `harness_config` declares, and the
    classifying turn's is the one the script declares. The control for "nothing
    is printed about a mode" is the next test, where the same reading over a
    target naming one finds the line.
    """
    session = a_session(build_planning(tmp_path, name="names-nothing",
                                       declares=declares), planning_harness)

    assert session.status == 0, session.output
    assert mode_carried_by(session.interview["argv"]) == DEFAULT_MODE
    assert mode_carried_by(session.classifying["argv"]) == classifying_mode()
    assert lines_naming(session.output, KEY) == []


def test_l5_plan_names_the_mode_and_the_key_just_before_the_interview_starts(
        tmp_path, planning_harness):
    """One line naming the mode and the key, printed before the interview takes
    the terminal: the interview's own output, which the stub prints when it
    starts, comes after it.

    Only the interview writes to the terminal. The classifying turn's output is
    captured into its transcript, so the stub's line in this output is the
    interview's.
    """
    session = a_session(build_planning(tmp_path, name="names-a-mode",
                                       declares=NAMING_A_MODE), planning_harness)

    assert session.status == 0, session.output
    assert mode_carried_by(session.interview["argv"]) == A_NAMED_MODE
    said = lines_naming(session.output, KEY, A_NAMED_MODE)
    assert len(said) == 1, session.output
    assert session.output.index(said[0]) < session.output.rindex(STUB_STDOUT)


@pytest.mark.parametrize("declares", list(NAMING_NOTHING.values()),
                         ids=list(NAMING_NOTHING))
def test_l5_assist_in_a_target_naming_nothing_starts_as_before_and_says_nothing(
        declares, tmp_path, monkeypatch, capsys):
    """The assist session carries the default, and the launcher prints nothing
    at all before it replaces itself, which is what it printed before the key
    existed.

    The control for "prints nothing" is the next test, the same in-process
    launch in a target naming a mode, whose output the same capture reads.
    """
    target = build_planning(tmp_path, name="assist-names-nothing",
                            declares=declares, remote=False)

    assert mode_carried_by(launched_in(monkeypatch, target.root)) == DEFAULT_MODE
    assert capsys.readouterr().out == ""


def test_l5_assist_in_a_target_naming_a_mode_carries_it_and_says_so(
        tmp_path, monkeypatch, capsys):
    """The same in-process launch and the same capture, in a target naming a
    mode: the command line carries it, and one line names it and the key."""
    target = build_planning(tmp_path, name="assist-names-a-mode",
                            declares=NAMING_A_MODE, remote=False)

    assert mode_carried_by(launched_in(monkeypatch, target.root)) == A_NAMED_MODE
    assert len(lines_naming(capsys.readouterr().out, KEY, A_NAMED_MODE)) == 1


def test_l5_assist_started_outside_any_target_starts_in_the_default(
        tmp_path, monkeypatch, capsys):
    """With no target there is no configuration to read, and the session is
    still a session: it gets the default and nothing is printed. The control
    for "nothing is printed" is the launch in a target naming a mode above."""
    outside = tmp_path / "outside-any-target"
    outside.mkdir()
    # The premise, and its control: the walk that finds a target finds none
    # from here, and does find one planted beside it.
    assert harness_config.target_root(outside) is None
    planted = tmp_path / "a-target-beside-it"
    (planted / ".harness").mkdir(parents=True)
    (planted / ".harness" / "config.yaml").write_text(NAMING_A_MODE,
                                                      encoding="utf-8")
    assert harness_config.target_root(planted) == planted

    assert mode_carried_by(launched_in(monkeypatch, outside)) == DEFAULT_MODE
    assert capsys.readouterr().out == ""


@conftest.posix_only(
    "launching", "the exec that replaces l5-assist with the session, discarding "
    "whatever it printed and did not flush; on Windows the hand-over runs the "
    "session as a child and nothing is replaced")
def test_l5_assist_says_so_before_it_replaces_itself_with_the_session(tmp_path):
    """Observed across a real exec into a pipe.

    `l5-assist` replaces its own process with `claude`, and a pipe holds what a
    process prints until it flushes, so a line printed and not flushed before
    the exec is discarded with the process. The line being in the output at
    all is therefore the flush. The stub's own line coming after it is the
    order, and the stub's log is the command line the exec really carried.

    The control is the same launch of a copy that does not flush: the session
    still starts, carrying the mode, and the line is gone. So a pass here is
    the flush rather than a pipe that would have kept the line anyway.
    """
    target = build_planning(tmp_path, name="assist-execs", declares=NAMING_A_MODE,
                            remote=False)

    result = assisted(target)

    assert result.returncode == 0, result.stdout + result.stderr
    said = lines_naming(result.stdout, KEY, A_NAMED_MODE)
    assert len(said) == 1, result.stdout
    assert result.stdout.index(said[0]) < result.stdout.rindex(STUB_STDOUT)
    started = invocations(target)
    assert [mode_carried_by(one["argv"]) for one in started] == [A_NAMED_MODE]

    unflushed = assisted(target, a_launcher_that_does_not_flush(tmp_path))
    assert unflushed.returncode == 0, unflushed.stdout + unflushed.stderr
    assert STUB_STDOUT in unflushed.stdout
    assert lines_naming(unflushed.stdout, KEY, A_NAMED_MODE) == []
    assert [mode_carried_by(one["argv"]) for one in invocations(target)] == \
        [A_NAMED_MODE, A_NAMED_MODE]


# ==========================================================================
# A value written as a list
# ==========================================================================


def test_l5_plan_refuses_a_list_before_it_claims_cuts_or_starts_anything(
        tmp_path, planning_harness):
    """Refused above the reservation, the worktree and every invocation, and
    naming the key and the whole value.

    A refusal placed below the reservation would leave the claim on the remote,
    and one placed below the worktree would leave the worktree, so the
    comparison of everything left behind is what fails if the check moves down.
    It has two controls, both in this test. The same invocation in a target
    naming one mode starts a session in a worktree it cut. And the same
    readings over the refused target, once a claim and a worktree are made in
    it by hand, report both.
    """
    listed = build_planning(tmp_path, name="listed", declares=WRITTEN_AS_A_LIST)
    before = left_behind(listed)

    refused = plan_without_a_terminal(listed, planning_harness, "--workflow",
                                      ADDING["name"], THE_REQUEST)

    said = refused.stdout + refused.stderr
    assert refused.returncode != 0, said
    assert KEY in said
    for mode in LISTED_MODES:
        assert mode in said
    assert invocations(listed) == []
    assert left_behind(listed) == before

    # Control: one mode instead of a list, run identically, gets as far as the
    # session, and the session ran in a worktree rather than in the target.
    named = build_planning(tmp_path, name="named", declares=NAMING_A_MODE)
    plan_without_a_terminal(named, planning_harness, "--workflow",
                            ADDING["name"], THE_REQUEST)
    started = invocations(named)
    assert len(started) == 1
    assert Path(started[0]["cwd"]).resolve() != named.root.resolve()

    # Control: the readings above see a claim and a worktree when there are
    # some to see. The claim goes to the remote the fixture gave this target,
    # named by its path because the fixture names the remote after the target,
    # and both are asserted to have landed, so a control that made nothing
    # fails here rather than at the comparison below.
    claimed = listed.git("push", "-q", str(listed.remote),
                         "HEAD:refs/heads/xyzzy-claimed")
    assert claimed.returncode == 0, claimed.stderr
    assert "refs/heads/xyzzy-claimed" in remote_refs(listed.remote)
    cut = listed.git("worktree", "add", "--detach",
                     str(tmp_path / "xyzzy-cut-by-hand"))
    assert cut.returncode == 0, cut.stderr
    after = left_behind(listed)
    assert after[0] != before[0]
    assert after[1] != before[1]


def test_l5_plan_refuses_a_list_before_it_fetches_a_brief(tmp_path,
                                                         planning_harness):
    """Asked to plan from a brief, a target writing the key as a list is
    refused for the list and never reaches the fetch, which this target could
    not answer and would refuse for that, naming the command it has not
    configured.

    The control is the same invocation in a target naming one mode, which gets
    past the key and is refused at the fetch instead, naming that command.
    """
    listed = build_planning(tmp_path, name="listed-brief",
                            declares=WRITTEN_AS_A_LIST)
    refused = plan_without_a_terminal(listed, planning_harness,
                                      "--brief", A_BRIEF_KEY)
    said = refused.stdout + refused.stderr
    assert refused.returncode != 0, said
    assert KEY in said
    assert filed_query.COMMAND_KEY not in said

    named = build_planning(tmp_path, name="named-brief", declares=NAMING_A_MODE)
    fetched = plan_without_a_terminal(named, planning_harness,
                                      "--brief", A_BRIEF_KEY)
    assert fetched.returncode != 0
    assert filed_query.COMMAND_KEY in fetched.stdout + fetched.stderr


def test_l5_assist_refuses_a_list_before_its_session_starts(tmp_path):
    """Refused naming the key and the whole value, with no session started:
    the stub was never exec'd, so it logged nothing.

    The control is the same launch in a target naming one mode, where the stub
    was exec'd and logged the session.
    """
    listed = build_planning(tmp_path, name="assist-listed",
                            declares=WRITTEN_AS_A_LIST, remote=False)
    refused = assisted(listed)
    assert refused.returncode != 0
    assert KEY in refused.stderr
    for mode in LISTED_MODES:
        assert mode in refused.stderr
    assert lines_naming(refused.stdout, KEY) == []
    assert invocations(listed) == []

    named = build_planning(tmp_path, name="assist-named",
                           declares=NAMING_A_MODE, remote=False)
    started = assisted(named)
    assert started.returncode == 0, started.stdout + started.stderr
    assert lines_naming(started.stdout, KEY)
    assert len(invocations(named)) == 1


# ==========================================================================
# The classifying turn
# ==========================================================================


def test_the_classifying_turn_keeps_its_declared_mode_whatever_the_key_names(
        tmp_path, planning_harness):
    """The key governs the interview and not the turn that proposes a workflow
    before it, which runs headless with one tool and keeps the mode the script
    declares for it.

    The interview of the same session carries the named mode, so the key was
    read in this very session and simply did not reach the turn.
    """
    session = a_session(build_planning(tmp_path, name="classifying",
                                       declares=NAMING_A_MODE), planning_harness)

    assert mode_carried_by(session.classifying["argv"]) == classifying_mode()
    assert mode_carried_by(session.interview["argv"]) == A_NAMED_MODE


def declaration_line(source: str, name: str) -> int:
    """The line `source` binds `name` on at module level."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == name
                for target in node.targets):
            return node.lineno
    raise AssertionError(f"{name} is not bound at module level")


def spellings_of(source: str, value: str) -> list[int]:
    """The line of every string literal in `source` that is exactly `value`."""
    return sorted(node.lineno for node in ast.walk(ast.parse(source))
                  if isinstance(node, ast.Constant) and node.value == value)


def test_the_classifying_turns_mode_is_declared_once_with_its_reason():
    """One module-level constant, with a reason beside it, spelled nowhere else
    in the script and read once, where the turn's command line is built.

    The loaded module binds the name to what its source declares, so the
    reading of the source is a reading of what runs. The control for "spelled
    nowhere else" is the constructed script below.
    """
    source = plan_source()
    declared = declared_string(source, CLASSIFYING_MODE_DECLARATION)
    line = declaration_line(source, CLASSIFYING_MODE_DECLARATION)

    assert is_a_reason(comment_block_above(source.splitlines(), line))
    assert spellings_of(source, declared) == [line]
    assert loads_of(source, CLASSIFYING_MODE_DECLARATION) == 1
    script = conftest.load_script(PLAN_SCRIPT,
                                  name="l5_plan_for_its_declared_mode")
    assert getattr(script, CLASSIFYING_MODE_DECLARATION) == declared


def test_that_reading_reports_a_mode_spelled_again_at_the_call_site():
    """The control for "spelled nowhere else": a script that declares the
    constant and then writes the literal into the command line as well is
    reported, and reads the constant nowhere. The same script passing the
    constant is not reported."""
    declared = classifying_mode()
    declaration = (f"#: Why the turn keeps this mode. Which is a reason.\n"
                   f"{CLASSIFYING_MODE_DECLARATION} = {declared!r}\n")
    spelled_again = declaration + (
        "def launch():\n"
        f"    return [{PERMISSION_MODE_FLAG!r}, {declared!r}]\n")
    passed = declaration + (
        "def launch():\n"
        f"    return [{PERMISSION_MODE_FLAG!r}, "
        f"{CLASSIFYING_MODE_DECLARATION}]\n")

    assert spellings_of(spelled_again, declared) != [
        declaration_line(spelled_again, CLASSIFYING_MODE_DECLARATION)]
    assert loads_of(spelled_again, CLASSIFYING_MODE_DECLARATION) == 0
    assert spellings_of(passed, declared) == [
        declaration_line(passed, CLASSIFYING_MODE_DECLARATION)]
    assert loads_of(passed, CLASSIFYING_MODE_DECLARATION) == 1


# ==========================================================================
# Who reads the key, and what it does not reach
# ==========================================================================


def test_the_key_is_read_in_one_module_under_orchestration_and_in_no_script():
    """Both scripts ask `harness_config` rather than reading the key from the
    configuration themselves, so there is one reading of it.

    The scan is the one `tests/test_config_keys_are_obeyed.py` holds every key
    to, over every module under `orchestration/` and every script. Its control
    is the constructed module below, reading the key both ways a script could,
    which the same scan reports.
    """
    readers = [path.resolve() for path in sources_to_scan()
               if KEY in keys_read_in(path)]
    assert readers == [Path(harness_config.__file__).resolve()]


def test_that_scan_reports_a_script_reading_the_key_itself(tmp_path):
    """The control for "in no script": a module reading the key by name, and
    one reading it through a constant of its own, are both reported."""
    by_name = tmp_path / "reads-the-key-by-name"
    by_name.write_text("def mode(config):\n"
                       f"    return config.get({KEY!r})\n", encoding="utf-8")
    by_constant = tmp_path / "reads-the-key-through-a-constant"
    by_constant.write_text(f"THE_KEY = {KEY!r}\n"
                           "def mode(config):\n"
                           "    return config[THE_KEY]\n", encoding="utf-8")

    assert KEY in keys_read_in(by_name)
    assert KEY in keys_read_in(by_constant)


def test_the_inspectors_invocation_carries_permission_mode_whatever_the_key_names(
        tmp_path):
    """The Inspector's invocation runs headless, under `permission_mode`, and a
    target naming a mode for its terminal sessions changes nothing it carries.

    Driven through the inspection module's own fixture, whose configuration
    names a `permission_mode` of its own, with this key added beside it.
    """
    config = configuration(**{KEY: A_NAMED_MODE})
    found = inspecting(tmp_path, config=config)

    modes = [one.permission_mode for one in found.invocations]
    assert modes
    assert modes == [config["permission_mode"]] * len(modes)
