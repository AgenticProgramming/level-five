"""What a run prints on its terminal: a short account, made to be glanced at.

events.log holds every line a run records, word for word, and l5-watch shows
the detail live. The terminal carries something else: a header saying which
run this is and where the rest of it is, one line as each step starts and one
as it ends, one short line each time the run goes back for another pass, the
problems it meets printed whole, and a summary however the run ends. This
module owns that terminal, and nothing else in a run prints a milestone.

**The classification.** `append_event` hands every entry it writes to `show`,
after both of its writes. What the terminal shows for an entry is decided by
`SHOWN`, one table from an event's kind to its role, refined by the entry's
fields and never by the words of its message: a line's figures and verdicts
are the entry's fields, composed here. A kind the table does not name is shown
all the same, cut to one line that points at events.log, so nothing is hidden
by oversight.

**The display rule.** Colour reaches a stream only where it is a terminal, as
`plan_run_offer.can_prompt` answers that, `NO_COLOR` is unset or empty, and,
on Windows, the console was made to interpret it through
`terminal_input.enable_vt_output`, its mode put back afterwards. `coloured`
is that rule, and l5-status's highlight reads it too. Each meaning has one
symbol and a plain stand-in, used where the stream's encoding cannot encode
the symbol. A write to the terminal that fails is dropped and never raised,
because the terminal is a report and the run must not stop on it.

**The lines.** Every milestone line is composed here and bounded by
`LINE_BOUND`; one that has more to say says where to read it. Problems are
printed whole, in the words they were given, on the stream they were given,
and drawn in the problem colour on a terminal once a run's header is
printed; a header or summary line holding a path or a command is printed
whole too.

**Still running.** A step that has run past `STILL_RUNNING_AFTER_SECONDS`
says so. On a terminal that is one line redrawn in place, which anything else
written to the terminal clears first, and which is gone once the step ends;
written to a file or a pipe it is a new line every
`STILL_RUNNING_PIPE_INTERVAL_SECONDS`, never a line redrawn in place.

**The record.** What the summary needs — each step's row, the outcome, the
push, the suite pass, the board, the briefs filed — is kept in one record,
reset by `begin_run` at the start of each run so nothing carries from one run
to the next in one process. `finish`, which l5-run calls last, prints the
summary for a run that printed a header, and nothing for one refused before it
started.

story_coordinator is imported inside the functions that read it, as
story_inspection.py imports it, so no import cycle forms.
"""
from __future__ import annotations

import atexit
import contextlib
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, TextIO

import brief_key
import plan_run_offer
import terminal_input
import usage_limit_question

#: The longest milestone line this prints, for the reason
#: `story_coordinator.PRINTED_TITLE_MAX_LENGTH` gives its bound: a conventional
#: terminal line, so a line stays one line at the width a developer is most
#: likely reading at. Problems are never shortened, and a header or summary
#: line holding a path or a command is printed whole so it can be copied.
LINE_BOUND = 80

#: How long a step runs before the terminal says it is still running.
STILL_RUNNING_AFTER_SECONDS = 60

#: How often a step still running says so where standard output is a file or a
#: pipe, which gets a new line each time rather than a line redrawn in place.
STILL_RUNNING_PIPE_INTERVAL_SECONDS = 600

#: How often the watch on a running step looks at the clock.
TICK_SECONDS = 1.0

#: The environment variable that turns colour off where it is set to anything
#: but the empty string.
NO_COLOR = "NO_COLOR"

#: The run's events log, by its file name, which a cut line points at.
EVENTS_LOG = "events.log"

#: The escalation summary a stopped run leaves, by its file name.
ESCALATION_SUMMARY = "escalation-summary.md"

#: What a problem is drawn in on a terminal, and what ends it.
PROBLEM_COLOUR = "\033[31m"
COLOUR_END = "\033[0m"

#: The colour of a milestone's symbol, by meaning, on a terminal. Colour only
#: ever repeats what the symbol and the words already say.
_SYMBOL_COLOURS = {
    "passed": "\033[32m",
    "failed": "\033[31m",
    "paused": "\033[33m",
    "sent back": "\033[33m",
    "going back": "\033[33m",
    "interrupted": "\033[31m",
}

# The meanings a symbol carries. Each meaning has one symbol, and each symbol
# one meaning, wherever it is printed.
STARTED = "started"
PASSED = "passed"
FAILED = "failed"
SENT_BACK = "sent back"
PAUSED = "paused"
SKIPPED = "skipped"
INTERRUPTED = "interrupted"
GOING_BACK = "going back"
DETAIL = "detail"
STILL = "still running"
RULE = "rule"
CUT = "cut"

#: Each meaning's symbol and the plain stand-in printed where the stream's
#: encoding cannot encode the symbol.
SYMBOLS: dict[str, tuple[str, str]] = {
    STARTED: ("▶", ">"),
    PASSED: ("✓", "+"),
    FAILED: ("✗", "!"),
    SENT_BACK: ("↺", "@"),
    PAUSED: ("‖", "="),
    SKIPPED: ("↷", "~"),
    INTERRUPTED: ("■", "#"),
    GOING_BACK: ("↩", "<"),
    DETAIL: ("·", "*"),
    STILL: ("⧖", "%"),
    RULE: ("─", "-"),
    CUT: ("…", "..."),
}

# The roles an entry plays on the terminal.
HEADER = "header"
START = "start"
RESULT = "result"
DECISION = "decision"
BACK = "back"
PAUSE = "pause"
STOP = "stop"
END = "end"
HIDDEN = "hidden"

