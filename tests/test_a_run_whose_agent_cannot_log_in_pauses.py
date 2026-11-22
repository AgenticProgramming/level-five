"""Independent validation for story-232: a run whose agent cannot log in pauses.

Every stage of a run is its own Claude CLI process, logged in with whatever
login the machine has. When that login lapses mid-run the agent stops at once,
and the harness used to treat the stop like a crash: it ran the stage again,
which failed a second later for the same reason, and then escalated. This story
makes the stop pause the run the way running out of capacity already does, and
tells the developer to log in and run `l5-run` again. This module holds that
pause, laid out along what the story turned on:

  * **where the classification is made.** The agent runner reads the flag the
    CLI puts on the message that ended the invocation, not its wording, and
    carries the answer on `AgentResult`. Every shape the story recorded is
    driven as the CLI emitted it, together with streams that talk about
    authentication without the flag, a refresh another process held, and an
    invocation cut short before its result event;
  * **what the pause does.** It is the capacity pause: no self-route, no
    retry, no counter, no escalation summary, no later prompt, the work
    committed — and it never waits in place, whatever the configured bound;
  * **what the pause says and records.** Its console line, its events.log line
    and its pause commit name the login, carry what the CLI said, say how to
    continue, point to the login section of the harness's README by the
    heading README.md gives it, and claim nothing about capacity; it is
    recorded under a kind of its own, and reaches the cross-run execution log;
  * **how it resumes.** Through the capacity pause's own resume, in a fresh
    process, with the resumed line naming no kind of pause;
  * **what reaches the agent.** The environment `l5-run` started from, unchanged,
    which is how the long-lived token the README describes reaches every stage;
  * **what the README tells a newcomer.**

The runs here are built from `tests/test_capacity_pause.py`'s own fakes — its
workflow, its target builder, its runner and its stand-in for `Popen` — so a
login pause is driven through exactly the fixture that already holds the
capacity pause, and the two can be compared run for run. The bound on waiting
is that module's own; nothing here inherits what this repository configures.
The flag's spelling is read from the agent runner, where it is declared, and
every event kind is read off the runs and the schemas rather than written here.

Every absence asserted here carries a demonstration that the same check reports
the violation it exists to catch:

  * "an unflagged stream is not a login stop" sits beside the same stream
    flagged, which is;
  * "the flag is spelled nowhere but the agent runner" sits beside the same
    scan over a copy of the coordinator with the flag planted in it;
  * "a login pause spends nothing and writes no escalation" sits beside the
    identical run whose invocation failed carrying no login stop;
  * "a login pause never sleeps" sits beside a capacity stop inside the same
    bound, which is slept;
  * "what a login pause says claims nothing about capacity and misses nothing"
    sits beside the same checks over what a capacity pause says;
  * "the resumed line names no kind of pause" sits beside the same checks over
    each pause's own line, which name theirs, each line read without the names
    the fixture chose;
  * "the agent's environment lost nothing" sits beside an agent runner mutated
    to start the agent with an environment of its own, which loses the variable;
  * "the README carries no token, personal path or account" sits beside the
    same scan over a copy with each planted.

Nothing here invokes a model, and nothing here sleeps: every wait is injected
into `run_story` and recorded.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

import conftest

import agent_runner
import harness_config
import schema_validator
import story_coordinator
from agent_runner import AgentResult, LoginStop

import test_capacity_pause as capacity
from test_capacity_pause import environment  # noqa: F401 - fixture used by name

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
AGENT_RUNNER = REPO_ROOT / "orchestration" / "agent_runner.py"
README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

STORY_ID = capacity.STORY_ID
WRITING, VERIFYING = capacity.WRITING, capacity.VERIFYING
PAUSE_EXIT_CODE = story_coordinator.PAUSE_EXIT_CODE

#: The flag the CLI puts on the message that ended an invocation which could
#: not log in, read from the one module that may know it.
FLAG = agent_runner.AUTHENTICATION_FAILED

#: A bound on waiting no harness would choose, far beyond the capacity module's
#: own, so "a login pause never waits" is shown under a ceiling that would have
#: admitted any wait the capacity fixture composes.
BOUND_FAR_BEYOND = capacity.PAUSE_BOUND * 1000


# --------------------------------------------------------------------------
# What the CLI said, and the stream it said it in
# --------------------------------------------------------------------------


#: What the CLI said in each case the story recorded: story-230 and story-231's
#: logs on 2026-11-15, and the invocations made while planning with a
#: deliberately invalid token and with a deliberately invalid API key. The last
#: is a wording nobody has recorded, standing for the further wordings the
#: CLI's own strings hold under the same flag.
LOGIN_FAILURES = {
    "an expired session that could not be refreshed":
        "Failed to authenticate: OAuth session expired and could not be refreshed",
    "an invalid long-lived token":
        "Failed to authenticate. API Error: 401 OAuth access token is invalid.",
    "an invalid API key": "Invalid API key · Fix external API key",
    "a wording nobody has recorded": "Not logged in · Please run /login",
}

EXPIRED_SESSION = LOGIN_FAILURES["an expired session that could not be refreshed"]
INVALID_TOKEN = LOGIN_FAILURES["an invalid long-lived token"]

#: Texts that speak of logging in or of authentication on an invocation the
#: CLI did not flag, the first being the recorded wording itself.
UNFLAGGED_TEXTS = [
    EXPIRED_SESSION,
    "the implementer could not authenticate against the test database",
    "the tests need a login to the staging service, which is out of scope",
]

#: What the CLI says when another of its processes held the refresh lock. It
#: flags that a server error, and it clears by retrying, so it is not a login
#: failure and keeps the self-route it gets today.
REFRESH_LOCK_HELD = (
    "OAuth token refresh is in progress in another process; retry in a minute")
SERVER_ERROR = "server_error"


def cli_stream(said: str, *, error: str | None,
               result: bool = True) -> list[dict]:
    """An invocation's event stream, shaped as the CLI emitted it on 2026-11-15.

    The agent works for a while; then the CLI appends a synthetic assistant
    message carrying what it says, with the flag on the event itself; then a
    result event carrying the same text, marked an error under the subtype a
    success carries — which is why a match on the subtype could never have
    caught it. `error` is the flag the synthetic message carries, or None for a
    message the CLI did not flag. `result` False ends the stream before the
    result event, as an invocation cut short does.
    """
    working = {"type": "assistant", "message": {
        "role": "assistant",
        "content": [{"type": "text",
                     "text": "Reading the story before changing anything."}]}}
    ending = {"type": "assistant",
              "message": {"model": "<synthetic>", "role": "assistant",
                          "content": [{"type": "text", "text": said}]},
              "is_api_error_message": True}
    if error is not None:
        ending["error"] = error
    events = [working, ending]
    if result:
        events.append({"type": "result", "subtype": "success",
                       "is_error": True, "result": said,
                       "total_cost_usd": 0.96, "terminal_reason": "api_error"})
    return events


def invoke(monkeypatch, tmp_path, events) -> AgentResult:
    """`run_agent` over `events`, exiting non-zero as each recorded case did."""
    return capacity.invoke_run_agent(monkeypatch, tmp_path, events=events,
                                     exit_code=1)


# --------------------------------------------------------------------------
# The classification, in the agent runner
# --------------------------------------------------------------------------


@pytest.mark.parametrize("said", list(LOGIN_FAILURES.values()),
                         ids=list(LOGIN_FAILURES))
def test_each_recorded_login_failure_is_classified_as_a_login_stop(
        monkeypatch, tmp_path, said):
    """Whatever the wording, the flag decides — and what the CLI said is
    carried, so a paused run can repeat it rather than paraphrase it. A login
    stop is not a capacity stop."""
    stopped = invoke(monkeypatch, tmp_path, cli_stream(said, error=FLAG))

    assert stopped.ok is False
    assert stopped.login is not None
    assert said in stopped.login.message
    assert stopped.capacity is None


@pytest.mark.parametrize("said", UNFLAGGED_TEXTS)
def test_an_unflagged_invocation_is_not_a_login_stop_whatever_it_says(
        monkeypatch, tmp_path, said):
    """A classifier that matched the wording would answer yes here. The
    control is the same stream with the flag on its ending message, which
    classifies — so the None is the missing flag deciding."""
    unflagged = invoke(monkeypatch, tmp_path, cli_stream(said, error=None))
    assert unflagged.ok is False
    assert unflagged.login is None

    flagged = invoke(monkeypatch, tmp_path, cli_stream(said, error=FLAG))
    assert flagged.login is not None


def test_a_refresh_another_process_held_is_not_a_login_stop(monkeypatch,
                                                            tmp_path):
    """The CLI flags a held refresh lock as a server error. The control is the
    same text under the login flag, which classifies."""
    contended = invoke(monkeypatch, tmp_path,
                       cli_stream(REFRESH_LOCK_HELD, error=SERVER_ERROR))
    assert contended.login is None

    flagged = invoke(monkeypatch, tmp_path,
                     cli_stream(REFRESH_LOCK_HELD, error=FLAG))
    assert flagged.login is not None


def test_an_invocation_cut_short_before_its_result_is_not_a_login_stop(
        monkeypatch, tmp_path):
    """An invocation with no result event escalates as it does today, and the
    escalation tells the developer. The control is the identical stream with
    its result event, which classifies."""
    cut_short = invoke(monkeypatch, tmp_path,
                       cli_stream(EXPIRED_SESSION, error=FLAG, result=False))
    assert cut_short.ok is False
    assert cut_short.login is None

    whole = invoke(monkeypatch, tmp_path,
                   cli_stream(EXPIRED_SESSION, error=FLAG))
    assert whole.login is not None


def test_a_result_constructed_without_a_login_field_reports_none():
    """The default is what leaves every fake runner in the suite valid. Its
    companion is a result constructed with a login stop, which carries it."""
    assert AgentResult(ok=True, result_text="done").login is None
    carried = LoginStop(message=EXPIRED_SESSION)
    assert AgentResult(ok=False, result_text="", login=carried).login is carried


def harness_sources() -> dict[str, str]:
    """Every source file under orchestration/, hooks/ and scripts/, by
    repository-relative path."""
    paths = [*(REPO_ROOT / "orchestration").glob("*.py"),
             *(REPO_ROOT / "hooks").glob("*.py"),
             *(path for path in (REPO_ROOT / "scripts").iterdir()
               if path.is_file())]
    return {path.relative_to(REPO_ROOT).as_posix():
            path.read_text(encoding="utf-8", errors="replace")
            for path in sorted(paths)}


def spelling_the_flag(sources: dict[str, str]) -> list[str]:
    """The sources that spell the CLI's login flag."""
    return sorted(name for name, text in sources.items() if FLAG in text)


