"""Independent validation for story-259 (brief #503): a stage refused for a
usage limit is recognised from the flag the CLI puts on the refusal.

A run is meant to pause, spending no retry, when a stage's agent is refused
because the account reached a usage limit or the service had no room. It used
to recognise that by matching the refusal's wording against a list of
phrases, and on 2026-11-20 the CLI worded it "You've hit your monthly spend
limit", nothing matched, and two runs spent their retry on a second refusal.
Now the refusal is recognised from the `error` flag on the assistant message
that ended the invocation, and its reset time from the structured rate-limit
record the CLI reports beside it. This module asks three things of that:

  * **the run.** A refusal the CLI flags pauses a run whatever it says — the
    2026-11-20 wording and wordings no list ever held — and one it does not
    flag fails as an ordinary failure whatever it says, the phrases the old
    list matched among them. Both are driven through the real `run_agent`
    reading a stream this module writes, inside a real `run_story`, so what
    is observed is the whole path from the CLI's output to the run's state;
  * **the reset.** Read from the record on the refused message, or from the
    rate-limit event reporting the rejection just before it, and never from
    text; and no reset time where the record is missing or unreadable, or
    where the reset is not after the moment of the refusal;
  * **where the vocabulary lives.** The flag values are spelled in the agent
    runner and in no other harness source.

The workflow, the target, the fake runner and the fake CLI process are
`tests/test_capacity_pause.py`'s, borrowed rather than rebuilt: the subject is
what a refusal does to a run, and those are its inputs. Every flag value is
read off `agent_runner`, which is where the CLI's vocabulary is declared; the
wordings and reset times here are inputs this module supplies.

Every absence asserted here carries a demonstration that the same check can
report the violation it exists to catch:

  * "a refusal the CLI did not flag is not a capacity stop" sits beside the
    identical stream with the flag on it, which is one;
  * "no reset time" for each unreadable record sits beside the same record
    with a readable reset later than the refusal, which is carried;
  * "the overloaded refusal's pause does not say a usage limit was reached"
    sits beside the refusal carrying a record of the account's limit, whose
    pause does say so;
  * "the flags are spelled in no other harness source" sits beside the same
    scan over the same sources with a flag planted into another module, which
    reports it.

Nothing here invokes a model or sleeps.
"""
import subprocess
from pathlib import Path

import pytest

import test_capacity_pause as capacity
from test_a_run_whose_agent_cannot_log_in_pauses import harness_sources
from test_capacity_pause import environment  # noqa: F401 - fixture used by name

import agent_runner
import story_coordinator
import usage_limit_question
from agent_runner import CapacityStop

STORY_ID = capacity.STORY_ID
WRITING = capacity.WRITING
PAUSED = story_coordinator.PAUSE_EXIT_CODE

#: What the CLI said on 2026-11-20, which no phrase list held.
SPEND_LIMIT = "You've hit your monthly spend limit"

#: A wording no list ever held and no later wording need resemble.
UNHEARD_OF = "Your organisation has used this month's allowance"

#: What the retired phrase list did match, carrying a reset time after a pipe
#: as the retired reset pattern read one. An unflagged refusal saying this
#: must fail as an ordinary failure, and a flagged one must not take its
#: reset from it.
AS_THE_LIST_MATCHED = "Claude AI usage limit reached|{reset}"

#: The moment the refused message records, and a reset later than it.
REFUSED_AT = capacity.REFUSED_AT
LATER_RESET = capacity.LATER_RESET

#: A second reset later than the refusal, so "which record was read" has two
#: different answers to tell apart.
OTHER_RESET = LATER_RESET + 3_600

flagged = capacity.flagged
rejected = capacity.rejected


def result_event(text: str) -> dict:
    """The result event the CLI writes after the message that ended it."""
    return {"type": "result", "is_error": True, "result": text}


def rejection_event(record: dict) -> dict:
    """A rate-limit event carrying `record`, as the stream reports one."""
    return {"type": agent_runner.RATE_LIMIT_EVENT,
            agent_runner.RATE_LIMIT_INFO: record}


def refusal(flag, text: str, *, record=None) -> list[dict]:
    """The stream an invocation the CLI ended with `flag` prints."""
    return [flagged(flag, record=record, text=text), result_event(text)]


# --------------------------------------------------------------------------
# The run: a fake CLI process behind the real run_agent, inside run_story
# --------------------------------------------------------------------------


class CliOnly:
    """`subprocess` as `agent_runner` sees it here: the real module, except
    that the process it starts is `test_capacity_pause.FakePopen`.

    Set on `agent_runner` alone, so every git command the coordinator runs
    around an invocation is the real one.
    """

    Popen = capacity.FakePopen

    def __getattr__(self, name):
        return getattr(subprocess, name)


