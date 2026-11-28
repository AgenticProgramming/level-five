"""A retried attempt shows its route however the run continues, and a
verification continued in place keeps the run it was given.

When a verdict routes a retry, every stage of the attempt it starts is told
why it is running: the retry category the verdict reported and the stage the
coordinator routed the retry to, in the retry state its prompt renders. Since
story-286 (folding in brief 531) that route is kept on the run's state rather
than in the process that routed it, because an attempt can be continued by a
process that never saw the verdict: a later l5-run continuing a pause, or a
resume re-running the fresh-clone check that could not run before the
verifier's turn and then taking that turn. So every way of continuing renders
the route the in-place wait renders:

  * waiting in place for capacity in the process that routed the retry — the
    reference every other reading is compared with;
  * continued by a later `run_story` after a pause that ended the process;
  * re-run after the fresh-clone check before the verifier's turn could not
    run.

Where the attempt is no longer one a retry routed, no route is rendered: a
correction pass or a repair pass routed since renders the retry iteration and
neither the category nor the destination, and a re-entry renders no retry
state at all and opens on a state carrying no route.

The second half is story-286's criterion about a verifier continued in
place: a verifier paused by a capacity stop, whether the wait is taken in
the same process or the run is continued by a later one, is given the
fresh-clone run its verification was given where the tree is still the one
that run tested — no run and no reuse is made before the continued turn, and
its prompt carries that run's record. Where a change was committed on the
story branch during the pause, the kept run no longer stands for the tree:
it is set aside with a note naming its retained record, a run of the tree as
it now stands is made before the continued turn, and the set-aside run's
record and output stay where they were, byte for byte. A fingerprint that
cannot be read sets the kept run aside the same way, for that reason, and the
suite runs. And where the run that replaces a set-aside one cannot run, so
the run stops, the resume that re-runs the check keeps its run under a name
of its own: the set-aside run's pair keeps its bytes, and no two passing runs
name one file.

Every absence asserted here sits beside a reading where the same input
produced the opposite:

  * "a correction pass renders no category or destination" sits beside the
    retried attempt's own stages in the same run, which render both, and
    beside the same run under a coordinator whose correction pass keeps the
    route, where the same reading finds it rendered to the pass's stages;
  * "a repair pass renders no category or destination" sits beside the
    retried attempt's own stages in the same run, and beside the same run
    under a coordinator whose repair pass keeps the route;
  * "a re-entry renders no retry state and opens on no route" sits beside the
    stopped run's own verifier turn, whose state carries the route and whose
    prompt renders it, and beside the same resume under a coordinator whose
    re-entry keeps the route, whose entered stage opens on it;
  * "no run and no reuse before the continued verifier turn" sits beside the
    run and its pass line before the turn the pause stopped, read the same
    way;
  * "no set-aside note where the tree is unchanged" sits beside the same
    pause over a tree changed during it, where the same reading finds the
    note;
  * "the continued turn's prompt does not carry the set-aside run's record"
    sits beside the stopped turn's prompt, which the same reading finds
    carrying it;
  * "the set-aside run's pair is not written over by the resume's re-run,
    and no file is named twice" sits beside the same run under a coordinator
    naming the re-run by the verification number alone, where the same
    readings find the pair written over and a file named by two passing
    runs.

The runs are driven through `story_coordinator.run_story` against the could-
not-run module's subject and harness — a target whose checks' commands live
on a machine of their own, so withdrawing the verification runner is how a
check comes to be unable to run — with that module's recording runner,
extended here to keep each prompt and to stop a chosen invocation for
capacity. Capacity stops are the capacity module's, set against its fixed
clock. Nothing here invokes a model: that module's autouse guard replaces the
real agent runner and the pre-stage inspection for every test.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

import conftest
import harness_config
import story_coordinator
from agent_runner import AgentResult

import test_a_check_that_could_not_run_is_run_again_on_resume as rerun
import test_capacity_pause as capacity
from test_a_check_that_could_not_run_is_run_again_on_resume import (  # noqa: F401 - fixtures used by name
    harness,
    inspections,
    make,
    seam,
)
from test_a_resumed_stage_is_told_why_it_is_running_again import NONE, rendered

WRITING, VERIFYING = rerun.WRITING, rerun.VERIFYING
PASS, FAILED, DECLINED = rerun.PASS, rerun.FAILED, rerun.DECLINED

#: The retry category the failing verdict reports, and the stage the fixture's
#: routing table sends it to, both read off the workflow the runs execute.
CATEGORY = FAILED["retry_target"]
DESTINATION = rerun.WORKFLOW["stages"][1]["on_failure"]["retry_routing"][
    CATEGORY]["stage"]

#: The context field the retry state renders under, which the fixture's
#: templates label on a line of its own.
RETRY_STATE = "retry_state"
assert RETRY_STATE in conftest.BUILT_PROMPT_FIELDS, RETRY_STATE

#: The context field the latest fresh-clone record renders under.
SUITE_RECORD = "clean_clone_result"
assert SUITE_RECORD in conftest.BUILT_PROMPT_FIELDS, SUITE_RECORD

#: The two fields of the retry state saying what routed the attempt, read as
#: the assembler writes them: present only where a retry routed one.
ROUTE_FIELDS = ("retry_category", "retry_stage")

#: The two fields of the run's state the route is kept in, held to being
#: fields the run state declares.
ROUTED_CATEGORY, ROUTED_STAGE = "routed_category", "routed_stage"
assert {ROUTED_CATEGORY, ROUTED_STAGE} <= {
    field.name for field in dataclasses.fields(story_coordinator.RunState)}

#: A passing verdict carrying one correctable finding in the routed category,
#: so the correction pass it routes enters the stage the retry was routed to.
CORRECTING = {**PASS, "correctable_findings": [{
    "path": rerun.APP, "location": f"{rerun.APP} - its only line",
    "finding": "the line prints the attempt and says nothing else",
    "correction": "say what the sample behavior is",
    "category": CATEGORY,
}]}

#: The run's definition under its own name, its judging stage also declaring
#: a correction pass.
WITH_A_CORRECTION_PASS = rerun.WITH_A_CORRECTION_PASS

#: A passing verdict carrying one repairable finding in the routed category,
#: so the repair pass it routes enters, by the routing table, the stage the
#: retry was routed to.
REPAIRING = {**PASS, "repairable_findings": [{
    "path": rerun.APP, "location": f"{rerun.APP} - its only line",
    "finding": "the line prints the attempt rather than the sample behavior",
    "correction": "make the line print the sample behavior",
    "category": CATEGORY,
}]}

#: The record the repair pass below is declared to write, under a name this
#: module gives it.
REPAIR_ARTIFACT = "repair-probe-pass.json"

#: The run's definition under its own name, its judging stage also declaring
#: a repair pass of one pass — still declaring the clean-clone check, so the
#: pass routes only from a verification whose fresh-clone run passed.
WITH_A_REPAIR_PASS = conftest.build_workflow(
    rerun.writing_stage(),
    {**rerun.judging_stage(),
     "repair_pass": {"result": REPAIR_ARTIFACT, "budget": 1}},
    name=rerun.WORKFLOW["name"])


# --------------------------------------------------------------------------
# The runner, the pause and the reading
# --------------------------------------------------------------------------


class Continuing(rerun.Runner):
    """The could-not-run module's recording runner, keeping each prompt with
    its stage, and able to stop two ways.

    `stops` maps a zero-based invocation ordinal, counted across every stage
    of this runner's invocations, to the capacity stop that invocation returns
    instead of doing its work. `withdraws_after` is the ordinal after whose
    work the machine's verification runner is withdrawn, so the fresh-clone
    check that follows cannot run.
    """

    def __init__(self, subject, verdicts=(PASS,), *, stops=None,
                 withdraws_after: int | None = None):
        super().__init__(subject, verdicts)
        self.stops = dict(stops or {})
        self.withdraws_after = withdraws_after
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, prompt, *, stage, cwd, **declared):
        ordinal = len(self.prompts)
        self.prompts.append((stage, prompt))
        if ordinal in self.stops:
            self.calls.append(stage)
            self.states.append(self.subject.state())
            return AgentResult(ok=False, result_text=f"{stage} stopped",
                               capacity=self.stops[ordinal])
        result = super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        if ordinal == self.withdraws_after:
            self.subject.withdraw(rerun.RUNNER)
        return result

    def prompts_of(self, stage: str) -> list[str]:
        return [prompt for name, prompt in self.prompts if name == stage]


def waits_in_place():
    """A capacity stop whose reset falls inside the configured bound, so the
    run waits it out in the process and restarts the stage."""
    return capacity.stop(capacity.INSIDE_THE_BOUND, now=capacity.NOW)


def ends_the_process():
    """A capacity stop carrying no reset, so the run pauses and the process
    ends, to be continued by a later run."""
    return capacity.stop(None)


def bounded(subject: rerun.Subject) -> rerun.Subject:
    """The subject with a pause bound configured, committed, so a stop whose
    reset falls inside it is waited out in place."""
    config = subject.root / ".harness" / "config.yaml"
    rerun.write(config, config.read_text(encoding="utf-8")
                + f"max_pause_wait_seconds: {capacity.PAUSE_BOUND}\n")
    conftest.commit_setup(subject.root, "a pause bound for these runs")
    return subject


def run(subject: rerun.Subject, runner: Continuing, *,
        harness: Path | None = None, module=story_coordinator) -> int:
    """One `run_story`, as one l5-run would make it: waits taken at once, on
    the clock the capacity stops were set against."""
    return rerun.drive(subject, runner, harness=harness, module=module,
                       sleep=lambda _seconds: None, clock=capacity.fixed_clock)


def retry_state(prompt: str) -> dict | None:
    """The retry state a prompt rendered, parsed, or None where it rendered
    none."""
    text = rendered(prompt, RETRY_STATE)
    return None if text == NONE else json.loads(text)


def route(prompt: str) -> dict:
    """The fields of a prompt's retry state saying what routed the attempt."""
    state = retry_state(prompt) or {}
    return {field: state[field] for field in ROUTE_FIELDS if field in state}


