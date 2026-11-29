"""The one route by which a test says the machine, not the code, is what it
could not get past -- and the ceiling that keeps such a report expensive.

A test in this suite may bound how slow an *operation* is allowed to be. A
command asked to sleep far past a configured timeout must be killed at that
timeout; a loaded machine only makes that more true, so the assertion is about
the harness. A test may not bound how slow the *machine* is allowed to be. An
assertion that a real operation finished inside a wall-clock window is a claim
about the hardware at that moment, and the hardware owes it nothing. Under
`-n auto` across a suite whose workers each spawn processes of their own, that
second kind of claim is the one that ends runs, and widening its constant is
the same defect with a better number.

Several of those claims are not the question their test exists to ask. They are
preconditions: a child has to have been spawned before anything can be asked
about whether a kill reached its group, a session has to have written its
artifact before anything can be asked about when its approval was read. A
precondition the machine did not let the run reach is not a defect in the code
under test, and reporting it as a failure says something false -- it says the
harness is broken when what happened is that the run could not be conducted at
all.

`inconclusive` is how a test says that instead, and it is meant to be the only
way. A test that can skip is a test that can go quietly missing, so the skip is
made expensive to hide:

  * every such skip carries `INCONCLUSIVE_PREFIX`, so a reader can tell one
    from a declared `skip` or `skipif` marker without guessing at wording;
  * `pytest_sessionfinish` below decides the count once, on the controller,
    over every worker's reports, and a run that reported more than
    `MAX_INCONCLUSIVE` of them exits non-zero naming each one -- a suite that
    proved nothing because the machine was too loaded is a failure rather than
    a pass;
  * a suite run in shares, each share a pytest run of its own -- as CI runs it
    on Windows -- is held to the same ceiling over every share, rather than to
    it per share, which would be a looser ceiling than the one declared. Each
    share is given `RECORD_OPTION` and writes, when its run ends, a record of
    the inconclusive results its own ceiling counted. This module run as a
    program, `python tests/machine_load.py RECORD...`, judges the records
    together by the rule a single run applies, which `over_the_ceiling`
    decides for both: it keeps each share's newest record, requires one from
    every share, and fails past the ceiling in total, naming each result and
    its reason, or naming the share whose record is missing, unreadable or
    given twice for one attempt; and
  * `tests/test_no_test_bounds_the_machine.py` holds the standing rule that no
    module under `tests/` skips a test, or marks it as expected to fail, for a
    machine-load reason by any other route, however that route is spelled; and
    the enumeration of which modules read a clock, sleep, or put a time limit
    on a wait for a child process at all.

A call here means the test never got as far as its own assertions. It is not
the skipping-to-pass the testing standard forbids, which is a test that reached
its question and declined to answer it.

This module imports nothing beyond the standard library and pytest, because
several suites this repository's validation builds copy it beside a copy of
`tests/conftest.py` and run it with nothing else of this repository's beside
it.
"""
import json
import os
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import NoReturn

import pytest

#: What every inconclusive result carries, and nothing else in this suite does.
#: The count below is decided on this rather than on wording, so a reason
#: rephrased by a later author still spends the ceiling.
INCONCLUSIVE_PREFIX = "machine-load precondition not met: "

#: How many inconclusive results a run may report and still be a run that
#: proved something. The ceiling is chosen against the sites a *merely busy*
#: machine can make report: those asking a real process to have got somewhere
#: before a bound expires -- the transport's spawned child under
#: SPAWN_BOUND_SECONDS, and the landing halves of the two configured bounds,
#: SYNC_TIMEOUT and FILED_QUERY_TIMEOUT. Callers of `inconclusive` are found by
#: reading the code rather than counted here, since a number written down
#: beside them goes stale the moment a site is added or converted. Several of
#: those races lost at once is still a run whose other several thousand
#: assertions were decided; beyond that is a machine too loaded for the run to
#: have established anything, and a green pass would be the wrong report of it.
#: A suite run in shares is held to it over every share together.
MAX_INCONCLUSIVE = 2

#: What a run that exceeded the ceiling exits with. `1` rather than a code of
#: this module's own invention: the coordinator that runs this suite as a
#: subprocess reads the exit status as a pass-or-fail verdict, and a run that
#: proved nothing is a failed run. The judgement over a split suite's records
#: exits with it too, for the same reason.
CEILING_EXIT_STATUS = 1

