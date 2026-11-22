"""Validation for #498: no test makes a file look unused to the operating
system's daily cleaner.

The suite builds every repository it tests in the temporary folder, and macOS
empties that folder once a day of every file whose creation time and last
access time are both more than three days old. A file a test stamped with a
past access time, or copied with the access time of a file in a checkout days
old, can be deleted between the moment the test writes it and the moment the
test reads it, and the test then fails for a reason that is not the code. So
the testing standard, `.harness/standards/testing.md`, says a test that needs a
file to look old sets its modification time alone, through the one helper in
`tests/conftest.py` that does that, and a test that copies a file copies it
through the coordinator's copy, which keeps the source's modification time and
gives the copy a current access time, or through a copy that takes new times.
This module is what makes that rule hold rather than merely be written down.

  * **the enumeration and its classification, in both directions.** Every
    module under `tests/` is read for the routes below, through its own
    imports and bindings, by the resolver
    `tests/test_no_test_bounds_the_machine.py` reads clocks and runners
    through. A module taking one that is not classified here reddens this, and
    so does a classification naming a module that no longer takes one.

  * **the routes, each with a planted control.** A module sets a file's times
    or copies them by naming `os.utime`, `shutil.copy2` or `shutil.copystat`,
    called or handed on; by calling `shutil.copytree` or `shutil.move` without
    handing it the coordinator's copy, `shutil.copyfile` or `shutil.copy`,
    since each copies by `shutil.copy2` unless told otherwise; or by asking a
    pathlib copy to preserve a file's metadata. The helper's own body is the
    one place `os.utime` may be named. Each route is planted, and each
    spelling the resolver reads is planted on at least one route, each in a
    module beside one that copies every way the rule allows, and the scan
    reports the first and not the second.

  * **what it cannot read.** A module it cannot parse is reported by name,
    and a directory holding no module is reported rather than passing for
    want of anything to read.

What it does not read is a program a module runs -- a child composed as a
string, or a command such as `touch` or `cp` -- since what is parsed is the
module's own code, as the search for limits on a child's wait in that other
module states of itself.
"""
from __future__ import annotations

import ast
import inspect
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

import conftest
import story_coordinator
from test_no_test_bounds_the_machine import _is_member, _reached

TESTS_DIR = Path(__file__).resolve().parent

#: The suite's one helper for making a file look old, as the module it lives
#: in and its own name there. Its body is the one place a file's times may be
#: set by `os.utime`.
HELPER_FILE = Path(conftest.__file__).name
HELPER_NAME = conftest.set_modification_time.__name__

#: The calls that set a file's times, or copy them from another file, whatever
#: they are handed: each as the module that holds it and its name there.
SETS_OR_COPIES_TIMES = (("os", "utime"), ("shutil", "copy2"),
                        ("shutil", "copystat"))

#: The keyword by which a copy of a tree, or a move, is handed the copy it
#: makes each file with.
COPY_FUNCTION = "copy_function"

#: The calls that copy files by `shutil.copy2`, and so copy their times,
#: unless they are handed another copy: each with the position its copy
#: takes when it is handed one positionally rather than by keyword, read off
#: the call's own signature.
DEFAULTS_TO_COPYING_TIMES = {
    ("shutil", name): list(inspect.signature(
        getattr(shutil, name)).parameters).index(COPY_FUNCTION)
    for name in ("copytree", "move")}

#: The copies those calls may be handed: the coordinator's, which keeps the
#: source's content, permission bits and modification time and gives the copy
#: a current access time, and the two in `shutil` whose copy takes new times.
ADMITTED_COPIES = (
    (story_coordinator.__name__,
     story_coordinator.copy_with_current_access_time.__name__),
    ("shutil", "copyfile"), ("shutil", "copy"))

#: pathlib's copies, which copy a file's times only when asked to preserve its
#: metadata, and the keyword they are asked by.
PATHLIB_COPIES = ("copy", "copy_into")
PRESERVE_METADATA = "preserve_metadata"


def _reaches(tree: ast.Module, routes) -> Callable[[ast.expr], bool]:
    """Whether an expression in `tree` reaches one of `routes`, however the
    module named it: its module imported under another name or bound to one,
    or the call imported by name, under an alias, or bound to a name -- read
    by the machine-load scan's resolver, which is blind to scope and so
    over-includes rather than misses."""
    spellings = []
    for module in sorted({module for module, _ in routes}):
        members = {name for owner, name in routes if owner == module}
        modules, names = _reached(tree, module, members)
        spellings.append((modules, members, names))
    return lambda node: any(_is_member(node, modules, members, names)
                            for modules, members, names in spellings)