def test_the_flag_is_spelled_in_the_agent_runner_and_nowhere_else():
    """The one module that may know what the CLI says is the one that spells
    it, so the coordinator can only route on the field.

    The control is the same scan over the same sources with the flag planted
    into the coordinator, which reports the coordinator — so the single answer
    above is the scan reading every source rather than reading one.
    """
    sources = harness_sources()
    runner = AGENT_RUNNER.relative_to(REPO_ROOT).as_posix()
    coordinator = "orchestration/story_coordinator.py"
    assert coordinator in sources

    assert spelling_the_flag(sources) == [runner]

    planted = {**sources,
               coordinator: sources[coordinator] + f'\nLOGIN = "{FLAG}"\n'}
    assert spelling_the_flag(planted) == sorted([runner, coordinator])


# --------------------------------------------------------------------------
# Runs that lose their login
# --------------------------------------------------------------------------


#: What a stage stopped by a lapsed login leaves in the working tree before it
#: stops, so the pause has work to commit and the commit something to be about.
APP_MID_STAGE = capacity.APP_AT_HEAD + "print('half-written when the login lapsed')\n"


class LoggedOut(capacity.Runner):
    """`tests/test_capacity_pause.py`'s fake runner, told what chosen
    invocations return instead of doing their work.

    `results` maps a zero-based invocation ordinal to the result that
    invocation returns — a login stop, a capacity stop, both, or an ordinary
    failure — after leaving half-written work in the tree, because a stage
    stopped part-way through is what the pause commit exists to protect. Every
    other invocation succeeds through the capacity runner, reporting `cost`
    where one is given, so the allowance a comparison reads is not zero for
    want of anything spent. Each invocation first reads `state.json`, so the
    "before" of a before-and-after comparison is what the harness itself had
    recorded immediately above the invocation.
    """

    def __init__(self, target_root: Path, results: dict | None = None, *,
                 cost: float | None = None):
        super().__init__(target_root)
        self.results = dict(results or {})
        self.cost = cost
        self.snapshots: list[dict] = []

    def __call__(self, prompt, *, stage, cwd=None, **keywords):
        self.snapshots.append(capacity.counters(self.target_root))
        ordinal = len(self.calls)
        if ordinal in self.results:
            self.calls.append(stage)
            capacity.write(Path(cwd) / "src" / "app.py", APP_MID_STAGE)
            return self.results[ordinal]
        result = super().__call__(prompt, stage=stage, cwd=cwd, **keywords)
        if result.ok and self.cost is not None:
            return AgentResult(ok=True, result_text=result.result_text,
                               cost_usd=self.cost)
        return result


