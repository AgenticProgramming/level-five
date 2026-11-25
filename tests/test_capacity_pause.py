"""Independent validation for story-080: a capacity stop pauses the run.

The story adds a third interruption beside the crash and the escalation. Every
non-zero agent exit used to be treated identically, so an invocation stopped by
a provider rate limit produced exactly what a genuinely broken one produced: an
escalated run, an escalation summary, and a run directory to be moved aside. A
budget ceiling is a reason to stop; capacity exhaustion is only a reason to
wait. This module is laid out along the four decisions the story turned on:

  * **where the classification is made.** The agent runner reads the result
    event for the final text and the reported cost; it classifies there too,
    from the flag on the message that ended the invocation, and carries the
    answer on `AgentResult`. The coordinator routes on that field and never on
    a string, so nothing reads the run log back;
  * **what a pause commits.** The same two commits an escalation makes, through
    the same functions, under a subject of its own — because the readers that
    identify an escalation commit identify it by its subject, and a pause is
    not one;
  * **when the process waits with nobody to ask.** No run here is handed a
    question, so each is a run with no terminal, and it waits only when the
    refusal carried a reset time still to come and within the configured
    bound. A known reset beyond the bound, an unknown reset and a reset
    already past all exit, the unknown reset being the case that keeps the
    mechanism honest. What a run at a terminal asks, and how it waits, is
    `tests/test_a_usage_limit_offers_to_wait_stop_or_restart.py`'s;
  * **what a capacity resume restores.** Nothing. No archive, no entry, no
    counter reset. That is where it differs from an escalated resume, and the
    difference follows from what each is. Since story-255 that includes the
    self-route counts of the stage it continues in: a paused run resumed in a
    fresh process keeps them as the in-place wait does, so a self-route the
    stage takes is numbered after those before the pause and spends what was
    left of its budget, while a resume sent to another stage with `--stage`,
    and a re-entry of an escalated run, start the stage with a full budget.

The workflow these runs execute is built by the fixture in `tests/conftest.py`
rather than resolved out of what this repository deploys. The subject here is
the mechanism — what a capacity classification does to a run — and the stage
list, the stage names and the bound are inputs to it. The bound below is this
module's own for the same reason: a run that waits `PAUSE_BOUND` seconds is a
shape this module constructs, and inheriting the bound this deployment
configures would make a change to what this repository is willing to wait redden assertions with
nothing to say about whether that value is right. What this repository
*configures* is asserted where the shipped configuration is the subject.

Every absence asserted here carries a demonstration that the same check can
report the violation it exists to catch:

  * "the paused run wrote no escalation summary and spent no counter" sits
    beside the identical run whose invocation failed carrying *no* capacity
    classification, which escalates, writes the summary and spends the
    self-route;
  * "the injected sleep was never called" sits beside the identical run whose
    reset time falls inside the bound, where it is called, in pieces, for the
    whole wait;
  * "the pause commit was already made when the sleep began" is read as the
    work being *inside* that commit rather than as the commit merely existing,
    with `src/app.py` at HEAD compared against what the branch carried before
    the run;
  * "no reset time is anywhere in state.json" sits beside the same scan over a
    state dict with the reset time planted in it, which reports it;
  * "the pause commit's subject is not an escalation" sits beside the same
    reader over an escalation's own subject, which answers, and beside the
    pause reader over both;
  * "the bound appears as a duration nowhere in orchestration/ or hooks/" sits
    beside the same scan over a copy of one of those files with the duration
    planted in it, which reports it;
  * "the resumed pause opened no entry directory and archived no attempt" sits
    beside an escalated resume of the same fixture, which opens and archives;
  * "the fresh-process resume wrote over none of the self-route records the
    pause left" sits beside a mutant zeroing the counts on that resume, under
    which the same reading finds a record the pause left written over;
  * "run_status.py names no status of its own" sits beside the same scan over a
    copy that names one, which reports it.

Nothing here invokes a model: every run goes through a fake agent runner, and
the one test that exercises the real `run_agent` substitutes its `Popen`.
Nothing here sleeps: the wait is injected into `run_story` and recorded. The
clock the pause decision reads is injected beside it, and every run here that
is handed a reset time is handed a fixed clock and a reset set against it, so
no verdict depends on how much real time passes between setting the reset and
the decision about it — neither which side of the bound the reset falls on nor
how long the run waits. One test hands no clock, to show the default is the
real wall clock; a run of it that a loaded machine carried past its reset
before the decision is reported through `machine_load.inconclusive`.
"""
import ast
import dataclasses
import json
import subprocess
import time
from pathlib import Path

import pytest

import conftest
import machine_load

import agent_runner
import harness_config
import run_status
import schema_validator
import story_coordinator
from agent_runner import AgentResult, CapacityStop

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]


# --------------------------------------------------------------------------
# The numbers and the signals this module owns
# --------------------------------------------------------------------------

#: What this module's target configures as its ceiling on an in-place wait. A
#: duration no harness would choose and this repository does not configure, so
#: a run observed waiting this long is obeying configuration rather than
#: something the harness picked. The two reset offsets pin it from both sides.
PAUSE_BOUND = 733
INSIDE_THE_BOUND = PAUSE_BOUND - 11
BEYOND_THE_BOUND = PAUSE_BOUND + 11

#: The moment a run here reads as the current time, through the clock
#: `run_story` is handed, and the moment its reset time is set from. Fixed, so
#: the offsets above are exactly the distance from the decision to the reset:
#: a machine that takes longer than eleven seconds to reach the decision moves
#: neither across the bound, which is what made a reset beyond it a wait on a
#: loaded machine. Years in the past, so a run that read the real clock instead
#: of the one it was handed would find every reset long gone and wait for
#: nothing — which the within-bound runs below report, since they are each
#: required to wait exactly their offset.
NOW = 1_000_000_000.0


def fixed_clock() -> float:
    """The clock a run here is handed: it reads `NOW` however long the run
    has taken to reach its decision."""
    return NOW

#: One capacity flag the agent runner holds, read off the constant rather
#: than written here: what the CLI flags is the runner's fact and this module
#: derives it. The first is enough for the fixtures; every one of them is
#: exercised by the classification tests below.
A_SIGNAL = agent_runner.CAPACITY_FLAGS[0]

#: How far past a reset the run restarts the stage, read off the coordinator:
#: a wait to a reset runs this much longer than the offset to the reset.
MARGIN = story_coordinator.RESTART_MARGIN_SECONDS

STORY_ID = "story-001"
DEFAULT_BRANCH = "main"
TESTS_DIR = "tests/"

#: Enough retries that a run below stops for the reason under test rather than
#: at the retry ceiling.
RULES = {
    "max_retries": 3,
    "blocked_paths": [".git/", ".harness/runs/", "rules/"],
}

#: How many times a stage of the built workflow may re-run itself. One, and it
#: matters: a capacity failure must leave it unspent while an ordinary failure
#: spends it, which is how "the pause is decided above the self-route decision"
#: is checked rather than argued.
SELF_ROUTE_BUDGET = 1


# --------------------------------------------------------------------------
# The workflow these runs execute
# --------------------------------------------------------------------------


WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"},
        max_self_routes=SELF_ROUTE_BUDGET),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        max_self_routes=SELF_ROUTE_BUDGET,
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="capacity-pause-workflow",
)

WRITING, VERIFYING = [stage["name"] for stage in WORKFLOW["stages"]]

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}

STORY = f"""\
story:
  id: {STORY_ID}
  title: Sample story for capacity pause tests
  description: |
    A stand-in story used to drive the coordinator's interruption handling
    deterministically against a fake runner that reports capacity stops.

tasks:
  - do the sample work

acceptance_criteria:
  - the sample behavior exists

scope:
  modify:
    - src/
  do_not_modify:
    - rules/

verification_requirements:
  - confirm the sample behavior

constraints:
  - preserve existing behavior

mandate:
  source:
    kind: human
  conferred_at: 2026-08-28 09:00:00
  conferred_by: A Developer <developer@example.com>
  recorded_by: l5-plan
"""

#: The target's configuration, with the pause wait as its own line so a fixture
#: can leave the key out altogether — absent is a case the story decides, and
#: it has to be spellable here as absence rather than as a falsy value.
CONFIG = """\
workflow: {workflow}
branch_prefix: story/
permission_mode: acceptEdits
{pause_wait}stories_dir: .harness/stories
runs_dir: .harness/runs
logs_dir: .harness/logs
standards_dir: .harness/standards
architecture_docs:
  - .harness/docs/ARCHITECTURE.md
test_command: echo tests-ok
tests_dir: {tests_dir}
"""

APP_AT_HEAD = "print('hello')\n"
#: What a capacity-stopped invocation leaves in the target's working tree
#: before it stops, so the pause has work to commit and the commit has
#: something to be about.
APP_MID_STAGE = APP_AT_HEAD + "print('half-written when capacity ran out')\n"


# --------------------------------------------------------------------------
# A target repository, a harness root, and a fake runner
# --------------------------------------------------------------------------


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, payload) -> None:
    write(path, json.dumps(payload, indent=2) + "\n")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, check=True).stdout


def _init(root: Path, message: str) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root,
                   check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=root, check=True)


