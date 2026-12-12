"""Independent validation for story-313 (brief #522): an agent's log reads as
lines a person reads.

A run's log holds what Claude Code printed, one JSON record to a line, most of
them of no use to somebody watching and some of them megabytes long.
`claude_log` turns each line of the log into the lines a person reads, which
may be none. Written from the story's acceptance criteria rather than from the
implementation, over records in the shape the CLI writes them:

  * **an agent's words** are given whole;
  * **a tool it uses** is one line naming the tool and what it was used on,
    with a file named beneath the tree the agent works in, and never what it
    was handed to write;
  * **a use that failed or was refused** is one line saying why, once, though
    the log says it twice; one that succeeded says nothing, however much it
    answered; and a command left in the background says how it ended where it
    failed or was stopped;
  * **a turn's end** is one line with how long it took and what it cost, and
    why where it ended in an error;
  * **a usage limit reached, and a request sent again,** are one line each;
  * **a sub-agent's** lines say they are a sub-agent's;
  * **a line that is not a record** is given as it stands;
  * **no record raises**, whatever it lacks or holds, and none is given raw;
  * **the moment a record says it was written** (story-319, brief #710) is
    given with its lines by the reading `l5-watch` asks for, read from the
    record's ISO 8601 time whether it ends in a Z or carries an offset, and
    by the same function the agent runner reads a refused message's time
    with; a record with no time that can be read has none, and the lines are
    the ones the reading without the moment gives.

"Says nothing" is an absence, and each sits beside the record that does say
something for the one difference between them: a tool's answer beside the same
answer marked as a failure, a limit that was not reached beside one that was.

The names of the fields the CLI uses that the agent runner also reads are
taken from it. Every record here is this module's own input, its times among
them, written from moments this module chose. Nothing invokes a model, sleeps
or reads a clock.
"""
from __future__ import annotations

import calendar
import json
import re
import time
from datetime import datetime, timedelta, timezone

import pytest

import agent_runner
import claude_log

#: The tree the agent works in, which the files it names are beneath.
TREE = "/work/a-tree-of-this-module"

#: Words no line may carry: what a tool was handed to write, or answered.
CONTENTS = "xyzzy-the-contents-of-a-file"


def assistant(*blocks: dict, **fields) -> dict:
    return {"type": "assistant", "message": {"role": "assistant",
                                             "content": list(blocks)}, **fields}


def words(text: str) -> dict:
    return {"type": "text", "text": text}


def uses(tool: str, *, use: str = "use-1", **given) -> dict:
    return {"type": "tool_use", "id": use, "name": tool, "input": given}


def answered(content, *, use: str = "use-1", failed: bool = False, **fields) -> dict:
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": use, "content": content,
         "is_error": failed}]}, **fields}


def refused(why: str, *, use: str = "use-1", tool: str = "Bash") -> dict:
    return {"type": "system", "subtype": "permission_denied", "tool_name": tool,
            "tool_use_id": use, "decision_reason": why, "message": why}


def notified(status: str, summary: str, *, use: str = "use-1") -> dict:
    """How a command the agent started ended, as the CLI says it of itself."""
    return {"type": "system", "subtype": "task_notification", "task_id": "b1",
            "tool_use_id": use, "status": status, "summary": summary}


def ended(**fields) -> dict:
    return {"type": "result", "subtype": "success", "is_error": False, **fields}


def said(*records) -> list[str]:
    """What one log's records say, in order, read by one renderer."""
    renderer = claude_log.Renderer(TREE)
    lines = []
    for record in records:
        lines += renderer.lines(json.dumps(record))
    return lines


# --------------------------------------------------------------------------
# What the agent says and does
# --------------------------------------------------------------------------


def test_an_agents_words_are_given_whole():
    """Every line of them in order, however long, the blank ones between
    paragraphs aside; and more than one block of them in one message."""
    long = "a sentence that goes on. " * 2_000
    spoken = f"The first paragraph.\n\n{long}\n  an indented line"

    lines = said(assistant(words(spoken), words("And another block.")))

    assert [line.strip() for line in lines] == [
        "The first paragraph.", long.strip(), "an indented line",
        "And another block."]