#: Invocations of a run whose first verdict fails and routes a retry: the
#: first attempt's two turns, then the retried attempt's first stage, the one
#: these runs stop.
RETRIED_ATTEMPTS_FIRST_TURN = 2


# --------------------------------------------------------------------------
# The reference: the route the in-place wait renders
# --------------------------------------------------------------------------


@pytest.fixture
def waited_in_place(make):
    """A retry, its first stage stopped for capacity and waited out in place,
    then a passing verification."""
    subject = bounded(make("waited-in-place"))
    runner = Continuing(subject, [FAILED, PASS],
                        stops={RETRIED_ATTEMPTS_FIRST_TURN: waits_in_place()})
    assert run(subject, runner) == 0
    assert runner.calls == [WRITING, VERIFYING, WRITING, WRITING, VERIFYING]
    return runner


def test_the_in_place_wait_renders_the_route_the_verdict_took_to_every_stage(
    waited_in_place,
):
    """The reference: every invocation of the retried attempt — the one the
    stop cut short, its restart in place, and the verification after it — is
    rendered the category the verdict reported and the stage the routing
    table sent it to. The first attempt, which no retry routed, is rendered
    no retry state."""
    runner = waited_in_place
    first_writing, *retried_writing = runner.prompts_of(WRITING)
    first_verifying, retried_verifying = runner.prompts_of(VERIFYING)

    assert retry_state(first_writing) is None
    assert retry_state(first_verifying) is None
    for prompt in (*retried_writing, retried_verifying):
        assert route(prompt) == {"retry_category": CATEGORY,
                                 "retry_stage": DESTINATION}


