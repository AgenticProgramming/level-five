"""Validation for #594: no test joins, quotes or splits a command by POSIX
rules alone.

The suite runs on Windows as well as on macOS and Linux. A command a test
configures for the harness, hands it, or reads back from what the harness
recorded or printed is joined, quoted and split by the harness's own rule for
whoever reads it: `command_words` for a command the harness splits, which
follows the system the suite runs on; `launching.shell_word`,
`launching.shell_path` or `command_words` told the system is POSIX for a
command a POSIX shell reads on every system; `launching.printed_command` for
one the harness prints for a person. `shlex` is POSIX's rule alone, and the
harness does not read its quoting of a Windows path, so a test reaching for it
writes a command Windows starts wrongly, or splits a recorded one into words
it was never given. The testing standard, `.harness/standards/testing.md`,
states the rule; this module is what makes it hold.

  * **the enumeration and its classification, in both directions.** Every
    module under the configured tests directory is read for a join, a quote or
    a split by `shlex`, however the module reached it -- `shlex` imported
    under another name or bound to one, a member imported by name with or
    without an alias, or bound to a name, called or handed on -- through the
    resolver `tests/test_no_test_bounds_the_machine.py` reads clocks and
    runners through. Its own code is read, and so is each program it writes
    out to run: each string in it, a plain constant or an f-string, that
    parses as a Python module as written or, for a program written indented
    for `textwrap.dedent`, once dedented. An f-string is read with one
    placeholder name in place of each interpolation, so the code around the
    interpolations is read as the program it writes out. A module whose
    subject is the POSIX rule itself names
    `shlex` as an independent statement of that rule, and is classified here
    with that reason; a module the scan finds that is not classified reddens
    this, and so does a classification naming a module that no longer reaches
    `shlex`.

  * **the routes, each with a planted control.** A join, a quote, a split,
    `shlex` imported under an alias or bound to a name, a member imported by
    name or under an alias, a member handed on uncalled, and a written-out
    program -- written as a plain string, as an f-string carrying an
    interpolation, or indented and handed to `textwrap.dedent` -- are each
    planted in a module beside one that goes through the harness's rule by
    every route the standard names, writing out its own programs in each of
    those three forms, and the scan reports the first and not the second.

  * **what it cannot read.** A module it cannot parse is reported by name, and
    a directory holding no module is reported rather than passing for want of
    anything to read.

A string that does not name `shlex` cannot reach it, so only one that does,
whether a plain constant or an f-string, is parsed as a program; one that
parses neither as written nor once dedented is not read as one. The planted
sources below name the module through
a placeholder for the same reason: a planted program is the scan's input here,
and is not this module's own.
"""
from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

import conftest
from test_no_test_bounds_the_machine import _is_member, _reached

TESTS_DIR = conftest.HARNESS_ROOT / conftest.repository_config()["tests_dir"]

#: The module holding POSIX's rule, and the members of it that join, quote
#: and split a command.
POSIX_RULES = "shlex"
JOINS_QUOTES_OR_SPLITS = frozenset({"join", "quote", "split"})

#: How deep a program written inside a program is read. A module writing out
#: a program that itself writes out one is read to the bottom of any nesting
#: the suite has; past this, a constant is not read as a program.
PROGRAM_DEPTH = 4


def _uses(tree: ast.Module) -> list[ast.expr]:
    """Every expression in `tree`'s own code reaching a join, a quote or a
    split of `shlex`, however the module named it."""
    modules, names = _reached(tree, POSIX_RULES, set(JOINS_QUOTES_OR_SPLITS))
    return sorted(
        (node for node in ast.walk(tree)
         if isinstance(node, (ast.Attribute, ast.Name))
         and isinstance(node.ctx, ast.Load)
         and _is_member(node, modules, set(JOINS_QUOTES_OR_SPLITS), names)),
        key=lambda node: (node.lineno, node.col_offset))


#: The name read in place of each interpolation of an f-string, so the text
#: around it is read as the program it writes out.
INTERPOLATION = "_"


def _program_text(node: ast.AST, pieces: set[int]) -> str | None:
    """The text of the program `node` writes out, if it is a string: a plain
    string constant as written, and an f-string with `INTERPOLATION` in place
    of each interpolation. A constant that is a literal piece of an f-string
    is read as part of that f-string and not again on its own."""
    if (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in pieces):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(value.value if isinstance(value, ast.Constant)
                       else INTERPOLATION for value in node.values)
    return None


def _parsed(text: str) -> ast.Module | None:
    """`text` parsed as a module, as written or, where it does not parse that
    way, once dedented, as a program written indented for `textwrap.dedent`
    is; None where it parses neither way."""
    for candidate in (text, textwrap.dedent(text)):
        try:
            return ast.parse(candidate)
        except (SyntaxError, ValueError):
            continue
    return None