@pytest.mark.parametrize("tool, given, subject", [
    ("Bash", {"command": "python3 check.py", "description": "Read the table of costs"},
     "Read the table of costs"),
    ("Bash", {"command": "python3 check.py --all"}, "python3 check.py --all"),
    ("Read", {"file_path": f"{TREE}/orchestration/outbox.py"}, "orchestration/outbox.py"),
    ("Read", {"file_path": "/somewhere/else/notes.md"}, "/somewhere/else/notes.md"),
    ("Edit", {"file_path": f"{TREE}/README.md", "old_string": CONTENTS,
              "new_string": CONTENTS}, "README.md"),
    ("Write", {"file_path": f"{TREE}/new.py", "content": CONTENTS}, "new.py"),
    ("Grep", {"pattern": "def take", "path": TREE}, "def take"),
    ("WebFetch", {"url": "https://example.invalid/page", "prompt": CONTENTS},
     "https://example.invalid/page"),
])
def test_a_tool_an_agent_uses_is_one_line_naming_it_and_what_it_was_used_on(
        tool, given, subject):
    """A file in the tree is named beneath it, so the line names no path a
    reader has to pick the end off."""
    [line] = said(assistant(uses(tool, **given)))

    assert line.startswith(tool)
    assert line.removeprefix(tool).strip(" :") == subject
    assert CONTENTS not in line


def test_a_tool_never_seen_is_named_and_what_it_was_given_is_not_shown():
    """What it was given may be anything, a file's contents among them."""
    [line] = said(assistant(uses("SomethingNew", payload=CONTENTS, also=[CONTENTS])))

    assert line == "SomethingNew"


def test_a_command_of_many_lines_is_one_line_of_a_bounded_length():
    """Its control is the case above, where a short command is given whole."""
    script = "import sys  # the first line\n" + f"print({CONTENTS!r})\n" * 50
    [first] = said(assistant(uses("Bash", command=script)))
    assert "import sys  # the first line".split() == first.split()[1:]

    [long] = said(assistant(uses("Bash", command="x" * 50_000)))
    assert len(long) < 1_000


def test_an_agents_thinking_is_not_among_its_words():
    thinking = {"type": "thinking", "thinking": CONTENTS}

    assert said(assistant(thinking)) == []
    assert said(assistant(thinking, words("What it says."))) == ["What it says."]


# --------------------------------------------------------------------------
# How a use ended
# --------------------------------------------------------------------------


def test_a_use_that_succeeded_says_nothing_and_the_same_answer_as_a_failure_is_one_line():
    """However much it answered: a file read whole, or a command's output."""
    contents = f"{CONTENTS}\n" * 3_000
    use = assistant(uses("Read", file_path=f"{TREE}/a.py"))

    succeeded = said(use, answered(contents))
    failed = said(use, answered(contents, failed=True))

    assert len(succeeded) == 1 and CONTENTS not in succeeded[0]
    assert failed[:1] == succeeded
    assert len(failed) == 2 and len(failed[1]) < 1_000


@pytest.mark.parametrize("answer, why", [
    ("Exit code 2\nusage: tool [-h]\ntool: error: no such option: --strict",
     "no such option: --strict"),
    ("<tool_use_error>File has not been read yet.</tool_use_error>",
     "File has not been read yet."),
    ([{"type": "text", "text": "The server answered nothing."}],
     "The server answered nothing."),
], ids=["a command", "a tool's own error", "an answer in blocks"])
def test_a_use_that_failed_is_one_line_naming_the_tool_and_why(answer, why):
    """The tool is named from the use itself, which another use stands
    between: the failure names only the use it is of."""
    lines = said(
        assistant(uses("Bash", use="use-1", command="tool --strict")),
        assistant(uses("Read", use="use-2", file_path=f"{TREE}/a.py")),
        answered(answer, use="use-1", failed=True))

    assert len(lines) == 3
    assert lines[-1].startswith("Bash failed")
    assert why in lines[-1]
    assert "usage:" not in lines[-1] and "tool_use_error" not in lines[-1]


def test_a_use_that_was_refused_is_said_once_with_why():
    """The log says a refusal twice, as itself and as the failure of the use,
    which is the one line; a failure of another use after it is its own."""
    why = "Path is outside the working directories"
    lines = said(
        assistant(uses("Write", use="use-1", file_path="/elsewhere/a.py")),
        refused(why, use="use-1", tool="Write"),
        answered(f"Permission to use Write has been denied: {why}", use="use-1",
                 failed=True),
        assistant(uses("Bash", use="use-2", command="false")),
        answered("Exit code 1", use="use-2", failed=True))

    assert len(lines) == 4
    assert lines[1].startswith("Write refused") and why in lines[1]
    assert lines[3].startswith("Bash failed")