def reference_routes(runner: Continuing) -> dict[str, dict]:
    """What the in-place wait rendered to each stage of the retried attempt:
    its restarted first stage and its verification."""
    return {WRITING: route(runner.prompts_of(WRITING)[-1]),
            VERIFYING: route(runner.prompts_of(VERIFYING)[-1])}


# --------------------------------------------------------------------------
# Every other way of continuing renders the same route
# --------------------------------------------------------------------------


def test_a_pause_continued_by_a_later_run_renders_the_route_the_wait_renders(
    make, waited_in_place,
):
    """The same retried attempt, its first stage stopped by a capacity stop
    carrying no reset, so the process ends paused. A later run — a runner that
    never saw the verdict — continues the stage and then verifies, and each
    is rendered the route the in-place wait rendered it."""
    expected = reference_routes(waited_in_place)
    subject = bounded(make("paused-then-continued"))
    stopped = Continuing(subject, [FAILED],
                         stops={RETRIED_ATTEMPTS_FIRST_TURN: ends_the_process()})
    run(subject, stopped)
    assert subject.state()["status"] == "paused"
    assert route(stopped.prompts_of(WRITING)[-1]) == expected[WRITING]

    continued = Continuing(subject, [PASS])
    assert run(subject, continued) == 0
    assert continued.calls == [WRITING, VERIFYING]
    assert route(continued.prompts_of(WRITING)[0]) == expected[WRITING]
    assert route(continued.prompts_of(VERIFYING)[0]) == expected[VERIFYING]


def test_a_re_run_after_a_check_that_could_not_run_renders_the_route_the_wait_renders(
    make, waited_in_place,
):
    """The same retried attempt, the machine's verification runner withdrawn
    once its first stage has done its work, so the fresh-clone check before
    the verifier's turn cannot run and the run stops. The runner is provided
    again and a resume re-runs the check and takes the verifier's turn, in a
    runner that never saw the verdict: that turn is rendered the route the
    in-place wait rendered the verification."""
    expected = reference_routes(waited_in_place)
    subject = bounded(make("re-run-after-the-check"))
    stopped = Continuing(subject, [FAILED],
                         withdraws_after=RETRIED_ATTEMPTS_FIRST_TURN)
    assert run(subject, stopped) == 2
    assert rerun.recorded(subject, story_coordinator.UNRUN_CHECK) == \
        story_coordinator.UNRUN_CLEAN_CLONE
    assert route(stopped.prompts_of(WRITING)[-1]) == expected[WRITING]

    subject.provide(rerun.RUNNER)
    resumed = Continuing(subject, [PASS])
    assert run(subject, resumed) == 0
    assert resumed.calls == [VERIFYING]
    assert route(resumed.prompts_of(VERIFYING)[0]) == expected[VERIFYING]


# --------------------------------------------------------------------------
# A pass routed since, and a re-entry, render no route
# --------------------------------------------------------------------------


#: The clearing the correction pass makes of the route as it routes, taken
#: out: with it gone, the pass's stages are told the retry routed them. The
#: comment above it is what makes this anchor the correction pass's clearing
#: and not the repair pass's, which is spelled the same.
CORRECTION_KEEPS_THE_ROUTE = (
    "                        # is given a fresh-clone run of its own.\n"
    "                        state.routed_category, state.routed_stage = \"\", \"\"\n",
    "                        # is given a fresh-clone run of its own.\n")

#: The clearing the repair pass makes of the route as it routes, taken out:
#: with it gone, the pass's stages are told the retry routed them. The comment
#: line above it is the repair pass's own, which is what makes this anchor the
#: repair pass's clearing and not the correction pass's.
REPAIR_KEEPS_THE_ROUTE = (
    "                        # stage is told comes off the record just written.\n"
    "                        state.routed_category, state.routed_stage = \"\", \"\"\n",
    "                        # stage is told comes off the record just written.\n")

#: The reset a re-entry makes of the route with the retry count, taken out:
#: with it gone, the entry the resume opens starts on the stopped attempt's
#: route.
RE_ENTRY_KEEPS_THE_ROUTE = (
    "        state.routed_category = \"\"\n        state.routed_stage = \"\"\n", "")


def mutant(replacement: tuple[str, str], tmp_path: Path, name: str):
    """The working-tree coordinator with one replacement made, as its own
    module; `orchestration/` is never written to."""
    return conftest.load_mutant(rerun.COORDINATOR_PATH, [replacement],
                                name=f"mutant_route_{name}", tmp_path=tmp_path)


def routed_since(make, loaded: Path, name: str, routing: dict,
                 module=story_coordinator):
    """A retry, then the passing verdict `routing`, whose finding routes a
    pass into the stage the retry went to, then a pass. Returns the subject,
    the retried attempt's two prompts, and the pass's and the verification
    it returns to."""
    subject = make(name)
    runner = Continuing(subject, [FAILED, routing, PASS])
    assert rerun.drive(subject, runner, harness=loaded, module=module,
                       sleep=lambda _seconds: None,
                       clock=capacity.fixed_clock) == 0
    assert runner.calls == [WRITING, VERIFYING] * 3
    _, retried, entered = runner.prompts_of(WRITING)
    _, retried_verdict, returned = runner.prompts_of(VERIFYING)
    return subject, (retried, retried_verdict), (entered, returned)


