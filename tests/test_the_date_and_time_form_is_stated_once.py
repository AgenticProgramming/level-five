"""Independent validation for story-319 (brief #710): the harness's local
date-and-time form is stated once.

Every line of events.log, every history record, the line opening each run of
the suite in its copy, an `l5-inspect` mark, an outbox entry and a mandate
block carry a moment written in one form, in local time. Before this story
that form was typed out in several places and parsed back in several more,
each by a call of its own, and their agreeing was a coincidence. The story
declares it in `orchestration/local_time.py`, with the one way a moment is
written in it and the one way such a text is read back, and every other place
goes through that module. Written from the story's acceptance criteria rather
than from the implementation:

  * **the module** — `written` gives the local date and time a moment names,
    in the form, to the second; `read` gives back the moment such a text
    names, and None for anything else, never raising; and the module imports
    nothing but the standard library, so nothing from orchestration/;
  * **one place** — no other source file in orchestration/, scripts/ or
    hooks/ formats or parses a time with the form, whether it spells the form
    out, names it — by the declaring module's own name for it or by one kept
    for it anywhere else — or restates it as a pattern for the time alone;
  * **the names kept** — each name the story keeps for the form, for the
    writer and for the reader is the module's own object, with no value or
    body of its own.

The form is read from the module and is never typed here. "Reports nothing" is
an absence, so the scan is shown, on a copy of a shipped module's source with
each planted in it, to report the ways it looks for: the form spelled out, a
name for the form handed to what formats or parses a time, and a pattern for
the time alone — one that matches in full the text the form gives and not that
text with its digits made letters, so a pattern taking any text is not one.
It is also shown to report the declaring module's own use of the form once
that module is read as if it were not the one declaring it.

Nothing here reads a clock.
"""
from __future__ import annotations

import ast
import functools
import re
import sys
import time
import warnings
from pathlib import Path

import pytest

import local_time
import outbox
import plan_mandate
import run_status
import story_coordinator

from test_coordinator_contract import _last_field_dropped, _separators_changed
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    ORCHESTRATION,
    _imported_module,
    _module_names,
    shipped_modules,
)

#: The form, from its declaration.
FORM = local_time.FORMAT

#: The module that declares it, which the scan exempts by being that module.
DECLARING = Path(local_time.__file__).resolve()

#: The name the declaring module gives the form, which every other name for it
#: is resolved from.
OWN_NAME = (local_time.__name__, "FORMAT")

#: The calls that format or parse a time with a form they are handed.
FORMATTING = frozenset({"strftime", "strptime", "format", "__format__"})

SPELLED = "spells the form out"
NAMED = "formats or parses a time with the form by a name for it"
PATTERN = "restates the form as a pattern"

#: A moment of this module's own, built from the local date and time it names.
FIELDS = (2026, 12, 11, 13, 42, 58)
MOMENT = time.mktime((*FIELDS, 0, 0, -1))

#: The text the form gives for that moment, and the same text with each digit
#: a letter. A pattern for the time alone matches the first in full and not
#: the second; a pattern that takes any text matches both.
SHOWN = local_time.written(MOMENT)
LETTERED = re.sub(r"[0-9]", "x", SHOWN)


# --------------------------------------------------------------------------
# Reading a source for the form
# --------------------------------------------------------------------------


def _called(node: ast.Call) -> str:
    func = node.func
    return (func.attr if isinstance(func, ast.Attribute)
            else func.id if isinstance(func, ast.Name) else "")


class Names:
    """Every name the form goes by across a set of sources: the declaring
    module's own, and each a source binds from a name for it — by assignment,
    or by importing it — as far as one binding leads to another.

    `kept` holds them as `(module, name)`, a module being a source's file
    stem, for the ones bound at a module's top level, which another module
    can reach. `local` holds, for each source, every name bound to the form
    anywhere in it.
    """

    def __init__(self, trees: dict[Path, ast.Module]):
        self.kept: set[tuple[str, str]] = {OWN_NAME}
        self.local: dict[Path, set[str]] = {path: set() for path in trees}
        self._modules = {path: _module_names(tree) for path, tree in trees.items()}
        grown = True
        while grown:
            grown = False
            for path, tree in trees.items():
                for node, names in self._bindings(path, tree):
                    for name in names - self.local[path]:
                        self.local[path].add(name)
                        grown = True
                    if node in tree.body:
                        for name in names:
                            if (path.stem, name) not in self.kept:
                                self.kept.add((path.stem, name))
                                grown = True

    def _bindings(self, path: Path, tree: ast.Module):
        """Each statement of `tree` binding names to the form, with those names."""
        for node in ast.walk(tree):
            names: set[str] = set()
            if isinstance(node, ast.ImportFrom) and node.module:
                names = {alias.asname or alias.name for alias in node.names
                         if (node.module, alias.name) in self.kept}
            elif isinstance(node, ast.Assign) and self.is_the_form(path, node.value):
                names = {target.id for target in node.targets
                         if isinstance(target, ast.Name)}
            elif (isinstance(node, ast.AnnAssign) and node.value is not None
                  and isinstance(node.target, ast.Name)
                  and self.is_the_form(path, node.value)):
                names = {node.target.id}
            if names:
                yield node, names

    def is_the_form(self, path: Path, node: ast.AST) -> bool:
        """Whether `node`, in the source at `path`, is the form: spelled out,
        or a name for it."""
        if isinstance(node, ast.Constant):
            return isinstance(node.value, str) and FORM in node.value
        return self.names_the_form(path, node)

    def names_the_form(self, path: Path, node: ast.AST) -> bool:
        """Whether `node`, in the source at `path`, is a name for the form."""
        if isinstance(node, ast.Name):
            return node.id in self.local[path]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module = self._modules[path].get(node.value.id)
            return module is not None and (module, node.attr) in self.kept
        return False