@pytest.mark.parametrize("status, how", [
    ("failed", "failed with exit code 1"),
    ("stopped", "was stopped after reaching its background time limit"),
])
@pytest.mark.parametrize("command", [
    "python3 -c \"\nimport check\ncheck.every_one()\n\"",
    "python3 check.py " + " ".join(f"a/file/{one}.py" for one in range(500)),
], ids=["of several lines", "too long to be given whole"])
def test_a_command_left_in_the_background_is_one_line_saying_how_it_ended(
        command, status, how):
    """The agent went on without it, so nothing else in the log says what
    became of it. The CLI's account opens with the command, however many lines
    that has, and closes with how it ended: the line keeps both ends of it and
    its length is bounded. One that completed says nothing."""
    use = assistant(uses("Bash", command=command, description="Check every one"))
    left = answered("Command running in background with ID: b1")

    used, line = said(use, left, notified(status, f'Background command "{command}" {how}'))

    assert "in the background" in line
    assert "python3" in line and line.endswith(how)
    assert "\n" not in line and len(line) < 2 * claude_log.WHY_CHARS
    assert said(use, left, notified(
        "completed", f'Background command "{command}" completed (exit code 0)')) == [used]


@pytest.mark.parametrize("status", ["failed", "stopped"])
def test_a_background_command_whose_account_is_the_command_alone_says_how_it_ended_too(
        status):
    """The account is what the agent said the command was for, and only the
    record's status says what became of it."""
    [line] = said(notified(status, "Check every one of them"))

    assert status in line and "Check every one of them" in line


def test_a_command_waited_for_that_fails_is_said_once():
    """The log says it twice, as the CLI's account of the command and as the
    failure of the use, which is the one line."""
    lines = said(assistant(uses("Bash", command="tool --strict")),
                 notified("failed", "tool --strict"),
                 answered("Exit code 2\nno such option: --strict", failed=True))

    assert len(lines) == 2
    assert lines[1].startswith("Bash failed") and "no such option" in lines[1]


# --------------------------------------------------------------------------
# The turn, the service and a sub-agent
# --------------------------------------------------------------------------


def test_a_turns_end_is_one_line_with_how_long_it_took_and_what_it_cost():
    """Its result's text is the agent's last words, already given, so it is
    not given again; a turn that ended in an error says why."""
    [line] = said(ended(duration_ms=(90 * 60 + 12) * 1000, total_cost_usd=12.3456,
                        result=CONTENTS))
    assert "1h 30m" in line and "$12.35" in line
    assert CONTENTS not in line

    [failed] = said(ended(duration_ms=60_000, is_error=True,
                          result="Credit balance is too low"))
    assert "error" in failed and "Credit balance is too low" in failed
    assert "error" not in line


#: What the CLI puts in a failed turn's list of errors: a line marked as being
#: for its own developers, and sentences for a person.
FOR_ITS_DEVELOPERS = "[ede_diagnostic] result_type=user last_content_type=n/a"
OUT_OF_MONEY = "Reached maximum budget ($30)"
WHAT_BROKE = "The connection was closed before the answer was whole"


@pytest.mark.parametrize("told, why", [
    ({"subtype": "error_max_budget_usd", "errors": [OUT_OF_MONEY]}, OUT_OF_MONEY),
    ({"subtype": "error_during_execution",
      "errors": [FOR_ITS_DEVELOPERS, WHAT_BROKE]}, WHAT_BROKE),
    ({"subtype": "error_during_execution",
      "errors": [WHAT_BROKE, OUT_OF_MONEY]}, WHAT_BROKE),
    ({"subtype": "error_during_execution"}, "error_during_execution"),
], ids=["its allowance spent", "something broke partway", "two reasons given",
        "no reason given"])
