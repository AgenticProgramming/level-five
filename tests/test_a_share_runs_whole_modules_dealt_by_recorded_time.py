"""Each Windows CI share runs whole test modules, dealt by their recorded time.

CI runs the Windows suite as a matrix of shares, and the suite's own split,
`tests/whole_module_split.py`, is what deals each share its tests. Each
demonstration here but the last runs real pytest sessions through that
shipped plugin, over suites built by `build_suite` in
`tests/test_no_test_bounds_the_machine.py` and run by its `run_suite`, and
reads which tests a session ran from the session's own report of them:

  * **whole modules, each in one share.** Run as each share of a split, a
    suite's tests run in exactly one share between them, every module's tests
    in one share, each share deselecting the rest at collection.
  * **dealt by recorded time.** For a suite whose deal is worked out by hand
    below, each share runs exactly the modules worked out for it: a module's
    time is the sum of its tests' recorded times, a test the file records no
    time for counts as the average of those it records for the collected
    tests, a test the file names that is not collected counts for nothing,
    the modules go largest first to the share with the least time so far, and
    a tie goes by name. No share is dealt more than one module's time beyond
    another.
  * **the same deal everywhere.** Collected in another order, worked out in
    processes whose hash seeds order the tied modules differently, or worked
    out by xdist workers each with a hash seed of its own, every share runs the
    same tests.
  * **nothing asked, nothing changed.** A run given none of the split's
    options runs every test it collects and writes no times file.
  * **a split it cannot make.** A run told a split or a store it cannot make
    stops before any test runs, exiting non-zero and naming the option or the
    file.
  * **the store.** A run asked to store its tests' times writes, when it
    ends, each test it ran and no other, at its setup, call and teardown
    together, once, on the controller over every worker's reports; a file it
    cannot write fails the run, naming its path.
  * **the registration.** This suite's own conftest registers the split, so
    the options CI's shares pass reach it.

Every absence asserted here sits beside the control showing the same reading
sees the thing it says is absent. What none of it can show is how long the
shares take on GitHub's runners.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

import conftest
import machine_load
import whole_module_split
from test_no_test_bounds_the_machine import (build_suite, files_under,
                                             output_of, run_suite)

#: The split's options, read from where each is declared: the share count
#: and the share by the names `tests/machine_load.py` reads a share's record
#: by, and the times options as the split declares them.
COUNT = machine_load.SPLIT_COUNT_OPTION
GROUP = machine_load.SPLIT_GROUP_OPTION
TIMES = whole_module_split.DURATIONS_PATH_OPTION
STORE = whole_module_split.STORE_DURATIONS_OPTION

#: The shipped split, as a suite's conftest registers it by name.
SPLIT = whole_module_split.__name__

#: pytest's option listing every test's outcome in its short summary, which
#: is how a run here says which tests it ran.
EVERY_OUTCOME = "-rA"

#: What that summary writes before the node id of a test that passed.
PASSED = "PASSED "

#: pytest's option listing what a run collects without running it, one node
#: id to a line under the quiet flag `run_suite` passes.
COLLECT_ONLY = "--collect-only"

#: The variable that fixes the seed a Python process hashes strings with.
HASH_SEED = "PYTHONHASHSEED"

#: How many seeds are tried in looking for two that order the tied modules
#: apart.
PROBED_SEEDS = 64


def ran(result: subprocess.CompletedProcess) -> set[str]:
    """The node ids of the tests a run passed, as its short summary names
    them. Every test the suites here hold passes, so these are the tests the
    run ran."""
    return {line[len(PASSED):].strip() for line in result.stdout.splitlines()
            if line.startswith(PASSED)}


def collected(suite: Path, *, collecting: tuple[Path, ...] | None = None
              ) -> list[str]:
    """The node ids a run of `suite` given none of the split's options
    collects, in the order it collects them."""
    result = run_suite(suite, COLLECT_ONLY, collecting=collecting)
    assert result.returncode == 0, output_of(result)
    nodeids = result.stdout.split("\n\n", 1)[0].splitlines()
    assert nodeids and all(whole_module_split.NODE_SEPARATOR in nodeid
                           for nodeid in nodeids), result.stdout
    return nodeids


def module_name(nodeid: str) -> str:
    """The file name of the module a node id belongs to."""
    return PurePosixPath(whole_module_split.module_of(nodeid)).name


def split_arguments(shares: int, share: int, times: Path) -> list[str]:
    return [COUNT, str(shares), GROUP, str(share), TIMES, str(times)]


# --------------------------------------------------------------------------
# The suite a deal is worked out for by hand
# --------------------------------------------------------------------------

#: Each module of the suite the deal is shown on, with how many tests it
#: holds and the seconds the times file records for each of them, or None
#: where it records none.
DEALT = {
    "test_alpha.py": (3, 1.0),
    "test_beta.py": (2, 1.0),
    "test_delta.py": (2, 5.0),
    "test_epsilon.py": (4, None),
    "test_gamma.py": (2, 5.0),
    "test_zeta.py": (1, 5.0),
}

#: How many shares that suite is split into.
DEALT_SHARES = 3

#: Two of its modules of equal time, which only the rule for a tie deals.
TIED = ("test_delta.py", "test_gamma.py")

#: A module the times file records a test of that the suite does not hold, as
#: a module since removed would be, with a time that would move the deal
#: wherever it was counted.
GONE = ("test_gone.py", 1000.0)

#: The deal worked out by hand. The file records 30 seconds for the ten
#: collected tests it names, 3 on average, so test_epsilon.py's four unnamed
#: tests count 12, and the modules, largest first, are epsilon (12), delta and
#: gamma (10 each, delta first by name), zeta (5), alpha (3) and beta (2).
#: Each goes to the share with the least time so far, the lower-numbered on a
#: tie: epsilon to 1, delta to 2, gamma to 3, zeta to 2 (tied with 3 at 10),
#: alpha to 3 (at 10) and beta to 1 (at 12), leaving 14, 15 and 13.
#:
#: Each rule moves it where broken. Dealt by how many tests each module holds
#: rather than by their times -- epsilon 4, alpha 3, beta, delta and gamma 2
#: each, zeta 1 -- share 1 would have had epsilon and zeta, share 2 alpha and
#: gamma, and share 3 beta and delta. With the unnamed tests counted as taking
#: no time, delta would have gone to share 1. With gamma dealt before delta,
#: gamma would have gone to share 2. test_gone.py counts for nothing: counted
#: as a module, it would have had share 1 to itself; counted in the average,
#: it would have given epsilon share 1 alone.
WORKED_OUT = {1: {"test_beta.py", "test_epsilon.py"},
              2: {"test_delta.py", "test_zeta.py"},
              3: {"test_alpha.py", "test_gamma.py"}}


def build_dealt_suite(directory: Path, *, split: str = SPLIT,
                      observer: str | None = None) -> tuple[Path, list[str]]:
    """The suite `DEALT` describes, carrying `split`, and what it collects."""
    suite = directory / "dealt"
    for module, (tests, _) in DEALT.items():
        build_suite(suite, module=module, passing=tests, split=split,
                    observer=observer)
    return suite, collected(suite)


def recorded_for(nodeids: list[str]) -> dict[str, float]:
    """What the times file `DEALT` describes records for a collection of its
    suite, with `GONE`'s test beside them under the same directory."""
    recorded = {nodeid: DEALT[module_name(nodeid)][1] for nodeid in nodeids
                if DEALT[module_name(nodeid)][1] is not None}
    directory = PurePosixPath(whole_module_split.module_of(nodeids[0])).parent
    gone = (directory / GONE[0]).as_posix()
    recorded[f"{gone}{whole_module_split.NODE_SEPARATOR}test_it"] = GONE[1]
    return recorded


