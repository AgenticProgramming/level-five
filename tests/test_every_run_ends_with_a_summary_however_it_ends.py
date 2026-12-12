"""story-318 (#697) validation: however a run that started ends, the last
thing l5-run prints is a summary, and an interrupt prints it too.

A run ends completed; escalated, stopped on a cost ceiling or stopped because
it could not write; paused for capacity or for a login; or interrupted with
Ctrl-C. Before this story an interrupt ended in a traceback and nothing said
how any run had gone. Now, whichever of those it is, l5-run's last words are a
summary: a row per step this invocation ran with its pass, time, cost and
result, and a total; the outcome and the elapsed time; the branch and whether
it was pushed; how many briefs the run filed; what the whole run has cost
where earlier invocations spent too; and the next thing to do, which for a run
that did not complete is why, and the command that continues it. This module
holds that, and:

  * **an interrupt** prints the summary and no traceback, and the process ends
    with the status an interrupted Python process has always ended with — the
    status an uncaught KeyboardInterrupt gives, observed from a real process
    on whichever system the suite runs on — while every other ending's status
    is what the run returned;
  * **last means last** — lines printed after the run by modules other
    commands share, the completion's own-brief step and the hold on the
    machine's sleep, come before the summary;
  * **a run refused before it starts** prints no header and no summary, and
    its refusal is printed;
  * **every brief the run filed** is counted: those an inspection filed during
    the run as well as those the filing at its completion filed;
  * **the suite pass and the board** — in a target configuring the job that
    publishes a suite pass and the job that tells the board for a story
    carrying a brief key, a fresh run that did not complete says no suite pass
    was published, and says the board was told the in-progress status its
    start sent, never that the board was not told; where the board's command
    refused that status, the summary says the board was not told; and a
    target configuring neither job is told nothing of them.

Each ending is driven through l5-run's own entry, `main`, in this process, with
the run handed the stand-in runner and the workflow
`tests/test_l5_run_prints_a_short_account_of_a_run.py` builds, and standard
output and standard error one stream, so "last" is read across both. The
interrupt's exit status is read from a real l5-run process, whose stand-in
agent raises the interrupt the way Python raises one for Ctrl-C.

Every absence asserted here sits beside the same reading finding what it is
there to catch: "no whole-run cost" in a run's first invocation beside its
resume, where earlier invocations spent and the same reading finds it; "no
header" for a refused run beside the same target with its mandate given back,
which prints one; "no traceback" from the interrupted l5-run beside a program
interrupted the same way that catches nothing, whose traceback the same
reading finds; "no resume command" in a completed run's summary beside every
other ending's, which carries it; "nothing said of the suite pass or the
board" in a target configuring neither job beside the same ending in a target
configuring both, whose summary the same reading finds saying both; "never
that the board was not told" in a run whose start reached the board beside a
run whose start the board's command refused, whose summary the same reading
finds saying it; and "nowhere that the board was told" in that refused run
beside the run whose start reached the board, whose summary the same reading
finds saying it.

No model is invoked: every run goes through the stand-in runner.
"""
from __future__ import annotations

import contextlib
import io
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import agent_runner
import brief_key
import conftest
import harness_config
import item_update
import plan_approval
import run_display
import story_coordinator
import story_inspection
import suite_pass
import tracker
from agent_runner import CapacityStop, LoginStop
from brief_key import STORY_OPTION
from inspection import POSITIONS

from test_a_brief_follows_its_story import BOARD_TOLD
from test_a_planned_story_is_published_onto_its_item import exits
from test_inspection import fixture_command
from test_l5_run_prints_a_short_account_of_a_run import (  # noqa: F401 - fixtures used by name
    PASS,
    RUN_CEILING,
    STORY_ID,
    WORKFLOW,
    RULES,
    Runner,
    configured_workflow,
    drive,
    failed,
    harness,
    history_of,
    mark,
    run_dir_of,
    state_of,
    step_starts,
    the_developer_commits_a_fix,
)

L5_RUN = conftest.load_script("l5-run", name="l5_run_ends_with_a_summary")

