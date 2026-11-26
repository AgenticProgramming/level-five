"""Independent validation for story-259 (brief #503): a run a usage limit
paused offers to wait for the reset, stop now, or restart now.

Once a stage refused for capacity has paused the run and the pause is
committed, the run used to wait silently when the limit reset within the
configured bound and otherwise exit, so a developer who had just raised the
limit had no way to say "restart now". Now, at a terminal, it says in plain
words what stopped it and offers the three choices, and waits up to
`max_pause_wait_seconds` for whichever comes first of the reset and an answer.
With nobody to ask it restarts at a reset within the bound and otherwise
stops at once. This module drives every route through that wait:

  * **the message**, shown before anything waits and after the pause is
    committed, saying what stopped the run, in which stage, when the limit
    resets and how far off that is, what the CLI said, what happens if nobody
    answers, and the choices;
  * **the reset first**, which restarts the stage; **each answer first**,
    acted on at once; **wait**, which waits for the reset however far beyond
    the bound, still taking the other two; **no reset time**, where wait is
    not offered; **the bound passing** with neither; **a restart refused
    again**, which says so and asks again; **a bound of zero**, **no
    terminal** and **no question handed at all**, which ask nothing; **an
    interrupt**, **end of input**, **a clock that jumps forward** as it does
    after the machine sleeps, and **a clock that never moves**;
  * **the records**: each choice an events.log line with its time and whether
    it was answered or taken by default, acted on even where the line cannot
    be written;
  * **the tree each way of ending leaves**, in a target that commits its run
    directory and in one that ignores it, which the next run accepts and
    resumes at the stage it paused on with every counter as it was, and
    where the undo the commit at the branch tip names puts the refused
    stage's work back — and, after a stage restarted at the terminal is
    refused again, leaves the branch on the latest pause pair's base rather
    than reaching past the first pair;
  * **the terminal itself**: the real question on a real pseudo-terminal
    discards what was typed before it was shown, and `can_prompt` answers no
    for a process in a background process group.

The runs are `tests/test_capacity_pause.py`'s — its built workflow, its target,
its fake runner and its bound — with three fakes of this module's own: a wall
clock the test moves, a sleep that moves it, and a question at a terminal
answered from a script. Nothing here sleeps or reads the machine's clock: a
piece of a wait in which nothing was typed moves the clock by the piece, an
answer is typed at once and moves it by nothing, and a jump moves it by more
than the piece, as a machine waking from sleep finds it. Every duration the
coordinator owns — the restart margin and the longest piece of a wait — is
read off the coordinator, and every choice and its letter off the question
module.

Every absence asserted here carries a demonstration that the same check can
report the violation it exists to catch:

  * "a bound of zero asks nothing" and "no terminal asks nothing" sit beside
    the same refusal at a terminal with a bound, on the same fixture, which
    asks;
  * "the message offers no wait where there is no reset time" sits beside the
    message for a reset still to come, which offers it, and "an answer of
    wait is not taken there" beside the same answer where wait was offered,
    which is;
  * "the message printed with no terminal carries no choices" sits beside the
    message shown at a terminal, which carries each;
  * "a refusal carrying no record of the limit is not called a usage limit"
    sits beside the refusal carrying one, which is;
  * "the first message does not say the stage was refused again" sits beside
    the second, which does, and "a later stage's first refusal after an
    earlier stage's restart is not called again" beside the same run with the
    refusal falling on the restarted stage, which is;
  * "the next run accepts the tree" sits beside the same tree with one line
    of the run directory left uncommitted, which the next run refuses;
  * "no pause commit is left once the undo the tip names is run" sits beside
    the same branch before it is run, which carries the pause commit;
  * "what was typed before the question was shown is not read" sits beside
    the same terminal with the question never shown, where it is read;
  * "a process in a background group is not asked" sits beside the process
    leading the foreground group of the same terminal, which is.
"""
import errno
import io
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest

# Modules that exist on macOS and Linux only, bound where they exist so this
# module loads on Windows too; a test using one there fails naming it.
pty = conftest.module_where_it_exists("pty")
termios = conftest.module_where_it_exists("termios")

import test_capacity_pause as capacity  # noqa: E402
from test_capacity_pause import environment  # noqa: F401 - fixture used by name

import harness_config
import plan_run_offer
import story_coordinator
import usage_limit_question
from agent_runner import CapacityStop

STORY_ID = capacity.STORY_ID
WRITING, VERIFYING = capacity.WRITING, capacity.VERIFYING
PAUSED = story_coordinator.PAUSE_EXIT_CODE
NOW = capacity.NOW

#: The bound the borrowed target configures, and resets either side of it.
BOUND = capacity.PAUSE_BOUND
INSIDE = capacity.INSIDE_THE_BOUND
BEYOND = capacity.BEYOND_THE_BOUND
#: A reset the bound three times over away, so a wait to it outlasts the bound
#: by far more than one piece of a wait.
FAR_BEYOND = 3 * BOUND

#: What the coordinator owns: how long after a reset it restarts the stage,
#: and the longest one piece of a wait lasts.
MARGIN = story_coordinator.RESTART_MARGIN_SECONDS
PIECE = story_coordinator.PAUSE_POLL_SECONDS

WAIT = usage_limit_question.WAIT
STOP = usage_limit_question.STOP
RESTART = usage_limit_question.RESTART
CHOICES = (WAIT, STOP, RESTART)
LETTER = usage_limit_question.LETTERS

#: What the CLI said when it refused, as it said it on 2026-11-20.
SAID = "You've hit your monthly spend limit · raise it in your account settings"


def typed(choice: str) -> str:
    """The line a developer types to pick `choice`."""
    return f"{LETTER[choice]}\n"


# --------------------------------------------------------------------------
# A clock the test moves, a sleep that moves it, and a scripted terminal
# --------------------------------------------------------------------------


class Clock:
    """The wall clock a run here is handed. Only the scene below moves it."""

    def __init__(self, now: float = NOW):
        self.now = now

    def __call__(self) -> float:
        return self.now


@dataclass(frozen=True)
class Jump:
    """A piece of a wait during which the machine slept: the clock moves on by
    `seconds`, however long the piece was meant to last."""

    seconds: float


class Killed(Exception):
    """What the process being killed looks like from inside a wait."""


