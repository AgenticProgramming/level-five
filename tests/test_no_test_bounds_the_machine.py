"""Independent validation for story-109: no test in this suite times the
machine.

A test here may bound how slow an *operation* is allowed to be and may not
bound how slow the *machine* is allowed to be. `tests/machine_load.py` states
that distinction and is the one route by which a test reports that the machine
is what it could not get past. This module is what makes the rule hold rather
than merely be written down:

  * **the enumeration and its classification, in both directions.** Every
    module under `tests/` that sleeps, reads a clock, or puts a time limit on a
    wait for a child process is found by a source scan -- by the clock's or
    the runner's own name, or by one the module imported or bound it to --
    and every one of them is classified: as bounding only slowness, as
    carrying a precondition routed through the helper, or as limiting a wait
    only so that a program that never finishes fails rather than holding up
    the suite. A module the scan finds that is not classified reddens this,
    and a classification naming a module the scan no longer finds reddens it
    too. Nothing is left pending: the sweep is total over what the scan finds.

  * **the single route.** No module under `tests/` skips a test, or excuses
    its failure, for a machine-load reason by any route: a `pytest.skip` call,
    `pytest.skip.Exception` constructed or raised, a `skip`, `skipif` or
    `xfail` marker wherever it is applied, `importorskip`, an `xfail` call,
    pytest's `Skipped` or `XFailed` outcome raised, or one of unittest's skip
    forms -- under its own name or under one the module gave it, by importing
    it under an alias or binding it to a name, and with its reason written at
    the call or held in a name the module bound. The reader that says so is
    shown reporting a constructed module taking each route and each such
    spelling, and shown finding the suite's other skips, so a clean report is
    the absence of a load skip rather than a reader that has stopped seeing
    skips at all.

  * **each converted site, missed deliberately.** A command that never
    backgrounds a child — at the transport, and at the two seams whose kill
    cases took the transport's pid-based form and whose helper the fetch
    module borrows — a kill that came back no sooner than the child's sleep,
    at every pid-based kill case that reads its child's marker, a child
    whose source never announces itself, a session that exits without
    writing, and the two configured-bound landing halves driven with a
    command that sleeps past the bound. Each is constructed here and each is
    shown reporting inconclusive. None of them waits for load to produce one.

  * **the ceiling, firing and not firing.** Suites this module writes under
    `tmp_path` and runs as nested pytest processes, installing the shipped
    hooks from the one statement of them in `tests/machine_load.py`, by the
    same call `tests/conftest.py` makes. A run at or below `MAX_INCONCLUSIVE`
    exits zero; a run past it exits non-zero and names each inconclusive test
    and its reason; a run carrying declared `skip` markers alongside
    inconclusive results spends the ceiling on the latter only; and the firing
    run repeated under xdist reports once, from the controller, over every
    worker's reports.

What this module does not do is wait for a loaded machine. Every inconclusive
result it observes is one it constructed.
"""
from __future__ import annotations

import ast
import inspect
import subprocess
import sys
from pathlib import Path

import pytest

import machine_load
import outbox
import test_a_completed_run_pushes_its_branch as push_module
import test_a_passing_fresh_clone_is_published_for_the_pushed_tree as publish_module
import test_a_planned_story_is_published_onto_its_item as item_module
import test_brief_fetch as fetch_module
import test_command_transport as transport_module
import test_config_keys_are_obeyed as config_module
import test_filed_query as query_module
import test_plan_commit as plan_module
import test_pty_drain as pty_module
from machine_load import INCONCLUSIVE_PREFIX, MAX_INCONCLUSIVE

TESTS_DIR = Path(__file__).resolve().parent

#: The file that owns the route, and so the one module the single-route rule
#: below does not hold against itself.
HELPER_FILE = f"{machine_load.__name__}.py"


# --------------------------------------------------------------------------
# 1. The enumeration: which modules read a clock, sleep, or limit a wait on a
#    child at all
# --------------------------------------------------------------------------

#: What "sleeps or reads a clock" is decided by. Matched against module source
#: as text, deliberately: several modules here compose child programs as string
#: literals, and a child told to sleep is as much a dependence on timing as a
#: parent that sleeps. Over-inclusion costs a classification entry;
#: under-inclusion costs the whole point of the scan. Text misses a clock the
#: module reaches under a name of its own, so its parsed calls are read for
#: those beside it, by the clocks these same tokens name.
CLOCK_CALLS = ("time.sleep(", "time.monotonic(", "time.time(",
               "time.perf_counter(")

#: Each clock those tokens call, as the module it is called from and its name
#: there, read off the tokens rather than written out a second time.
CLOCKS = frozenset(tuple(token.removesuffix("(").split("."))
                   for token in CLOCK_CALLS)


def _bindings(tree: ast.Module) -> list[tuple[str, ast.expr]]:
    """Every name `tree` binds by plain or annotated assignment, with the value
    it binds, wherever in the module the assignment stands.

    The one reading of a module's own bindings that the clock search, the
    search for limits on waits and the skip reader below all resolve names
    through. It is blind to scope, which over-includes rather than misses.
    """
    bindings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            bindings += [(target.id, node.value) for target in node.targets
                         if isinstance(target, ast.Name)]
        elif (isinstance(node, ast.AnnAssign) and node.value is not None
              and isinstance(node.target, ast.Name)):
            bindings.append((node.target.id, node.value))
    return bindings


def _is_member(func: ast.expr, modules: set[str], members: set[str],
               names: set[str]) -> bool:
    """Whether `func` is one of `members`, reached through a module by one of
    the `modules` names, or by one of the `names` the module gave a member."""
    return ((isinstance(func, ast.Attribute) and func.attr in members
             and isinstance(func.value, ast.Name) and func.value.id in modules)
            or (isinstance(func, ast.Name) and func.id in names))


def _reached(tree: ast.Module, module: str, members
             ) -> tuple[set[str], set[str]]:
    """The names `tree` reaches `module` by, and the names it reaches any of
    `members` by without qualifying them.

    Each is read through the module's own imports -- `import time as clock`,
    `from subprocess import run as go` -- and through its own bindings: a name
    bound to the module, or to a member reached by either route, is one more
    name for it, and the bindings are read again until they add nothing.
    """
    modules, names = {module}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {alias.asname or alias.name for alias in node.names
                        if alias.name == module}
        elif isinstance(node, ast.ImportFrom) and node.module == module:
            names |= {alias.asname or alias.name for alias in node.names
                      if alias.name in members}
    bindings = _bindings(tree)
    while True:
        bound_modules = {name for name, value in bindings
                         if name not in modules and isinstance(value, ast.Name)
                         and value.id in modules}
        bound_names = {name for name, value in bindings
                       if name not in names
                       and _is_member(value, modules, members, names)}
        if not bound_modules | bound_names:
            return modules, names
        modules |= bound_modules
        names |= bound_names


def clock_calls(source: str) -> list[str]:
    """Every call in `source`'s own code to a clock `CLOCK_CALLS` names,
    however the module reached it: `time` imported under another name, a
    clock imported by name with or without an alias, or either bound to a
    name. The text half of the search below finds the spelling the tokens
    write; this is what finds the rest."""
    tree = ast.parse(source)
    found = []
    for module in sorted({module for module, _ in CLOCKS}):
        clocks = {clock for owner, clock in CLOCKS if owner == module}
        modules, names = _reached(tree, module, clocks)
        found += [ast.unparse(node) for node in ast.walk(tree)
                  if isinstance(node, ast.Call)
                  and _is_member(node.func, modules, clocks, names)]
    return found


def modules_reading_a_clock(directory: Path) -> list[str]:
    """Every module under `directory` that sleeps or reads a clock: one whose
    text carries a `CLOCK_CALLS` token, child programs composed as strings
    included, or whose own code calls such a clock under another name.

    A search taking the directory as a parameter, so the same search the live
    suite is held to is the one run over a directory with a violation planted
    in it.
    """
    found = []
    for path in directory.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        if (any(token in source for token in CLOCK_CALLS)
                or clock_calls(source)):
            found.append(path.name)
    return sorted(found)


#: The calls that run a child process to the end and take a time limit on
#: waiting for it, by the name `subprocess` gives each.
CHILD_RUNNERS = ("run", "call", "check_call", "check_output")

#: A started child's own waits, each with the position its time limit takes
#: when it is passed positionally rather than by keyword: `Popen.wait(timeout)`
#: and `Popen.communicate(input, timeout)`.
CHILD_WAITS = {"wait": 0, "communicate": 1}

#: The keyword every one of those calls takes its time limit by.
TIME_LIMIT = "timeout"


def _subprocess_spellings(tree: ast.Module) -> tuple[set[str], set[str]]:
    """The names `tree` reaches `subprocess` by, and the names it reaches the
    runners by unqualified, so `import subprocess as sp`, `from subprocess
    import run`, `sp = subprocess` and `run_child = subprocess.run` are each
    seen as what they are."""
    return _reached(tree, "subprocess", set(CHILD_RUNNERS))