#: The option a run is given to write a record of the inconclusive results its
#: own ceiling counted, with the path it is written to. It is declared by
#: `pytest_addoption` among the ceiling's hooks, so a session receives it only
#: on its own command line: a pytest session a test starts inside a recorded
#: run is not handed it, and writes no record.
RECORD_OPTION = "--inconclusive-record"

#: The options the suite's own split, `tests/whole_module_split.py`, takes a
#: split by, as they are named on the command line: how many shares the suite
#: is split into, and which of them a run is. The split declares them by these
#: names. A record carries both, read with a default, so a run without the
#: split's plugin, or not split, records neither.
SPLIT_COUNT_OPTION = "--splits"
SPLIT_GROUP_OPTION = "--group"

#: Where GitHub Actions says which attempt of a workflow run a job runs in. A
#: record carries it, so the judgement over a run some of whose shares were
#: run again counts each share by its newest record.
ATTEMPT_VARIABLE = "GITHUB_RUN_ATTEMPT"


def inconclusive(reason: str) -> NoReturn:
    """Report that a precondition the run could not meet was not met.

    `reason` says which precondition, in the words of the test that needed it,
    so a reader of a run that reported one is told what the machine did not
    let happen rather than only that something was skipped.
    """
    raise inconclusive_error(reason)


def inconclusive_error(reason: str) -> BaseException:
    """The same report as an exception object rather than a raise.

    `inconclusive` above raises it. The only other caller is the case in
    `tests/test_no_test_bounds_the_machine.py` that shows this file is where
    the route is, which reads the report's text without raising it.
    """
    return pytest.skip.Exception(INCONCLUSIVE_PREFIX + reason)


def inconclusive_reason(report) -> str | None:
    """The reason carried by `report`, or `None` if it is not one of ours.

    Reads the report rather than the item, because under `-n auto` the
    controller sees workers' reports and nothing else of theirs. A declared
    `skip` or `skipif` marker produces a skipped report too and is not one of
    ours: it carries no prefix, so it does not spend the ceiling.
    """
    if not report.skipped:
        return None
    # A skip's `longrepr` is the `(path, lineno, message)` triple, which
    # survives xdist's serialisation as a tuple. Anything else is stringified
    # rather than assumed about, so a shape this does not know about is looked
    # at rather than dropped.
    longrepr = report.longrepr
    text = (longrepr[2] if isinstance(longrepr, tuple) and len(longrepr) == 3
            else str(longrepr))
    if INCONCLUSIVE_PREFIX not in text:
        return None
    return text.split(INCONCLUSIVE_PREFIX, 1)[1].strip()


def over_the_ceiling(reported: dict[str, str]) -> list[str]:
    """What the ceiling reports of `reported`, inconclusive results by node id
    with their reasons: a line saying how many there are and one naming each,
    where there are more than `MAX_INCONCLUSIVE`, and nothing where there are
    not.

    The one statement of the rule. `pytest_sessionfinish` applies it to a
    single run's results, and `judge` to the results of every share of a split
    suite taken together, so a suite run in shares is held to exactly the
    ceiling a single run is held to.
    """
    if len(reported) <= MAX_INCONCLUSIVE:
        return []
    lines = [f"{len(reported)} inconclusive results, more than the "
             f"{MAX_INCONCLUSIVE} this suite allows: the machine was too "
             f"loaded for this run to have proven anything."]
    return lines + [f"  {nodeid}: {reason}"
                    for nodeid, reason in sorted(reported.items())]


# --------------------------------------------------------------------------
# The ceiling
#
# The hooks it is made of are stated once, in `CEILING_HOOKS` at the foot of
# this section, and installed by `install_the_ceiling`. `tests/conftest.py`
# installs them that way, and so does every suite this repository's validation
# builds under a temporary directory, so what the demonstrations run is this
# code rather than a copy of it, and a hook added to the set reaches both
# without either conftest changing.
# --------------------------------------------------------------------------

#: Accumulated by node id, so a report seen twice -- a setup skip and its
#: call-phase report -- is one inconclusive result rather than two.
_REPORTED: dict[str, str] = {}


def pytest_addoption(parser) -> None:
    parser.addoption(
        RECORD_OPTION, metavar="PATH", default=None,
        help="when the run ends, write a record of the inconclusive results "
             "its ceiling counted to PATH, for the judgement over every share "
             "of a suite run in shares")


def pytest_runtest_logreport(report) -> None:
    reason = inconclusive_reason(report)
    if reason is not None:
        _REPORTED.setdefault(report.nodeid, reason)


