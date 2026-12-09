"""story-262 validation: a plan is approved from one short screen and one numbered menu.

When a planning session ends, the developer used to answer two questions with
opposite defaults to say one thing: whether they approved the plan, and then
whether to run it now. Since story-262 they are shown one short screen — each
plan's name and title, how many gaps it leaves, and a warning only where
approving would discard a mandate block nobody committed — and one numbered
menu: read the full plan, approve and exit, approve and run, reject. Reading
opens the whole plan in the developer's pager and then shows the screen and
the menu again, so reading approves nothing. Running a story whose plan is
still waiting shows the same screen and the same menu, less approve and exit.

What is validated here is what the modules adapted to the menu do not already
hold: which choices each place offers and that a number names the same choice
at every one of them; that the screen a waiting plan is shown at run time is
the screen planning showed; that reading approves, commits, pushes and runs
nothing, and that only approve and run starts a run; how a session that wrote
several plans is read, asked again and approved; that the full view opens in a
pager only where both standard streams are terminals and is printed whole
otherwise, and that the menu comes back once the pager exits; that both
approving choices carry out the same acts and only approve and run starts the
run; and that an interrupt at the menu changes nothing. What the adapted
modules hold is left to them, and is named where it is borrowed below.

How it is driven. Every case that runs a script runs the real `scripts/l5-plan`
or `scripts/l5-run` as a subprocess against a throwaway target with a bare
remote, built by `tests/test_plan_commit.py`, with the stub `claude` writing
the plans. Where a case must observe whether a run started, `l5-plan` is the
shipped script in `tests/test_plan_run_offer.py`'s mirrored harness root, whose
`l5-run` is a stub recording what it was started with; a brief-driven session
uses `tests/test_workflow_proposal.py`'s planning harness with that same stub
written in place of its `l5-run`, against `tests/test_a_planned_story_is_published_onto_its_item.py`'s
publishing target. The terminal is `tests/conftest.py`'s pty, which writes the
end of input after the replies, or a pty for all three streams where the pager
is the subject. The pager is a script this module writes, named by MANPAGER and
PAGER, which keeps what it was handed and says when it has exited. The screen,
the full view and the approval loop are also driven in process, with a stream
that claims to be a terminal and a page function that keeps what it is handed.
Every reply that names a choice is composed from the menu's declaration; the
answers that name none are this module's own words.

Every absence asserted here sits beside the same observation reporting a
presence:

  * "nothing was committed, pushed or run" after reading, after the end of
    input and after the approve-and-run number with several plans sits beside
    the same answers ending in approve and run for one plan, where the same
    readings find the plan pushed and the run started;
  * "the plan's text is printed nowhere" for answers that never read it sits
    beside the answers that read it, where the same search finds it whole;
  * "the pager was not run" and "the text was printed" where a stream is not a
    terminal sit beside both streams being terminals, where the pager kept the
    full view and the text is not in what was printed;
  * "no run started, and the worktree and its local branch are gone" after
    approve and exit sits beside approve and run on the same kind of target,
    where the run started in that worktree on that branch;
  * "an interrupt at the menu changed nothing" sits beside the same session
    answered with approve and run, where the same readings find the plan
    stamped, pushed and run.

No model is invoked anywhere here, nothing here runs the suite, and nothing
here resolves this repository's history.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import brief_key as brief_key_field
import item_update
import launching
import plan_approval
import plan_mandate
import plan_run_offer
import story_coordinator
import worktrees

import conftest

# A module that exists on macOS and Linux only, bound where it exists so this
# module loads on Windows too; a test using it there fails naming it.
pty = conftest.module_where_it_exists("pty")

from test_a_planned_story_is_published_onto_its_item import (  # noqa: E402
    a_publishing_target,
    committed_artifact,
    one_publish,
    status_moves_asked,
    the_document_question,
)
from test_a_run_says_which_story_it_is import (
    TITLE,
    UNPARSEABLE,
    decline_plan,
    subject_line,
    titled,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    AT_RUN_TIME,
    REJECTS,
    RUN_QUESTION,
    a_target,
    leave_unapproved,
    run,
    screened,
)
from test_plan_commit import (
    AT_THE_FIRST_ANSWER,
    committed_paths,
    conferring_paths,
    drain,
    interrupt_at_the_question,
    kept_worktree,
    kept_worktree_in,
    planning,  # noqa: F401 - the fixture, used by name
    remote_refs,
    run_interrupted,
    start_on_a_pty,
    wait_for_the_planning_session_to_write,
    wait_for_the_pty_to_say,
    writes,
)
from test_plan_from_a_brief import KEY
from test_plan_run_offer import (
    RUN_STUB,
    STORY_OPTION,
    Harness,
    command_for,
    harness,  # noqa: F401 - the fixture, used by name
    plan_command,
    plan_on_a_terminal,
)
from test_story_mandate import PLANNED_ID, PLANNED_REL
from test_the_approval_shows_the_gaps_a_plan_leaves import (
    DESCRIPTION,
    KeepingWhatWasPrinted,
)
from test_workflow_proposal import (
    ADDING,
    CONFIRMS,
    planned,
    planning_harness,  # noqa: F401 - the fixture, used by name
    relative_artifact,
)
from test_workflow_proposal import PLANNED_ID as BRIEF_PLANNED_ID
from test_workflow_proposal import plan_on_a_terminal as plan_a_brief_on_a_terminal

HARNESS_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = HARNESS_ROOT / "orchestration"

#: The process planning's lines are prefixed with, read off the module that
#: names it.
AT_PLANNING = plan_mandate.RECORDED_BY

#: The prompt beneath each menu planning offers, composed by the approval, so
#: "asked" is a search for exactly what is printed.
ONE_PLAN = plan_approval.question(AT_PLANNING, plan_approval.PLANNING_MENU)
SEVERAL_PLANS = plan_approval.question(
    AT_PLANNING, plan_approval.PLANNING_MENU_FOR_SEVERAL)

#: Each answer a reply names a choice by, composed from the menu's declaration.
READS = conftest.READS
RUNS = conftest.APPROVES_AND_RUNS
EXITS = conftest.APPROVES
END_OF_INPUT = conftest.END_OF_INPUT

#: A second plan a session writes beside the first.
SECOND_ID = "story-901"
SECOND_REL = f".harness/stories/{SECOND_ID}.yaml"
SECOND_TITLE = "Zarquon the second planned story"

ONE = ((PLANNED_REL, titled(TITLE)),)
SEVERAL = ((PLANNED_REL, titled(TITLE)),
           (SECOND_REL, titled(SECOND_TITLE, SECOND_ID)))

#: What the stub `l5-run` prints when it is started, as RUN_STUB writes it, so
#: where the run started in a session's output can be found.
RUN_STUB_SAYS = "stub run"
assert RUN_STUB_SAYS in RUN_STUB


# --------------------------------------------------------------------------
# Reading what a session printed and what it left
# --------------------------------------------------------------------------


#: A menu line as the short screen prints it: the process, then a choice's
#: number and its words.
MENU_LINE = re.compile(r"^[\w-]+:\s+(?P<number>\d+)\s+(?P<words>\S.*?)\s*$")


def menu_offered(printed: str, prompt: str) -> list[tuple[str, str]]:
    """The choices shown above the first asking of `prompt`, as the number and
    the words each menu line printed, in the order they were printed."""
    above = printed[:printed.index(prompt)].splitlines()
    offered = []
    for line in reversed(above):
        match = MENU_LINE.match(line)
        if match is None:
            break
        offered.append((match["number"], match["words"]))
    return offered[::-1]


def declared(*choices: plan_approval.Choice) -> list[tuple[str, str]]:
    """The choices as the menu declares them: each one's number and words."""
    return [(choice.number, choice.words) for choice in choices]


