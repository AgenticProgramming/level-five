"""story-318 (#697) validation: l5-run prints a short account of a run, made
to be glanced at, and keeps the full record in its events.log.

Before this story the terminal was a copy of events.log: every event a run
recorded, word for word, one timestamped line after another. Now the run's
terminal carries a header saying which run this is and where the rest of it
is, one line as each step starts and one as it ends, one short line for what a
check inside a stage decided and for each time the run goes back, problems
printed whole, and a summary however the run ends; events.log still holds
every line. This module holds the account a run prints while it goes:

  * **the header** — set off by a rule above and below, naming the story as
    every line names it, its title, its workflow, its branch and the folder it
    works in, then where the rest is: the l5-watch command and the path of the
    run's events.log, each once; a resume says it resumes and at which step
    (the whole-story estimate the header states is
    `tests/test_a_run_estimates_the_whole_story.py`'s);
  * **the steps** — each stage, the fresh-clone suite run before the verifier
    and each inspection has a start line with its name, the clock time and,
    outside the first pass, its pass and the allowance, and a result line with
    the symbol for how it ended, its time and what its invocations cost; an
    inspection's says how many problems it found; a reused fresh-clone run
    shows as skipped;
  * **going back** — each time the run goes back, one line saying which pass,
    how much there is to fix and where it returns, and no finding's text;
  * **the classification** — what a line says comes from an entry's kind and
    fields and never from its message; a bookkeeping kind prints nothing and a
    kind the classification does not name prints one line pointing at
    events.log; every entry still reaches events.log word for word;
  * **the bound** — no milestone line is longer than the declared bound, and
    a header line holding a path is printed whole;
  * **problems** — printed whole, on their stream, opening with no symbol,
    and a problem once said only as an echoed note still reaches the terminal:
    the outbox sweep's here, and every other such problem in
    `tests/test_a_problem_a_run_meets_is_printed_whole_on_its_terminal.py`.

The summary every ending prints is
`tests/test_every_run_ends_with_a_summary_however_it_ends.py`'s,
colour and the stand-ins are
`tests/test_colour_and_symbols_appear_only_where_they_can_be_shown.py`'s, and
the line saying a long step is still running is
`tests/test_a_long_step_says_it_is_still_running.py`'s; those modules drive
runs through the workflow, target and stand-in runner built here.

**The workflow is built, not shipped.** A writing stage confined to the source
tree with a revert check, and the judging stage with a fresh-clone check and a
route back, built by `tests/conftest.py`'s builder: the subject is what the
run's terminal shows, and a definition is its input. Every stage name, pass
allowance, symbol, bound, interval and role is read from the built
definition, from the fixture's rules or from `run_display`, never typed; an
event's kind is named as the word the run writes for what the test's own
input made happen.

Every absence asserted here sits beside the same reading finding what it is
there to catch: "a bookkeeping entry's message is not on the terminal" beside
the stop's message, which the same reading finds there; "a check's re-run of
the suite prints no step" beside the fresh-clone run, which does; "no finding's
text is printed" beside the verdict the runner wrote, which carries it; "a
line does not move with the message" beside the same kind given other fields,
whose line does; "a bookkeeping kind prints nothing" beside a kind the
classification does not name, which prints a line; "a first-pass step names no
pass" beside the same step on the retry, which does.

No model is invoked: every run goes through the stand-in runner below.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

import brief_key
import conftest
import outbox
import outbox_sweep
import run_display
import story_coordinator
import story_inspection
import usage_limit_question
from agent_runner import AgentResult
from inspection import POSITIONS

STORY_ID = conftest.SAMPLE_STORY_ID

#: Enough retries that a run stops for the reason a test drives rather than at
#: the retry ceiling. The allowance a retry's line states is read from here.
RULES = {
    "max_retries": 3,
    "blocked_paths": [".git/", ".harness/runs/", "rules/"],
}

#: Where the writing stage is confined, and a file outside it the writing
#: stage edits where a test asks it to, so its revert check has a decision to
#: make and to say. The names are this module's own.
CONFINED_TO = "src/"
GOVERNED = ".harness/docs/ARCHITECTURE.md"
REVERT_CHECK = {"result": "writing-revert-check-result.json",
                "baseline": "writing-stage-baseline",
                "discarded": "writing-discarded-edits"}

#: The category a failed verdict routes back on. This module's own.
ROUTE = "implementation-defect"

#: The ceiling on what a whole run may spend, far above what the ordinary
#: runner reports, so only a runner told to overspend reaches it.
RUN_CEILING = 50.0

#: What each invocation of the ordinary runner reports it spent, so a step's
#: line and the summary's rows have a cost to show.
INVOCATION_COST = 0.25

WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"},
        may_only_change=[CONFINED_TO],
        revert_check=REVERT_CHECK,
        max_self_routes=1),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        clean_clone={"result": conftest.CLEAN_CLONE_RESULT},
        retry_routing={ROUTE: {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="a-short-account-workflow",
)
WORKFLOW["max_run_cost_usd"] = RUN_CEILING

WRITING, VERIFYING = [stage["name"] for stage in WORKFLOW["stages"]]

#: How many times the writing stage may run again in place, as the built
#: definition declares it.
WRITING_RERUNS = WORKFLOW["stages"][0][story_coordinator.SELF_ROUTE_BUDGET_KEY]

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}

#: Words only a blocking issue or a finding carries, so a line printing a
#: finding's text is found by them.
ISSUE_WORDS = "xyzzy the sample behaviour is missing from the module"


def failed(*, retry: bool, issues: int = 2) -> dict:
    """A failed verdict carrying `issues` blocking issues, routed back to the
    writing stage where `retry`, escalating where not."""
    verdict = {
        "status": "failed",
        "blocking_issues": [{
            "severity": "high", "issue": f"{ISSUE_WORDS} ({number})",
            "location": "src/app.py",
            "required_behavior": "the sample behaviour exists"}
            for number in range(issues)],
        "unverified": [],
        "retry_recommended": retry,
    }
    if retry:
        verdict["retry_target"] = ROUTE
    return verdict


#: The guidance a verdict routed back writes beside itself.
GUIDANCE = {"current_focus": [{"focus": "restore the sample behaviour",
                               "satisfied_when": "the sample behaviour exists"}],
            "preserve_behavior": ["the existing behaviour"],
            "retry_scope": ["src/"]}


@pytest.fixture
def configured_workflow() -> str:
    """The built workflow, so `target_root` configures its target to run it."""
    return WORKFLOW["name"]


@pytest.fixture
def harness(tmp_path) -> Path:
    root = conftest.materialize_workflow(WORKFLOW, tmp_path / "harness",
                                         rules=RULES)
    conftest.init_repository(root, "the harness")
    return root


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Runner:
    """A stand-in agent runner: each stage writes what its declaration asks.

    `verdicts` are the judging stage's, in turn, the last repeating. `costs`
    is what each invocation reports, the last repeating. `governed_edit` has
    the writing stage edit outside its confinement on its first turn, so its
    revert check has an edit to undo. `silent_first` has the writing stage's
    first turn write nothing, which runs it again in place. `same_tree` has
    every writing turn leave the same source, so a later verification may
    reuse an earlier passing fresh-clone run. `capacity` and `login` stop the
    writing stage's first turn for either reason, and `raises` is raised from
    it. `during` is called inside every turn, with the stage's name, before
    the stage writes anything.
    """

    def __init__(self, target: Path, *, verdicts=(PASS,), costs=(INVOCATION_COST,),
                 governed_edit=False, silent_first=False, same_tree=False,
                 capacity=None, login=None, raises=None, during=None):
        self.target = target
        self.verdicts = list(verdicts)
        self.costs = list(costs)
        self.governed_edit = governed_edit
        self.silent_first = silent_first
        self.same_tree = same_tree
        self.capacity = capacity
        self.login = login
        self.raises = raises
        self.during = during
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None, **extra):
        self.calls.append(stage)
        cost = self.costs[min(len(self.calls), len(self.costs)) - 1]
        if self.during is not None:
            self.during(stage)
        tree = Path(cwd)
        run_dir = conftest.run_dir_for(self.target, STORY_ID)
        if stage == WRITING:
            turn = self.calls.count(WRITING)
            if turn == 1 and self.raises is not None:
                raise self.raises
            if turn == 1 and self.capacity is not None:
                return AgentResult(ok=False, result_text="stopped",
                                   capacity=self.capacity)
            if turn == 1 and self.login is not None:
                return AgentResult(ok=False, result_text="", login=self.login)
            if turn == 1 and self.silent_first:
                return AgentResult(ok=True, result_text="wrote nothing",
                                   cost_usd=cost)
            written = "the same" if self.same_tree else f"turn {turn}"
            write(tree / "src" / "app.py", f"print('{written}')\n")
            modified = ["src/app.py"]
            if turn == 1 and self.governed_edit:
                write(tree / GOVERNED, "# edited outside the confinement\n")
                modified.append(GOVERNED)
            write(run_dir / conftest.CHANGED_FILES, json.dumps(
                {"modified": modified, "created": [], "deleted": []}))
            write(run_dir / conftest.IMPLEMENTATION_SUMMARY, f"turn {turn}\n")
        else:
            index = min(self.calls.count(VERIFYING), len(self.verdicts)) - 1
            verdict = conftest.answering_guidance(self.verdicts[index], run_dir)
            write(run_dir / conftest.VERIFICATION_RESULT, json.dumps(verdict))
            if verdict.get("retry_recommended"):
                write(run_dir / conftest.RETRY_GUIDANCE, json.dumps(GUIDANCE))
        return AgentResult(ok=True, result_text=f"{stage} done", cost_usd=cost)


@dataclass
class Driven:
    """One run and what it left: its status, what it printed on each stream,
    and the runner it was handed."""

    code: int
    out: str
    err: str
    runner: Runner

    @property
    def account(self) -> conftest.PrintedAccount:
        return conftest.printed_account(self.out)


def drive(target: Path, harness: Path, runner: Runner, capsys, *,
          summary: bool = False) -> Driven:
    """One `run_story`, read off what it printed; with `summary`, followed by
    the summary l5-run prints last, printed as l5-run prints it."""
    capsys.readouterr()
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    if summary:
        run_display.finish(code)
    printed = capsys.readouterr()
    return Driven(code, printed.out, printed.err, runner)


def run_dir_of(target: Path) -> Path:
    return conftest.run_dir_for(target, STORY_ID)


def history_of(target: Path) -> list[dict]:
    return json.loads(
        (run_dir_of(target) / "execution-history.json").read_text("utf-8"))


def events_of(target: Path) -> list[str]:
    return (run_dir_of(target) / "events.log").read_text("utf-8").splitlines()


def state_of(target: Path) -> dict:
    return json.loads((run_dir_of(target) / "state.json").read_text("utf-8"))


def the_developer_commits_a_fix(target: Path) -> None:
    """What a developer does before resuming an escalated run: commit a change
    in the tree the run works in, so the resume is not refused for nothing
    having changed."""
    tree = conftest.run_root_for(target, STORY_ID)
    write(tree / "src" / "fixed.py", "fixed = True\n")
    conftest.commit_setup(tree, "the developer's fix")


# --------------------------------------------------------------------------
# Reading the account
# --------------------------------------------------------------------------


def mark(meaning: str) -> str:
    """The symbol a line carrying `meaning` opens with, on a stream that can
    encode it, as the captured streams here can."""
    return run_display.symbol(meaning)


def opening_with(lines: list[str], meaning: str) -> list[str]:
    """The lines that open with `meaning`'s symbol."""
    return [line for line in lines if line.startswith(mark(meaning) + " ")]