#: How each ending is driven, and the outcome the summary says for it, read
#: off `run_display`.
ENDINGS = {
    "completed": ({}, run_display.COMPLETED),
    "sent back then completed": (
        {"verdicts": [failed(retry=True), PASS]}, run_display.COMPLETED),
    "escalated": ({"verdicts": [failed(retry=False)]}, run_display.ESCALATED),
    "stopped on a cost ceiling": (
        {"costs": [RUN_CEILING + 1]}, run_display.COST_STOP),
    "stopped because it could not write": (
        {"raises": OSError(28, "No space left on device")},
        run_display.WRITE_STOP),
    "paused for capacity": (
        {"capacity": CapacityStop(signal=agent_runner.CAPACITY_FLAGS[0],
                                  reset_at=None)},
        run_display.CAPACITY_PAUSE),
    "paused for a login": (
        {"login": LoginStop(message="xyzzy the session has expired")},
        run_display.LOGIN_PAUSE),
    "interrupted": ({"raises": KeyboardInterrupt()}, run_display.INTERRUPT),
}


@dataclass
class Ended:
    """One l5-run, through its own entry, and what it left.

    `status` is what `main` returned; `returned` what the run it drove
    returned, empty where the run raised; `printed` both standard streams, in
    the order written; `ended_interrupted` how many times l5-run asked the
    platform layer to end the process as an interrupt ends it.
    """

    status: object
    returned: list
    printed: str
    ended_interrupted: int

    @property
    def account(self) -> conftest.PrintedAccount:
        return conftest.printed_account(self.printed)


def through_l5_run(monkeypatch, target: Path, harness: Path, runner: Runner,
                   *, after=None) -> Ended:
    """l5-run's `main` for the story, its run handed `harness` and `runner`.

    The plan is taken as approved, since approval comes before the run and is
    not what this module is about. Ending the process as an interrupt ends it
    is recorded rather than done, since this process is the suite's. `after`
    is called once the run has returned, inside l5-run, standing for what
    l5-run does then.
    """
    real = story_coordinator.run_story
    returned: list = []
    ended: list = []

    def run_story(story_id, harness_root, target_root, **keywords):
        returned.append(real(story_id, harness, target_root, runner, **keywords))
        return returned[-1]

    with monkeypatch.context() as patch:
        patch.setattr(L5_RUN.story_coordinator, "run_story", run_story)
        patch.setattr(L5_RUN.launching, "end_interrupted",
                      lambda **keywords: ended.append(True))
        patch.setattr(L5_RUN.plan_approval, "approve_waiting_plan",
                      lambda *args, **keywords: plan_approval.Outcome(True))
        if after is not None:
            after(patch)
        stream = io.StringIO()
        patch.setattr(sys, "stdout", stream)
        patch.setattr(sys, "stderr", stream)
        patch.setattr(sys, "stdin", io.StringIO())
        patch.setattr(sys, "argv", ["l5-run", STORY_OPTION, STORY_ID])
        patch.chdir(target)
        status = L5_RUN.main()
    return Ended(status, returned, stream.getvalue(), len(ended))


def ended_as(monkeypatch, target_root, harness, ending: str) -> Ended:
    runner_options, _ = ENDINGS[ending]
    return through_l5_run(monkeypatch, target_root, harness,
                          Runner(target_root, **runner_options))


def table_rows(summary: list[str], steps: list[str]) -> list[str]:
    """The summary's rows of steps: the lines opening with a step's name."""
    return [line for line in summary if line.split() and line.split()[0] in steps]


ROW_MEANINGS = (run_display.PASSED, run_display.FAILED, run_display.SENT_BACK,
                run_display.PAUSED, run_display.SKIPPED, run_display.INTERRUPTED,
                run_display.DETAIL)