def screen_of(printed: str, prompt: str, process: str,
              plan: plan_approval.Plan) -> list[str]:
    """The short screen above the first asking of `prompt`: the line naming
    `plan` and every line after it down to the menu, each less the name of
    the process that printed it."""
    above = printed[:printed.index(prompt)].splitlines()
    start = above.index(f"{process}: {plan.name}: {plan.title}")
    end = len(above) - len(menu_offered(printed, prompt))
    return [line.removeprefix(f"{process}:") for line in above[start:end]]


def after_first_asking(printed: str, prompt: str) -> str:
    """What was printed between the first asking of `prompt` and the second."""
    first = printed.index(prompt) + len(prompt)
    return printed[first:printed.index(prompt, first)]


def plan_answering(harness: Harness, planning, reply: str,
                   *written: tuple[str, str]) -> subprocess.CompletedProcess:
    """The shipped `l5-plan` beside the stub `l5-run`, the session writing
    `written`, stdin a terminal holding `reply` and the end of input after it.

    Stdout and stderr are captured, so stdout is not a terminal and reading
    the full plan prints it whole into stdout.
    """
    return conftest.run_at_a_terminal(
        plan_command(harness, "add a thing"), reply=reply,
        cwd=planning.root,
        env=harness.env(planning, L5_STUB_WRITE=writes(*written)),
        capture_output=True, text=True)


def pushed_plan(planning, story_id: str = PLANNED_ID,
                relative: str = PLANNED_REL) -> str | None:
    """The plan as the remote's story branch holds it, or None where that
    branch holds nothing past the base planning claimed it at."""
    branch = planning.planned_branch(story_id)
    tip = remote_refs(planning.remote).get(f"refs/heads/{branch}")
    if tip in (None, planning.head()):
        return None
    return planning.planned_file(relative, story_id)