def corrected_since(make, loaded: Path, name: str, module=story_coordinator):
    """A retry, then a passing verdict carrying a correctable finding, which
    routes a correction pass into the stage the retry went to, then a pass."""
    return routed_since(make, loaded, name, CORRECTING, module)


def repaired_since(make, loaded: Path, name: str, module=story_coordinator):
    """A retry, then a passing verdict carrying a repairable finding, which
    routes a repair pass into the stage the retry went to, then a pass."""
    return routed_since(make, loaded, name, REPAIRING, module)


def test_a_correction_pass_routed_since_renders_no_category_and_no_destination(
    make, harness, tmp_path,
):
    """The retried attempt's own stages are rendered the route; the
    correction pass's stage, and the verification it returns to, are rendered
    the retry iteration — the retry still counts — and neither the category
    nor the destination, and the run ends on a state carrying no route.

    The control is the same run under a coordinator whose correction pass
    does not clear the route: the same reading finds the route rendered to
    the pass's stages."""
    loaded = rerun.materialize(WITH_A_CORRECTION_PASS,
                               harness.parent / "harness-with-a-correction-pass")
    subject, retried, passed = corrected_since(make, loaded, "correction-since")

    for prompt in retried:
        assert route(prompt) == {"retry_category": CATEGORY,
                                 "retry_stage": DESTINATION}
    for prompt in passed:
        assert retry_state(prompt) is not None
        assert route(prompt) == {}
    assert subject.state()[ROUTED_CATEGORY] == ""
    assert subject.state()[ROUTED_STAGE] == ""

    kept = mutant(CORRECTION_KEEPS_THE_ROUTE, tmp_path, "kept-by-the-pass")
    _, _, passed = corrected_since(make, loaded, "correction-kept", kept)
    for prompt in passed:
        assert route(prompt) == {"retry_category": CATEGORY,
                                 "retry_stage": DESTINATION}


def test_a_repair_pass_routed_since_renders_no_category_and_no_destination(
    make, harness, tmp_path,
):
    """The retried attempt's own stages are rendered the route; the repair
    pass's stage, and the verification it returns to, are rendered the retry
    iteration — the retry still counts — and neither the category nor the
    destination, and the run ends on a state carrying no route. That the
    third turn of the writing stage is the repair pass, and not a retry or a
    correction, is read off the pass record the run wrote.

    The control is the same run under a coordinator whose repair pass does
    not clear the route: the same reading finds the route rendered to the
    pass's stages. Its anchor occurs once in the coordinator, so the clearing
    it takes out is the repair pass's alone and the correction pass's stays."""
    loaded = rerun.materialize(WITH_A_REPAIR_PASS,
                               harness.parent / "harness-with-a-repair-pass")
    subject, retried, passed = repaired_since(make, loaded, "repair-since")

    record = json.loads((subject.run_dir / story_coordinator.repair_pass_result_file(
        REPAIR_ARTIFACT, 1)).read_text(encoding="utf-8"))
    assert record["stage"] == DESTINATION
    assert subject.state()["repair_pass_count"] == 1
    assert subject.state()["correction_pass_count"] == 0

    for prompt in retried:
        assert route(prompt) == {"retry_category": CATEGORY,
                                 "retry_stage": DESTINATION}
    for prompt in passed:
        assert retry_state(prompt) is not None
        assert route(prompt) == {}
    assert subject.state()[ROUTED_CATEGORY] == ""
    assert subject.state()[ROUTED_STAGE] == ""

    source = rerun.COORDINATOR_PATH.read_text(encoding="utf-8")
    assert source.count(REPAIR_KEEPS_THE_ROUTE[0]) == 1
    assert source.count(CORRECTION_KEEPS_THE_ROUTE[0]) == 1
    kept = mutant(REPAIR_KEEPS_THE_ROUTE, tmp_path, "kept-by-the-repair")
    _, _, passed = repaired_since(make, loaded, "repair-kept", kept)
    for prompt in passed:
        assert route(prompt) == {"retry_category": CATEGORY,
                                 "retry_stage": DESTINATION}


def re_entered(make, harness: Path, name: str, module=story_coordinator):
    """A retry, then a verdict that recommends none, which stops the run; a
    developer commits a fix on the branch and resumes, which re-enters."""
    subject = make(name)
    stopped = Continuing(subject, [FAILED, DECLINED])
    assert rerun.drive(subject, stopped, module=module) == 2
    rerun.commit_on_the_branch(subject, harness)
    resumed = Continuing(subject, [PASS])
    assert rerun.drive(subject, resumed, module=module) == 0
    assert subject.state()["resume_count"] == 1
    return stopped, resumed