def logged_out(said: str = EXPIRED_SESSION, *,
               also: agent_runner.CapacityStop | None = None) -> AgentResult:
    """What `run_agent` returns for an invocation the CLI flagged as unable to
    log in — with a capacity stop beside it when `also` is given."""
    return AgentResult(ok=False, result_text=said,
                       login=LoginStop(message=said), capacity=also)


def out_of_capacity(offset: float | None) -> AgentResult:
    """What `run_agent` returns for an invocation refused for capacity, its
    reset `offset` seconds from the capacity module's `NOW`.

    A run handed this is handed `capacity.fixed_clock`, so the reset is exactly
    `offset` seconds from the moment its decision reads. Set from the real
    clock, the reset is a moment that passes while the machine is busy: a
    loaded machine that reached the decision after it would read the reset as
    already past, which the coordinator reads as no reset at all, and stop
    where the case asked for a wait."""
    return AgentResult(ok=False, result_text="capacity ran out",
                       capacity=capacity.stop(offset, now=capacity.NOW))


def failed(text: str = "the stage failed at its work") -> AgentResult:
    """An ordinary failure, carrying no stop of either kind."""
    return AgentResult(ok=False, result_text=text)


def paused_by_a_lapsed_login(environment, *, name: str,
                             said: str = EXPIRED_SESSION,
                             bound: object = capacity.PAUSE_BOUND) -> tuple:
    """A run whose first invocation could not log in, and what it slept.

    Returns the target, the harness, the runner, the exit code and the
    durations the injected sleep was handed.
    """
    target, harness = environment(bound=bound, name=name)
    runner = LoggedOut(target, {0: logged_out(said)})
    slept: list[float] = []
    code = capacity.run(target, harness, runner, slept=slept)
    return target, harness, runner, code, slept


CROSS_RUN = schema_validator.load_schema(story_coordinator.CROSS_RUN_HISTORY_SCHEMA)
EVENT = story_coordinator.HISTORY_EVENT_PROPERTY