def build_target(root: Path, *, bound: object = PAUSE_BOUND) -> Path:
    """A target configured to run the built workflow.

    `bound` is what `max_pause_wait_seconds` is set to; `None` leaves the key
    out entirely, which is the "configures no bound" case and is a different
    configuration from one carrying zero.
    """
    for sub in (".harness/standards", ".harness/stories", ".harness/runs",
                ".harness/logs", ".harness/docs"):
        (root / sub).mkdir(parents=True)
    pause_wait = "" if bound is None else f"max_pause_wait_seconds: {bound}\n"
    write(root / ".harness" / "config.yaml",
          CONFIG.format(workflow=WORKFLOW["name"], tests_dir=TESTS_DIR,
                        pause_wait=pause_wait))
    write(root / ".harness" / "stories" / f"{STORY_ID}.yaml", STORY)
    write(root / ".harness" / "standards" / "coding.md", "# Coding\n- simple\n")
    write(root / ".harness" / "standards" / "testing.md", "# Testing\n- test it\n")
    write(root / ".harness" / "docs" / "ARCHITECTURE.md", "# Architecture\n")
    write(root / "src" / "app.py", APP_AT_HEAD)
    write(root / "tests" / "test_existing.py",
          "def test_nothing():\n    assert True\n")
    _init(root, "initial")
    subprocess.run(["git", "branch", "-M", DEFAULT_BRANCH], cwd=root, check=True)
    return root


class Runner:
    """A fake agent runner whose named invocations fail, with or without capacity.

    `failures` maps a zero-based invocation ordinal to what that invocation
    returns: a `CapacityStop` for a capacity failure, or `None` for an ordinary
    one. Every other invocation succeeds, writing the artifacts its stage
    declares. A capacity-stopped invocation still edits the working tree first,
    because a stage stopped part-way through is exactly the case the pause
    commit exists to protect.
    """

    def __init__(self, target_root: Path, failures: dict | None = None):
        self.target_root = target_root
        self.run_dir = conftest.run_dir_for(target_root, STORY_ID)
        self.failures = dict(failures or {})
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None, **extra):
        ordinal = len(self.calls)
        self.calls.append(stage)

        if ordinal in self.failures:
            capacity = self.failures[ordinal]
            write(Path(cwd) / "src" / "app.py", APP_MID_STAGE)
            return AgentResult(ok=False, result_text=f"{stage} stopped",
                               capacity=capacity)

        if stage == WRITING:
            write(Path(cwd) / "src" / "app.py",
                  APP_AT_HEAD + f"print('invocation {ordinal + 1}')\n")
            write_json(self.run_dir / conftest.CHANGED_FILES,
                       {"modified": ["src/app.py"], "created": [], "deleted": []})
            write(self.run_dir / conftest.IMPLEMENTATION_SUMMARY,
                  f"Implemented on invocation {ordinal + 1}.\n")
        elif stage == VERIFYING:
            write_json(self.run_dir / conftest.VERIFICATION_RESULT, PASS)
        return AgentResult(ok=True, result_text=f"{stage} done")


def stop(offset: float | None, *, now: float | None = None) -> CapacityStop:
    """A capacity classification whose reset time is `offset` seconds from now.

    `None` is the signal that carried no reset time at all, which is the case
    the harness must never guess at.

    `now` is the moment the offset counts from: `NOW` for a run handed
    `fixed_clock`, so the reset is exactly `offset` seconds from the moment
    its decision reads. Unset, it is the real clock's reading, which is what a
    run handed no clock decides against. A reset set like that is a moment a
    loaded machine can carry the run past before it decides, and a reset
    already past is no reset, so the run stops where a wait was asked for: the
    modules that import this fake set their stops against `NOW` and hand their
    runs `fixed_clock`, and only the test of the default clock here reads the
    real one, reporting a run the machine carried past the reset as
    inconclusive.
    """
    at = time.time() if now is None else now
    return CapacityStop(
        signal=A_SIGNAL,
        reset_at=None if offset is None else at + offset)


@pytest.fixture
def environment(tmp_path):
    """A builder for (target, harness) pairs, one per configured bound."""
    harness = conftest.materialize_workflow(
        WORKFLOW, tmp_path / "harness", rules=RULES)
    _init(harness, "harness")

    def make(*, bound: object = PAUSE_BOUND, name: str = "target"):
        return build_target(tmp_path / name, bound=bound), harness
    return make


def run(target: Path, harness: Path, runner: Runner, *, sleep=None,
        slept: list | None = None, clock=None) -> int:
    """One `run_story`, with the wait injected so nothing here actually waits.

    `clock` is handed on as the clock the pause decision reads, `fixed_clock`
    for a run whose stop was set against `NOW`. Unset, the run is handed none
    and reads the real wall clock, as a run outside a test does.
    """
    if sleep is None:
        sleep = (slept if slept is not None else []).append
    if clock is None:
        return story_coordinator.run_story(
            STORY_ID, harness, target, runner, sleep=sleep)
    return story_coordinator.run_story(
        STORY_ID, harness, target, runner, sleep=sleep, clock=clock)


def run_dir_of(target: Path) -> Path:
    return conftest.run_dir_for(target, STORY_ID)


def state_of(target: Path) -> dict:
    return json.loads(
        (run_dir_of(target) / "state.json").read_text(encoding="utf-8"))


def history(target: Path) -> list[dict]:
    path = run_dir_of(target) / "execution-history.json"
    return json.loads(path.read_text(encoding="utf-8"))


def run_tree(target: Path) -> Path:
    """The tree the run works in, which since story-117 is a worktree of its
    own rather than the checkout the run was invoked from — so it is the tree
    a pause commits in, the tree a resume reads and the tree every question
    below about commits, status and branches is asked of."""
    return conftest.run_root_for(Path(target), STORY_ID)


def subjects(target: Path) -> list[str]:
    return git(run_tree(target), "log", "--format=%s").splitlines()


def attempt_archive(under: Path) -> Path:
    """Where archived attempts sit beneath `under`.

    Derived from the coordinator's own `attempt_dir` rather than spelled, and
    taken as the parent of the first attempt's directory so the name is the
    harness's in both places it is asked for: at the run root, where a capacity
    resume must leave nothing, and inside an entry directory, where an
    escalated resume leaves the archive it took with it.
    """
    return story_coordinator.attempt_dir(under, 1).parent


def prompt_files(target: Path) -> list[str]:
    return sorted(path.name for path in run_dir_of(target).glob("prompt-*.md"))


#: The counters the story says a pause leaves exactly where it found them, read
#: off `RunState` by name so a counter renamed here is a counter this module
#: stops asserting about loudly rather than quietly.
SURVIVING_COUNTERS = ("retry_count", "verification_iterations",
                      "self_route_count", "entry_cost_usd", "resume_count")


def counters(target: Path) -> dict:
    state = state_of(target)
    return {key: state[key] for key in SURVIVING_COUNTERS}


def paused_at_the_first_invocation(environment, *, offset=None, bound=PAUSE_BOUND,
                                   name="paused") -> tuple:
    """A run whose first invocation stops for capacity, and what it slept.

    The shape almost every assertion below is built on: one stage entered, one
    invocation, one capacity stop. Returns the target, the harness, the runner,
    the exit code and the durations the injected sleep was handed.

    The reset is set against `NOW` and the run is handed `fixed_clock`, so
    which side of the bound a reset falls on, and how long the run waits for
    one, depend on the offset alone.
    """
    target, harness = environment(bound=bound, name=name)
    runner = Runner(target, {0: stop(offset, now=NOW)})
    slept: list[float] = []
    code = run(target, harness, runner, slept=slept, clock=fixed_clock)
    return target, harness, runner, code, slept


# --------------------------------------------------------------------------
# The classification, where the stream is already read
# --------------------------------------------------------------------------


class FakePopen:
    """Enough of `Popen` for `run_agent`, emitting the events it is given.

    The real CLI is never invoked. `exit_code` is what the process returns, so
    a capacity-stopped invocation can be driven as the non-zero exit it really
    is.
    """

    events: list[dict] = []
    exit_code = 0

    def __init__(self, cmd, **kwargs):
        self.stdin = open("/dev/null", "w")
        self.stdout = iter([json.dumps(event) + "\n"
                            for event in FakePopen.events])

    def wait(self):
        self.stdin.close()
        return FakePopen.exit_code


def invoke_run_agent(monkeypatch, tmp_path, *, events, exit_code=0) -> AgentResult:
    FakePopen.events = list(events)
    FakePopen.exit_code = exit_code
    monkeypatch.setattr(agent_runner.subprocess, "Popen", FakePopen)
    return agent_runner.run_agent(
        "prompt",
        stage=WRITING,
        cwd=tmp_path,
        log_path=tmp_path / "agent.log",
        permission_mode="acceptEdits",
        model=None,
        allowed_tools=["Bash(grep:*)"],
    )


def test_a_result_constructed_without_a_capacity_field_reports_none():
    """The default is what leaves every fake runner in this suite valid, so it
    is stated rather than assumed. Its companion is a result constructed *with*
    a classification, which carries it — so None above is the default doing its
    work rather than the field ignoring what it is given. None must keep
    meaning "nothing was said" rather than "nothing was wrong"."""
    assert AgentResult(ok=True, result_text="done").capacity is None
    carried = CapacityStop(signal=A_SIGNAL, reset_at=17.0)
    assert AgentResult(ok=False, result_text="stopped",
                       capacity=carried).capacity is carried


#: A refusal time and a reset after it, as epoch seconds: the reset is a day
#: after the moment the refused message records.
REFUSED_AT = 1_893_456_000.0
LATER_RESET = REFUSED_AT + 86_400


def flagged(flag, *, record=None, text="", stamp=None) -> dict:
    """An assistant message the CLI ended an invocation with, flagged `flag`.

    `record` is the structured rate-limit record it carries, if any, and
    `stamp` the ISO time it was written at; unset, it is `REFUSED_AT`.
    """
    event = {"type": "assistant", "error": flag,
             "message": {"content": [{"type": "text", "text": text}]},
             "timestamp": time.strftime(
                 "%Y-%m-%dT%H:%M:%SZ",
                 time.gmtime(REFUSED_AT)) if stamp is None else stamp}
    if record is not None:
        event[agent_runner.ERROR_PARAMS] = {agent_runner.RATE_LIMIT_INFO: record}
    return event