def _helpers_body(tree: ast.Module, module: str) -> set[int]:
    """The nodes of the helper's own definition, where `tree` is the module the
    helper lives in; none anywhere else, so a function of the helper's name in
    another module is not the helper."""
    if module != HELPER_FILE:
        return set()
    return {id(node) for definition in ast.walk(tree)
            if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef))
            and definition.name == HELPER_NAME
            for node in ast.walk(definition)}


def _copy_handed(call: ast.Call, position: int) -> ast.expr | None:
    """The copy `call` is handed, by keyword or by position, or None."""
    for keyword in call.keywords:
        if keyword.arg == COPY_FUNCTION:
            return keyword.value
    return call.args[position] if len(call.args) > position else None


def _preserves_metadata(call: ast.Call) -> bool:
    """Whether a pathlib copy is asked to preserve the file's metadata: by
    anything handed for it but a plain False."""
    return (isinstance(call.func, ast.Attribute)
            and call.func.attr in PATHLIB_COPIES
            and any(keyword.arg == PRESERVE_METADATA
                    and not (isinstance(keyword.value, ast.Constant)
                             and keyword.value.value is False)
                    for keyword in call.keywords))


def routes_taken(source: str, module: str) -> list[str]:
    """Every place in `source`, the module named `module`, that sets a file's
    times or copies them by a route the rule does not allow, each as the
    code it is and the line it is on."""
    tree = ast.parse(source)
    exempt = _helpers_body(tree, module)
    sets_or_copies = _reaches(tree, SETS_OR_COPIES_TIMES)
    admitted = _reaches(tree, ADMITTED_COPIES)
    defaults = [(_reaches(tree, [route]), position)
                for route, position in DEFAULTS_TO_COPYING_TIMES.items()]
    found = []
    for node in ast.walk(tree):
        if id(node) in exempt:
            continue
        if (isinstance(node, (ast.Attribute, ast.Name))
                and isinstance(node.ctx, ast.Load) and sets_or_copies(node)):
            found.append(node)
        elif isinstance(node, ast.Call):
            for reaches, position in defaults:
                handed = _copy_handed(node, position)
                if reaches(node.func) and not (
                        handed is not None and admitted(handed)
                        and not sets_or_copies(handed)):
                    found.append(node)
            if _preserves_metadata(node):
                found.append(node)
    return [f"{ast.unparse(node)} at line {node.lineno}"
            for node in sorted(found, key=lambda node: (node.lineno,
                                                        node.col_offset))]


#: What the scan finds a module doing, in the words a report about it uses.
SCANNED_FOR = ("sets a file's times, or copies them, by a route other than "
               "the suite's helper or the coordinator's copy")


def scan_problems(directory: Path, classified) -> list[str]:
    """What stops `classified` from covering exactly the modules under
    `directory` that take a route, and anything the scan could not read.

    A function taking the directory and the classification as parameters, so
    the scan the live suite is held to is the one run over a directory with a
    violation planted in it.
    """
    modules = sorted(directory.glob("*.py"))
    if not modules:
        return [f"there is no module under {directory} to read"]
    problems, found = [], {}
    for path in modules:
        try:
            routes = routes_taken(path.read_text(encoding="utf-8"), path.name)
        except (SyntaxError, ValueError) as error:
            problems.append(f"{path.name} could not be parsed: {error}")
            continue
        if routes:
            found[path.name] = routes
    for name in sorted(set(found) - set(classified)):
        problems.append(f"{name} {SCANNED_FOR}, and is not classified: "
                        + "; ".join(found[name]))
    for name in sorted(set(classified) - set(found)):
        problems.append(f"{name} is classified and no longer {SCANNED_FOR}")
    return problems