class StreamRunner(capacity.Runner):
    """`test_capacity_pause.Runner`, whose named invocations go through the
    real `run_agent`, reading the stream this module wrote for each.

    `streams` maps an invocation ordinal to the events the CLI prints, and
    that process exits non-zero, as a refused invocation does. It edits the
    working tree first, as the borrowed runner's failures do, so a pause has
    work to commit. Every other invocation succeeds as the borrowed runner's
    do. What `run_agent` answered for each streamed invocation is kept.
    """

    def __init__(self, target_root: Path, streams: dict[int, list[dict]]):
        super().__init__(target_root)
        self.streams = dict(streams)
        self.results = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None, **keywords):
        ordinal = len(self.calls)
        if ordinal not in self.streams:
            return super().__call__(prompt, stage=stage, cwd=cwd,
                                    log_path=log_path, **keywords)
        self.calls.append(stage)
        capacity.write(Path(cwd) / "src" / "app.py", capacity.APP_MID_STAGE)
        capacity.FakePopen.events = list(self.streams[ordinal])
        capacity.FakePopen.exit_code = 1
        result = agent_runner.run_agent(prompt, stage=stage, cwd=cwd,
                                        log_path=log_path, **keywords)
        self.results.append(result)
        return result


@pytest.fixture
def through_the_cli(monkeypatch):
    """Route every `run_agent` call through the fake CLI process."""
    monkeypatch.setattr(agent_runner, "subprocess", CliOnly())


def paused_event(target: Path) -> str:
    """The message the run's one capacity-pause entry carries."""
    [entry] = [entry for entry in capacity.history(target)
               if entry["event"] == capacity.PAUSE_EVENT_KIND]
    return entry["message"]


#: Each flag the runner holds, read off its own set, with the refusal the CLI
#: ends an invocation with under it: a usage limit carries a record of the
#: account's limit, and any other refusal for capacity — the service with no
#: room — carries none.
FLAGGED_REFUSALS = {
    flag: {"record": rejected(LATER_RESET)
           if flag == agent_runner.RATE_LIMIT else None}
    for flag in agent_runner.CAPACITY_FLAGS
}


@pytest.mark.parametrize("wording", [SPEND_LIMIT, UNHEARD_OF, ""])
@pytest.mark.parametrize("flag", sorted(FLAGGED_REFUSALS))
def test_a_refusal_the_cli_flags_pauses_the_run_whatever_it_says(
        environment, through_the_cli, flag, wording):
    """Paused at the stage it was refused in, the stage invoked once, nothing
    spent and nothing escalated — whatever the refusal's text says.

    Its control is the next test: the identical stream without the flag, on
    the identical fixture, self-routes and escalates.
    """
    target, harness = environment(name="flagged")
    runner = StreamRunner(target, {0: refusal(flag, wording,
                                               **FLAGGED_REFUSALS[flag])})

    code = capacity.run(target, harness, runner, clock=capacity.fixed_clock)

    [result] = runner.results
    assert result.capacity is not None and result.capacity.signal == flag
    assert code == PAUSED
    assert capacity.state_of(target)["status"] == "paused"
    assert capacity.state_of(target)["current_stage"] == WRITING
    assert runner.calls == [WRITING]
    assert capacity.state_of(target)["self_route_count"] == 0
    assert not (capacity.run_dir_of(target) / "escalation-summary.md").exists()


@pytest.mark.parametrize("wording", [
    SPEND_LIMIT, UNHEARD_OF, AS_THE_LIST_MATCHED.format(reset=int(LATER_RESET))])
@pytest.mark.parametrize("flag", [None, "billing_error"])
def test_a_refusal_the_cli_does_not_flag_fails_as_an_ordinary_failure(
        environment, through_the_cli, flag, wording):
    """No flag, or a flag the runner does not hold, is an ordinary failure
    whatever the text says — the 2026-11-20 wording and a phrase the retired
    list matched among them: the stage re-runs itself once, as an ordinary
    failure does, and the run escalates with a summary written.

    The control is the test above, where the same stream carrying a flag the
    runner holds pauses instead.
    """
    target, harness = environment(name="unflagged")
    stream = refusal(flag, wording)
    runner = StreamRunner(target, {0: stream, 1: stream})

    code = capacity.run(target, harness, runner, clock=capacity.fixed_clock)

    assert [result.capacity for result in runner.results] == [None, None]
    assert code == 2
    assert capacity.state_of(target)["status"] == "escalated"
    assert runner.calls == [WRITING, WRITING]
    assert capacity.state_of(target)["self_route_count"] == \
        capacity.SELF_ROUTE_BUDGET
    assert (capacity.run_dir_of(target) / "escalation-summary.md").is_file()