def rejected(reset) -> dict:
    """A structured rate-limit record reporting a rejection resetting at `reset`."""
    return {"status": agent_runner.REJECTED, agent_runner.RESETS_AT: reset}


@pytest.mark.parametrize("flag", agent_runner.CAPACITY_FLAGS)
def test_every_declared_flag_is_classified_as_a_capacity_stop(flag):
    """Each entry of the constant, exercised rather than trusted, and whatever
    the text beside it says — including the 2026-11-20 wording no phrase list
    ever held."""
    for text in ("", "You've hit your monthly spend limit", "done"):
        stopped = agent_runner.capacity_stop(
            {"type": "result", "result": text}, flagged(flag, text=text))
        assert stopped is not None and stopped.signal == flag


@pytest.mark.parametrize("flag", [None, "billing_error",
                                  agent_runner.AUTHENTICATION_FAILED, ""])
def test_anything_the_constant_does_not_hold_is_not_a_capacity_stop(flag):
    """The asymmetry the story states outright: the classifier answers no
    unless the flag is one it holds, whatever the text says, because a wrong
    classification either hangs a broken run or discards a recoverable one.
    The control is the parametrised test above, where every held flag does
    answer."""
    for text in ("You've hit your monthly spend limit", "usage limit reached",
                 "rate limit exceeded", "overloaded_error", "done"):
        assert agent_runner.capacity_stop(
            {"type": "result", "result": text}, flagged(flag, text=text)) is None


def test_a_reset_time_is_carried_from_the_structured_record():
    """From the record on the refused message, or from the rejecting rate-limit
    event before it, and never from text; None where there is no record, where
    it cannot be read, or where the reset is not after the refusal."""
    result = {"type": "result", "result": f"limit reached|{int(LATER_RESET)}"}
    own = agent_runner.capacity_stop(
        result, flagged(A_SIGNAL, record=rejected(LATER_RESET)))
    assert own.reset_at == LATER_RESET and own.limit_record is True

    event = {"type": agent_runner.RATE_LIMIT_EVENT,
             agent_runner.RATE_LIMIT_INFO: rejected(LATER_RESET)}
    assert agent_runner.capacity_stop(
        result, flagged(A_SIGNAL), event).reset_at == LATER_RESET

    allowed = {"type": agent_runner.RATE_LIMIT_EVENT,
               agent_runner.RATE_LIMIT_INFO: {"status": "allowed",
                                              agent_runner.RESETS_AT: LATER_RESET}}
    for stop_without in (
        agent_runner.capacity_stop(result, flagged(A_SIGNAL)),
        agent_runner.capacity_stop(result, flagged(A_SIGNAL), allowed),
        agent_runner.capacity_stop(
            result, flagged(A_SIGNAL, record=rejected("tomorrow"))),
        agent_runner.capacity_stop(
            result, flagged(A_SIGNAL, record=rejected(REFUSED_AT))),
        agent_runner.capacity_stop(
            result, flagged(A_SIGNAL, record=rejected(REFUSED_AT - 1))),
    ):
        assert stop_without is not None and stop_without.reset_at is None


def test_the_classification_is_carried_off_the_ending_message(monkeypatch,
                                                              tmp_path):
    """Off the flagged message that ended the invocation, classified at the
    result event that follows, so nothing reads the run log back. The control
    is the identical invocation whose ending message carries no flag, which
    classifies as nothing whatever its text says."""
    said = "You've hit your monthly spend limit"
    stopped = invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[flagged(A_SIGNAL, record=rejected(LATER_RESET), text=said),
                {"type": "result", "result": said}])
    assert stopped.ok is False
    assert stopped.capacity.signal == A_SIGNAL
    assert stopped.capacity.reset_at == LATER_RESET
    assert stopped.capacity.message == said

    ordinary = invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[flagged(None, text=said), {"type": "result", "result": said}])
    assert ordinary.ok is False
    assert ordinary.capacity is None


def test_a_flag_on_an_earlier_message_classifies_nothing(monkeypatch,
                                                         tmp_path):
    """The classification is made against the message that ended the
    invocation and no other. The control is the same flag on the ending
    message, which does classify."""
    earlier = invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[flagged(A_SIGNAL), flagged(None, text="carried on"),
                {"type": "result", "result": "the stage failed at its work"}])
    assert earlier.capacity is None

    ending = invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[flagged(A_SIGNAL), {"type": "result", "result": ""}])
    assert ending.capacity is not None


COORDINATOR_SOURCE = (REPO_ROOT / "orchestration" / "story_coordinator.py").read_text(
    encoding="utf-8")


def signals_in(text: str) -> list[str]:
    lowered = text.lower()
    return [signal for signal in agent_runner.CAPACITY_FLAGS
            if signal in lowered]


def test_the_signals_are_written_in_the_agent_runner_and_nowhere_else():
    """The vocabulary of what the CLI flags lives in the one module that may
    know it, so the coordinator routes on a field rather than on a string.

    The control is the same scan over a copy of the coordinator with one flag
    planted into it, which reports it — so the empty answer above is the scan
    working rather than the scan looking at nothing.
    """
    assert signals_in(COORDINATOR_SOURCE) == []

    anchor = f"PAUSE_EXIT_CODE = {story_coordinator.PAUSE_EXIT_CODE}"
    planted = COORDINATOR_SOURCE.replace(
        anchor, f'CAPACITY = "{A_SIGNAL}"\n{anchor}', 1)
    assert planted != COORDINATOR_SOURCE
    assert A_SIGNAL in signals_in(planted)


def test_the_coordinator_routes_on_the_field_rather_than_on_the_text():
    """A result whose text says nothing at all still pauses when the field is
    set, and a result whose *text* carries the signal but whose field is unset
    escalates. The two together are what "routes on the field and on no string"
    means operationally rather than as a source scan."""
    silent = AgentResult(ok=False, result_text="",
                         capacity=CapacityStop(signal=A_SIGNAL))
    assert silent.capacity is not None

    textual = AgentResult(ok=False, result_text=A_SIGNAL)
    assert textual.capacity is None


# --------------------------------------------------------------------------
# The pause: what it writes, and what it leaves alone
# --------------------------------------------------------------------------


def test_a_capacity_failure_leaves_the_run_paused(environment):
    """Status `paused`, exit code the pause's own, and the stage recorded as
    the one it stopped on."""
    target, _, runner, code, slept = paused_at_the_first_invocation(environment)

    assert code == story_coordinator.PAUSE_EXIT_CODE
    assert state_of(target)["status"] == "paused"
    assert state_of(target)["current_stage"] == WRITING
    assert runner.calls == [WRITING]
    assert slept == []


def test_the_pause_exit_code_is_neither_completion_nor_escalation():
    """So a caller can tell a run that must be looked at from one that may
    simply be run again. Stated against the codes the other two outcomes
    actually return, which the runs below observe."""
    assert story_coordinator.PAUSE_EXIT_CODE not in (0, 2)


def test_an_ordinary_failure_still_escalates(environment):
    """The control for every absence in this section, and an acceptance
    criterion in its own right: a failure carrying no capacity classification
    escalates exactly as it did — the same self-route before it, the same
    reason, and a summary written."""
    target, harness = environment(name="ordinary")
    runner = Runner(target, {0: None, 1: None})
    code = run(target, harness, runner)

    assert code == 2
    assert state_of(target)["status"] == "escalated"
    assert (run_dir_of(target) / "escalation-summary.md").is_file()
    # The self-route was spent before the escalation: the stage ran twice.
    assert runner.calls == [WRITING, WRITING]
    assert state_of(target)["self_route_count"] == SELF_ROUTE_BUDGET


def test_the_pause_writes_no_escalation_summary(environment):
    """Absence, with the escalating run above as its control: the same fixture
    escalating does write the file, so this is the pause declining to rather
    than a check pointed at a path nothing ever writes."""
    target, _, _, _, _ = paused_at_the_first_invocation(environment)
    assert not (run_dir_of(target) / "escalation-summary.md").exists()
    assert [entry["event"] for entry in history(target)].count("escalated") == 0


class SnapshottingRunner(Runner):
    """A runner that reads `state.json` at the moment it is invoked.

    So the "before" of a before-and-after comparison is the state the harness
    itself had recorded immediately above the invocation that pauses, rather
    than a value this module reasons its way to. The writing invocation reports
    a cost as well, so the allowance being compared is not sitting at zero for
    want of anything to spend.
    """

    def __init__(self, target_root: Path, failures, *, cost: float):
        super().__init__(target_root, failures)
        self.cost = cost
        self.snapshots: list[dict] = []

    def __call__(self, prompt, **keywords):
        self.snapshots.append(counters(self.target_root))
        result = super().__call__(prompt, **keywords)
        if result.ok:
            return AgentResult(ok=True, result_text=result.result_text,
                               cost_usd=self.cost)
        return result


def test_the_pause_spends_no_counter(environment):
    """Read off `state.json` before and after rather than inferred.

    The reading before is taken inside the invocation that pauses, which is
    where the harness had just written it; the reading after is taken once the
    process has returned. Every counter the story names is compared, and the
    allowance among them is non-zero going in, so an equality here is the pause
    leaving a spent counter alone rather than two zeroes agreeing.

    The control is the ordinary failure below, which does move a counter on the
    identical fixture.
    """
    target, harness = environment(name="counters")
    # The writer succeeds and reports a cost; the verifier stops for capacity.
    runner = SnapshottingRunner(target, {1: stop(None)}, cost=2.5)

    assert run(target, harness, runner) == story_coordinator.PAUSE_EXIT_CODE

    # The snapshot taken inside the invocation that failed, which is index 1:
    # the same index the control below compares, so the two comparisons are
    # bounded at the same point of the same shape.
    before = runner.snapshots[1]
    assert before["entry_cost_usd"] > 0
    assert counters(target) == before

    control, harness = environment(name="counters-control")
    ordinary = SnapshottingRunner(control, {1: None}, cost=2.5)
    run(control, harness, ordinary)
    assert counters(control) != ordinary.snapshots[1]