def pytest_sessionfinish(session, exitstatus) -> None:
    """Decide the count once, on the controller, over every worker's reports.

    Guarded to the controller because an xdist worker sees only its own shard:
    a ceiling read per worker is a different, looser ceiling than the one this
    suite declares, and on a run sharded across a dozen workers it would be
    almost impossible to exceed.

    A run given `RECORD_OPTION` writes its record here too, whether it passed,
    failed or went past its own ceiling. A record that cannot be written fails
    the run, because a share whose count is lost is a share the judgement over
    every share cannot count.
    """
    config = session.config
    if hasattr(config, "workerinput"):
        return
    reported = dict(_REPORTED)
    _REPORTED.clear()
    lines = _write_the_record_asked_for(config, reported)
    lines += over_the_ceiling(reported)
    if not lines:
        return
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is None:                       # pragma: no cover - -p no:terminal
        print("\n".join(lines), file=sys.stderr)
    else:
        for line in lines:
            reporter.write_line(line)
    if not exitstatus:
        session.exitstatus = CEILING_EXIT_STATUS


#: Every hook the ceiling installs: the statement both conftests read.
CEILING_HOOKS = (pytest_addoption, pytest_runtest_logreport,
                 pytest_sessionfinish)


def install_the_ceiling(namespace: dict) -> None:
    """Bind every hook in `CEILING_HOOKS` into a conftest's namespace.

    pytest finds a hook by looking for it as an attribute of the conftest
    module, so a conftest installs the ceiling by handing this its own
    `globals()`, and the bodies stay here beside the helper whose reports they
    count.
    """
    namespace.update({hook.__name__: hook for hook in CEILING_HOOKS})


# --------------------------------------------------------------------------
# The record a run writes
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Record:
    """What one run's ceiling counted, as the judgement over a split suite
    reads it.

    `inconclusive` holds every inconclusive result the run's own ceiling
    counted, by node id with its reason, and `ceiling` the most the run
    allowed. `share` and `shares` are which share of a split the run was and
    how many the suite was split into, both None where the run was not split.
    `attempt` is the CI attempt the run ran in, None outside one.
    """
    ceiling: int
    share: int | None
    shares: int | None
    attempt: int | None
    inconclusive: dict[str, str]


class UnreadableRecord(ValueError):
    """A file the judgement was handed that is not a record it can count."""


def _whole_number(value) -> int | None:
    """`value` as a whole number, where it is one or the digits of one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return None


def record_of(config, reported: dict[str, str]) -> Record:
    """The record of a run whose ceiling counted `reported`.

    The split is read from the split's options with a default, so a run
    without the split's plugin records none, and a split is recorded only
    whole: a share with no count, or a count with no share, is no split the
    judgement could place.
    """
    share = _whole_number(config.getoption(SPLIT_GROUP_OPTION, None))
    shares = _whole_number(config.getoption(SPLIT_COUNT_OPTION, None))
    if share is None or shares is None:
        share = shares = None
    return Record(ceiling=MAX_INCONCLUSIVE, share=share, shares=shares,
                  attempt=_whole_number(os.environ.get(ATTEMPT_VARIABLE)),
                  inconclusive=dict(sorted(reported.items())))


def write_record(path, record: Record) -> None:
    Path(path).write_text(
        json.dumps(asdict(record), indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


def _write_the_record_asked_for(config, reported: dict[str, str]) -> list[str]:
    """Write the record `RECORD_OPTION` asks for, if it asks for one.

    Nothing to report where none was asked for or it was written, and the line
    saying why where it could not be. A relative path is read from where the
    run was started, which is where a CI step that uploads it looks.
    """
    asked_for = config.getoption(RECORD_OPTION, None)
    if not asked_for:
        return []
    path = Path(config.invocation_params.dir, asked_for)
    try:
        write_record(path, record_of(config, reported))
    except OSError as error:
        return [f"The record of this run's inconclusive results could not be "
                f"written to {path}: {error}"]
    return []


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def read_record(path) -> Record:
    """The record written at `path`, or `UnreadableRecord` saying why the file
    there is not one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise UnreadableRecord(str(error)) from error
    names = sorted(field.name for field in fields(Record))
    if not isinstance(data, dict) or sorted(data) != names:
        held = sorted(data) if isinstance(data, dict) else type(data).__name__
        raise UnreadableRecord(f"it holds {held}, where a record holds "
                               f"{', '.join(names)}")
    record = Record(**data)
    if not _is_whole(record.ceiling):
        raise UnreadableRecord(f"its ceiling, {record.ceiling!r}, is not a "
                               f"whole number")
    for value in (record.share, record.shares, record.attempt):
        if value is not None and not (_is_whole(value) and value >= 1):
            raise UnreadableRecord(f"{value!r} is not a share, a share count "
                                   f"or an attempt")
    if (record.share is None) != (record.shares is None) or (
            record.share is not None and record.share > record.shares):
        raise UnreadableRecord(f"share {record.share!r} of {record.shares!r} "
                               f"is not a share of a split")
    if not isinstance(record.inconclusive, dict) or not all(
            isinstance(nodeid, str) and isinstance(reason, str)
            for nodeid, reason in record.inconclusive.items()):
        raise UnreadableRecord("its inconclusive results are not node ids "
                               "with their reasons")
    return record