@dataclass(frozen=True)
class Dealt:
    """The dealt suite, the times file it is split by, what that file records,
    what the suite collects, each share's run of it and the tests each of
    those ran."""
    suite: Path
    times: Path
    recorded: dict[str, float]
    collected: list[str]
    runs: dict[int, subprocess.CompletedProcess]
    ran: dict[int, set[str]]


def run_each_share(suite: Path, times: Path, *extra: str,
                   environment: dict[str, str] | None = None,
                   collecting: tuple[Path, ...] | None = None
                   ) -> dict[int, subprocess.CompletedProcess]:
    """A run of `suite` as each share of a split into `DEALT_SHARES`, each of
    which passes."""
    runs = {}
    for share in range(1, DEALT_SHARES + 1):
        result = run_suite(suite, *split_arguments(DEALT_SHARES, share, times),
                           EVERY_OUTCOME, *extra, environment=environment,
                           collecting=collecting)
        assert result.returncode == 0, output_of(result)
        runs[share] = result
    return runs


def ran_by_share(runs: dict[int, subprocess.CompletedProcess]
                 ) -> dict[int, set[str]]:
    return {share: ran(result) for share, result in runs.items()}


def dealt_suite_and_its_times(directory: Path
                              ) -> tuple[Path, list[str], dict[str, float], Path]:
    """The dealt suite built under `directory`, what it collects, what its
    times file records, and that file, written beside the suite's folder.

    Beside it, in the folder a run of the suite starts in, because pytest
    settles the folder its node ids are relative to from every path its
    command line names, the times file's among them, before the split has
    declared the option that names it: a times file anywhere else moves that
    folder, and the node ids the file records are then not the run's."""
    suite, nodeids = build_dealt_suite(directory)
    recorded = recorded_for(nodeids)
    times = suite.parent / "times.json"
    times.write_text(json.dumps(recorded, indent=4), encoding="utf-8")
    return suite, nodeids, recorded, times