def details(lines: list[str]) -> list[str]:
    """The short lines said under a step: indented, opening with the detail
    symbol."""
    return [line for line in lines
            if line.startswith(" ") and line.lstrip().startswith(
                mark(run_display.DETAIL) + " ")]


def names(line: str, step: str) -> bool:
    """Whether `line` names the step `step` as the word after its symbol."""
    words = line.split()
    return len(words) > 1 and words[1] == step


def milestones(lines: list[str]) -> list[str]:
    """Every line opening with one of the account's symbols, after any indent."""
    marks = {mark(meaning) for meaning in run_display.SYMBOLS}
    return [line for line in lines
            if line.lstrip().split(" ", 1)[0] in marks]


#: A clock time as a start line states it.
CLOCK_TIME = re.compile(r"\b\d\d:\d\d\b")


def step_starts(history: list[dict]) -> list[str]:
    """The steps the run started, by the name the account gives each, read off
    its history: each stage, and the suite for each fresh-clone run."""
    started = []
    for entry in history:
        if entry["event"] == "stage-started":
            started.append(entry["stage"])
        elif entry["event"] == "suite-rerun-started" and entry.get("fresh_clone"):
            started.append(run_display.SUITE_STEP)
    return started


# ==========================================================================
# 1. The header
# ==========================================================================


