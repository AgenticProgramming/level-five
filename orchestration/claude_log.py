"""Turning the log Claude Code writes into lines a person reads.

An agent's turn is logged as Claude Code streams it: one JSON record to a
line, most of them of no use to somebody watching — a tool's whole output, a
count of thinking tokens, the same fact again for a program to key on. This
module is the only one that knows how to read those records for a person.
(`agent_runner`, which starts Claude Code and reads the same stream as it
comes, knows the few it routes on, and the names it shares with this module
are taken from there.) `l5-watch`, which prints what comes out of it, is handed
a `Renderer` and knows nothing of the format, so a log in another format is
followed by handing it another one.

What each kind of record becomes:

  * an agent's words are given whole, a line for each line of them. Its
    thinking is not among its words and is not given;
  * a tool it uses is one line naming the tool and what it was used on: the
    description the agent gave, else the command, the file, the pattern, the
    address. Where the tool is given something this module does not know, the
    line names the tool alone, because what it was given may be a file's
    contents;
  * a use that failed, or was refused, is one line saying why. A refusal is
    recorded twice, as itself and as the use's failure, and a command that
    fails may be too, and each is said once. A command left in the
    background says how it ended where it failed or was stopped. A use that
    succeeded says nothing more, so no tool's output and no file's contents
    are given;
  * the end of a turn is one line with how long it took and what it cost, and
    why where it ended in an error, in Claude Code's own words where it gives
    any;
  * a usage limit reached, and a request being sent again, are each one line;
  * a sub-agent's lines say they are a sub-agent's;
  * every other record is known not to matter or is of a kind never seen, and
    says nothing.

A line that is not one of these records, such as something a program wrote to
the same stream, is given as it stands. One that is meant as a record and
cannot be read as one — cut short when a process was killed, say — is said to
be that, and never given raw. No line raises.

`Renderer.timed_lines`, the reading `l5-watch` asks for, gives a line's lines
together with the moment its record says it was written: the `timestamp`
Claude Code writes on an agent's words and uses and on how each use ended,
read by `agent_runner.record_time`, which also reads the time of a refused
message. A record carrying no time that can be read has no moment, which is
so of Claude Code's records of every other kind, and neither has a line that
is not a record or cannot be read as one. `Renderer.lines` is the same reading
with the moment left off.
"""
from __future__ import annotations

import json
import time
from pathlib import PurePath

import agent_runner
import story_coordinator

#: What a line meant as a record is said to be where it cannot be read as one.
UNREADABLE = "(a record of the agent's that could not be read)"

#: What a sub-agent's lines open with.
SUB_AGENT = "sub-agent: "

#: The most said of what a tool was used on, and of why a use failed.
SUBJECT_CHARS = 200
WHY_CHARS = 300

#: What a cut text ends in.
CUT = "…"

#: What a tool may be given that says what it was used on, first found first.
#: The ones in `PATHS` are files, shown beneath the tree where they are in it.
SUBJECTS = ("description", "command", "file_path", "notebook_path", "pattern",
            "path", "query", "url", "skill", "subject", "task_id")
PATHS = ("file_path", "notebook_path", "path")

#: What opens a failed command's output: its exit status, on a line alone.
EXIT_STATUS = "Exit code "

#: What opens a line Claude Code puts among a failed turn's errors for its own
#: developers.
DIAGNOSTIC = "[ede_diagnostic]"