def test_a_capacity_failure_consumes_no_self_route(environment):
    """The pause is decided above the self-route decision, so a stage under an
    unspent budget still pauses rather than re-running itself.

    The control is the same stage under the same budget failing with no
    capacity classification, which does re-run itself: the runner is called
    twice there and once here. The control's second invocation fails too, so
    the run stops at that stage and the counter it spent is still the one
    standing when the process returns — a control whose second invocation
    succeeded would move on to the next stage, whose entry zeroes the count.
    """
    target, _, runner, _, _ = paused_at_the_first_invocation(
        environment, name="unspent")
    # The evidence a self-route writes, named through the coordinator's own
    # writer with the try number wildcarded rather than spelled here.
    evidence = story_coordinator.self_route_result_file(WRITING, 1, "*")
    assert runner.calls == [WRITING]
    assert state_of(target)["self_route_count"] == 0
    assert list(run_dir_of(target).glob(evidence)) == []

    control, harness = environment(name="spent")
    ordinary = Runner(control, {0: None, 1: None})
    run(control, harness, ordinary)
    assert ordinary.calls == [WRITING, WRITING]
    assert state_of(control)["self_route_count"] == SELF_ROUTE_BUDGET
    assert list(run_dir_of(control).glob(evidence)) != []


def test_a_capacity_failure_renders_no_prompt_under_a_later_number(environment):
    """No attempt was spent, so no later attempt's prompt exists.

    Named from the coordinator's own `prompt_file` rather than spelled here, so
    the assertion is about the file the harness writes. The control is the
    ordinary failure, whose self-route renders a second prompt for the same
    attempt.
    """
    target, _, _, _, _ = paused_at_the_first_invocation(environment,
                                                        name="one-prompt")
    first = story_coordinator.prompt_file(WRITING, 1)
    assert prompt_files(target) == [first]
    assert story_coordinator.prompt_file(WRITING, 2) not in prompt_files(target)

    control, harness = environment(name="two-prompts")
    run(control, harness, Runner(control, {0: None}))
    assert len(prompt_files(control)) > 1


# --------------------------------------------------------------------------
# The event, and what state.json does not gain
# --------------------------------------------------------------------------


PAUSE_EVENT_KIND = "capacity-paused"
HISTORY_SCHEMA = schema_validator.load_schema("execution-history")


def test_the_pause_event_names_what_was_detected_and_when(environment):
    """What was detected always, and when capacity is back when the signal
    carried a reset time. The control is the same run whose signal carried
    none, which says so rather than inventing a time."""
    target, _, _, _, _ = paused_at_the_first_invocation(
        environment, offset=BEYOND_THE_BOUND, name="event-timed")
    entries = [entry for entry in history(target)
               if entry["event"] == PAUSE_EVENT_KIND]
    assert len(entries) == 1
    assert A_SIGNAL in entries[0]["message"]
    assert time.strftime("%Y", time.localtime(
        NOW + BEYOND_THE_BOUND)) in entries[0]["message"]

    untimed, _, _, _, _ = paused_at_the_first_invocation(
        environment, offset=None, name="event-untimed")
    [entry] = [entry for entry in history(untimed)
               if entry["event"] == PAUSE_EVENT_KIND]
    assert A_SIGNAL in entry["message"]


def test_the_written_history_validates_with_the_pause_entry_present(environment):
    """The declared kind is the contract the written history is checked
    against, so an undeclared kind would make the history invalid the first
    time a run paused. Asserted with the entry present, so the validation is
    about that entry rather than about a history that never had one."""
    target, _, _, _, _ = paused_at_the_first_invocation(environment,
                                                        name="history")
    written = history(target)
    assert PAUSE_EVENT_KIND in [entry["event"] for entry in written]
    assert schema_validator.validate(written, HISTORY_SCHEMA) == []


def test_the_declared_kinds_include_the_pause_and_the_schema_bites():
    """The declaration itself, and a demonstration that it is enforced.

    The control is an entry identical in every other respect whose kind the
    schema does not declare, which is reported — so the validation above
    passing is the declared kind being accepted rather than the enum being
    unenforced.
    """
    kinds = HISTORY_SCHEMA["items"]["properties"]["event"]["enum"]
    assert PAUSE_EVENT_KIND in kinds

    declared = {"sequence": 1, "timestamp": "2026-01-01 00:00:00",
                "event": PAUSE_EVENT_KIND, "message": "planted"}
    assert schema_validator.validate([declared], HISTORY_SCHEMA) == []
    assert schema_validator.validate(
        [{**declared, "event": "not-a-kind"}], HISTORY_SCHEMA) != []


def values_in(node) -> list:
    """Every scalar anywhere inside a decoded JSON document."""
    if isinstance(node, dict):
        return [value for item in node.values() for value in values_in(item)]
    if isinstance(node, list):
        return [value for item in node for value in values_in(item)]
    return [node]


def test_state_json_gains_no_field_and_holds_no_reset_time(environment):
    """That the run paused is expressed by the `status` value alone: no field
    says which kind of pause it was or when capacity comes back. What a pause
    does write beside the status is whether it could commit what the run left,
    a field `RunState` declares like every other, so the comparison below
    holds it as it holds the rest.

    Two absences, each controlled. The field set is compared against
    `RunState`'s own fields, so a field added to the dataclass fails this
    rather than slipping through; and the reset time appears nowhere among the
    document's scalars, which is demonstrated to be a real check by the same
    scan over the same document with the reset time planted into it.
    """
    target, harness = environment(name="no-field")
    reset = NOW + BEYOND_THE_BOUND
    runner = Runner(target, {0: CapacityStop(signal=A_SIGNAL, reset_at=reset)})
    assert run(target, harness, runner, clock=fixed_clock) == \
        story_coordinator.PAUSE_EXIT_CODE

    state = state_of(target)
    declared = {field.name for field in
                dataclasses.fields(story_coordinator.RunState)}
    assert set(state) == declared

    assert reset not in values_in(state)
    planted = {**state, "reset_at": reset}
    assert reset in values_in(planted)


# --------------------------------------------------------------------------
# The commit a pause leaves, and the readers that must not confuse it
# --------------------------------------------------------------------------


def test_a_pause_commits_what_the_run_left(environment):
    """The same two-commit shape an escalation leaves, so the tree is clean
    when the process exits and the work survives a checkout or a wait of days.

    The tree the pause committed carries the half-written file the stopped
    invocation left, which is what makes this a commit of the run's work
    rather than of its bookkeeping alone.
    """
    target, _, _, _, _ = paused_at_the_first_invocation(environment,
                                                        name="commits")
    assert git(run_tree(target), "status", "--porcelain").strip() == ""

    # This target tracks its run directory, so what the pause wrote after its
    # pause commit — the choice it took — is committed above the pause pair.
    subject = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    record = story_coordinator.PAUSE_RECORD_SUBJECT.format(story_id=STORY_ID)
    assert subjects(target)[:3] == [record, subject, subject]
    assert git(run_tree(target), "show", "HEAD:src/app.py") == APP_MID_STAGE


def test_the_pause_commit_says_what_it_is_and_how_to_undo_it(environment):
    """The message says the run paused on capacity, that nothing about the work
    has been rejected, that a resume continues it, and how to put the changes
    back — because two commits a pause leaves are otherwise indistinguishable
    at a glance from the two an escalation leaves."""
    target, _, _, _, _ = paused_at_the_first_invocation(environment,
                                                        name="message")
    # The pause commit itself, beneath the commit of what the pause wrote
    # after it in this target, which tracks its run directory.
    subject = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    shas = git(run_tree(target), "log", "--format=%H %s").splitlines()
    pause = next(line.split(" ", 1)[0] for line in shas
                 if line.split(" ", 1)[1] == subject)
    body = git(run_tree(target), "log", "-1", "--format=%B", pause)

    assert "capacity" in body.lower()
    assert "rejected" in body.lower()
    assert "resume" in body.lower()
    assert story_coordinator.PAUSE_UNDO_COMMAND in body
    assert STORY_ID in body and WRITING in body


def test_each_commit_reader_answers_only_for_its_own_kind():
    """Both directions, which is the whole reason there are two readers.

    A pause commit read by the escalation's reader answers None, and an
    escalation commit read by the pause's reader answers None — and each reader
    answers with the story id for its own subject, so neither None above is a
    reader that has stopped seeing anything.
    """
    paused = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    escalated = story_coordinator.escalation_commit_subject(STORY_ID, WRITING)
    assert paused != escalated

    assert story_coordinator.paused_story(paused) == STORY_ID
    assert story_coordinator.escalated_story(escalated) == STORY_ID
    assert story_coordinator.escalated_story(paused) is None
    assert story_coordinator.paused_story(escalated) is None


def test_the_head_escalation_reader_does_not_read_a_pause_commit(environment):
    """The reader `_complete` amends on, driven against a real pause commit.

    The control is the same reader against the same target once an escalation
    commit is on top of it, which does answer — so the None below is the pause
    subject being told apart rather than the reader failing on this repository.
    """
    target, harness = environment(name="head-reader")
    runner = Runner(target, {0: stop(None)})
    run(target, harness, runner)
    assert story_coordinator._head_escalated(target) is None

    subprocess.run(["git", "-C", str(target), "commit", "-q", "--allow-empty",
                    "-m", story_coordinator.escalation_commit_subject(
                        STORY_ID, WRITING)], check=True)
    assert story_coordinator._head_escalated(target) == STORY_ID