@pytest.fixture(scope="module")
def dealt(tmp_path_factory) -> Dealt:
    suite, nodeids, recorded, times = dealt_suite_and_its_times(
        tmp_path_factory.mktemp("whole-modules"))
    runs = run_each_share(suite, times)
    return Dealt(suite=suite, times=times, recorded=recorded,
                 collected=nodeids, runs=runs, ran=ran_by_share(runs))


# --------------------------------------------------------------------------
# 1. Whole modules, each in one share, dealt by recorded time
# --------------------------------------------------------------------------

def test_every_test_runs_in_exactly_one_share_and_each_modules_tests_in_one(
        dealt):
    """Between them the shares run every test the suite collects, each test
    once, and every module's tests in a single share; each share deselects
    the rest at collection, as pytest reports."""
    assert len(dealt.collected) == sum(tests for tests, _ in DEALT.values())
    everywhere = [nodeid for share in sorted(dealt.ran)
                  for nodeid in dealt.ran[share]]
    assert sorted(everywhere) == sorted(dealt.collected), dealt.ran
    for module in DEALT:
        holding = {share for share, nodeids in dealt.ran.items()
                   if any(module_name(nodeid) == module for nodeid in nodeids)}
        assert len(holding) == 1, (module, holding)
    for share, result in dealt.runs.items():
        left = len(dealt.collected) - len(dealt.ran[share])
        assert f"{left} deselected" in result.stdout, result.stdout


def test_modules_are_dealt_largest_first_to_the_share_with_least_time_so_far(
        dealt):
    """The deal `WORKED_OUT` works out by hand, test_epsilon.py's tests at the
    average and test_gone.py's test not counted at all."""
    assert {share: {module_name(nodeid) for nodeid in nodeids}
            for share, nodeids in dealt.ran.items()} == WORKED_OUT
    # What the deal has to be told apart from: the same suite with every test
    # counted alike, as a split ignoring the times would count them, is dealt
    # otherwise, so the deal above is the recorded times' doing.
    by_count: dict[int, set[str]] = {}
    for module, share in whole_module_split.dealt(dealt.collected, {},
                                                  DEALT_SHARES).items():
        by_count.setdefault(share, set()).add(PurePosixPath(module).name)
    assert by_count != WORKED_OUT, by_count