#: What the terminal shows for each kind of event, refined in `show` by the
#: entry's fields. A kind not named here is shown, cut to one line pointing at
#: events.log.
SHOWN: dict[str, str] = {
    "workflow-started": HEADER,
    "resumed": HEADER,
    "whole-story-estimated": HEADER,
    "stage-started": START,
    "inspection-started": START,
    # Only the fresh-clone run before the verifier, told apart by its field;
    # the revert check's and the census's re-runs happen inside their stage.
    "suite-rerun-started": START,
    "stage-completed": RESULT,
    "verification-passed": RESULT,
    "verification-failed": RESULT,
    "clean-clone-passed": RESULT,
    "clean-clone-failed": RESULT,
    "inspection-completed": RESULT,
    "revert-check-permitted": DECISION,
    "revert-check-reverted": DECISION,
    "revert-check-routed": DECISION,
    "suite-census-completed": DECISION,
    "correction-pass-recorded": DECISION,
    "repair-pass-recorded": DECISION,
    "outbox-sweep-started": DECISION,
    "correction-pass-routed": BACK,
    "repair-pass-routed": BACK,
    "self-routed": BACK,
    "returned-to-verification": BACK,
    "capacity-paused": PAUSE,
    "login-paused": PAUSE,
    "escalated": STOP,
    "budget-stopped": STOP,
    "story-completed": END,
    "note": HIDDEN,
    "stage-exception-applied": HIDDEN,
    "correction-pass-grant-applied": HIDDEN,
    "repair-pass-grant-applied": HIDDEN,
    "scope-extension-grant-applied": HIDDEN,
    "scope-extension-refused": HIDDEN,
    "claim-support-checked": HIDDEN,
    "decision-refused": HIDDEN,
    "decision-recorded": HIDDEN,
    "decision-rejected": HIDDEN,
    "story-code-checkpointed": HIDDEN,
    "story-code-repair-committed": HIDDEN,
    "story-code-rolled-back": HIDDEN,
    "finding-judged": HIDDEN,
    "inspection-accounted": HIDDEN,
    "inspection-filed": HIDDEN,
    "suite-run-completed": HIDDEN,
}

# The kinds whose `filed` field counts briefs filed, for the summary: an
# inspection's own record, and the completion filing's.
_COUNTS_FILED = ("inspection-completed", "inspection-filed")

#: The names a step that is not a stage is shown under.
SUITE_STEP = "suite"
INSPECTION_STEP = "inspection"

# What a pass is called, by the kind an entry's `pass_kind` field names.
PASS_RETRY = "retry"
PASS_CORRECTION = "correction"
PASS_REPAIR = "repair"
PASS_AGAIN = "again"
PASS_KINDS = (PASS_RETRY, PASS_CORRECTION, PASS_REPAIR, PASS_AGAIN)
_PASS_WORDS = {
    PASS_RETRY: "retry",
    PASS_CORRECTION: "correction pass",
    PASS_REPAIR: "repair pass",
    PASS_AGAIN: "run again",
}

# How a run ended, as the summary says it.
COMPLETED = "completed"
ESCALATED = "escalated"
COST_STOP = "stopped on a cost ceiling"
WRITE_STOP = "stopped because it could not write"
CAPACITY_PAUSE = "paused for capacity"
LOGIN_PAUSE = "paused because its agent could not log in"
INTERRUPT = "interrupted"

#: What the terminal is watched with: the clock the steps are timed on. A
#: module attribute so a test can hand it a clock of its own.
clock = time.monotonic


@dataclass
class Step:
    """A step the terminal has said started and not yet said ended."""

    name: str
    started: float
    pass_label: str = ""
    cost_mark: int | None = None
    reported: int = 0


@dataclass
class Row:
    """One row of the summary's table: a step this invocation ran."""

    name: str
    pass_label: str
    seconds: float | None
    cost: float | None
    cost_unreadable: bool
    result: str
    said: str = ""


@dataclass
class RunRecord:
    """What the summary needs from the run now going, reset at each start."""

    story_id: str = ""
    story: str = ""
    title: str = ""
    workflow: str = ""
    branch: str = ""
    folder: str = ""
    run_dir: Path | None = None
    begun: float | None = None
    begun_cost: float | None = None
    header_due: dict | None = None
    header_shown: bool = False
    estimate: dict | None = None
    step: Step | None = None
    rows: list[Row] = field(default_factory=list)
    outcome: str = ""
    stopped_at: str = ""
    pushed: bool | None = None
    pushed_tip: str = ""
    remote: str = ""
    suite_pass: bool | None = None
    # The last status this invocation sent that reached the board, and a
    # status sent after it that did not, each as the coordinator named it.
    board_reached: str = ""
    board_missed: str = ""
    publishes_suite_pass: bool = False
    tells_board: bool = False
    filed: int = 0
    colour: list = field(default_factory=list)
    saved_console_mode: int | None = None


_RUN = RunRecord()
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
# The display rule
# --------------------------------------------------------------------------


def colour_allowed(stream: TextIO, *, environ=None, system: str | None = None) -> bool:
    """Whether colour may be written to `stream`: the one rule, for every reader.

    Only where the stream is a terminal, as `plan_run_offer.can_prompt`
    answers that, `NO_COLOR` is unset or empty, and the console interprets
    escape sequences — always on macOS and Linux, and on Windows only once
    `terminal_input.enable_vt_output` has made it, which changes the console's
    mode. A caller that asks this puts the mode back through `coloured`.
    """
    try:
        if not plan_run_offer.can_prompt(stream):
            return False
        if (os.environ if environ is None else environ).get(NO_COLOR):
            return False
        return bool(terminal_input.enable_vt_output(system=system))
    except Exception:  # noqa: BLE001 - a rule that cannot answer answers no
        return False


