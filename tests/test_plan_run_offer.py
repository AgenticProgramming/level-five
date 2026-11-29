"""Independent validation for story-059: l5-plan runs the story it just
planned, when the developer asks it to.

Since story-262 there is no separate offer to run the story: the approval menu
that ends planning offers approve and run beside approve and exit, and this
module holds what each does once the plan is committed and pushed — approve
and run starts the run in the planning worktree on the developer's terminal,
approve and exit starts nothing and prints the command that runs the story
later. Every reply is composed from the menu's declaration.

The subject is a *script that commits and pushes something on an answer it
read*, so almost nothing here is asserted from source. The throwaway
target repository, the stub `claude` on PATH and the bare remote are
`tests/test_plan_commit.py`'s, imported rather than rebuilt; what this module
adds is a mirrored harness root whose `scripts/l5-plan` is a copy of the shipped
script and whose `scripts/l5-run` is a stub that records the argument list it
was given and whether its three standard streams are a terminal. The real
`scripts/l5-run` is never executed and no model is invoked anywhere in this
file: every planning session is the stub, and every run is the stub.

The mirrored root is the same idiom `test_plan_time_validation.pre_story_harness`
uses — a scripts directory of its own, every other harness directory a symlink
to the real one — for the same reason: the script under test then loads the
same config, workflow, rules and prompt template the shipped one does, and the
only thing that differs is the sibling it launches.

Every assertion here that claims an absence carries a control showing the same
observation reporting the violation it exists to catch:

  * "approve and exit starts nothing" sits beside the same fixture answered
    with approve and run, where the run stub's log does appear;
  * "a commit that fails starts nothing" and "a push that fails starts
    nothing" each sit beside the same repository with the failure removed,
    where the command is printed;
  * "a commit or a push that fails after approve and run starts nothing"
    each sit beside the same repository with the failure removed, answered
    with approve and run, where the run stub's log does appear;
  * "approve and exit into a failed commit or push says nothing of a run not
    started" sits beside the same failure answered with approve and run, where
    the line saying no run was started is printed;
  * "a session with more than one artifact is not offered approve and run"
    sits beside a single-artifact run on the same kind of terminal, which is;
  * "stdin that is not a terminal exits rather than blocking" sits beside a
    harness whose menu asks regardless of the terminal and reads from a pipe
    the test holds open and never writes to, where the same invocation is
    heard asking and a bounded wait then reports the block;
  * "the launch passes no capture or redirect argument" sits beside the same
    reading of that call with `capture_output=True` planted in it.
"""
import ast
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest
import machine_load
import brief_key
import context_assembler
import directory_link
import harness_config
import launching
import plan_approval
import plan_mandate
import plan_run_offer
import process_tree
import story_coordinator
import worktrees