@functools.lru_cache(maxsize=None)
def restates_the_form(text: str) -> bool:
    """Whether `text`, compiled as a regular expression, is a pattern for the
    time alone: one that matches in full the text the form gives for this
    module's moment, and does not match that text with each digit a letter.
    A text that does not compile is no pattern. Kept per text, so each text
    the shipped sources hold is compiled once however many plants are read
    beside them."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            pattern = re.compile(text)
        except (re.error, OverflowError, RecursionError):
            return False
    return pattern.fullmatch(SHOWN) is not None and pattern.fullmatch(LETTERED) is None


def uses_of_the_form(path: Path, tree: ast.Module, names: Names) -> list[tuple[str, str]]:
    """Every place in `tree` that spells the form out, hands a name for it to
    what formats or parses a time, or restates it as a pattern for the time
    alone, each as its kind and its code."""
    found: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if FORM in node.value:
                found.append((SPELLED, repr(node.value)))
            elif restates_the_form(node.value):
                found.append((PATTERN, repr(node.value)))
        elif isinstance(node, ast.Call) and _called(node) in FORMATTING:
            handed = [*node.args, *(keyword.value for keyword in node.keywords)]
            if any(names.names_the_form(path, one) for one in handed):
                found.append((NAMED, ast.unparse(node)))
        elif isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            if any(names.names_the_form(path, one) for one in ast.walk(node.format_spec)):
                found.append((NAMED, ast.unparse(node)))
    return found


def shipped_sources() -> dict[Path, str]:
    """Every Python source in orchestration/, scripts/ and hooks/, by path."""
    return {path.resolve(): path.read_text(encoding="utf-8")
            for path in shipped_modules()}


def problems(sources: dict[Path, str], declaring: Path | None = DECLARING) -> list[str]:
    """Every use of the form in `sources` outside the module declaring it."""
    trees = {path: ast.parse(source) for path, source in sources.items()}
    names = Names(trees)
    found = []
    for path, tree in trees.items():
        if path == declaring:
            continue
        for kind, code in uses_of_the_form(path, tree, names):
            found.append(f"{path.relative_to(HARNESS_ROOT).as_posix()} {kind}: {code}")
    return found


# --------------------------------------------------------------------------
# One place
# --------------------------------------------------------------------------


def test_no_source_but_the_declaring_module_formats_or_parses_a_time_with_the_form():
    """The sources are `shipped_modules`', which the platform layer's scan
    holds to the rule's three directories. The declaring module is among them,
    and the scan sees its use of the form once it is read as if it were not
    the one declaring it, so there is something here the scan can report."""
    sources = shipped_sources()
    assert DECLARING in sources and len(sources) > 1
    assert problems(sources, declaring=None)

    assert problems(sources) == []


def test_the_declaring_module_is_exempt_by_being_the_one_that_declares_it():
    """The declaring module read as if no module declared the form: its own
    statement of the form, and its writing and reading with it, are each
    reported. So the scan sees the way the form is used, and the shipped tree
    is clean because no other file uses it that way, not because nothing can
    be seen."""
    reported = problems(shipped_sources(), declaring=None)

    declaring = DECLARING.relative_to(HARNESS_ROOT).as_posix()
    assert reported
    assert all(line.startswith(f"{declaring} ") for line in reported), reported
    assert {kind for kind in (SPELLED, NAMED)
            if any(f" {kind}: " in line for line in reported)} == {SPELLED, NAMED}
    assert sum(f" {NAMED}: " in line for line in reported) >= 2, reported


#: A shipped module a copy of the form is planted in: one the story changed
#: to go through the declaring module, and that defines no name for the form.
HOST = Path(run_status.__file__).resolve()


def as_a_pattern(shown: str, *, by_runs: bool) -> str:
    """`shown` restated as a pattern for the time alone: each run of digits a
    digit class with its length as a quantifier where `by_runs`, each digit a
    digit class of its own otherwise, and every other character escaped."""
    if by_runs:
        return "".join(rf"\d{{{len(part)}}}" if part.isdigit() else re.escape(part)
                       for part in re.findall(r"[0-9]+|[^0-9]+", shown))
    return "".join(r"\d" if one.isdigit() else re.escape(one) for one in shown)


#: The pattern this story removed from `inspection`, where it read a mark's
#: time, restated from the text the form gives rather than typed: each run of
#: digits a digit class with its length, in a group named when.
MARK_TIME = f"(?P<when>{as_a_pattern(SHOWN, by_runs=True)})"

#: Each way of formatting or parsing a time with the form that is planted, as
#: what the plant adds to the host's source and the kind it is to be reported
#: as. The form is spelled from its declaration where a plant spells it out,
#: and a pattern for it is composed from the text it gives.
PLANTED = {
    "restated as a pattern for a mark's time, held by a name as inspection held it": (
        f"\nimport re\n\n_PLANTED_READ = re.compile({MARK_TIME!r})\n", PATTERN),
    "restated as a pattern of a digit class to each digit": (
        f"\nimport re\n\ndef planted(text):\n"
        f"    return re.fullmatch({as_a_pattern(SHOWN, by_runs=False)!r}, text)\n",
        PATTERN),
    "spelled out to write a moment": (
        f"\nimport time\n\ndef planted(moment):\n"
        f"    return time.strftime({FORM!r}, time.localtime(moment))\n", SPELLED),
    "spelled out to read one back": (
        f"\nimport datetime\n\ndef planted(text):\n"
        f"    return datetime.datetime.strptime(text, {FORM!r})\n", SPELLED),
    "spelled out in a format spec": (
        f"\n\ndef planted(moment):\n    return f'{{moment:{FORM}}}'\n", SPELLED),
    "spelled out as a name's value of its own": (
        f"\n\nTIMESTAMP_FORMAT = {FORM!r}\n", SPELLED),
    "named as the declaring module names it": (
        "\nimport time\nimport local_time\n\ndef planted(text):\n"
        "    return time.strptime(text, local_time.FORMAT)\n", NAMED),
    "named under the module's own name for it, imported": (
        "\nimport time\nfrom local_time import FORMAT as PLANTED_FORM\n\n"
        "def planted(text):\n    return time.strptime(text, PLANTED_FORM)\n", NAMED),
    "named under another name kept for it here": (
        "\nimport time\nimport local_time\n\nPLANTED = local_time.FORMAT\n\n"
        "def planted(moment):\n"
        "    return time.strftime(PLANTED, time.localtime(moment))\n", NAMED),
    "named under another name for its module": (
        "\nimport time\nimport local_time as the_form\n\ndef planted(moment):\n"
        "    return time.strftime(the_form.FORMAT, time.localtime(moment))\n", NAMED),
    "named to format a value by it": (
        "\nimport local_time\n\ndef planted(moment):\n"
        "    return format(moment, local_time.FORMAT)\n", NAMED),
    "named in a format spec": (
        "\nimport local_time\n\ndef planted(moment):\n"
        "    return f'{moment:{local_time.FORMAT}}'\n", NAMED),
}


def reported_with(plant: str) -> list[str]:
    """What the scan reports of the shipped sources, `plant` added to the
    host's."""
    sources = shipped_sources()
    sources[HOST] += plant
    return problems(sources)