def test_a_turn_that_failed_with_no_result_says_why_in_the_words_the_log_has_for_it(
        told, why):
    """A turn that was cut short has no result, and the CLI gives its reasons
    in a list. The first of them meant for a person is the one given: where
    none is marked as being for the CLI's developers that is the list's first.
    The name the CLI has for that kind of ending is given only where the
    record has no words, and that case is what shows that the others could
    have held it."""
    [line] = said(ended(duration_ms=13 * 60_000, total_cost_usd=30.14, is_error=True,
                        **told))

    assert "13 minutes" in line and "$30.14" in line
    assert line.endswith(why)
    assert (told["subtype"] in line) == (why == told["subtype"])
    assert "ede_diagnostic" not in line


@pytest.mark.parametrize("milliseconds, took", [
    (1_000, "1 second"), (20_400, "20 seconds"), (41_200, "41 seconds"),
    (60_000, "1 minute"), (7 * 60_000, "7 minutes"), (3_600_000, "1h 00m"),
])
def test_how_long_a_turn_took_is_given_in_seconds_until_it_is_a_minute(
        milliseconds, took):
    """A turn of forty-one seconds is not one of a minute."""
    [line] = said(ended(duration_ms=milliseconds, total_cost_usd=0.5))

    assert f"after {took}," in line and "$0.50" in line


def test_a_usage_limit_reached_is_one_line_and_one_not_reached_is_none():
    """The CLI reports the limit's record on requests that were allowed too,
    which is no news."""
    resets = 1_800_000_000

    def limit(status: str) -> dict:
        return {"type": agent_runner.RATE_LIMIT_EVENT, agent_runner.RATE_LIMIT_INFO: {
            "status": status, "rateLimitType": "five_hour",
            agent_runner.RESETS_AT: resets}}

    [line] = said(limit(agent_runner.REJECTED))
    assert "usage limit" in line
    assert time.strftime("%Y-%m-%d %H:%M", time.localtime(resets)) in line
    assert said(limit("allowed")) == []


def test_a_request_sent_again_is_one_line_saying_which_try_and_why():
    [line] = said({"type": "system", "subtype": "api_retry", "attempt": 2,
                   "max_retries": 10, "error": "overloaded", "retry_delay_ms": 900})

    assert "again" in line and "overloaded" in line
    assert "2" in line and "10" in line


def test_a_sub_agents_lines_say_they_are_a_sub_agents():
    """The same records, the agent's own and then a sub-agent's: what each
    says is the same but for whose it is, and the agent's says nothing of a
    sub-agent."""
    records = [assistant(words("Looking at both."), uses("Bash", command="ls")),
               answered("Exit code 1\nno such directory", failed=True)]

    own = said(*[dict(record, parent_tool_use_id=None) for record in records])
    subs = said(*[dict(record, parent_tool_use_id="use-9") for record in records])

    assert len(own) == len(subs) == 3
    for mine, theirs in zip(own, subs):
        assert theirs == f"{claude_log.SUB_AGENT}{mine}"
        assert "sub-agent" in theirs and "sub-agent" not in mine


# --------------------------------------------------------------------------
# What is not one of these records, and what no record does
# --------------------------------------------------------------------------


@pytest.mark.parametrize("line", [
    "warning: something a program wrote to the same stream",
    "  indented, as a traceback is",
    "[a line opening as a list would]",
])
def test_a_line_that_is_not_a_record_is_given_as_it_stands(line):
    assert claude_log.Renderer(TREE).lines(line) == [line]


@pytest.mark.parametrize("record", [
    {"type": "a-kind-never-seen", "message": CONTENTS},
    {"type": "system", "subtype": "a-subtype-never-seen", "text": CONTENTS},
    {"type": "tool_progress", "tool_name": "Bash", "elapsed_time_seconds": 30},
    assistant({"type": "a-block-never-seen", "data": CONTENTS}),
])
def test_a_record_of_a_kind_never_seen_says_nothing_and_stops_nothing(record):
    """The record after it is read as it would have been, by the same
    renderer."""
    assert said(record, assistant(words("Going on."))) == ["Going on."]