@contextlib.contextmanager
def coloured(stream: TextIO, *, environ=None,
             system: str | None = None) -> Iterator[bool]:
    """`colour_allowed` for `stream`, with the console's mode put back afterwards.

    The console's output mode is read before the rule may change it and set
    back once the block ends, however it ends; where there is no console mode
    to read — macOS, Linux, or output that is not a console — nothing is put
    back because nothing was changed.
    """
    saved = terminal_input.console_output_mode(system=system)
    try:
        yield colour_allowed(stream, environ=environ, system=system)
    finally:
        if saved is not None:
            terminal_input.set_console_output_mode(saved, system=system)


def symbol(meaning: str, stream: TextIO | None = None) -> str:
    """The symbol for `meaning`, or its stand-in where `stream` cannot encode it."""
    shown, stand_in = SYMBOLS[meaning]
    return shown if _encodes(shown, stream) else stand_in


def _encodes(text: str, stream: TextIO | None) -> bool:
    encoding = getattr(stream, "encoding", None) if stream is not None else None
    if not encoding:
        return True
    try:
        text.encode(encoding)
    except (UnicodeError, LookupError):
        return False
    return True


def _writable(text: str, stream: TextIO) -> str:
    """`text` as `stream` can take it: whole, or with what it cannot encode replaced."""
    encoding = getattr(stream, "encoding", None)
    if not encoding or _encodes(text, stream):
        return text
    try:
        return text.encode(encoding, "replace").decode(encoding)
    except (UnicodeError, LookupError):
        return text.encode("ascii", "replace").decode("ascii")


def _write(stream: TextIO | None, text: str) -> None:
    """Write and flush `text`, dropping a write that fails rather than raising."""
    if stream is None:
        return
    try:
        stream.write(_writable(text, stream))
        stream.flush()
    except Exception:  # noqa: BLE001 - the terminal is a report, never the run
        pass


def _colour_for(stream: TextIO) -> bool:
    """Whether this run colours `stream`, asked once per stream per run.

    Kept beside the stream itself rather than its id, so a stream made later
    in the same place in memory is asked afresh rather than given another's
    answer.
    """
    for known, answer in _RUN.colour:
        if known is stream:
            return answer
    answer = colour_allowed(stream)
    _RUN.colour.append((stream, answer))
    return answer


def _painted(text: str, colour: str, stream: TextIO) -> str:
    if colour and _colour_for(stream):
        return f"{colour}{text}{COLOUR_END}"
    return text


def _restore_console() -> None:
    saved, _RUN.saved_console_mode = _RUN.saved_console_mode, None
    if saved is not None:
        try:
            terminal_input.set_console_output_mode(saved)
        except Exception:  # noqa: BLE001 - putting a mode back may not fail anything
            pass


atexit.register(_restore_console)


# --------------------------------------------------------------------------
# Lines
# --------------------------------------------------------------------------


def fit(text: str, stream: TextIO | None = None, *, where: str = EVENTS_LOG) -> str:
    """`text` as one line no longer than `LINE_BOUND`.

    A line with more to say is cut, ending with the cut mark and where the
    rest is to be read.
    """
    text = " ".join(str(text).splitlines()).replace("\t", " ")
    if len(text) <= LINE_BOUND:
        return text
    tail = f"{symbol(CUT, stream)} (see {where})"
    return text[: max(0, LINE_BOUND - len(tail))].rstrip() + tail


def problem(text: str, *, file: TextIO | None = None) -> None:
    """Say a problem whole, in its own words, on the stream it goes to.

    Standard error unless `file` names another stream. It never opens with a
    milestone's symbol and is never indented as a step's detail: the words are
    the caller's, printed as they are. While a run is going, a terminal draws
    it in the problem colour once the run's header is printed; before that,
    and outside a run, it is printed exactly as a print would print it. Never
    raises.
    """
    stream = sys.stderr if file is None else file
    try:
        with _LOCK:
            _flush_header(sys.stdout)
            _clear_line()
            shown = (_painted(str(text), PROBLEM_COLOUR, stream)
                     if _RUN.begun is not None and _RUN.header_shown
                     else str(text))
            _write(stream, shown + "\n")
    except Exception:  # noqa: BLE001 - the terminal is a report, never the run
        pass


def _say(meaning: str, text: str, *, indent: bool = False) -> None:
    """A milestone line opening with `meaning`'s symbol, bounded to the line."""
    out = sys.stdout
    with _LOCK:
        _flush_header(out)
        _clear_line()
        lead = "  " if indent else ""
        mark = symbol(meaning, out)
        line = fit(f"{lead}{mark} {text}", out)
        painted = _painted(mark, _SYMBOL_COLOURS.get(meaning, ""), out)
        _write(out, lead + painted + line[len(lead) + len(mark):] + "\n")


def duration(seconds: float | None) -> str:
    """A step's time in the form every duration the harness prints takes."""
    if seconds is None:
        return "-"
    return usage_limit_question.how_long(seconds)


def money(amount: float | None) -> str:
    """A dollar figure in the one spelling the coordinator uses."""
    if amount is None:
        return "-"
    from story_coordinator import format_usd

    return format_usd(amount)