def test_a_run_opens_with_a_header_naming_its_story_workflow_branch_and_folder(
        target_root, harness, capsys):
    """The first thing printed is a rule, and between it and the next rule the
    header names the story as every line names it, with its title, the
    workflow, the branch and the folder the run works in — the folder whole,
    however long its path."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0

    assert driven.account.opens_with_header
    header = "\n".join(driven.account.header)
    run_dir = run_dir_of(target_root)
    reading = story_coordinator.read_story(
        (target_root / ".harness" / "stories" / f"{STORY_ID}.yaml")
        .read_text(encoding="utf-8"))
    title = story_coordinator.story_title(reading.parsed)
    assert title and title in header
    assert story_coordinator.story_named(run_dir, STORY_ID) in header
    assert WORKFLOW["name"] in header
    assert state_of(target_root)["branch"] in header
    folder = str(conftest.run_root_for(target_root, STORY_ID))
    assert len(folder) > run_display.LINE_BOUND
    assert any(folder in line for line in driven.account.header)


def test_after_the_header_it_says_once_where_the_rest_is(
        target_root, harness, capsys):
    """The l5-watch command that follows this story and the path of its
    events.log, each said once, before the first step starts; the path whole,
    though it is longer than the bound a milestone line keeps to."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0

    body = driven.account.body
    first_step = body.index(opening_with(body, run_display.STARTED)[0])
    arguments = " ".join(brief_key.run_arguments(STORY_ID))
    watch = [line for line in driven.out.splitlines()
             if "l5-watch" in line and arguments in line]
    log = str(run_dir_of(target_root) / run_display.EVENTS_LOG)
    logged = [line for line in driven.out.splitlines() if log in line]
    assert len(watch) == 1 and len(logged) == 1, driven.out
    assert watch[0] in body[:first_step] and logged[0] in body[:first_step]
    assert len(log) > run_display.LINE_BOUND