def child_time_limits(source: str) -> list[str]:
    """Every call in `source` that puts a time limit on a wait for a child.

    Read from the parsed module only, unlike the clock search above, which
    reads text as well: `timeout=` as text is everywhere -- a selector's wait
    on a descriptor, a configured bound handed to the harness under test --
    and what is looked for is the call a limit is handed to. A child program
    composed as a string is not parsed, so a limit inside one is not found;
    the limit a module puts on its own children is in its own code.

    A wait on anything else spelled `wait` -- a thread's event, say -- is
    found too, deliberately, for the reason the clock search over-includes:
    over-inclusion costs a classification entry, and under-inclusion costs the
    point of the scan.
    """
    tree = ast.parse(source)
    modules, runners = _subprocess_spellings(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        by_keyword = any(keyword.arg == TIME_LIMIT for keyword in node.keywords)
        if isinstance(func, ast.Attribute) and func.attr in CHILD_WAITS:
            limited = by_keyword or len(node.args) > CHILD_WAITS[func.attr]
        else:
            limited = by_keyword and _is_member(
                func, modules, set(CHILD_RUNNERS), runners)
        if limited:
            found.append(ast.unparse(node))
    return found


def modules_bounding_a_child(directory: Path) -> list[str]:
    """Every module under `directory` that puts a time limit on a wait for a
    child process. It takes the directory as a parameter, as the clock search
    above does, for the same reason."""
    return sorted(path.name for path in directory.glob("*.py")
                  if child_time_limits(path.read_text(encoding="utf-8")))


def modules_the_scan_finds(directory: Path) -> list[str]:
    """Every module under `directory` that sleeps, reads a clock, or limits a
    wait on a child: the whole of what the classification below covers."""
    return sorted(set(modules_reading_a_clock(directory))
                  | set(modules_bounding_a_child(directory)))


#: What the scan finds a module doing, in the words a report about it uses.
SCANNED_FOR = "sleeps, reads a clock or puts a time limit on a wait for a child"

#: The kinds a module the scan finds may be. A module is exactly one and never
#: none: "unclassified" is not a state this table can express, so a module
#: cannot be parked in it. A module carrying more than one is classified by the
#: one that asks most of it: a precondition first, since that kind is held to
#: reaching the helper below; then a bound on slowness, or a clock read for any
#: other reason; and a limit on a hang only where it is the module's whole
#: dependence on time, setting aside a bound the harness under test ships,
#: which such a module may deliberately leave as the harness sets it, as the
#: filed-query entries below do. The check below the table holds two absences
#: of a module of that kind -- it reads no clock and does not reach the
#: helper -- and cannot see a dependence on time carried by an assertion that
#: follows a limit or by a bound the harness ships, so what a module of that
#: kind depends on is what its entry below says rather than what anything
#: checks.
BOUNDS_ONLY_SLOWNESS = "bounds only how slow an operation may be"
CARRIES_PRECONDITIONS = "carries a precondition reported through the helper"
#: A time limit whose only job is to make a program that never finishes fail,
#: rather than hold up the suite. It is neither the question its test asks nor
#: a precondition its test waits on, so it is not a bound on the machine:
#: reaching it fails, naming the limit, and is never reported as inconclusive.
ONLY_STOPS_A_HANG = ("limits a wait only so a program that never finishes "
                     "fails rather than holding up the suite")
KINDS = (BOUNDS_ONLY_SLOWNESS, CARRIES_PRECONDITIONS, ONLY_STOPS_A_HANG)

#: Every module the scan finds, and which kind it carries. Declared here rather
#: than inferred, so that a module which quietly acquires a wall-clock claim is
#: a module whose classification a human had to write down.
CLASSIFICATION = {
    # The push's kill case takes the dedupe query's pid-based form through the
    # helpers it borrows from test_filed_query.py: the pre-push hook's child
    # polled out of the process table and its marker read once. A hook killed
    # before it had backgrounded the child is reported through the borrowed
    # `spawned_child_pid`, and a push that came back no sooner than the child's
    # sleep through the borrowed `the_kill_landed_before_the_child_could_write`.
    # The control waits for a marker to appear, which is what a poll is for.
    "test_a_completed_run_pushes_its_branch.py": CARRIES_PRECONDITIONS,
    # The version question's kill case takes the dedupe query's pid-based form
    # through the fixture and helpers it borrows from test_filed_query.py: the
    # runner's child polled out of the process table and its marker read once.
    # A runner killed before it had backgrounded the child, and a question that
    # came back no sooner than the child's sleep, are the preconditions it
    # reports through the borrowed helpers. Its elapsed is otherwise compared
    # only with the bound it was given, as a floor, and with the runner's own
    # sleep, as a ceiling only a kill explains -- load makes both more true.
    "test_a_passing_fresh_clone_is_published_for_the_pushed_tree.py":
        CARRIES_PRECONDITIONS,
    # Elapsed after a kill, for the timing cases: the command was asked to run
    # far longer than the bound, so a return inside the ceiling can only be the
    # kill, and a loaded machine makes that more true rather than less. The
    # process-group kill case decides by the child's recorded pid polled out
    # of the process table -- an absence load makes more certain, not less --
    # and then reads the marker once with nothing waited for, since a child
    # that finished its sleep also leaves the table and leaves the marker
    # behind, so both absences together are what say "killed". What it cannot
    # decide is a run whose leader was killed before it had backgrounded the
    # child at all: no pid was recorded, and that is the precondition reported
    # through the helper under the spawn bound rather than passed on nothing.
    # Nor a run whose publish came back no sooner than the child's sleep: the
    # kill may have landed after the child had written, so the marker says
    # nothing, and that is reported through this module's own
    # `the_kill_landed_before_the_child_could_write`, judged against the sleep
    # this module declares. The control waits for a marker to appear, which is
    # what a poll is for.
    "test_a_planned_story_is_published_onto_its_item.py": CARRIES_PRECONDITIONS,
    # A reset time handed to a fake capacity stop, never compared against a
    # real elapsed interval.
    "test_a_run_commits_the_history_it_writes.py": BOUNDS_ONLY_SLOWNESS,
    # Elapsed measured after a kill, for the timing cases: the command was
    # asked to run far longer than the bound, so a return inside it can only be
    # the kill, and a loaded machine makes that more true rather than less. The
    # fetch's process-group kill case takes the pid-based form its dedupe-query
    # sibling in test_filed_query.py takes, through the fixture and helpers it
    # borrows from there: the child's pid polled out of the process table, the
    # marker read once because a child that finished also leaves the table and
    # leaves the marker behind, a leader killed before it had backgrounded
    # the child reported through the borrowed `spawned_child_pid`, and a fetch
    # that came back no sooner than the child's sleep reported through the
    # borrowed `the_kill_landed_before_the_child_could_write` -- which is how
    # this module reaches the helper without naming it.
    "test_brief_fetch.py": CARRIES_PRECONDITIONS,
    # Reset times composed for a fake capacity stop, set against a fixed clock
    # each run here is handed, so the distance from the pause decision to the
    # reset is the offset exactly and nothing the machine does between setting
    # one and deciding on it moves it across the bound or changes the wait.
    # The real clock is read in two places, neither of which a verdict waits
    # on: the stop fake reads it when a caller hands no clock, which is how
    # the modules importing that fake build theirs, and one test hands a run
    # no clock to show the default is the wall clock, asserting only that a
    # reset set inside the bound is waited for no longer than its offset --
    # which a slower machine makes shorter rather than longer.
    "test_capacity_pause.py": BOUNDS_ONLY_SLOWNESS,
    # The process-group kill case decides by the child's recorded pid polled
    # out of the process table and reads the marker once. A leader killed
    # before it had recorded a pid is reported through this module's own
    # `spawned_child_pid`, and a transport that came back no sooner than the
    # child's sleep through this module's own
    # `the_kill_landed_before_the_child_could_write`, judged against the sleep
    # this module declares.
    "test_command_transport.py": CARRIES_PRECONDITIONS,
    # Its sync and query landing halves carry the precondition this kind
    # names. Its pause wait proof reads no clock of its own: the run is handed
    # a fixed clock and each reset is set against it.
    "test_config_keys_are_obeyed.py": CARRIES_PRECONDITIONS,
    # A timestamp arithmetic for history files written days in the past.
    "test_cross_run_history_retention.py": BOUNDS_ONLY_SLOWNESS,
    # Elapsed after a kill, and a generous poll for a marker to appear: the
    # stalled fetch's git stub was asked to sit for far longer than the
    # ceiling, so a refresh that came back inside it can only have been killed.
    # The escaped-descendant pair asks nothing of the machine either, and asks
    # it in the other direction: the case rests on the outcome carrying the
    # subject's own exit status -- the field a fetch killed at the bound does
    # not carry -- and on that descendant being seen still running, with no
    # elapsed interval compared against anything; and its control waits on that
    # same subject's output under the short bound, which the descendant holds
    # far past. Load makes both more true rather than less.
    "test_branch_base.py": BOUNDS_ONLY_SLOWNESS,
    # Elapsed after a kill, for the timing cases: the command was asked to run
    # far longer than the bound, so a return inside the ceiling can only be the
    # kill, and a loaded machine makes that more true rather than less. The
    # process-group kill case decides by the child's recorded pid polled out
    # of the process table -- an absence load makes more certain, not less --
    # and then reads the marker once with nothing waited for, since a child
    # that finished its sleep also leaves the table and leaves the marker
    # behind, so both absences together are what say "killed". What it cannot
    # decide is a run whose leader was killed before it had backgrounded the
    # child at all: no pid was recorded, and that is the precondition reported
    # through the helper under the spawn bound rather than passed on nothing.
    # Nor a run whose query came back no sooner than the child's sleep: the
    # kill may have landed after the child had written, so the marker says
    # nothing, and that is reported through the helper too. The control waits
    # for a marker to appear, which is what a poll is for.
    "test_filed_query.py": CARRIES_PRECONDITIONS,
    "test_no_test_bounds_the_machine.py": CARRIES_PRECONDITIONS,
    "test_plan_commit.py": CARRIES_PRECONDITIONS,
    "test_pty_drain.py": CARRIES_PRECONDITIONS,
    # Two coordinator runs in two processes, whose configured command records
    # its own interval and holds until it has seen another run's command
    # running beside it: the first run has to have started that command, the
    # second has to have finished the stage its own suite run follows, and
    # both have to have finished, before anything can be read -- each a
    # precondition reported through the helper. The command's own ceiling,
    # and the test's wait on the held command ending, which outlasts it, only
    # stop a hang: reaching either fails naming it, because a second run seen
    # at its suite run whose command never starts beside the first is suites
    # taking turns and not a busy machine.
    "test_suite_turns.py": CARRIES_PRECONDITIONS,
    "test_the_approval_is_observed.py": CARRIES_PRECONDITIONS,
    # A thread's event waited on under PRECONDITION_SECONDS: the first sync has
    # to be inside its transport before the second can be asked anything, and a
    # first sync that never got there is reported through the helper. Found by
    # the search for limits on waits, which reads anything spelled `wait`; the
    # clock search alone never saw it.
    "test_an_entry_one_sweep_is_filing_is_not_offered_to_another.py":
        CARRIES_PRECONDITIONS,
    # A script or entry point run to the end under a limit that only stops one
    # that never finishes from holding up the suite: the run is expected to
    # return at once, its outcome is what is asserted, and a run that reaches
    # the limit raises TimeoutExpired naming it. Nothing is waited for that a
    # busy machine could make late, so these read no clock and report nothing
    # through the helper.
    "test_a_brief_follows_its_story.py": ONLY_STOPS_A_HANG,
    "test_a_failed_board_read_is_tried_again.py": ONLY_STOPS_A_HANG,
    "test_a_kind_missing_from_the_list_is_tried_as_an_old_name.py":
        ONLY_STOPS_A_HANG,
    "test_every_planning_outcome_that_leaves_a_plan_names_the_run_that_offers_it.py":
        ONLY_STOPS_A_HANG,
    "test_inspection.py": ONLY_STOPS_A_HANG,
    "test_opportunistic_sweep.py": ONLY_STOPS_A_HANG,
    "test_outbox.py": ONLY_STOPS_A_HANG,
    "test_planner_injection.py": ONLY_STOPS_A_HANG,
    "test_planner_receives_the_standards.py": ONLY_STOPS_A_HANG,
    "test_stage_output_ownership.py": ONLY_STOPS_A_HANG,
    "test_terminal_sessions_start_in_the_declared_permission_mode.py":
        ONLY_STOPS_A_HANG,
    "test_the_queue_holds_work_and_the_index_holds_receipts.py":
        ONLY_STOPS_A_HANG,
    "test_the_reference_script_publishes_and_finds_a_trusted_pass.py":
        ONLY_STOPS_A_HANG,
    "test_workflow_proposal.py": ONLY_STOPS_A_HANG,
    # The same limit on its runner, which only stops a hang, and one control
    # that drives an offer blocked on a fifo nothing writes to. That control
    # listens for what l5-plan prints on its way into the offer, through the
    # shared helper that reports a child which never got there as
    # inconclusive, so that l5-plan reached the offer -- past the base
    # refresh, id reservation, worktree, session, commit and push -- is a
    # precondition and not a window. The plan being committed and pushed is
    # read only once that has been heard, and the control's limit is put on
    # the blocked offer alone, which a program blocked for good reaches on a
    # machine of any speed.
    "test_plan_run_offer.py": CARRIES_PRECONDITIONS,
    # Each of these two modules has a case that drives the tracker script
    # directly, running it to the end under a limit that only stops a hang, as
    # the modules above do. Each module's queries are another matter: they go
    # through filed_query.query under the harness's own default bound,
    # deliberately not overridden, so a run slowed past that bound fails,
    # naming the bound in the answer's reason. That is the footing section 3a
    # gives a fixture command run under the harness default: a bound the
    # harness ships, not a window the test chose on the machine.
    "test_a_filed_query_answers_against_a_tracker_of_any_size.py":
        ONLY_STOPS_A_HANG,
    "test_a_filed_query_scales_with_its_scope.py": ONLY_STOPS_A_HANG,
}

#: The shared helpers that report through `machine_load` on a caller's behalf —
#: one waiting on a path a caller knows, one waiting on a path only the
#: planning worktree's name completes, one reading the pid a spawned child
#: recorded, and one judging whether a kill came back inside the child's
#: sleep. test_brief_fetch.py, the publish module and the push module borrow
#: the last two, with the sleep they judge against, from test_filed_query.py;
#: test_command_transport.py and the item module carry their own copies of
#: both, each judged against the sleep and the bound that module declares;
#: and one reading a child's output until it says it is at a point, which
#: test_plan_run_offer.py borrows from test_plan_commit.py. A module reaching
#: the route this way names the helper rather than the module, and these are
#: the only other spellings the rule below admits.
SHARED_ROUTES = ("wait_for_the_session_to_write",
                 "wait_for_the_planning_session_to_write",
                 "spawned_child_pid",
                 "the_kill_landed_before_the_child_could_write",
                 "wait_for_the_pty_to_say")


def enumeration_problems(found, classified) -> list[str]:
    """What stops `classified` from covering `found` exactly.

    A function rather than a pair of inline assertions, so each direction can
    be shown reporting against a constructed pair rather than only observed to
    be silent against the real one.
    """
    problems = []
    for name in sorted(set(found) - set(classified)):
        problems.append(f"{name} {SCANNED_FOR}, and is not classified")
    for name in sorted(set(classified) - set(found)):
        problems.append(f"{name} is classified and no longer {SCANNED_FOR}")
    return problems


def test_every_module_the_scan_finds_is_classified_and_every_classified_one_is_found():
    found = modules_the_scan_finds(TESTS_DIR)
    assert enumeration_problems(found, CLASSIFICATION) == []
    # The companion the scan needs: a scan finding nothing would satisfy the
    # first direction for a reason that has nothing to do with clocks.
    assert found


def test_the_comparison_reports_a_module_that_started_reading_a_clock(tmp_path):
    """The control for the first direction, constructed rather than argued."""
    planted = tmp_path / "tests"
    planted.mkdir()
    (planted / "test_newly_timed.py").write_text(
        "import time\n\n\ndef test_it():\n    time.sleep(0.01)\n",
        encoding="utf-8")
    (planted / "test_untimed.py").write_text(
        "def test_it():\n    assert True\n", encoding="utf-8")

    found = modules_the_scan_finds(planted)
    assert found == ["test_newly_timed.py"]
    assert enumeration_problems(found, {}) == [
        f"test_newly_timed.py {SCANNED_FOR}, and is not classified"]


#: A module calling a clock under a name other than the one `CLOCK_CALLS`
#: writes, by each spelling the clock search reads out of parsed calls, with
#: one of the clocks those tokens name filled in where `{module}` and `{clock}`
#: stand.
CLOCKS_UNDER_ANOTHER_NAME = {
    "a clock imported by name":
        "from {module} import {clock}\n\n\ndef test_it():\n    {clock}()\n",
    "a clock imported by name under an alias":
        "from {module} import {clock} as now\n\n\ndef test_it():\n    now()\n",
    "its module imported under another name":
        "import {module} as clock\n\n\ndef test_it():\n    clock.{clock}()\n",
    "its module bound to a name":
        "import {module}\n\nclock = {module}\n\n\ndef test_it():\n"
        "    clock.{clock}()\n",
    "a clock bound to a name":
        "import {module}\n\nnow = {module}.{clock}\n\n\ndef test_it():\n"
        "    now()\n",
}


@pytest.mark.parametrize("spelling", sorted(CLOCKS_UNDER_ANOTHER_NAME))
def test_the_comparison_reports_a_module_that_reaches_a_clock_under_another_name(
        spelling, tmp_path):
    """The control for the clock search's reading of parsed calls, constructed
    per spelling.

    The planted module carries no `CLOCK_CALLS` token as text, which is checked
    first, so the text search alone would not find it -- which is the module
    the scan used to miss -- and the clock search finds it all the same, so
    the comparison reports it unclassified. The untimed module beside it is
    found by neither.
    """
    module, clock = min(CLOCKS)
    source = CLOCKS_UNDER_ANOTHER_NAME[spelling].format(module=module,
                                                        clock=clock)
    assert not any(token in source for token in CLOCK_CALLS), source
    planted = tmp_path / "tests"
    planted.mkdir()
    (planted / "test_timed_by_another_name.py").write_text(
        source, encoding="utf-8")
    (planted / "test_untimed.py").write_text(
        "def test_it():\n    assert True\n", encoding="utf-8")

    assert modules_reading_a_clock(planted) == ["test_timed_by_another_name.py"]
    found = modules_the_scan_finds(planted)
    assert found == ["test_timed_by_another_name.py"]
    assert enumeration_problems(found, {}) == [
        f"test_timed_by_another_name.py {SCANNED_FOR}, and is not classified"]


#: A module limiting a wait on a child by each spelling the search reads, none
#: of which sleeps or reads a clock: each runner `subprocess` names, the module
#: imported under another name or bound to one, a runner imported by name or
#: bound to one, and each of a started child's waits by keyword and by
#: position.
LIMITS_ON_A_CHILD = {
    **{f"subprocess.{runner}":
       f"import subprocess\n\n\ndef test_it():\n"
       f"    subprocess.{runner}(['true'], timeout=60)\n"
       for runner in CHILD_RUNNERS},
    "subprocess under another name":
        "import subprocess as sp\n\n\ndef test_it():\n"
        "    sp.run(['true'], timeout=60)\n",
    "subprocess bound to a name":
        "import subprocess\n\nsp = subprocess\n\n\ndef test_it():\n"
        "    sp.run(['true'], timeout=60)\n",
    "a runner imported by name":
        "from subprocess import run\n\n\ndef test_it():\n"
        "    run(['true'], timeout=60)\n",
    "a runner bound to a name":
        "import subprocess\n\nrun_child = subprocess.run\n\n\ndef test_it():\n"
        "    run_child(['true'], timeout=60)\n",
    "Popen.wait by keyword":
        "import subprocess\n\n\ndef test_it():\n"
        "    subprocess.Popen(['true']).wait(timeout=60)\n",
    "Popen.wait by position":
        "import subprocess\n\n\ndef test_it():\n"
        "    subprocess.Popen(['true']).wait(60)\n",
    "Popen.communicate by keyword":
        "import subprocess\n\n\ndef test_it():\n"
        "    subprocess.Popen(['true']).communicate(timeout=60)\n",
    "Popen.communicate by position":
        "import subprocess\n\n\ndef test_it():\n"
        "    subprocess.Popen(['true']).communicate(None, 60)\n",
}

#: The same calls with no limit on them, which the search must not report: a
#: run, a wait and a communicate handed their other arguments only.
NO_LIMIT_ON_A_CHILD = (
    "import subprocess\n\n\ndef test_it():\n"
    "    subprocess.run(['true'], check=True)\n"
    "    process = subprocess.Popen(['true'])\n"
    "    process.communicate(None)\n"
    "    process.wait()\n")


@pytest.mark.parametrize("spelling", sorted(LIMITS_ON_A_CHILD))
def test_the_scan_finds_a_module_that_limits_a_wait_on_a_child_and_reads_no_clock(
        spelling, tmp_path):
    """The control for the wider half of the scan, constructed per spelling.

    The planted module reads no clock, so the clock search alone does not find
    it -- which is the module the scan used to miss -- and the search for
    limits on waits does, so the comparison reports it unclassified. Beside it,
    a module making the same calls with no limit is found by neither, so what
    is found is the limit rather than any call to a child.
    """
    planted = tmp_path / "tests"
    planted.mkdir()
    (planted / "test_bounds_a_child.py").write_text(
        LIMITS_ON_A_CHILD[spelling], encoding="utf-8")
    (planted / "test_waits_without_a_limit.py").write_text(
        NO_LIMIT_ON_A_CHILD, encoding="utf-8")

    assert modules_reading_a_clock(planted) == []
    assert modules_bounding_a_child(planted) == ["test_bounds_a_child.py"]
    found = modules_the_scan_finds(planted)
    assert found == ["test_bounds_a_child.py"]
    assert enumeration_problems(found, {}) == [
        f"test_bounds_a_child.py {SCANNED_FOR}, and is not classified"]


def test_the_comparison_reports_a_classification_for_a_module_that_stopped():
    """The control for the other direction."""
    assert enumeration_problems([], {"test_retired.py": BOUNDS_ONLY_SLOWNESS}) == [
        f"test_retired.py is classified and no longer {SCANNED_FOR}"]


def test_no_module_is_left_pending_between_the_kinds():
    """The sweep is total over what the enumeration finds.

    Every classified module is one of the kinds, and every kind is in use — a
    table that had collapsed to fewer kinds would still satisfy the
    containment and would mean a distinction had stopped being drawn.
    """
    assert set(CLASSIFICATION.values()) == set(KINDS)


def test_a_module_whose_only_limit_is_on_a_hang_reads_no_clock_and_reports_nothing():
    """What the kind says, held rather than only written down.

    A module classified as limiting a wait only to stop a hang has that limit
    as its whole dependence on time, apart from a bound the harness under test
    ships and the module deliberately leaves as the harness sets it, as the
    filed-query modules do. So it reads no clock, and reaching the limit fails
    rather than reporting inconclusive, so it does not reach the helper. A
    module of that kind that starts doing either has to be reclassified by
    somebody saying what the new dependence is.
    """
    reading = set(modules_reading_a_clock(TESTS_DIR))
    limited_only = sorted(name for name, kind in CLASSIFICATION.items()
                          if kind == ONLY_STOPS_A_HANG)
    assert limited_only
    for module in limited_only:
        assert module not in reading, module
        assert not reaches_the_helper(
            (TESTS_DIR / module).read_text(encoding="utf-8")), module


def test_that_check_reports_a_limited_module_that_reads_a_clock_or_reaches_the_helper(
        tmp_path):
    """The control for the two absences above: the same searches, over a
    module that limits a wait on a child and also sleeps, and over one that
    also reports through the helper, report each."""
    limited = LIMITS_ON_A_CHILD["subprocess.run"]
    planted = tmp_path / "tests"
    planted.mkdir()
    (planted / "test_limits_and_sleeps.py").write_text(
        "import time\n" + limited + "    time.sleep(0.01)\n", encoding="utf-8")

    assert modules_reading_a_clock(planted) == ["test_limits_and_sleeps.py"]
    assert reaches_the_helper(f"import {machine_load.__name__}\n" + limited)


def reaches_the_helper(source: str) -> bool:
    """Whether `source` reports an unmet precondition through the one route."""
    return (machine_load.__name__ in source
            or any(route in source for route in SHARED_ROUTES))


@pytest.mark.parametrize("module", sorted(
    name for name, kind in CLASSIFICATION.items()
    if kind == CARRIES_PRECONDITIONS))
def test_each_module_carrying_a_precondition_reaches_the_helper(module: str):
    assert reaches_the_helper((TESTS_DIR / module).read_text(encoding="utf-8"))


def test_the_route_check_reports_a_module_that_reaches_nothing():
    """The negative control for the assertion above.

    A source that sleeps and reports nowhere is what a module reclassified as
    carrying a precondition, without having been converted, would look like.
    """
    assert not reaches_the_helper("import time\n\n\ndef test_it():\n"
                                  "    time.sleep(0.01)\n")


# --------------------------------------------------------------------------
# 2. The single route: no module skips for load by any other means
# --------------------------------------------------------------------------

#: What makes a skip's stated reason a machine-load reason. A vocabulary rather
#: than a judgement, so the rule can be run over source rather than read by a
#: person, and so a later author's rewording of an existing skip is measured
#: against the same words this story was.
LOAD_VOCABULARY = ("load", "slow", "machine", "busy", "timing", "timed out",
                   "timeout", "deadline", "flake", "flaky", "elapsed",
                   "wall clock", "wall-clock", "too long")


#: The names by which a module can skip a test or excuse its failure, whatever
#: qualifies them. pytest's are its `skip`, `xfail` and `importorskip` calls,
#: its `skip`, `skipif` and `xfail` markers, which are calls too wherever they
#: are applied -- a decorator, `pytestmark`, a parameter's `marks`, a marker
#: added at run time -- and the outcome classes `Skipped` and `XFailed` in
#: `_pytest.outcomes`, which are what `pytest.skip.Exception` and
#: `pytest.xfail.Exception` are, under their own names. unittest's are `skip`,
#: `skipIf` and `skipUnless`, a test case's `skipTest`, and the `SkipTest` it
#: raises. An expected-failure mark is among them because it excuses a load
#: failure exactly as a skip hides one. A module that reaches one of these
#: under an alias it imported it by, or under a name it bound it to by plain
#: or annotated assignment, reaches the same route, and `_skip_spellings`
#: below is what reads it as one.
SKIP_ROUTES = ("skip", "skipif", "xfail", "importorskip",
               "skipIf", "skipUnless", "skipTest", "SkipTest",
               "Skipped", "XFailed")

#: The attribute by which pytest exposes the exception its `skip` and `xfail`
#: raise, so `pytest.skip.Exception(...)`, constructed or raised, is the route
#: it is the exception of.
OUTCOME_EXCEPTION = "Exception"


def _is_skip_call(func: ast.expr, spellings: frozenset[str] = frozenset()
                  ) -> bool:
    """Whether a call's callee is one of the routes above, however qualified
    and whatever the module named it.

    Decided on the callee's last name rather than on its qualified spelling, so
    `pytest.mark.skipif`, `mark.skipif` after `from pytest import mark`, and a
    `skipif` imported by name are one route rather than three, and a rule
    that saw only `pytest.skip` cannot be evaded by `from pytest import skip`.
    A route reached under a name the module chose -- imported under an alias,
    or bound to a name by assignment -- is read through `spellings`, the names
    `_skip_spellings` resolved for that module, so it cannot be evaded by
    `from pytest import skip as pass_over` either. Deciding on the last name
    also matches a local helper that happens to share a route's name, which
    this suite has. That is deliberate: a local helper's reason is held to the
    same vocabulary as anyone else's rather than excused.
    """
    if isinstance(func, ast.Attribute) and func.attr == OUTCOME_EXCEPTION:
        func = func.value
    if isinstance(func, ast.Attribute):
        return func.attr in SKIP_ROUTES
    return isinstance(func, ast.Name) and (func.id in SKIP_ROUTES
                                           or func.id in spellings)


def _skip_spellings(tree: ast.Module) -> frozenset[str]:
    """The names `tree` reaches a route above by besides the route's own,
    through the module's own imports and bindings as `_subprocess_spellings`
    resolves the runners for the scan.

    A route imported under an alias, from whatever module, is reached by its
    alias, which fits deciding on the last name however it is qualified. A
    name bound by plain or annotated assignment to a route's callee --
    `PassOver = pytest.skip.Exception`, `excuse = pytest.xfail` -- is reached
    by that name, and a name bound to one of those is too, so the bindings are
    read again until they add nothing. Like the rest of this reader the
    resolution is blind to scope, which over-includes rather than misses.
    """
    spellings: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            spellings |= {alias.asname for alias in node.names
                          if alias.asname and alias.name in SKIP_ROUTES}
    bindings = _bindings(tree)
    while True:
        bound = {name for name, value in bindings
                 if name not in spellings
                 and _is_skip_call(value, frozenset(spellings))}
        if not bound:
            return frozenset(spellings)
        spellings |= bound


def _strings_in(node: ast.expr, bound: dict[str, list[str]]) -> list[str]:
    """The string literals in `node`, f-strings included, and the strings
    `bound` says each name in it carries."""
    pieces = []
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            pieces.append(child.value)
        elif isinstance(child, ast.Name):
            pieces += bound.get(child.id, [])
    return pieces


def _bound_strings(tree: ast.Module) -> dict[str, list[str]]:
    """The strings each name `tree` binds by plain or annotated assignment
    carries, read out of the value bound to it the way `_stated` reads a
    skip's argument.

    A value naming another bound name carries that name's strings as well --
    `WHY = REASON` carries whatever `REASON` was bound to -- so the bindings
    are read again until they add nothing. A value is read whole, so a name
    bound to an expression over a larger structure carries that structure's
    strings, and a name bound more than once carries the strings of every
    value bound to it, wherever in the module: blind to scope, as
    `_skip_spellings` is, and over-including for the same reason.
    """
    carried: dict[str, list[str]] = {}
    bindings = _bindings(tree)
    while True:
        added = False
        for name, value in bindings:
            held = carried.setdefault(name, [])
            for piece in _strings_in(value, carried):
                if piece not in held:
                    held.append(piece)
                    added = True
        if not added:
            return carried


def _stated(call: ast.Call, bound: dict[str, list[str]]) -> str:
    """The text of a skip call's reason: the string literals in its arguments,
    f-strings included, and the strings carried by each name in them that the
    module binds, which `_bound_strings` resolved into `bound`.

    A reason no such binding resolves -- a function's parameter, another
    module's attribute, a value computed when the test runs -- contributes
    nothing beyond the literals written in it, so it reads as not about load,
    as it did before names were read at all. What this reader should do with
    such a reason is left for its own story. Reporting every one would redden
    calls tests/test_bookkeeping_self_route_budget.py and
    tests/test_self_routing_retry.py make to helpers of their own named
    `skip`, which this reader matches by name and whose arguments are a
    parameter or another module's attribute that no binding resolves.
    """
    return " ".join(
        piece
        for argument in [*call.args, *(keyword.value for keyword in call.keywords)]
        for piece in _strings_in(argument, bound))


def skips_and_excuses(source: str) -> list[str]:
    """The stated text of every skip or excused failure in `source`, by
    whichever of the routes above it is taken, under whatever name, and with
    its reason written at the call or held in a name the module bound."""
    tree = ast.parse(source)
    spellings = _skip_spellings(tree)
    bound = _bound_strings(tree)
    return [_stated(node, bound) for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and _is_skip_call(node.func, spellings)]


def load_skips(source: str) -> list[str]:
    """Those of them that skip or excuse for a reason about the machine."""
    return [stated for stated in skips_and_excuses(source)
            if any(word in stated.lower() for word in LOAD_VOCABULARY)]


MODULES_UNDER_TESTS = sorted(path.name for path in TESTS_DIR.glob("*.py")
                             if path.name != HELPER_FILE)


@pytest.mark.parametrize("module", MODULES_UNDER_TESTS)
def test_no_module_skips_for_a_machine_load_reason_of_its_own(module: str):
    source = (TESTS_DIR / module).read_text(encoding="utf-8")
    assert load_skips(source) == [], module


#: The reason every planted module below gives, which is the reason the route
#: in `tests/machine_load.py` exists to carry.
PLANTED_LOAD_REASON = "the machine was too loaded to finish in time"


def test_the_rule_reports_a_module_that_skips_for_load_directly():
    """The negative control for the absence above, constructed here.

    A module that reaches for `pytest.skip` itself, with the reason this story
    exists to route, is what the rule is looking for — and the same reader
    reports it, so a clean report over the real suite is the absence of such a
    skip rather than a reader that has stopped seeing them.
    """
    planted = ('import pytest\n\n\ndef test_it():\n'
               f'    pytest.skip({PLANTED_LOAD_REASON!r})\n')
    assert load_skips(planted) == [PLANTED_LOAD_REASON]


#: A module taking each route the reader recognises besides the `pytest.skip`
#: call above, each spelling by which a module can give a route a name of its
#: own, and each way the reader reads a reason the module holds in a name of
#: its own, each giving the planted reason where `{reason}` stands.
PLANTED_ROUTES = {
    "pytest.skip.Exception constructed":
        "import pytest\n\n\ndef test_it():\n"
        "    error = pytest.skip.Exception({reason})\n"
        "    raise error\n",
    "pytest.skip.Exception raised":
        "import pytest\n\n\ndef test_it():\n"
        "    raise pytest.skip.Exception({reason})\n",
    "a skip marker":
        "import pytest\n\n\n@pytest.mark.skip(reason={reason})\n"
        "def test_it():\n    pass\n",
    "a skipif marker":
        "import pytest\n\n\n@pytest.mark.skipif(True, reason={reason})\n"
        "def test_it():\n    pass\n",
    "an xfail marker":
        "import pytest\n\n\n@pytest.mark.xfail(reason={reason})\n"
        "def test_it():\n    pass\n",
    "a marker applied to the module":
        "import pytest\n\npytestmark = pytest.mark.skip(reason={reason})\n\n\n"
        "def test_it():\n    pass\n",
    "a marker applied to a parameter":
        "import pytest\n\n\n@pytest.mark.parametrize('value', [\n"
        "    pytest.param(1, marks=pytest.mark.xfail(reason={reason}))])\n"
        "def test_it(value):\n    pass\n",
    "a marker added at run time":
        "import pytest\n\n\ndef test_it(request):\n"
        "    request.node.add_marker(pytest.mark.xfail(reason={reason}))\n",
    "a marker imported by name":
        "from pytest import mark\n\n\n@mark.skipif(True, reason={reason})\n"
        "def test_it():\n    pass\n",
    "importorskip":
        "import pytest\n\n\ndef test_it():\n"
        "    pytest.importorskip('a_module_nobody_has', reason={reason})\n",
    "an xfail call":
        "import pytest\n\n\ndef test_it():\n    pytest.xfail({reason})\n",
    "an xfail imported by name":
        "from pytest import xfail\n\n\ndef test_it():\n    xfail({reason})\n",
    "unittest.skip":
        "import unittest\n\n\nclass Test(unittest.TestCase):\n"
        "    @unittest.skip({reason})\n"
        "    def test_it(self):\n        pass\n",
    "unittest.skipIf":
        "import unittest\n\n\nclass Test(unittest.TestCase):\n"
        "    @unittest.skipIf(True, {reason})\n"
        "    def test_it(self):\n        pass\n",
    "unittest.skipUnless":
        "import unittest\n\n\nclass Test(unittest.TestCase):\n"
        "    @unittest.skipUnless(False, {reason})\n"
        "    def test_it(self):\n        pass\n",
    "TestCase.skipTest":
        "import unittest\n\n\nclass Test(unittest.TestCase):\n"
        "    def test_it(self):\n        self.skipTest({reason})\n",
    "unittest.SkipTest raised":
        "import unittest\n\n\ndef test_it():\n"
        "    raise unittest.SkipTest({reason})\n",
    "Skipped imported from _pytest.outcomes and raised":
        "from _pytest.outcomes import Skipped\n\n\ndef test_it():\n"
        "    raise Skipped({reason})\n",
    "XFailed imported from _pytest.outcomes and raised":
        "from _pytest.outcomes import XFailed\n\n\ndef test_it():\n"
        "    raise XFailed({reason})\n",
    # A route under a name the module chose. None of these names is a route's
    # own, so each is reported only through `_skip_spellings`.
    "pytest.skip imported under another name":
        "from pytest import skip as pass_over\n\n\ndef test_it():\n"
        "    pass_over({reason})\n",
    "unittest.SkipTest imported under another name":
        "from unittest import SkipTest as NotRun\n\n\ndef test_it():\n"
        "    raise NotRun({reason})\n",
    "pytest.skip.Exception bound to a name and raised":
        "import pytest\n\nPassOver = pytest.skip.Exception\n\n\n"
        "def test_it():\n    raise PassOver({reason})\n",
    # A reason held in a name the module bound, with no literal at the call,
    # so each is reported with the planted reason only through
    # `_bound_strings`.
    "a pytest.skip reason held in a module constant":
        "import pytest\n\nREASON = {reason}\n\n\ndef test_it():\n"
        "    pytest.skip(REASON)\n",
    "a marker reason held in a module constant":
        "import pytest\n\nREASON = {reason}\n\n\n"
        "@pytest.mark.skipif(True, reason=REASON)\ndef test_it():\n    pass\n",
    "a reason held in a name bound to an annotated constant":
        "import pytest\n\nREASON: str = {reason}\nWHY = REASON\n\n\n"
        "def test_it():\n    pytest.skip(WHY)\n",
}


@pytest.mark.parametrize("route", sorted(PLANTED_ROUTES))
def test_the_rule_reports_a_module_that_skips_or_excuses_for_load_by_each_route(
        route: str):
    """The negative control for the absence above, one route at a time.

    Each planted module skips, or excuses a failure, for the planted reason by
    one route and no other, and the same reader the live suite is held to
    reports it -- so a clean report over the real suite is the absence of a
    load skip by that route rather than a reader that cannot see the route.
    """
    planted = PLANTED_ROUTES[route].replace("{reason}",
                                            repr(PLANTED_LOAD_REASON))
    reported_skips = load_skips(planted)
    assert len(reported_skips) == 1, (route, reported_skips)
    assert PLANTED_LOAD_REASON in reported_skips[0], (route, reported_skips)


def test_the_rule_sees_the_skips_the_suite_does_carry():
    """The other half the absence needs: the reader is not blind to skips.

    Several modules skip for reasons that are nothing to do with the machine —
    a filesystem that ignores permissions, a tool absent from PATH. The reader
    finds those, and the load filter is what leaves the list above empty.
    """
    stated = [reason for module in MODULES_UNDER_TESTS
              for reason in skips_and_excuses(
                  (TESTS_DIR / module).read_text(encoding="utf-8"))]
    assert stated, "no module under tests/ skips a test by any route at all"
    assert any(reason.strip() for reason in stated)


def test_the_helper_is_where_the_route_is_and_is_exempt_for_that_reason():
    """The exemption above is one file, and that file is the route.

    Stated as an assertion rather than as a comment: a rule that exempted a
    module which had stopped being the route would exempt nothing useful.
    """
    assert HELPER_FILE not in MODULES_UNDER_TESTS
    assert (TESTS_DIR / HELPER_FILE).is_file()
    assert machine_load.INCONCLUSIVE_PREFIX in str(
        machine_load.inconclusive_error("a reason"))


# --------------------------------------------------------------------------
# 3. Each converted site, shown reporting inconclusive
#
# Every case below constructs the miss rather than waiting for one: a command
# that backgrounds nothing, a pid file a redirect opened and nothing wrote
# into, a child whose source cannot announce, a session that never writes, and
# commands that sleep past the bound their landing half needs them to finish
# inside. `drain`'s deadline is not among them: it is the floor under a hang
# rather than a precondition, so reaching it fails, and
# `tests/test_pty_drain.py`'s never-exits case shows that.
# --------------------------------------------------------------------------


def reported(raised) -> str:
    """The reason carried by a raised inconclusive report."""
    stated = str(raised.value)
    assert INCONCLUSIVE_PREFIX in stated, stated
    return stated.split(INCONCLUSIVE_PREFIX, 1)[1]


def test_a_command_that_backgrounds_no_child_is_inconclusive(tmp_path):
    """The transport's process-group precondition, missed deliberately.

    A real command, really killed at a real bound — it just never backgrounds
    the child the group assertion is about, so the pid file it would have
    written is not there. That is what a machine too loaded to reach the
    command's first line produces, without needing a loaded machine.
    """
    command = transport_module.fixture_command(
        tmp_path / "commands", "backgrounds-nothing.sh",
        f"sleep {transport_module.LONGER_THAN_ANY_BOUND}\n")
    queue = outbox.queue_dir(tmp_path / "a-target")

    entry = transport_module.filed_through(
        queue, transport_module.transport_for(
            command, timeout=transport_module.KILL_BOUND_SECONDS))
    assert entry["state"] == outbox.PENDING

    with pytest.raises(pytest.skip.Exception) as raised:
        transport_module.spawned_child_pid(tmp_path / "child.pid")
    assert "backgrounded" in reported(raised)

    # The control the report needs: the same helper, against a pid file that
    # was written, hands back the pid. So the report above is the precondition
    # being missed rather than a helper that reports whatever it is given.
    recorded = tmp_path / "recorded.pid"
    recorded.write_text("4242\n", encoding="utf-8")
    assert transport_module.spawned_child_pid(recorded) == 4242


def test_a_pid_file_the_redirect_only_opened_is_inconclusive(tmp_path):
    """The other way the precondition is missed, which is the one that ended a
    run: the path is there and holds nothing.

    `echo $! >` creates and truncates the pid file before it writes into it, so
    a leader killed at the bound partway through that redirect leaves the path
    behind holding the empty string. Nothing says that to the transport's
    helper except this case: the absent-path case beside it leaves no path at
    all, and every other caller hands it a path a pid was written into. What it
    must do with an empty one is what it does with an absent one -- report that
    the child was never backgrounded -- because a pid is what the group
    assertion needs and there is none here either way.

    The path is read back afterwards to say which of the two states was driven:
    a helper changed to ask whether the path exists would find this one there
    and hand back whatever it read, and a `recorded_pid` changed to raise on
    the empty string would come out of here as a ValueError rather than as the
    report. Neither passes this case.
    """
    opened = tmp_path / "opened.pid"
    opened.write_text("", encoding="utf-8")

    with pytest.raises(pytest.skip.Exception) as raised:
        transport_module.spawned_child_pid(opened)
    reason = reported(raised)
    assert "backgrounded" in reason
    assert f"{transport_module.SPAWN_BOUND_SECONDS:g}s" in reason

    # The state this case is about, read back off the tree it drove against:
    # the path is there, and what it holds is nothing.
    assert opened.is_file()
    assert opened.read_text(encoding="utf-8") == ""

    # The control the report needs: the same helper, against a pid file that
    # was written, hands back the pid. So the report above is the precondition
    # being missed rather than a helper that reports whatever it is given.
    recorded = tmp_path / "recorded.pid"
    recorded.write_text("4242\n", encoding="utf-8")
    assert transport_module.spawned_child_pid(recorded) == 4242


@pytest.mark.parametrize("module", [query_module, fetch_module, item_module],
                         ids=lambda module: module.__name__)
def test_a_command_that_backgrounds_no_child_is_inconclusive_for_each_seam(
        module, tmp_path):
    """The same precondition, missed deliberately, at each seam whose kill
    case took the transport's form.

    Each module's `spawned_child_pid` is driven against a pid file nothing
    wrote, which is what a leader killed before it reached its first line
    leaves behind, and the report is required to name the spawn bound that
    module declares -- so a reader of a run that reported it is told which
    precondition the machine did not let happen. The fetch module borrows the
    query module's helper today, and it is driven as itself rather than
    through the module it borrows from: whatever it reaches the route through
    is what gets driven, so the borrowing is asserted here rather than
    described, and a helper of the fetch module's own would be held to the
    same report the moment it appeared.
    """
    with pytest.raises(pytest.skip.Exception) as raised:
        module.spawned_child_pid(tmp_path / "never-written.pid")
    reason = reported(raised)
    assert "backgrounded" in reason
    assert f"{module.SPAWN_BOUND_SECONDS:g}s" in reason

    # The control the report needs: the same helper, against a pid file that
    # was written, hands back the pid. So the report above is the precondition
    # being missed rather than a helper that reports whatever it is given.
    recorded = tmp_path / "recorded.pid"
    recorded.write_text("4242\n", encoding="utf-8")
    assert module.spawned_child_pid(recorded) == 4242


@pytest.mark.parametrize("module", [query_module, fetch_module, publish_module,
                                    push_module, transport_module, item_module],
                         ids=lambda module: module.__name__)
def test_a_kill_that_came_back_after_the_childs_sleep_is_inconclusive(module):
    """The other precondition of the pid-based kill cases, missed deliberately.

    Those cases decide "killed with the group" by the child's marker being
    absent, which means something only where the kill landed before the
    child's sleep could end. Each module's helper is driven as itself with a
    call that took exactly the sleep that module's kill case gives its child,
    which is what a machine that held the kill past it produces, and the
    report is required to name that sleep, so a reader of a run that reported
    it is told which precondition the machine did not let happen.

    The fetch, publish and push modules borrow the query module's helper and
    its sleep today, and each is driven as itself rather than through the
    module it borrows from: whatever it reaches the route through is what gets
    driven, so the borrowing is asserted here rather than described, and a
    helper of that module's own would be held to the same report the moment
    it appeared. The transport and item modules carry helpers of their own,
    judged against sleeps of their own, and are driven the same way.
    """
    sleep = module.CHILD_SLEEP_SECONDS
    with pytest.raises(pytest.skip.Exception) as raised:
        module.the_kill_landed_before_the_child_could_write(float(sleep))
    assert f"{sleep:g}s" in reported(raised)

    # The control the report needs: the same helper, handed a call that came
    # back inside the sleep, reports nothing. So the report above is the
    # precondition being missed rather than a helper that reports whatever it
    # is handed.
    assert module.the_kill_landed_before_the_child_could_write(sleep / 2) is None


def test_a_child_that_never_announces_itself_is_inconclusive():
    """The pty module's announce precondition, missed deliberately.

    A child whose source cannot announce, rather than a child that was too slow
    to: it exits at once, the read reaches end of file with no announcement,
    and the helper reports the same thing it would report for a child the
    machine never scheduled.
    """
    with pytest.raises(pytest.skip.Exception) as raised:
        pty_module.start_child("import sys\n\nsys.exit(3)\n")
    assert "never announced itself" in reported(raised)


def test_a_session_that_never_writes_is_inconclusive(tmp_path):
    """The wait for the session's artifact, missed deliberately.

    A real child process, really running, which writes nothing — so what the
    wait meets is the case a machine too slow to let the stub get as far as
    writing would produce.
    """
    artifact = tmp_path / "story-900.yaml"
    session = subprocess.Popen(
        [sys.executable, "-c", "import time\ntime.sleep(30)\n"])
    try:
        with pytest.raises(pytest.skip.Exception) as raised:
            plan_module.wait_for_the_session_to_write(artifact, deadline=1.0)
    finally:
        session.kill()
        session.wait(timeout=30)

    assert artifact.name in reported(raised)
    assert not artifact.exists()

    # The control: the same wait, against a path that is there, returns rather
    # than reporting — so the report above is the session's silence and not a
    # wait that reports whatever it is asked about.
    artifact.write_text("id: story-900\n", encoding="utf-8")
    assert plan_module.wait_for_the_session_to_write(
        artifact, deadline=1.0) == artifact


def test_a_sync_command_that_never_finishes_makes_the_landing_half_inconclusive(
        tmp_path):
    """The configured sync bound's landing half, missed deliberately.

    The command sleeps past the bound, so the entry comes back pending naming
    it — which is exactly the shape a machine too slow to spawn a shell inside
    the bound produces for a command that sleeps for nothing.
    """
    sweep = config_module.swept(tmp_path,
                                sleeps=config_module.SLEEPS_PAST_THE_BOUND)

    with pytest.raises(pytest.skip.Exception) as raised:
        config_module.entry_that_got_to_land(sweep, config_module.SYNC_TIMEOUT)
    assert str(config_module.SYNC_TIMEOUT) in reported(raised)


def test_a_query_command_that_never_answers_makes_the_heard_half_inconclusive(
        tmp_path):
    """The configured query bound's answering half, missed the same way."""
    answer = config_module.asked_what_is_filed(
        tmp_path, sleeps=config_module.QUERY_SLEEPS_PAST_THE_BOUND)

    with pytest.raises(pytest.skip.Exception) as raised:
        config_module.answer_that_got_to_be_heard(
            answer, config_module.FILED_QUERY_TIMEOUT)
    assert str(config_module.FILED_QUERY_TIMEOUT) in reported(raised)


def test_the_halves_beside_each_missed_precondition_cannot_skip(tmp_path):
    """A missed precondition takes no load-independent assertion with it.

    The two halves of each configured bound that do not depend on the machine
    are driven here in the same conditions that make their sibling report
    inconclusive above: the bound is still read off what the harness built, and
    a command sleeping past it is still killed. Neither can reach the helper,
    so neither can be skipped by the other's precondition.
    """
    built = config_module.swept(tmp_path / "built", run=False)
    assert built.transport.timeout == config_module.SYNC_TIMEOUT

    settings, problem = config_module.filed_query.resolve_settings(
        dict(config_module.VARYING))
    assert problem == ""
    assert settings.timeout == config_module.FILED_QUERY_TIMEOUT

    for name in ("test_sync_timeout_seconds_is_the_bound_a_sync_command_is_held_to",
                 "test_a_sync_command_sleeping_past_the_bound_is_killed_and_left_pending",
                 "test_filed_query_timeout_seconds_is_the_bound_a_query_is_held_to",
                 "test_a_query_command_sleeping_past_the_bound_is_killed_and_unanswered"):
        source = inspect.getsource(getattr(config_module, name))
        assert not reaches_the_helper(source), name


# --------------------------------------------------------------------------
# 3a. A configured-bound proof that is not about the bound runs under the
#     harness default
#
# The config module varies every key in every fixture, so a proof that spawns
# a fixture command inherits the tight timeout for that command unless it
# says otherwise. A proof that is about the bound wants that; a proof about
# which command ran, or how many entries were attempted, does not, and under
# the tight bound it is also asserting that this machine spawns a shell inside
# a few seconds — which is what went red on story-177's second attempt. The
# module's remedy is the `not_about_the_*_bound()` helper for each command,
# which hands the fixture the harness's own default. What is held here is
# that every proof of that shape takes one side or the other.
# --------------------------------------------------------------------------

#: Each way a test in the config module runs a fixture command, and for that
#: command the bound constant a proof about the bound names and the helper a
#: proof that is not about it passes. The runners and helpers are read off the
#: module as its own functions rather than spelled here; the constants are
#: names, checked below to exist on the module so the table cannot go on
#: naming a constant that was renamed away.
FIXTURE_COMMAND_RUNNERS = {
    config_module.swept.__name__:
        ("SYNC_TIMEOUT", config_module.not_about_the_sync_bound.__name__),
    f"{config_module.outbox_sweep.__name__}.{config_module.outbox_sweep.sweep.__name__}":
        ("SYNC_TIMEOUT", config_module.not_about_the_sync_bound.__name__),
    config_module.asked_what_is_filed.__name__:
        ("FILED_QUERY_TIMEOUT", config_module.not_about_the_bound.__name__),
    config_module.published_from.__name__:
        ("ITEM_UPDATE_TIMEOUT", config_module.not_about_the_item_bound.__name__),
}

#: The one keyword by which `swept` is asked to build the transport and run
#: nothing, so a call carrying it spawns no command and is not held to this.
RUNS_NOTHING = ("run", False)


def _dotted(func: ast.expr) -> str | None:
    """`name` or `module.name` for a call's callee, and None for any other."""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return f"{func.value.id}.{func.attr}"
    return None


def _runs_nothing(call: ast.Call) -> bool:
    keyword_name, keyword_value = RUNS_NOTHING
    return any(keyword.arg == keyword_name
               and isinstance(keyword.value, ast.Constant)
               and keyword.value.value is keyword_value
               for keyword in call.keywords)


def fixture_commands_run_by(function: ast.FunctionDef) -> set[str]:
    """Which runners in the table `function` calls, ignoring a call that is
    asked to run nothing."""
    return {name for node in ast.walk(function)
            if isinstance(node, ast.Call)
            for name in [_dotted(node.func)]
            if name in FIXTURE_COMMAND_RUNNERS and not _runs_nothing(node)}


def _names_referenced(function: ast.FunctionDef) -> set[str]:
    return {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}


def _helpers_called(function: ast.FunctionDef) -> set[str]:
    return {name for node in ast.walk(function)
            if isinstance(node, ast.Call)
            for name in [_dotted(node.func)] if name}


def configured_bound_problems(source: str) -> list[str]:
    """Every test in `source` that runs a fixture command under a configured
    bound without being about that bound or configuring the default.

    A test is about the bound when its source names the bound constant for the
    command it runs; it configures the default when it calls the helper for
    that command. Either satisfies the rule. Every test that runs a fixture
    command is found by what it calls, so a fourth proof written in the
    inherited-bound shape is reported without being listed anywhere.
    """
    problems = []
    for function in ast.parse(source).body:
        if not isinstance(function, ast.FunctionDef) \
                or not function.name.startswith("test_"):
            continue
        referenced = _names_referenced(function)
        called = _helpers_called(function)
        for runner in sorted(fixture_commands_run_by(function)):
            bound, helper = FIXTURE_COMMAND_RUNNERS[runner]
            if bound not in referenced and helper not in called:
                problems.append(
                    f"{function.name} runs a fixture command through "
                    f"{runner} under the configured bound, and neither names "
                    f"{bound} nor passes {helper}()")
    return problems


def config_module_source() -> str:
    return Path(config_module.__file__).read_text(encoding="utf-8")


def test_every_bound_constant_the_table_names_is_one_the_module_declares():
    """The table names its constants as strings, and a string cannot be
    imported — so each is checked to be a number the module still declares,
    and the tight value rather than the default the helper hands out."""
    for bound, helper in FIXTURE_COMMAND_RUNNERS.values():
        assert isinstance(getattr(config_module, bound), (int, float)), bound
        handed = getattr(config_module, helper)()
        assert getattr(config_module, bound) not in handed.values(), bound


def test_every_configured_bound_proof_is_about_the_bound_or_runs_under_the_default():
    """The standing assertion, against the config module as it is."""
    assert configured_bound_problems(config_module_source()) == []


def test_the_rule_sees_a_test_behind_every_runner_in_the_table():
    """The companion the absence above needs: the scan is finding the tests
    that run fixture commands rather than finding nothing.

    Every runner in the table is reached by at least one test in the live
    module, and each of the two sides — a proof naming its bound, and a proof
    passing the helper — is in use. Either side having no member would mean
    the distinction had stopped being drawn.
    """
    tests = [function for function in ast.parse(config_module_source()).body
             if isinstance(function, ast.FunctionDef)
             and function.name.startswith("test_")]
    reached = set().union(*(fixture_commands_run_by(test) for test in tests))
    assert reached == set(FIXTURE_COMMAND_RUNNERS)

    about_the_bound = [test.name for test in tests
                       if fixture_commands_run_by(test)
                       and any(bound in _names_referenced(test)
                               for bound, _ in FIXTURE_COMMAND_RUNNERS.values())]
    under_the_default = [test.name for test in tests
                         if fixture_commands_run_by(test)
                         and any(helper in _helpers_called(test)
                                 for _, helper in FIXTURE_COMMAND_RUNNERS.values())]
    assert about_the_bound
    assert under_the_default
    assert not set(about_the_bound) & set(under_the_default)


def _proof_source(body: str, *, name: str = "test_it") -> str:
    return f"def {name}(tmp_path):\n{body}"


def test_the_rule_reports_a_proof_that_neither_names_its_bound_nor_configures_the_default():
    """The negative control, constructed for each runner in the table.

    A proof that spawns a fixture command and asserts nothing about the
    bound, in the shape the three proofs had before this rule existed, is
    reported naming the test, the runner, the constant and the helper.
    """
    for runner, (bound, helper) in FIXTURE_COMMAND_RUNNERS.items():
        planted = _proof_source(
            f"    result = {runner}(tmp_path)\n"
            f"    assert result\n", name="test_inherits_the_bound")
        problems = configured_bound_problems(planted)
        assert len(problems) == 1, problems
        for named in ("test_inherits_the_bound", runner, bound, f"{helper}()"):
            assert named in problems[0], (named, problems[0])


def test_the_rule_accepts_a_proof_on_either_side_and_a_call_that_runs_nothing():
    """The positive controls beside the negative one.

    The same reader is silent on a proof naming its bound, on a proof passing
    the helper — including the `fixture_config(**helper())` spelling the
    sweep-max-entries proof uses — and on a `swept` asked to build the
    transport and run nothing, so the empty report above is the rule being
    satisfied rather than a reader that reports nothing.
    """
    for runner, (bound, helper) in FIXTURE_COMMAND_RUNNERS.items():
        names_its_bound = _proof_source(
            f"    result = {runner}(tmp_path)\n"
            f"    assert str({bound}) in result.reason\n")
        assert configured_bound_problems(names_its_bound) == []

        passes_the_helper = _proof_source(
            f"    result = {runner}(tmp_path, **{helper}())\n"
            f"    assert result\n")
        assert configured_bound_problems(passes_the_helper) == []

        through_the_config = _proof_source(
            f"    values = fixture_config(**{helper}())\n"
            f"    result = {runner}(tmp_path, values)\n"
            f"    assert result\n")
        assert configured_bound_problems(through_the_config) == []

    keyword_name, keyword_value = RUNS_NOTHING
    builds_only = _proof_source(
        f"    built = {config_module.swept.__name__}"
        f"(tmp_path, {keyword_name}={keyword_value!r})\n"
        f"    assert built.transport\n")
    assert configured_bound_problems(builds_only) == []
    # And a helper that is not a test is not what the rule is over: the
    # runners themselves live in the module and run nothing on their own.
    assert configured_bound_problems(
        f"def helper(tmp_path):\n"
        f"    return {config_module.swept.__name__}(tmp_path)\n") == []


#: Each helper, the orchestration module whose key it hands out, and the
#: module whose default it hands out at that key. The sync default lives on
#: the transport rather than on the sweep module, which is where the sweep
#: itself falls back to when the key is absent.
NOT_ABOUT_THE_BOUND_HELPERS = [
    (config_module.not_about_the_sync_bound, config_module.outbox_sweep,
     config_module.command_transport),
    (config_module.not_about_the_bound, config_module.filed_query,
     config_module.filed_query),
    (config_module.not_about_the_item_bound, config_module.item_update,
     config_module.item_update),
]


@pytest.mark.parametrize("helper, keyed_by, defaulted_by",
                         NOT_ABOUT_THE_BOUND_HELPERS,
                         ids=lambda value: value.__name__)
def test_each_not_about_the_bound_helper_hands_the_fixture_exactly_the_harness_default(
        helper, keyed_by, defaulted_by):
    """What each helper returns is one key, the one the orchestration module
    reads, at the value the harness falls back to — read off the orchestration
    modules rather than restated, so a helper cannot drift into a bound of the
    test module's own."""
    handed = helper()
    assert list(handed) == [keyed_by.TIMEOUT_KEY]
    assert handed[keyed_by.TIMEOUT_KEY] == defaulted_by.DEFAULT_TIMEOUT_SECONDS
    # The control the equality needs: the default is not the tight value the
    # fixture varies the key to — compared as numbers, since the fixture
    # writes its values as text — so the helper is a departure from the
    # fixture rather than a restatement of it.
    assert float(handed[keyed_by.TIMEOUT_KEY]) != \
        float(config_module.VARYING[keyed_by.TIMEOUT_KEY])


def test_the_helper_table_covers_every_runner_in_the_rule():
    """The two tables agree: every helper the rule accepts is one whose
    return is checked above, and no helper is checked that the rule does not
    accept."""
    accepted = {helper for _, helper in FIXTURE_COMMAND_RUNNERS.values()}
    checked = {helper.__name__ for helper, _, _ in NOT_ABOUT_THE_BOUND_HELPERS}
    assert accepted == checked


# --------------------------------------------------------------------------
# 3b. No proof node may report inconclusive
#
# The config module's account of why a bound is made irrelevant rather than
# widened rests on this: the pristine-copy control asserts that every node in
# KEY_PROOFS *passed*, so a proof node that reported inconclusive would turn
# that control red on a loaded machine. The rule in 3a does not hold it — a
# proof node rewritten to route through `entry_that_got_to_land` names its
# bound and so satisfies 3a — and `reaches_the_helper` does not see it either,
# since the `machine_load.inconclusive` call sits inside those two routes
# rather than in their callers. So it is held here, over every proof node, by
# name of the routes the config module itself declares.
# --------------------------------------------------------------------------

#: The config module's own inconclusive routes, read off it as names so a
#: renamed route cannot leave this looking for the old spelling.
CONFIG_MODULE_ROUTES = (config_module.entry_that_got_to_land.__name__,
                        config_module.answer_that_got_to_be_heard.__name__)


def reaches_an_inconclusive_route(source: str) -> bool:
    """Whether `source` can report inconclusive, through the shared helper or
    either of the config module's own routes to it."""
    return (reaches_the_helper(source)
            or any(f"{route}(" in source for route in CONFIG_MODULE_ROUTES))


def proof_node_sources() -> dict[str, str]:
    return {proof.node: inspect.getsource(getattr(config_module, proof.node))
            for proof in config_module.KEY_PROOFS.values()}


def test_no_proof_node_reaches_an_inconclusive_route():
    """The standing assertion: every node the pristine control requires to
    have passed has no route by which it could report anything else."""
    for node, source in sorted(proof_node_sources().items()):
        assert not reaches_an_inconclusive_route(source), node


def test_the_proof_node_reader_finds_every_node():
    """The positive control the absence above needs: the sources read are
    one per proof in the table, and the table is not empty."""
    sources = proof_node_sources()
    assert len(sources) == len(config_module.KEY_PROOFS)
    assert sources
    assert all(source.lstrip().startswith(("def ", "@"))
               for source in sources.values())


def test_the_proof_node_reader_reports_a_node_routed_through_either_route():
    """The negative control: a proof node rewritten in the shape the previous
    ARCHITECTURE.md paragraph prescribed — the sync-command proof routed
    through `entry_that_got_to_land` with its bound — is reported, as is one
    routed through `answer_that_got_to_be_heard`, and one reaching the shared
    helper directly. The source that does none is not, so the report is
    about the route rather than about any proof node."""
    for route, bound in zip(CONFIG_MODULE_ROUTES,
                            ("SYNC_TIMEOUT", "FILED_QUERY_TIMEOUT")):
        routed = _proof_source(
            f"    result = {route}({config_module.swept.__name__}"
            f"(tmp_path), {bound})\n"
            f"    assert result\n")
        assert reaches_an_inconclusive_route(routed), route
    assert reaches_an_inconclusive_route(_proof_source(
        f"    {machine_load.__name__}.inconclusive('loaded')\n"))
    assert not reaches_an_inconclusive_route(_proof_source(
        f"    result = {config_module.swept.__name__}(tmp_path)\n"
        f"    assert result\n"))


# --------------------------------------------------------------------------
# 4. The ceiling, over suites this module builds and runs
#
# The nested suites install the shipped hooks from the one statement of them in
# `tests/machine_load.py`, by the same call `tests/conftest.py` makes, so what
# these runs demonstrate is the shipped ceiling rather than a restatement of
# it, and a hook added to that statement reaches them without this changing.
# --------------------------------------------------------------------------

NESTED_CONFTEST = f"""\
import sys

sys.path.insert(0, {str(TESTS_DIR)!r})

import {machine_load.__name__}

{machine_load.__name__}.{machine_load.install_the_ceiling.__name__}(globals())
"""


def reason_for(ordinal: int) -> str:
    return (f"precondition number {ordinal} that this constructed suite "
            f"could not meet")


def build_suite(directory: Path, *, inconclusive: int = 0,
                declared_skips: int = 0, passing: int = 1) -> Path:
    """A runnable suite carrying exactly the results asked for."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "conftest.py").write_text(NESTED_CONFTEST, encoding="utf-8")

    lines = ["import pytest", "", "import machine_load", "", ""]
    for ordinal in range(inconclusive):
        lines += [f"def test_a_precondition_that_was_missed_{ordinal}():",
                  f"    machine_load.inconclusive({reason_for(ordinal)!r})",
                  "", ""]
    for ordinal in range(declared_skips):
        lines += ['@pytest.mark.skip(reason="declared, and nothing to do with '
                  'the machine")',
                  f"def test_suppressed_by_a_declared_marker_{ordinal}():",
                  "    assert True", "", ""]
    for ordinal in range(passing):
        lines += [f"def test_that_passes_{ordinal}():", "    assert True",
                  "", ""]
    (directory / "test_generated.py").write_text("\n".join(lines),
                                                 encoding="utf-8")
    return directory


def run_suite(directory: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         str(directory), *extra],
        cwd=directory.parent, capture_output=True, text=True)


def output_of(result: subprocess.CompletedProcess) -> str:
    return result.stdout + result.stderr


def test_a_run_at_the_ceiling_exits_zero(tmp_path):
    """The not-firing half. A run that reported inconclusive results up to the
    ceiling still proved everything else it ran, and passes."""
    suite = build_suite(tmp_path / "at-the-ceiling",
                        inconclusive=MAX_INCONCLUSIVE, passing=2)
    result = run_suite(suite)

    printed = output_of(result)
    assert result.returncode == 0, printed
    # And the results were reported rather than never produced, so the zero is
    # a run that reported up to the ceiling rather than a run that reported
    # nothing at all.
    assert f"{MAX_INCONCLUSIVE} skipped" in printed, printed


def test_a_run_past_the_ceiling_exits_non_zero_naming_each_result(tmp_path):
    """The firing half, and what it has to say when it fires.

    Non-zero is not enough on its own: a reader of a red run needs to know
    which tests were inconclusive and why, or the ceiling is a bare number
    telling them to run it again.
    """
    past = MAX_INCONCLUSIVE + 1
    suite = build_suite(tmp_path / "past-the-ceiling", inconclusive=past,
                        passing=2)
    result = run_suite(suite)
    printed = output_of(result)

    assert result.returncode != 0, printed
    # Red although nothing failed: the verdict came from the ceiling rather
    # than from a test that went wrong, which is the whole of what it adds.
    assert "failed" not in printed, printed
    assert "passed" in printed, printed
    for ordinal in range(past):
        assert f"test_a_precondition_that_was_missed_{ordinal}" in printed
        assert reason_for(ordinal) in printed


def test_the_two_runs_differ_only_in_how_many_were_inconclusive(tmp_path):
    """The control the pair above needs.

    Both suites are built by the same generator and run by the same command,
    so the verdict that differs between them is the count and nothing else.
    """
    at = build_suite(tmp_path / "at", inconclusive=MAX_INCONCLUSIVE, passing=2)
    past = build_suite(tmp_path / "past", inconclusive=MAX_INCONCLUSIVE + 1,
                       passing=2)

    assert (at / "conftest.py").read_text(encoding="utf-8") == \
        (past / "conftest.py").read_text(encoding="utf-8")
    assert run_suite(at).returncode == 0
    assert run_suite(past).returncode != 0


def test_a_declared_skip_does_not_spend_the_ceiling(tmp_path):
    """A run carrying both kinds: declared markers and inconclusive results.

    The declared skips outnumber the ceiling on their own. They are skips a
    human wrote down for a reason that is not the machine, and counting them
    would make the ceiling a bound on skipping rather than on what this story
    is about. Their stated reason mentions the machine even so, because what
    the count is decided on is the prefix the helper writes rather than the
    wording of a reason anybody can choose.
    """
    suite = build_suite(tmp_path / "both-kinds",
                        declared_skips=MAX_INCONCLUSIVE + 2,
                        inconclusive=MAX_INCONCLUSIVE, passing=1)
    result = run_suite(suite)
    printed = output_of(result)

    assert result.returncode == 0, printed
    assert "test_suppressed_by_a_declared_marker_0" not in printed
    # And the same suite with one more of the kind that *does* count is red,
    # so the pass above is the markers being ignored rather than the ceiling
    # having stopped looking.
    louder = build_suite(tmp_path / "both-kinds-louder",
                         declared_skips=MAX_INCONCLUSIVE + 2,
                         inconclusive=MAX_INCONCLUSIVE + 1, passing=1)
    assert run_suite(louder).returncode != 0


def test_the_ceiling_is_decided_once_on_the_controller(tmp_path):
    """Under xdist, over every worker's reports, and reported once.

    The suite this repository runs is sharded across workers. A count read per
    worker would be a looser ceiling than the one declared — each worker seeing
    only its own shard — and would report once per worker if it fired at all.
    """
    past = MAX_INCONCLUSIVE + 1
    suite = build_suite(tmp_path / "sharded", inconclusive=past, passing=4)
    result = run_suite(suite, "-n", "2")
    printed = output_of(result)

    assert result.returncode != 0, printed
    assert printed.count("inconclusive results, more than the") == 1, printed
    for ordinal in range(past):
        assert reason_for(ordinal) in printed