class Scene:
    """The clock, the sleep and the terminal one run is handed, and the order
    everything happened in.

    `script` answers the question's reads in turn: a line is typed at once and
    moves the clock by nothing; None, or the end of the script, is a piece in
    which nothing was typed and moves the clock by the piece; a `Jump` moves
    it by more; an exception, or an exception class, is raised. `sleeping`
    does the same for the sleeps. `frozen` is a clock that never moves at all.
    `terminal` is what the question says when asked whether it can ask.
    `on_show` is called with the text each time something is shown.
    """

    def __init__(self, *script, terminal: bool = True, frozen: bool = False,
                 sleeping=(), on_show=None):
        self.clock = Clock()
        self.script = list(script)
        self.sleeping = list(sleeping)
        self.terminal = terminal
        self.frozen = frozen
        self.on_show = on_show
        self.journal: list[tuple[str, object]] = []
        self.shown: list[str] = []
        self.question = Asked(self)

    def _pass(self, item, seconds: float):
        if isinstance(item, BaseException) or (
                isinstance(item, type) and issubclass(item, BaseException)):
            raise item
        if isinstance(item, Jump):
            self.clock.now += item.seconds
        elif not self.frozen:
            self.clock.now += seconds

    def sleep(self, seconds: float) -> None:
        self.journal.append(("sleep", seconds))
        self._pass(self.sleeping.pop(0) if self.sleeping else None, seconds)

    def pieces(self, kind: str) -> list[float]:
        """The seconds each read or each sleep was handed, in order."""
        return [seconds for done, seconds in self.journal if done == kind]

    def did(self, kind: str) -> bool:
        return any(done == kind for done, _ in self.journal)


class Asked:
    """The question at a terminal, answered from its scene's script."""

    def __init__(self, scene: Scene):
        self.scene = scene

    def can_ask(self) -> bool:
        return self.scene.terminal

    def show(self, text: str) -> None:
        self.scene.journal.append(("show", text))
        self.scene.shown.append(text)
        if self.scene.on_show is not None:
            self.scene.on_show(text)

    def read(self, seconds: float):
        self.scene.journal.append(("read", seconds))
        item = self.scene.script.pop(0) if self.scene.script else None
        if isinstance(item, str):
            return item
        self.scene._pass(item, seconds)
        return None


class Refused(capacity.Runner):
    """`test_capacity_pause.Runner`, whose refusals are set against the run's
    own clock at the moment each is made.

    `refusals` maps an invocation ordinal to how far off its reset is from the
    clock's reading then, None for a refusal carrying no reset time. Every
    refusal says `SAID` and carries a record of the account's limit unless
    `limit_record` says otherwise. The counters the state records are read
    as each invocation begins, and `refused_on` notes the commit the run's
    branch stood at as each refusal was made, which is the commit the pause
    that refusal leads to is made on.
    """

    def __init__(self, target_root: Path, scene: Scene, refusals: dict,
                 *, limit_record: bool = True):
        super().__init__(target_root)
        self.scene = scene
        self.refusals = dict(refusals)
        self.limit_record = limit_record
        self.snapshots: list[dict] = []
        self.refused_on: list[str] = []

    def __call__(self, prompt, **keywords):
        ordinal = len(self.calls)
        self.snapshots.append(capacity.counters(self.target_root))
        if ordinal in self.refusals:
            self.refused_on.append(head(capacity.run_tree(self.target_root)))
            offset = self.refusals[ordinal]
            self.failures[ordinal] = CapacityStop(
                signal=capacity.A_SIGNAL,
                reset_at=None if offset is None else self.scene.clock() + offset,
                message=SAID, limit_record=self.limit_record)
        return super().__call__(prompt, **keywords)


def run(target: Path, harness: Path, runner, scene: Scene, *,
        handed: bool = True) -> int:
    """One `run_story` handed the scene's clock, sleep and question — or no
    question at all where `handed` is false. An interrupt that escapes the
    run fails the test rather than ending the session."""
    try:
        return story_coordinator.run_story(
            STORY_ID, harness, target, runner, sleep=scene.sleep,
            clock=scene.clock, question=scene.question if handed else None)
    except KeyboardInterrupt:
        pytest.fail("the interrupt escaped the run instead of stopping it")


def offers(text: str, choice: str) -> bool:
    """Whether `text` offers `choice`: a line led by the letter that picks it."""
    return any(line.split()[:1] == [LETTER[choice]]
               for line in text.splitlines())


@dataclass(frozen=True)
class Taken:
    """One choice as the run recorded it."""

    choice: str
    message: str

    @property
    def answered(self) -> bool:
        return "answered" in self.message

    @property
    def by_default(self) -> bool:
        return "default" in self.message and not self.answered

    def at(self, moment: float) -> bool:
        """Whether the record names `moment` as the run's clock read it."""
        return story_coordinator._clock_time(moment) in self.message


def _choice_named(message: str) -> str | None:
    """The choice a message names first, as a whole word, or None."""
    words = [word.strip(".,:;()`'\"") for word in message.split()]
    return next((word for word in words if word in CHOICES), None)


def choices_taken(target: Path) -> list[Taken]:
    """Every choice recorded after the run's first capacity pause, in order.

    Read off the history, whose kinds say where the pause is, and each held to
    being a line of events.log as well, which is where the story says it
    goes.
    """
    entries = capacity.history(target)
    first = next(index for index, entry in enumerate(entries)
                 if entry["event"] == capacity.PAUSE_EVENT_KIND)
    lines = (capacity.run_dir_of(target) / "events.log").read_text(
        encoding="utf-8").splitlines()
    taken = []
    for entry in entries[first + 1:]:
        if entry["event"] == capacity.PAUSE_EVENT_KIND:
            continue
        choice = _choice_named(entry["message"])
        if choice is None:
            continue
        assert any(line.endswith(entry["message"]) for line in lines), entry
        taken.append(Taken(choice, entry["message"]))
    return taken


def staged(environment, refusals: dict, *script, bound=BOUND,
           name: str = "target", **shape):
    """The target, harness, scene and runner one case runs."""
    target, harness = environment(bound=bound, name=name)
    scene = Scene(*script, **shape)
    return target, harness, scene, Refused(target, scene, refusals)


def asked_at_a_terminal(environment, reset, **shape) -> Scene:
    """The control for every absence of asking: the same refusal, on the same
    fixture with the borrowed bound, at a terminal — answered stop, so it ends
    at once — and the scene that shows what was shown and read there."""
    target, harness, scene, runner = staged(environment, {0: reset},
                                            typed(STOP), name="asked", **shape)
    run(target, harness, runner, scene)
    return scene