#: One record of each kind that is read for something, whether or not it says
#: anything itself.
READ = {
    "words": assistant(words("Some words."), parent_tool_use_id=None),
    "a use": assistant(uses("Bash", command="ls", description="List it")),
    "a failure": answered("Exit code 2\nwhy it failed", failed=True),
    "an answer in blocks": answered([{"type": "text", "text": "why"}], failed=True),
    "a refusal": refused("why it was refused"),
    "a background command's end": {
        "type": "system", "subtype": "task_notification", "tool_use_id": "use-7",
        "status": "failed", "summary": "it failed"},
    "a start": {"type": "system", "subtype": "init", "cwd": TREE},
    "a retry": {"type": "system", "subtype": "api_retry", "attempt": 1,
                "max_retries": 3, "error": "overloaded"},
    "a limit": {"type": agent_runner.RATE_LIMIT_EVENT, agent_runner.RATE_LIMIT_INFO: {
        "status": agent_runner.REJECTED, "rateLimitType": "weekly",
        agent_runner.RESETS_AT: 1_800_000_000}},
    "an end": ended(duration_ms=1_000, total_cost_usd=0.1, is_error=True,
                    result="why it ended"),
    "an end with its reason among its errors": ended(
        subtype="error_during_execution", duration_ms=1_000, total_cost_usd=0.1,
        is_error=True, errors=[FOR_ITS_DEVELOPERS, WHAT_BROKE]),
}

#: What a field may hold in place of what it should: something of each kind
#: JSON has, numbers no clock or integer can hold, and text holding what a
#: terminal acts on and half a character.
ODD = [None, True, False, 0, -1, 10**30, 1e308, float("inf"), float("nan"), "",
       "\x1b[2J\x07\x00\ud800", [], [None, 3, "x"], {}, {"type": 3}]


def with_one_thing_wrong(value):
    """`value` with each of its fields, at any depth, missing or holding each
    of the odd things above, one at a time."""
    for odd in ODD:
        yield odd
    if isinstance(value, dict):
        for field, held in value.items():
            rest = {name: one for name, one in value.items() if name != field}
            yield rest
            for changed in with_one_thing_wrong(held):
                yield {**rest, field: changed}
    elif isinstance(value, list):
        for index, held in enumerate(value):
            for changed in with_one_thing_wrong(held):
                yield [*value[:index], changed, *value[index + 1:]]


@pytest.mark.parametrize("kind", list(READ))
def test_no_record_stops_the_reading_whatever_it_lacks_or_holds(kind):
    """Each record in turn with one thing wrong with it, and each cut short
    where a killed process would cut it. Whatever it was, what comes back is
    lines of text, none of them the record, and the same renderer still reads
    the record after it."""
    whole = READ[kind]
    written = [json.dumps(record) for record in with_one_thing_wrong(whole)
               if isinstance(record, dict)]
    # Not a cut at its very end, which is the whole record.
    entire = json.dumps(whole)
    cut = [entire[:length] for length in range(1, len(entire))]
    assert len(written) > len(ODD)
    renderer = claude_log.Renderer(TREE)

    for line in [*written, *cut]:
        lines = renderer.lines(line)
        assert isinstance(lines, list), line
        for one in lines:
            assert isinstance(one, str), line
            assert '"type"' not in one, (line, one)
        assert renderer.lines(json.dumps(assistant(words("Going on.")))) == ["Going on."]


def test_a_record_cut_short_is_said_to_be_unreadable_and_not_given_raw():
    cut = json.dumps(assistant(words(CONTENTS)))[:-4]

    [line] = claude_log.Renderer(TREE).lines(cut)

    assert CONTENTS not in line
    assert "could not be read" in line


def test_a_record_nested_past_what_can_be_read_stops_nothing():
    renderer = claude_log.Renderer(TREE)

    [line] = renderer.lines('{"type": ' + "[" * 200_000)

    assert "could not be read" in line
    assert renderer.lines(json.dumps(assistant(words("Going on.")))) == ["Going on."]


# --------------------------------------------------------------------------
# The moment a record says it was written
# --------------------------------------------------------------------------


#: A moment of this module's own, to the thousandth of a second, as Claude
#: Code writes one: the fields of a time in UTC, and the thousandths after it.
WRITTEN_AT = calendar.timegm((2026, 12, 11, 19, 51, 46, 0, 0, 0)) + 0.030


def written_at(moment: float, offset: timedelta | None = None,
               timespec: str = "milliseconds") -> str:
    """`moment` in ISO 8601, as a record's time: in UTC ending in Z, as Claude
    Code writes it, where no offset is given, and with `offset` where one is."""
    if offset is None:
        return datetime.fromtimestamp(moment, timezone.utc).isoformat(
            timespec=timespec).replace("+00:00", "Z")
    return datetime.fromtimestamp(moment, timezone(offset)).isoformat(timespec=timespec)


