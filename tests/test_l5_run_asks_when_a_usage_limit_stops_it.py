"""Independent validation for story-259 (brief #503): `l5-run`, stopped by a
usage limit, asks at the terminal it was started from what to do.

`run_story` asks nothing unless it is handed the question, and only
`scripts/l5-run` hands it over, so every run the rest of the suite makes is a
run with no terminal. This module is where the handing over is observed rather
than inferred: the real `l5-run`, on a pseudo-terminal, against a throwaway
target, with a stub `claude` on PATH whose every invocation is refused for a
usage limit in the shape the CLI reports one — the `rate_limit` flag on the
message that ended it, the structured record of the limit with its reset
beside it, and the 2026-11-20 wording. The run must show the question on that
terminal, discard what was typed before the question appeared, and act on the
answer typed after it.

The workflow, target and bound are `tests/test_capacity_pause.py`'s, the
harness root is a copy of this repository's `orchestration/`, `scripts/` and
`hooks/` beside that workflow, and the pseudo-terminal is drained through
`tests/test_plan_commit.py`'s helpers, as every other module driving a script
on one is.

One precondition is reported rather than asserted. The question discards what
was typed ahead of it the moment it has been shown, so an answer typed in the
instant between the question appearing and the discard is discarded with it,
and the run then stops when its bound passes, by default. Nothing the run
prints after the discard marks the moment it is safe to type, so a run that
stopped by default here is one whose answer was never read: that is reported
through `machine_load.inconclusive`, and a run that took any other choice, or
more than one, is a failure.

The control for "the question was shown on the terminal" is the same run with
no terminal, which shows no question, reads nothing and stops at once.
"""
import functools
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import conftest

# A module that exists on macOS and Linux only, bound where it exists so this
# module loads on Windows too; a test using it there fails naming it.
pty = conftest.module_where_it_exists("pty")

import machine_load  # noqa: E402
import test_capacity_pause as capacity
from test_a_usage_limit_offers_to_wait_stop_or_restart import choices_taken
from test_plan_commit import drain, wait_for_the_pty_to_say
from test_terminal_keys_and_timed_answers_are_read_on_each_system import Console

import agent_runner
import plan_approval
import story_coordinator
import terminal_input
import usage_limit_question
from brief_key import STORY_OPTION
from operating_system import WINDOWS

STORY_ID = capacity.STORY_ID
WRITING = capacity.WRITING
PAUSED = story_coordinator.PAUSE_EXIT_CODE
STOP = usage_limit_question.STOP
RESTART = usage_limit_question.RESTART
CHOICES = (usage_limit_question.WAIT, STOP, RESTART)
LETTER = usage_limit_question.LETTERS

#: What the CLI said on 2026-11-20, which the stub says on every invocation.
SAID = "You've hit your monthly spend limit · raise it in your account settings"

#: The reset the stub reports: the first second of 2100, so it is still to come
#: whenever this runs and lies far beyond the bound.
FAR_RESET = 4_102_444_800

#: The bound the target configures: how long the run waits for an answer
#: before it stops by default. An answer typed after the question has been
#: read for is acted on at once, so this is how long a run whose answer was
#: never read takes to end, and it is well inside the drain's own deadline.
ANSWER_WINDOW = 30

#: The last line the question shows, as the question module words it, so
#: "the question was shown" is a wait for exactly what is printed last.
ASKED = usage_limit_question.message(
    story=STORY_ID, stage=WRITING, limit_record=True, reset_at=None, now=0.0,
    said=SAID, unanswered="", offered=(STOP, RESTART), resume="",
).splitlines()[-1]

#: A stub `claude`: it reads the prompt, counts itself, prints the events it
#: was handed and exits as a refused invocation does. It is started through
#: the interpreter, named as the command started in place of `claude`.
STUB = '''\
import json
import os
import sys

sys.stdin.read()
with open(os.environ["L5_STUB_CALLS"], "a", encoding="utf-8") as calls:
    calls.write("invoked\\n")
for event in json.loads(os.environ["L5_STUB_EVENTS"]):
    sys.stdout.write(json.dumps(event) + "\\n")
sys.stdout.flush()
sys.exit(1)
'''