#: Every module that takes a route, and why it may. Declared here rather than
#: inferred, so a module that starts setting or copying a file's times is one
#: whose reason a person had to write down.
CLASSIFICATION = {
    # Its subject is a copy's access time. It gives each source an access time
    # later than any copy could be made, by `os.utime`, so a time-keeping copy
    # carries one the coordinator's copy must not -- and no source it makes
    # looks unused, since that access time is in the future -- and it copies
    # that source with `shutil.copy2` as the control showing a time-keeping
    # copy carries it.
    "test_a_clone_gives_what_it_copies_a_current_access_time.py":
        "its subject is a copy's access time",
    # It refuses chosen writes to simulate a full disk. Its stand-in for
    # `shutil.move` refuses a move or hands the caller's own arguments,
    # copy function included, to the real one, so it chooses no copy of its
    # own and only passes on whatever the caller chose.
    "disk_faults.py":
        "it stands in for shutil.move and passes the caller's arguments on",
    # Its control puts back `shutil.copy2`, the copy a run's records went
    # through before they were written whole, to show the same fault leaves
    # part of a file under it. The files it copies are ones the test has just
    # written, so none of them has an access time that looks old.
    "test_a_run_record_is_never_left_half_written.py":
        "its control is shutil.copy2, the copy run records went through before",
}


def test_every_module_setting_or_copying_a_files_times_is_classified_and_every_classified_one_does():
    """The rule over the shipped suite, in both directions. The classified
    module is one the scan must find, so a scan that had stopped seeing the
    routes would redden this rather than pass it."""
    assert scan_problems(TESTS_DIR, CLASSIFICATION) == []


#: A module copying every way the rule allows: through the coordinator's copy
#: by each spelling, handed to a tree copy and a move by keyword and by
#: position, through the two copies that take new times, through a pathlib
#: copy that preserves nothing, and setting a modification time through the
#: helper.
ALLOWED = """\
import shutil

import conftest
import {coordinator}
from {coordinator} import {copy} as keeps_times

copy = {coordinator}.{copy}


def test_it(tmp_path):
    source, destination = tmp_path / "source", tmp_path / "destination"
    shutil.copytree(source, destination, copy_function={coordinator}.{copy})
    shutil.copytree(source, destination, symlinks=True,
                    copy_function=shutil.copyfile)
    shutil.copytree(source, destination, False, None, shutil.copy)
    shutil.move(source, destination, copy_function=keeps_times)
    shutil.move(source, destination, copy)
    {coordinator}.{copy}(source, destination)
    copy(source, destination)
    shutil.copyfile(source, destination)
    shutil.copy(source, destination)
    source.copy(destination)
    source.copy(destination, preserve_metadata=False)
    conftest.{helper}(source, 0)
""".format(coordinator=story_coordinator.__name__,
           copy=story_coordinator.copy_with_current_access_time.__name__,
           helper=HELPER_NAME)

