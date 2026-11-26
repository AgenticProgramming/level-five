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
    spelling, so a clean report is the absence of a load skip rather than a
    reader that has stopped seeing skips at all.

  * **the ceiling, firing and not firing.** Suites this module writes under
    `tmp_path` and runs as nested pytest processes, installing the shipped
    hooks from the one statement of them in `tests/machine_load.py`, by the
    same call `tests/conftest.py` makes. A run past `MAX_INCONCLUSIVE` exits
    non-zero and names each inconclusive test and its reason; a run carrying
    declared `skip` markers alongside inconclusive results spends the ceiling
    on the latter only; and the firing run repeated under xdist reports once,
    from the controller, over every worker's reports.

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
from machine_load import MAX_INCONCLUSIVE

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
    # A reset time handed to a fake capacity stop, set from the real clock as
    # the stop is built and compared against it when the run, handed no clock,
    # decides whether to wait in place. A reset already past at that decision
    # is no reset, so the run asked to wait in place does so only where the
    # machine reaches the decision within INSIDE_THE_BOUND seconds of building
    # the stop: a dependence on the machine's speed this module does not
    # report through the helper.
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
    # The real clock is read by the stop fake when it is handed no moment to
    # count from, and by the one test showing which clock the decision reads;
    # every other stop carries no reset time or is set against the fixed
    # clock. In that test, a reset set from the real clock for a run handed
    # the fixed one lies years beyond the bound however long the machine
    # takes. The run it hands no clock, to show the default is the wall clock,
    # carries the precondition this kind names: a reset already past at the
    # decision is no reset, so a run that stopped once the offset had elapsed
    # never reached the question and is reported through the helper.
    "test_capacity_pause.py": CARRIES_PRECONDITIONS,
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
    # A command whose child is told to sleep far past any test, stopped with
    # its tree, and its output read to the end under a limit that only stops
    # a tree the stop never ended from holding up the suite: a stopped tree
    # closes the pipe at once on a machine of any speed. The control stops
    # the command alone and waits a second on the same read, expecting the
    # limit to pass, which it does however loaded the machine is, because the
    # child still holding the pipe sleeps far longer than any machine is slow.
    # On Windows the declared taskkill fallback is run against such a tree
    # under the same limit, which only stops a taskkill that never returns,
    # and the tree's output is read to the end the same way. So is the output
    # of a command whose child was started before its job assignment, stopped
    # whole; its control stops the same command with only its job terminated
    # and waits a second on the same read, expecting the limit to pass, for
    # the reason the first control does.
    # The child's sleep is read as a clock, so this is not a limit on a hang
    # alone, and neither half reports a precondition.
    "test_a_timed_out_command_is_stopped_with_everything_it_started.py":
        BOUNDS_ONLY_SLOWNESS,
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
    "test_runs_of_one_repository_run_their_suites_side_by_side.py":
        CARRIES_PRECONDITIONS,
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
    # A child process holding a lock, told to end by closing its input or
    # killed, and waited for under a limit that only stops one that never ends:
    # a holder told to end, or killed, ends at once on a machine of any speed.
    # That the holder holds the lock before anything is asked of it is read
    # off the line it prints, which is waited for without a limit.
    "test_a_story_is_not_run_twice_at_once.py": ONLY_STOPS_A_HANG,
    # The one command run for real, the part of the Linux hold that waits for
    # the harness process, waited for under a limit that only stops one that
    # never ends, once the process it waits for has been killed.
    "test_a_long_command_keeps_the_machine_awake.py": ONLY_STOPS_A_HANG,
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
    # naming the bound in the answer's reason. The harness default is a bound
    # the harness ships, not a window the test chose on the machine.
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