class Renderer:
    """One log's records as lines, in the order they were written.

    Handed each line of the log in turn, because a failure names its tool only
    by an id the use before it gave. `root` is the tree the agent works in,
    which the files it names are shown beneath.
    """

    def __init__(self, root: PurePath | str = ""):
        self._roots = [str(root)] if str(root) else []
        #: The name of each tool whose use has not ended, by the use's id.
        self._using: dict[str, str] = {}
        #: The uses already said to have failed whose own end is still to come.
        self._said: set[str] = set()

    def lines(self, written: str) -> list[str]:
        """What one line of the log says to a person: no line, one or several.
        It is `timed_lines` without the moment."""
        return self.timed_lines(written)[0]

    def timed_lines(self, written: str) -> tuple[list[str], float | None]:
        """What one line of the log says to a person, as `lines` gives it, and
        the moment the record says it was written, or None.

        The moment is the record's own `timestamp`, read by
        `agent_runner.record_time`. A line that is not a record, one that
        cannot be read as one, and a record carrying no time that can be read
        have none. `lines` is this reading with the moment left off, so either
        reading of a line reads its record once and counts a tool's use once.
        """
        if not written.strip():
            return [], None
        if not written.lstrip().startswith("{"):
            return [written], None
        try:
            record = json.loads(written)
            kind = record["type"]
            say = _SAID.get(kind) if isinstance(kind, str) else None
            said = say(self, record) if say else []
            by_a_sub_agent = record.get("parent_tool_use_id") or record.get("agent_id")
        except Exception:  # noqa: BLE001 - no record stops what is reading the log
            return [UNREADABLE], None
        if by_a_sub_agent:
            said = [f"{SUB_AGENT}{line}" for line in said]
        return said, agent_runner.record_time(record)

    # -- what the agent said and did ---------------------------------------

    def _assistant(self, record: dict) -> list[str]:
        said: list[str] = []
        for block in _blocks(record):
            if block.get("type") == "text":
                said += _whole(block.get("text"))
            elif block.get("type") == "tool_use":
                said.append(self._used(block))
        return said

    def _used(self, block: dict) -> str:
        name = _one_line(block.get("name")) or "a tool"
        use = block.get("id")
        if isinstance(use, str):
            self._using[use] = name
        given = block.get("input")
        for field in SUBJECTS if isinstance(given, dict) else ():
            subject = _first_line(given.get(field))
            if not subject:
                continue
            if field in PATHS:
                return f"{name} {_cut(self._beneath(subject), SUBJECT_CHARS)}"
            return f"{name}: {_cut(subject, SUBJECT_CHARS)}"
        return name

    def _beneath(self, path: str) -> str:
        """`path` as it stands beneath the tree the agent works in, or whole."""
        for root in self._roots:
            try:
                return PurePath(path).relative_to(root).as_posix()
            except ValueError:
                continue
        return path

    # -- how a use ended -----------------------------------------------------

    def _user(self, record: dict) -> list[str]:
        said: list[str] = []
        for block in _blocks(record):
            if block.get("type") != "tool_result":
                continue
            use = block.get("tool_use_id")
            name = self._using.pop(use, "a tool") if isinstance(use, str) else "a tool"
            told = use in self._said if isinstance(use, str) else False
            if told:
                self._said.discard(use)
            elif block.get("is_error"):
                said.append(f"{name} failed{_because(_why(block.get('content')))}")
        return said

    def _refused(self, record: dict) -> list[str]:
        why = record.get("decision_reason") or record.get("message")
        return self._failed(
            record, "refused", _first_line(why),
            _one_line(record.get("tool_name")) or "a tool")

    def _ended(self, record: dict) -> list[str]:
        """A command that ended by itself. One still being waited for has an
        end of its own coming, which says it; one left in the background does
        not.

        The record's summary is the command, over as many lines as it has, and
        then how it ended, or it is the command alone and the status is all
        that says how. So the status is given, and a summary too long to be
        given whole is cut in its middle rather than at its end.
        """
        use = record.get("tool_use_id")
        status = record.get("status")
        if status in (None, "completed") or use in self._using:
            return []
        how = _one_line(status)
        return self._failed(
            record, "failed" if how in ("", "failed") else f"was {how}",
            _cut_within(_one_line(record.get("summary")), WHY_CHARS),
            "a command in the background")

    def _failed(self, record: dict, how: str, why: str, name: str) -> list[str]:
        use = record.get("tool_use_id")
        if isinstance(use, str):
            self._said.add(use)
        return [f"{name} {how}{_because(why)}"]

    # -- the turn and the service --------------------------------------------

    def _system(self, record: dict) -> list[str]:
        subtype = record.get("subtype")
        if subtype == "init":
            tree = record.get("cwd")
            if isinstance(tree, str) and tree and tree not in self._roots:
                self._roots.append(tree)
        elif subtype == "permission_denied":
            return self._refused(record)
        elif subtype == "task_notification":
            return self._ended(record)
        elif subtype == "api_retry":
            tries = [_whole_number(record.get(one)) for one in ("attempt", "max_retries")]
            of = f" ({tries[0]} of {tries[1]})" if None not in tries else ""
            return [f"the request is being sent again{of}"
                    f"{_because(_first_line(record.get('error')))}"]
        return []

    def _limit(self, record: dict) -> list[str]:
        """The limit that refused a request. The same record says the rest of
        the time that requests are allowed, which is no news."""
        told = record.get(agent_runner.RATE_LIMIT_INFO)
        if not isinstance(told, dict) or told.get("status") != agent_runner.REJECTED:
            return []
        which = _one_line(told.get("rateLimitType")).replace("_", " ")
        resets = _whole_number(told.get(agent_runner.RESETS_AT))
        until = (time.strftime(", until %Y-%m-%d %H:%M", time.localtime(resets))
                 if resets is not None else "")
        return [f"usage limit reached{f' ({which})' if which else ''}{until}"]

    def _result(self, record: dict) -> list[str]:
        took = _whole_number(record.get("duration_ms"))
        cost = record.get("total_cost_usd")
        said = "the turn ended"
        failed = bool(record.get("is_error"))
        if failed:
            said += " in an error"
        if took is not None:
            said += f" after {_spell(took / 1000)}"
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            said += f", costing ${cost:.2f}"
        return [said + (_because(_why_it_ended(record)) if failed else "")]