def has_local_branch(planning, story_id: str) -> bool:
    branch = planning.planned_branch(story_id)
    return planning.git("rev-parse", "--verify", "--quiet",
                        f"refs/heads/{branch}").returncode == 0


# --------------------------------------------------------------------------
# What each place offers, and the screen both places show
# --------------------------------------------------------------------------


def test_each_place_offers_its_own_choices_and_a_number_names_one_choice_everywhere(
        tmp_path: Path):
    """One plan at planning is offered every choice; several plans at planning
    are offered no approve and run; a waiting plan at run time is offered no
    approve and exit. Each line shows the number and the words the menu
    declares for its choice, so a choice left out takes its number with it
    and no other choice is renumbered into its place: the same number names
    the same choice wherever the menu is shown."""
    unapproved = leave_unapproved(tmp_path / "one", screened)
    at_run_time = run(unapproved, REJECTS)
    several = a_target(tmp_path / "several")
    planned_several = decline_plan(several, L5_STUB_WRITE=writes(*SEVERAL))
    assert planned_several.returncode == 1, planned_several.stdout + planned_several.stderr

    READ = plan_approval.READ
    EXIT = plan_approval.APPROVE_AND_EXIT
    RUN = plan_approval.APPROVE_AND_RUN
    REJECT = plan_approval.REJECT
    assert menu_offered(unapproved.planned.stdout, ONE_PLAN) \
        == declared(READ, EXIT, RUN, REJECT), unapproved.planned.stdout
    assert menu_offered(planned_several.stdout, SEVERAL_PLANS) \
        == declared(READ, EXIT, REJECT), planned_several.stdout
    assert menu_offered(at_run_time.stdout, RUN_QUESTION) \
        == declared(READ, RUN, REJECT), at_run_time.stdout


def test_a_waiting_plan_is_shown_at_run_time_the_screen_planning_showed(
        tmp_path: Path):
    """The plan's own screen, from the line naming it down to the menu, is the
    same at both places once each line's process name is set aside: the name
    and title, and the count of the gaps it leaves."""
    unapproved = leave_unapproved(tmp_path, screened)
    at_run_time = run(unapproved, REJECTS)
    (plan,) = plan_approval.read_plans([unapproved.path])

    at_planning = screen_of(unapproved.planned.stdout, ONE_PLAN, AT_PLANNING, plan)
    later = screen_of(at_run_time.stdout, RUN_QUESTION, AT_RUN_TIME, plan)

    assert at_planning, unapproved.planned.stdout
    assert at_planning == later, (at_planning, later)


# --------------------------------------------------------------------------
# Only an approving number approves, and only approve and run starts a run
# --------------------------------------------------------------------------


#: Answers that choose nothing, given before the one that settles the menu.
LEADS = {
    "reading the full plan": READS,
    "an empty answer, whitespace and a word": "\n" + " \t \n" + "later\n",
}

#: The answer that settles the menu after them, and whether it approves and
#: starts the run.
SETTLES = {
    "the end of input": (END_OF_INPUT, False),
    "approve and run": (RUNS, True),
}


@pytest.mark.parametrize("settles", sorted(SETTLES))
@pytest.mark.parametrize("lead", sorted(LEADS))
def test_only_approve_and_run_after_reading_or_asking_again_starts_the_run(
        harness: Harness, planning, lead: str, settles: str):
    """Each lead is read and asks again; reading prints the plan whole and
    then the screen and the menu again. The end of input after either rejects
    with nothing stamped, committed, pushed or run; approve and run after
    either stamps, pushes and starts the run."""
    answer, runs = SETTLES[settles]
    reply = LEADS[lead] + answer
    result = plan_answering(harness, planning, reply, *ONE)

    printed = result.stdout
    assert printed.count(ONE_PLAN) == LEADS[lead].count("\n") + 1, \
        printed + result.stderr
    whole = titled(TITLE).rstrip("\n")
    if lead == "reading the full plan":
        read = after_first_asking(printed, ONE_PLAN)
        assert whole in read, read
        assert subject_line(PLANNED_ID, TITLE) in read[read.index(whole) + len(whole):]
    else:
        assert whole not in printed

    if runs:
        assert result.returncode == 0, printed + result.stderr
        assert plan_mandate.carries_a_mandate(pushed_plan(planning))
        assert harness.launched()["argv"] == [
            str(harness.run_script), STORY_OPTION, PLANNED_ID]
    else:
        assert result.returncode == 1, printed + result.stderr
        assert pushed_plan(planning) is None
        assert not has_local_branch(planning, PLANNED_ID)
        assert (kept_worktree(result) / PLANNED_REL).read_text(encoding="utf-8") \
            == titled(TITLE)
        assert not harness.log.exists()


# --------------------------------------------------------------------------
# A session that wrote several plans
# --------------------------------------------------------------------------