from test_plan_commit import (  # noqa: F401 - fixtures used by name
    SESSION_WRITE_DEADLINE,
    Planning,
    artifact,
    bare_remote,
    drain,
    make_planning,
    planning,
    remote_refs,
    writes,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_PLAN = HARNESS_ROOT / "scripts" / "l5-plan"
PLAN_RUN_OFFER = HARNESS_ROOT / "orchestration" / "plan_run_offer.py"

#: The option a story is named to `l5-run` by, read from where it is declared:
#: the offer launches the story by it, and a command printed for a story with
#: no brief names the story by it.
STORY_OPTION = brief_key.STORY_OPTION

#: The workflow the sessions below render against, stated rather than left to
#: a fallback: since story-072 l5-plan reads no configured workflow key, and
#: without --workflow it proposes a workflow and asks the developer to confirm
#: it before the session starts. This module's subject is the run offer, which
#: comes after the session, so every session here says which workflow it
#: planned under and none of them reaches the proposal at all.
PLANNED_WORKFLOW = "story-workflow"

#: The approving answers, composed from the menu's declaration.
RUNS = conftest.APPROVES_AND_RUNS.encode()
EXITS = conftest.APPROVES.encode()

#: The menu line offering approve and run, as the short screen prints it.
APPROVE_AND_RUN_LINE = (
    f"{plan_approval.APPROVE_AND_RUN.number}  {plan_approval.APPROVE_AND_RUN.words}"
)

#: The prompt beneath the menu at the end of planning.
PLANNING_PROMPT = plan_approval.question("l5-plan")

#: A stub `l5-run`. It records the argument list it was given, the directory it
#: was started in and whether its three standard streams are a terminal, and
#: exits with the status it was told to. It starts no story and reads no
#: artifact, so a log that exists afterwards means l5-plan launched the run.
RUN_STUB = '''\
#!/usr/bin/env python3
import json
import os
import pathlib
import sys

pathlib.Path(os.environ["L5_RUN_STUB_LOG"]).write_text(
    json.dumps({
        "argv": sys.argv,
        "cwd": os.getcwd(),
        "tty": [os.isatty(0), os.isatty(1), os.isatty(2)],
    }),
    encoding="utf-8",
)
sys.stdout.write("stub run\\n")
sys.stdout.flush()
sys.exit(int(os.environ.get("L5_RUN_STUB_EXIT", "0")))
'''

#: The terminal check, redefined to answer yes whatever stdin is. Appended to
#: the working tree's own source, never to a pinned revision, and used once: as
#: the control for the non-terminal case, where it is what lets the menu ask.
BLOCKING_OFFER = '''

def can_prompt(stream):
    return True


'''

#: The menu's reader, redefined to print its prompt and read standard input
#: whatever it is — the version the terminal check exists to prevent. With the
#: terminal check above answering yes, an invocation whose standard input is
#: no terminal reaches the menu and reads there, and one given a pipe the test
#: holds open and never writes to blocks there.
APPROVING_MANDATE = '''

def menu_choice(stream, prompt, answers):
    import sys
    print(prompt, end="", flush=True)
    return answers.get(sys.stdin.readline().strip())
'''


# --------------------------------------------------------------------------
# A harness root whose l5-run is a stub, and the runners that drive it.
# --------------------------------------------------------------------------


@dataclass
class Harness:
    """A harness root running the shipped l5-plan beside a stub l5-run."""

    root: Path
    log: Path

    @property
    def plan(self) -> Path:
        return self.root / "scripts" / "l5-plan"

    @property
    def run_script(self) -> Path:
        return self.root / "scripts" / "l5-run"

    def launched(self) -> dict:
        return json.loads(self.log.read_text(encoding="utf-8"))

    def env(self, planning: Planning, **stub) -> dict:
        return planning.env(L5_RUN_STUB_LOG=str(self.log), **stub)


def link_directory(target: Path, at: Path) -> None:
    """Link the directory `target` at `at`, as the harness links one.

    A symlink, exactly as on macOS and Linux it always was; on Windows, where
    a symlink can need a privilege a developer may not hold, a directory
    junction in its place.
    """
    linked = directory_link.link(target, at)
    assert not linked.problem, linked.problem


def stubbed_harness(tmp_path: Path, offer_source: str | None = None,
                    approve_source: str | None = None) -> Harness:
    """A harness root whose l5-run is the stub above.

    `scripts/l5-plan` is a copy of the shipped script rather than a symlink,
    because the script resolves its harness root from its own resolved path and
    a symlink would resolve back to the real one — where `scripts/l5-run` is the
    real one. Every other directory is a symlink to the real thing, so this runs
    the shipped orchestration, prompts, schemas, workflows and rules.

    `offer_source`, when given, replaces `orchestration/plan_run_offer.py`; it
    is used by the one control that needs an offer that behaves differently.
    `approve_source` is appended to `orchestration/plan_mandate.py` in the same
    copy, so that control can get as far as the offer it is about.
    """
    root = tmp_path / "stubbed-harness"
    (root / "scripts").mkdir(parents=True)
    for name in ("prompts", "schemas", "workflows", "rules"):
        link_directory(HARNESS_ROOT / name, root / name)
    if offer_source is None:
        link_directory(HARNESS_ROOT / "orchestration", root / "orchestration")
    else:
        shutil.copytree(HARNESS_ROOT / "orchestration", root / "orchestration",
                        copy_function=story_coordinator.copy_with_current_access_time)
        (root / "orchestration" / PLAN_RUN_OFFER.name).write_text(
            offer_source, encoding="utf-8")
        if approve_source is not None:
            mandate = root / "orchestration" / "plan_mandate.py"
            mandate.write_text(
                mandate.read_text(encoding="utf-8") + approve_source,
                encoding="utf-8",
            )
    plan = root / "scripts" / "l5-plan"
    plan.write_text(L5_PLAN.read_text(encoding="utf-8"), encoding="utf-8")
    plan.chmod(0o755)
    run = root / "scripts" / "l5-run"
    run.write_text(RUN_STUB, encoding="utf-8")
    run.chmod(0o755)
    return Harness(root, tmp_path / "launched.json")


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    return stubbed_harness(tmp_path / "harness")


def plan_command(harness: Harness, *args: str) -> list[str]:
    """The l5-plan invocation both runners without a terminal start."""
    return [sys.executable, str(harness.plan), "--workflow", PLANNED_WORKFLOW,
            *args]


def plan_without_a_terminal(harness: Harness, planning: Planning, *args: str,
                            timeout: int = 120,
                            **stub) -> subprocess.CompletedProcess:
    """Run l5-plan with stdin redirected from /dev/null.

    The timeout is the whole point of this runner: a version of the offer that
    asked anyway and waited for an answer would never return, and this reports
    that as a failure rather than as a hung suite.
    """
    with open(os.devnull, "rb") as devnull:
        return subprocess.run(
            plan_command(harness, *args),
            cwd=planning.root, env=harness.env(planning, **stub),
            stdin=devnull, capture_output=True, text=True, encoding="utf-8",
            timeout=timeout,
        )


def start_on_a_held_pipe(harness: Harness, planning: Planning, *args: str,
                         **stub) -> subprocess.Popen:
    """Start l5-plan with stdin a pipe the caller holds open and never writes
    to, which is no terminal, without waiting for it: its output comes back on
    a pipe the caller reads as it is written, so the caller can hear what
    l5-plan says on its way into a question before deciding anything about the
    wait. A read of that stdin blocks, where a read of the null device
    `plan_without_a_terminal` gives ends at once.

    Started through the platform layer so it can be stopped whole, so the
    caller can end it and anything it started together: on macOS and Linux in
    a session of its own, as it always was."""
    return process_tree.start(
        plan_command(harness, *args),
        cwd=planning.root, env=harness.env(planning, **stub),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )


def run_as_typed(command: str, **options) -> subprocess.CompletedProcess:
    """Run a printed command as a person types it, in the shell it is written
    for: a POSIX shell on macOS and Linux, PowerShell on Windows."""
    if conftest.ON_WINDOWS:
        return subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            **options)
    return subprocess.run(command, shell=True, **options)