# --------------------------------------------------------------------------
# The message, before anything waits
# --------------------------------------------------------------------------


def test_the_message_is_shown_before_anything_waits_once_the_pause_is_committed(
        environment):
    """The first thing the run does after the pause is show the message: no
    read and no sleep come before it, and by then the state already says
    paused and the pause's two commits are the branch tip."""
    seen = {}
    target, harness, scene, runner = staged(environment, {0: INSIDE})
    scene.on_show = lambda text: seen.setdefault("then", (
        capacity.state_of(target)["status"], capacity.subjects(target)[:2]))

    run(target, harness, runner, scene)

    assert scene.journal[0][0] == "show"
    pause = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    assert seen["then"] == ("paused", [pause, pause])


def test_the_message_says_what_stopped_the_run_when_it_resets_and_the_choices(
        environment):
    """A usage limit, the stage, when the limit resets as a local time and how
    far off that is, what the CLI said, what the run does if nobody answers —
    here, restart the stage a margin after the reset — and each choice with
    the letter that picks it, stop naming the command that restarts the run.
    """
    target, harness, scene, runner = staged(environment, {0: INSIDE})
    run(target, harness, runner, scene)

    message = scene.shown[0]
    reset = NOW + INSIDE
    assert "usage limit" in message
    assert WRITING in message and STORY_ID in message
    assert usage_limit_question.local_time(reset) in message
    assert usage_limit_question.how_long(INSIDE) in message
    assert SAID in message
    assert usage_limit_question.local_time(reset + MARGIN) in message
    assert story_coordinator.resume_command(STORY_ID) in message
    assert [choice for choice in CHOICES if offers(message, choice)] == \
        list(CHOICES)


def test_beyond_the_bound_the_message_says_when_the_run_will_stop(environment):
    """With the reset beyond the bound, what happens if nobody answers is that
    the run stops when the bound is up, and the message says when that is."""
    target, harness, scene, runner = staged(environment, {0: BEYOND},
                                            typed(STOP))
    run(target, harness, runner, scene)

    message = scene.shown[0]
    assert usage_limit_question.local_time(NOW + BOUND) in message
    assert usage_limit_question.how_long(BOUND) in message
    assert usage_limit_question.local_time(NOW + BEYOND) in message


def test_a_refusal_with_no_record_of_the_limit_is_said_to_be_the_service_s(
        environment):
    """A refusal carrying no record of the account's limit — the service had
    no room — is not called a usage limit, and with no reset time the message
    says none is known. The control is the same refusal carrying a record of
    the limit, whose message does call it one."""
    target, harness = environment(name="service")
    scene = Scene(typed(STOP))
    runner = Refused(target, scene, {0: None}, limit_record=False)
    run(target, harness, runner, scene)

    message = scene.shown[0]
    assert "usage limit" not in message
    assert "capacity" in message
    assert "no reset time" in message.lower()
    assert SAID in message

    assert "usage limit" in asked_at_a_terminal(environment, None).shown[0]


# --------------------------------------------------------------------------
# Whichever comes first: the reset, or an answer
# --------------------------------------------------------------------------


def test_the_reset_restarts_the_stage_though_nothing_was_answered(environment):
    """Nobody answers, the clock reaches the margin after the reset, and the
    stage is restarted — the same attempt, completed from there — recorded as
    taken by default because the reset came first, at the moment it came."""
    target, harness, scene, runner = staged(environment, {0: INSIDE})

    assert run(target, harness, runner, scene) == 0

    assert runner.calls == [WRITING, WRITING, VERIFYING]
    restarted = NOW + INSIDE + MARGIN
    assert scene.clock.now == restarted
    [taken] = choices_taken(target)
    assert taken.choice == RESTART and taken.by_default and taken.at(restarted)
    assert "reset" in taken.message


def test_stop_now_stops_at_once_and_prints_the_command_that_restarts_it(
        environment, capsys):
    """Acted on at the first read, with nothing waited: the run is left paused
    at the stage it was refused in, and says how to restart it."""
    target, harness, scene, runner = staged(environment, {0: BEYOND},
                                            typed(STOP))

    assert run(target, harness, runner, scene) == PAUSED

    assert runner.calls == [WRITING]
    assert len(scene.pieces("read")) == 1
    assert scene.clock.now == NOW
    assert story_coordinator.resume_command(STORY_ID) in capsys.readouterr().out
    state = capacity.state_of(target)
    assert (state["status"], state["current_stage"]) == ("paused", WRITING)
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.answered and taken.at(NOW)


def test_restart_now_re_enters_the_stage_at_once_spending_nothing(environment):
    """Acted on at the first read, with nothing waited: the stage is entered
    again as the same attempt and the run goes on from there, every counter
    as it was when the stage was refused."""
    target, harness, scene, runner = staged(environment, {0: BEYOND},
                                            typed(RESTART))

    assert run(target, harness, runner, scene) == 0

    assert runner.calls == [WRITING, WRITING, VERIFYING]
    assert scene.clock.now == NOW
    assert runner.snapshots[1] == runner.snapshots[0]
    [taken] = choices_taken(target)
    assert taken.choice == RESTART and taken.answered and taken.at(NOW)


def test_wait_waits_for_the_reset_however_far_beyond_the_bound_it_lies(
        environment):
    """Answered at once, wait carries the run past the bound to the margin
    after the reset, where the stage restarts."""
    target, harness, scene, runner = staged(environment, {0: FAR_BEYOND},
                                            typed(WAIT))

    assert run(target, harness, runner, scene) == 0

    restarted = NOW + FAR_BEYOND + MARGIN
    assert restarted > NOW + BOUND
    assert scene.clock.now == restarted
    assert runner.calls == [WRITING, WRITING, VERIFYING]
    waited, came = choices_taken(target)
    assert waited.choice == WAIT and waited.answered and waited.at(NOW)
    assert came.choice == RESTART and came.by_default and came.at(restarted)