#: Each case: the plans the session writes, the reply, and the prompt it is
#: asked beneath.
SESSIONS = {
    "several plans, then the end of input":
        (SEVERAL, READS + RUNS + END_OF_INPUT, SEVERAL_PLANS),
    "several plans, then approve and exit":
        (SEVERAL, READS + RUNS + EXITS, SEVERAL_PLANS),
    "one plan, the same answers as several then the end of input":
        (ONE, READS + RUNS + END_OF_INPUT, ONE_PLAN),
}


@pytest.mark.parametrize("session", sorted(SESSIONS))
def test_several_plans_are_read_together_and_the_approve_and_run_number_asks_again(
        harness: Harness, planning, session: str):
    """Reading shows every plan whole. The approve-and-run number is not on
    the several-plans menu, so it asks again: the end of input after it
    rejects with nothing pushed or run, and approve and exit after it approves
    every plan in one commit and prints the command that runs each. The
    control is one plan given the same answers, where that number is on
    offer, approves and starts the run."""
    written, reply, prompt = SESSIONS[session]
    result = plan_answering(harness, planning, reply, *written)
    printed = result.stdout

    read = after_first_asking(printed, prompt)
    for _, text in written:
        assert text.rstrip("\n") in read, read

    if len(written) == 1:
        assert printed.count(prompt) == 2, printed + result.stderr
        assert plan_mandate.carries_a_mandate(pushed_plan(planning))
        assert harness.launched()["argv"] == [
            str(harness.run_script), STORY_OPTION, PLANNED_ID]
        return

    assert printed.count(prompt) == 3, printed + result.stderr
    assert not harness.log.exists()
    if reply.endswith(END_OF_INPUT):
        assert result.returncode == 1, printed + result.stderr
        assert pushed_plan(planning) is None
    else:
        assert result.returncode == 0, printed + result.stderr
        assert planning.planned_paths(PLANNED_ID) == sorted(
            relative for relative, _ in written)
        for story_id, relative in ((PLANNED_ID, PLANNED_REL), (SECOND_ID, SECOND_REL)):
            assert plan_mandate.carries_a_mandate(
                planning.planned_file(relative, PLANNED_ID))
            assert command_for(harness, planning, story_id) in printed


# --------------------------------------------------------------------------
# The full view: in a pager at a terminal, printed whole anywhere else
# --------------------------------------------------------------------------


#: What the recording pager says once it has kept what it was handed, so
#: where it exited can be found in what the terminal received.
PAGER_CLOSED = "xyzzy: the recording pager has exited"

#: A pager that keeps everything it is handed in the file `L5_PAGED` names
#: and then says it has exited.
RECORDING_PAGER = """\
#!/bin/sh
cat > "$L5_PAGED"
printf '%s\\n' "$L5_PAGER_CLOSED"
"""


def a_recording_pager(directory: Path) -> tuple[dict, Path]:
    """The environment naming the recording pager as the developer's pager,
    and the file it keeps what it is handed in.

    Named by MANPAGER as well as PAGER, because the standard library's pager
    prefers MANPAGER, and a developer's own would otherwise be the one run."""
    pager = directory / "recording-pager"
    pager.write_text(RECORDING_PAGER, encoding="utf-8")
    pager.chmod(0o755)
    record = directory / "paged.txt"
    # The standard library's pager hands MANPAGER to a shell, so the path is
    # quoted as one word for the POSIX shell that reads it.
    named = launching.shell_path(pager)
    return {"MANPAGER": named, "PAGER": named, "L5_PAGED": str(record),
            "L5_PAGER_CLOSED": PAGER_CLOSED}, record


#: A program that reads one artifact as the approval reads it and opens its
#: full view as reading the full plan does.
SHOWS_THE_FULL_PLAN = """\
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import plan_approval

plan_approval.read_full_plan(
    sys.argv[2], plan_approval.read_plans([Path(sys.argv[3])]))
"""

#: Which of stdin and stdout is a terminal, in each arrangement.
ARRANGEMENTS = {
    "both terminals": (True, True),
    "stdout not a terminal": (True, False),
    "stdin not a terminal": (False, True),
}