def pass_label(entry: dict) -> str:
    """Which pass an entry belongs to, from its fields: "retry 1 of 3", or ""."""
    kind = entry.get("pass_kind")
    number = entry.get("pass_number")
    if kind not in _PASS_WORDS or not isinstance(number, int):
        return ""
    allowance = entry.get("pass_allowance")
    of = f" of {allowance}" if isinstance(allowance, int) else ""
    return f"{_PASS_WORDS[kind]} {number}{of}"


def watch_command(story_id: str) -> str:
    """The l5-watch command that follows this story, composed as `resume_command`
    composes l5-run's."""
    return " ".join(["l5-watch", *brief_key.run_arguments(story_id)])


# --------------------------------------------------------------------------
# The run's record
# --------------------------------------------------------------------------


def begin_run(
    *,
    story_id: str,
    story: str,
    title: str,
    workflow: str,
    branch: str,
    folder: Path | str,
    run_dir: Path,
    publishes_suite_pass: bool = False,
    tells_board: bool = False,
) -> None:
    """Start the record of a run that is about to start, emptying the last one's.

    Called once it is known that the run starts, before its first event. It
    prints nothing: the header is printed once the run's start or resume is
    recorded — just before the first line that follows it, so it can carry
    the whole-story estimate recorded after the start — and a run refused
    before then prints no header and no summary.

    `publishes_suite_pass` and `tells_board` say whether the target
    configures the suite-pass job and whether the run would send the board a
    status. A suite pass is published only at a completion, so where the
    target configures the job, the summary of a run that did not complete
    says none was. The board is sent a status
    both as a fresh run starts and at a completion, and `board_told` records
    each; the summary says the board was not told only where it would be
    told and no status this invocation sent reached it.
    """
    global _RUN
    with _LOCK:
        stop_watching()
        _restore_console()
        _RUN = RunRecord(
            story_id=story_id,
            story=story,
            title=title,
            workflow=workflow,
            branch=branch,
            folder=str(folder),
            run_dir=Path(run_dir),
            begun=clock(),
            begun_cost=_cost_total(Path(run_dir)),
            publishes_suite_pass=publishes_suite_pass,
            tells_board=tells_board,
            saved_console_mode=terminal_input.console_output_mode(),
        )


def forget() -> None:
    """Empty the record, so nothing of an earlier run carries into this one.

    Called as a run is entered, before anything can refuse it: a run refused
    before `begin_run` then prints no header and no summary of a run before it.
    """
    global _RUN
    with _LOCK:
        stop_watching()
        _restore_console()
        _RUN = RunRecord()


def show(entry: dict) -> None:
    """Show one entry `append_event` wrote, as the classification says. Never raises."""
    try:
        with _LOCK:
            _show(entry)
    except Exception:  # noqa: BLE001 - the terminal is a report, never the run
        pass


def _show(entry: dict) -> None:
    kind = entry.get("event")
    role = SHOWN.get(kind)
    if role is None:
        _unclassified(entry)
    elif role == HEADER:
        _header_entry(kind, entry)
    elif role == START:
        _start(kind, entry)
    elif role == RESULT:
        _result(kind, entry)
    elif role == DECISION:
        _decision(kind, entry)
    elif role == BACK:
        _going_back(kind, entry)
    elif role == PAUSE:
        _paused(kind, entry)
    elif role == STOP:
        _stopped(kind, entry)
    elif role == END:
        _ended(entry)
    # Every brief this invocation filed: those an inspection made during the
    # run filed, which its own record counts, and those the completion filing
    # filed, which its record counts. An inspection made before a stage holds
    # what it found for that filing and files none, so no brief is counted
    # twice.
    if kind in _COUNTS_FILED and isinstance(entry.get("filed"), int):
        _RUN.filed += entry["filed"]


def _unclassified(entry: dict) -> None:
    _say(DETAIL, f"{entry.get('event')}: {entry.get('message', '')} "
                 f"(see {EVENTS_LOG})", indent=True)


# --------------------------------------------------------------------------
# The header
# --------------------------------------------------------------------------


def _header_entry(kind: str, entry: dict) -> None:
    if kind == "whole-story-estimated":
        _RUN.estimate = dict(entry)
        if _RUN.header_due is not None:
            _flush_header(sys.stdout)
        return
    if not _RUN.story_id:
        return
    if _RUN.header_shown:
        if kind == "resumed":
            _RUN.outcome = ""
            _say(STARTED, f"resumed at {entry.get('stage') or 'its recorded stage'}")
        return
    _RUN.header_due = {"resumed": kind == "resumed", "stage": entry.get("stage")}


def _flush_header(out: TextIO) -> None:
    """Print the header that is due, once, before anything else is written."""
    due = _RUN.header_due
    if due is None or _RUN.header_shown:
        return
    _RUN.header_due = None
    _RUN.header_shown = True
    rule = symbol(RULE, out) * LINE_BOUND
    lines = [rule, fit(f"{_RUN.story} {_RUN.title}".strip(), out),
             fit(f"workflow {_RUN.workflow}, branch {_RUN.branch}", out)]
    whole = [f"working folder {_RUN.folder}"]
    estimate = _estimate_words(_RUN.estimate)
    tail = []
    if estimate:
        tail.append(fit(estimate, out))
    if due.get("resumed"):
        tail.append(fit(f"resuming at {due.get('stage') or 'its recorded stage'}", out))
    _write(out, "\n".join(lines) + "\n")
    for line in whole:
        _write(out, line + "\n")
    for line in tail:
        _write(out, line + "\n")
    _write(out, rule + "\n")
    _write(out, f"follow it: {watch_command(_RUN.story_id)}\n")
    if _RUN.run_dir is not None:
        _write(out, f"every event: {_RUN.run_dir / EVENTS_LOG}\n")