def plan_on_a_terminal(harness: Harness, planning: Planning, *args: str,
                       reply: bytes | None = None, **stub) -> tuple[int, str]:
    """Run l5-plan with a pty for stdin, stdout and stderr, and answer it.

    The reply is written to the pty as soon as the process starts, the way
    `test_plan_commit`'s interrupt test writes its own: nothing between here and
    the approval menu reads stdin — the stub session does not — so the bytes
    wait in the terminal's buffer until the menu reads them. It defaults to
    approve and exit, and the end of input follows it, so a reply the menu does
    not settle is rejected rather than left waiting.

    Windows has no pty a test can hand a child, so there l5-plan is started
    at `conftest.run_at_a_terminal`'s stand-in terminal, with the reply in it
    and its end the end of input, and stdout and stderr interleaved on one
    pipe as a pty interleaves them.
    """
    command = [sys.executable, str(harness.plan),
               "--workflow", PLANNED_WORKFLOW, *args]
    answer = EXITS if reply is None else reply
    if conftest.ON_WINDOWS:
        result = conftest.run_at_a_terminal(
            command, reply=answer.decode(), cwd=planning.root,
            env=harness.env(planning, **stub),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode(errors="replace")
    import pty

    master, slave = pty.openpty()
    process = subprocess.Popen(
        command,
        cwd=planning.root, env=harness.env(planning, **stub),
        stdin=slave, stdout=slave, stderr=slave,
        start_new_session=True,
    )
    os.close(slave)
    os.write(master, answer + conftest.END_OF_INPUT.encode())
    return drain(process, master)


def wrote(story_id: str = "story-900") -> str:
    return writes((f".harness/stories/{story_id}.yaml", artifact(story_id)))


def command_for(harness: Harness, planning: Planning, story_id: str,
                base: str | None = None) -> str:
    """The command the offer renders, from the directory l5-plan was run in."""
    cwd = Path.cwd()
    os.chdir(planning.root)
    try:
        return plan_run_offer.run_command(harness.root, story_id, base)
    finally:
        os.chdir(cwd)


def sentence_for(harness: Harness, planning: Planning, story_id: str,
                 base: str | None = None) -> str:
    """The sentence naming the command that offers a plan for approval later,
    as l5-plan prints it from the directory it was run in.

    Since story-231 every outcome that leaves a plan uncommitted ends with it,
    so the command is printed on those paths too — inside this sentence, as
    the way to approve the plan later, and never as an offer to run it now.
    """
    cwd = Path.cwd()
    os.chdir(planning.root)
    try:
        return plan_approval.offer_sentence(harness.root, story_id, base)
    finally:
        os.chdir(cwd)


def offered_now(printed: str, story_id: str) -> bool:
    """Whether the menu offering approve and run was shown about `story_id`:
    the short screen names the story, and the menu beneath it offers approve
    and run."""
    return story_id in printed and APPROVE_AND_RUN_LINE in printed


# --------------------------------------------------------------------------
# Approve and run runs it, and the run is the terminal's.
# --------------------------------------------------------------------------


def test_approve_and_run_starts_the_run_for_the_story_that_was_just_committed(
        harness: Harness, planning: Planning):
    """The artifact is committed and pushed, and then the run is launched."""
    remote = planning.remote
    refs_before = remote_refs(remote)

    status, _ = plan_on_a_terminal(harness, planning, "add a thing",
                                   reply=RUNS, L5_STUB_WRITE=wrote(),
                                   L5_RUN_STUB_EXIT=6)

    # Where the plan landed since story-117: on the story branch, committed in
    # the planning worktree and pushed from there, rather than on the branch
    # the invoking checkout happens to stand on.
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]
    assert remote_refs(remote) != refs_before
    launched = harness.launched()
    assert launched["argv"] == [str(harness.run_script), STORY_OPTION, "story-900"]
    # An accepted offer continues in the worktree planning ran in, so the run
    # creates no second worktree and re-cuts no branch.
    worktree = worktrees.find(planning.root, planning.planned_branch())
    assert worktree is not None, "an accepted offer keeps the planning worktree"
    assert launched["cwd"] == str(worktree.resolve())
    # l5-plan exits with the run's own status.
    assert status == 6