def test_a_re_entry_renders_no_retry_state_and_opens_on_no_route(
    make, harness, tmp_path,
):
    """The entry the resume opens is a new attempt no retry routed, so the
    stage it enters is rendered no retry state and opens on a state carrying
    no route — while the stopped run's own verifier turn opened on the route
    and was rendered it.

    The control is the same run under a coordinator whose re-entry does not
    reset the route: the entered stage opens on the stopped attempt's
    route."""
    stopped, resumed = re_entered(make, harness, "re-entered")
    at_the_stop = stopped.states[-1]
    assert (at_the_stop[ROUTED_CATEGORY], at_the_stop[ROUTED_STAGE]) == \
        (CATEGORY, DESTINATION)
    assert route(stopped.prompts_of(VERIFYING)[-1]) == {
        "retry_category": CATEGORY, "retry_stage": DESTINATION}

    entered = resumed.states[0]
    assert (entered[ROUTED_CATEGORY], entered[ROUTED_STAGE]) == ("", "")
    assert retry_state(resumed.prompts[0][1]) is None

    kept = mutant(RE_ENTRY_KEEPS_THE_ROUTE, tmp_path, "kept-by-the-re-entry")
    _, resumed = re_entered(make, harness, "re-entered-kept", kept)
    entered = resumed.states[0]
    assert (entered[ROUTED_CATEGORY], entered[ROUTED_STAGE]) == \
        (CATEGORY, DESTINATION)


# --------------------------------------------------------------------------
# A verifier continued after a pause keeps the run its verification was given
# --------------------------------------------------------------------------


#: Event kinds the reading below is made of, each held to being one the
#: execution history declares.
SUITE_RUN_STARTED = rerun.kind("suite-rerun-started")
NOTE = rerun.kind("note")
PAUSED = rerun.kind("capacity-paused")


def answers_before_each_verifier_turn(history: list[dict]) -> list[list[str]]:
    """The fresh-clone answers — a run's announcement, or a reuse note —
    made before each verifier start, since the verifier start before it, by
    kind: one list per start, so a turn given none and one given two are told
    apart. Both are written under the verifier, which tells the fresh-clone
    run's announcement from the suite census's, announced under the kind both
    share but under the stage it is declared on."""
    reuse = story_coordinator.reused_fresh_clone_note("")
    answers: list[list[str]] = []
    since: list[str] = []
    for entry in history:
        if entry.get("stage") == VERIFYING and (
                entry["event"] == SUITE_RUN_STARTED
                or (entry["event"] == NOTE
                    and entry["message"].startswith(reuse))):
            since.append(entry["event"])
        elif entry["event"] == rerun.STAGE_STARTED and \
                entry.get("stage") == VERIFYING:
            answers.append(since)
            since = []
    return answers


def kept_record(subject: rerun.Subject) -> str:
    """The retained record of the run the verification was given, as the
    state names it."""
    name = subject.state()["verification_run"]["result_path"]
    return (subject.run_dir / name).read_text(encoding="utf-8")


#: Invocations of a passing run: the writing stage, then the verifier, the
#: one these runs stop.
VERIFIERS_TURN = 1

#: How every note saying the run a verification was given is set aside
#: opens, read off the coordinator's own composition of one rather than
#: typed here.
SET_ASIDE = story_coordinator.kept_fresh_clone_set_aside_note(
    {}, None).partition(", because")[0]


def set_aside_notes(history: list[dict]) -> list[int]:
    """Where in the history a note under the verifier says the run its
    verification was given is set aside."""
    return [at for at, entry in enumerate(history)
            if entry["event"] == NOTE and entry.get("stage") == VERIFYING
            and entry["message"].startswith(SET_ASIDE)]


def verifier_starts(history: list[dict]) -> list[int]:
    return [at for at, entry in enumerate(history)
            if entry["event"] == rerun.STAGE_STARTED
            and entry.get("stage") == VERIFYING]


def output_of(subject: rerun.Subject, run: dict) -> Path:
    """The retained output of a run the state names."""
    path = Path(run["output_path"])
    return path if path.is_absolute() else subject.run_dir / path


@pytest.mark.parametrize("continued_by", ["the same process", "a later process"])
def test_a_verifier_continued_after_a_pause_is_given_the_run_its_verification_was_given(
    make, continued_by,
):
    """The verifier's turn stopped for capacity, then continued — the wait
    taken in the same process, or the process ended and a later run
    continuing it. One fresh-clone run is made, before the stopped turn; none,
    and no reuse, before the continued one; and the continued turn's prompt
    carries the record of that same run, which the state still names as the
    run its verification was given.

    The control is the stopped turn itself, read the same way: one run was
    announced before it. No note says the kept run is set aside, an absence
    whose control is the same pause over a tree changed during it, below,
    where the same reading finds the note."""
    subject = bounded(make(f"verifier-paused-{continued_by.replace(' ', '-')}"))
    if continued_by == "the same process":
        runner = Continuing(subject, [PASS],
                            stops={VERIFIERS_TURN: waits_in_place()})
        assert run(subject, runner) == 0
        prompts = runner.prompts_of(VERIFYING)
    else:
        stopped = Continuing(subject, [PASS],
                             stops={VERIFIERS_TURN: ends_the_process()})
        run(subject, stopped)
        assert subject.state()["status"] == "paused"
        continued = Continuing(subject, [PASS])
        assert run(subject, continued) == 0
        assert continued.calls == [VERIFYING]
        prompts = stopped.prompts_of(VERIFYING) + continued.prompts_of(VERIFYING)

    history = subject.history()
    starts = [at for at, entry in enumerate(history)
              if entry["event"] == rerun.STAGE_STARTED
              and entry.get("stage") == VERIFYING]
    [pause] = [at for at, entry in enumerate(history) if entry["event"] == PAUSED]

    assert len(prompts) == 2
    # The stopped turn, then the pause, then the continued turn.
    assert len(starts) == 2 and starts[0] < pause < starts[1]
    assert answers_before_each_verifier_turn(history) == [[SUITE_RUN_STARTED], []]
    assert sum(entry["event"] == SUITE_RUN_STARTED
               and entry.get("stage") == VERIFYING for entry in history) == 1
    assert subject.state()["verification_run"]["verification"] == 1
    assert set_aside_notes(history) == []
    record = kept_record(subject)
    for prompt in prompts:
        assert record.strip() in rendered(prompt, SUITE_RECORD)