def test_a_resumed_runs_header_says_it_resumes_and_at_which_step(
        target_root, harness, capsys):
    """The resume prints a header of its own, saying it resumes at the stage
    the escalation recorded. The control is the fresh run's header, which
    names no resume."""
    fresh = drive(target_root, harness,
                  Runner(target_root, verdicts=[failed(retry=False)]), capsys)
    assert fresh.code != 0
    stage = state_of(target_root)["current_stage"]
    the_developer_commits_a_fix(target_root)

    resumed = drive(target_root, harness, Runner(target_root), capsys)
    folder = str(conftest.run_root_for(target_root, STORY_ID))

    def resuming(header: list[str]) -> list[str]:
        """The header's lines saying it resumes, the folder's line aside,
        whose path carries this test's own name."""
        return [line for line in header if "resum" in line and folder not in line]

    assert resuming(fresh.account.header) == []
    lines = resuming(resumed.account.header)
    assert len(lines) == 1 and stage in lines[0], resumed.account.header
    assert WORKFLOW["name"] in "\n".join(resumed.account.header)


def a_run_record(tmp_path: Path) -> Path:
    """Begin the account's record of a run whose directory is `tmp_path`'s
    own, as `run_story` begins it once it knows the run starts."""
    run_dir = tmp_path / "a-run"
    run_dir.mkdir(parents=True, exist_ok=True)
    run_display.begin_run(story_id=STORY_ID, story=STORY_ID,
                          title="A story this module titled",
                          workflow=WORKFLOW["name"], branch="story/a-branch",
                          folder=tmp_path, run_dir=run_dir)
    return run_dir


# ==========================================================================
# 2. The steps
# ==========================================================================


