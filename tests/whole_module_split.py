"""The suite's own split into shares: whole test modules, dealt by recorded time.

CI runs the Windows suite as a matrix of shares, each a pytest run of its own
on a machine of its own, and `.github/workflows/windows.yml` says how many. This
plugin gives each share its part of the suite. Told the share count and which
share a run is, it adds up each test module's time from the times file it is
given, deals the modules out, largest first, each to the share with the least
time dealt so far, keeps the tests of the modules dealt to its own share and
deselects the rest, so every collected test runs in exactly one share and all
of a module's tests run in the same one.

Whole modules rather than single tests, because many modules do expensive
setup once per worker process before their first test -- a session fixture
building a copy of the harness, for one. Dealt a test at a time, nearly every
module had a few tests on every share and paid that setup on every share, and
which test paid it depended on where it landed, so last run's times could not
predict this run's. Within a share, xdist still deals the share's tests to its
workers one at a time.

The deal:

  * the file's node ids are relative to the run's root folder, as the run's
    own are. pytest settles that folder from every path on the command line
    that is a word of its own, which the times file's is where it is handed as
    `--durations-path PATH`, as CI's shares hand it, so a times file handed
    that way and kept outside the folder a run starts in moves it, and the
    file's node ids are then not the run's, while a path handed as
    `--durations-path=PATH`, inside the option's own word, settles nothing;
  * a module's time is the sum of the times the file records for its
    collected tests. A test the file records no time for counts as the average
    of the times it records for the collected tests it does name, so a new
    test needs no edit to the file; only where it names modules the run holds
    but none of its collected tests does every test count alike. A test the
    file names that is no longer collected is ignored;
  * the modules are dealt largest first, ties broken by name, each to the
    share with the least time dealt so far, ties going to the lower-numbered
    share. Whatever is dealt, it goes to a share no other is below, so no
    share is ever dealt more time than another by more than the largest
    module's time;
  * it is worked out from the collected tests' node ids and the file alone,
    sorted rather than taken in the order they were collected, and summed by
    `math.fsum`, whose rounding does not depend on the order of its terms. So
    every share, and every xdist worker within one, works out the same deal
    from the same commit and the same file; xdist stops a share whose workers'
    collections disagree.

A share dealt no module collects nothing, which pytest fails as a run that
collected nothing: a matrix of more shares than there are modules is reported
rather than passed.

Asked by `STORE_DURATIONS_OPTION`, a run writes, when it ends, how long each
test it ran took, setup, call and teardown together, to the times file,
replacing what it held: this run's tests and no others, so the times the CI
verdict merges from every share carry each test once. The file is written by
the run's controller, over every worker's reports, and never by a worker, which
sees only its own. A file that cannot be written fails the run, naming its
path.

A split or a store a run's options ask for that cannot be made stops the run
at configuration, before any test runs, naming the option or the file: a share
count without a share, a share without a count, a share outside the count, a
split with no times file, a times file that cannot be read or holds anything
but seconds by test node id, a times file naming no test module the run's
root folder holds -- one kept outside the folder the run starts in and handed
as a word of its own, or one naming no test at all -- and a store with nowhere
to write. Given none of its options the plugin changes nothing: it keeps every
collected test, reads no times file and writes none, so the configured test
command, every gate of the harness and CI's Linux job run as they would
without it.

It takes the share count and the share by the option names
`tests/machine_load.py` declares, which a share's record of inconclusive
results reads them by, so the record names the share the split ran; the times
options are declared here. `tests/conftest.py` registers this module as a
plugin of its own rather than binding its hooks into its namespace as it binds
the ceiling's, because several of these hooks have the names the ceiling's
have. pytest-split must not be installed beside it: both declare the same
options, and pytest stops at startup when two plugins declare one.

This module imports nothing beyond the standard library, pytest and
`tests/machine_load.py`, because the suites this repository's validation builds
from a copy of `tests/conftest.py` carry it, and `tests/machine_load.py`, beside
that copy and nothing else of this repository's.
"""
from __future__ import annotations

import json
import math
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

import machine_load

#: The option naming the times file: read before any test runs, to deal the
#: modules by, and written when the run ends where `STORE_DURATIONS_OPTION`
#: asks. A relative path is read from where the run was started.
DURATIONS_PATH_OPTION = "--durations-path"

#: The flag asking a run to write, when it ends, how long each of its tests
#: took, to the file `DURATIONS_PATH_OPTION` names.
STORE_DURATIONS_OPTION = "--store-durations"

#: What separates a test module's path from the rest of a test's node id.
NODE_SEPARATOR = "::"

#: What each test counts as where the times file names none of the collected
#: tests: any one figure deals them alike, by how many tests each module has.
UNTIMED_SECONDS = 1.0

#: What a run whose times could not be written exits with, where it would
#: otherwise have passed: a failed run's status, since the harness's checks and
#: CI read a run's exit status as its pass or failure.
UNWRITTEN_EXIT_STATUS = 1