#: How many pieces in which nothing is typed carry a wait past the bound.
PAST_THE_BOUND = int(BOUND // PIECE) + 2


@pytest.mark.parametrize("choice, code, calls", [
    (STOP, PAUSED, [WRITING]),
    (RESTART, 0, [WRITING, WRITING, VERIFYING]),
], ids=[STOP, RESTART])
def test_stop_and_restart_still_act_while_waiting_beyond_the_bound(
        environment, choice, code, calls):
    """After wait, the run is past the bound and short of the reset when the
    other answer comes, and acts on it there."""
    target, harness, scene, runner = staged(
        environment, {0: FAR_BEYOND},
        typed(WAIT), *[None] * PAST_THE_BOUND, typed(choice))

    assert run(target, harness, runner, scene) == code

    answered = NOW + PAST_THE_BOUND * PIECE
    assert NOW + BOUND < answered < NOW + FAR_BEYOND
    assert runner.calls == calls
    waited, then = choices_taken(target)
    assert waited.choice == WAIT
    assert then.choice == choice and then.answered and then.at(answered)


def test_with_neither_the_run_stops_when_the_bound_is_up(environment, capsys):
    """The reset beyond the bound and nobody answering: the run stops at the
    bound, recorded as taken by default because the bound passed, and prints
    the command that restarts it."""
    target, harness, scene, runner = staged(environment, {0: BEYOND})

    assert run(target, harness, runner, scene) == PAUSED

    assert scene.clock.now == NOW + BOUND
    assert runner.calls == [WRITING]
    assert story_coordinator.resume_command(STORY_ID) in capsys.readouterr().out
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.by_default and taken.at(NOW + BOUND)
    assert "bound" in taken.message


# --------------------------------------------------------------------------
# No reset time
# --------------------------------------------------------------------------


#: Refusals whose reset is not still to come: none at all, one already past,
#: and one at the very moment of the decision.
NO_FUTURE_RESET = {"no reset time": None, "a reset already past": -10,
                   "a reset at this moment": 0}


@pytest.mark.parametrize("reset", sorted(NO_FUTURE_RESET))
def test_with_no_reset_to_come_only_stop_and_restart_are_offered_and_the_bound_stops_it(
        environment, reset):
    """Wait is not offered, since there is nothing to wait for, and with
    nobody answering the run stops when the bound is up. The control is the
    message for a reset still to come, which offers wait as well."""
    target, harness, scene, runner = staged(
        environment, {0: NO_FUTURE_RESET[reset]})

    assert run(target, harness, runner, scene) == PAUSED

    message = scene.shown[0]
    assert [choice for choice in CHOICES if offers(message, choice)] == \
        [STOP, RESTART]
    assert "no reset time" in message.lower()
    assert scene.clock.now == NOW + BOUND
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.by_default and taken.at(NOW + BOUND)

    control, harness, offered, runner = staged(
        environment, {0: INSIDE}, typed(STOP), name="control")
    run(control, harness, runner, offered)
    assert offers(offered.shown[0], WAIT)


def test_with_no_reset_to_come_an_answer_of_wait_is_not_taken(environment):
    """Wait was not offered, so typing it chooses nothing: no wait is
    recorded, and the run stops by default. The control is the same answer
    to a refusal whose reset is still to come, where it is recorded as the
    wait it chose."""
    target, harness, scene, runner = staged(environment, {0: None},
                                            typed(WAIT))

    assert run(target, harness, runner, scene) == PAUSED

    assert [taken.choice for taken in choices_taken(target)] == [STOP]
    assert choices_taken(target)[0].by_default

    control, harness, offered, runner = staged(
        environment, {0: FAR_BEYOND}, typed(WAIT), name="control")
    run(control, harness, runner, offered)
    assert choices_taken(control)[0].choice == WAIT


# --------------------------------------------------------------------------
# Refused again
# --------------------------------------------------------------------------


def test_a_stage_refused_again_after_restart_now_says_so_and_asks_again(
        environment):
    """Each refusal is its own pause, message and question: the second message
    says the stage was refused again, the first does not, and the second
    answer is acted on. No counter moves across either refusal."""
    target, harness, scene, runner = staged(
        environment, {0: BEYOND, 1: BEYOND}, typed(RESTART), typed(STOP))

    assert run(target, harness, runner, scene) == PAUSED

    assert runner.calls == [WRITING, WRITING]
    first, second = scene.shown
    assert "again" not in first and "again" in second
    assert offers(second, STOP)
    assert runner.snapshots[1] == runner.snapshots[0] == \
        capacity.counters(target)
    assert [(taken.choice, taken.answered) for taken in choices_taken(target)] \
        == [(RESTART, True), (STOP, True)]


def test_each_automatic_restart_opens_a_window_of_its_own(environment):
    """A stage refused again after the reset restarted it is waited out again
    from the second refusal: two whole waits, and nothing spent by either."""
    target, harness, scene, runner = staged(
        environment, {0: INSIDE, 1: INSIDE})

    assert run(target, harness, runner, scene) == 0

    assert runner.calls == [WRITING, WRITING, WRITING, VERIFYING]
    assert scene.clock.now == NOW + 2 * (INSIDE + MARGIN)
    assert len(scene.shown) == 2 and "again" in scene.shown[1]
    assert runner.snapshots[2] == runner.snapshots[1] == runner.snapshots[0]


def test_a_later_stage_s_first_refusal_after_an_earlier_stage_s_restart_is_not_called_again(
        environment):
    """The writing stage is refused, restarted at once and completes, and the
    verifying stage is then refused for the first time: its message says it
    was refused, not that it was refused again, since the restart was another
    stage's. The control is the same run with the refusal after the restart
    falling on the restarted stage itself, whose message says again."""
    target, harness, scene, runner = staged(
        environment, {0: BEYOND, 2: BEYOND}, typed(RESTART), typed(STOP))

    assert run(target, harness, runner, scene) == PAUSED

    assert runner.calls == [WRITING, WRITING, VERIFYING]
    state = capacity.state_of(target)
    assert (state["status"], state["current_stage"]) == ("paused", VERIFYING)
    first, second = scene.shown
    assert VERIFYING in second
    assert "again" not in second

    control, harness, same, runner = staged(
        environment, {0: BEYOND, 1: BEYOND}, typed(RESTART), typed(STOP),
        name="control")
    assert run(control, harness, runner, same) == PAUSED
    assert runner.calls == [WRITING, WRITING]
    assert "again" in same.shown[1]


# --------------------------------------------------------------------------
# Nobody to ask
# --------------------------------------------------------------------------


@pytest.mark.parametrize("bound", [0, None], ids=["zero", "absent"])
def test_a_bound_of_zero_asks_nothing_and_stops_at_once_at_a_terminal(
        environment, capsys, bound):
    """Zero, and an absent key, which is zero: at a terminal nothing is shown
    through the question, nothing is read and nothing waited, and the run
    stops at once, saying what stopped it and how to restart it. The control
    is the same refusal at the same terminal under the borrowed bound, which
    shows the question and reads."""
    target, harness, scene, runner = staged(environment, {0: 1}, bound=bound)

    assert run(target, harness, runner, scene) == PAUSED

    assert scene.journal == []
    printed = capsys.readouterr().out
    assert SAID in printed
    assert story_coordinator.resume_command(STORY_ID) in printed
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.by_default and taken.at(NOW)

    asked = asked_at_a_terminal(environment, 1)
    assert asked.did("show") and asked.did("read")


@pytest.mark.parametrize("handed", [True, False],
                         ids=["no terminal to ask on", "no question handed"])
def test_with_nobody_to_ask_a_reset_within_the_bound_is_waited_for_unasked(
        environment, capsys, handed):
    """Nothing shown through the question and nothing read: the message is
    printed without the choices, the run waits to the margin after the reset
    and restarts the stage. A `run_story` handed no question at all behaves
    exactly so. The control is the same refusal at a terminal, where the
    question is shown and read and its message carries each choice."""
    target, harness, scene, runner = staged(environment, {0: INSIDE},
                                            terminal=False)

    assert run(target, harness, runner, scene, handed=handed) == 0

    assert not scene.did("show") and not scene.did("read")
    assert sum(scene.pieces("sleep")) == INSIDE + MARGIN
    assert runner.calls == [WRITING, WRITING, VERIFYING]
    printed = capsys.readouterr().out
    assert SAID in printed and WRITING in printed
    assert usage_limit_question.local_time(NOW + INSIDE) in printed
    assert not any(offers(printed, choice) for choice in CHOICES)
    waited, came = choices_taken(target)
    assert waited.choice == WAIT and waited.by_default and waited.at(NOW)
    assert "terminal" in waited.message
    assert came.choice == RESTART and came.by_default

    asked = asked_at_a_terminal(environment, INSIDE)
    assert asked.did("show") and asked.did("read")
    assert all(offers(asked.shown[0], choice) for choice in CHOICES)


@pytest.mark.parametrize("reset", [BEYOND, None, -10],
                         ids=["beyond the bound", "no reset time",
                              "a reset already past"])
def test_with_nobody_to_ask_anything_else_stops_at_once(environment, capsys,
                                                       reset):
    """A reset beyond the bound, none, or one already past: nothing shown,
    read or slept, and the run stops at once with the command that restarts
    it. A past reset is no reset time, so it restarts nothing into the same
    refusal again and again. The control is the same refusal at a terminal,
    where the question is shown and read and the message offers choices."""
    target, harness, scene, runner = staged(environment, {0: reset},
                                            terminal=False)

    assert run(target, harness, runner, scene) == PAUSED

    assert scene.journal == []
    assert runner.calls == [WRITING]
    printed = capsys.readouterr().out
    assert story_coordinator.resume_command(STORY_ID) in printed
    assert not any(offers(printed, choice) for choice in CHOICES)
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.by_default and taken.at(NOW)

    asked = asked_at_a_terminal(environment, reset)
    assert asked.did("show") and asked.did("read")
    assert any(offers(asked.shown[0], choice) for choice in CHOICES)


# --------------------------------------------------------------------------
# The wall clock, interrupts, end of input and answers that name nothing
# --------------------------------------------------------------------------


def test_a_wait_never_waits_longer_in_total_than_it_was_set_for(environment):
    """With a clock that never moves, only the pieces the run hands out can
    end its wait: they add up to the bound exactly, each no longer than the
    longest piece, and the run stops there. After an answer of wait they add
    up, from the answer, to the margin after the reset exactly."""
    target, harness, scene, runner = staged(environment, {0: BEYOND},
                                            frozen=True)
    assert run(target, harness, runner, scene) == PAUSED
    assert sum(scene.pieces("read")) == BOUND
    assert max(scene.pieces("read")) <= PIECE

    waited, harness, after, runner = staged(
        environment, {0: FAR_BEYOND}, typed(WAIT), frozen=True, name="wait")
    assert run(waited, harness, runner, after) == 0
    assert sum(after.pieces("read")[1:]) == FAR_BEYOND + MARGIN
    assert max(after.pieces("read")) <= PIECE


@pytest.mark.parametrize("reset, terminal, code", [
    (INSIDE, False, 0),
    (INSIDE, True, 0),
    (BEYOND, True, PAUSED),
], ids=["unattended to the reset", "at a terminal to the reset",
        "at a terminal to the bound"])
def test_a_clock_that_jumps_forward_ends_the_wait_as_soon_as_it_shows_the_end(
        environment, reset, terminal, code):
    """The machine sleeps through the first piece and wakes with the reset,
    or the bound, long past: the wait ends after that one piece, as the wall
    clock shows, rather than sleeping on through pieces it no longer needs."""
    jumped = Jump(10 * FAR_BEYOND)
    if terminal:
        target, harness, scene, runner = staged(environment, {0: reset}, jumped)
    else:
        target, harness, scene, runner = staged(
            environment, {0: reset}, terminal=False, sleeping=[jumped])

    assert run(target, harness, runner, scene) == code

    assert len(scene.pieces("read" if terminal else "sleep")) == 1


@pytest.mark.parametrize("terminal", [True, False],
                         ids=["at the question", "during an unattended wait"])
def test_an_interrupt_during_the_wait_is_stop_now(environment, capsys,
                                                  terminal):
    """The run stops, paused at its stage, prints the command that restarts
    it, and records the stop as the interrupt's."""
    if terminal:
        target, harness, scene, runner = staged(environment, {0: BEYOND},
                                                KeyboardInterrupt)
    else:
        target, harness, scene, runner = staged(
            environment, {0: INSIDE}, terminal=False,
            sleeping=[KeyboardInterrupt])

    assert run(target, harness, runner, scene) == PAUSED

    assert runner.calls == [WRITING]
    assert story_coordinator.resume_command(STORY_ID) in capsys.readouterr().out
    stopped = choices_taken(target)[-1]
    assert stopped.choice == STOP and "interrupt" in stopped.message


def test_end_of_input_with_nothing_to_wait_for_stops_the_run(environment):
    """The terminal can no longer be asked, and the reset is beyond the bound:
    the run stops at once, by default."""
    target, harness, scene, runner = staged(environment, {0: BEYOND}, EOFError)

    assert run(target, harness, runner, scene) == PAUSED

    assert len(scene.pieces("read")) == 1
    [taken] = choices_taken(target)
    assert taken.choice == STOP and taken.by_default and taken.at(NOW)


def test_end_of_input_leaves_the_run_unattended_from_then_on(environment):
    """With a reset within the bound, the run reads nothing more and waits
    for the reset as a run with no terminal does: to the margin after it,
    where it restarts the stage."""
    target, harness, scene, runner = staged(environment, {0: INSIDE}, EOFError)

    assert run(target, harness, runner, scene) == 0

    assert len(scene.pieces("read")) == 1 and scene.did("sleep")
    assert scene.clock.now == NOW + INSIDE + MARGIN
    assert runner.calls == [WRITING, WRITING, VERIFYING]


#: Answers that name no choice: empty, blank, a letter no choice is picked by,
#: and a word.
NAMING_NOTHING = ("\n", "   \n", "x\n", "maybe later\n")


@pytest.mark.parametrize("reset, choice, ended", [
    (INSIDE, RESTART, NOW + INSIDE + MARGIN),
    (BEYOND, STOP, NOW + BOUND),
], ids=["the reset comes first", "the bound passes"])
def test_an_empty_or_unrecognised_answer_changes_nothing(environment, reset,
                                                        choice, ended):
    """Typed at once, each answer naming nothing leaves the run exactly as it
    would have been with nobody answering: the same choice, taken by default
    at the same moment — the margin after the reset, or the bound."""
    target, harness, scene, runner = staged(environment, {0: reset},
                                            *NAMING_NOTHING)

    run(target, harness, runner, scene)

    [taken] = choices_taken(target)
    assert taken.choice == choice and taken.by_default
    assert taken.at(ended), (taken.message, ended)
    assert scene.clock.now == ended


# --------------------------------------------------------------------------
# A record that cannot be written
# --------------------------------------------------------------------------


#: The operating system's words for a full disk, which the fault below raises.
FULL = os.strerror(errno.ENOSPC)


def test_a_choice_is_acted_on_where_its_record_cannot_be_written(
        environment, monkeypatch, capsys):
    """From the moment the question is shown, every write to events.log meets
    a full disk. Stop is still acted on — the run stops paused — and the
    terminal says the choice could not be recorded, carrying the error."""
    real = story_coordinator.append_event
    full = {"from now": False}

    def append_event(*args, **keywords):
        if full["from now"]:
            raise OSError(errno.ENOSPC, FULL)
        return real(*args, **keywords)

    monkeypatch.setattr(story_coordinator, "append_event", append_event)
    target, harness, scene, runner = staged(
        environment, {0: BEYOND}, typed(STOP),
        on_show=lambda text: full.update({"from now": True}))

    assert run(target, harness, runner, scene) == PAUSED

    assert capacity.state_of(target)["status"] == "paused"
    said = capsys.readouterr().err
    assert "events.log" in said and STOP in said and FULL in said


# --------------------------------------------------------------------------
# The tree each way of ending leaves, and the run after it
# --------------------------------------------------------------------------


#: Every way the process can end while paused, and the run that ends that way.
ENDINGS = {
    "stop chosen": dict(reset=BEYOND, script=(typed(STOP),)),
    "stop chosen after an answer of wait": dict(
        reset=FAR_BEYOND, script=(typed(WAIT), typed(STOP))),
    "the bound passed": dict(reset=BEYOND, script=()),
    "a bound of zero": dict(reset=INSIDE, script=(), bound=0),
    "no terminal to ask": dict(reset=BEYOND, script=(), terminal=False),
    "end of input": dict(reset=BEYOND, script=(EOFError,)),
    "an interrupt at the question": dict(reset=BEYOND,
                                         script=(KeyboardInterrupt,)),
    "an interrupt during an unattended wait": dict(
        reset=INSIDE, script=(), terminal=False, sleeping=[KeyboardInterrupt]),
    "killed at the question": dict(reset=BEYOND, script=(Killed,),
                                   killed=True),
    "killed during an unattended wait": dict(
        reset=INSIDE, script=(), terminal=False, sleeping=[Killed],
        killed=True),
    "killed during a wait answered at the terminal": dict(
        reset=FAR_BEYOND, script=(typed(WAIT), None, Killed), killed=True),
}


def ignore_the_run_directory(target: Path) -> None:
    runs_dir = harness_config.load_config(target)["runs_dir"]
    capacity.write(target / ".gitignore", f"{runs_dir.rstrip('/')}/\n")
    conftest.commit_setup(target, "ignore the run directory")


def end_while_paused(environment, ending: str, *, tracked: bool,
                     name: str = "ended"):
    """A run that ends its process paused the way `ending` names: its target,
    its harness, and the runner whose refusal paused it."""
    shape = dict(ENDINGS[ending])
    killed = shape.pop("killed", False)
    target, harness = environment(bound=shape.pop("bound", BOUND), name=name)
    if not tracked:
        ignore_the_run_directory(target)
    reset = shape.pop("reset")
    scene = Scene(*shape.pop("script"), **shape)
    runner = Refused(target, scene, {0: reset})
    if killed:
        with pytest.raises(Killed):
            run(target, harness, runner, scene)
    else:
        assert run(target, harness, runner, scene) == PAUSED
    return target, harness, runner


def uncommitted(target: Path) -> str:
    return capacity.git(capacity.run_tree(target), "status", "--porcelain")


def head(tree: Path) -> str:
    """The commit `tree`'s branch stands at."""
    return capacity.git(tree, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("tracked", [True, False],
                         ids=["run directory committed", "run directory ignored"])
@pytest.mark.parametrize("ending", sorted(ENDINGS))
def test_a_run_ended_while_paused_leaves_a_tree_the_next_run_accepts(
        environment, ending, tracked):
    """Whatever ended the process, nothing is left uncommitted, and the next
    run is accepted, resumes at the stage the run paused on with every counter
    as it was, and completes. The control is the next test, where one line of
    the run directory left uncommitted is refused."""
    target, harness, _ = end_while_paused(environment, ending, tracked=tracked)

    state = capacity.state_of(target)
    assert (state["status"], state["current_stage"]) == ("paused", WRITING)
    assert uncommitted(target).strip() == ""
    paused_with = capacity.counters(target)

    resumed = capacity.SnapshottingRunner(target, {}, cost=0.0)
    assert capacity.run(target, harness, resumed) == 0
    assert resumed.calls == [WRITING, VERIFYING]
    assert resumed.snapshots[0] == paused_with


def test_a_run_directory_left_with_a_line_uncommitted_is_refused(environment):
    """The same ending in a target that commits its run directory, with one
    line appended to events.log and left uncommitted: the next run refuses to
    start, so the acceptance above is a tree the check passed rather than one
    it never looked at."""
    target, harness, _ = end_while_paused(environment, "stop chosen",
                                          tracked=True)
    with open(capacity.run_dir_of(target) / "events.log", "a",
              encoding="utf-8") as log:
        log.write("a line nobody committed\n")
    assert uncommitted(target).strip() != ""

    refused = capacity.Runner(target, {})
    assert capacity.run(target, harness, refused) != 0
    assert refused.calls == []


#: The file the borrowed runner half-writes when its stage is refused.
HALF_WRITTEN = Path("src", "app.py")


def undo_the_tip_names(tree: Path) -> list[str]:
    """The undo the message of the commit at `tree`'s branch tip names, as the
    words of its command: the line set on its own, indented, that runs the
    program the pause commit's own undo runs. Read off the message rather than
    typed here, so it is what the run told the developer to run."""
    program = story_coordinator.PAUSE_UNDO_COMMAND.split()[0]
    message = capacity.git(tree, "log", "-1", "--format=%B")
    named = [line.split() for line in message.splitlines()
             if line[:1].isspace() and line.split()[:1] == [program]]
    assert len(named) == 1, f"the tip names no single undo:\n{message}"
    return named[0]


@pytest.mark.parametrize("tracked", [True, False],
                         ids=["run directory committed", "run directory ignored"])
@pytest.mark.parametrize("ending", sorted(ENDINGS))
def test_the_undo_the_branch_tip_names_puts_the_paused_work_back(
        environment, ending, tracked):
    """Whatever ended the process, running the undo the commit at the branch
    tip names puts the refused stage's half-written work back as an
    uncommitted change, and leaves the branch where it stood when the stage
    was refused, with no pause commit on it.

    Where the target commits its run directory and the pause recorded a
    choice, the tip is the commit of those records above the pause's two
    commits, where the pause commit's own undo, which counts back from the
    tip, no longer reaches; the records commit has to name one that does.
    Where the run directory is ignored the tip is the pause commit itself,
    whose own undo is the one named: the control showing the undo is read off
    whichever commit is at the tip. Each absence after the undo is controlled
    by the same check made before it, which finds the pause commit on the
    branch and the half-written work committed."""
    target, _, runner = end_while_paused(environment, ending, tracked=tracked)
    tree = capacity.run_tree(target)
    pause = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    records = story_coordinator.PAUSE_RECORD_SUBJECT.format(story_id=STORY_ID)
    half_written = HALF_WRITTEN.as_posix()

    before = capacity.subjects(target)
    assert before[0] == (records if tracked and choices_taken(target)
                         else pause)
    assert pause in before
    committed = capacity.git(tree, "show", f"HEAD:{half_written}")
    assert committed == capacity.APP_MID_STAGE

    subprocess.run(undo_the_tip_names(tree), cwd=tree, check=True,
                   capture_output=True, text=True)

    assert head(tree) == runner.refused_on[0]
    assert pause not in capacity.subjects(target)
    back = (tree / HALF_WRITTEN).read_text(encoding="utf-8")
    assert back == capacity.APP_MID_STAGE
    changed = capacity.git(tree, "diff", "--name-only", "HEAD").split()
    assert half_written in changed


@pytest.mark.parametrize("tracked", [True, False],
                         ids=["run directory committed", "run directory ignored"])
def test_after_a_restart_refused_again_the_undo_the_tip_names_reaches_the_latest_pause_pair(
        environment, tracked):
    """A stage restarted at the terminal and refused again leaves two pause
    pairs on the branch, one above the other, and the run then stops. Running
    the undo the commit at the branch tip names leaves the branch where it
    stood when the stage was refused the second time — on the first pair,
    which stays for its own undo to put back — rather than reaching past it
    to where the first refusal stood.

    Where the target commits its run directory the tip is the records commit
    above the second pair; where it is ignored the tip is the second pair's
    pause commit: the control showing the undo is read off whichever commit
    is at the tip. The half-written work is not held to show as an
    uncommitted change here, since the first pair already committed the same
    content at the commit the undo leaves the branch on."""
    target, harness, scene, runner = staged(
        environment, {0: BEYOND, 1: BEYOND}, typed(RESTART), typed(STOP))
    if not tracked:
        ignore_the_run_directory(target)

    assert run(target, harness, runner, scene) == PAUSED

    tree = capacity.run_tree(target)
    pause = story_coordinator.pause_commit_subject(STORY_ID, WRITING)
    records = story_coordinator.PAUSE_RECORD_SUBJECT.format(story_id=STORY_ID)
    assert capacity.subjects(target)[0] == (records if tracked else pause)

    subprocess.run(undo_the_tip_names(tree), cwd=tree, check=True,
                   capture_output=True, text=True)

    assert runner.refused_on[1] != runner.refused_on[0]
    assert head(tree) == runner.refused_on[1]
    assert pause in capacity.subjects(target)


# --------------------------------------------------------------------------
# The question on a real terminal
# --------------------------------------------------------------------------


#: The floor under a read of a line already typed into the terminal: it
#: returns the moment the line is there, and reaching this means it never
#: came, which is a failure rather than a slow machine.
NEVER_CAME = 30.0


class Terminal:
    """A pseudo-terminal: what is typed at it, and the question asked on it."""

    def __init__(self):
        self.master, self.slave = pty.openpty()
        self.input = os.fdopen(self.slave, "rb", buffering=0, closefd=False)
        self.question = usage_limit_question.TerminalQuestion(
            self.input, io.StringIO())

    def type(self, text: str) -> None:
        os.write(self.master, text.encode())

    def end_of_input(self) -> None:
        """What typing the terminal's end-of-file character at the start of a
        line delivers: a read that returns nothing."""
        eof = termios.tcgetattr(self.slave)[6][termios.VEOF]
        os.write(self.master, eof if isinstance(eof, bytes) else bytes([eof]))

    def close(self) -> None:
        self.input.close()
        os.close(self.slave)
        os.close(self.master)


@pytest.fixture
def terminal():
    made = Terminal()
    yield made
    made.close()


# Each case of a pseudo-terminal below is the POSIX half of the terminal
# module calling POSIX itself, and runs on macOS and Linux only. On Windows the
# question reads the console through `msvcrt`, which a pseudo-terminal cannot
# stand in for, and that half's discard, timed read, empty read and end of
# input are tested in
# tests/test_terminal_keys_and_timed_answers_are_read_on_each_system.py.


@conftest.posix_only("terminal_input", "a pseudo-terminal read through select "
                     "after tcflush discards what was typed ahead")
def test_what_was_typed_before_the_question_was_shown_is_not_an_answer(
        terminal):
    """Restart typed while the run was still working, then the question shown,
    then stop typed: the answer read is stop."""
    terminal.type(typed(RESTART))
    terminal.question.show("the question")
    terminal.type(typed(STOP))

    line = terminal.question.read(NEVER_CAME)
    assert usage_limit_question.choice_of(line, CHOICES) == STOP


@conftest.posix_only("terminal_input", "a pseudo-terminal read through select")
def test_without_the_question_shown_what_was_typed_ahead_is_read(terminal):
    """The control for the discard above: the same terminal, the question
    never shown, and the line typed ahead is what is read."""
    terminal.type(typed(RESTART))

    line = terminal.question.read(NEVER_CAME)
    assert usage_limit_question.choice_of(line, CHOICES) == RESTART


@conftest.posix_only("terminal_input", "a pseudo-terminal read through select")
def test_a_read_with_nothing_typed_answers_nothing(terminal):
    """A piece of the wait in which nothing was typed is an answer of
    nothing, not an error and not a choice."""
    assert terminal.question.read(0) is None


@conftest.posix_only("terminal_input", "a pseudo-terminal's end-of-file character, "
                     "read through select")
def test_end_of_input_on_the_terminal_is_end_of_input_to_the_run(terminal):
    """What the wait takes as unattended from then on."""
    terminal.end_of_input()
    with pytest.raises(EOFError):
        terminal.question.read(NEVER_CAME)


# --------------------------------------------------------------------------
# A process in a background process group is not asked
# --------------------------------------------------------------------------


#: A child that makes the terminal on its standard input its controlling
#: terminal, so it leads that terminal's foreground process group, and then
#: forks a process into a group of its own on the same terminal — a
#: background job there. Each says whether it may prompt, and whether the
#: terminal question can ask, on standard output, which is a pipe.
GROUPS = '''\
import fcntl, os, sys, termios
sys.path.insert(0, sys.argv[1])
import plan_run_offer, usage_limit_question
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
def say(who):
    asked = usage_limit_question.TerminalQuestion(sys.stdin, sys.stdin)
    print(who, plan_run_offer.can_prompt(sys.stdin), asked.can_ask(),
          flush=True)
say("foreground")
child = os.fork()
if child == 0:
    os.setpgid(0, 0)
    say("background")
    os._exit(0)
os.waitpid(child, 0)
'''

#: A child on a terminal it has not made its controlling terminal, in a new
#: session: the foreground group cannot be determined there.
NEW_SESSION = '''\
import sys
sys.path.insert(0, sys.argv[1])
import plan_run_offer
print("new session", plan_run_offer.can_prompt(sys.stdin), flush=True)
'''

ORCHESTRATION = str(capacity.REPO_ROOT / "orchestration")


def answers_on_a_fresh_terminal(child: str) -> dict[str, list[str]]:
    """What `child` prints, run on a terminal of its own in a session of its
    own, by who said it."""
    master, slave = pty.openpty()
    try:
        done = subprocess.run([sys.executable, "-c", child, ORCHESTRATION],
                              stdin=slave, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True,
                              start_new_session=True)
    finally:
        os.close(slave)
        os.close(master)
    assert done.returncode == 0, done.stderr
    said = {}
    for line in done.stdout.splitlines():
        words = line.split()
        answers = [word for word in words if word in ("True", "False")]
        said[" ".join(word for word in words if word not in answers)] = answers
    return said


# The foreground and background groups below are the POSIX half of the
# terminal module asking the terminal's foreground process group; a Windows
# process is never a background job, which
# tests/test_terminal_keys_and_timed_answers_are_read_on_each_system.py checks.


@conftest.posix_only("terminal_input", "a terminal's foreground process group, "
                     "asked through tcgetpgrp of a forked background job")
def test_a_process_in_a_background_group_is_not_asked_and_the_foreground_is():
    """The foreground process may be prompted and asked; a process in another
    group on the same terminal may be neither, because a read there would have
    the shell stop it."""
    said = answers_on_a_fresh_terminal(GROUPS)
    assert said["foreground"] == ["True", "True"]
    assert said["background"] == ["False", "False"]


@conftest.posix_only("terminal_input", "a pseudo-terminal's foreground process "
                     "group, which tcgetpgrp cannot determine")
def test_where_the_foreground_group_cannot_be_determined_the_answer_is_as_before():
    """A terminal in a new session that is not the caller's controlling
    terminal, and a terminal of this process's that is not its controlling one,
    are each answered as their terminal answer alone says."""
    assert answers_on_a_fresh_terminal(NEW_SESSION)["new session"] == ["True"]

    master, slave = pty.openpty()
    try:
        with os.fdopen(slave, "rb", buffering=0, closefd=False) as stream:
            assert plan_run_offer.can_prompt(stream) is True
    finally:
        os.close(slave)
        os.close(master)


def test_a_stand_in_with_no_descriptor_is_answered_as_its_terminal_answer_says():
    """A stand-in with no file descriptor is answered as its terminal answer
    alone says; a stream that is not a terminal is not one. Split from the case
    above, whose pseudo-terminals exist on macOS and Linux only, so this half
    runs on every system."""

    class StandIn:
        def isatty(self):
            return True

    assert plan_run_offer.can_prompt(StandIn()) is True
    assert plan_run_offer.can_prompt(io.StringIO()) is False