def test_each_stage_and_the_fresh_clone_run_has_a_start_and_a_result_line(
        target_root, harness, capsys):
    """In the order the run made them: each step's start line names it and
    states the clock time, and its result line opens with the passed symbol,
    names it, says how long it took — the duration its entry recorded, in the
    form every duration takes — and, for a stage, what its invocation cost.
    The fresh-clone run invokes no agent, and its line states no cost."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    history = history_of(target_root)
    body = driven.account.body
    steps = step_starts(history)
    starts = opening_with(body, run_display.STARTED)
    results = [line for line in opening_with(body, run_display.PASSED)
               if line.split()[1] in steps]

    assert steps == [WRITING, run_display.SUITE_STEP, VERIFYING]
    assert [line.split()[1] for line in starts] == steps
    assert all(CLOCK_TIME.search(line) for line in starts), starts
    finished = [entry for entry in history if entry["event"] in (
        "stage-completed", "clean-clone-passed", "verification-passed")]
    for entry, step in zip(finished, steps):
        [line] = [line for line in results if names(line, step)]
        assert usage_limit_question.how_long(entry["duration_seconds"]) in line
        cost = story_coordinator.format_usd(INVOCATION_COST)
        assert (cost in line) == (step != run_display.SUITE_STEP), line
    ordered = [line for line in body if line in starts or line in results]
    assert [line.split()[1] for line in ordered] == [
        step for step in steps for _ in (0, 1)]


def test_a_step_outside_the_first_pass_says_which_pass_and_the_allowance(
        target_root, harness, capsys):
    """Sent back once: every step of the second pass says it is the first
    retry and how many the workflow's rules allow, and the steps of the first
    pass name no pass at all."""
    driven = drive(target_root, harness,
                   Runner(target_root, verdicts=[failed(retry=True), PASS]),
                   capsys)
    assert driven.code == 0
    starts = opening_with(driven.account.body, run_display.STARTED)
    allowance = f"1 of {RULES['max_retries']}"
    first, second = starts[:3], starts[3:]

    assert [line.split()[1] for line in second] == [
        WRITING, run_display.SUITE_STEP, VERIFYING]
    assert all(allowance in line and "retry" in line for line in second), second
    assert not any("retry" in line or allowance in line for line in first), first


def test_a_reused_fresh_clone_run_shows_as_skipped(target_root, harness, capsys):
    """Sent back, the writing stage leaves the same tree, so the second
    verification is given the first passing fresh-clone run of it rather than
    a run of its own: the suite's step shows as skipped. The control is the
    first pass's suite, which ran and passed."""
    driven = drive(target_root, harness,
                   Runner(target_root, verdicts=[failed(retry=True), PASS],
                          same_tree=True),
                   capsys)
    assert driven.code == 0
    record = json.loads((run_dir_of(target_root) / conftest.CLEAN_CLONE_RESULT)
                        .read_text(encoding="utf-8"))
    assert record.get("reused_from"), record
    body = driven.account.body

    skipped = opening_with(body, run_display.SKIPPED)
    assert [line.split()[1] for line in skipped] == [run_display.SUITE_STEP]
    assert [line.split()[1] for line in opening_with(body, run_display.PASSED)
            ].count(run_display.SUITE_STEP) == 1


def test_an_inspection_has_a_start_line_and_a_result_saying_what_it_found(
        target_root, harness, capsys):
    """An inspection is a step: its start, announced by the coordinator's own
    emitter, and its record, written by the inspection's own writer, are a
    start line and a result line saying how many problems it found. One that
    was not made shows as skipped and says no count."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    run_dir = run_dir_of(target_root)

    def inspect(made: bool, found: int) -> list[str]:
        story_coordinator.inspection_started(run_dir, STORY_ID, 3)
        story_inspection._say_inspection(
            run_dir, "words the line does not read", position=POSITIONS[-1],
            dedupe_ran=made, inspection_made=made, findings=found, filed=0,
            dropped=0, scope_files=3, invocations=int(made),
            duration_seconds=12.0 if made else None)
        return capsys.readouterr().out.splitlines()

    made = inspect(True, 7)
    not_made = inspect(False, 0)

    step = run_display.INSPECTION_STEP
    assert [line.split()[1] for line in opening_with(made, run_display.STARTED)
            ] == [step]
    [result] = opening_with(made, run_display.PASSED)
    assert names(result, step) and "7" in result
    [skipped] = opening_with(not_made, run_display.SKIPPED)
    assert names(skipped, step) and "0" not in skipped.split(",")[0]


# ==========================================================================
# 3. Going back
# ==========================================================================


def going_back(body: list[str]) -> list[str]:
    return opening_with(body, run_display.GOING_BACK)


def test_a_verification_sent_to_a_retry_says_so_in_one_line(
        target_root, harness, capsys):
    """One line: which retry and the allowance, how many blocking issues it
    carries to fix, and the step it returns to — and no blocking issue's
    words, anywhere on the terminal, though the verdict carried them."""
    issues = 2
    driven = drive(target_root, harness,
                   Runner(target_root,
                          verdicts=[failed(retry=True, issues=issues), PASS]),
                   capsys)
    assert driven.code == 0

    [line] = going_back(driven.account.body)
    assert f"1 of {RULES['max_retries']}" in line
    assert f"{issues} " in line and WRITING in line
    assert ISSUE_WORDS not in driven.out + driven.err
    archived = "\n".join(path.read_text(encoding="utf-8") for path in
                         run_dir_of(target_root).rglob(conftest.VERIFICATION_RESULT))
    assert ISSUE_WORDS in archived


def test_a_stage_running_again_in_place_says_so_in_one_line(
        target_root, harness, capsys):
    """The writing stage's first turn writes nothing, so it runs again in
    place: its first turn shows as sent back, and one line names the stage
    and the re-run against the re-runs its definition allows."""
    driven = drive(target_root, harness,
                   Runner(target_root, silent_first=True), capsys)
    assert driven.code == 0
    body = driven.account.body

    [line] = going_back(body)
    assert WRITING in line and f"1 of {WRITING_RERUNS}" in line
    [sent_back] = opening_with(body, run_display.SENT_BACK)
    assert names(sent_back, WRITING)


@pytest.mark.parametrize("emit", ["correction", "repair"])
def test_a_pass_sent_back_by_a_passing_verdict_says_so_in_one_line(
        target_root, harness, capsys, emit):
    """Through the coordinator's own emitters, as a passing verdict carrying
    findings routes them: one line naming the pass, its number and the
    allowance, how many findings go back and where — and none of their
    words."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    findings = [{"location": "src/app.py", "issue": f"{ISSUE_WORDS} {n}"}
                for n in range(3)]
    routed = {"correction": story_coordinator._correction_pass_routed,
              "repair": story_coordinator._repair_pass_routed}[emit]

    routed(run_dir_of(target_root), VERIFYING, WRITING, findings, 1, 2)

    printed = capsys.readouterr().out
    [line] = going_back(printed.splitlines())
    assert emit in line and "1 of 2" in line
    assert f"{len(findings)} " in line and WRITING in line
    assert ISSUE_WORDS not in printed