# --------------------------------------------------------------------------
# A verifier continued over a tree changed during its pause is given a run of
# that tree
# --------------------------------------------------------------------------


#: What the developer commits on the story branch while the run is paused: a
#: change to the tracked file the writing stage wrote, so the tree the
#: continued verifier judges is not the one the run before the pause tested.
HAND_FIX = "print('a fix the developer committed while the run was paused')\n"


@dataclasses.dataclass
class KeptRun:
    """The run the verification was given, as the state named it during the
    pause, and the bytes its retained record and output held then."""
    run: dict
    record: bytes
    output: bytes


def the_kept_run(subject: rerun.Subject) -> KeptRun:
    """The run the state names as the one the verification was given, with
    the bytes of its retained record and output as they are now."""
    kept = dict(subject.state()["verification_run"])
    return KeptRun(kept, (subject.run_dir / kept["result_path"]).read_bytes(),
                   output_of(subject, kept).read_bytes())


def commit_a_change_on_the_branch(subject: rerun.Subject) -> KeptRun:
    """Read the run the verification was given and its retained pair, then
    commit a change to a tracked file on the story branch of the run's tree."""
    before = the_kept_run(subject)
    rerun.write(subject.tree / rerun.APP, HAND_FIX)
    conftest.commit_setup(subject.tree, "a fix committed while the run was paused")
    return before


def committing_during_the_wait(subject: rerun.Subject,
                               made: list[KeptRun]):
    """A sleep for the in-place wait that commits the change once, on the
    wait's first piece, so the change lands between the stopped turn and its
    restart in the same process."""
    def sleep(_seconds):
        if not made:
            made.append(commit_a_change_on_the_branch(subject))
    return sleep


@pytest.mark.parametrize("continued_by", ["the same process", "a later process"])
def test_a_verifier_continued_over_a_tree_changed_during_its_pause_is_given_a_run_of_that_tree(
    make, continued_by,
):
    """The verifier's turn stopped for capacity and a change committed on the
    story branch during the pause — during the wait in the same process, or
    between the process that paused and a later run continuing it. The run
    the verification was given tested the tree before the change, so it is
    set aside: a note after the pause and before the continued turn says so,
    for the reason that the tree changed, naming that run's retained record.
    One fresh-clone run is announced before the stopped turn and one before
    the continued turn — a run and not a reuse, since the changed tree
    matches no earlier pass. The state names the new run, under a retained
    record other than the earlier run's, and the continued turn's prompt
    carries the new run's record and not the earlier one's. The earlier run's
    retained record and output are still at their paths, holding the bytes
    they held before the change.

    The controls: the stopped turn's prompt carries the earlier run's record,
    which the same reading finds absent from the continued turn's; and the
    same pause over an unchanged tree, above, writes no note the reading here
    finds."""
    subject = bounded(make(
        f"verifier-paused-changed-{continued_by.replace(' ', '-')}"))
    made: list[KeptRun] = []
    if continued_by == "the same process":
        runner = Continuing(subject, [PASS],
                            stops={VERIFIERS_TURN: waits_in_place()})
        assert rerun.drive(subject, runner,
                           sleep=committing_during_the_wait(subject, made),
                           clock=capacity.fixed_clock) == 0
        prompts = runner.prompts_of(VERIFYING)
    else:
        stopped = Continuing(subject, [PASS],
                             stops={VERIFIERS_TURN: ends_the_process()})
        run(subject, stopped)
        assert subject.state()["status"] == "paused"
        made.append(commit_a_change_on_the_branch(subject))
        continued = Continuing(subject, [PASS])
        assert run(subject, continued) == 0
        assert continued.calls == [VERIFYING]
        prompts = stopped.prompts_of(VERIFYING) + continued.prompts_of(VERIFYING)
    assert made, "no change was committed during the pause"
    [before] = made
    assert before.run["fingerprint"], "the run before the pause read no fingerprint"

    history = subject.history()
    starts = verifier_starts(history)
    [pause] = [at for at, entry in enumerate(history) if entry["event"] == PAUSED]
    assert len(prompts) == 2
    assert len(starts) == 2 and starts[0] < pause < starts[1]
    assert answers_before_each_verifier_turn(history) == [
        [SUITE_RUN_STARTED], [SUITE_RUN_STARTED]]

    [noted] = set_aside_notes(history)
    assert pause < noted < starts[1]
    # Any fingerprint other than the kept run's: the note says the tree
    # changed, rather than that a fingerprint could not be read.
    assert history[noted]["message"] == \
        story_coordinator.kept_fresh_clone_set_aside_note(
            before.run, f"not {before.run['fingerprint']}")
    assert before.run["result_path"] in history[noted]["message"]

    now = subject.state()["verification_run"]
    assert now["result_path"] != before.run["result_path"]
    assert now["fingerprint"] and now["fingerprint"] != before.run["fingerprint"]
    given = (subject.run_dir / now["result_path"]).read_text(encoding="utf-8")
    earlier = before.record.decode("utf-8")
    assert earlier.strip() in rendered(prompts[0], SUITE_RECORD)    # control
    assert given.strip() in rendered(prompts[1], SUITE_RECORD)
    assert earlier.strip() not in rendered(prompts[1], SUITE_RECORD)

    assert (subject.run_dir / before.run["result_path"]).read_bytes() == \
        before.record
    assert output_of(subject, before.run).read_bytes() == before.output