def test_no_share_is_dealt_more_than_one_modules_time_beyond_another(dealt):
    """Each share's dealt time, from the seconds the file records for the
    tests it ran and the average of those for the tests the file does not
    name, is within the largest module's time of every other share's."""
    named = [seconds for nodeid, seconds in dealt.recorded.items()
             if nodeid in dealt.collected]
    average = sum(named) / len(named)

    def seconds_of(nodeid: str) -> float:
        return dealt.recorded.get(nodeid, average)

    modules: dict[str, float] = {}
    for nodeid in dealt.collected:
        modules[module_name(nodeid)] = (modules.get(module_name(nodeid), 0.0)
                                        + seconds_of(nodeid))
    totals = [sum(seconds_of(nodeid) for nodeid in nodeids)
              for nodeids in dealt.ran.values()]
    assert all(dealt.ran.values()), dealt.ran
    assert max(totals) - min(totals) <= max(modules.values()), totals


# --------------------------------------------------------------------------
# 2. The same deal everywhere
# --------------------------------------------------------------------------

def test_the_deal_does_not_move_with_the_order_the_tests_are_collected_in(
        dealt):
    """Handed its modules in reverse, a run collects the same tests in
    another order, and every share runs what it ran before."""
    backwards = tuple(sorted(dealt.suite.glob("test_*.py"), reverse=True))
    reordered = collected(dealt.suite, collecting=backwards)
    assert sorted(reordered) == sorted(dealt.collected)
    assert reordered != dealt.collected, reordered
    assert ran_by_share(run_each_share(dealt.suite, dealt.times,
                                       collecting=backwards)) == dealt.ran