# ==========================================================================
# 1. Every ending
# ==========================================================================


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_the_last_thing_l5_run_prints_is_the_summary(
        monkeypatch, target_root, harness, ending):
    """Across both standard streams, the header is the first thing printed and
    the summary's closing rule the last."""
    ended = ended_as(monkeypatch, target_root, harness, ending)

    assert ended.account.opens_with_header, ended.printed
    assert ended.account.ends_with_summary, ended.printed
    assert ended.account.summary


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_the_summary_has_a_row_per_step_this_invocation_ran_and_a_total(
        monkeypatch, target_root, harness, ending):
    """A row for each step the run's history says it started, in that order,
    each with its pass, its time, its cost and its result's symbol; then a
    total holding what the invocations recorded in cost.json cost."""
    ended = ended_as(monkeypatch, target_root, harness, ending)
    steps = step_starts(history_of(target_root))
    summary = ended.account.summary
    rows = table_rows(summary, sorted(set(steps)))

    assert steps
    assert [row.split()[0] for row in rows] == steps
    for row in rows:
        assert any(f"{mark(meaning)} " in row for meaning in ROW_MEANINGS), row
    total_line = summary[summary.index(rows[-1]) + 1]
    recorded = story_coordinator.load_cost_record(run_dir_of(target_root))
    spent = recorded.get("total_usd") or 0
    if spent:
        assert story_coordinator.format_usd(spent) in total_line, total_line
    assert not set(total_line.split()) & set(steps), total_line


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_the_summary_says_the_outcome_the_branch_the_briefs_and_what_is_next(
        monkeypatch, target_root, harness, ending):
    """Its first line names the story and how the run ended; a line names the
    branch; a line says how many briefs the run filed; and a run that did not
    complete says why and gives the command that continues it — the login's
    own continuation for a login pause — whole, though it is longer than a
    milestone line may be. A completed run names no command to continue it."""
    _, outcome = ENDINGS[ending]
    ended = ended_as(monkeypatch, target_root, harness, ending)
    summary = ended.account.summary
    text = "\n".join(summary)
    run_dir = run_dir_of(target_root)

    assert story_coordinator.story_named(run_dir, STORY_ID) in summary[0]
    assert outcome in summary[0]
    assert state_of(target_root)["branch"] in text
    assert re.search(r"\b0 brief", text), text
    continues = (story_coordinator.login_continuation(STORY_ID)
                 if outcome == run_display.LOGIN_PAUSE
                 else story_coordinator.resume_command(STORY_ID))
    if outcome == run_display.COMPLETED:
        assert story_coordinator.resume_command(STORY_ID) not in text
    else:
        assert any(continues in line for line in summary), text
        assert any(line.startswith("why") for line in summary), text


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_every_ending_ends_with_the_status_it_ended_with_before(
        monkeypatch, target_root, harness, ending):
    """l5-run returns what the run returned, and asks the platform layer to end
    the process as an interrupt ends it only where the run was interrupted —
    which raises out of the run and returns nothing."""
    _, outcome = ENDINGS[ending]
    ended = ended_as(monkeypatch, target_root, harness, ending)

    if outcome == run_display.INTERRUPT:
        assert ended.returned == []
        assert ended.ended_interrupted == 1
    else:
        assert ended.status == ended.returned[0]
        assert ended.ended_interrupted == 0


def test_an_interrupt_prints_the_summary_and_no_traceback(
        monkeypatch, target_root, harness):
    """Ctrl-C partway through a stage: the summary says the run was
    interrupted, marks the step it was in as interrupted, and gives the
    command that continues it, and nothing printed is a traceback. The control
    for "no traceback" is the uncaught interrupt in the real-process test
    below, whose traceback the same reading finds."""
    ended = ended_as(monkeypatch, target_root, harness, "interrupted")
    summary = ended.account.summary
    rows = table_rows(summary, [WORKFLOW["stages"][0]["name"]])

    assert "Traceback" not in ended.printed
    assert run_display.INTERRUPT in summary[0]
    assert [f"{mark(run_display.INTERRUPTED)} " in row for row in rows] == [True]
    assert story_coordinator.resume_command(STORY_ID) in ended.printed