# --------------------------------------------------------------------------
# A verifier continued where the tree's fingerprint cannot be read is given a
# run of the tree
# --------------------------------------------------------------------------


class Fingerprints:
    """The coordinator's reading of the tree's fingerprint, answering that it
    cannot be read once `unreadable` is set, and counting the readings it
    answered so."""

    def __init__(self):
        self.unreadable = False
        self.unread = 0


@pytest.fixture
def fingerprints(monkeypatch) -> Fingerprints:
    """`story_coordinator.tree_fingerprint` — the reading an in-place entry
    compares its kept run with, and a reuse compares earlier passes with —
    answering as it does until `unreadable` is set, and as a tree whose
    fingerprint cannot be read after."""
    answered = Fingerprints()
    read = story_coordinator.tree_fingerprint

    def reading(target_root, config):
        if answered.unreadable:
            answered.unread += 1
            return None
        return read(target_root, config)

    monkeypatch.setattr(story_coordinator, "tree_fingerprint", reading)
    return answered


@pytest.mark.parametrize("continued_by", ["the same process", "a later process"])
def test_a_verifier_continued_where_the_trees_fingerprint_cannot_be_read_is_given_a_run_of_the_tree(
    make, fingerprints, continued_by,
):
    """The verifier's turn stopped for capacity, and from the pause on the
    tree's fingerprint cannot be read — during the wait in the same process,
    or for the later run continuing it. Nothing on the branch changed, but the
    run the verification was given cannot be shown to stand for the tree, so
    it is set aside: a note after the pause and before the continued turn
    says so, for the reason that the fingerprint of the tree as it now stands
    could not be read, naming that run's retained record. A fresh-clone run
    is announced before the continued turn — a run and not a reuse, since a
    fingerprint that cannot be read matches no earlier pass. The continued
    turn's prompt carries the new run's record, kept under a name other than
    the set-aside run's, whose record and output hold the bytes they held at
    the pause.

    The control for the note is the unchanged-tree pause above, whose
    fingerprint is read: the same reading of its history finds no such
    note."""
    subject = bounded(make(
        f"verifier-paused-unreadable-{continued_by.replace(' ', '-')}"))
    kept: list[KeptRun] = []

    def unreadable_from_here():
        kept.append(the_kept_run(subject))
        fingerprints.unreadable = True

    if continued_by == "the same process":
        def sleep(_seconds):
            if not kept:
                unreadable_from_here()
        runner = Continuing(subject, [PASS],
                            stops={VERIFIERS_TURN: waits_in_place()})
        assert rerun.drive(subject, runner, sleep=sleep,
                           clock=capacity.fixed_clock) == 0
        prompts = runner.prompts_of(VERIFYING)
    else:
        stopped = Continuing(subject, [PASS],
                             stops={VERIFIERS_TURN: ends_the_process()})
        run(subject, stopped)
        assert subject.state()["status"] == "paused"
        unreadable_from_here()
        continued = Continuing(subject, [PASS])
        assert run(subject, continued) == 0
        assert continued.calls == [VERIFYING]
        prompts = stopped.prompts_of(VERIFYING) + continued.prompts_of(VERIFYING)
    assert kept, "the pause was never reached"
    [before] = kept
    assert fingerprints.unread, "nothing read the tree's fingerprint after the pause"

    history = subject.history()
    starts = verifier_starts(history)
    [pause] = [at for at, entry in enumerate(history) if entry["event"] == PAUSED]
    assert len(prompts) == 2
    assert len(starts) == 2 and starts[0] < pause < starts[1]
    assert answers_before_each_verifier_turn(history) == [
        [SUITE_RUN_STARTED], [SUITE_RUN_STARTED]]

    [noted] = set_aside_notes(history)
    assert pause < noted < starts[1]
    assert history[noted]["message"] == \
        story_coordinator.kept_fresh_clone_set_aside_note(before.run, None)

    now = subject.state()["verification_run"]
    assert now["result_path"] != before.run["result_path"]
    given = (subject.run_dir / now["result_path"]).read_text(encoding="utf-8")
    assert given.strip() in rendered(prompts[1], SUITE_RECORD)
    assert (subject.run_dir / before.run["result_path"]).read_bytes() == \
        before.record
    assert output_of(subject, before.run).read_bytes() == before.output


# --------------------------------------------------------------------------
# A resume's re-run of the check after a set-aside's replacement could not run
# keeps the set-aside run's pair
# --------------------------------------------------------------------------


#: A verification runner that says in its output which of its runs this is,
#: so no two runs' retained outputs hold the same bytes and one written over
#: another is told apart by its bytes alone.
COUNTING = ('n=$(cat "$0.count" 2>/dev/null || echo 0)\n'
            'n=$((n + 1))\n'
            'echo "$n" > "$0.count"\n'
            'echo "the verification runner, run $n"\n'
            'exit 0')

#: The coordinator naming a resume's re-run of the fresh-clone check by the
#: verification number alone, as every path but the in-place set-aside named
#: it before a name a recorded run holds was taken: the naming under which the
#: re-run writes over the set-aside run's pair.
RE_RUN_TAKES_THE_NUMBERS_NAME = (
    "            retained = unclaimed_retained_suite_result_file(\n",
    "            retained = retained_suite_result_file(\n"
    "                clone_artifact, name, attempt, verification,\n"
    "            ) if rerun is not None else unclaimed_retained_suite_result_file(\n")