#: What says each kind of record. A kind that is not here says nothing.
_SAID = {
    "assistant": Renderer._assistant,
    "user": Renderer._user,
    "system": Renderer._system,
    agent_runner.RATE_LIMIT_EVENT: Renderer._limit,
    "result": Renderer._result,
}


def _blocks(record: dict) -> list[dict]:
    """The blocks a message holds, its words alone being one block of them."""
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [one for one in content if isinstance(one, dict)] if isinstance(
        content, list) else []


def _whole(text: object) -> list[str]:
    """A text's lines, the blank ones between them left out."""
    if not isinstance(text, str):
        return []
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def _one_line(text: object) -> str:
    return " ".join(text.split()) if isinstance(text, str) else ""


def _first_line(text: object) -> str:
    """The first line of a text that says anything, its spacing evened out."""
    whole = _whole(text)
    return _one_line(whole[0]) if whole else ""


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most - len(CUT)].rstrip() + CUT


def _cut_within(text: str, most: int) -> str:
    """`text` with what does not fit taken out of its middle, so that what it
    opens with and what it ends with are both given."""
    if len(text) <= most:
        return text
    kept = most - len(CUT)
    return text[:kept // 2].rstrip() + CUT + text[kept // 2 - kept:].lstrip()


def _because(why: str) -> str:
    return f": {_cut(why, WHY_CHARS)}" if why else ""


def _why(content: object) -> str:
    """Why a use failed, from what it answered, in one line.

    A command's answer is its exit status and then what it printed, where the
    last line is the one that says what went wrong: a traceback, a usage
    message and a test run all end in theirs. Any other answer says it first.
    """
    if isinstance(content, list):
        content = "\n".join(
            block["text"] for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str))
    whole = _whole(content)
    if not whole:
        return ""
    first = whole[0].replace("<tool_use_error>", "").replace("</tool_use_error>", "")
    if first.startswith(EXIT_STATUS) and len(whole) > 1:
        return f"{_one_line(first).lower()}: {_one_line(whole[-1])}"
    return _one_line(first)


def _why_it_ended(record: dict) -> str:
    """Why a turn that ended in an error did, in one line: what the record
    gives as its result, else the first of its errors that says something to a
    person, else the name Claude Code has for that kind of ending."""
    errors = record.get("errors")
    told = [_first_line(one) for one in errors] if isinstance(errors, list) else []
    return (_first_line(record.get("result"))
            or next((why for why in told
                     if why and not why.startswith(DIAGNOSTIC)), "")
            or _one_line(record.get("subtype")))


def _whole_number(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _spell(seconds: float) -> str:
    """How long a turn took, in words: in seconds until it is a minute and in
    minutes from then on, as the harness gives its other lengths of time, and
    in hours and minutes once it is an hour."""
    minutes = round(seconds / 60)
    if minutes < 60:
        return story_coordinator._figure(seconds)
    return f"{minutes // 60}h {minutes % 60:02d}m"