#: The cross-run log recording each point an execution reached, told apart
#: from the others by what its declaration carries rather than by its name.
OUTCOME_LOG = next(name for name, log in CROSS_RUN["properties"].items()
                   if "status" in log["items"]["properties"])
OUTCOME = CROSS_RUN["properties"][OUTCOME_LOG]["items"]["properties"]


def outcome_entries(target: Path, since: int = 0) -> list[dict]:
    """The history entries a run wrote, from `since` on, whose kind the
    outcome log's declaration routes there — in the order the run wrote them.

    A run that paused at its first invocation reached one point, its pause;
    a resumed run reaches its resume and then its outcome. So these are how a
    pause's entry and a resume's entry are found without writing their kinds.
    """
    routed = OUTCOME[EVENT]["enum"]
    return [entry for entry in capacity.history(target)[since:]
            if entry[EVENT] in routed]


def kinds(target: Path) -> set[str]:
    return {entry[EVENT] for entry in capacity.history(target)}


# --------------------------------------------------------------------------
# The pause: what it decides
# --------------------------------------------------------------------------


def test_a_login_failure_leaves_the_run_paused_at_the_stage_it_stopped_in(
        environment):
    """Status paused, the pause's own exit code, the stage it stopped in
    recorded, the stage invoked once, and nothing slept."""
    target, _, runner, code, slept = paused_by_a_lapsed_login(
        environment, name="paused")

    assert code == PAUSE_EXIT_CODE
    state = capacity.state_of(target)
    assert state["status"] == "paused"
    assert state["current_stage"] == WRITING
    assert runner.calls == [WRITING]
    assert slept == []


def test_a_login_pause_is_decided_by_the_field_and_never_by_the_text(
        environment):
    """An invocation carrying the CLI's login wording with no login stop on
    the result escalates as any failure does; one carrying a login stop and no
    text at all pauses. Together they are what "decided from a field of the
    agent result" means operationally."""
    textual, harness = environment(name="text-alone")
    runner = LoggedOut(textual, {0: failed(EXPIRED_SESSION),
                                 1: failed(EXPIRED_SESSION)})
    assert capacity.run(textual, harness, runner) == 2
    assert capacity.state_of(textual)["status"] == "escalated"

    silent, harness = environment(name="field-alone")
    runner = LoggedOut(silent, {0: AgentResult(
        ok=False, result_text="", login=LoginStop(message=EXPIRED_SESSION))})
    assert capacity.run(silent, harness, runner) == PAUSE_EXIT_CODE
    assert capacity.state_of(silent)["status"] == "paused"


def test_a_login_pause_spends_no_self_route_writes_no_escalation_and_no_later_prompt(
        environment):
    """No self-route, no retry, no escalation summary or event, and no prompt
    rendered under a later number: the stage did not fail at its work, it could
    not run.

    The control is the identical run whose invocations fail carrying the same
    words and no login stop: it self-routes, renders a second prompt, escalates
    and writes the summary — so each absence here is the pause declining rather
    than a check pointed where nothing is written. The escalation's kind is
    read off that control rather than written here.
    """
    target, _, runner, _, _ = paused_by_a_lapsed_login(environment,
                                                       name="unspent")
    run_dir = capacity.run_dir_of(target)
    evidence = story_coordinator.self_route_result_file(WRITING, 1, "*")
    summary = "escalation-summary.md"

    control, harness = environment(name="spent")
    ordinary = LoggedOut(control, {0: failed(EXPIRED_SESSION),
                                   1: failed(EXPIRED_SESSION)})
    assert capacity.run(control, harness, ordinary) == 2
    control_dir = capacity.run_dir_of(control)
    escalation = outcome_entries(control)[-1][EVENT]

    assert runner.calls == [WRITING]
    assert capacity.state_of(target)["self_route_count"] == 0
    assert capacity.state_of(target)["retry_count"] == 0
    assert list(run_dir.glob(evidence)) == []
    assert not (run_dir / summary).exists()
    assert escalation not in kinds(target)
    assert capacity.prompt_files(target) == [
        story_coordinator.prompt_file(WRITING, 1)]

    assert ordinary.calls == [WRITING, WRITING]
    assert capacity.state_of(control)["self_route_count"] == \
        capacity.SELF_ROUTE_BUDGET
    assert list(control_dir.glob(evidence)) != []
    assert (control_dir / summary).is_file()
    assert escalation in kinds(control)
    assert len(capacity.prompt_files(control)) > 1


def test_a_login_pause_spends_no_counter(environment):
    """Every counter `tests/test_capacity_pause.py` names, read off
    `state.json` inside the invocation that pauses and again once the process
    has returned. The allowance is non-zero going in, so the equality is the
    pause leaving it alone rather than two zeroes agreeing. The control is an
    ordinary failure at the same invocation, which moves a counter."""
    target, harness = environment(name="counters")
    runner = LoggedOut(target, {1: logged_out()}, cost=2.5)
    assert capacity.run(target, harness, runner) == PAUSE_EXIT_CODE

    before = runner.snapshots[1]
    assert before["entry_cost_usd"] > 0
    assert capacity.counters(target) == before

    control, harness = environment(name="counters-control")
    ordinary = LoggedOut(control, {1: failed()}, cost=2.5)
    capacity.run(control, harness, ordinary)
    assert capacity.counters(control) != ordinary.snapshots[1]