#: What the stub prints: the flagged message the CLI ends a refused
#: invocation with, carrying its record of the limit, and the result event.
REFUSAL = [
    capacity.flagged(agent_runner.RATE_LIMIT,
                     record=capacity.rejected(FAR_RESET), text=SAID),
    {"type": "result", "is_error": True, "result": SAID},
]


class Setting:
    """A harness root, a target and the environment `l5-run` is started in."""

    def __init__(self, tmp_path: Path):
        self.harness = conftest.materialize_workflow(
            capacity.WORKFLOW, tmp_path / "harness", rules=capacity.RULES,
            copy=("orchestration", "scripts", "hooks"))
        capacity._init(self.harness, "harness")
        self.target = capacity.build_target(tmp_path / "target",
                                            bound=ANSWER_WINDOW)
        stub = tmp_path / "claude_stand_in.py"
        stub.write_text(STUB, encoding="utf-8")
        self.calls = tmp_path / "calls"
        # The stub named as the command started in place of `claude` and run
        # through the interpreter, the shared fake both systems start; nothing
        # is put on PATH, which Windows would not start a fake from.
        self.env = conftest.fake_claude_environment(stub)
        self.env["L5_STUB_CALLS"] = str(self.calls)
        self.env["L5_STUB_EVENTS"] = json.dumps(REFUSAL)

    @property
    def command(self) -> list[str]:
        return [sys.executable, str(self.harness / "scripts" / "l5-run"),
                "--story", STORY_ID]

    def invocations(self) -> int:
        if not self.calls.exists():
            return 0
        return len(self.calls.read_text(encoding="utf-8").splitlines())

    def uncommitted(self) -> str:
        return capacity.git(capacity.run_tree(self.target), "status",
                            "--porcelain")


class AConsoleStream(io.StringIO):
    """A standard stream at a Windows console: a terminal, never read, since
    the console is read through `msvcrt`."""

    def isatty(self) -> bool:
        return True


def test_l5_run_hands_its_question_to_the_run_and_on_windows_it_reads_the_console(
        target_root, monkeypatch):
    """The Windows counterpart of the run on a pseudo-terminal below, which
    Windows has none of: there the question reads the console. `l5-run`'s own
    entry, at a terminal, hands the run its terminal question; the question,
    reading a console that holds restart typed while the run was working and
    stop typed after, can ask, shows its message there, discards the restart
    and reads stop. The run is a stand-in asking as the run asks — show, then
    read within the bound — and what the run does with each answer is the
    subject of tests/test_a_usage_limit_offers_to_wait_stop_or_restart.py,
    which runs on every system. Driven on every system, the terminal module
    told to take its Windows half."""
    console = Console(typed=f"{LETTER[STOP]}\r", ahead=f"{LETTER[RESTART]}\r")
    monkeypatch.setitem(sys.modules, "msvcrt", console)
    for name in ("discard_typed_ahead", "timed_line", "in_the_background"):
        monkeypatch.setattr(terminal_input, name,
                            functools.partial(getattr(terminal_input, name),
                                              system=WINDOWS))
    script = conftest.load_script("l5-run", name="l5_run_asks_at_a_console")
    monkeypatch.setattr(script.plan_approval, "approve_waiting_plan",
                        lambda *args, **keywords: plan_approval.Outcome(True))
    asked = []

    def run_story(story_id, harness_root, target_root, runner=None,
                  start_stage=None, base=None, question=None, requested_by=None):
        asked.append(question)
        question.show(ASKED)
        asked.append(question.read(ANSWER_WINDOW))
        return PAUSED

    monkeypatch.setattr(script.story_coordinator, "run_story", run_story)
    stdout = AConsoleStream()
    monkeypatch.setattr(sys, "stdin", AConsoleStream())
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "argv", ["l5-run", STORY_OPTION, conftest.SAMPLE_STORY_ID])
    monkeypatch.chdir(target_root)

    status = script.main()

    question, answer = asked
    assert status == PAUSED
    assert isinstance(question, usage_limit_question.TerminalQuestion)
    assert question.can_ask()
    assert ASKED in stdout.getvalue()
    assert console.ahead == []
    assert usage_limit_question.choice_of(answer, CHOICES) == STOP