def test_a_pause_says_a_usage_limit_only_where_the_refusal_carried_one(
        environment, through_the_cli):
    """The refusal carrying a record of the account's limit is paused as a
    usage limit; the one carrying none — the service had no room — is paused
    as the service refusing, and does not say a usage limit was reached.
    Both name the flag, so a reader of the record learns what was detected.
    """
    worded = {}
    for flag, shape in FLAGGED_REFUSALS.items():
        target, harness = environment(name=f"worded-{flag}")
        runner = StreamRunner(target, {0: refusal(flag, SPEND_LIMIT, **shape)})
        assert capacity.run(target, harness, runner,
                            clock=capacity.fixed_clock) == PAUSED
        worded[flag] = paused_event(target)
        assert flag in worded[flag]

    assert "usage limit" in worded[agent_runner.RATE_LIMIT]
    assert "usage limit" not in worded[agent_runner.OVERLOADED]


# --------------------------------------------------------------------------
# The reset: from the structured record, never from text
# --------------------------------------------------------------------------


def test_the_reset_is_the_record_on_the_refused_message_and_not_its_text(
        monkeypatch, tmp_path):
    """The record on the message that ended the invocation is read, and the
    reset its text carries, in the form the retired pattern read, is not —
    the two are different times, so the answer can only have come from one.
    """
    said = AS_THE_LIST_MATCHED.format(reset=int(OTHER_RESET))
    stopped = capacity.invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=refusal(agent_runner.RATE_LIMIT, said,
                       record=rejected(LATER_RESET)))

    assert stopped.capacity.reset_at == LATER_RESET
    assert stopped.capacity.limit_record is True


def test_a_reset_carried_only_in_text_is_no_reset_time(monkeypatch, tmp_path):
    """A flagged refusal whose text names a reset, in the form the retired
    pattern read and as a date, but which carries no record, has no reset
    time. The control is the test above, where a record is read."""
    said = (AS_THE_LIST_MATCHED.format(reset=int(LATER_RESET))
            + " · resets 2030-01-02 00:00 UTC")
    stopped = capacity.invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=refusal(agent_runner.RATE_LIMIT, said))

    assert stopped.capacity is not None
    assert stopped.capacity.reset_at is None
    assert stopped.capacity.limit_record is False


def test_the_reset_is_read_from_the_rejection_reported_just_before_it(
        monkeypatch, tmp_path):
    """Where the refused message carries no record, the rate-limit event the
    stream reported just before it does, when it reports a rejection. One
    reporting the account still allowed is no record at all: the stream
    reports that throughout an ordinary invocation."""
    reported = capacity.invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[rejection_event(rejected(LATER_RESET)),
                *refusal(agent_runner.RATE_LIMIT, SPEND_LIMIT)])
    assert reported.capacity.reset_at == LATER_RESET
    assert reported.capacity.limit_record is True

    allowed = {**rejected(LATER_RESET), "status": "allowed"}
    still_allowed = capacity.invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[rejection_event(allowed),
                *refusal(agent_runner.RATE_LIMIT, SPEND_LIMIT)])
    assert still_allowed.capacity is not None
    assert still_allowed.capacity.reset_at is None
    assert still_allowed.capacity.limit_record is False


def test_the_refused_message_s_own_record_is_read_before_the_event_s(
        monkeypatch, tmp_path):
    """Both carry a record, naming different resets: the refused message's
    own is the one read."""
    stopped = capacity.invoke_run_agent(
        monkeypatch, tmp_path, exit_code=1,
        events=[rejection_event(rejected(OTHER_RESET)),
                *refusal(agent_runner.RATE_LIMIT, SPEND_LIMIT,
                         record=rejected(LATER_RESET))])
    assert stopped.capacity.reset_at == LATER_RESET


def without_a_readable_reset() -> dict[str, dict]:
    """Refused messages whose structured record gives no readable reset, each
    a different way of being unreadable, by what is wrong with it."""
    params = agent_runner.ERROR_PARAMS
    info = agent_runner.RATE_LIMIT_INFO
    resets = agent_runner.RESETS_AT
    record = rejected(LATER_RESET)
    return {
        "a record with no reset in it":
            {params: {info: {k: v for k, v in record.items() if k != resets}}},
        "a reset that is null": {params: {info: {**record, resets: None}}},
        "a reset written as a string of digits":
            {params: {info: {**record, resets: str(int(LATER_RESET))}}},
        "a reset that is a boolean": {params: {info: {**record, resets: True}}},
        "a record that is not an object": {params: {info: [record]}},
        "error parameters that are not an object": {params: [record]},
    }