@pytest.mark.parametrize("bound", [capacity.PAUSE_BOUND, BOUND_FAR_BEYOND])
def test_a_login_pause_never_waits_in_place_whatever_the_bound(environment,
                                                               bound):
    """The strongest case: the invocation reports a login stop and, beside it,
    a capacity stop whose reset falls inside the bound. Waiting cannot clear a
    lapsed login, so the run exits paused and the injected sleep is never
    called.

    The login stop decides what is recorded too: no capacity pause is written.

    The control is the same capacity stop alone under the same bound, which is
    slept to and recorded as a capacity pause — so the empty list and the
    missing kind are the login stop deciding rather than a reset the harness
    could not use or a kind it never writes.
    """
    target, harness = environment(bound=bound, name="login-and-capacity")
    runner = LoggedOut(target, {0: logged_out(
        also=capacity.stop(capacity.INSIDE_THE_BOUND, now=capacity.NOW))})
    slept: list[float] = []
    assert capacity.run(target, harness, runner, slept=slept,
                        clock=capacity.fixed_clock) == PAUSE_EXIT_CODE
    assert slept == []
    assert capacity.state_of(target)["status"] == "paused"
    assert capacity.PAUSE_EVENT_KIND not in kinds(target)

    control, harness = environment(bound=bound, name="capacity-alone")
    waited: list[float] = []
    alone = LoggedOut(control, {0: out_of_capacity(capacity.INSIDE_THE_BOUND)})
    assert capacity.run(control, harness, alone, slept=waited,
                        clock=capacity.fixed_clock) == 0
    # The capacity stop alone is waited for, in pieces, to its reset and the
    # margin after it — set against the clock both runs are handed, so how
    # long the machine took to reach the decision moves neither.
    assert waited
    assert sum(waited) == float(capacity.INSIDE_THE_BOUND + capacity.MARGIN)
    assert capacity.PAUSE_EVENT_KIND in kinds(control)


# --------------------------------------------------------------------------
# What the pause says
# --------------------------------------------------------------------------


#: What a login pause's text must say about where the guidance is.
WHERE_THE_GUIDANCE_IS = "where the README's guidance is"


def readme_title() -> str:
    """The name the harness's README gives the harness, from its title line."""
    return next(line[2:].strip() for line in README.splitlines()
                if line.startswith("# "))


def what_a_login_pause_text_leaves_out(text: str, said: str) -> list[str]:
    """What the criterion asks a login pause's text to say, and this one does
    not: that the stage's agent could not log in, what the CLI reported, how
    to continue, and where the guidance on a long-lived token is.

    Where the guidance is means the harness's README by the name its title
    gives the harness, and the section by the heading README.md gives it,
    both read off README.md: the harness runs against other repositories, so
    a text saying only "the README" would send a developer to the target's
    own, which has no such section.
    """
    lowered = text.lower()
    asked = {
        "that the stage's agent could not log in":
            "log in" in lowered and WRITING in text,
        "what the CLI reported": said in text,
        "that logging in again or replacing the token continues it":
            "log in" in lowered and "token" in lowered,
        "that running l5-run for the story continues it":
            "l5-run" in text and STORY_ID in text,
        WHERE_THE_GUIDANCE_IS: ("README" in text and readme_title() in text
                                and login_section_heading() in text),
    }
    return sorted(what for what, present in asked.items() if not present)


def claims_capacity(text: str) -> bool:
    return "capacity" in text.lower()


def names_a_login(text: str) -> bool:
    lowered = text.lower()
    return "log in" in lowered or "login" in lowered


def without_the_fixtures_names(text: str) -> str:
    """`text` with the names the capacity fixture chose removed — its
    workflow's and its stages' — so asking what the text says about a kind of
    pause does not count a word the fixture happened to put in a name."""
    for name in [capacity.WORKFLOW["name"],
                 *(stage["name"] for stage in capacity.WORKFLOW["stages"])]:
        text = text.replace(name, "")
    return text


def what_a_pause_said(target: Path, printed: str) -> dict[str, str]:
    """A paused run's console line, events.log line and pause commit message.

    The pause's entry is found through the outcome log's declaration rather
    than by its kind; its line is then read off events.log and off what the
    process printed, each by the message that entry carries.
    """
    [paused] = outcome_entries(target)
    message = paused["message"]
    events = (capacity.run_dir_of(target) / "events.log").read_text(
        encoding="utf-8").splitlines()
    [logged] = [line for line in events if line.endswith(message)]
    [console] = [line for line in printed.splitlines() if line.endswith(message)]
    commit = capacity.git(capacity.run_tree(target), "log", "-1", "--format=%B")
    return {"console": console, "events.log": logged, "pause commit": commit}