#: The names the dealing and the storing are registered under, where a run's
#: options ask for them.
DEALING_PLUGIN = "whole-module-split-dealing"
STORING_PLUGIN = "whole-module-split-storing"


class Refused(ValueError):
    """A split or a store a run's options ask for that cannot be made."""


# --------------------------------------------------------------------------
# The deal
# --------------------------------------------------------------------------

def module_of(nodeid: str) -> str:
    """The test module a node id belongs to, as its path."""
    return nodeid.split(NODE_SEPARATOR, 1)[0]


def module_seconds(nodeids: Iterable[str],
                   times: Mapping[str, float]) -> dict[str, float]:
    """Each collected module's time, by its path: the sum of its collected
    tests' recorded times, a test with none counted at the average of those
    the file records for the collected tests it names."""
    collected = sorted(set(nodeids))
    named = [times[nodeid] for nodeid in collected if nodeid in times]
    untimed = math.fsum(named) / len(named) if named else UNTIMED_SECONDS
    by_module: dict[str, list[float]] = {}
    for nodeid in collected:
        by_module.setdefault(module_of(nodeid), []).append(
            times.get(nodeid, untimed))
    return {module: math.fsum(seconds) for module, seconds in by_module.items()}


def dealt(nodeids: Iterable[str], times: Mapping[str, float],
          shares: int) -> dict[str, int]:
    """Which share, from 1 to `shares`, each collected module is dealt to."""
    seconds = module_seconds(nodeids, times)
    totals = [0.0] * shares
    deal: dict[str, int] = {}
    for module in sorted(seconds, key=lambda name: (-seconds[name], name)):
        least = min(range(shares), key=lambda index: (totals[index], index))
        totals[least] += seconds[module]
        deal[module] = least + 1
    return deal


@dataclass(frozen=True)
class Split:
    """One share of a split: the share count, which share, and the times the
    modules are dealt by."""
    shares: int
    share: int
    times: Mapping[str, float]

    def kept(self, nodeids: Iterable[str]) -> list[str]:
        """The node ids among `nodeids` this share runs, in the order given."""
        nodeids = list(nodeids)
        deal = dealt(nodeids, self.times, self.shares)
        return [nodeid for nodeid in nodeids
                if deal[module_of(nodeid)] == self.share]