def _estimate_words(entry: dict | None) -> str:
    if not entry:
        return ""
    straight = entry.get("estimate_seconds")
    sent_back = entry.get("sent_back_seconds")
    share = entry.get("sent_back_share")
    if not isinstance(straight, (int, float)):
        return ""
    words = f"estimated {duration(straight)}"
    if isinstance(sent_back, (int, float)):
        words += f", or {duration(sent_back)} if sent back"
        if isinstance(share, (int, float)):
            from story_coordinator import sent_back_percentage

            words += f" (about {sent_back_percentage(share)}% are)"
    return words


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def _start(kind: str, entry: dict) -> None:
    if kind == "suite-rerun-started" and not entry.get("fresh_clone"):
        return
    if kind == "inspection-started" and _RUN.step is not None \
            and _RUN.step.name == INSPECTION_STEP:
        # A second invocation of one inspection is the same step.
        return
    name = (SUITE_STEP if kind == "suite-rerun-started"
            else INSPECTION_STEP if kind == "inspection-started"
            else entry.get("stage") or "stage")
    if _RUN.step is not None:
        # A step whose result this process never saw: said, and its row kept.
        _close(_RUN.step, None, DETAIL, "ended with no result recorded")
    label = pass_label(entry)
    _RUN.step = Step(
        name=name,
        started=clock(),
        pass_label=label,
        cost_mark=_cost_count(_RUN.run_dir),
    )
    parts = [f"{name} started {time.strftime('%H:%M')}"]
    estimate = entry.get("estimate_seconds")
    if isinstance(estimate, (int, float)):
        parts.append(f"about {duration(estimate)}")
    if label:
        parts.append(label)
    _say(STARTED, ", ".join(parts))
    # Only a run that began is watched: an entry written outside one — by a
    # caller with no run going — starts nothing that could speak later.
    if _RUN.begun is not None:
        _watch()


def _result(kind: str, entry: dict) -> None:
    seconds = entry.get("duration_seconds")
    if kind == "clean-clone-passed":
        if seconds is None and (_RUN.step is None or _RUN.step.name != SUITE_STEP):
            _finish_step(SUITE_STEP, SKIPPED, "reused an earlier passing run",
                         seconds=None)
            return
        _finish_step(SUITE_STEP, PASSED, "", seconds=seconds)
    elif kind == "clean-clone-failed":
        _finish_step(SUITE_STEP, FAILED, "", seconds=seconds)
    elif kind == "inspection-completed":
        if entry.get("inspection_made") is False:
            _finish_step(INSPECTION_STEP, SKIPPED, "was not made", seconds=seconds)
        else:
            found = entry.get("findings")
            said = (f"found {found} problem(s)" if isinstance(found, int)
                    else "")
            _finish_step(INSPECTION_STEP, PASSED, said, seconds=seconds)
    elif kind == "verification-failed":
        from story_coordinator import VERIFYING_STAGE

        _finish_step(entry.get("stage") or VERIFYING_STAGE, FAILED, "",
                     seconds=seconds)
        if entry.get("retry_decision") == "retry":
            _going_back(kind, entry)
    else:
        _finish_step(entry.get("stage") or "stage", PASSED, "", seconds=seconds)


def _finish_step(name: str, meaning: str, said: str, *,
                 seconds: float | None) -> None:
    step = _RUN.step
    if step is not None and step.name == name:
        _close(step, seconds, meaning, said)
        return
    # A result with no start this invocation saw — a step a resume came back
    # into, or a reused run that announced none — is still a row.
    _RUN.rows.append(Row(name, "", seconds, None, False, meaning, said))
    _say(meaning, _result_words(name, meaning, said, seconds, None, False))


def _close(step: Step, seconds: float | None, meaning: str, said: str = "") -> None:
    """End the open step: stop its watch, add its row and say its result."""
    _unwatch()
    if seconds is None:
        seconds = round(clock() - step.started, 3)
    cost, unreadable = _cost_since(_RUN.run_dir, step.cost_mark)
    _RUN.rows.append(Row(step.name, step.pass_label, seconds, cost, unreadable,
                         meaning, said))
    _RUN.step = None
    _say(meaning, _result_words(step.name, meaning, said, seconds, cost,
                                unreadable))


def _result_words(name: str, meaning: str, said: str, seconds, cost,
                  unreadable: bool) -> str:
    parts = [f"{name} {said or meaning}"
             + (f" in {duration(seconds)}" if seconds is not None else "")]
    if unreadable:
        parts.append("cost unreadable")
    elif cost is not None:
        parts.append(money(cost))
    return ", ".join(parts)


def _decision(kind: str, entry: dict) -> None:
    words = {
        "revert-check-permitted": "revert check: the edits were needed and stay",
        "revert-check-reverted": "revert check: the edits were not needed and were reverted",
        "revert-check-routed": "revert check: the edits were another stage's work and were reverted",
    }.get(kind)
    if kind == "suite-census-completed":
        regression = entry.get("regression")
        words = ("census: a regression" if regression
                 else "census: no regression" if regression is False
                 else "census: completed")
    elif kind == "correction-pass-recorded":
        words = (f"correction allowance spent: {entry.get('abandoned', 0)} "
                 f"finding(s) left uncorrected")
    elif kind == "repair-pass-recorded":
        words = (f"repair allowance spent: {entry.get('abandoned', 0)} "
                 f"finding(s) left unrepaired")
    elif kind == "outbox-sweep-started":
        queued = entry.get("queued")
        words = (f"filing {queued} queued brief(s)" if isinstance(queued, int)
                 else "filing queued briefs")
    _say(DETAIL, words or str(kind), indent=True)