@pytest.mark.parametrize("planted", PLANTED)
def test_a_use_of_the_form_planted_in_a_shipped_module_is_reported(planted):
    plant, kind = PLANTED[planted]

    reported = reported_with(plant)

    host = HOST.relative_to(HARNESS_ROOT).as_posix()
    assert reported, plant
    assert all(line.startswith(f"{host} {kind}: ") for line in reported), reported


def test_a_use_of_the_form_by_a_name_another_module_keeps_for_it_is_reported():
    """Each name a shipped module keeps for the form, found by the scan rather
    than listed here, handed to a parse planted in the host: each is reported.
    So a name kept elsewhere is followed to the form, and naming one cannot
    take a copy past the scan."""
    trees = {path: ast.parse(source) for path, source in shipped_sources().items()}
    kept = sorted(name for name in Names(trees).kept
                  if name != OWN_NAME and name[0] != HOST.stem
                  and (ORCHESTRATION / f"{name[0]}.py").is_file())
    assert kept, "no shipped module keeps a name for the form"

    host = HOST.relative_to(HARNESS_ROOT).as_posix()
    for module, name in kept:
        reported = reported_with(
            f"\nimport time\nimport {module}\n\ndef planted(text):\n"
            f"    return time.strptime(text, {module}.{name})\n")
        assert reported == [f"{host} {NAMED}: time.strptime(text, {module}.{name})"], (
            module, name, reported)


