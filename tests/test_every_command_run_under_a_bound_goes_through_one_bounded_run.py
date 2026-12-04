"""The commands the harness runs for a target, the git commands it sends to a
remote and the runner's version question go through one bounded run, and no
module but the platform layer's `process_tree` reaches `process_tree.start` or
`process_tree.stop`.

Outside the bounded run the harness runs these under a time limit, each
Windows' own and neither a target's command nor one sent to a remote:
`mklink`, which `directory_link._make_junction` runs once, under its own
`MKLINK_SECONDS`, to make a link where making the junction directly is not
available, started through `subprocess.run`; and the Windows stop's
`taskkill`, which `process_tree._taskkill` starts as a plain
`subprocess.Popen` and waits on only through `process_tree.wait_or_end` under
`TASKKILL_SECONDS`. Neither is started through `process_tree.start`, so
nothing this module holds is about them.

The harness runs several commands under a time limit: git commands sent to a
remote, the test runner asked for its version, the outbox's filing command,
the filed query and the item update. Each used to carry its own copy of the
start, the wait, the kill at the bound and the reap, and on Windows a copy that
kept its output in a scratch directory crashed when it tried to remove a file a
dying process still held. Now one function, `process_tree.run_bounded`, does
all of that, and it is the only caller of `process_tree.start` and
`process_tree.stop`. This module holds that over the shipped source, which is
its subject: no module under `orchestration/`, `scripts/` or `hooks/` other
than `process_tree` itself reaches `start` or `stop`. An agent is started and
stopped by `start_agent` and `stop_agent`, which keep its streamed output and
its grace period, and reaching those is not a start or stop of a command.

What counts as reaching them is any reference, not only a call. A member
handed on as a callback -- given to `functools.partial`, passed as a keyword,
bound to a name and called later -- starts or stops a command exactly as a
call does, only somewhere else, so a scan that read calls alone would pass a
module that hands `stop` to whatever kills its command. Every way a module can
name the members is read: through the module under its own name or another,
imported by name with or without an alias, bound to a name (and that name to
another), fetched with `getattr`, imported by `importlib.import_module`, or
brought in by `from process_tree import *`. The names a module reaches
`process_tree` and its members by are resolved by the readers
`tests/test_no_test_bounds_the_machine.py` already uses for clocks and
runners, and the modules read are the ones
`tests/test_each_os_difference_is_decided_in_the_platform_layer.py` reads.

Every absence asserted here sits beside its control. Each route is shown
reported when planted beside a module that goes through the bounded run, and
that same module without it is reported for nothing. `process_tree`'s own
source is reported once it is read as if it were not exempt, so the exemption
is what keeps the shipped tree green rather than a reader that sees nothing.
An agent's own pair is reported for nothing, beside the same source with the
agent's start rewritten to the command's, which is reported. And the scan
asserts that it found modules to read, among them the callers that moved onto
the bounded run, each of which is shown reaching it.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

import agent_runner
import git_process
import github_tracker
import gitlab_tracker
import process_tree
import suite_pass
import tracker
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    _imported_module,
    shipped_modules,
)
from test_no_test_bounds_the_machine import _bindings, _is_member, _reached

#: The module that may start and stop a command, and the members it may not
#: share, each read off the module itself rather than written out.
MODULE = process_tree.__name__
START = process_tree.start.__name__
STOP = process_tree.stop.__name__
STARTS_AND_STOPS = frozenset({START, STOP})
BOUNDED_RUN = process_tree.run_bounded.__name__
AGENT_START = process_tree.start_agent.__name__
AGENT_STOP = process_tree.stop_agent.__name__
AGENTS_OWN = frozenset({AGENT_START, AGENT_STOP})

#: The one module exempt from the rule, by the file it was imported from.
EXEMPT = Path(process_tree.__file__).resolve()

#: The modules whose time-limited command moved onto the bounded run. Since
#: story-290 the filing, query and item commands are started by one helper in
#: the tracker seam, `tracker.run_command`, rather than by their three modules
#: each, and every gh call the GitHub adapter makes goes through its `run_gh`.
#: Since story-293 every glab call the GitLab adapter makes goes through its
#: `run_glab` in the same way.
MOVED_CALLERS = (git_process, suite_pass, tracker, github_tracker, gitlab_tracker)


def _seeds(tree: ast.Module, members: set[str], module: str) -> list[ast.stmt]:
    """The imports `tree` performs without writing an import statement.

    Each is read as the import statement a module would otherwise have
    written, so the shared resolver resolves it -- and every name later bound
    to it -- as it resolves a written one: a name bound to
    `importlib.import_module` of the module is that module imported under the
    name; `from process_tree import *` is each member imported by name; and,
    in the module the members are defined in, its own definitions are how it
    reaches them, as an import of them is how any other module would.
    """
    seeds: list[ast.stmt] = []
    for name, value in _bindings(tree):
        if isinstance(value, ast.Call) and _imported_module(value) == MODULE:
            seeds.append(ast.Import(names=[ast.alias(name=MODULE, asname=name)]))
    starred = any(isinstance(node, ast.ImportFrom) and node.module == MODULE
                  and any(alias.name == "*" for alias in node.names)
                  for node in ast.walk(tree))
    defined = ({node.name for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
               if module == MODULE else set())
    named = sorted(members if starred else members & defined)
    if named:
        seeds.append(ast.ImportFrom(
            module=MODULE, level=0,
            names=[ast.alias(name=name, asname=None) for name in named]))
    return seeds


def references(source: str, members, *, module: str = "") -> list[tuple[int, str]]:
    """Every place `source` reaches one of `process_tree`'s `members`.

    Each is the line and the code found there. `module` is the name the
    source is read as, which matters only where it is `process_tree`'s own:
    there the module's own definitions of the members are references to them.
    """
    tree = ast.parse(source)
    members = set(members)
    seeded = ast.Module(body=[*_seeds(tree, members, module), *tree.body],
                        type_ignores=[])
    modules, names = _reached(seeded, MODULE, members)
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == MODULE:
            found += [(node.lineno, f"from {MODULE} import {alias.name}")
                      for alias in node.names
                      if alias.name in members or alias.name == "*"]
        elif isinstance(node, ast.Attribute) and _is_member(
                node, modules, members, set()):
            found.append((node.lineno, ast.unparse(node)))
        elif (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
              and node.id in names):
            found.append((node.lineno, node.id))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "getattr" and len(node.args) >= 2
              and isinstance(node.args[0], ast.Name)
              and node.args[0].id in modules
              and isinstance(node.args[1], ast.Constant)
              and node.args[1].value in members):
            found.append((node.lineno, ast.unparse(node)))
    return found


def starts_or_stops(source: str, *, module: str = "") -> list[tuple[int, str]]:
    """Every place `source` reaches `process_tree.start` or `process_tree.stop`."""
    return references(source, STARTS_AND_STOPS, module=module)


def problems(modules, exempt) -> list[str]:
    """Every start or stop reached in a module of `modules` not in `exempt`."""
    found = []
    for path in modules:
        if path in exempt:
            continue
        for line, code in starts_or_stops(path.read_text(encoding="utf-8"),
                                          module=path.stem):
            found.append(f"{path.relative_to(HARNESS_ROOT).as_posix()}:{line} "
                         f"reaches {code}")
    return found


def scanned() -> list[Path]:
    """The shipped modules the rule covers, asserted to be something to read.

    Not empty, holding the exempt module -- so the exemption names a file the
    scan covers -- and holding every caller that moved onto the bounded run.
    """
    modules = shipped_modules()
    assert modules, "the scan found no module to read"
    assert EXEMPT in modules, EXEMPT
    for caller in MOVED_CALLERS:
        assert Path(caller.__file__).resolve() in modules, caller.__file__
    return modules


# --------------------------------------------------------------------------
# The shipped tree
# --------------------------------------------------------------------------


def test_no_module_but_process_tree_starts_or_stops_a_command_through_start_or_stop():
    assert problems(scanned(), {EXEMPT}) == []


def test_process_tree_s_own_start_and_stop_are_reported_once_it_is_not_exempt():
    # The control for the exemption above: the same scan over the same tree,
    # exempting nothing, reports the platform layer's own uses -- the bounded
    # run's start and stop among them -- and nothing anywhere else. So the
    # declared exemption is what keeps the tree green, and the reader sees the
    # one module that does start and stop commands.
    reported = problems(scanned(), set())
    assert reported
    exempt = EXEMPT.relative_to(HARNESS_ROOT).as_posix()
    assert all(line.startswith(f"{exempt}:") for line in reported), reported


def test_every_caller_that_moved_goes_through_the_bounded_run():
    scanned()
    for caller in MOVED_CALLERS:
        path = Path(caller.__file__).resolve()
        source = path.read_text(encoding="utf-8")
        assert references(source, {BOUNDED_RUN}, module=caller.__name__), path


def test_an_agent_s_own_start_and_stop_are_not_a_start_or_stop_of_a_command():
    path = Path(agent_runner.__file__).resolve()
    source = path.read_text(encoding="utf-8")
    # The agent's runner reaches the agent's own pair ...
    reached = {code.rsplit(".", 1)[-1] for _, code in
               references(source, AGENTS_OWN, module=agent_runner.__name__)}
    assert reached == set(AGENTS_OWN), reached
    # ... and that is not reported as a start or stop of a command.
    assert starts_or_stops(source, module=agent_runner.__name__) == []
    # The control for that absence: the same source with the agent's start
    # rewritten to the command's is reported, so the reader reads this module
    # and tells the two pairs apart rather than seeing nothing in it.
    planted = source.replace(f"{MODULE}.{AGENT_START}(", f"{MODULE}.{START}(")
    assert planted != source
    assert starts_or_stops(planted, module=agent_runner.__name__)


# --------------------------------------------------------------------------
# Controls: each route to start or stop, planted beside a module that goes
# through the bounded run, is reported; that module without it is not.
# --------------------------------------------------------------------------

#: A module whose time-limited command goes through the bounded run.
CLEAN = (
    "import {module}\n"
    "\n"
    "\n"
    "def run(argv, bound):\n"
    "    return {module}.{bounded}(argv, bound)\n"
)

#: Each route a module could take to `start` or `stop`, appended to `CLEAN`.
#: The route's last line is where it reaches the member, so a reader that
#: resolved the route reports that line.
ROUTES = {
    "start-called-through-the-module": "{module}.{start}(['x'])\n",
    "stop-called-through-the-module": "{module}.{stop}(process)\n",
    "the-module-imported-under-another-name":
        "import {module} as tree\ntree.{stop}(process)\n",
    "start-imported-by-name": "from {module} import {start}\n{start}(['x'])\n",
    "stop-imported-under-another-name":
        "from {module} import {stop} as end\nend(process)\n",
    "imported-inside-a-function":
        "def later(process):\n    from {module} import {stop}\n"
        "    {stop}(process)\n",
    "the-module-bound-to-a-name": "tree = {module}\ntree.{start}(['x'])\n",
    "a-member-bound-to-a-name-and-that-to-another":
        "begin = {module}.{start}\nagain = begin\nagain(['x'])\n",
    "handed-on-as-a-callback":
        "import functools\n"
        "on_expiry = functools.partial({module}.{stop}, process)\n",
    "passed-as-a-keyword": "watch(process, on_expiry={module}.{stop})\n",
    "fetched-by-getattr": "getattr({module}, '{start}')(['x'])\n",
    "the-module-imported-dynamically":
        "import importlib\nloaded = importlib.import_module('{module}')\n"
        "loaded.{stop}(process)\n",
    "every-name-imported": "from {module} import *\n{start}(['x'])\n",
}


def filled(template: str, **names: str) -> str:
    """`template` with the module and its members named as they are named."""
    return template.format(**{"module": MODULE, "start": START, "stop": STOP,
                              "bounded": BOUNDED_RUN, **names})


def test_a_module_that_goes_through_the_bounded_run_is_reported_for_nothing():
    # The absence each planted route below is the control for.
    clean = filled(CLEAN)
    assert references(clean, {BOUNDED_RUN})
    assert starts_or_stops(clean) == []


@pytest.mark.parametrize("route", sorted(ROUTES))
def test_each_route_to_start_or_stop_is_reported_beside_the_bounded_run(route):
    clean = filled(CLEAN)
    planted = clean + filled(ROUTES[route])
    reported = starts_or_stops(planted)
    assert reported, planted
    last = len(planted.splitlines())
    assert last in {line for line, _ in reported}, (planted, reported)


#: A module reaching the agent's own pair by every spelling the routes above
#: use for the command's, with the members to fill in named as placeholders.
REACHING_A_PAIR = (
    "from {module} import {first}, {second}\n"
    "import {module} as tree\n"
    "agent = {module}.{first}(['claude'])\n"
    "tree.{second}(agent, 3)\n"
    "{first}(['claude'])\n"
    "{second}(agent, 3)\n"
)


def test_an_agent_s_pair_is_reported_for_nothing_and_the_command_s_pair_is():
    agents = filled(CLEAN) + filled(REACHING_A_PAIR, first=AGENT_START,
                                    second=AGENT_STOP)
    assert starts_or_stops(agents) == []
    # The control: the identical module reaching the command's pair instead,
    # every line of it that names a member reported -- all but the line that
    # imports the module, which names none.
    commands = filled(CLEAN) + filled(REACHING_A_PAIR, first=START, second=STOP)
    reported = {line for line, _ in starts_or_stops(commands)}
    offset = len(filled(CLEAN).splitlines())
    naming = {offset + index for index, line in
              enumerate(REACHING_A_PAIR.splitlines(), start=1)
              if not line.startswith("import ")}
    assert reported == naming, reported