def test_a_return_to_a_verification_after_a_roll_back_has_a_line_of_its_own(
        tmp_path, capsys):
    """Its own kind, which this story gives it, shown as a going-back line
    naming the stage it returns to. The control is the same words under the
    kind they were logged under before, a note, which shows nothing."""
    a_run_record(tmp_path)
    run_display.show({"event": "workflow-started", "message": "started"})
    capsys.readouterr()
    words = "returning to a verification, which runs the suite"

    run_display.show({"event": "note", "message": words, "stage": VERIFYING})
    as_a_note = capsys.readouterr().out
    run_display.show({"event": "returned-to-verification", "message": words,
                      "stage": VERIFYING})
    as_its_kind = capsys.readouterr().out

    assert as_a_note == ""
    [line] = going_back(as_its_kind.splitlines())
    assert VERIFYING in line


# ==========================================================================
# 4. The classification
# ==========================================================================


def test_bookkeeping_prints_nothing_and_every_entry_reaches_events_log(
        target_root, harness, capsys):
    """An escalated run whose writing stage stepped outside its confinement,
    so its history holds notes, a check's re-run of the suite and the stop.
    Every entry is in events.log word for word; the message of every entry of
    a kind the classification keeps off the terminal is on neither stream,
    while the stop's message — the control — is printed whole."""
    driven = drive(target_root, harness,
                   Runner(target_root, verdicts=[failed(retry=False)],
                          governed_edit=True), capsys)
    assert driven.code != 0
    history = history_of(target_root)
    logged = events_of(target_root)

    for entry in history:
        assert f"[{entry['timestamp']}] {entry['message']}" in logged, entry
    hidden = [entry for entry in history
              if run_display.SHOWN.get(entry["event"]) == run_display.HIDDEN]
    assert hidden
    for entry in hidden:
        assert entry["message"] not in driven.out + driven.err, entry
    [stop] = [entry for entry in history if entry["event"] == "escalated"]
    assert stop["message"] in driven.out.splitlines()


def test_a_checks_rerun_of_the_suite_inside_a_stage_prints_no_step(
        target_root, harness, capsys):
    """The revert check re-runs the suite inside the writing stage, whose line
    stays the open step: only the fresh-clone run before the verifier is a
    suite step on the terminal, though the history announces both runs. The
    check's decision is one short line under the stage."""
    driven = drive(target_root, harness,
                   Runner(target_root, governed_edit=True), capsys)
    assert driven.code == 0
    history = history_of(target_root)
    body = driven.account.body

    reruns = [entry for entry in history if entry["event"] == "suite-rerun-started"]
    fresh = [entry for entry in reruns if entry.get("fresh_clone")]
    assert len(reruns) > len(fresh) == 1
    suite_starts = [line for line in opening_with(body, run_display.STARTED)
                    if names(line, run_display.SUITE_STEP)]
    assert len(suite_starts) == len(fresh)
    [decided] = [entry for entry in history
                 if entry["event"].startswith("revert-check-")]
    [detail] = details(body)
    start = next(index for index, line in enumerate(body)
                 if line in opening_with(body, run_display.STARTED)
                 and names(line, WRITING))
    end = next(index for index, line in enumerate(body)
               if line in opening_with(body, run_display.PASSED)
               and names(line, WRITING))
    assert start < body.index(detail) < end
    assert decided["message"] not in driven.out