def test_everything_a_login_pause_says_names_the_login_and_how_to_continue(
        environment, capsys):
    """The console, events.log and the pause commit each say the agent could
    not log in, carry what the CLI said, say that logging in again or
    replacing the token and running `l5-run` continues the run, point to the
    login section of the harness's README by the heading README.md gives it,
    and claim nothing about capacity.

    The controls are the same two checks over what a capacity pause says on
    the same fixture: it names capacity, and it leaves out what a login pause
    must say — so the two empty answers are the login pause's text deciding
    rather than checks that cannot see. And the same text with the section's
    heading taken out is reported as leaving out where the guidance is, so a
    text naming no section of the README does not pass.
    """
    target, _, _, code, _ = paused_by_a_lapsed_login(
        environment, name="says", said=INVALID_TOKEN)
    assert code == PAUSE_EXIT_CODE
    said = what_a_pause_said(target, capsys.readouterr().out)

    heading = login_section_heading()
    for where, text in said.items():
        assert what_a_login_pause_text_leaves_out(text, INVALID_TOKEN) == [], where
        assert not claims_capacity(text), where
        assert what_a_login_pause_text_leaves_out(
            text.replace(heading, ""), INVALID_TOKEN) == [WHERE_THE_GUIDANCE_IS], where

    control, _, _, _, _ = capacity.paused_at_the_first_invocation(
        environment, name="capacity-says")
    capacity_said = what_a_pause_said(control, capsys.readouterr().out)
    for where, text in capacity_said.items():
        assert what_a_login_pause_text_leaves_out(text, INVALID_TOKEN) != [], where
        assert claims_capacity(text), where


# --------------------------------------------------------------------------
# What the pause records
# --------------------------------------------------------------------------


HISTORY_SCHEMA = capacity.HISTORY_SCHEMA


def test_a_login_pause_is_recorded_under_a_kind_of_its_own(environment):
    """Run beside a capacity pause of the same fixture, the two histories
    differ in exactly one kind each: the login pause's own, and the capacity
    pause's, which is still the kind it has today. The login pause's kind is
    declared by the run-history schema, routed to the cross-run execution log,
    and the written history validates with it present.

    The control for the validation is the same history with that entry's kind
    replaced by one the schema does not declare, which is reported — so the
    empty answer is the declared kind being accepted.
    """
    target, _, _, _, _ = paused_by_a_lapsed_login(environment, name="kind")
    control, _, _, _, _ = capacity.paused_at_the_first_invocation(
        environment, name="capacity-kind")

    own = kinds(target) - kinds(control)
    assert len(own) == 1, own
    [kind] = own
    assert kinds(control) - kinds(target) == {capacity.PAUSE_EVENT_KIND}

    assert kind in HISTORY_SCHEMA["items"]["properties"][EVENT]["enum"]
    assert kind in OUTCOME[EVENT]["enum"]

    written = capacity.history(target)
    assert schema_validator.validate(written, HISTORY_SCHEMA) == []
    undeclared = [{**entry, EVENT: "not-a-declared-kind"}
                  if entry[EVENT] == kind else entry for entry in written]
    assert schema_validator.validate(undeclared, HISTORY_SCHEMA) != []


def committed_outcome_records(target: Path, revision: str = "HEAD") -> list[dict]:
    """The outcome log of this story's history segment, as `revision` carries
    it in the tree the run worked in."""
    relative = harness_config.history_segment(
        Path(harness_config.DEFAULT_HISTORY_DIR), STORY_ID) / OUTCOME_LOG
    shown = capacity.git(capacity.run_tree(target), "show",
                         f"{revision}:{relative.as_posix()}")
    return [json.loads(line) for line in shown.splitlines() if line.strip()]


def test_a_login_pause_reaches_the_execution_log_inside_its_own_commit(
        environment):
    """One line, with a status the log declares and not the capacity pause's,
    and carried by the pause's own commit."""
    target, _, _, _, _ = paused_by_a_lapsed_login(environment, name="cross-run")
    control, _, _, _, _ = capacity.paused_at_the_first_invocation(
        environment, name="capacity-cross-run")

    [record] = committed_outcome_records(target)
    assert record["status"] in OUTCOME["status"]["enum"]
    assert record["story_id"] == STORY_ID
    [capacity_record] = committed_outcome_records(control)
    assert record["status"] != capacity_record["status"]


# --------------------------------------------------------------------------
# The commit the pause leaves, and the readers that must not confuse it
# --------------------------------------------------------------------------


def test_a_login_pause_commits_the_work_and_is_read_as_a_pause_only(
        environment):
    """The capacity pause's two-commit shape: the tree is clean, the
    half-written work is inside the commit, and both commits are read as this
    story's pause by the pause reader and as nothing by the escalation reader.

    The controls are each reader over an escalation's own subject — the
    escalation reader answers and the pause reader does not — and the head
    reader `_complete` amends on, which answers once an escalation commit is
    put on top of the same target.
    """
    target, _, _, _, _ = paused_by_a_lapsed_login(environment, name="commits")
    tree = capacity.run_tree(target)

    assert capacity.git(tree, "status", "--porcelain").strip() == ""
    assert capacity.git(tree, "show", "HEAD:src/app.py") == APP_MID_STAGE
    top_two = capacity.subjects(target)[:2]
    assert [story_coordinator.paused_story(one) for one in top_two] == \
        [STORY_ID, STORY_ID]
    assert [story_coordinator.escalated_story(one) for one in top_two] == \
        [None, None]
    assert story_coordinator._head_escalated(target) is None

    escalation = story_coordinator.escalation_commit_subject(STORY_ID, WRITING)
    assert story_coordinator.escalated_story(escalation) == STORY_ID
    assert story_coordinator.paused_story(escalation) is None
    subprocess.run(["git", "-C", str(target), "commit", "-q", "--allow-empty",
                    "-m", escalation], check=True)
    assert story_coordinator._head_escalated(target) == STORY_ID