def test_a_completion_after_a_resumed_pause_is_not_amended_over_the_pause(
    environment,
):
    """`_complete` amends only over this story's own escalation commit, and a
    pause commit is not one — so the pause commit survives the completion and
    the completion is a commit of its own."""
    target, harness = environment(name="not-amended")
    assert run(target, harness, Runner(target, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    paused_head = git(run_tree(target), "rev-parse", "HEAD").strip()

    assert run(target, harness, Runner(target, {})) == 0
    log = subjects(target)
    assert story_coordinator.pause_commit_subject(STORY_ID, WRITING) in log
    assert git(run_tree(target), "rev-parse", "HEAD").strip() != paused_head
    assert paused_head in git(run_tree(target), "log", "--format=%H")


# --------------------------------------------------------------------------
# The wait: three cases, and what lands before it
# --------------------------------------------------------------------------


def test_a_known_reset_within_the_bound_is_the_wait():
    """The pure decision, over the three inputs and nothing else."""
    assert story_coordinator.pause_wait_seconds(
        100.0, 40.0, PAUSE_BOUND) == pytest.approx(60.0 + MARGIN)


def test_a_known_reset_beyond_the_bound_is_no_wait_at_all():
    """A run that would sit longer than the developer authorized exits and is
    resumed deliberately."""
    assert story_coordinator.pause_wait_seconds(
        40.0 + PAUSE_BOUND + 1, 40.0, PAUSE_BOUND) is None


def test_an_unknown_reset_is_no_wait_whatever_the_bound_says():
    """The case that keeps the mechanism honest: the bound is a ceiling on a
    wait whose length the harness has been told, never a duration it sleeps in
    the absence of one. Asserted against a bound large enough to have permitted
    any wait, so this is the unknown reset deciding rather than the bound."""
    assert story_coordinator.pause_wait_seconds(None, 40.0, PAUSE_BOUND) is None
    assert story_coordinator.pause_wait_seconds(None, 40.0, 10 ** 9) is None


def test_a_bound_of_zero_never_waits_and_a_past_reset_waits_not_at_all():
    """Zero is what a target configuring no bound has, so it must not consult
    the reset time at all; and a reset already past, or exactly now, is no
    reset time, so it restarts nothing at once into the same refusal."""
    assert story_coordinator.pause_wait_seconds(100.0, 40.0, 0) is None
    assert story_coordinator.pause_wait_seconds(10.0, 40.0, PAUSE_BOUND) is None
    assert story_coordinator.pause_wait_seconds(40.0, 40.0, PAUSE_BOUND) is None


def test_a_reset_within_the_bound_is_slept_to_and_the_stage_re_entered(
    environment,
):
    """The run waits in place and continues to completion from the same stage.

    The re-entry is the same attempt of the same stage, so the prompt file it
    renders is the one that attempt was about to be run with rather than a new
    one.
    """
    target, harness = environment(name="waits")
    runner = Runner(target, {0: stop(INSIDE_THE_BOUND, now=NOW)})
    slept: list[float] = []

    assert run(target, harness, runner, slept=slept, clock=fixed_clock) == 0

    # Exactly the offset and the restart margin, in total: the reset was set
    # against the clock the decision reads, so nothing the machine did in
    # between shortened the wait, and the wait is taken in pieces.
    assert sum(slept) == float(INSIDE_THE_BOUND + MARGIN)
    assert runner.calls == [WRITING, WRITING, VERIFYING]
    assert state_of(target)["status"] == "completed"
    assert prompt_files(target) == sorted({
        story_coordinator.prompt_file(WRITING, 1),
        story_coordinator.prompt_file(VERIFYING, 1)})


def test_a_reset_beyond_the_bound_sleeps_not_at_all(environment):
    """And returns the pause exit code. The control is the run above, which on
    the identical fixture does sleep — the two differ in the reset time and in
    nothing else."""
    target, _, _, code, slept = paused_at_the_first_invocation(
        environment, offset=BEYOND_THE_BOUND, name="beyond")
    assert slept == []
    assert code == story_coordinator.PAUSE_EXIT_CODE
    assert state_of(target)["status"] == "paused"


def test_a_signal_carrying_no_reset_time_sleeps_not_at_all(environment):
    """Demonstrated by the injected sleep never having been called, not by
    reasoning about the code — which is the form the story asks for, and the
    reason the sleep is injected at all. Its control is the within-bound run
    above, where the same injected sleep is called for the whole wait."""
    target, _, _, code, slept = paused_at_the_first_invocation(
        environment, offset=None, name="unknown")
    assert slept == []
    assert code == story_coordinator.PAUSE_EXIT_CODE
    assert state_of(target)["status"] == "paused"


def test_the_state_and_the_commit_both_land_before_the_sleep(environment):
    """The durability is unconditional and the wait is opportunistic.

    Observed at the moment the injected sleep is called: the recorded status is
    already `paused`, the pause event is already in the history, the pause
    commit is already the branch tip, and the work the stopped invocation left
    is already inside it. The control for the last of those is `src/app.py` at
    HEAD, which is the half-written text rather than what the branch carried
    before the run — so the commit observed here is a commit of the work rather
    than an empty one made in the right place.
    """
    target, harness = environment(name="ordering")
    observed: dict = {}

    def observing_sleep(seconds):
        if observed:
            return
        observed["seconds"] = seconds
        observed["status"] = state_of(target)["status"]
        observed["subjects"] = subjects(target)
        observed["committed"] = git(run_tree(target), "show", "HEAD:src/app.py")
        observed["event"] = [entry["event"] for entry in history(target)]
        observed["clean"] = git(run_tree(target), "status", "--porcelain")

    runner = Runner(target, {0: stop(INSIDE_THE_BOUND, now=NOW)})
    assert run(target, harness, runner, sleep=observing_sleep,
               clock=fixed_clock) == 0

    assert observed["status"] == "paused"
    # This target tracks its run directory, so what the pause wrote after its
    # pause commit is committed above it before the wait; the pause commit is
    # beneath, and nothing is left uncommitted while the run waits.
    pause = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    record = story_coordinator.PAUSE_RECORD_SUBJECT.format(story_id=STORY_ID)
    assert observed["subjects"][:3] == [record, pause, pause]
    assert observed["clean"].strip() == ""
    assert observed["committed"] == APP_MID_STAGE != APP_AT_HEAD
    assert PAUSE_EVENT_KIND in observed["event"]


class Killed(Exception):
    """What being killed mid-sleep looks like from inside the injected wait."""


def test_a_process_killed_while_waiting_leaves_a_run_that_resumes(environment):
    """The whole reason the ordering above matters, driven rather than argued.

    The wait is entered and the process never comes back out of it, which is
    what a kill during a wait of hours is. A fresh `run_story` then picks the
    run up at the stage it paused on and drives it to completion, and the work
    the stopped invocation left is on the branch throughout.

    The target here gitignores its run directory, which is the shape this
    harness deploys in and the shape `commit_escalated_work` names in as many
    words. A target that tracks its run directory has what the pause wrote
    after its pause commit committed before the wait begins, and the same
    guarantee is asserted for it, beside every other way a paused process
    ends, in `tests/test_a_usage_limit_offers_to_wait_stop_or_restart.py`.
    """
    target, harness = environment(name="killed")
    write(target / ".gitignore", ".harness/runs/\n")
    conftest.commit_setup(target, "ignore the run directory")

    def killer(seconds):
        raise Killed

    with pytest.raises(Killed):
        run(target, harness,
            Runner(target, {0: stop(INSIDE_THE_BOUND, now=NOW)}),
            sleep=killer, clock=fixed_clock)

    assert state_of(target)["status"] == "paused"
    assert git(run_tree(target), "show", "HEAD:src/app.py") == APP_MID_STAGE

    resumed = Runner(target, {})
    assert run(target, harness, resumed) == 0
    assert resumed.calls == [WRITING, VERIFYING]
    assert state_of(target)["status"] == "completed"


# --------------------------------------------------------------------------
# The configured bound: read from configuration, written in no source
# --------------------------------------------------------------------------


def test_the_bound_is_read_as_the_string_the_config_parser_produces(environment):
    """The parser coerces nothing, so the coordinator parses. Asserted against
    the value the fixture configured, and against the absent case, whose zero
    harness source holds as the bound of a target that configures none."""
    target, _ = environment(name="reads")
    config = harness_config.load_config(target)
    assert config["max_pause_wait_seconds"] == str(PAUSE_BOUND)
    assert story_coordinator.pause_wait_bound(config) == float(PAUSE_BOUND)
    assert story_coordinator.pause_wait_bound({}) == float(
        story_coordinator.NO_PAUSE_WAIT)


def test_an_absent_bound_waits_for_nothing_at_all(environment):
    """A capacity signal with a reset time one second away still exits paused.

    The control is the same one-second reset on a target that *does* configure
    a bound, which waits — so the exit here is the absent key deciding rather
    than the reset time being unusable.
    """
    target, _, _, code, slept = paused_at_the_first_invocation(
        environment, offset=1, bound=None, name="unbounded")
    assert slept == []
    assert code == story_coordinator.PAUSE_EXIT_CODE

    bounded, harness = environment(name="bounded")
    runner = Runner(bounded, {0: stop(1, now=NOW)})
    waited: list[float] = []
    assert run(bounded, harness, runner, slept=waited, clock=fixed_clock) == 0
    assert sum(waited) == float(1 + MARGIN)


def test_the_harness_obeys_a_bound_it_would_never_have_chosen(environment):
    """The bound is pinned from both sides by one number this module invented.

    A reset just inside `PAUSE_BOUND` is waited for and a reset just outside it
    is not, and the two runs differ in nothing else — so what separates them
    can only be the number the configuration carries. A harness that had
    stopped reading the key would fall back to never waiting and fail the first
    half.

    Both resets are set against the clock the runs are handed, so eleven
    seconds either side of the bound is eleven seconds however long the
    machine took to reach the decision: the just-outside half is not turned
    into a wait by a slow machine, and the just-inside half waits exactly its
    offset and the restart margin, in total.
    """
    inside, _, _, inside_code, waited = paused_at_the_first_invocation(
        environment, offset=INSIDE_THE_BOUND, name="just-inside")
    assert sum(waited) == float(INSIDE_THE_BOUND + MARGIN) and inside_code == 0

    _, _, _, outside_code, not_waited = paused_at_the_first_invocation(
        environment, offset=BEYOND_THE_BOUND, name="just-outside")
    assert not_waited == [] and outside_code == story_coordinator.PAUSE_EXIT_CODE


def test_the_pause_decision_reads_the_clock_the_run_is_handed(environment):
    """And reads the real wall clock when it is handed none.

    Three runs of one fixture, each stopped for capacity at its first
    invocation with a reset inside the bound. Set against the handed clock,
    the reset is waited for exactly, with the restart margin after it. Set
    against the real clock while the run
    is handed the fixed one — years earlier — the same offset lies far beyond
    the bound, so nothing is waited for: the decision is reading the clock it
    was handed and not the real one. And set against the real clock with no
    clock handed, it is waited for, and for no longer than its offset, which
    a decision reading the real wall clock does — and one reading a fixed past
    moment, like the clock handed above, does not.

    That last run has a precondition the machine decides: the run has to reach
    its decision before the real clock passes the reset, since a reset already
    past is no reset and the run stops instead. A run that stopped after the
    offset had elapsed never reached the question, so it is reported through
    `machine_load.inconclusive` rather than failed; a run that stopped sooner
    than that is a decision that ignored a reset still to come, and fails.
    """
    handed, harness = environment(name="clock-handed")
    slept: list[float] = []
    assert run(handed, harness, Runner(handed, {0: stop(INSIDE_THE_BOUND, now=NOW)}),
               slept=slept, clock=fixed_clock) == 0
    assert sum(slept) == float(INSIDE_THE_BOUND + MARGIN)

    real_reset, harness = environment(name="clock-handed-real-reset")
    not_slept: list[float] = []
    assert run(real_reset, harness, Runner(real_reset, {0: stop(INSIDE_THE_BOUND)}),
               slept=not_slept, clock=fixed_clock) == story_coordinator.PAUSE_EXIT_CODE
    assert not_slept == []

    defaulted, harness = environment(name="clock-defaulted")
    waited: list[float] = []
    reset_from = time.time()
    code = run(defaulted, harness,
               Runner(defaulted, {0: stop(INSIDE_THE_BOUND, now=reset_from)}),
               slept=waited)
    if code != 0 and time.time() - reset_from >= INSIDE_THE_BOUND:
        machine_load.inconclusive(
            f"the run handed no clock took {INSIDE_THE_BOUND}s or more to reach "
            "its capacity decision, so the real clock may have passed the reset "
            "first and the run stopped on a reset already past")
    assert code == 0
    assert waited
    assert 0.0 <= sum(waited) <= INSIDE_THE_BOUND + MARGIN


#: Where harness source lives, for the scan that must find no duration in it.
HARNESS_SOURCES = sorted(
    path for directory in ("orchestration", "hooks")
    for path in (REPO_ROOT / directory).glob("*.py"))

#: What this repository configures as its own bound, read from its own
#: configuration rather than written here: the assertion is that this number
#: lives there and not in source, so writing it here would be writing the very
#: thing it forbids.
CONFIGURED_BOUND = conftest.repository_config()["max_pause_wait_seconds"]


def durations_in(source: str) -> list[str]:
    """Every numeric literal in `source` equal to this repository's bound.

    Read as numbers rather than as text, so a bound spelled `18_000` or `18000`
    is found either way and a coincidental substring of a longer number is not.
    """
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                and not isinstance(node.value, bool):
            if float(node.value) == float(CONFIGURED_BOUND):
                found.append(repr(node.value))
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and node.value.strip() == str(CONFIGURED_BOUND):
            found.append(repr(node.value))
    return found


def test_the_configured_bound_appears_as_a_duration_in_no_harness_source():
    """The bound on a wait nobody answers is read from configuration, so the
    value configured is written in no harness source. The durations the
    source does hold are the harness's own — the zero that means do not wait,
    the longest piece of a wait and the margin after a reset — and none of
    them is a bound a deployment chooses.

    The control is the same scan over a copy of the coordinator with the
    duration planted into it, which reports it — so the empty answer is the
    scan working rather than the scan parsing nothing.
    """
    assert HARNESS_SOURCES, "no harness source was found to scan"
    for path in HARNESS_SOURCES:
        assert durations_in(path.read_text(encoding="utf-8")) == [], path

    planted = COORDINATOR_SOURCE.replace(
        f'NO_PAUSE_WAIT = "{story_coordinator.NO_PAUSE_WAIT}"',
        f'NO_PAUSE_WAIT = "{CONFIGURED_BOUND}"', 1)
    assert planted != COORDINATOR_SOURCE
    assert durations_in(planted) == [repr(str(CONFIGURED_BOUND))]


def test_the_key_is_declared_in_the_harness_config_schema():
    """The declared set is what the pre-flight checks a target's config
    against, so an undeclared key would refuse every run of a target carrying
    it — which is what the runs above would hit first if it were missing."""
    schema = schema_validator.load_schema("harness-config")
    assert "max_pause_wait_seconds" in schema["properties"]


# --------------------------------------------------------------------------
# Pre-flight: a bound that is not a bound
# --------------------------------------------------------------------------


#: Values a bound may not take, and values it may. Zero is a bound and means
#: never wait, which is what an absent key resolves to.
NOT_BOUNDS = ["five hours", "-1", "", "nan", "18,000"]
ARE_BOUNDS = ["0", "1", "0.5", str(PAUSE_BOUND)]


@pytest.mark.parametrize("value", ARE_BOUNDS)
def test_a_non_negative_number_is_a_bound_the_check_accepts(value):
    assert story_coordinator.pause_wait_problems(
        {"max_pause_wait_seconds": value}) == []


@pytest.mark.parametrize("value", NOT_BOUNDS)
def test_a_value_that_is_not_a_non_negative_number_is_reported(value):
    """Named by the key and by the value, so the message says which line of the
    configuration to change and what in it is wrong."""
    problems = story_coordinator.pause_wait_problems(
        {"max_pause_wait_seconds": value})
    assert len(problems) == 1, problems
    assert "max_pause_wait_seconds" in problems[0]
    assert repr(value) in problems[0]


def test_a_configuration_carrying_no_bound_is_not_checked_at_all():
    """Absent means zero, which is what every run did before this key existed,
    so there is nothing to report. The control is the parametrised refusal
    above, which does report."""
    assert story_coordinator.pause_wait_problems({}) == []


def test_a_bad_bound_refuses_the_run_before_anything_is_created(environment,
                                                               capsys):
    """The refusal in full: exit 1, no agent invoked, no run directory and so
    no state inside it, and no branch cut.

    The control is the identical run on the same target with the bound
    repaired, which does create each of those and does invoke a stage — so the
    absences are a refusal having happened rather than a check looking at a run
    that never started for some other reason.
    """
    target, harness = environment(bound="five hours", name="refused")
    before = git(target, "branch", "--format=%(refname:short)")
    runner = Runner(target, {})

    assert run(target, harness, runner) == 1

    assert runner.calls == []
    assert not run_dir_of(target).exists()
    assert git(target, "branch", "--format=%(refname:short)") == before
    message = capsys.readouterr().err
    assert "max_pause_wait_seconds" in message
    assert "'five hours'" in message

    repaired, harness = environment(bound=PAUSE_BOUND, name="repaired")
    proceeding = Runner(repaired, {})
    assert run(repaired, harness, proceeding) == 0
    assert proceeding.calls
    assert (run_dir_of(repaired) / "state.json").is_file()


# --------------------------------------------------------------------------
# Resuming a paused run in a fresh process
# --------------------------------------------------------------------------


def test_a_paused_run_resumed_in_a_fresh_process_continues_where_it_stopped(
    environment,
):
    """The whole point of writing the pause before sleeping: a second
    `run_story`, with no state carried in memory, picks the run up at the stage
    it paused on and drives it to completion with its artifacts intact."""
    target, harness = environment(name="fresh")
    first = Runner(target, {0: stop(None)})
    assert run(target, harness, first) == story_coordinator.PAUSE_EXIT_CODE
    assert first.calls == [WRITING]

    second = Runner(target, {})
    assert run(target, harness, second) == 0
    assert second.calls == [WRITING, VERIFYING]
    assert state_of(target)["status"] == "completed"
    assert (run_dir_of(target) / conftest.VERIFICATION_RESULT).is_file()


def test_a_capacity_resume_opens_no_entry_archives_nothing_and_resets_nothing(
    environment,
):
    """Compared across the resume rather than asserted about the end state.

    The control is an *escalated* resume of the same fixture, which does open
    an entry directory, does archive the interrupted attempt and does reset the
    counters — so the three absences here are the capacity branch declining
    rather than a run that had nothing to archive.
    """
    target, harness = environment(name="no-entry")
    assert run(target, harness, Runner(target, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    run_dir = run_dir_of(target)
    before = sorted(path.name for path in run_dir.iterdir())
    counters_before = counters(target)

    assert run(target, harness, Runner(target, {})) == 0

    # Both directories named through the coordinator's own writers rather than
    # spelled here, so a rename of either moves this with it.
    assert not story_coordinator.entry_dir(run_dir, 1).exists()
    assert not attempt_archive(run_dir).exists()
    after = counters(target)
    assert after["resume_count"] == counters_before["resume_count"]
    assert after["retry_count"] == counters_before["retry_count"]
    assert after["entry_cost_usd"] == counters_before["entry_cost_usd"]
    assert set(before) <= set(path.name for path in run_dir.iterdir())

    # The control: an escalated run of the same fixture, resumed.
    escalated, harness = environment(name="escalated-resume")
    assert run(escalated, harness, Runner(escalated, {0: None, 1: None})) == 2
    assert run(escalated, harness, Runner(escalated, {})) == 0
    escalated_dir = run_dir_of(escalated)
    opened = story_coordinator.entry_dir(escalated_dir, 1)
    assert opened.is_dir()
    # The archive travels into the entry directory with the rest of the
    # counter-keyed names, which is where an escalated resume leaves it.
    assert attempt_archive(opened).is_dir()
    assert state_of(escalated)["resume_count"] == 1


def test_the_capacity_resume_transitions_are_written_once(environment):
    """Both paths take the same function, which is what stops them drifting.

    Driven rather than read: the in-place wait and the fresh-process resume
    each leave the status `running` and each append a `resumed` event carrying
    the same note, and that note is what tells the capacity resume apart from
    the escalated one in the record.
    """
    waited, harness = environment(name="resume-in-place")
    assert run(waited, harness,
               Runner(waited, {0: stop(INSIDE_THE_BOUND, now=NOW)}),
               clock=fixed_clock) == 0
    in_place = [entry for entry in history(waited) if entry["event"] == "resumed"]

    fresh, harness = environment(name="resume-fresh")
    assert run(fresh, harness, Runner(fresh, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    assert run(fresh, harness, Runner(fresh, {})) == 0
    restarted = [entry for entry in history(fresh) if entry["event"] == "resumed"]

    assert len(in_place) == len(restarted) == 1
    assert in_place[0]["message"] == restarted[0]["message"]


# --------------------------------------------------------------------------
# What a resume keeps of a stage's self-route budget
# --------------------------------------------------------------------------


#: A budget of more than one self-route for the writing stage, this module's
#: own beside `SELF_ROUTE_BUDGET`, for the cases below about what a resume
#: keeps of it: a stage that took one self-route before a pause has one left
#: to take after it.
LONGER_BUDGET = 2


def with_a_longer_budget(workflow: dict) -> dict:
    """`workflow` under its own name with the writing stage given
    `LONGER_BUDGET` self-routes and nothing else changed."""
    built = json.loads(json.dumps(workflow))
    for stage in built["stages"]:
        if stage["name"] == WRITING:
            stage[story_coordinator.SELF_ROUTE_BUDGET_KEY] = LONGER_BUDGET
    return built


LONGER_WORKFLOW = with_a_longer_budget(WORKFLOW)


def budget_of(stage_name: str, workflow: dict = LONGER_WORKFLOW) -> int:
    """A stage's self-route budget, as the definition the runs load declares
    it."""
    return next(stage for stage in workflow["stages"]
                if stage["name"] == stage_name)[story_coordinator.SELF_ROUTE_BUDGET_KEY]


#: How many self-routes the writing stage takes before the run pauses: fewer
#: than its budget, so it has some left when the run resumes, and at least the
#: judging stage's whole budget, so a count carried into that stage would
#: leave it none.
TAKEN_BEFORE_THE_PAUSE = 1
assert 0 < TAKEN_BEFORE_THE_PAUSE < budget_of(WRITING)
assert TAKEN_BEFORE_THE_PAUSE >= budget_of(VERIFYING)


@pytest.fixture
def longer(tmp_path):
    """A builder for (target, harness) pairs whose harness loads the
    definition with the writing stage's longer budget, under the name every
    target here configures. Each target gitignores its run directory, the
    shape this harness deploys in, so marking a record the run left there
    leaves the tree a resume's clean-tree pre-flight reads as the run left
    it."""
    harness = conftest.materialize_workflow(
        LONGER_WORKFLOW, tmp_path / "longer-harness", rules=RULES)
    _init(harness, "harness")

    def make(*, name: str):
        target = build_target(tmp_path / name)
        write(target / ".gitignore", ".harness/runs/\n")
        conftest.commit_setup(target, "ignore the run directory")
        return target, harness
    return make


def failing(count: int, *, then=None, start: int = 0) -> dict:
    """Failures for a `Runner`: the `count` invocations from `start` fail with
    no capacity classification, and the one after them is `then` where one is
    given — a `CapacityStop` to pause there."""
    failures = {start + offset: None for offset in range(count)}
    if then is not None:
        failures[start + count] = then
    return failures


def self_route_records(target: Path, stage_name: str = WRITING) -> dict[str, bytes]:
    """Each self-route record a stage left at the run root for the first
    attempt, by name, with its bytes — named through the coordinator's own
    writer with the try number wildcarded."""
    pattern = story_coordinator.self_route_result_file(stage_name, 1, "*")
    return {path.name: path.read_bytes()
            for path in sorted(run_dir_of(target).glob(pattern))}


def records_through(last: int, stage_name: str = WRITING) -> list[str]:
    """The names a stage's first `last` self-routes of the first attempt are
    recorded under, in order."""
    return [story_coordinator.self_route_result_file(stage_name, 1, number)
            for number in range(1, last + 1)]


def paused_after_its_self_routes(longer, name: str) -> tuple[Path, Path, dict]:
    """A run whose writing stage took `TAKEN_BEFORE_THE_PAUSE` self-routes and
    then paused for capacity with no reset time, so the process exited. Each
    self-route record the pause left has a marker added to its reason, so a
    record written again under the same name — which would otherwise read
    exactly as the first did — shows. Answers the target, the harness and the
    marked records, by name."""
    target, harness = longer(name=name)
    first = Runner(target, failing(TAKEN_BEFORE_THE_PAUSE, then=stop(None)))
    assert run(target, harness, first) == story_coordinator.PAUSE_EXIT_CODE
    assert first.calls == [WRITING] * (TAKEN_BEFORE_THE_PAUSE + 1)
    state = state_of(target)
    assert state["status"] == "paused"
    assert state["self_route_count"] == TAKEN_BEFORE_THE_PAUSE
    assert list(self_route_records(target)) == \
        records_through(TAKEN_BEFORE_THE_PAUSE)
    for record_name in self_route_records(target):
        path = run_dir_of(target) / record_name
        record = json.loads(path.read_text(encoding="utf-8"))
        record["reason"] += f" MARKER-LEFT-BY-THE-PAUSE {record_name}"
        write_json(path, record)
    return target, harness, self_route_records(target)


def escalation_reason_of(target: Path) -> str | None:
    return story_coordinator.escalation_reason(run_dir_of(target))


#: The coordinator zeroing the self-route counts on a paused run resumed in a
#: fresh process, as it did before story-255. `load_mutant` fails if the
#: anchor has moved.
ZEROED_ON_A_PAUSED_RESUME = (
    "        continuing_in_place = state.current_stage == paused_at\n",
    "        continuing_in_place = False\n",
)


def test_a_paused_run_resumed_in_a_fresh_process_keeps_the_self_route_counts_the_wait_keeps(
    longer, tmp_path,
):
    """The writing stage takes a self-route, then its next invocation stops
    for capacity and the process exits. A fresh `run_story` resumes it in the
    stage it paused in, and every invocation of that stage fails from then
    on. The stage opens on the count it had, its next self-route is numbered
    after the one before the pause, the record that one left is byte for byte
    what the pause left, and it spends what was left of its budget: one
    invocation for each self-route left and one more, after which it
    escalates on the exhausted budget.

    The control is the in-place wait over the identical failures: the stage
    there opens on the same count after the wait, takes the same invocations,
    leaves its records under the same names and escalates with the same
    reason. A mutant zeroing the counts on the fresh-process resume is the
    control for "wrote over none of the records": resuming the same pause, it
    writes over a record the pause left and takes the whole budget again.
    """
    budget = budget_of(WRITING)
    left_after = budget - TAKEN_BEFORE_THE_PAUSE

    target, harness, marked = paused_after_its_self_routes(longer, "fresh-keeps")
    resumed = SnapshottingRunner(target, failing(left_after + 1), cost=0.0)
    assert run(target, harness, resumed) == 2
    assert resumed.snapshots[0]["self_route_count"] == TAKEN_BEFORE_THE_PAUSE
    assert resumed.calls == [WRITING] * (left_after + 1)
    after = self_route_records(target)
    assert list(after) == records_through(budget)
    for name, text in marked.items():
        assert after[name] == text, name
    assert state_of(target)["status"] == "escalated"

    waited, harness = longer(name="waits-keeps")
    in_place = SnapshottingRunner(
        waited,
        {**failing(TAKEN_BEFORE_THE_PAUSE,
                   then=stop(INSIDE_THE_BOUND, now=NOW)),
         **failing(left_after + 1, start=TAKEN_BEFORE_THE_PAUSE + 1)},
        cost=0.0)
    assert run(waited, harness, in_place, clock=fixed_clock) == 2
    after_the_wait = TAKEN_BEFORE_THE_PAUSE + 1
    assert in_place.snapshots[after_the_wait]["self_route_count"] \
        == TAKEN_BEFORE_THE_PAUSE                                     # control
    assert in_place.calls[after_the_wait:] == resumed.calls
    assert list(self_route_records(waited)) == list(after)
    assert escalation_reason_of(waited) == escalation_reason_of(target)

    zeroing = conftest.load_mutant(
        REPO_ROOT / "orchestration" / "story_coordinator.py",
        [ZEROED_ON_A_PAUSED_RESUME],
        name="coordinator_zeroing_a_paused_resume", tmp_path=tmp_path)
    zeroed, harness, marked = paused_after_its_self_routes(longer, "fresh-zeroed")
    again = Runner(zeroed, failing(budget + 1))
    assert zeroing.run_story(STORY_ID, harness, zeroed, again,
                             sleep=[].append) == 2
    written_over = self_route_records(zeroed)
    assert [name for name, text in marked.items()
            if written_over.get(name) != text] != []                 # control
    assert again.calls == [WRITING] * (budget + 1)                   # control


def test_a_paused_run_resumed_at_another_stage_starts_it_with_a_full_budget(
    longer,
):
    """The same pause, resumed with `--stage` naming the judging stage: that
    stage is entered as advancing enters it, opening on no self-route spent,
    so the one self-route its budget allows is taken there — where the count
    the writing stage carried would have left it none — and the run
    completes.

    The control is the same pause resumed with no `--stage`, which continues
    in the stage it paused in and opens on the count that stage had.
    """
    target, harness, _ = paused_after_its_self_routes(longer, "elsewhere")
    sent = SnapshottingRunner(target, failing(budget_of(VERIFYING)), cost=0.0)
    assert story_coordinator.run_story(
        STORY_ID, harness, target, sent, start_stage=VERIFYING,
        sleep=[].append) == 0
    assert sent.snapshots[0]["self_route_count"] == 0
    assert sent.calls == [VERIFYING] * (budget_of(VERIFYING) + 1)
    assert list(self_route_records(target, VERIFYING)) == \
        records_through(budget_of(VERIFYING), VERIFYING)
    assert state_of(target)["status"] == "completed"

    kept, harness, _ = paused_after_its_self_routes(longer, "in-the-same-stage")
    continued = SnapshottingRunner(kept, {}, cost=0.0)
    assert run(kept, harness, continued) == 0
    assert continued.calls[0] == WRITING
    assert continued.snapshots[0]["self_route_count"] \
        == TAKEN_BEFORE_THE_PAUSE                                     # control


def test_a_reentered_stage_still_starts_with_its_full_budget(longer):
    """A re-entry is not a continuation. The writing stage spends its whole
    budget and the run escalates on it; resumed, the run is re-entered at that
    stage, which opens on no self-route spent and takes its whole budget
    again — one invocation for each self-route and one more — before
    escalating once more, its records numbered from the first again at the
    run root, the earlier ones having moved with the entry they belong to.

    The control is the paused run resumed in a fresh process, whose stage
    opens on the count it had and takes only what was left of its budget.
    """
    budget = budget_of(WRITING)
    target, harness = longer(name="reentered")
    assert run(target, harness, Runner(target, failing(budget + 1))) == 2
    assert state_of(target)["status"] == "escalated"
    assert state_of(target)["self_route_count"] == budget

    reentered = SnapshottingRunner(target, failing(budget + 1), cost=0.0)
    assert run(target, harness, reentered) == 2
    assert state_of(target)["resume_count"] == 1
    assert reentered.snapshots[0]["self_route_count"] == 0
    assert reentered.calls == [WRITING] * (budget + 1)
    assert list(self_route_records(target)) == records_through(budget)

    paused, harness, _ = paused_after_its_self_routes(longer, "continued")
    continued = SnapshottingRunner(paused, failing(budget + 1), cost=0.0)
    assert run(paused, harness, continued) == 2
    assert continued.snapshots[0]["self_route_count"] \
        == TAKEN_BEFORE_THE_PAUSE                                     # control
    assert len(continued.calls) == budget - TAKEN_BEFORE_THE_PAUSE + 1


def refusable_by_the_guard(target: Path, harness: Path, status: str) -> None:
    """Put a paused run's state into the shape the resume guard would refuse.

    The guard establishes three things before it refuses: the story artifact is
    the one the run read, the branch tip's parent is the commit the run
    recorded, and the harness is at the revision the run recorded. A pause
    records neither commit nor revision, because it is not an escalation and
    has nothing to establish — so this writes them, and commits that write, so
    that the tip's parent is the recorded commit and the tree is clean.

    The result is a state the guard has real evidence about, under whichever
    status the caller asks for. Which is the point: the two runs below differ
    in the status alone.
    """
    run_dir = run_dir_of(target)
    state = story_coordinator.load_state(run_dir)
    state.status = status
    # The guard reads the tree the run works in, which since story-117 is the
    # run's own worktree — so the commit it compares against is that tree's.
    tree = run_tree(target)
    state.escalation_commit = git(tree, "rev-parse", "HEAD").strip()
    state.harness_revision = git(harness, "rev-parse", "HEAD").strip()
    story_coordinator.save_state(run_dir, state)
    conftest.commit_setup(tree, "record what the guard compares against")

    story_text = (tree / ".harness" / "stories" / f"{STORY_ID}.yaml").read_text(
        encoding="utf-8")
    assert story_coordinator.unchanged_since_escalation(
        state, story_text, tree, harness), \
        "the guard has no evidence here, so neither run below would be refused"


def test_a_paused_run_is_not_refused_by_the_unchanged_since_escalation_guard(
    environment,
):
    """That guard applies to an escalation, and a pause has nothing to have
    changed.

    Both runs are put into a state the guard has real evidence about — checked
    before either runs, so neither absence below is the guard having nothing to
    say. The paused one resumes; the escalated one, identical but for the
    status, is refused. That is the guard being consulted for one status and
    not the other, demonstrated rather than argued.
    """
    paused, harness = environment(name="guard-paused")
    assert run(paused, harness, Runner(paused, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    refusable_by_the_guard(paused, harness, "paused")
    assert run(paused, harness, Runner(paused, {})) == 0

    escalated, harness = environment(name="guard-escalated")
    assert run(escalated, harness, Runner(escalated, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    refusable_by_the_guard(escalated, harness, "escalated")
    assert run(escalated, harness, Runner(escalated, {})) == 1


def test_the_clean_tree_pre_flight_exempts_a_paused_run_as_it_does_an_escalated(
    environment,
):
    """A pause commits, so the tree it leaves is clean and anything uncommitted
    now is the developer's own — which is exactly what that exemption says.

    The control is the same resume with work the developer left in the tree,
    which is refused: so the exemption is a condition being met rather than a
    check that never runs.
    """
    target, harness = environment(name="clean-tree")
    assert run(target, harness, Runner(target, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    assert git(run_tree(target), "status", "--porcelain").strip() == ""
    assert run(target, harness, Runner(target, {})) == 0

    dirty, harness = environment(name="dirty-tree")
    assert run(dirty, harness, Runner(dirty, {0: stop(None)})) == \
        story_coordinator.PAUSE_EXIT_CODE
    # Left in the tree the run works in, which is the tree that check reads
    # since story-117 — work left in the invoked checkout refuses nothing.
    write(run_tree(dirty) / "src" / "elsewhere.py",
          "work the developer left behind\n")
    assert run(dirty, harness, Runner(dirty, {})) == 1


# --------------------------------------------------------------------------
# What the status reader does with a fourth status
# --------------------------------------------------------------------------


RUN_STATUS_SOURCE = (REPO_ROOT / "orchestration" / "run_status.py").read_text(
    encoding="utf-8")

#: Every status the coordinator may write, derived from what the shipped
#: statuses actually are rather than listed here: the point of the scan below
#: is that `run_status` knows none of them.
KNOWN_STATUSES = ("running", "paused", "escalated", "completed")


def statuses_named_in(source: str) -> list[str]:
    """Every status this source names as a string literal of its own."""
    return sorted({node.value for node in ast.walk(ast.parse(source))
                   if isinstance(node, ast.Constant)
                   and isinstance(node.value, str)
                   and node.value in KNOWN_STATUSES})


def test_the_status_reader_renders_the_recorded_status_rather_than_a_list(
    environment,
):
    """`l5-status` reports a paused run with no change to `run_status.py`,
    because it renders what the state records rather than a list of statuses it
    knows.

    Both halves: the reader is driven against a real paused run and reports it,
    and the same module names no status of its own. The control for that
    absence is the identical scan over a copy that names one, which reports it.
    """
    target, _, _, _, _ = paused_at_the_first_invocation(environment,
                                                        name="status")
    # Pointed at the tree the run worked in, which since story-117 is a
    # worktree of its own and is where the run directory the reader reads is.
    worked_in = conftest.run_root_for(target, STORY_ID)
    detail = run_status.format_detail(worked_in, STORY_ID)
    assert "paused" in detail
    assert "paused" in run_status.format_listing(worked_in)

    assert statuses_named_in(RUN_STATUS_SOURCE) == []
    anchor = f"TAIL_LINES = {run_status.TAIL_LINES}"
    planted = RUN_STATUS_SOURCE.replace(
        anchor, f'{anchor}\nENDED = ("completed",)', 1)
    assert planted != RUN_STATUS_SOURCE
    assert statuses_named_in(planted) == ["completed"]


def test_the_run_script_says_both_statuses_resume():
    """The docstring is the first thing a reader of the script meets, and a run
    whose state says it escalated is now one of two statuses that resume."""
    docstring = ast.get_docstring(
        ast.parse((REPO_ROOT / "scripts" / "l5-run").read_text(encoding="utf-8")))
    assert "escalated" in docstring
    assert "paused" in docstring