#: A message far longer than a line, as one recent run's longest was.
LONG_MESSAGE = "xyzzy " * 250


def test_a_kind_the_classification_does_not_name_is_one_line_pointing_at_the_log(
        target_root, harness, capsys):
    """Appended through the coordinator's one write path under a kind nothing
    classifies: one line, within the bound, naming the kind and pointing at
    events.log, which holds the message whole. The control is the same
    message under a kind kept off the terminal, which prints nothing."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    run_dir = run_dir_of(target_root)
    invented = "xyzzy-a-kind-nothing-classifies"
    assert invented not in run_display.SHOWN

    story_coordinator.append_event(run_dir, LONG_MESSAGE, kind="note")
    kept_off = capsys.readouterr().out
    story_coordinator.append_event(run_dir, LONG_MESSAGE, kind=invented)
    shown = capsys.readouterr().out

    assert kept_off == ""
    [line] = shown.splitlines()
    assert invented in line and run_display.EVENTS_LOG in line
    assert len(line) <= run_display.LINE_BOUND
    assert events_of(target_root)[-1].endswith(LONG_MESSAGE)


def every_field(kind: str, message: str) -> dict:
    """An entry of `kind` carrying `message` and every field a line may read."""
    return {
        "event": kind, "message": message, "stage": WRITING,
        "retry_stage": WRITING, "duration_seconds": 75.0,
        "estimate_seconds": 600.0, "sent_back_seconds": 900.0,
        "sent_back_share": 0.4, "pass_kind": run_display.PASS_RETRY,
        "pass_number": 1, "pass_allowance": 3, "to_fix": 2,
        "fresh_clone": True, "regression": True, "queued": 4, "findings": 3,
        "inspection_made": True, "abandoned": 1, "filed": 2,
        "retry_decision": "retry",
    }


#: The roles whose lines are composed from an entry's fields. A pause and a
#: stop say the entry's message whole, as the problem it is, and a hidden
#: entry says nothing.
COMPOSED = (run_display.HEADER, run_display.START, run_display.RESULT,
            run_display.DECISION, run_display.BACK, run_display.END)


def shown_alone(tmp_path: Path, entries: list[dict]) -> None:
    """Show `entries` into a fresh record of a run, and end it with the
    summary l5-run prints last."""
    run_display.forget()
    a_run_record(tmp_path)
    for entry in entries:
        run_display.show(entry)
    run_display.finish(0)


@pytest.fixture
def a_still_clock(monkeypatch):
    """The account's clock held still, and its watch on a long step never
    looking at it, so two showings of the same entries print the same."""
    monkeypatch.setattr(run_display, "clock", lambda: 1000.0)
    monkeypatch.setattr(run_display, "TICK_SECONDS", 10 ** 6)


def printed_for(tmp_path, capsys, kind: str, message: str, **fields) -> str:
    started = {"event": "workflow-started", "message": "the run started"}
    entry = {**every_field(kind, message), **fields}
    shown_alone(tmp_path, [entry] if kind == "workflow-started"
                else [started, entry])
    return CLOCK_TIME.sub("HH:MM", capsys.readouterr().out)


@pytest.mark.parametrize("kind", sorted(
    kind for kind, role in run_display.SHOWN.items() if role in COMPOSED))
def test_a_line_is_composed_from_the_entrys_kind_and_fields_and_never_its_message(
        tmp_path, capsys, a_still_clock, kind):
    """Each kind the classification composes a line for prints the same
    whatever its message says — even a message stating figures and verdicts
    of its own."""
    one = printed_for(tmp_path, capsys, kind,
                      "a regression; 9 blocking issues; retry 7 of 8; failed")
    other = printed_for(tmp_path, capsys, kind, "nothing at all")

    assert one == other
    assert conftest.has_a_header(one)


@pytest.mark.parametrize("kind, fields, other", [
    ("suite-census-completed", {"regression": True}, {"regression": False}),
    ("verification-failed", {"to_fix": 2}, {"to_fix": 5}),
    ("stage-started", {"pass_number": 1}, {"pass_number": 2}),
    ("outbox-sweep-started", {"queued": 4}, {"queued": 6}),
])
def test_the_same_kind_given_other_fields_prints_another_line(
        tmp_path, capsys, a_still_clock, kind, fields, other):
    """The control the test above needs: the fields do move the line."""
    message = "the same words both times"
    assert printed_for(tmp_path, capsys, kind, message, **fields) != \
        printed_for(tmp_path, capsys, kind, message, **other)


@pytest.mark.parametrize("kind", sorted(
    kind for kind, role in run_display.SHOWN.items()
    if role == run_display.HIDDEN))
def test_a_kind_kept_off_the_terminal_prints_nothing(tmp_path, capsys,
                                                     a_still_clock, kind):
    """Shown into a run whose header is printed, an entry of a kind the
    classification keeps off the terminal adds nothing. The control is a kind
    the classification does not name, shown the same way, which adds a line."""
    a_run_record(tmp_path)
    run_display.show({"event": "workflow-started", "message": "started"})
    run_display.show({"event": "stage-started", "message": "s", "stage": WRITING})
    capsys.readouterr()

    run_display.show(every_field(kind, LONG_MESSAGE))
    kept_off = capsys.readouterr().out
    run_display.show(every_field("xyzzy-a-kind-nothing-classifies", LONG_MESSAGE))
    unclassified = capsys.readouterr().out

    assert kept_off == ""
    assert len(unclassified.splitlines()) == 1


# ==========================================================================
# 5. The bound, and problems
# ==========================================================================


def test_no_milestone_line_is_longer_than_the_bound(target_root, harness, capsys):
    """Across a run sent back once whose revert check decided something: every
    line opening with a symbol, indented or not, keeps to the bound."""
    driven = drive(target_root, harness,
                   Runner(target_root, verdicts=[failed(retry=True), PASS],
                          governed_edit=True), capsys, summary=True)
    assert driven.code == 0
    lines = milestones(driven.out.splitlines())

    assert len(lines) > len(step_starts(history_of(target_root)))
    assert all(len(line) <= run_display.LINE_BOUND for line in lines), [
        line for line in lines if len(line) > run_display.LINE_BOUND]


def test_a_problem_is_printed_on_its_stream_opening_with_no_symbol(
        target_root, harness, capsys):
    """A branch no remote could take is said on standard error, as it always
    was, and nowhere else: opening with the branch it names rather than with
    a symbol or an indent."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    branch = state_of(target_root)["branch"]
    [unpushed] = [line for line in driven.err.splitlines() if branch in line]
    marks = {mark(meaning) for meaning in run_display.SYMBOLS}

    assert unpushed.startswith(branch)
    assert unpushed.split(" ", 1)[0] not in marks
    assert unpushed not in driven.out