# --------------------------------------------------------------------------
# The resume
# --------------------------------------------------------------------------


def resumed(target: Path, harness: Path) -> tuple[LoggedOut, dict]:
    """A fresh process run on a paused target, and the entry recording that
    the run resumed — the first point that process reached."""
    since = len(capacity.history(target))
    runner = LoggedOut(target)
    assert capacity.run(target, harness, runner) == 0
    return runner, outcome_entries(target, since)[0]


def test_a_login_pause_resumed_in_a_fresh_process_continues_where_it_stopped(
        environment):
    """A second `run_story`, with nothing carried in memory, enters the stage
    the run paused in with every counter as the pause left it, and runs to
    completion."""
    target, harness, first, code, _ = paused_by_a_lapsed_login(
        environment, name="fresh")
    assert code == PAUSE_EXIT_CODE
    left = capacity.counters(target)

    second, _ = resumed(target, harness)

    assert second.calls == [WRITING, VERIFYING]
    assert second.snapshots[0] == left
    assert capacity.state_of(target)["status"] == "completed"


def test_both_pauses_resume_through_one_resume_whose_line_names_neither(
        environment):
    """The login pause takes the capacity pause's resume: the line recording
    it is the same line, under the same kind. And that line names no kind of
    pause, because a resume in a fresh process reads only `state.json`, which
    records none. The line carries the workflow's name, which the fixture
    chose, so each check reads the line without the fixture's names.

    The control for the last is the same two checks over each pause's own
    line: the capacity pause's names capacity and the login pause's names the
    login.
    """
    login_target, harness, _, _, _ = paused_by_a_lapsed_login(
        environment, name="login-resume")
    [login_paused] = outcome_entries(login_target)
    _, login_resumed = resumed(login_target, harness)

    capacity_target, harness, _, _, _ = capacity.paused_at_the_first_invocation(
        environment, name="capacity-resume")
    [capacity_paused] = outcome_entries(capacity_target)
    _, capacity_resumed = resumed(capacity_target, harness)

    assert login_resumed[EVENT] == capacity_resumed[EVENT]
    assert login_resumed["message"] == capacity_resumed["message"]
    for line in (login_resumed["message"], capacity_resumed["message"]):
        assert not claims_capacity(without_the_fixtures_names(line)), line
        assert not names_a_login(without_the_fixtures_names(line)), line

    assert claims_capacity(without_the_fixtures_names(capacity_paused["message"]))
    assert names_a_login(without_the_fixtures_names(login_paused["message"]))


# --------------------------------------------------------------------------
# What reaches the agent
# --------------------------------------------------------------------------


class StartedWith(capacity.FakePopen):
    """`tests/test_capacity_pause.py`'s stand-in for `Popen`, keeping the
    keywords each process was started with."""

    started: list[dict] = []

    def __init__(self, cmd, **kwargs):
        StartedWith.started.append(dict(kwargs))
        super().__init__(cmd, **kwargs)


def environment_an_agent_sees(started: dict) -> dict:
    """The environment a process started with these keywords sees: the one it
    was handed, or — handed none — the environment of the process that
    started it."""
    handed = started.get("env")
    return dict(os.environ) if handed is None else dict(handed)


def start_an_agent(module, monkeypatch, tmp_path) -> dict:
    """Start one agent through `module.run_agent`, and return the keywords its
    process was started with."""
    monkeypatch.setattr(capacity.FakePopen, "events",
                        [{"type": "result", "result": "done"}])
    monkeypatch.setattr(capacity.FakePopen, "exit_code", 0)
    monkeypatch.setattr(StartedWith, "started", [])
    monkeypatch.setattr(agent_runner.subprocess, "Popen", StartedWith)
    module.run_agent("prompt", stage=WRITING, cwd=tmp_path,
                     log_path=tmp_path / "agent.log",
                     permission_mode="acceptEdits", model=None,
                     allowed_tools=["Bash(grep:*)"])
    [started] = StartedWith.started
    return started


#: A value no real credential has, for the variables below.
NOT_A_TOKEN = "not-a-real-token-only-this-test-sets"

#: An environment variable only this module sets, and the one the README tells
#: users to put their long-lived token in.
PASSED_THROUGH = ["L5_A_VARIABLE_ONLY_THIS_TEST_SETS", "CLAUDE_CODE_OAUTH_TOKEN"]