def show_the_full_plan(directory: Path, path: Path, stdin_terminal: bool,
                       stdout_terminal: bool) -> tuple[str, Path]:
    """Run the program above over `path` with the recording pager named, and
    return what it printed, carriage returns dropped, and the pager's file."""
    environment, record = a_recording_pager(directory)
    env = dict(os.environ, **environment)
    command = [sys.executable, "-c", SHOWS_THE_FULL_PLAN, str(ORCHESTRATION),
               AT_PLANNING, str(path)]
    master, slave = pty.openpty()
    if not stdout_terminal:
        try:
            result = subprocess.run(command, cwd=directory, env=env, stdin=slave,
                                    capture_output=True, text=True)
        finally:
            os.close(slave)
            os.close(master)
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout, record
    process = subprocess.Popen(
        command, cwd=directory, env=env,
        stdin=slave if stdin_terminal else subprocess.DEVNULL,
        stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    status, printed = drain(process, master)
    assert status == 0, printed
    return printed.replace("\r", ""), record


def test_the_full_view_goes_whole_to_the_standard_librarys_pager_after_the_line_naming_its_file(
        tmp_path: Path, monkeypatch, capsys):
    """What the full view does on every system, Windows included: the line
    naming the plan's file is printed, and then the view is handed whole to
    the standard library's pager, which is what decides by the terminals
    whether to page it or print it. The cases below observe that decision on
    a pty, which Windows cannot hand a child; this observes the harness's own
    part of it, with the pager replaced by one that keeps what it is handed
    and says when it was called."""
    import pydoc

    path = tmp_path / f"{PLANNED_ID}.yaml"
    path.write_text(titled(TITLE), encoding="utf-8")
    plans = plan_approval.read_plans([path])
    handed: list[tuple[str, str]] = []
    monkeypatch.setattr(pydoc, "pager", lambda text, *rest: handed.append(
        (capsys.readouterr().out, text)))

    plan_approval.read_full_plan(AT_PLANNING, plans)

    [(printed_before, text)] = handed
    assert text == plan_approval.full_view(plans)
    assert f"{AT_PLANNING}: " in printed_before and str(path) in printed_before
    # The plan's text was not printed ahead of the pager; the control is the
    # view the pager was handed, which carries it.
    assert DESCRIPTION not in printed_before
    assert DESCRIPTION in text
    # The view handed to the pager says where the plan is, as the pager case
    # below asserts of the view its pager kept.
    assert str(path) in text


@conftest.skipped_on_windows(
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_the_full_view_goes_whole_to_the_standard_librarys_pager_after_the_line_naming_its_file")
@pytest.mark.parametrize("arrangement", sorted(ARRANGEMENTS))
def test_the_full_view_opens_in_the_pager_only_where_both_streams_are_terminals(
        tmp_path: Path, arrangement: str):
    """Both terminals: the pager is handed the full view whole and the plan's
    text is not printed. Either one not a terminal: the pager is not run and
    the full view is printed whole. In every arrangement the line naming the
    plan's file is printed first."""
    stdin_terminal, stdout_terminal = ARRANGEMENTS[arrangement]
    path = tmp_path / f"{PLANNED_ID}.yaml"
    path.write_text(titled(TITLE), encoding="utf-8")
    view = plan_approval.full_view(plan_approval.read_plans([path]))
    assert titled(TITLE).rstrip("\n") in view and DESCRIPTION in view

    printed, record = show_the_full_plan(tmp_path, path, stdin_terminal,
                                         stdout_terminal)

    named = printed.index(str(path))
    assert printed[:named].rpartition("\n")[2].startswith(f"{AT_PLANNING}:"), printed
    if stdin_terminal and stdout_terminal:
        assert record.read_text(encoding="utf-8") == view
        assert named < printed.index(PAGER_CLOSED)
        assert DESCRIPTION not in printed
    else:
        assert not record.exists()
        assert PAGER_CLOSED not in printed
        assert named < printed.index(view), printed


# The standard library pages only where stdout is a terminal too, which no
# test can hand a child on Windows. What the session does there is checked in
# its parts: the line naming the file and then the view handed whole to the
# pager, the short screen and the menu shown again after reading, and a
# session at the stand-in terminal rejected with its plan left unstamped.
@conftest.skipped_on_windows(
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_the_full_view_goes_whole_to_the_standard_librarys_pager_after_the_line_naming_its_file",
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_after_reading_the_short_screen_is_shown_again_whole_its_warning_included",
    "tests/test_every_planning_outcome_that_leaves_a_plan_names_the_run_that_offers_it.py"
    "::test_the_rejection_names_the_run_for_the_id_the_plan_carries")
def test_at_a_terminal_reading_pages_the_plan_and_the_menu_comes_back_when_the_pager_exits(
        harness: Harness, planning, tmp_path: Path):
    """The real session on a terminal for all three streams, answered read and
    then reject: the line naming the plan's file, then the pager, then the
    short screen and the menu again once it has exited. The pager kept the
    plan whole; the terminal never printed it; and nothing was stamped."""
    environment, record = a_recording_pager(tmp_path)

    status, output = plan_on_a_terminal(
        harness, planning, "add a thing", reply=(READS + REJECTS).encode(),
        L5_STUB_WRITE=writes(*ONE), **environment)

    output = output.replace("\r", "")
    assert status == 1, output
    asked = [match.start() for match in re.finditer(re.escape(ONE_PLAN), output)]
    assert len(asked) == 2, output
    closed = output.index(PAGER_CLOSED)
    assert asked[0] < closed < asked[1], output
    path = kept_worktree_in(output) / PLANNED_REL
    assert asked[0] < output.index(str(path), asked[0]) < closed, output
    assert subject_line(PLANNED_ID, TITLE) in output[closed:asked[1]], output

    paged = record.read_text(encoding="utf-8")
    assert titled(TITLE).rstrip("\n") in paged
    assert str(path) in paged
    assert DESCRIPTION in paged
    assert DESCRIPTION not in output
    assert path.read_text(encoding="utf-8") == titled(TITLE)


def test_after_reading_the_short_screen_is_shown_again_whole_its_warning_included(
        capsys):
    """A plan carrying a mandate block nothing committed: the screen printed
    after reading ends with the whole screen printed before it, the warning
    that approving discards the block among it."""
    text = titled(TITLE) + conftest.MANDATE_BLOCK
    plans = [plan_approval.plan_of(Path(PLANNED_REL), text,
                                   story_coordinator.read_story(text).parsed)]
    paged: list[str] = []
    stream = KeepingWhatWasPrinted(capsys, READS, REJECTS)

    chosen = plan_approval.approve(AT_PLANNING, plans, stream=stream,
                                   page=paged.append)

    assert chosen == plan_approval.REJECT
    before, after = stream.printed
    assert f"carries a {plan_mandate.MANDATE_KEY} block" in before, before
    assert after.endswith(before), (before, after)
    assert len(paged) == 1 and text.rstrip("\n") in paged[0]


def test_the_full_view_shows_the_plan_as_it_was_read_when_the_session_ended(
        capsys, tmp_path: Path):
    """The artifact is rewritten after it was read and before the developer
    reads it in full: what the pager is handed is the text that was read, so
    the plan read in full is the plan the screen named. The control is a
    reading made after the rewrite, whose full view holds the rewrite."""
    path = tmp_path / f"{PLANNED_ID}.yaml"
    path.write_text(titled(TITLE), encoding="utf-8")
    plans = plan_approval.read_plans([path])
    path.write_text(titled(SECOND_TITLE), encoding="utf-8")
    paged: list[str] = []

    plan_approval.approve(AT_PLANNING, plans, page=paged.append,
                          stream=KeepingWhatWasPrinted(capsys, READS, REJECTS))

    assert len(paged) == 1
    assert titled(TITLE).rstrip("\n") in paged[0]
    assert SECOND_TITLE not in paged[0]
    assert SECOND_TITLE in plan_approval.full_view(plan_approval.read_plans([path]))


def test_the_short_screen_says_what_could_not_be_read_in_place_of_a_count(capsys):
    """An artifact that cannot be read as a story and one whose gaps cannot be
    read each get a line that states no number, and the two lines say
    different things; the control is an artifact leaving no gap, whose line
    beneath its name states the count of none."""
    unreadable_gaps = (titled(TITLE, SECOND_ID)
                       + f"\n{story_coordinator.GAPS_LEFT}: one gap written as text\n")
    no_gap_id = "story-902"
    artifacts = (
        (Path(PLANNED_REL), UNPARSEABLE),
        (Path(SECOND_REL), unreadable_gaps),
        (Path(f".harness/stories/{no_gap_id}.yaml"), titled(TITLE, no_gap_id)),
    )
    readings = [story_coordinator.read_story(text).parsed for _, text in artifacts]
    assert not isinstance(readings[0], dict)
    assert not isinstance(readings[1][story_coordinator.GAPS_LEFT], list)
    plans = [plan_approval.plan_of(path, text, parsed)
             for (path, text), parsed in zip(artifacts, readings)]

    plan_approval.show(AT_PLANNING, plans)
    lines = capsys.readouterr().out.splitlines()

    beneath = []
    for plan in plans:
        named = lines.index(subject_line(plan.story_id, plan.title))
        beneath.append(lines[named + 1].removeprefix(f"{AT_PLANNING}:"))
    cannot_be_read, gaps_cannot_be_read, none = beneath
    assert not re.findall(r"\d", cannot_be_read), cannot_be_read
    assert not re.findall(r"\d", gaps_cannot_be_read), gaps_cannot_be_read
    assert cannot_be_read != gaps_cannot_be_read
    assert re.findall(r"\d+", none) == ["0"], none


# --------------------------------------------------------------------------
# Both approving choices carry out the same acts
# --------------------------------------------------------------------------


#: Approve and run is observed starting the run on the developer's terminal,
#: which on Windows no test can hand a child. There it is checked in its
#: parts: the publish both choices make, by a brief's plan published onto its
#: item at planning; the run started for the committed story
#: in the planning worktree, and stamped and pushed first, at the stand-in
#: terminal; the run's start after the publish, for the committed story in the
#: planning worktree with its local branch kept, by this same session run on
#: every system; and every stream l5-plan was given handed to the run, read
#: from the launch's call.
RUN_ON_THE_TERMINAL = conftest.skipped_on_windows(
    "tests/test_an_approved_plan_is_published_onto_the_item_it_names.py"
    "::test_at_planning_an_artifact_carrying_its_own_key_is_published_onto_it",
    "tests/test_plan_run_offer.py"
    "::test_approve_and_run_starts_the_run_for_the_story_that_was_just_committed",
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_an_interrupt_read_at_the_menu_exits_interrupted_and_changes_nothing",
    "tests/test_plan_run_offer.py::test_the_launch_passes_no_capture_or_redirect_argument",
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_approve_and_run_starts_the_committed_story_in_its_worktree_after_the_publish")


@pytest.mark.parametrize("choice", [
    pytest.param(choice, id=choice.words,
                 marks=[RUN_ON_THE_TERMINAL]
                 if choice == plan_approval.APPROVE_AND_RUN else [])
    for choice in plan_approval.APPROVING])
def test_both_approving_choices_carry_out_the_same_acts_and_only_one_starts_the_run(
        tmp_path: Path, planning_harness: Path, choice: plan_approval.Choice):
    """A brief-driven session, asked once: the plan is stamped, carries the
    brief's key, has its conferring record committed beneath it, is pushed and
    is published onto the brief's item. Approve and run then starts the run in
    the planning worktree on the developer's terminal, after the publish;
    approve and exit starts none and removes the worktree and its local
    branch."""
    session = a_publishing_target(tmp_path, "publishes")
    planning = session.planning
    run_script = plan_run_offer.run_script(planning_harness)
    run_script.write_text(RUN_STUB, encoding="utf-8")
    run_script.chmod(0o755)
    launched = tmp_path / "launched.json"

    status, output = plan_a_brief_on_a_terminal(
        planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + (conftest.menu_answer(choice) + END_OF_INPUT).encode(),
        L5_STUB_WRITE=writes((relative_artifact(), planned(ADDING["name"]))),
        L5_RUN_STUB_LOG=str(launched))

    output = output.replace("\r", "")
    assert status == 0, output
    assert output.count(ONE_PLAN) == 1, output
    committed = committed_artifact(planning, BRIEF_PLANNED_ID)
    assert plan_mandate.carries_a_mandate(committed)
    assert f"{brief_key_field.FIELD}: {KEY}\n" in committed
    tip = f"refs/heads/{planning.planned_branch(BRIEF_PLANNED_ID)}"
    assert committed_paths(planning.remote, tip) == [relative_artifact()]
    assert committed_paths(planning.remote, f"{tip}~1") \
        == conferring_paths(planning, BRIEF_PLANNED_ID)
    assert the_document_question(one_publish(session.questions)["document"]) == {
        "key": KEY,
        "story_id": BRIEF_PLANNED_ID,
        "document": item_update.projection(BRIEF_PLANNED_ID, committed),
    }
    # Since story-307 the move to planned is a question of its own.
    assert status_moves_asked(session.questions, BRIEF_PLANNED_ID) == [
        {"key": KEY, "story_id": BRIEF_PLANNED_ID, "status": item_update.PLANNED}]
    published = output.index(f" onto {KEY}")

    worktree = worktrees.find(planning.root, planning.planned_branch(BRIEF_PLANNED_ID))
    if choice == plan_approval.APPROVE_AND_RUN:
        started = json.loads(launched.read_text(encoding="utf-8"))
        assert started["argv"] == [str(run_script), STORY_OPTION, BRIEF_PLANNED_ID]
        assert worktree is not None
        assert started["cwd"] == str(worktree.resolve())
        assert started["tty"] == [True, True, True]
        assert has_local_branch(planning, BRIEF_PLANNED_ID)
        assert published < output.index(RUN_STUB_SAYS), output
    else:
        assert not launched.exists()
        assert RUN_STUB_SAYS not in output
        assert worktree is None
        assert not has_local_branch(planning, BRIEF_PLANNED_ID)


def test_approve_and_run_starts_the_committed_story_in_its_worktree_after_the_publish(
        tmp_path: Path, planning_harness: Path):
    """The approve-and-run session above, run on every system, Windows
    included, where l5-plan is started at the stand-in terminal rather than on
    a pty: the plan is published onto the brief's item, and then the run is
    launched for the committed story, in the planning worktree, with its local
    branch kept. Everything that session asserts of the run but the streams it
    was handed, which only a pty can show."""
    session = a_publishing_target(tmp_path, "publishes")
    planning = session.planning
    run_script = plan_run_offer.run_script(planning_harness)
    run_script.write_text(RUN_STUB, encoding="utf-8")
    run_script.chmod(0o755)
    launched = tmp_path / "launched.json"

    status, output = plan_a_brief_on_a_terminal(
        planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + (conftest.menu_answer(plan_approval.APPROVE_AND_RUN)
                          + END_OF_INPUT).encode(),
        L5_STUB_WRITE=writes((relative_artifact(), planned(ADDING["name"]))),
        L5_RUN_STUB_LOG=str(launched))

    output = output.replace("\r", "")
    assert status == 0, output
    committed = committed_artifact(planning, BRIEF_PLANNED_ID)
    assert the_document_question(one_publish(session.questions)["document"]) == {
        "key": KEY,
        "story_id": BRIEF_PLANNED_ID,
        "document": item_update.projection(BRIEF_PLANNED_ID, committed),
    }
    assert status_moves_asked(session.questions, BRIEF_PLANNED_ID) == [
        {"key": KEY, "story_id": BRIEF_PLANNED_ID, "status": item_update.PLANNED}]
    published = output.index(f" onto {KEY}")

    started = json.loads(launched.read_text(encoding="utf-8"))
    assert started["argv"] == [str(run_script), STORY_OPTION, BRIEF_PLANNED_ID]
    worktree = worktrees.find(planning.root, planning.planned_branch(BRIEF_PLANNED_ID))
    assert worktree is not None
    assert started["cwd"] == str(worktree.resolve())
    assert has_local_branch(planning, BRIEF_PLANNED_ID)
    assert published < output.index(RUN_STUB_SAYS), output


# --------------------------------------------------------------------------
# An interrupt at the menu
# --------------------------------------------------------------------------


@pytest.mark.parametrize("answered", [False, True],
                         ids=["interrupted at the menu", "approve and run"])
def test_an_interrupt_read_at_the_menu_exits_interrupted_and_changes_nothing(
        harness: Harness, planning, tmp_path: Path, answered: bool):
    """The counterpart on every system of the pty case below, which Windows
    cannot drive: the interrupt is raised from the read of the menu's answer,
    as Python raises the one a developer presses there. It exits with the
    interrupted status and leaves the plan unstamped, nothing committed or
    pushed and no run started. The control is the same session with approve
    and run in the terminal and no interrupt."""
    env = harness.env(planning, L5_STUB_WRITE=writes(*ONE))
    if answered:
        result = conftest.run_at_a_terminal(
            plan_command(harness, "add a thing"), reply=RUNS,
            cwd=planning.root, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert plan_mandate.carries_a_mandate(pushed_plan(planning))
        assert harness.log.exists()
        return
    result = run_interrupted(
        plan_command(harness, "add a thing"), AT_THE_FIRST_ANSWER,
        directory=tmp_path, cwd=planning.root, env=env,
        capture_output=True, text=True)
    said = result.stdout + result.stderr
    assert result.returncode == plan_approval.INTERRUPTED_EXIT_CODE, said
    assert ONE_PLAN in said, said
    written = wait_for_the_planning_session_to_write(planning, PLANNED_REL)
    assert written.read_text(encoding="utf-8") == titled(TITLE)
    assert pushed_plan(planning) is None
    assert not has_local_branch(planning, PLANNED_ID)
    assert not harness.log.exists()


@conftest.skipped_on_windows(
    "tests/test_a_plan_is_approved_from_one_menu.py"
    "::test_an_interrupt_read_at_the_menu_exits_interrupted_and_changes_nothing")
@pytest.mark.parametrize("answered", [False, True],
                         ids=["interrupted at the menu", "approve and run"])
def test_an_interrupt_at_the_menu_exits_interrupted_and_changes_nothing(
        harness: Harness, planning, answered: bool):
    """Nothing is in the terminal before the signal, so the session waits at
    the menu, and the prompt being printed is the session saying it is there;
    the interrupt exits with the interrupted status and leaves the plan
    unstamped, nothing committed or pushed and no run started. The control is
    the same session with approve and run already in the terminal.

    The interrupt is sent through `interrupt_at_the_question`, whose empty
    answer behind the signal is what lets a signal landing just before the
    session starts reading be acted on. That answer asks again and chooses
    nothing."""
    process, master = start_on_a_pty(
        plan_command(harness, "add a thing"), cwd=planning.root,
        env=harness.env(planning, L5_STUB_WRITE=writes(*ONE)),
        reply=(RUNS + END_OF_INPUT) if answered else "")
    heard = ""
    if not answered:
        heard = wait_for_the_pty_to_say(master, ONE_PLAN)
        interrupt_at_the_question(process, master)
    status, output = drain(process, master)

    if answered:
        assert status == 0, output
        assert plan_mandate.carries_a_mandate(pushed_plan(planning))
        assert harness.log.exists()
        return
    assert status == plan_approval.INTERRUPTED_EXIT_CODE, heard + output
    written = wait_for_the_planning_session_to_write(planning, PLANNED_REL)
    assert written.read_text(encoding="utf-8") == titled(TITLE)
    assert pushed_plan(planning) is None
    assert not has_local_branch(planning, PLANNED_ID)
    assert not harness.log.exists()