# --------------------------------------------------------------------------
# Going back, pausing, stopping, ending
# --------------------------------------------------------------------------


def _going_back(kind: str, entry: dict) -> None:
    destination = entry.get("retry_stage") or entry.get("stage") or ""
    label = pass_label(entry)
    if kind == "self-routed":
        if _RUN.step is not None:
            _close(_RUN.step, None, SENT_BACK)
        _say(GOING_BACK, ", ".join(
            part for part in (f"{destination} runs again in place", label)
            if part))
        return
    if kind == "returned-to-verification":
        _say(GOING_BACK, f"a roll-back moved the branch; back to {destination} "
                         f"for a fresh run")
        return
    to_fix = entry.get("to_fix")
    what = ("blocking issue(s)" if kind == "verification-failed"
            else "finding(s)")
    parts = [label or "going back"]
    if isinstance(to_fix, int):
        parts.append(f"{to_fix} {what} to fix")
    if destination:
        parts.append(f"back to {destination}")
    _say(GOING_BACK, ", ".join(parts))


def _paused(kind: str, entry: dict) -> None:
    _RUN.outcome = LOGIN_PAUSE if kind == "login-paused" else CAPACITY_PAUSE
    _RUN.stopped_at = entry.get("stage") or _RUN.stopped_at
    if _RUN.step is not None:
        _close(_RUN.step, None, PAUSED)
    problem(str(entry.get("message", "")), file=sys.stdout)


def _stopped(kind: str, entry: dict) -> None:
    if kind == "budget-stopped":
        _RUN.outcome = COST_STOP
    elif entry.get("failed_write"):
        _RUN.outcome = WRITE_STOP
    elif _RUN.outcome not in (COST_STOP, WRITE_STOP):
        _RUN.outcome = ESCALATED
    _RUN.stopped_at = entry.get("stage") or _RUN.stopped_at
    if _RUN.step is not None:
        _close(_RUN.step, None, FAILED)
    problem(str(entry.get("message", "")), file=sys.stdout)


def _ended(entry: dict) -> None:
    _RUN.outcome = COMPLETED
    if _RUN.step is not None:
        _close(_RUN.step, None, PASSED)
    _say(PASSED, f"{_RUN.story or 'the story'} completed; finishing up")


# --------------------------------------------------------------------------
# What the summary is told after the run's last event
# --------------------------------------------------------------------------


def stopped_writing() -> None:
    """Record that the run is stopping on an operating-system error.

    Told by the coordinator as the stop begins, because a disk too full to
    write may leave the escalated entry, which says so in a field, unwritten.
    """
    with _LOCK:
        _RUN.outcome = WRITE_STOP


def pushed(*, landed: bool, remote: str = "", tip: str = "") -> None:
    """Record what became of the push, for the summary's clause."""
    with _LOCK:
        _RUN.pushed = landed
        _RUN.remote = remote
        _RUN.pushed_tip = tip


def suite_pass_published(published: bool) -> None:
    """Record whether the suite pass was published, for the summary's clause."""
    with _LOCK:
        _RUN.suite_pass = published


def board_told(sent: bool, *, status: str) -> None:
    """Record what became of a status this invocation sent the board.

    `status` is the coordinator's own token for the moment — the in-progress
    status a fresh run sends as it starts, or the ready-to-merge status a
    completion sends or withholds — handed in, so this module spells none.
    `sent` is false for a status withheld or not sent. A status that reached
    the board is kept as the last one it holds, and drops a status before it
    that did not, which the board has moved past; one that did not reach it is
    kept beside the last that did, so the summary can say both.
    """
    with _LOCK:
        if sent:
            _RUN.board_reached = status
            _RUN.board_missed = ""
        else:
            _RUN.board_missed = status


# --------------------------------------------------------------------------
# Cost
# --------------------------------------------------------------------------


def _cost_record(run_dir: Path | None) -> dict | None:
    if run_dir is None:
        return None
    try:
        from story_coordinator import load_cost_record

        record = load_cost_record(run_dir)
        if not isinstance(record, dict) or not isinstance(
                record.get("invocations"), list):
            return None
        return record
    except Exception:  # noqa: BLE001 - an unreadable record is said, never raised
        return None


def _cost_count(run_dir: Path | None) -> int | None:
    record = _cost_record(run_dir)
    return None if record is None else len(record["invocations"])


def _cost_total(run_dir: Path | None) -> float | None:
    record = _cost_record(run_dir)
    if record is None:
        return None
    try:
        return float(record.get("total_usd", 0.0))
    except (TypeError, ValueError):
        return None


def _cost_since(run_dir: Path | None, mark: int | None) -> tuple[float | None, bool]:
    """What the invocations recorded since `mark` cost, and whether that was unreadable."""
    if run_dir is None:
        return None, False
    record = _cost_record(run_dir)
    if record is None or mark is None:
        return None, True
    spent = record["invocations"][mark:]
    if not spent:
        return None, False
    try:
        return sum(float(one.get("cost_usd", 0.0)) for one in spent), False
    except (AttributeError, TypeError, ValueError):
        return None, True


# --------------------------------------------------------------------------
# Still running
# --------------------------------------------------------------------------