def test_the_summary_comes_after_what_l5_run_prints_once_the_run_has_ended(
        monkeypatch, target_root, harness):
    """A completed run's own-brief step and the hold on the machine's sleep
    print after the run has returned; both come before the summary, which is
    still the last thing printed."""
    def after(patch):
        @contextlib.contextmanager
        def held_awake(process):
            yield
            print("xyzzy the machine may sleep again", file=sys.stderr)

        patch.setattr(L5_RUN.keep_awake, "held_awake", held_awake)
        patch.setattr(L5_RUN.own_brief, "complete",
                      lambda *args, **keywords: print("xyzzy own brief linked"))

    ended = through_l5_run(monkeypatch, target_root, harness,
                           Runner(target_root), after=after)
    assert ended.status == 0

    for said in ("xyzzy own brief linked", "xyzzy the machine may sleep again"):
        assert said in ended.account.body, ended.printed
    assert ended.account.ends_with_summary


def test_the_whole_runs_cost_is_said_where_earlier_invocations_spent_too(
        monkeypatch, target_root, harness):
    """Escalated, fixed and resumed: the resume's summary says what the whole
    run has cost, the total cost.json records across both invocations, though
    its own rows hold only what it spent. The control is the first
    invocation's summary, where nothing was spent before it and the same
    figure, its own total, appears only once."""
    first = through_l5_run(monkeypatch, target_root, harness,
                           Runner(target_root, verdicts=[failed(retry=False)]))
    first_total = story_coordinator.load_cost_record(
        run_dir_of(target_root))["total_usd"]
    the_developer_commits_a_fix(target_root)

    resumed = through_l5_run(monkeypatch, target_root, harness,
                             Runner(target_root))
    whole = story_coordinator.load_cost_record(run_dir_of(target_root))["total_usd"]

    assert whole > first_total > 0
    first_text = "\n".join(first.account.summary)
    assert first_text.count(story_coordinator.format_usd(first_total)) == 1
    resumed_rows = "\n".join(table_rows(resumed.account.summary,
                                        sorted(set(step_starts(
                                            history_of(target_root))))))
    assert story_coordinator.format_usd(whole) not in resumed_rows
    assert story_coordinator.format_usd(whole) in "\n".join(
        resumed.account.summary)


def test_a_run_refused_before_it_starts_prints_no_header_and_no_summary(
        monkeypatch, target_root, harness):
    """A story carrying no mandate is refused before anything is created:
    l5-run prints the refusal, and no rule at all. The control is the same
    target with the mandate given back, which prints both a header and a
    summary."""
    story = target_root / ".harness" / "stories" / f"{STORY_ID}.yaml"
    mandated = story.read_text(encoding="utf-8")
    assert conftest.MANDATE_BLOCK in mandated
    story.write_text(mandated.replace(conftest.MANDATE_BLOCK, ""), encoding="utf-8")
    conftest.commit_setup(target_root, "the story without its mandate")

    refused = through_l5_run(monkeypatch, target_root, harness, Runner(target_root))

    assert refused.status not in (0, None)
    assert refused.returned == [refused.status]
    assert refused.printed.strip(), "the refusal printed nothing"
    assert not conftest.has_a_header(refused.printed), refused.printed
    story.write_text(mandated, encoding="utf-8")
    conftest.commit_setup(target_root, "the mandate given back")
    started = through_l5_run(monkeypatch, target_root, harness, Runner(target_root))
    assert started.account.opens_with_header and started.account.ends_with_summary