def tied_order(seed: str, modules: list[str]) -> list[str]:
    """The order a Python process hashing with `seed` gives the tied modules
    in a set holding every module of the dealt suite."""
    program = (f"import json; order = list(set({sorted(modules)!r})); "
               f"print(json.dumps([module for module in order "
               f"if module.rsplit('/', 1)[-1] in {list(TIED)!r}]))")
    result = subprocess.run([sys.executable, "-c", program],
                            env={**os.environ, HASH_SEED: seed},
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def seeds_ordering_the_tie_apart(modules: list[str]) -> tuple[str, str]:
    """Two hash seeds under which a set of the dealt suite's modules holds
    the tied pair in different orders."""
    first = tied_order("0", modules)
    for seed in range(1, PROBED_SEEDS):
        if tied_order(str(seed), modules) != first:
            return "0", str(seed)
    raise AssertionError(f"no seed below {PROBED_SEEDS} ordered {TIED} "
                         f"apart from seed 0, so none would show the deal "
                         f"not moving with them")


def test_the_deal_does_not_move_with_the_process_it_is_worked_out_in(dealt):
    """Under two hash seeds that order the tied modules apart in a set, so a
    deal reading a set's order would differ between them, every share runs
    what it ran before."""
    assert DEALT[TIED[0]] == DEALT[TIED[1]], "the tied modules are not tied"
    modules = sorted({whole_module_split.module_of(nodeid)
                      for nodeid in dealt.collected})
    for seed in seeds_ordering_the_tie_apart(modules):
        environment = {**os.environ, HASH_SEED: seed}
        assert ran_by_share(run_each_share(
            dealt.suite, dealt.times, environment=environment)) == dealt.ran, \
            seed


def test_every_worker_of_a_share_works_out_the_same_deal(dealt):
    """Each share run by two xdist workers, each hashing with a seed of its
    own: xdist stops a run whose workers collected different tests, so each
    share passing is its workers agreeing, and it runs what it ran alone."""
    environment = {name: value for name, value in os.environ.items()
                   if name != HASH_SEED}
    assert ran_by_share(run_each_share(dealt.suite, dealt.times, "-n", "2",
                                       environment=environment)) == dealt.ran


# --------------------------------------------------------------------------
# 3. Nothing asked, nothing changed
# --------------------------------------------------------------------------

def test_a_run_given_none_of_the_splits_options_runs_every_test_and_writes_no_times(
        tmp_path):
    suite, nodeids = build_dealt_suite(tmp_path)
    before = files_under(tmp_path)
    result = run_suite(suite, EVERY_OUTCOME)

    assert result.returncode == 0, output_of(result)
    assert ran(result) == set(nodeids)
    assert files_under(tmp_path) == before
    # The control: the same run asked to store its times, at a path where the
    # run starts, is seen by the same listing, so the listing above found
    # nothing new because nothing was written rather than because it looks
    # nowhere a times file goes.
    times = tmp_path / "times.json"
    storing = run_suite(suite, STORE, TIMES, str(times))
    assert storing.returncode == 0, output_of(storing)
    assert files_under(tmp_path) - before == {times}


# --------------------------------------------------------------------------
# 4. A split it cannot make
# --------------------------------------------------------------------------

def _times_file_holding(text: str | None):
    """A split given a times file holding `text`, or none at all where it is
    None, which the run must name."""
    def told(times: Path, directory: Path) -> tuple[list[str], str]:
        path = directory / "a-times-file-the-split-cannot-use.json"
        if text is not None:
            path.write_text(text, encoding="utf-8")
        return [COUNT, "2", GROUP, "1", TIMES, str(path)], str(path)
    return told


def _its_own_times_kept_outside_where_it_starts(times: Path, directory: Path
                                                ) -> tuple[list[str], str]:
    """A split given the times file the suite can be dealt by, the same bytes,
    kept in `directory`, which lies outside the folder the run starts in. That
    path on the command line moves the run's root folder, so the node ids the
    file records, relative to the folder the run starts in, are not the
    run's."""
    path = directory / "its-own-times-kept-outside-where-it-starts.json"
    path.write_bytes(times.read_bytes())
    return [COUNT, "2", GROUP, "1", TIMES, str(path)], str(path)


#: Each split or store a run cannot be told to make, as the arguments telling
#: it, given a times file it could deal by and a directory of its own, outside
#: the folder the run starts in, beside what the run must name.
CANNOT_BE_MADE = {
    "a share count without a share":
        lambda times, directory: ([COUNT, "2", TIMES, str(times)], COUNT),
    "a share without a share count":
        lambda times, directory: ([GROUP, "1", TIMES, str(times)], GROUP),
    "a share beyond the share count":
        lambda times, directory: ([COUNT, "2", GROUP, "3", TIMES, str(times)],
                                  GROUP),
    "a share numbered below the first":
        lambda times, directory: ([COUNT, "2", GROUP, "0", TIMES, str(times)],
                                  GROUP),
    "a share count that is not a whole number":
        lambda times, directory: ([COUNT, "two", GROUP, "1", TIMES,
                                   str(times)], COUNT),
    "a split given no times file":
        lambda times, directory: ([COUNT, "2", GROUP, "1"], TIMES),
    "a times file that is not there": _times_file_holding(None),
    "a times file that is not JSON": _times_file_holding("not times\n"),
    "a times file holding a list": _times_file_holding("[]\n"),
    "a times file recording a time that is not a number":
        _times_file_holding('{"suite/test_it.py::test_it": "slow"}\n'),
    "a times file recording a negative time":
        _times_file_holding('{"suite/test_it.py::test_it": -1}\n'),
    "a times file recording a flag for a time":
        _times_file_holding('{"suite/test_it.py::test_it": true}\n'),
    "a times file naming no test at all": _times_file_holding("{}\n"),
    "a times file for this suite kept outside the folder the run starts in":
        _its_own_times_kept_outside_where_it_starts,
    "times to store with nowhere to write them":
        lambda times, directory: ([STORE], STORE),
}


@pytest.fixture(scope="module")
def refusing(tmp_path_factory) -> tuple[Path, Path]:
    """A suite carrying the split, and a times file it can be dealt by."""
    directory = tmp_path_factory.mktemp("refusing")
    suite, nodeids = build_dealt_suite(directory)
    times = directory / "times.json"
    times.write_text(json.dumps(dict.fromkeys(nodeids, 1.0)), encoding="utf-8")
    return suite, times


@pytest.mark.parametrize("cannot_be_made", sorted(CANNOT_BE_MADE))
def test_a_split_or_store_it_cannot_make_stops_before_any_test_runs_naming_it(
        cannot_be_made, refusing, tmp_path):
    suite, times = refusing
    arguments, named = CANNOT_BE_MADE[cannot_be_made](times, tmp_path)
    result = run_suite(suite, *arguments, EVERY_OUTCOME)
    printed = output_of(result)

    assert result.returncode != 0, printed
    assert named in printed, printed
    assert ran(result) == set(), printed
    assert "passed" not in printed, printed


def test_the_suite_refused_above_runs_its_share_where_the_split_can_be_made(
        refusing):
    """The control for the absence above: the same suite, given a split it can
    make, runs its share's tests, and the same reading sees them run."""
    suite, times = refusing
    result = run_suite(suite, *split_arguments(2, 1, times), EVERY_OUTCOME)
    assert result.returncode == 0, output_of(result)
    assert ran(result), result.stdout
    assert "passed" in result.stdout, result.stdout


# --------------------------------------------------------------------------
# 5. The store
# --------------------------------------------------------------------------

def test_a_share_stores_the_times_of_the_tests_it_ran_and_no_others(tmp_path):
    """Its times file, written over, holds the tests the share ran, those the
    file named and those it did not, and none of the tests it named that the
    share did not run: the other shares' and one no longer collected."""
    suite, _, recorded, times = dealt_suite_and_its_times(tmp_path)
    result = run_suite(suite, *split_arguments(DEALT_SHARES, 1, times),
                       STORE, EVERY_OUTCOME)
    assert result.returncode == 0, output_of(result)
    share = ran(result)
    # The share was dealt by the times the file records, which deal it other
    # modules than counting every test alike would.
    assert {module_name(nodeid) for nodeid in share} == WORKED_OUT[1], share
    assert share and set(recorded) - share, (share, recorded)
    assert share & set(recorded), "no test the share ran was named"
    assert share - set(recorded), "every test the share ran was named"
    assert set(json.loads(times.read_text(encoding="utf-8"))) == share


#: The plugin a stored suite carries to watch its run from inside it, written
#: with where it puts what it saw and the times file the run stores to. On
#: each process, once its run has ended, after every other plugin's end of
#: the run, it writes the reports that process was handed and whether the
#: times file was there by then. A worker's run ends before the controller's,
#: which waits for every worker to finish, so a worker that finds the file
#: there finds one a worker wrote.
STORE_OBSERVER = """\
import json
import pathlib

import pytest

SEEN = pathlib.Path({seen!r})
TIMES = pathlib.Path({times!r})

_reports = []


def pytest_runtest_logreport(report):
    _reports.append([report.nodeid, report.when, report.duration])


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session):
    workerinput = getattr(session.config, "workerinput", None)
    name = "controller" if workerinput is None else workerinput["workerid"]
    seen = {{"reports": _reports, "times there": TIMES.exists()}}
    (SEEN / (name + ".json")).write_text(json.dumps(seen), encoding="utf-8")
"""

#: The guard by which the split's store writes on the controller alone, as
#: the split states it: the expression a split whose workers also wrote would
#: lack.
WORKER_GUARD = 'hasattr(session.config, "workerinput")'


def stored_by_two_workers(directory: Path, split: str = SPLIT
                          ) -> tuple[subprocess.CompletedProcess, Path,
                                     dict[str, dict]]:
    """A run of the dealt suite, carrying `split` and the observer, by two
    xdist workers, asked to store its times at a path nothing is at: the
    run, that path, and what the observer saw on each process."""
    seen = directory / "seen"
    seen.mkdir()
    times = directory / "times.json"
    observer = STORE_OBSERVER.format(seen=str(seen), times=str(times))
    suite, _ = build_dealt_suite(directory, split=split, observer=observer)
    result = run_suite(suite, "-n", "2", STORE, TIMES, str(times),
                       EVERY_OUTCOME)
    return result, times, {path.stem: json.loads(path.read_text(
        encoding="utf-8")) for path in seen.glob("*.json")}


def test_the_times_are_written_once_on_the_controller_each_tests_phases_together(
        tmp_path):
    """Run by two workers, the run's times file holds every test the run ran,
    each at the setup, call and teardown the controller was handed for it
    added together; and no worker found the file written when its own run
    ended, so the controller's write, over every worker's reports, is the
    only one."""
    result, times, seen = stored_by_two_workers(tmp_path)
    assert result.returncode == 0, output_of(result)
    workers = {name: what for name, what in seen.items()
               if name != "controller"}
    assert len(workers) == 2 and all(what["reports"]
                                     for what in workers.values()), seen

    phases: dict[str, dict[str, float]] = {}
    for nodeid, when, duration in seen["controller"]["reports"]:
        phases.setdefault(nodeid, {})[when] = duration
    assert all(sorted(each) == ["call", "setup", "teardown"]
               for each in phases.values()), phases
    stored = json.loads(times.read_text(encoding="utf-8"))
    assert set(stored) == set(phases) == ran(result)
    for nodeid, each in phases.items():
        assert stored[nodeid] == pytest.approx(
            each["setup"] + each["call"] + each["teardown"], rel=1e-9), nodeid
    assert not [name for name, what in workers.items() if what["times there"]]

    # The control: a split whose workers write the times too, the shipped
    # split with its guard taken out, is seen writing them by the same
    # observer, so no worker finding the file above is its workers not
    # writing it rather than an observer that cannot see a worker's write.
    unguarded = tmp_path / "unguarded"
    beside_its_conftest = unguarded / "dealt"
    beside_its_conftest.mkdir(parents=True)
    unguarded_split = f"{SPLIT}_written_by_workers_too"
    conftest.load_mutant(Path(whole_module_split.__file__),
                         [(WORKER_GUARD, "False")], name=unguarded_split,
                         tmp_path=beside_its_conftest)
    _, _, seen_unguarded = stored_by_two_workers(unguarded,
                                                 split=unguarded_split)
    workers_unguarded = {name: what for name, what in seen_unguarded.items()
                         if name != "controller"}
    assert len(workers_unguarded) == 2, seen_unguarded
    assert [name for name, what in workers_unguarded.items()
            if what["times there"]], seen_unguarded


def test_a_times_file_that_cannot_be_written_fails_the_run_naming_its_path(
        tmp_path):
    suite, _ = build_dealt_suite(tmp_path)
    taken = tmp_path / "a-folder-where-the-times-would-go"
    taken.mkdir()
    result = run_suite(suite, STORE, TIMES, str(taken))
    printed = output_of(result)

    assert result.returncode != 0, printed
    assert str(taken) in printed, printed
    # The control: the same run handed a times file it can write passes, so
    # what failed the run above was the file.
    writable = run_suite(suite, STORE, TIMES, str(tmp_path / "times.json"))
    assert writable.returncode == 0, output_of(writable)


# --------------------------------------------------------------------------
# 6. The registration
# --------------------------------------------------------------------------

def test_this_suites_conftest_registers_the_split_so_its_options_reach_it(
        pytestconfig):
    """CI's shares pass the split's options to this suite, which recognises
    them only because `tests/conftest.py` registers the split."""
    assert pytestconfig.pluginmanager.get_plugin(SPLIT) is whole_module_split