def at(moment: float):
    """`moment` as a reading of one must give it: to the thousandth of a second
    a record's time is written to, and no looser."""
    return pytest.approx(moment, abs=1e-3)


@pytest.mark.parametrize("offset, timespec, moment", [
    (None, "milliseconds", WRITTEN_AT),
    (None, "seconds", int(WRITTEN_AT)),
    (timedelta(0), "milliseconds", WRITTEN_AT),
    (timedelta(hours=5, minutes=30), "milliseconds", WRITTEN_AT),
    (timedelta(hours=-7), "milliseconds", WRITTEN_AT),
], ids=["in UTC ending in Z", "in UTC ending in Z to the second",
        "with a zero offset", "with an offset east of UTC", "with an offset west of UTC"])
def test_the_reading_the_watch_asks_for_gives_the_moment_a_records_time_names(
        offset, timespec, moment):
    """The same moment written each way gives the same moment back, with the
    lines the reading without it gives. The offsets lie on either side of UTC,
    so no zone a machine is set to makes a reading that ignores the offset come
    out right for both; and the Z is one the oldest interpreter the harness
    supports does not read as an offset by itself."""
    record = json.dumps(assistant(words("Said then."), timestamp=written_at(
        WRITTEN_AT, offset, timespec)))

    lines, said_at = claude_log.Renderer(TREE).timed_lines(record)

    assert lines == claude_log.Renderer(TREE).lines(record) == ["Said then."]
    assert said_at == at(moment)


def test_every_line_of_a_log_is_given_alike_by_either_reading_and_each_records_moment_with_it():
    """A log whose lines need the renderer to remember what came before — a
    use and its failure, a refusal the log records twice, a command left in
    the background, a sub-agent's words — beside a line that is not a record,
    one cut short and a blank one. Read by one renderer through the reading
    without the moment and by another through the one with it, every line
    gives the same lines; and each record carrying a time gives that moment,
    each its own, while what is not a record gives none."""
    records = [
        assistant(words("Looking first."), uses("Bash", use="use-1", command="false")),
        answered("Exit code 1\nit failed", use="use-1", failed=True),
        assistant(uses("Write", use="use-2", file_path="/elsewhere/a.py")),
        refused("Path is outside the working directories", use="use-2", tool="Write"),
        answered("Permission to use Write has been denied", use="use-2", failed=True),
        assistant(uses("Bash", use="use-3", command="sleep 9", description="Wait")),
        answered("Command running in background with ID: b1", use="use-3"),
        notified("failed", "Wait failed with exit code 2", use="use-3"),
        assistant(words("A sub-agent's words."), parent_tool_use_id="use-9"),
        ended(duration_ms=1_000, total_cost_usd=0.1),
    ]
    written = [json.dumps(dict(record, timestamp=written_at(WRITTEN_AT + number)))
               for number, record in enumerate(records)]
    others = ["warning: something a program wrote to the same stream",
              json.dumps(assistant(words(CONTENTS)))[:-4], ""]
    without, timed = claude_log.Renderer(TREE), claude_log.Renderer(TREE)

    given = [(without.lines(line), timed.timed_lines(line)) for line in written + others]

    for line, (lines, (timed_lines, _)) in zip(written + others, given):
        assert timed_lines == lines, line
    assert [moment for _, (_, moment) in given[:len(written)]] == [
        at(WRITTEN_AT + number) for number in range(len(records))]
    assert [moment for _, (_, moment) in given[len(written):]] == [None] * len(others)
    # What this log says, so that the comparison above has lines to compare
    # and the failures among them are each said once.
    said_by_either = [line for lines, _ in given for line in lines]
    assert sum("failed" in line for line in said_by_either) == 2, said_by_either
    assert sum("refused" in line for line in said_by_either) == 1, said_by_either


#: Times a record may carry that name no moment, as text, by what is wrong
#: with each.
UNREADABLE_TIMES = {
    "words": "yesterday",
    "fields that cannot be": re.sub(r"[0-9]", "9", written_at(WRITTEN_AT)),
    "a second zone": written_at(WRITTEN_AT) + "Z",
    "an offset no zone has": written_at(WRITTEN_AT, timedelta(hours=-7))[:-6] + "+25:00",
}