def _is_seconds(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def read_times(path: Path) -> dict[str, float]:
    """The times file at `path`, seconds by test node id, or `Refused` naming
    the file and why it is not one."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise Refused(f"the times file {path} cannot be read: {error}") from error
    try:
        data = json.loads(text)
    except ValueError as error:
        raise Refused(f"the times file {path} is not JSON: {error}") from error
    if not isinstance(data, dict):
        raise Refused(f"the times file {path} holds a {type(data).__name__}, "
                      f"where it should hold seconds by test node id")
    for nodeid, seconds in data.items():
        if not _is_seconds(seconds):
            raise Refused(f"the times file {path} records {seconds!r} for "
                          f"{nodeid}, which is not a time in seconds")
    return dict(data)


def split_asked_for(shares: int | None, share: int | None,
                    times_path: Path | None) -> Split | None:
    """The split a run's share count, share and times file ask for.

    None where neither the count nor the share is given, which is a run that
    is not split; `Refused`, naming the option or the file, where the split
    cannot be made.
    """
    count = machine_load.SPLIT_COUNT_OPTION
    group = machine_load.SPLIT_GROUP_OPTION
    if shares is None and share is None:
        return None
    if share is None:
        raise Refused(f"{count} {shares} was given without {group}, so this "
                      f"run is no share of the split: {group} names which "
                      f"share it is")
    if shares is None:
        raise Refused(f"{group} {share} was given without {count}, so the "
                      f"share it names is a share of no split")
    if not 1 <= share <= shares:
        raise Refused(f"{group} {share} is no share of a split into {shares} "
                      f"shares, which {count} {shares} numbers 1 to {shares}")
    if times_path is None:
        raise Refused(f"{count} and {group} were given without "
                      f"{DURATIONS_PATH_OPTION}, so there are no recorded "
                      f"times to deal the modules by")
    return Split(shares=shares, share=share, times=read_times(times_path))


def refuse_times_naming_no_module_under(root: Path, times_path: Path,
                                        times: Mapping[str, float]) -> None:
    """`Refused`, naming the times file and the root folder, where not one of
    the test modules the times file names is a file the run's root folder,
    `root`, holds at that path. Its node ids are relative to that folder, so a
    file naming none of its modules has nothing to deal the run's tests by."""
    root = Path(root)
    modules = {module_of(nodeid) for nodeid in times}
    if any((root / module).is_file() for module in modules):
        return
    raise Refused(
        f"the times file {times_path} names no test module the run's root "
        f"folder {root} holds, so there are no recorded times to deal this "
        f"run's modules by: its node ids are taken relative to that folder, "
        f"which pytest settles from every path on the command line, the times "
        f"file's among them, so a times file kept outside the folder the run "
        f"starts in moves it")


def split_made(shares: int | None, share: int | None,
               times_path: Path | None, root: Path) -> Split | None:
    """How a share's split is made: the split a run's share count, share and
    times file ask for, given the run's root folder, `root`.

    None where neither the count nor the share is given, which is a run that
    is not split; `Refused`, naming the option or the file, wherever the split
    cannot be made -- by `split_asked_for`, or by a times file naming no test
    module under `root`. A run makes its split by this call at configuration,
    and the standing check of the CI workflow makes each share's by the same
    call, so a refusal added here reaches both.
    """
    split = split_asked_for(shares, share, times_path)
    if split is not None:
        refuse_times_naming_no_module_under(root, times_path, split.times)
    return split


def store_asked_for(store: bool, times_path: Path | None) -> Path | None:
    """Where a run asked to store its tests' times writes them: None where it
    was not asked, and `Refused` where it was given nowhere to write."""
    if not store:
        return None
    if times_path is None:
        raise Refused(f"{STORE_DURATIONS_OPTION} was given without "
                      f"{DURATIONS_PATH_OPTION}, so there is nowhere to write "
                      f"this run's times")
    return Path(times_path)


def write_times(path: Path, seconds: Mapping[str, float]) -> None:
    Path(path).write_text(json.dumps(dict(seconds), indent=4, sort_keys=True)
                          + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# The plugin
# --------------------------------------------------------------------------

def pytest_addoption(parser) -> None:
    parser.addoption(
        machine_load.SPLIT_COUNT_OPTION, type=int, default=None,
        metavar="SHARES",
        help="split the suite into SHARES shares of whole test modules, dealt "
             "by the times in the file " + DURATIONS_PATH_OPTION + " names")
    parser.addoption(
        machine_load.SPLIT_GROUP_OPTION, type=int, default=None,
        metavar="SHARE",
        help="run share SHARE of the split, from 1 to the share count")
    parser.addoption(
        DURATIONS_PATH_OPTION, default=None, metavar="PATH",
        help="the times file, seconds by test node id: read to deal the "
             "modules by, and written where " + STORE_DURATIONS_OPTION
             + " asks")
    parser.addoption(
        STORE_DURATIONS_OPTION, action="store_true", default=False,
        help="when the run ends, write how long each test it ran took, "
             "setup, call and teardown together, to the times file")


def pytest_configure(config) -> None:
    """Make the split and the store the run's options ask for, or stop the
    run, before any test runs, naming what cannot be made."""
    given = config.getoption(DURATIONS_PATH_OPTION)
    times_path = (None if given is None
                  else Path(config.invocation_params.dir, given))
    try:
        split = split_made(
            config.getoption(machine_load.SPLIT_COUNT_OPTION),
            config.getoption(machine_load.SPLIT_GROUP_OPTION), times_path,
            config.rootpath)
        store = store_asked_for(config.getoption(STORE_DURATIONS_OPTION),
                                times_path)
    except Refused as refused:
        raise pytest.UsageError(str(refused)) from None
    if split is not None:
        config.pluginmanager.register(_Dealing(split), DEALING_PLUGIN)
    if store is not None:
        config.pluginmanager.register(_Storing(store), STORING_PLUGIN)


class _Dealing:
    """Keeps a share's tests and deselects the rest, once collection ends."""

    def __init__(self, split: Split):
        self.split = split

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items) -> None:
        kept = set(self.split.kept(item.nodeid for item in items))
        deselected = [item for item in items if item.nodeid not in kept]
        if deselected:
            config.hook.pytest_deselected(items=deselected)
            items[:] = [item for item in items if item.nodeid in kept]


class _Storing:
    """Adds up each test's time as its reports arrive, and writes them once,
    on the controller, when the run ends."""

    def __init__(self, path: Path):
        self.path = path
        self.seconds: dict[str, float] = {}

    def pytest_runtest_logreport(self, report) -> None:
        self.seconds[report.nodeid] = (self.seconds.get(report.nodeid, 0.0)
                                       + report.duration)

    def pytest_sessionfinish(self, session) -> None:
        # An xdist worker sees only its own tests' reports; the controller
        # sees every worker's.
        if hasattr(session.config, "workerinput"):
            return
        try:
            write_times(self.path, self.seconds)
        except OSError as error:
            line = (f"The times of this run's tests could not be written to "
                    f"{self.path}: {error}")
            reporter = session.config.pluginmanager.get_plugin(
                "terminalreporter")
            if reporter is None:               # pragma: no cover - -p no:terminal
                print(line, file=sys.stderr)
            else:
                reporter.write_line(line)
            if not session.exitstatus:
                session.exitstatus = UNWRITTEN_EXIT_STATUS