# --------------------------------------------------------------------------
# The judgement over every share's record
# --------------------------------------------------------------------------

def named_share(share: int, shares: int) -> str:
    """How the judgement names a share of a split."""
    return f"share {share} of {shares}"


def _named_attempt(attempt: int) -> str:
    return f"attempt {attempt}" if attempt else "a run outside any CI attempt"


def judge(paths: Iterable) -> tuple[int, list[str]]:
    """Whether the records at `paths`, from the shares of a suite run in
    shares, hold the suite's ceiling together: the status the judgement exits
    with, and the lines it prints.

    Decided by the rule a single run applies to itself, `over_the_ceiling`,
    over every share's inconclusive results taken together. A share run more
    than once -- a failed share run again on a later attempt -- is counted by
    its newest record. The count is never made over fewer than every share: a
    share with no record that can be counted, a share given two records for
    one attempt, a file that is not a record, a record counted under another
    ceiling, records disagreeing on how many shares there are, and no record
    at all each fail the judgement, naming what is wrong. A record of a run
    that was not split is the whole suite's: share 1 of 1.
    """
    paths = [Path(path) for path in paths]
    if not paths:
        return CEILING_EXIT_STATUS, [
            "No record of inconclusive results was given, so no count covers "
            "any share."]
    problems: list[str] = []
    readable: list[tuple[Path, Record]] = []
    for path in paths:
        try:
            record = read_record(path)
        except UnreadableRecord as error:
            problems.append(f"{path} is not a record of inconclusive results "
                            f"that can be counted: {error}.")
            continue
        if record.ceiling != MAX_INCONCLUSIVE:
            problems.append(f"{path} was counted under a ceiling of "
                            f"{record.ceiling}, where this suite's is "
                            f"{MAX_INCONCLUSIVE}.")
            continue
        readable.append((path, record))
    if not readable:
        return CEILING_EXIT_STATUS, problems + [
            "No record of inconclusive results that can be counted was given, "
            "so no count covers any share."]

    counts = sorted({record.shares or 1 for _, record in readable})
    if len(counts) > 1:
        return CEILING_EXIT_STATUS, problems + [
            f"The records disagree on how many shares the suite was split "
            f"into: {', '.join(str(count) for count in counts)}."]
    shares = counts[0]

    given: dict[int, dict[int, list[tuple[Path, Record]]]] = {}
    for path, record in readable:
        given.setdefault(record.share or 1, {}).setdefault(
            record.attempt or 0, []).append((path, record))
    newest: list[Record] = []
    for share in range(1, shares + 1):
        attempts = given.get(share)
        if not attempts:
            problems.append(
                f"No record that can be counted was given for "
                f"{named_share(share, shares)}, so a count would leave it "
                f"out. Re-running all jobs gives every share a record of the "
                f"same attempt.")
            continue
        for attempt, records in sorted(attempts.items()):
            if len(records) > 1:
                problems.append(
                    f"More than one record was given for "
                    f"{named_share(share, shares)} on "
                    f"{_named_attempt(attempt)}: "
                    f"{', '.join(str(path) for path, _ in records)}.")
        latest = attempts[max(attempts)]
        if len(latest) == 1:
            newest.append(latest[0][1])

    reported: dict[str, str] = {}
    for record in newest:
        for nodeid, reason in record.inconclusive.items():
            reported.setdefault(nodeid, reason)
    past = over_the_ceiling(reported)
    if problems or past:
        return CEILING_EXIT_STATUS, problems + past
    return 0, [f"{len(reported)} inconclusive results over {shares} shares, "
               f"within the {MAX_INCONCLUSIVE} this suite allows."]


def main(arguments: list[str]) -> int:
    """The judgement as a program: `python tests/machine_load.py RECORD...`."""
    status, lines = judge(arguments)
    for line in lines:
        print(line)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