def _programs(tree: ast.Module) -> list[tuple[int, ast.Module]]:
    """Each string in `tree`, a plain constant or an f-string, that names
    `shlex` and parses as a module as written or once dedented, with the line
    it starts on."""
    pieces = {id(value) for node in ast.walk(tree)
              if isinstance(node, ast.JoinedStr) for value in node.values}
    found = []
    for node in ast.walk(tree):
        text = _program_text(node, pieces)
        if text is None or POSIX_RULES not in text:
            continue
        program = _parsed(text)
        if program is not None:
            found.append((node.lineno, program))
    return found


def posix_rule_uses(source: str) -> list[str]:
    """Every join, quote or split by `shlex` in `source`, in its own code or
    in a program it writes out, each as the code it is and where."""
    def read(tree: ast.Module, where: str, depth: int) -> list[str]:
        found = [f"{ast.unparse(node)} at line {node.lineno}{where}"
                 for node in _uses(tree)]
        if depth < PROGRAM_DEPTH:
            for line, program in _programs(tree):
                found += read(program, f" of the program written at line {line}{where}",
                              depth + 1)
        return found

    return read(ast.parse(source), "", 0)


#: What the scan finds a module doing, in the words a report about it uses.
SCANNED_FOR = "joins, quotes or splits a command by POSIX rules alone"


def scan_problems(directory: Path, classified) -> list[str]:
    """What stops `classified` from covering exactly the modules under
    `directory` that join, quote or split by `shlex`, and anything the scan
    could not read.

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
            uses = posix_rule_uses(path.read_text(encoding="utf-8"))
        except (SyntaxError, ValueError) as error:
            problems.append(f"{path.name} could not be parsed: {error}")
            continue
        if uses:
            found[path.name] = uses
    for name in sorted(set(found) - set(classified)):
        problems.append(f"{name} {SCANNED_FOR}, and is not classified: "
                        + "; ".join(found[name]))
    for name in sorted(set(classified) - set(found)):
        problems.append(f"{name} is classified and no longer {SCANNED_FOR}")
    return problems


#: Every module whose subject is the POSIX rule itself, and why it names
#: `shlex`. Declared rather than inferred, so a module that starts reaching for
#: `shlex` is one whose reason a person had to write down.
CLASSIFICATION = {
    # It holds `command_words`' POSIX half to `shlex`: a command splits on
    # POSIX exactly as `shlex` splits it, and joins as `shlex` joins it. That
    # independence is what lets it catch a wrong `command_words`, and it would
    # be lost to a call to the code it checks.
    "test_configured_commands_split_by_the_rules_of_their_system.py":
        "its subject is the POSIX rule, which it states through shlex, "
        "independently of command_words",
    # It holds `launching`'s quoting for a POSIX shell, and its printed form of
    # a command on POSIX, to `shlex`, for the same reason.
    "test_harness_scripts_and_claude_code_start_on_each_system.py":
        "its subject is the POSIX rule, which it states through shlex, "
        "independently of launching",
}


def test_every_module_joining_or_splitting_by_posix_rules_alone_is_classified_and_every_classified_one_does():
    """The rule over the shipped suite, in both directions. Each classified
    module is one the scan must find, so a scan that had stopped seeing joins
    and splits would redden this rather than pass it."""
    assert CLASSIFICATION
    assert scan_problems(TESTS_DIR, CLASSIFICATION) == []


#: A module going through the harness's rule by every route the standard
#: names, writing out programs that do the same -- as a plain string, as an
#: f-string carrying an interpolation and indented for `textwrap.dedent` --
#: and naming the POSIX module in comments, a sentence and a word that are
#: none of them a use of it; a `split` of its own and a string's split are not
#: one either.
THROUGH_THE_RULE = '''\
import sys
import textwrap

import command_words
import conftest
import launching
import operating_system
from command_words import join, split

# The POSIX rule is {rules}'s, and this module goes through the harness's.
NOTE = "{rules} is POSIX's rule alone"
WORD = "{rules}"

PROGRAM = """\\
import sys

sys.path.insert(0, sys.argv[1])
import command_words

# Not {rules}: the harness's own split, on the system the program runs on.
print(command_words.split(sys.argv[2]))
"""


def test_it(tmp_path):
    words = split(join([sys.executable, "a b"]))
    command_words.split("sh -c 'a b'", system=operating_system.POSIX)
    command_words.join(words, system=operating_system.POSIX)
    launching.shell_word("a b")
    launching.shell_path(tmp_path / "a b")
    launching.printed_command(["l5-run", "a b"])
    conftest.interpreter_command(tmp_path / "check.py", "a b")
    "a b".split()


def test_it_writes_out_programs(tmp_path):
    formatted = f"""\\
import sys

sys.path.insert(0, {{str(tmp_path)!r}})
import command_words