class _Guarded:
    """A standard stream that clears the still-running line before any write.

    Installed on `sys.stdout` and `sys.stderr` while that line can be drawn,
    so a milestone, a problem or a traceback written by anything never lands
    on it.
    """

    def __init__(self, inner: TextIO):
        self.inner = inner

    def write(self, text):
        with _LOCK:
            _clear_line()
            written = self.inner.write(text)
            if text:
                _WATCH.line_open = not str(text).endswith("\n")
            return written

    def __getattr__(self, name):
        return getattr(self.inner, name)


@dataclass
class _Watch:
    thread: threading.Thread | None = None
    stop: threading.Event = field(default_factory=threading.Event)
    in_place: bool = False
    drawn_on: TextIO | None = None
    drawn: str = ""
    line_open: bool = False


_WATCH = _Watch()


def _watch() -> None:
    """Start watching the step just opened."""
    try:
        _WATCH.in_place = plan_run_offer.can_prompt(sys.stdout)
    except Exception:  # noqa: BLE001 - a stream that cannot say is not a terminal
        _WATCH.in_place = False
    _WATCH.line_open = False
    if _WATCH.thread is None or not _WATCH.thread.is_alive():
        _WATCH.stop = threading.Event()
        _WATCH.thread = threading.Thread(
            target=_ticking, args=(_WATCH.stop,), daemon=True,
            name="l5-run-still-running")
        _WATCH.thread.start()


def _ticking(stop: threading.Event) -> None:
    while not stop.wait(TICK_SECONDS):
        tick()


def tick(now: float | None = None) -> None:
    """Look at the clock once: say a long step is still running where it is due.

    The watch calls this every `TICK_SECONDS`; a test may call it with a time
    of its own. Never raises.
    """
    try:
        with _LOCK:
            step = _RUN.step
            if step is None or _RUN.begun is None:
                return
            elapsed = (clock() if now is None else now) - step.started
            if _WATCH.in_place:
                if elapsed < STILL_RUNNING_AFTER_SECONDS or _WATCH.line_open:
                    return
                _draw(step, elapsed)
                return
            due = STILL_RUNNING_PIPE_INTERVAL_SECONDS * (step.reported + 1)
            if elapsed >= due:
                step.reported += 1
                _say(STILL, _still_words(step, elapsed))
    except Exception:  # noqa: BLE001 - the terminal is a report, never the run
        pass


def _still_words(step: Step, elapsed: float) -> str:
    return f"{step.name} still running, {duration(elapsed)} so far"


def _draw(step: Step, elapsed: float) -> None:
    """Draw the still-running line in place, guarding both streams while it is."""
    if not isinstance(sys.stdout, _Guarded):
        sys.stdout = _Guarded(sys.stdout)
    if not isinstance(sys.stderr, _Guarded):
        sys.stderr = _Guarded(sys.stderr)
    out = sys.stdout.inner
    mark = symbol(STILL, out)
    text = fit(f"{mark} {_still_words(step, elapsed)}", out)
    if text == _WATCH.drawn and _WATCH.drawn_on is out:
        return
    _clear_line()
    _write(out, "\r" + text)
    _WATCH.drawn_on, _WATCH.drawn = out, text


def _clear_line() -> None:
    """Take the still-running line off the terminal, where one is drawn."""
    if _WATCH.drawn_on is None:
        return
    out, width = _WATCH.drawn_on, len(_WATCH.drawn)
    _WATCH.drawn_on, _WATCH.drawn = None, ""
    _write(out, "\r" + " " * width + "\r")


def _unwatch() -> None:
    """Stop watching the step: clear its line and give the streams back."""
    with _LOCK:
        _clear_line()
        for name in ("stdout", "stderr"):
            current = getattr(sys, name)
            if isinstance(current, _Guarded):
                setattr(sys, name, current.inner)


def stop_watching() -> None:
    """Stop the watch however a run ends: no line is left drawn and none is drawn after."""
    with _LOCK:
        _unwatch()
        if _WATCH.thread is not None:
            _WATCH.stop.set()
            _WATCH.thread = None


# --------------------------------------------------------------------------
# The summary
# --------------------------------------------------------------------------


def finish(status: int | None, *, interrupted: bool = False) -> None:
    """Print the summary of the run this process started, as the last thing it says.

    Prints nothing for a run that printed no header, which is a run refused
    before it started. Never raises.
    """
    try:
        with _LOCK:
            stop_watching()
            if _RUN.header_due is not None:
                _flush_header(sys.stdout)
            if not _RUN.header_shown:
                return
            if interrupted:
                _RUN.outcome = INTERRUPT
            if _RUN.step is not None:
                _RUN.stopped_at = _RUN.stopped_at or _RUN.step.name
                if interrupted:
                    _close(_RUN.step, None, INTERRUPTED)
                elif _RUN.outcome in (ESCALATED, COST_STOP, WRITE_STOP):
                    _close(_RUN.step, None, FAILED)
                else:
                    _close(_RUN.step, None, DETAIL,
                           "ended with no result recorded")
            for line in summary_lines(sys.stdout):
                _write(sys.stdout, line + "\n")
    except Exception:  # noqa: BLE001 - the terminal is a report, never the run
        pass
    finally:
        _restore_console()
        _RUN.begun = None