def test_the_briefs_filed_are_every_one_the_runs_inspections_and_its_completion_filed(
        target_root, harness, capsys):
    """A completed run, then what the rest of the run writes before l5-run
    prints its summary: an inspection's record saying it filed briefs, through
    the inspection's own writer, and the filing at completion's record saying
    it filed one more, through the filing's own writer. The summary counts
    both. A run that filed nothing says it filed none, which every ending's
    summary above is read for."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    run_dir = run_dir_of(target_root)
    by_the_inspection, at_completion = 2, 1

    story_coordinator.inspection_started(run_dir, STORY_ID, 3)
    story_inspection._say_inspection(
        run_dir, "words the summary does not read", position=POSITIONS[-1],
        dedupe_ran=True, inspection_made=True, findings=by_the_inspection,
        filed=by_the_inspection, dropped=0, scope_files=3, invocations=1,
        duration_seconds=12.0)
    story_inspection._say(run_dir, "words the summary does not read",
                          kind=story_inspection.FILED_EVENT,
                          filed=at_completion, dropped=0)
    run_display.finish(driven.code)
    summary = "\n".join(conftest.printed_summary(capsys.readouterr().out))

    assert re.search(rf"\b{by_the_inspection + at_completion} brief", summary), \
        summary


#: What the summary says of a target's suite-pass job where the run published
#: no suite pass, and of its board job where no status the run sent reached
#: the board. What it says where a status did reach the board opens with
#: `BOARD_TOLD`, taken from the module that reads a completed run's summary
#: for it.
NOT_PUBLISHED = "suite pass not published"
NOT_TOLD = "board not told"

#: The brief key the story is given, so a run's start and its completion send
#: its item a status. This module's own, and resolvable by nothing.
A_KEY = "xyzzy-an-item-nothing-resolves"

#: Every ending a run can reach without completing, read off the table above.
NOT_COMPLETED = [ending for ending, (_, outcome) in ENDINGS.items()
                 if outcome != run_display.COMPLETED]


def clauses(summary: list[str]) -> list[str]:
    """The summary's clauses: each of its lines' parts between commas."""
    return [part.strip() for line in summary for part in line.split(",")]


def told_the_board(summary: list[str], status: str) -> bool:
    """Whether one of `summary`'s clauses says the board was told `status`."""
    return any(clause.startswith(BOARD_TOLD) and status in clause
               for clause in clauses(summary))


def configuring_both_jobs(target: Path, commands: Path, *,
                          item_command: Path | None = None) -> None:
    """Configure `target` so a fresh run's start would send the board its
    status and a completion would publish its suite pass and send the board
    its status again, and commit that.

    Both jobs are given a command that answers and takes no action, unless
    `item_command` is given, which the board's job is given instead; and the
    story is given a brief key, written above its mandate, which the artifact
    keeps last. Read back as the run reads it before anything is driven, so a
    case cannot pass on a target that configured neither."""
    answering = conftest.yaml_command(conftest.fake_command(fixture_command(
        commands, "answers-every-job.sh", "cat >/dev/null\nexit 0\n")))
    board = (answering if item_command is None
             else conftest.yaml_command(conftest.fake_command(item_command)))
    config = target / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8")
                      + f"{suite_pass.COMMAND_KEY}: {answering}\n"
                      + f"{item_update.COMMAND_KEY}: {board}\n",
                      encoding="utf-8")
    story = target / ".harness" / "stories" / f"{STORY_ID}.yaml"
    text = story.read_text(encoding="utf-8")
    assert conftest.MANDATE_OPENING in text
    story.write_text(text.replace(
        conftest.MANDATE_OPENING,
        f"\n{brief_key.FIELD}: {A_KEY}\n" + conftest.MANDATE_OPENING, 1),
        encoding="utf-8")
    conftest.commit_setup(target, "both jobs configured")

    loaded = harness_config.load_config(target)
    reading = story_coordinator.read_story(story.read_text(encoding="utf-8"))
    assert tracker.configured(loaded, tracker.PASS)
    assert story_coordinator.item_status_would_be_sent(reading.parsed, loaded)