@pytest.mark.parametrize("held", [*ODD, *UNREADABLE_TIMES.values()], ids=[
    *(f"odd value {number}" for number in range(len(ODD))), *UNREADABLE_TIMES])
def test_a_record_whose_time_cannot_be_read_has_no_moment_and_says_what_it_would(held):
    """Each odd thing a field may hold, and each text that is not a time, in
    the record's time: its lines are the ones the same record with no time
    gives, it has no moment, and nothing is raised. The control is the record
    with a time it can read, which has one."""
    record = assistant(words("Said at some time."))

    lines, said_at = claude_log.Renderer(TREE).timed_lines(
        json.dumps(dict(record, timestamp=held)))

    assert lines == claude_log.Renderer(TREE).lines(json.dumps(record))
    assert said_at is None
    assert claude_log.Renderer(TREE).timed_lines(json.dumps(record))[1] is None
    assert claude_log.Renderer(TREE).timed_lines(json.dumps(dict(
        record, timestamp=written_at(WRITTEN_AT))))[1] == at(WRITTEN_AT)


@pytest.mark.parametrize("held", [
    "0001-01-01T00:00:00", "9999-12-31T23:59:59", "0001-01-01T00:00:00+14:00",
    "9999-12-31T23:59:59-14:00"])
def test_a_records_time_at_the_edge_of_what_can_be_written_raises_nothing(held):
    """A time with no zone is read in local time, which a system may be unable
    to give a moment for so far from now; with or without a zone, the reading
    gives a moment or none, and never raises."""
    lines, said_at = claude_log.Renderer(TREE).timed_lines(
        json.dumps(assistant(words("Said long ago."), timestamp=held)))

    assert lines == ["Said long ago."]
    assert said_at is None or isinstance(said_at, float)
    assert agent_runner.record_time({"timestamp": held}) == said_at


def capacity_refusal(timestamp: str, resets: float) -> dict:
    """The message a capacity stop ends an invocation with, written at
    `timestamp`, naming a limit that resets at `resets`."""
    return assistant(words("You've hit your limit."), timestamp=timestamp,
                     error=agent_runner.CAPACITY_FLAGS[0],
                     **{agent_runner.ERROR_PARAMS: {agent_runner.RATE_LIMIT_INFO: {
                         agent_runner.RESETS_AT: resets}}})


def test_the_runner_and_the_renderer_read_a_records_time_alike():
    """A refused message written at a moment with an offset: the runner counts
    a reset as later than the refusal by the moment the time names, and the
    renderer gives that moment for the same record. The moment the runner is
    given for now lies an hour after it, so a reset counted from now, or from a
    time read without its offset, would not be later."""
    written = written_at(WRITTEN_AT, timedelta(hours=5, minutes=30))
    renderer = claude_log.Renderer(TREE)

    later = agent_runner.capacity_stop(
        None, capacity_refusal(written, WRITTEN_AT + 60), now=WRITTEN_AT + 3600)
    earlier = agent_runner.capacity_stop(
        None, capacity_refusal(written, WRITTEN_AT - 60), now=WRITTEN_AT + 3600)

    assert later is not None and later.reset_at == WRITTEN_AT + 60
    assert earlier is not None and earlier.reset_at is None
    assert renderer.timed_lines(json.dumps(
        capacity_refusal(written, WRITTEN_AT + 60)))[1] == at(WRITTEN_AT)


def test_the_runner_and_the_renderer_read_a_records_time_through_one_function(
        monkeypatch):
    """The runner's reading of a record's time is replaced by one that gives
    every record a moment of this test's own. The renderer gives that moment,
    and the runner counts a reset from it, though each record's own time names
    another: so both go through it, and neither reads a time by itself."""
    given = WRITTEN_AT - 86_400
    monkeypatch.setattr(agent_runner, "record_time", lambda record: given)
    written = written_at(WRITTEN_AT)

    _, said_at = claude_log.Renderer(TREE).timed_lines(
        json.dumps(assistant(words("Said then."), timestamp=written)))
    stopped = agent_runner.capacity_stop(
        None, capacity_refusal(written, given + 60), now=WRITTEN_AT + 3600)

    assert said_at == given
    assert stopped is not None and stopped.reset_at == given + 60