def tracking_its_history(subject: rerun.Subject) -> rerun.Subject:
    """The subject with its history directory tracked, as this repository's
    is, committed before the run starts.

    The could-not-run module's targets ignore it, so a stop that changed
    nothing tracked commits nothing, and its resume, finding no commit to
    compare the branch against, re-enters the stage. Tracked, the history the
    run writes is work a stop commits, so a resume with the branch as the
    stop left it re-runs the check."""
    ignore = subject.root / ".gitignore"
    history = harness_config.history_dir(
        subject.root, harness_config.load_config(subject.root)
    ).relative_to(subject.root).as_posix()
    lines = ignore.read_text(encoding="utf-8").splitlines()
    tracked = [line for line in lines if line.rstrip("/") != history]
    assert len(tracked) == len(lines) - 1, "the target did not ignore its history"
    rerun.write(ignore, "".join(f"{line}\n" for line in tracked))
    conftest.commit_setup(subject.root, "the history directory tracked")
    return subject


@dataclasses.dataclass
class SetAsideThenReRun:
    """A run whose kept run was set aside, whose replacement could not run,
    and which a resume then ran again: the set-aside run with the bytes of its
    pair as they were at the pause, the state the stop left, and the resume's
    runner."""
    subject: rerun.Subject
    set_aside: KeptRun
    at_the_stop: dict
    resumed: Continuing


def set_aside_then_re_run(make, name: str,
                          module=story_coordinator) -> SetAsideThenReRun:
    """The verifier's turn stops for capacity and the process ends; a change
    is committed on the story branch; the verification runner is withdrawn,
    so the continuation sets the kept run aside and its replacement cannot
    run, and the run stops; the runner is provided again, and the run is
    resumed with the story and the branch as the stop left them."""
    subject = tracking_its_history(bounded(make(name)))
    subject.provide(rerun.RUNNER, COUNTING)
    stopped = Continuing(subject, [PASS],
                         stops={VERIFIERS_TURN: ends_the_process()})
    run(subject, stopped, module=module)
    assert subject.state()["status"] == "paused"
    before = commit_a_change_on_the_branch(subject)

    subject.withdraw(rerun.RUNNER)
    continued = Continuing(subject, [PASS])
    assert run(subject, continued, module=module) == 2
    assert continued.calls == []
    at_the_stop = subject.state()

    subject.provide(rerun.RUNNER, COUNTING)
    resumed = Continuing(subject, [PASS])
    assert run(subject, resumed, module=module) == 0
    return SetAsideThenReRun(subject, before, at_the_stop, resumed)


def named_twice(subject: rerun.Subject, runs: list[dict]) -> list[str]:
    """Every file more than one of `runs` names as its record or its output."""
    named = [*(str(subject.run_dir / run["result_path"]) for run in runs),
             *(str(output_of(subject, run)) for run in runs)]
    return sorted({path for path in named if named.count(path) > 1})


def test_a_resume_re_running_the_check_after_a_set_asides_replacement_could_not_run_keeps_the_set_aside_pair(
    make, tmp_path,
):
    """A change committed during a pause of the verifier's turn sets the kept
    run aside on the continuation, whose replacement run cannot run, so the
    run stops recorded at the fresh-clone check with the set-aside run still
    the one the state names. The resume, the runner provided again, is the
    re-run of that check, not a re-entry: its line says it runs the check and
    then takes the verifier's turn, and the verifier's is the only turn taken.
    The re-run's run is kept under a name other than the set-aside run's,
    whose retained record and output hold the bytes they held at the pause,
    before the continuation and the resume, and no file is named by two of
    the passing runs the state records.

    The control is the same run under a coordinator naming the re-run by the
    verification number alone: the same readings find the set-aside run's
    record and output written over and one file named by two passing runs."""
    made = set_aside_then_re_run(make, "set-aside-then-re-run")
    subject, before = made.subject, made.set_aside

    assert made.at_the_stop["unrun_check"][story_coordinator.UNRUN_CHECK] == \
        story_coordinator.UNRUN_CLEAN_CLONE
    assert made.at_the_stop["verification_run"]["result_path"] == \
        before.run["result_path"]
    assert len(set_aside_notes(subject.history())) == 1

    words = story_coordinator.unrun_check_words(story_coordinator.UNRUN_CLEAN_CLONE)
    line = rerun.resumed_lines(subject)[-1]
    assert (f"re-running {words} on the work as it stands and then taking "
            f"{VERIFYING}'s turn") in line
    assert made.resumed.calls == [VERIFYING]
    assert subject.state()["unrun_check"] == {}

    now = subject.state()["verification_run"]
    assert now["passed"] is True
    assert now["result_path"] != before.run["result_path"]
    assert output_of(subject, now) != output_of(subject, before.run)
    assert (subject.run_dir / before.run["result_path"]).read_bytes() == \
        before.record
    assert output_of(subject, before.run).read_bytes() == before.output
    passing = subject.state()["passing_runs"]
    assert {before.run["result_path"], now["result_path"]} <= {
        entry["result_path"] for entry in passing}
    assert named_twice(subject, passing) == []

    numbered = set_aside_then_re_run(
        make, "set-aside-then-re-run-by-number",
        mutant(RE_RUN_TAKES_THE_NUMBERS_NAME, tmp_path, "named_by_number"))
    subject, before = numbered.subject, numbered.set_aside
    assert numbered.resumed.calls == [VERIFYING]
    assert (subject.run_dir / before.run["result_path"]).read_bytes() != \
        before.record                                                # control
    assert output_of(subject, before.run).read_bytes() != before.output  # control
    assert named_twice(subject, subject.state()["passing_runs"]) != []   # control