@pytest.mark.parametrize("ending", NOT_COMPLETED)
def test_a_run_that_did_not_complete_says_it_published_no_suite_pass_and_what_its_start_told_the_board(
        monkeypatch, tmp_path, target_template, target_root, harness, ending):
    """In a target configuring both jobs, however a fresh run ends without
    completing, its summary says the suite pass was not published, and says
    the board was told the in-progress status the run's start sent it —
    never that the board was not told, since that status reached it. The
    control for "never that the board was not told" is the test below, whose
    start the board's command refused and whose summary the same reading finds
    saying it. The control for "nothing said of either" is the same ending in
    a target configuring neither job, beside this target's summary, which the
    same reading finds saying both."""
    neither = tmp_path / "configuring-neither"
    shutil.copytree(target_template, neither, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    configuring_both_jobs(target_root, tmp_path / "commands")

    both = ended_as(monkeypatch, target_root, harness, ending).account.summary
    plain = ended_as(monkeypatch, neither, harness, ending).account.summary
    both_text, plain_text = "\n".join(both), "\n".join(plain)

    assert NOT_PUBLISHED in both_text, both_text
    assert told_the_board(both, item_update.IN_PROGRESS), both_text
    assert NOT_TOLD not in both_text, both_text
    for said in (NOT_PUBLISHED, BOARD_TOLD, NOT_TOLD):
        assert said not in plain_text, plain_text


#: The ending the refused start is driven to: one that does not complete,
#: since a completion would send the board a status of its own. The status the
#: start sends is sent before the endings differ, so one of them shows it.
REFUSED_ENDING = NOT_COMPLETED[0]


def test_a_run_whose_start_the_board_refused_says_the_board_was_not_told(
        monkeypatch, tmp_path, target_root, harness):
    """The same target with a board's command that refuses every status it is
    sent: a fresh run that does not complete says the board was not told, and
    nowhere that it was told anything, since the status its start sent did not
    reach the board. The control for "nowhere that it was told" is the test
    above, whose start the board's command answered and whose summary the same
    reading finds saying it was told."""
    configuring_both_jobs(
        target_root, tmp_path / "commands",
        item_command=exits(tmp_path / "refuses", 3, "the board refused it"))

    summary = ended_as(monkeypatch, target_root, harness,
                       REFUSED_ENDING).account.summary
    text = "\n".join(summary)

    assert NOT_TOLD in text, text
    assert not any(clause.startswith(BOARD_TOLD) for clause in clauses(summary)), \
        text


# ==========================================================================
# 2. The interrupt's status, from a real process
# ==========================================================================


#: A program that starts l5-run as its own entry starts it — as the main
#: module, by its path — with the agent runner replaced, before anything
#: imports the coordinator, by one raising the interrupt Python raises for
#: Ctrl-C: so the run is interrupted inside its first stage.
INTERRUPTED_L5_RUN = """\
import runpy
import sys

script = sys.argv[1]
sys.path.insert(0, sys.argv[2])
import agent_runner


def interrupted(*args, **keywords):
    raise KeyboardInterrupt


agent_runner.run_agent = interrupted
sys.argv = [script, *sys.argv[3:]]
runpy.run_path(script, run_name="__main__")
"""

#: A program interrupted the same way that catches nothing: the status an
#: interrupted Python process ends with on the system the suite runs on.
UNCAUGHT_INTERRUPT = "raise KeyboardInterrupt\n"


@pytest.fixture
def harness_with_its_scripts(tmp_path) -> Path:
    """The built workflow beside a copy of this repository's programs, so
    l5-run started from it runs the run under that workflow."""
    root = conftest.materialize_workflow(
        WORKFLOW, tmp_path / "harness-with-scripts", rules=RULES,
        copy=("orchestration", "scripts", "hooks"))
    conftest.init_repository(root, "the harness")
    return root


def test_an_interrupted_l5_run_ends_with_the_status_an_uncaught_interrupt_gives(
        tmp_path, target_root, harness_with_its_scripts):
    """The real l5-run, interrupted inside its first stage, prints its summary
    last and no traceback, and its process ends with the status a Python
    process ended by an interrupt it never caught ends with."""
    driver = tmp_path / "interrupted_l5_run.py"
    driver.write_text(INTERRUPTED_L5_RUN, encoding="utf-8")
    uncaught = tmp_path / "uncaught_interrupt.py"
    uncaught.write_text(UNCAUGHT_INTERRUPT, encoding="utf-8")

    done = subprocess.run(
        [sys.executable, str(driver),
         str(harness_with_its_scripts / "scripts" / "l5-run"),
         str(harness_with_its_scripts / "orchestration"),
         STORY_OPTION, STORY_ID],
        cwd=target_root, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8")
    control = subprocess.run([sys.executable, str(uncaught)],
                             stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, encoding="utf-8")

    assert "Traceback" in control.stderr
    assert done.returncode == control.returncode, done.stdout + done.stderr
    assert "Traceback" not in done.stdout + done.stderr
    account = conftest.printed_account(done.stdout)
    assert account.ends_with_summary, done.stdout
    assert run_display.INTERRUPT in account.summary[0]