@pytest.mark.parametrize("name", PASSED_THROUGH)
def test_a_variable_present_where_the_run_starts_reaches_the_agent_unchanged(
        monkeypatch, tmp_path, name):
    """The README depends on this: the harness never reads, stores or passes
    the token, so the only way it reaches a stage is by the agent inheriting
    the environment `l5-run` started from.

    The control is an agent runner mutated to start the agent with an
    environment of its own, under which the same check reports the variable
    gone — so the answer above is the inheritance and not a check that would
    accept anything.
    """
    monkeypatch.setenv(name, NOT_A_TOKEN)

    started = start_an_agent(agent_runner, monkeypatch, tmp_path)
    assert environment_an_agent_sees(started).get(name) == NOT_A_TOKEN

    isolating = conftest.load_mutant(
        AGENT_RUNNER,
        [("            cwd=cwd,\n            text=True,\n        )\n",
          "            cwd=cwd,\n            text=True,\n            env={},\n"
          "        )\n")],
        name="agent_runner_starting_agents_in_an_environment_of_its_own",
        tmp_path=tmp_path)
    isolated = start_an_agent(isolating, monkeypatch, tmp_path)
    assert environment_an_agent_sees(isolated).get(name) is None


# --------------------------------------------------------------------------
# What the README tells a newcomer
#
# The README is the subject here, so it is read as shipped.
# --------------------------------------------------------------------------


def readme_sections(text: str) -> dict[str, str]:
    """Each second-level section of a README, by its heading."""
    found: dict[str, str] = {}
    heading = None
    for line in text.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            found[heading] = ""
        elif heading is not None:
            found[heading] += line + "\n"
    return found


def anchor(heading: str) -> str:
    """The fragment GitHub gives a heading: lower case, punctuation other than
    hyphens dropped, spaces made hyphens."""
    kept = re.sub(r"[^\w\- ]", "", heading.lower())
    return kept.replace(" ", "-")


SECTIONS = readme_sections(README)


def login_section_heading() -> str:
    [heading] = [one for one in SECTIONS if "log in" in one.lower()]
    return heading


#: What the criterion asks the section to tell a reader new to the harness,
#: each beside the words that tell it.
THE_SECTION_TELLS = {
    "that an interactive login expires, which is why runs need their own":
        "expire",
    "how to create the token": "claude setup-token",
    "the variable runs are given it in": "CLAUDE_CODE_OAUTH_TOKEN",
    "that it goes where l5-plan starts": "l5-plan",
    "that it goes where l5-run starts": "l5-run",
    "the macOS secret store": "Keychain",
    "a Secret Service tool on Linux": "secret-tool",
    "a file only the user can read": "600",
    "that it never goes in a repository": "repository",
    "that it never goes in the configuration": ".harness/config.yaml",
    "what happens when it is revoked": "revoked",
}


def what_the_section_leaves_out(section: str) -> list[str]:
    return sorted(told for told, words in THE_SECTION_TELLS.items()
                  if words not in section)


def test_the_readme_has_a_section_on_how_runs_log_in_and_prerequisites_points_to_it():
    """One section, and the Prerequisites list links to it by its anchor."""
    heading = login_section_heading()
    prerequisites = next(text for name, text in SECTIONS.items()
                         if name.lower() == "prerequisites")
    assert f"(#{anchor(heading)})" in prerequisites


def test_the_section_tells_a_newcomer_what_the_criterion_asks():
    """Why, how to create the token, where to hand it to runs, where to keep
    it, where it must never go, and what to do when it expires or is revoked.

    The control is the same reading over the section with the command that
    creates the token removed, which reports it — so the empty answer is the
    section carrying every one rather than a reading that finds nothing
    missing in anything.
    """
    section = SECTIONS[login_section_heading()]
    assert what_the_section_leaves_out(section) == []

    without_the_command = section.replace(
        THE_SECTION_TELLS["how to create the token"], "")
    assert what_the_section_leaves_out(without_the_command) == [
        "how to create the token"]


#: What a real credential, a personal path or an account detail looks like in
#: text: a token in the shape the CLI's tokens and keys share, a home directory
#: named for a person, and an address.
SECRET_SHAPES = {
    "a token": re.compile(r"sk-ant-[A-Za-z0-9_-]{6,}"),
    "a personal path": re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+"),
    "an account": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z.]{2,}"),
}


def secrets_in(text: str) -> list[str]:
    return sorted(name for name, shape in SECRET_SHAPES.items()
                  if shape.search(text))


def test_the_readme_carries_no_token_personal_path_or_account():
    """The control is the same scan over a copy of the README with one of
    each planted, which reports all three."""
    assert secrets_in(README) == []

    planted = README + (
        "\n    export CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-NOTAREALTOKEN\n"
        "    cat /Users/someone/.config/l5/claude-token\n"
        "Logged in as someone@example.com\n")
    assert secrets_in(planted) == sorted(SECRET_SHAPES)


def paragraphs(text: str) -> list[str]:
    return [" ".join(block.split()) for block in re.split(r"\n\s*\n", text)
            if block.strip()]


def test_the_readmes_statements_about_pausing_include_a_login_pause():
    """The opening says a run pauses when an agent cannot log in, and the
    paragraph on pausing says so too and says the interrupted inspection is
    made again."""
    opening = next(one for one in paragraphs(README) if "pause" in one)
    pausing = next(one for one in paragraphs(README)
                   if one.startswith("**Pausing and resuming.**"))
    assert "log in" in opening
    assert "log in" in pausing
    assert "inspection" in pausing