@conftest.skipped_on_windows(
    "tests/test_plan_run_offer.py::test_the_launch_passes_no_capture_or_redirect_argument")
def test_the_run_is_given_the_terminal_l5_plan_was_given(harness: Harness,
                                                         planning: Planning):
    """Nothing captures, pipes or buffers the run's output."""
    plan_on_a_terminal(harness, planning, "add a thing", reply=RUNS,
                       L5_STUB_WRITE=wrote())

    assert harness.launched()["tty"] == [True, True, True]


def subprocess_run_keywords(source: str, function: str) -> list[str]:
    """The keyword arguments the named function passes to `subprocess.run`.

    A redirect or a capture can only reach the child as one of these, so this
    is what "the child inherits the terminal" is read off. The control below
    plants one and shows the reading reports it.
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function:
            return sorted(
                keyword.arg or "**"
                for call in ast.walk(node)
                if isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "run"
                for keyword in call.keywords
            )
    raise AssertionError(f"{function} is not defined in this source")


#: The keywords the launch is allowed to pass. Since story-117 it passes the
#: working directory the run is to be started in, which is what makes an
#: accepted offer continue in the planning worktree; it is neither a capture
#: nor a redirect, so the child still inherits the terminal. Stated as the
#: whole permitted set rather than subtracted from what is found, so a capture
#: added beside it is reported rather than allowed through.
LAUNCH_KEYWORDS = ["cwd"]


def test_the_launch_passes_no_capture_or_redirect_argument():
    source = PLAN_RUN_OFFER.read_text(encoding="utf-8")
    assert subprocess_run_keywords(source, "launch_run") == LAUNCH_KEYWORDS

    # Control: the same reading of the same call with a capture planted in it.
    planted = source.replace(
        "cwd=None if cwd is None else str(cwd),",
        "cwd=None if cwd is None else str(cwd), capture_output=True,",
    )
    assert planted != source, "the launch's call site has moved"
    assert subprocess_run_keywords(planted, "launch_run") == \
        sorted([*LAUNCH_KEYWORDS, "capture_output"])


# --------------------------------------------------------------------------
# Approve and exit starts nothing, and prints a command instead.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("reply", [EXITS, b"maybe not\n\n" + EXITS],
                         ids=["approve and exit", "asked again, then approve and exit"])
def test_approve_and_exit_starts_nothing(harness: Harness,
                                                    planning: Planning,
                                                    reply: bytes):
    status, output = plan_on_a_terminal(harness, planning, "add a thing",
                                        reply=reply, L5_STUB_WRITE=wrote())

    assert status == 0
    assert not harness.log.exists()
    assert command_for(harness, planning, "story-900") in output

    # Control: the same harness and the same repository, answered with approve
    # and run, where the run is launched — so "nothing was started" is the reply's doing
    # rather than a stub that never records anything.
    plan_on_a_terminal(harness, planning, "add another thing", reply=RUNS,
                       L5_STUB_WRITE=wrote("story-901"))
    assert harness.launched()["argv"] == [str(harness.run_script), STORY_OPTION, "story-901"]


def test_the_printed_command_taken_verbatim_starts_the_story_unmodified(
        harness: Harness, planning: Planning):
    """What is printed is pasted back into a shell and run, from the same cwd.

    Declined on a terminal rather than run without one: since story-087 an
    invocation with no terminal commits nothing at all, so the skip path — the
    path that prints the command — is reached by answering the offer rather
    than by having no offer made.
    """
    _, output = plan_on_a_terminal(harness, planning, "add a thing",
                                   reply=EXITS, L5_STUB_WRITE=wrote())
    command = command_for(harness, planning, "story-900")
    assert command in output

    run_as_typed(command, cwd=planning.root, env=harness.env(planning),
                 check=True, capture_output=True)

    assert harness.launched()["argv"] == [str(harness.run_script), STORY_OPTION, "story-900"]


@pytest.mark.parametrize("where, expected", [
    ("root", os.path.join("scripts", "l5-run")),
    ("scripts", f".{os.sep}l5-run"),
    ("elsewhere", None),
])
def test_the_command_names_the_script_as_it_must_be_typed(
        harness: Harness, tmp_path: Path, monkeypatch, where: str,
        expected: str | None):
    """Relative when the script lies beneath the current directory, else absolute.

    A relative name carrying no separator is written `./l5-run`, because a bare
    name is looked up on PATH rather than in the current directory. Each
    rendering is then run from the directory it was rendered for, so what is
    asserted is that the command works rather than that it reads a certain way.
    """
    outside = tmp_path / "outside"
    outside.mkdir()
    cwd = {"root": harness.root, "scripts": harness.root / "scripts",
           "elsewhere": outside}[where]
    monkeypatch.chdir(cwd)

    command = plan_run_offer.run_command(harness.root, "story-900")

    typed = [str(harness.run_script) if expected is None else expected,
             STORY_OPTION, "story-900"]
    if conftest.ON_WINDOWS:
        # Written for PowerShell there, through the interpreter, around the
        # same name for the script.
        assert command == launching.printed_command(typed)
    else:
        assert command == " ".join(typed)
    environment = dict(os.environ, L5_RUN_STUB_LOG=str(harness.log))
    run_as_typed(command, cwd=cwd, env=environment, check=True,
                 capture_output=True)
    assert harness.launched()["argv"][1:] == [STORY_OPTION, "story-900"]


def test_the_menu_is_read_until_a_choice_is_named_and_no_further():
    """Driven directly, so what is asserted is the number of reads.

    Since story-262 the run is chosen on the approval menu, whose reader asks
    again on an answer naming no choice on offer — so a word and an empty line
    are read past, the number is read and decides, and everything after it is
    left unread.
    """
    class CountingTerminal:
        def __init__(self, text: str):
            self.remaining = text
            self.reads = 0

        def isatty(self) -> bool:
            return True

        def readline(self) -> str:
            self.reads += 1
            line, _, self.remaining = self.remaining.partition("\n")
            return f"{line}\n"

    answers = {choice.number: choice for choice in plan_approval.PLANNING_MENU}
    stream = CountingTerminal(f"maybe\n\n{conftest.APPROVES_AND_RUNS}STILL-UNREAD\n")
    assert plan_mandate.menu_choice(stream, PLANNING_PROMPT, answers) \
        == plan_approval.APPROVE_AND_RUN
    assert stream.reads == 3
    assert "STILL-UNREAD" in stream.remaining

    # Control: the same reader over approve and exit chooses that and reads
    # once, so the three reads above are the asking again rather than a reader
    # that reads everything.
    exiting = CountingTerminal(f"{conftest.APPROVES}STILL-UNREAD\n")
    assert plan_mandate.menu_choice(exiting, PLANNING_PROMPT, answers) \
        == plan_approval.APPROVE_AND_EXIT
    assert exiting.reads == 1


# --------------------------------------------------------------------------
# No terminal: nothing is asked, nothing is read, nothing blocks.
# --------------------------------------------------------------------------


def test_stdin_that_is_not_a_terminal_is_never_prompted_and_exits(
        harness: Harness, planning: Planning):
    """Nothing is asked, nothing is read, nothing blocks — and nothing is run.

    The subject is unchanged and the observation is stronger. Before
    story-087 an invocation with no terminal committed and then printed the
    command instead of asking; now it stamps no mandate, commits nothing, and
    says so — so the offer is not reached at all. What still holds, and is
    what this test is here for, is that no prompt was written and the process
    exited rather than waiting for an answer nobody could give.

    Asserted as the whole of stdout rather than as a substring, because "no
    prompt was written" is a claim about everything that was written, and a
    prompt ends without a newline where every line here has one. Since
    story-117 three of those lines are the reservation, the worktree the
    session ran in and the worktree kept for the artifacts to be repaired in;
    each is subtracted by what it says and required to be on exactly one line,
    so every byte written is still accounted for.

    Since story-231 three more are the claim on the id the plan carries, which
    is not the id the session reserved: the carried id claimed, named in the
    planning record, and the reserved claim given back. They are subtracted the
    same way. And the refusal now ends by naming the command that offers the
    plan for approval later, under the id it carries, in the sentence the
    run-time approval prints too: that command is printed, on the last line
    and only there, and the offer to run the story now is still never made.
    """
    result = plan_without_a_terminal(harness, planning, "add a thing",
                                     L5_STUB_WRITE=wrote())

    assert result.returncode == 1
    assert not harness.log.exists()
    lines = result.stdout.splitlines()
    said_since_117 = ("l5-plan: reserved ", "l5-plan: planning in ",
                      "l5-plan: kept the worktree ")
    said_since_231 = ("l5-plan: the plan carries story-900, not the reserved ",
                      "l5-plan: the planning record names story-900 ",
                      "l5-plan: released the claim on ")
    subtracted = said_since_117 + said_since_231
    for marker in subtracted:
        assert sum(line.startswith(marker) for line in lines) == 1, result.stdout
    lines = [line for line in lines
             if not any(line.startswith(marker) for marker in subtracted)]
    assert len(lines) == 4, result.stdout
    assert lines[0] == "stub session"
    # The middle line's wording belongs to the story that added it; what this
    # module holds is that it is one line and that it is the reason.
    assert "no mandate" in lines[1]
    # The path is the one the script resolved from the directory it ran in, so
    # it is matched at both ends rather than rebuilt here.
    assert lines[2].startswith("l5-plan: committed nothing;")
    assert lines[2].endswith(
        "story-900.yaml remain in the working tree.")
    assert lines[3] == "l5-plan: " + sentence_for(harness, planning, "story-900")
    assert result.stdout.endswith("\n")
    assert result.stdout.count(command_for(harness, planning, "story-900")) == 1
    assert PLANNING_PROMPT not in result.stdout
    assert not offered_now(result.stdout, "story-900")


#: How long the control below lets the blocked menu stand before it asks
#: whether l5-plan returned. It is reached only once l5-plan has said it is at
#: the menu, so the only thing it bounds is a read from a pipe the test holds
#: open and never writes to, which no machine finishes inside any limit.
BLOCKED_OFFER_LIMIT = 20

#: What l5-plan prints on its way into the menu's read: the prompt beneath the
#: menu. Hearing it is l5-plan saying it is at the menu.
AT_THE_OFFER = PLANNING_PROMPT


def hear_on_a_pipe(stream, said: str,
                   deadline: float = SESSION_WRITE_DEADLINE) -> str:
    """Read the pipe `stream` until the child has printed `said`, and return
    all of it.

    The pipe is read on a thread of its own and what it reads is handed back
    through a queue, so this listens on every system: Windows has no selector
    over a pipe. A child that did not get there inside `deadline` left the
    caller's question unasked, which is reported through
    `machine_load.inconclusive`; a child whose output ended without saying it
    ended instead of asking, which is a failure, because no amount of load
    makes a script skip a question.
    """
    chunks: queue.Queue = queue.Queue()

    def read() -> None:
        while True:
            try:
                chunk = stream.read1(4096)
            except (OSError, ValueError):    # the caller closed the pipe
                chunk = b""
            chunks.put(chunk)
            if not chunk:
                return

    threading.Thread(target=read, daemon=True).start()
    heard = ""
    expires = time.monotonic() + deadline
    while said not in heard:
        remaining = expires - time.monotonic()
        if remaining <= 0:
            machine_load.inconclusive(
                f"the child never printed {said!r} within {deadline:g}s, so it "
                f"never reached the point this test acts at; it had said: "
                f"{heard!r}")
        try:
            chunk = chunks.get(timeout=remaining)
        except queue.Empty:
            continue
        if not chunk:
            raise AssertionError(
                f"the child ended without printing {said!r}; it said: {heard!r}")
        heard += chunk.decode(errors="replace")
    return heard


def test_a_bounded_wait_reports_an_offer_that_asks_anyway(tmp_path: Path,
                                                          planning: Planning):
    """The control for the test above.

    The harness here carries a terminal check that answers yes whatever stdin
    is and a menu reader that reads standard input whatever it is — the
    version the terminal check exists to prevent. The same invocation, given
    for its standard input a pipe that is no terminal, which the test holds
    open and never writes to, is heard offering the menu, and then does not
    return, and the bounded wait says so. Without this, "it exited" would be a
    claim about a wait that has never had anything to wait for. A pipe rather
    than the null device the case is given, because a read there ends at once
    and would block nothing; and rather than a fifo, which Windows has none
    of, so the control runs wherever its case does.

    The menu is offered before anything is stamped or committed, so the
    observation that the block is at the menu is that nothing was committed.
    A machine that did not let l5-plan get that far is reported inconclusive
    by the helper that listens for it, and the limit is reached only by the
    blocked menu.
    """
    blocking = stubbed_harness(
        tmp_path / "blocking",
        PLAN_RUN_OFFER.read_text(encoding="utf-8") + BLOCKING_OFFER,
        APPROVING_MANDATE,
    )
    process = start_on_a_held_pipe(blocking, planning, "add a thing",
                                   L5_STUB_WRITE=wrote())
    try:
        heard = hear_on_a_pipe(process.stdout, AT_THE_OFFER)
        assert offered_now(heard, "story-900"), heard
        # Nothing was committed: the block is at the menu, ahead of the stamp.
        assert planning.git("log", "--all", "--format=%H", "--",
                            ".harness/stories/story-900.yaml").stdout.strip() == ""
        with pytest.raises(subprocess.TimeoutExpired):
            process.wait(timeout=BLOCKED_OFFER_LIMIT)
    finally:
        # The whole tree, so the stub session and anything else l5-plan
        # started go with it; then the pipe the menu was blocked on.
        process_tree.stop(process)
        process.wait()
        process.stdin.close()
        process.stdout.close()


# --------------------------------------------------------------------------
# --base reaches both the launched run and the printed command.
# --------------------------------------------------------------------------


def test_base_reaches_the_launched_run(harness: Harness, planning: Planning):
    plan_on_a_terminal(harness, planning, "--base", "main", "add a thing",
                       reply=RUNS, L5_STUB_WRITE=wrote())

    assert harness.launched()["argv"] == [
        str(harness.run_script), STORY_OPTION, "story-900", "--base", "main"]


def test_base_reaches_the_printed_command(harness: Harness, planning: Planning):
    """Declined on a terminal, for the reason the skip-path test above is."""
    _, output = plan_on_a_terminal(harness, planning, "--base", "main",
                                   "add a thing", reply=EXITS,
                                   L5_STUB_WRITE=wrote())

    with_base = command_for(harness, planning, "story-900", "main")
    assert with_base.endswith("story-900 --base main")
    # The pty carries a carriage return before each newline; the comparison is
    # about the line's content, so they are dropped before it is split.
    lines = output.replace("\r", "").splitlines()
    printed = [line for line in lines if line.endswith(with_base)]
    assert len(printed) == 1, output
    # Compared as a whole line rather than as a substring: the rendering
    # without a base is a prefix of this one, so a substring search would pass
    # on either and say nothing about which was printed.
    without_base = command_for(harness, planning, "story-900")
    assert [line for line in lines if line.endswith(without_base)] == []


# --------------------------------------------------------------------------
# The offer is reached only after the commit and the push have succeeded.
# --------------------------------------------------------------------------


def refuse_to_commit(planning: Planning) -> None:
    """A pre-commit hook that fails, so `git commit` does."""
    hooks = planning.root.joinpath(".git", "hooks")
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def test_a_commit_that_fails_returns_1_and_offers_nothing(harness: Harness,
                                                          planning: Planning):
    refuse_to_commit(planning)
    before = planning.head()

    status, output = plan_on_a_terminal(harness, planning, "add a thing",
                                        reply=EXITS, L5_STUB_WRITE=wrote())

    assert status == 1
    assert planning.head() == before
    assert "could not commit" in output
    assert not harness.log.exists()
    # Since story-231 a commit that fails names the command that offers the
    # plan for approval later, in the sentence every such outcome ends with;
    # what this holds is that approve and exit's line handing over the command
    # is not printed, and that the command is printed in that sentence and
    # nowhere else.
    assert f"with: {command_for(harness, planning, 'story-900')}" not in output
    assert output.count(sentence_for(harness, planning, "story-900")) == 1, output
    assert output.count(command_for(harness, planning, "story-900")) == 1

    # Control: the same repository with the hook removed. The commit succeeds
    # and approve and exit hands over the command — so the absence above is
    # the failure's doing.
    planning.root.joinpath(".git", "hooks", "pre-commit").unlink()
    _, control = plan_on_a_terminal(harness, planning, "add another thing",
                                    reply=EXITS, L5_STUB_WRITE=wrote("story-901"))
    assert f"with: {command_for(harness, planning, 'story-901')}" in control


def test_a_push_that_fails_returns_1_and_offers_nothing(tmp_path: Path,
                                                        harness: Harness):
    """A repository with no remote: the commit is made and the push cannot be.
    l5-plan does not say it pushed, and names the branch the plan is on."""
    remoteless = make_planning(tmp_path / "remoteless")
    assert remoteless.git("remote").stdout.strip() == ""
    branch = remoteless.planned_branch()

    status, output = plan_on_a_terminal(harness, remoteless, "add a thing",
                                        reply=EXITS, L5_STUB_WRITE=wrote())

    assert status == 1
    assert remoteless.planned_paths() == [".harness/stories/story-900.yaml"]
    assert "push it yourself." in output
    assert f"{plan_mandate.RECORDED_BY}: pushed {branch} to" not in output, \
        output
    assert branch in output, output
    assert not harness.log.exists()
    assert command_for(harness, remoteless, "story-900") not in output

    # Control: the same repository given somewhere to push to. The push
    # succeeds, l5-plan says it pushed, the offer is made, and the command
    # appears — so the absences above are the failed push's doing.
    bare_remote(tmp_path / "remoteless", remoteless, upstream=True)
    _, control = plan_on_a_terminal(harness, remoteless, "add another thing",
                                    reply=EXITS, L5_STUB_WRITE=wrote("story-901"))
    assert (f"{plan_mandate.RECORDED_BY}: pushed "
            f"{remoteless.planned_branch('story-901')} to") in control, control
    assert command_for(harness, remoteless, "story-901") in control


#: What l5-plan says when a run the developer chose on the menu was not
#: started, matched as the words both places say it in rather than as a line.
NO_RUN_STARTED = "started no run"


def lines_saying_no_run_was_started(output: str) -> list[str]:
    """The lines of a pty's output that say no run was started.

    The pty carries a carriage return before each newline; the lines are about
    their content, so they are dropped before the output is split.
    """
    return [line for line in output.replace("\r", "").splitlines()
            if NO_RUN_STARTED in line]


def test_a_commit_that_fails_after_approve_and_run_says_no_run_was_started(
        harness: Harness, planning: Planning):
    """The run is chosen on the menu, before the commit; a commit that fails
    then starts no run and says so, where approve and exit, which asked for no
    run, says nothing about one."""
    refuse_to_commit(planning)
    before = planning.head()

    # Approve and exit into the failure: no run was asked for, so nothing is
    # said about one not being started.
    status, exited = plan_on_a_terminal(harness, planning, "add a thing",
                                        reply=EXITS, L5_STUB_WRITE=wrote())
    assert status == 1
    assert "could not commit" in exited
    assert lines_saying_no_run_was_started(exited) == [], exited

    # Approve and run into the same failure: the commit fails as it did, no run
    # is launched, and the output says none was started. This is also the
    # control for the absence above: the same observation, on the same failure,
    # reporting the line where a run was asked for.
    status, ran = plan_on_a_terminal(harness, planning, "add another thing",
                                     reply=RUNS, L5_STUB_WRITE=wrote("story-901"))
    assert status == 1
    assert planning.head() == before
    assert "could not commit" in ran
    assert not harness.log.exists()
    assert lines_saying_no_run_was_started(ran), ran

    # Control for "no run is launched": the same repository with the hook
    # removed, answered with approve and run, where the stub records the
    # launch — so its silence above is the failure's doing.
    planning.root.joinpath(".git", "hooks", "pre-commit").unlink()
    plan_on_a_terminal(harness, planning, "add a third thing", reply=RUNS,
                       L5_STUB_WRITE=wrote("story-902"))
    assert harness.launched()["argv"] == [str(harness.run_script), STORY_OPTION,
                                          "story-902"]


def test_a_push_that_fails_after_approve_and_run_names_the_command_that_starts_it(
        tmp_path: Path, harness: Harness):
    """A repository with no remote: the commit is made and the push cannot be.

    After approve and run the output says no run was started and, on that
    line, names the command that starts the run once the commit is pushed —
    the story named by its id, the way the command offering a plan later names
    it. After approve and exit it says nothing about a run.
    """
    remoteless = make_planning(tmp_path / "remoteless")
    assert remoteless.git("remote").stdout.strip() == ""

    # Approve and exit into the failure: nothing is said about a run.
    status, exited = plan_on_a_terminal(harness, remoteless, "add a thing",
                                        reply=EXITS, L5_STUB_WRITE=wrote())
    assert status == 1
    assert "push it yourself." in exited
    assert lines_saying_no_run_was_started(exited) == [], exited

    # Approve and run into the same failure, which is also the control for the
    # absence above: the commit is made, the push is not, no run is launched,
    # and the line saying so carries the command for the story by its id.
    status, ran = plan_on_a_terminal(harness, remoteless, "add another thing",
                                     reply=RUNS, L5_STUB_WRITE=wrote("story-901"))
    assert status == 1
    assert remoteless.planned_paths("story-901") == [
        ".harness/stories/story-901.yaml"]
    assert "push it yourself." in ran
    assert not harness.log.exists()
    command = command_for(harness, remoteless, "story-901")
    assert f"{STORY_OPTION} story-901" in command
    assert any(command in line
               for line in lines_saying_no_run_was_started(ran)), ran

    # Control for "no run is launched": the same repository given somewhere to
    # push to, answered with approve and run, where the push lands and the stub
    # records the launch.
    bare_remote(tmp_path / "remoteless", remoteless, upstream=True)
    plan_on_a_terminal(harness, remoteless, "add a third thing", reply=RUNS,
                       L5_STUB_WRITE=wrote("story-902"))
    assert harness.launched()["argv"] == [str(harness.run_script), STORY_OPTION,
                                          "story-902"]


def test_more_than_one_artifact_prints_a_command_for_each_and_offers_nothing(
        harness: Harness, planning: Planning):
    """A terminal is there to ask on; approve and run is still not offered.

    Approve and exit is the answer, so the commands are printed and no run is
    started; the menu above it shows no approve-and-run line.
    """
    status, output = plan_on_a_terminal(
        harness, planning, "add two things",
        L5_STUB_WRITE=writes(
            (".harness/stories/story-903.yaml", artifact("story-903")),
            (".harness/stories/story-904.yaml", artifact("story-904")),
        ),
    )

    assert status == 0
    assert not harness.log.exists()
    assert APPROVE_AND_RUN_LINE not in output
    for story_id in ("story-903", "story-904"):
        assert command_for(harness, planning, story_id) in output

    # Control: one artifact, the same terminal — and this time approve and run
    # is offered, which is why the run starts when it is chosen.
    _, control = plan_on_a_terminal(harness, planning, "add one thing",
                                    reply=RUNS, L5_STUB_WRITE=wrote("story-905"))
    assert APPROVE_AND_RUN_LINE in control
    assert harness.launched()["argv"] == [str(harness.run_script), STORY_OPTION, "story-905"]


# --------------------------------------------------------------------------
# The planner prompt still names the story id.
# --------------------------------------------------------------------------


def rendered_planner_prompt() -> str:
    """The planner prompt as l5-plan renders it, not the template as it reads.

    Rendered against this repository's own configuration and workflow, the way
    the script does, because what the planner is told is the rendering.
    """
    config = harness_config.load_config(HARNESS_ROOT)
    workflow = harness_config.load_workflow(
        HARNESS_ROOT, config.get("workflow", "story-workflow"), config)
    rules = harness_config.load_rules(HARNESS_ROOT)
    template = context_assembler.load_template(HARNESS_ROOT, "planner.md")
    context = context_assembler.schema_context(HARNESS_ROOT)
    context.update(context_assembler.workflow_context(workflow, rules))
    prose = context_assembler.resolved_partial(
        HARNESS_ROOT, context_assembler.PROSE_LAYER, context)
    if prose is not None:
        context["prose_layer"] = prose
    return context_assembler.render(template, context)


def test_the_rendered_planner_prompt_still_names_the_story_id():
    assert re.search(r"(?i)tell the developer the story id",
                     rendered_planner_prompt())