# --------------------------------------------------------------------------
# The names kept
# --------------------------------------------------------------------------


@pytest.mark.parametrize("owner, name, own", [
    (story_coordinator, "HISTORY_TIMESTAMP_FORMAT", "FORMAT"),
    (outbox, "TIMESTAMP_FORMAT", "FORMAT"),
    (plan_mandate, "TIMESTAMP_FORMAT", "FORMAT"),
    (story_coordinator, "_clock_time", "written"),
    (run_status, "_stamp", "read"),
], ids=lambda value: getattr(value, "__name__", value))
def test_each_name_kept_for_the_form_its_writer_or_its_reader_is_the_modules_own(
        owner, name, own):
    """The names the story keeps, so that nothing reading them changes, are
    other names for the declaring module's own objects: no value and no body
    of their own, which could come to say something else."""
    assert getattr(owner, name) is getattr(local_time, own)


# --------------------------------------------------------------------------
# The module
# --------------------------------------------------------------------------


def imported(source: str) -> set[str]:
    """Every module `source` imports, by its top-level name; one imported
    relative to its own package by the dots that stand for it."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add("." * node.level + (node.module or "").split(".")[0])
        elif isinstance(node, ast.Call):
            named = _imported_module(node)
            if named:
                found.add(named.split(".")[0])
    return found


def beyond_the_standard_library(source: str) -> set[str]:
    """What `source` imports that is a module of orchestration/, or is not
    the standard library's."""
    standard = set(sys.stdlib_module_names) | {"__future__"}
    ours = {path.stem for path in ORCHESTRATION.glob("*.py")}
    found = imported(source)
    return (found - standard) | (found & ours)


def test_the_module_imports_nothing_but_the_standard_library():
    """So the outbox, which every other module using the form reaches through
    what it imports, can import it with no loop, and it gives the same text on
    every system the standard library's local time does."""
    source = DECLARING.read_text(encoding="utf-8")
    assert imported(source), "nothing the module imports was seen"
    assert beyond_the_standard_library(source) == set()


@pytest.mark.parametrize("planted", [
    f"import {outbox.__name__}\n",
    f"from {outbox.__name__} import ENTRY_SUFFIX\n",
    f"import importlib\nqueue = importlib.import_module({outbox.__name__!r})\n",
    f"from . import {outbox.__name__}\n",
])
def test_an_import_from_orchestration_planted_in_the_module_is_reported(planted):
    """The control for the test above: a copy of the module with one import
    from orchestration/ added is reported, by the same reading."""
    source = DECLARING.read_text(encoding="utf-8")

    assert beyond_the_standard_library(f"{source}\n{planted}")


def test_a_moment_is_written_as_the_local_date_and_time_it_names_to_the_second():
    """Read back by the standard library with the declared form, the text
    names the local date and time the moment was built from, and a moment a
    part of a second later is the same text."""
    written = local_time.written(MOMENT)

    assert time.strptime(written, FORM)[:6] == FIELDS
    assert local_time.written(MOMENT + 0.999) == written


def test_a_written_text_is_read_back_as_the_moment_it_names():
    assert local_time.read(local_time.written(MOMENT)) == MOMENT
    assert local_time.read(local_time.written(MOMENT + 0.5)) == MOMENT


@pytest.mark.parametrize("held", [
    None, 5, 5.0, b"", [], {},
    "", "yesterday",
    local_time.written(MOMENT) + "x",
    local_time.written(MOMENT).encode("utf-8"),
    _last_field_dropped(local_time.written(MOMENT)),
    _separators_changed(local_time.written(MOMENT)),
    re.sub(r"[0-9]", "9", local_time.written(MOMENT)),
], ids=["none", "a number", "a fraction", "no bytes", "a list", "a mapping",
        "no text", "words", "more after it", "its bytes", "its last field dropped",
        "its separators changed", "a shaped non-date"])
def test_what_is_not_a_text_in_the_form_is_read_as_no_moment_and_raises_nothing(held):
    """Each beside the text it was made from, which is read as a moment."""
    assert local_time.read(local_time.written(MOMENT)) is not None
    assert local_time.read(held) is None