# Not {rules}: the harness's own split, on the system the program runs on.
print(command_words.split(sys.argv[1]))
"""
    indented = textwrap.dedent("""\\
        import sys

        sys.path.insert(0, sys.argv[1])
        import command_words

        # Not {rules}: the harness's own join, on the system the program runs on.
        print(command_words.join(sys.argv[2:]))
    """)
    (tmp_path / "formatted.py").write_text(formatted, encoding="utf-8")
    (tmp_path / "indented.py").write_text(indented, encoding="utf-8")
'''

#: A module joining, quoting or splitting by the POSIX rule alone, by one
#: route each; every route the scan reads appears at least once, and none is
#: taken by the module beside it.
PLANTED_ROUTES = {
    "a join":
        "import {rules}\n\n\ndef test_it():\n"
        "    {rules}.join(['a', 'b c'])\n",
    "a quote":
        "import {rules}\n\n\ndef test_it(tmp_path):\n"
        "    {rules}.quote(str(tmp_path))\n",
    "a split":
        "import {rules}\n\n\ndef test_it():\n"
        "    {rules}.split('a \"b c\"')\n",
    "an aliased import":
        "import {rules} as posix\n\n\ndef test_it():\n"
        "    posix.split('a b')\n",
    "the module bound to a name":
        "import {rules}\n\nrules = {rules}\n\n\ndef test_it():\n"
        "    rules.join(['a', 'b'])\n",
    "a from-import":
        "from {rules} import split\n\n\ndef test_it():\n"
        "    split('a b')\n",
    "a from-import under an alias":
        "from {rules} import quote as quoted\n\n\ndef test_it():\n"
        "    quoted('a b')\n",
    "a member bound to a name":
        "import {rules}\n\nwords_of = {rules}.split\n\n\ndef test_it():\n"
        "    words_of('a b')\n",
    "a member handed on uncalled":
        "import {rules}\n\n\ndef test_it():\n"
        "    list(map({rules}.quote, ['a b']))\n",
    "a written-out program":
        "import subprocess\nimport sys\n\nPROGRAM = '''\\\n"
        "import {rules}\nimport sys\n\nprint({rules}.split(sys.argv[1]))\n'''\n\n\n"
        "def test_it(tmp_path):\n"
        "    subprocess.run([sys.executable, '-c', PROGRAM, 'a b'])\n",
    "a written-out program written as an f-string":
        "import subprocess\nimport sys\n\n\ndef test_it(tmp_path):\n"
        "    program = f'''\\\n"
        "import {rules}\nimport sys\n\n"
        "sys.path.insert(0, {{str(tmp_path)!r}})\n"
        "print({rules}.split(sys.argv[1]))\n'''\n"
        "    subprocess.run([sys.executable, '-c', program, 'a b'])\n",
    "a written-out program written indented for dedent":
        "import subprocess\nimport sys\nimport textwrap\n\n"
        "PROGRAM = textwrap.dedent('''\\\n"
        "    import {rules}\n    import sys\n\n"
        "    print({rules}.split(sys.argv[1]))\n''')\n\n\n"
        "def test_it(tmp_path):\n"
        "    subprocess.run([sys.executable, '-c', PROGRAM, 'a b'])\n",
}

PLANTED = "test_joins_by_posix_rules.py"
BESIDE_IT = "test_goes_through_the_harness_rule.py"


def write(directory: Path, name: str, source: str) -> None:
    (directory / name).write_text(source.format(rules=POSIX_RULES),
                                  encoding="utf-8")


@pytest.mark.parametrize("route", sorted(PLANTED_ROUTES))
def test_the_scan_reports_a_module_taking_each_route(route, tmp_path):
    """The control for the rule over the shipped suite, one route at a time.

    The planted module is reported, unclassified, and nothing else is: the
    module beside it, which goes through the harness's rule every way the
    standard names, is not, so what is reported is the route rather than any
    command. Classified, the planted module is reported no longer.
    """
    write(tmp_path, PLANTED, PLANTED_ROUTES[route])
    write(tmp_path, BESIDE_IT, THROUGH_THE_RULE)

    problems = scan_problems(tmp_path, {})
    assert len(problems) == 1, problems
    assert problems[0].startswith(
        f"{PLANTED} {SCANNED_FOR}, and is not classified: "), problems
    assert scan_problems(tmp_path, {PLANTED: "planted"}) == []


def test_the_scan_reports_a_classification_for_a_module_that_no_longer_reaches_it(
        tmp_path):
    """The control for the other direction."""
    write(tmp_path, BESIDE_IT, THROUGH_THE_RULE)

    assert scan_problems(tmp_path, {BESIDE_IT: "retired"}) == [
        f"{BESIDE_IT} is classified and no longer {SCANNED_FOR}"]


def test_the_scan_fails_naming_a_module_it_cannot_parse(tmp_path):
    (tmp_path / "test_broken.py").write_text("def test_it(:\n", encoding="utf-8")
    write(tmp_path, BESIDE_IT, THROUGH_THE_RULE)

    problems = scan_problems(tmp_path, {})
    assert len(problems) == 1, problems
    assert problems[0].startswith("test_broken.py could not be parsed: "), problems


def test_the_scan_fails_finding_no_module_to_read(tmp_path):
    assert scan_problems(tmp_path, {}) == [
        f"there is no module under {tmp_path} to read"]