def test_a_stop_is_said_whole_as_its_entrys_message(target_root, harness, capsys):
    """A run stopped on its cost ceiling: each stop entry's reason, longer
    than any milestone may be, is a line of its own exactly as the entry's
    message is — not cut, not indented, not opened with a symbol."""
    driven = drive(target_root, harness,
                   Runner(target_root, costs=[RUN_CEILING + 1]), capsys)
    assert driven.code != 0
    stops = [entry for entry in history_of(target_root)
             if run_display.SHOWN.get(entry["event"]) == run_display.STOP]

    assert stops
    for stop in stops:
        assert len(stop["message"]) > run_display.LINE_BOUND
        assert stop["message"] in driven.out.splitlines()
        assert stop["message"] not in milestones(driven.out.splitlines())


def test_a_problem_once_said_only_as_a_note_still_reaches_the_terminal_whole(
        target_root, harness, capsys):
    """The sweep that met a problem said so only in a note, which reached the
    terminal because every note was echoed. Notes are no longer shown, so the
    same line is printed whole as a problem, and is still in events.log."""
    driven = drive(target_root, harness, Runner(target_root), capsys)
    assert driven.code == 0
    summary = outbox.Summary(notes=("xyzzy the queue could not be swept",))
    said = outbox_sweep.render(summary)

    outbox_sweep._report(run_dir_of(target_root), summary)

    assert said in capsys.readouterr().out.splitlines()
    assert events_of(target_root)[-1].endswith(said)
    quiet = outbox.Summary()
    outbox_sweep._report(run_dir_of(target_root), quiet)
    assert capsys.readouterr().out == ""