def summary_lines(out: TextIO) -> list[str]:
    """The summary's lines: the table of steps, then what became of the run."""
    rule = symbol(RULE, out) * LINE_BOUND
    elapsed = (clock() - _RUN.begun) if _RUN.begun is not None else None
    outcome = _RUN.outcome or "ended"
    lines = [rule, fit(f"{_RUN.story} {outcome} in {duration(elapsed)}", out)]
    lines.extend(_table(out))
    lines.extend(_clauses(out))
    lines.extend(_next(out))
    lines.append(rule)
    return lines


def _table(out: TextIO) -> list[str]:
    header = ("step", "pass", "time", "cost", "result")
    rows = [header]
    total_seconds = 0.0
    total_cost = 0.0
    any_cost = False
    for row in _RUN.rows:
        if row.seconds is not None:
            total_seconds += row.seconds
        if row.cost is not None:
            total_cost += row.cost
            any_cost = True
        cost = "unreadable" if row.cost_unreadable else money(row.cost)
        result = f"{symbol(row.result, out)} {row.said or row.result}"
        rows.append((row.name, row.pass_label or "-", duration(row.seconds),
                     cost, result))
    rows.append(("total", "", duration(total_seconds),
                 money(total_cost) if any_cost else "-", ""))
    widths = [max(len(str(row[column])) for row in rows)
              for column in range(len(header) - 1)]
    return [fit(("  ".join(str(cell).ljust(width)
                           for cell, width in zip(row, widths))
                 + "  " + row[-1]).rstrip(), out)
            for row in rows]


def _clauses(out: TextIO) -> list[str]:
    lines = []
    branch = _RUN.branch or "the story branch"
    if _RUN.pushed:
        tip = f" at {_RUN.pushed_tip}" if _RUN.pushed_tip else ""
        lines.append(fit(f"branch {branch}: pushed to {_RUN.remote}{tip}", out))
    elif _RUN.pushed is False:
        lines.append(fit(f"branch {branch}: not pushed; the reason is above",
                         out))
    else:
        lines.append(fit(f"branch {branch}: not pushed", out))
    told = []
    suite_pass = _RUN.suite_pass
    if (suite_pass is None and _RUN.outcome != COMPLETED
            and _RUN.publishes_suite_pass):
        # A suite pass is published only once a run completes, so a run that
        # ended any other way published none; where the target configures the
        # job, the summary says so rather than leaving it unsaid.
        suite_pass = False
    if suite_pass is not None:
        told.append("suite pass published" if suite_pass
                    else "suite pass not published")
    board = _board_clause()
    if board:
        told.append(board)
    told.append(f"{_RUN.filed} brief(s) filed")
    lines.extend(_packed(told, out))
    now = _cost_total(_RUN.run_dir)
    if now is not None and _RUN.begun_cost:
        lines.append(fit(f"the whole run has cost {money(now)}, earlier "
                         f"invocations included", out))
    return lines


def _board_clause() -> str:
    """What the summary says of the board, from the statuses `board_told` kept.

    The board is sent a status as a fresh run starts and again at a
    completion, so a run that did not complete may still have told it. The
    clause names the last status this invocation sent that reached the board,
    and a status sent after it that did not; says the board was not told
    where no status reached it and one was sent or would be — a resumed run,
    or a start whose status was not sent; and is empty where the run would
    tell the board nothing and recorded nothing.
    """
    reached, missed = _RUN.board_reached, _RUN.board_missed
    if reached and missed:
        return f"board told {reached} but not {missed}"
    if reached:
        return f"board told {reached}"
    if missed or _RUN.tells_board:
        return "board not told"
    return ""


def _packed(clauses: list[str], out: TextIO) -> list[str]:
    """`clauses` joined by commas on as few lines as keep each within
    `LINE_BOUND`, so a long clause moves to a line of its own rather than
    cutting the ones after it."""
    lines: list[str] = []
    for clause in clauses:
        if lines and len(f"{lines[-1]}, {clause}") <= LINE_BOUND:
            lines[-1] = f"{lines[-1]}, {clause}"
        else:
            lines.append(clause)
    return [fit(line, out) for line in lines]


def _next(out: TextIO) -> list[str]:
    from story_coordinator import login_continuation, resume_command

    outcome = _RUN.outcome
    if outcome == COMPLETED:
        return [fit("next: review the branch and merge it when you accept "
                    "the story", out)]
    command = resume_command(_RUN.story_id)
    stage = f" at {_RUN.stopped_at}" if _RUN.stopped_at else ""
    summary = (_RUN.run_dir / ESCALATION_SUMMARY) if _RUN.run_dir else None
    if outcome == LOGIN_PAUSE:
        return [fit(f"why: it paused{stage}, because its agent could not log in",
                    out),
                f"next: {login_continuation(_RUN.story_id)}"]
    if outcome == CAPACITY_PAUSE:
        return [fit(f"why: it paused{stage} for capacity", out),
                f"next: once capacity is back, run {command}"]
    if outcome == INTERRUPT:
        return [fit(f"why: it was interrupted{stage}", out),
                f"next: run {command} to continue it"]
    if not outcome:
        return [fit(f"why: it ended without recording how; see {EVENTS_LOG}",
                    out),
                f"next: run {command} to continue it"]
    why = {
        COST_STOP: f"it stopped{stage} on a cost ceiling; the reason is above",
        WRITE_STOP: (f"it stopped{stage} on an error from the operating system, "
                     f"most often a file it could not write; the reason is above"),
    }.get(outcome, f"it escalated{stage}; the reason is above")
    lines = [fit(f"why: {why}", out)]
    if summary is not None:
        lines.append(f"read: {summary}")
    lines.append(f"next: run {command} to continue it")
    return lines