#: A module taking one route the rule does not allow, by one of the spellings
#: the scan reads, none of which the module beside it takes; every route, and
#: every spelling, appears at least once.
PLANTED_ROUTES = {
    "os.utime":
        "import os\n\n\ndef test_it(tmp_path):\n"
        "    os.utime(tmp_path / 'f', (0, 0))\n",
    "os imported under another name":
        "import os as system\n\n\ndef test_it(tmp_path):\n"
        "    system.utime(tmp_path / 'f', (0, 0))\n",
    "os bound to a name":
        "import os\n\nsystem = os\n\n\ndef test_it(tmp_path):\n"
        "    system.utime(tmp_path / 'f', (0, 0))\n",
    "utime imported by name":
        "from os import utime\n\n\ndef test_it(tmp_path):\n"
        "    utime(tmp_path / 'f', (0, 0))\n",
    "utime imported under an alias":
        "from os import utime as stamp\n\n\ndef test_it(tmp_path):\n"
        "    stamp(tmp_path / 'f', (0, 0))\n",
    "utime bound to a name":
        "import os\n\nstamp = os.utime\n\n\ndef test_it(tmp_path):\n"
        "    stamp(tmp_path / 'f', (0, 0))\n",
    "utime handed on uncalled":
        "import os\n\n\ndef test_it(tmp_path):\n"
        "    list(map(os.utime, [tmp_path / 'f']))\n",
    "shutil.copy2":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.copy2(tmp_path / 'f', tmp_path / 'g')\n",
    "copy2 imported by name":
        "from shutil import copy2\n\n\ndef test_it(tmp_path):\n"
        "    copy2(tmp_path / 'f', tmp_path / 'g')\n",
    "shutil.copystat":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.copystat(tmp_path / 'f', tmp_path / 'g')\n",
    "shutil.copytree with the copy it uses by default":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.copytree(tmp_path / 'a', tmp_path / 'b')\n",
    "shutil.copytree handed copy2":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.copytree(tmp_path / 'a', tmp_path / 'b',\n"
        "                    copy_function=shutil.copy2)\n",
    "shutil.copytree handed a copy of the module's own":
        "import shutil\n\n\ndef keep(source, destination):\n    pass\n\n\n"
        "def test_it(tmp_path):\n"
        "    shutil.copytree(tmp_path / 'a', tmp_path / 'b', copy_function=keep)\n",
    "copytree imported under an alias":
        "from shutil import copytree as copy_a_tree\n\n\ndef test_it(tmp_path):\n"
        "    copy_a_tree(tmp_path / 'a', tmp_path / 'b')\n",
    "copytree bound to a name":
        "import shutil\n\ncopy_a_tree = shutil.copytree\n\n\n"
        "def test_it(tmp_path):\n"
        "    copy_a_tree(tmp_path / 'a', tmp_path / 'b')\n",
    "shutil.move with the copy it uses by default":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.move(tmp_path / 'a', tmp_path / 'b')\n",
    "shutil.move handed copy2 by position":
        "import shutil\n\n\ndef test_it(tmp_path):\n"
        "    shutil.move(tmp_path / 'a', tmp_path / 'b', shutil.copy2)\n",
    "a pathlib copy preserving metadata":
        "def test_it(tmp_path):\n"
        "    (tmp_path / 'f').copy(tmp_path / 'g', preserve_metadata=True)\n",
    "a pathlib copy into a directory preserving metadata":
        "def test_it(tmp_path):\n"
        "    (tmp_path / 'f').copy_into(tmp_path / 'd', preserve_metadata=True)\n",
}

PLANTED = "test_takes_a_route.py"
BESIDE_IT = "test_copies_as_the_rule_allows.py"


@pytest.mark.parametrize("route", sorted(PLANTED_ROUTES))
def test_the_scan_reports_a_module_taking_each_route(route, tmp_path):
    """The control for the rule over the shipped suite, one route at a time.

    The planted module is reported, unclassified, and nothing else is: the
    module beside it, which copies every way the rule allows, is not, so what
    is reported is the route rather than any copy. Classified, the planted
    module is reported no longer.
    """
    planted = tmp_path / "tests"
    planted.mkdir()
    (planted / PLANTED).write_text(PLANTED_ROUTES[route], encoding="utf-8")
    (planted / BESIDE_IT).write_text(ALLOWED, encoding="utf-8")

    problems = scan_problems(planted, {})
    assert len(problems) == 1, problems
    assert problems[0].startswith(
        f"{PLANTED} {SCANNED_FOR}, and is not classified: "), problems
    assert scan_problems(planted, {PLANTED: "planted"}) == []


def test_only_the_helpers_own_body_may_set_a_files_times():
    """The control for the helper's exemption: a module holding the helper and
    another function setting a file's times is reported for the other function
    alone, and the same source under another module's name, where the
    function of the helper's name is not the helper, is reported for both."""
    source = (f"import os\n\n\ndef {HELPER_NAME}(path, ns):\n"
              f"    os.utime(path, ns=(path.stat().st_atime_ns, ns))\n\n\n"
              f"def another(path):\n    os.utime(path, (0, 0))\n")

    assert routes_taken(source, HELPER_FILE) == ["os.utime at line 9"]
    assert routes_taken(source, PLANTED) == ["os.utime at line 5",
                                             "os.utime at line 9"]


def test_the_scan_reports_a_classification_for_a_module_that_takes_no_route(
        tmp_path):
    """The control for the other direction."""
    (tmp_path / BESIDE_IT).write_text(ALLOWED, encoding="utf-8")

    assert scan_problems(tmp_path, {BESIDE_IT: "retired"}) == [
        f"{BESIDE_IT} is classified and no longer {SCANNED_FOR}"]


def test_the_scan_fails_naming_a_module_it_cannot_parse(tmp_path):
    (tmp_path / "test_broken.py").write_text("def test_it(:\n", encoding="utf-8")
    (tmp_path / BESIDE_IT).write_text(ALLOWED, encoding="utf-8")

    problems = scan_problems(tmp_path, {})
    assert len(problems) == 1, problems
    assert problems[0].startswith("test_broken.py could not be parsed: "), problems


def test_the_scan_fails_finding_no_module_to_read(tmp_path):
    assert scan_problems(tmp_path, {}) == [
        f"there is no module under {tmp_path} to read"]