@pytest.mark.parametrize("unreadable", sorted(without_a_readable_reset()))
def test_an_unreadable_record_gives_no_reset_time(unreadable):
    """Each still a capacity stop, because the flag says so, and none with a
    reset time. The control is the same message carrying a readable reset
    later than the refusal, which is carried."""
    readable = flagged(agent_runner.RATE_LIMIT, record=rejected(LATER_RESET))
    assert agent_runner.capacity_stop(
        result_event(SPEND_LIMIT), readable).reset_at == LATER_RESET

    message = {**flagged(agent_runner.RATE_LIMIT),
               **without_a_readable_reset()[unreadable]}
    stopped = agent_runner.capacity_stop(result_event(SPEND_LIMIT), message)
    assert stopped is not None
    assert stopped.signal == agent_runner.RATE_LIMIT
    assert stopped.reset_at is None


@pytest.mark.parametrize("stamp", [None, "", "not a time"])
def test_without_a_readable_message_time_the_refusal_is_dated_now(stamp):
    """The moment a reset must be later than is the refused message's own
    time, and `now` where the message carries none that can be read: a reset
    one second after `now` is carried and one at `now` is not."""
    moment = REFUSED_AT + 7_200

    def stop_resetting_at(reset):
        message = flagged(agent_runner.RATE_LIMIT, record=rejected(reset))
        if stamp is None:
            message.pop("timestamp")
        else:
            message["timestamp"] = stamp
        return agent_runner.capacity_stop(result_event(SPEND_LIMIT), message,
                                          now=moment)

    assert stop_resetting_at(moment + 1).reset_at == moment + 1
    assert stop_resetting_at(moment).reset_at is None


def test_the_message_s_own_time_decides_over_now():
    """A reset later than `now` but not later than the moment the message
    records is no reset time, and the same reset with `now` alone to go on is
    one: so the message's time is what was compared."""
    reset = REFUSED_AT - 60
    message = flagged(agent_runner.RATE_LIMIT, record=rejected(reset))
    assert agent_runner.capacity_stop(
        result_event(SPEND_LIMIT), message, now=reset - 60).reset_at is None

    message.pop("timestamp")
    assert agent_runner.capacity_stop(
        result_event(SPEND_LIMIT), message, now=reset - 60).reset_at == reset


def test_a_capacity_stop_carries_what_the_cli_said():
    """The result event's text where it has one, and the refused message's
    own text where it has none, so the run can repeat what the CLI said
    rather than paraphrase it."""
    message = flagged(agent_runner.RATE_LIMIT, text=UNHEARD_OF)
    assert agent_runner.capacity_stop(
        result_event(SPEND_LIMIT), message).message == SPEND_LIMIT
    assert agent_runner.capacity_stop(
        result_event(""), message).message == UNHEARD_OF


def test_a_capacity_stop_is_still_constructed_from_its_flag_and_reset():
    """`CapacityStop(signal, reset_at)` keeps its shape, so every caller that
    builds one positionally builds the same thing it always did."""
    stop = CapacityStop(agent_runner.RATE_LIMIT, LATER_RESET)
    assert (stop.signal, stop.reset_at) == (agent_runner.RATE_LIMIT,
                                            LATER_RESET)


# --------------------------------------------------------------------------
# Where the CLI's vocabulary is spelled
# --------------------------------------------------------------------------


AGENT_RUNNER = Path(agent_runner.__file__).resolve().relative_to(
    capacity.REPO_ROOT).as_posix()


def spelling_a_flag(sources: dict[str, str]) -> list[str]:
    """The sources that spell any flag the runner holds."""
    return sorted(name for name, text in sources.items()
                  if any(flag in text for flag in agent_runner.CAPACITY_FLAGS))


def test_the_flags_are_spelled_in_the_agent_runner_and_no_other_harness_source():
    """Every source under orchestration/, hooks/ and scripts/ is read, so the
    question module and the run script are held to it as well as the
    coordinator.

    The control is the same scan over the same sources with a flag planted
    into the question module, which reports it beside the runner.
    """
    sources = harness_sources()
    question = Path(usage_limit_question.__file__).resolve().relative_to(
        capacity.REPO_ROOT).as_posix()
    assert question in sources

    assert spelling_a_flag(sources) == [AGENT_RUNNER]

    planted = {**sources, question: sources[question]
               + f'\nFLAG = "{agent_runner.CAPACITY_FLAGS[0]}"\n'}
    assert spelling_a_flag(planted) == sorted([AGENT_RUNNER, question])