# Driven on a pseudo-terminal, which Windows has none of. There `l5-run`
# handing the run its question, the question reading the console and taking
# stop rather than the restart typed ahead of it, and the run stopping paused
# at once on stop, naming the command that restarts it, are checked together.
@conftest.skipped_on_windows(
    "tests/test_l5_run_asks_when_a_usage_limit_stops_it.py"
    "::test_l5_run_hands_its_question_to_the_run_and_on_windows_it_reads_the_console",
    "tests/test_a_usage_limit_offers_to_wait_stop_or_restart.py"
    "::test_stop_now_stops_at_once_and_prints_the_command_that_restarts_it",
    "tests/test_a_usage_limit_offers_to_wait_stop_or_restart.py"
    "::test_the_message_says_what_stopped_the_run_when_it_resets_and_the_choices")
def test_l5_run_asks_at_its_terminal_and_acts_on_the_answer(tmp_path):
    """Restart is typed while the run is still working, the question appears,
    and stop is typed: the run says what stopped it and offers the choices on
    that terminal, takes stop and not the restart typed ahead of the
    question, stops paused naming the command that restarts it, and leaves
    nothing uncommitted. The stub was invoked once, so the stage was never
    re-entered on the line typed ahead. Driven on a pseudo-terminal and a
    session of its own, which Windows has neither of."""
    setting = Setting(tmp_path)
    master, slave = pty.openpty()
    os.write(master, f"{LETTER[RESTART]}\n".encode())
    process = subprocess.Popen(setting.command, cwd=setting.target,
                               env=setting.env, stdin=slave, stdout=slave,
                               stderr=slave, start_new_session=True)
    os.close(slave)
    heard = ""
    try:
        heard = wait_for_the_pty_to_say(master, ASKED)
        os.write(master, f"{LETTER[STOP]}\n".encode())
    finally:
        status, rest = drain(process, master)
    said = heard + rest

    assert status == PAUSED, said
    assert SAID in said and WRITING in said
    assert usage_limit_question.local_time(FAR_RESET) in said
    assert story_coordinator.resume_command(STORY_ID) in said
    taken = choices_taken(setting.target)
    if [(one.choice, one.by_default) for one in taken] == [(STOP, True)]:
        machine_load.inconclusive(
            "the run stopped by default when its bound passed, so the answer "
            "typed once the question appeared was never read: it reached the "
            "terminal before the question had discarded what was typed ahead "
            "of it")
    assert [(one.choice, one.answered) for one in taken] == [(STOP, True)]
    assert setting.invocations() == 1
    assert setting.uncommitted().strip() == ""


def test_l5_run_with_no_terminal_asks_nothing_and_stops_at_once(tmp_path):
    """The control for the run above: standard input not a terminal, so no
    question is shown and nothing is read. The run prints what stopped it
    without the choices, stops paused at once, and records the stop as taken
    by default because no terminal could be asked."""
    setting = Setting(tmp_path)

    done = subprocess.run(setting.command, cwd=setting.target, env=setting.env,
                          stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8")

    assert done.returncode == PAUSED, done.stdout + done.stderr
    assert ASKED not in done.stdout
    assert SAID in done.stdout
    assert story_coordinator.resume_command(STORY_ID) in done.stdout
    [taken] = choices_taken(setting.target)
    assert taken.choice == STOP and taken.by_default
    assert "terminal" in taken.message
    assert setting.invocations() == 1
