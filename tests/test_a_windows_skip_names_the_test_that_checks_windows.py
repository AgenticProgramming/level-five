"""A test is skipped on Windows only where other tests check the same thing
there, and the skip names them.

The testing standard says so: a skip on Windows names, as `path::test_name`,
the test that checks the same behaviour on Windows — or every test that,
together, does — so nothing a test checks goes unchecked on one system. The
suite writes such a skip one way, `conftest.skipped_on_windows(*counterparts)`;
a test of what only Windows can do one way, `conftest.windows_only(why)`; a
test of a platform module's POSIX half calling what only macOS and Linux have
one way, `conftest.posix_only(module, why)`; and a test whose subject needs
test machinery only macOS and Linux give a test — a pseudo-terminal, a process
group, a fifo, a file name only their file systems hold — one way,
`conftest.posix_test_machinery(helper, why)`, naming the helper, fixture or
constant under `tests/` that needs it. This module reads every module under
`tests/` and reports:

  * a `skipped_on_windows` naming no counterpart, or any of whose
    counterparts is not a string naming a test that exists — a module under
    `tests/` and a test it defines — or names a test that is itself kept off
    Windows, and so runs there no more than the test that named it: by
    `skipped_on_windows`, `posix_only` or `posix_test_machinery` written as a
    decorator on it or a class holding it, through a module-level name bound
    to one, in a `pytest.param`'s marks on it, or in the `pytestmark` of its
    module or a class holding it;
  * a `posix_only` whose module is not written as the name of a module of the
    platform layer, as `operating_system.LAYER` names them, or whose reason is
    not written, so the marker skips on Windows only a test of what the layer
    does on POSIX, whose Windows half the layer's own tests check;
  * a `posix_test_machinery` whose helper is not written as a string
    `tests/<module>.py::<name>`, names a module that does not exist or a name
    that module does not define, or names a helper the marked test does not
    reach — in its own body, through a fixture it takes, or through a function
    either calls, followed through the marked test's module and the helper's —
    or whose reason is not written, so the marker keeps off Windows only a
    test that really drives the machinery it names; and
  * any other skip that decides by which system it runs on — a `skipif` whose
    condition asks, a `skip` under an `if` that asks, an `importorskip` of a
    module one system lacks — which would skip on Windows without naming
    anything.

Each is shown reported against a planted module beside the real suite's
absence, and each well-formed form is shown passing beside the same form
naming a test that does not exist or a helper its test does not reach.
"""
from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path

import pytest

import conftest
import operating_system

TESTS_DIR = Path(__file__).resolve().parent
HARNESS_ROOT = TESTS_DIR.parent

#: The markers the suite writes a system-conditioned skip with, by their names
#: in conftest, where they are defined.
SKIPPED_ON_WINDOWS = conftest.skipped_on_windows.__name__
WINDOWS_ONLY = conftest.windows_only.__name__
POSIX_ONLY = conftest.posix_only.__name__
POSIX_TEST_MACHINERY = conftest.posix_test_machinery.__name__
MARKERS = (SKIPPED_ON_WINDOWS, WINDOWS_ONLY, POSIX_ONLY, POSIX_TEST_MACHINERY)

#: The names a skip is taken by, however qualified.
SKIP_CALLS = frozenset({"skip", "skipif", "importorskip", "skipIf",
                        "skipUnless", "skipTest"})

#: What a condition asks which system it runs on by.
SYSTEM_WORDS = frozenset({"platform", "name", "ON_WINDOWS", "running",
                          "operating_system", "WINDOWS", "POSIX",
                          "getwindowsversion"})
SYSTEM_STRINGS = frozenset({"win32", "nt", "posix", "darwin", "linux",
                            "Windows", "windows", "cygwin"})

#: Modules one system lacks, whose `importorskip` is a skip on that system.
ONE_SYSTEM_MODULES = frozenset({"fcntl", "termios", "tty", "pty", "resource",
                                "grp", "pwd", "msvcrt", "winreg", "_winapi",
                                "readline", "curses"})


def _called(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _asks_the_system(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr in SYSTEM_WORDS:
            if child.attr != "name" or (isinstance(child.value, ast.Name)
                                        and child.value.id == "os"):
                return True
        if isinstance(child, ast.Name) and child.id in SYSTEM_WORDS - {"name"}:
            return True
        if (isinstance(child, ast.Constant) and isinstance(child.value, str)
                and child.value in SYSTEM_STRINGS):
            return True
    return False


def _marker_bodies(tree: ast.Module) -> set[ast.AST]:
    """The nodes inside conftest's own definitions of the markers."""
    inside: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in MARKERS:
            inside |= set(ast.walk(node))
    return inside


def _parents(tree: ast.Module) -> dict[ast.AST, ast.AST]:
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def _defines(tree: ast.Module, names: list[str]) -> list[ast.AST] | None:
    """The definitions `names` path through in `tree`, the test last.

    A function, or a class's method with the classes holding it before it.
    """
    scope: list[ast.stmt] = tree.body
    chain: list[ast.AST] = []
    for name in names:
        found = next((node for node in scope
                      if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                           ast.ClassDef))
                      and node.name == name), None)
        if found is None:
            return None
        chain.append(found)
        scope = found.body if isinstance(found, ast.ClassDef) else []
    return chain


#: The markers that keep the test they mark from running on Windows.
KEEPING_OFF_WINDOWS = (SKIPPED_ON_WINDOWS, POSIX_ONLY, POSIX_TEST_MACHINERY)

#: The name pytest reads a module's or a class's marks from.
PYTESTMARK = "pytestmark"


def _keeps_off_windows(node: ast.AST, bound: set[str]) -> bool:
    """Whether `node` calls a marker keeping a test off Windows, or names one bound."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call) and _called(child) in KEEPING_OFF_WINDOWS:
            return True
        if isinstance(child, ast.Name) and child.id in bound:
            return True
    return False


def _assigned(statement: ast.stmt) -> tuple[list[str], ast.AST | None]:
    """The names `statement` binds by assignment, and the value it binds them to."""
    if isinstance(statement, ast.Assign):
        return ([target.id for target in statement.targets
                 if isinstance(target, ast.Name)], statement.value)
    if (isinstance(statement, ast.AnnAssign) and statement.value is not None
            and isinstance(statement.target, ast.Name)):
        return [statement.target.id], statement.value
    return [], None


def _bound_off_windows(body: list[ast.stmt], bound: set[str]) -> set[str]:
    """`bound` with every name `body` binds to what keeps a test off Windows.

    A name bound to a marker's call, a list holding one, a `pytest.param`
    whose marks hold one, or another such name.
    """
    bound = set(bound)
    while True:
        grown = set(bound)
        for statement in body:
            names, value = _assigned(statement)
            if value is not None and _keeps_off_windows(value, grown):
                grown.update(names)
        if grown == bound:
            return bound
        bound = grown


def _skipped_on_windows(tree: ast.Module, chain: list[ast.AST]) -> bool:
    """Whether the test `chain` ends in is kept from running on Windows.

    By a marker in its decorators or a class's holding it — written there, in
    a `pytest.param`'s marks, or through a module-level name bound to either —
    or in the `pytestmark` of its module or a class holding it.
    """
    bound = _bound_off_windows(tree.body, set())
    if PYTESTMARK in bound:
        return True
    for definition in chain:
        if any(_keeps_off_windows(decorator, bound)
               for decorator in getattr(definition, "decorator_list", [])):
            return True
        if isinstance(definition, ast.ClassDef):
            bound = _bound_off_windows(definition.body, bound)
            if PYTESTMARK in bound:
                return True
    return False


def counterpart_problem(counterpart, root: Path) -> str:
    """Why `counterpart` does not name a test that runs on Windows, or nothing."""
    if not isinstance(counterpart, str):
        return "names its counterpart with something other than a written string"
    path, separator, rest = counterpart.partition(conftest.COUNTERPART_SEPARATOR)
    if not separator or not rest:
        return (f"names {counterpart!r}, which is not "
                f"path{conftest.COUNTERPART_SEPARATOR}test_name")
    module = root / path
    if not module.is_file() or module.parent.name != TESTS_DIR.name:
        return f"names {counterpart!r}, and {path} is not a module under tests/"
    tree = ast.parse(module.read_text(encoding="utf-8"))
    chain = _defines(tree, rest.split(conftest.COUNTERPART_SEPARATOR))
    if chain is None:
        return f"names {counterpart!r}, and {path} defines no {rest}"
    if _skipped_on_windows(tree, chain):
        return f"names {counterpart!r}, which is itself skipped on Windows"
    return ""


def posix_only_problem(node: ast.Call) -> str:
    """Why a `posix_only` does not name a platform module and a reason, or nothing."""
    written = [argument.value
               if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
               else None
               for argument in node.args[:2]]
    module, why = (written + [None, None])[:2]
    if module not in operating_system.LAYER:
        return (f"names {module!r} where a module of the platform layer "
                f"({', '.join(operating_system.LAYER)}) is written")
    if not why:
        return "gives no written reason"
    return ""


def _written(argument: ast.AST | None):
    """`argument`'s value where it is a string written in place, else None."""
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return argument.value
    return None


def _argument(node: ast.Call, position: int, keyword: str) -> ast.AST | None:
    """The argument `node` passes at `position` or by `keyword`, or None."""
    if len(node.args) > position:
        return node.args[position]
    return next((given.value for given in node.keywords
                 if given.arg == keyword), None)


def _tests_in(definition: ast.AST) -> list[ast.AST]:
    """The tests `definition` is: itself, or every test a class holds."""
    if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return [definition]
    if isinstance(definition, ast.ClassDef):
        held = []
        for node in definition.body:
            if isinstance(node, ast.ClassDef) or (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test")):
                held += _tests_in(node)
        return held
    return []


def _references(node: ast.AST, names: set[str]) -> bool:
    return any(isinstance(child, ast.Name) and child.id in names
               for child in ast.walk(node))


def _decorated_through(scope: list[ast.stmt], names: set[str]) -> list[ast.AST]:
    """Every test in `scope` whose decorators, or a class's holding it, name `names`."""
    marked = []
    for node in scope:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
            continue
        if any(_references(decorator, names) for decorator in node.decorator_list):
            marked += _tests_in(node)
        elif isinstance(node, ast.ClassDef):
            marked += _decorated_through(node.body, names)
    return marked


def _bound_through(scope: list[ast.stmt], names: set[str]) -> set[str]:
    """`names` with every name `scope` binds to a value naming one of them."""
    names = set(names)
    while True:
        grown = set(names)
        for statement in scope:
            bound, value = _assigned(statement)
            if value is not None and _references(value, grown):
                grown.update(bound)
        if grown == names:
            return names
        names = grown


def marked_tests(node: ast.Call, tree: ast.Module,
                 parents: dict[ast.AST, ast.AST]) -> list[ast.AST]:
    """The tests the marker call `node` keeps off Windows.

    The definition it decorates, a test a class it decorates holds, every
    test a `pytestmark` it is bound to covers, or every test decorated through
    a name it is bound to — directly, in a `pytest.param`'s marks, or through
    another name bound to that one. A marker applied inside a test's own body
    marks that test.
    """
    child, ancestor = node, parents.get(node)
    while ancestor is not None:
        if isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
            if child in ancestor.decorator_list:
                return _tests_in(ancestor)
            return [ancestor] if ancestor.name.startswith("test") else []
        if isinstance(ancestor, (ast.Assign, ast.AnnAssign)):
            scope_owner = parents.get(ancestor)
            scope = getattr(scope_owner, "body", tree.body)
            names, _ = _assigned(ancestor)
            if PYTESTMARK in names:
                if isinstance(scope_owner, ast.ClassDef):
                    return _tests_in(scope_owner)
                return [test for statement in tree.body
                        for test in _tests_in(statement)]
            bound = _bound_through(scope, set(names))
            return _decorated_through(tree.body, bound)
        child, ancestor = ancestor, parents.get(ancestor)
    return []


def _named_in(node: ast.AST) -> set[str]:
    """Every name `node` reaches by: a name, an attribute, a parameter."""
    found = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.add(child.id)
        elif isinstance(child, ast.Attribute):
            found.add(child.attr)
        elif isinstance(child, ast.arg):
            found.add(child.arg)
    return found


def _definitions(tree: ast.Module, *,
                 aliases: bool = False) -> dict[str, list[ast.AST]]:
    """What `tree` defines at its top level, by name: functions, classes, values.

    With `aliases`, a name imported under another name too, standing for the
    name it was imported as, so a reach can be followed through it; an import
    is never what defines a helper.
    """
    defined: dict[str, list[ast.AST]] = {}
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef,
                                  ast.ClassDef)):
            defined.setdefault(statement.name, []).append(statement)
            continue
        if aliases and isinstance(statement, ast.ImportFrom):
            # A name imported under another reaches the name it was imported as.
            for alias in statement.names:
                if alias.asname:
                    defined.setdefault(alias.asname, []).append(
                        ast.Name(id=alias.name))
            continue
        names, value = _assigned(statement)
        for name in names:
            defined.setdefault(name, []).append(statement)
    return defined


def reaches(test: ast.AST, name: str, trees: Sequence[ast.Module]) -> bool:
    """Whether `test` reaches `name`, followed through what `trees` define.

    In its own body or its decorators, through a fixture it takes by
    parameter, or through a function, class or value either names, however
    deep, where one of `trees` defines it.
    """
    defined: dict[str, list[ast.AST]] = {}
    for tree in trees:
        for key, definitions in _definitions(tree, aliases=True).items():
            defined.setdefault(key, []).extend(definitions)
    frontier, seen = _named_in(test), set()
    while frontier:
        reached = frontier.pop()
        if reached == name:
            return True
        if reached in seen:
            continue
        seen.add(reached)
        for definition in defined.get(reached, []):
            frontier |= _named_in(definition) - seen
    return False


def machinery_problems(node: ast.Call, tree: ast.Module,
                       parents: dict[ast.AST, ast.AST], root: Path) -> list[str]:
    """Why a `posix_test_machinery` does not name a helper its test reaches and a reason."""
    helper = _written(_argument(node, 0, "helper"))
    if helper is None:
        return ["names its helper with something other than a written string"]
    path, separator, name = helper.partition(conftest.COUNTERPART_SEPARATOR)
    if (not separator or not name or not name.isidentifier()
            or not path.startswith(f"{TESTS_DIR.name}/")):
        return [f"names {helper!r}, which is not "
                f"{TESTS_DIR.name}/<module>.py{conftest.COUNTERPART_SEPARATOR}<name>"]
    module = root / path
    if not module.is_file() or module.parent.name != TESTS_DIR.name:
        return [f"names {helper!r}, and {path} is not a module under tests/"]
    helper_tree = ast.parse(module.read_text(encoding="utf-8"))
    if name not in _definitions(helper_tree):
        return [f"names {helper!r}, and {path} defines no {name}"]
    problems = []
    if not _written(_argument(node, 1, "why")):
        problems.append("gives no written reason")
    tests = marked_tests(node, tree, parents)
    if not tests:
        problems.append("marks no test whose reach of the helper can be read")
    for test in tests:
        if not reaches(test, name, (tree, helper_tree)):
            problems.append(f"names {helper!r}, which {test.name} does not reach")
    return problems


def skip_problems(source: str, root: Path) -> list[str]:
    """Every system-conditioned skip in `source` that the rule does not allow."""
    tree = ast.parse(source)
    exempt = _marker_bodies(tree)
    parents = _parents(tree)
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or node in exempt:
            continue
        called = _called(node)
        if called == SKIPPED_ON_WINDOWS:
            if not node.args:
                problems.append(f"{ast.unparse(node)} names no counterpart")
            for argument in node.args:
                value = (argument.value if isinstance(argument, ast.Constant)
                         else None)
                problem = counterpart_problem(value, root)
                if problem:
                    problems.append(f"{ast.unparse(node)} {problem}")
            continue
        if called == POSIX_ONLY:
            problem = posix_only_problem(node)
            if problem:
                problems.append(f"{ast.unparse(node)} {problem}")
            continue
        if called == POSIX_TEST_MACHINERY:
            problems += [f"{ast.unparse(node)} {problem}"
                         for problem in machinery_problems(node, tree, parents,
                                                           root)]
            continue
        if called not in SKIP_CALLS:
            continue
        if called == "importorskip":
            first = node.args[0] if node.args else None
            if (isinstance(first, ast.Constant)
                    and str(first.value).split(".")[0] in ONE_SYSTEM_MODULES):
                problems.append(f"{ast.unparse(node)} skips where a system "
                                f"lacks the module, naming no counterpart")
            continue
        conditions = list(node.args[:1]) if called in ("skipif", "skipIf",
                                                       "skipUnless") else []
        ancestor = parents.get(node)
        while ancestor is not None:
            if isinstance(ancestor, (ast.If, ast.IfExp, ast.While)):
                conditions.append(ancestor.test)
            ancestor = parents.get(ancestor)
        if any(_asks_the_system(condition) for condition in conditions):
            problems.append(
                f"{ast.unparse(node)} decides by the system it runs on; write it "
                f"with conftest.{SKIPPED_ON_WINDOWS}(*counterparts), "
                f"conftest.{WINDOWS_ONLY}(why), "
                f"conftest.{POSIX_ONLY}(module, why) or "
                f"conftest.{POSIX_TEST_MACHINERY}(helper, why)")
    return problems


def suite_problems(directory: Path, root: Path) -> list[str]:
    problems = []
    for module in sorted(directory.glob("*.py")):
        for problem in skip_problems(module.read_text(encoding="utf-8"), root):
            problems.append(f"{module.name}: {problem}")
    return problems


def test_every_windows_skip_in_the_suite_names_a_test_that_runs_on_windows():
    assert suite_problems(TESTS_DIR, HARNESS_ROOT) == []


# --------------------------------------------------------------------------
# Controls, planted in a suite of this module's own making.
# --------------------------------------------------------------------------

COUNTERPART_MODULE = "test_planted_counterpart.py"
COUNTERPART_SOURCE = (
    "import pytest\n\nimport conftest\n\n\n"
    "def test_checked_on_windows():\n    pass\n\n\n"
    "class TestGrouped:\n    def test_method(self):\n        pass\n\n\n"
    "@conftest.skipped_on_windows('tests/test_planted_counterpart.py::test_checked_on_windows')\n"
    "def test_skipped_there_too():\n    pass\n\n\n"
    "@conftest.posix_only('terminal_input', 'a pseudo-terminal')\n"
    "def test_posix_only_there():\n    pass\n\n\n"
    "ELSEWHERE = conftest.skipped_on_windows("
    "'tests/test_planted_counterpart.py::test_checked_on_windows')\n"
    "POSIX_HALF = conftest.posix_only('terminal_input', 'a pseudo-terminal')\n"
    "ALSO_POSIX_HALF = POSIX_HALF\n\n\n"
    "@ELSEWHERE\ndef test_skipped_through_a_name():\n    pass\n\n\n"
    "@ALSO_POSIX_HALF\ndef test_posix_only_through_a_name():\n    pass\n\n\n"
    "@pytest.mark.parametrize('case', [1, pytest.param(2, marks=conftest.posix_only("
    "'terminal_input', 'a pseudo-terminal'))])\n"
    "def test_posix_only_in_a_param(case):\n    pass\n\n\n"
    "CASES = [1, pytest.param(2, marks=[conftest.skipped_on_windows("
    "'tests/test_planted_counterpart.py::test_checked_on_windows')])]\n\n\n"
    "@pytest.mark.parametrize('case', CASES)\n"
    "def test_skipped_in_a_param_through_a_name(case):\n    pass\n\n\n"
    "class TestKeptOff:\n"
    "    pytestmark = conftest.posix_only('terminal_input', 'a pseudo-terminal')\n\n"
    "    def test_method(self):\n        pass\n\n\n"
    "@conftest.posix_test_machinery("
    "'tests/test_planted_machinery.py::a_pseudo_terminal', 'a pseudo-terminal')\n"
    "def test_on_posix_machinery():\n    pass\n\n\n"
    "def test_also_checked_on_windows():\n    pass\n"
)

#: A module defining the machinery a planted `posix_test_machinery` names: a
#: helper, a fixture and a function reaching it, a constant, a class, and a
#: function nothing reaches.
MACHINERY_MODULE = "test_planted_machinery.py"
MACHINERY_SOURCE = (
    "import pytest\n\n"
    "MACHINERY_CONSTANT = 'a fifo'\n\n\n"
    "class Terminal:\n    pass\n\n\n"
    "def a_pseudo_terminal():\n    return 'pty'\n\n\n"
    "def through_the_helpers_module():\n    return a_pseudo_terminal()\n\n\n"
    "@pytest.fixture\n"
    "def a_terminal_fixture():\n    return a_pseudo_terminal()\n\n\n"
    "def unreached():\n    return None\n"
)

#: The helper a planted `posix_test_machinery` names, and one its module
#: defines that no planted test reaches.
MACHINERY_HELPER = f"{TESTS_DIR.name}/{MACHINERY_MODULE}::a_pseudo_terminal"
UNREACHED_HELPER = f"{TESTS_DIR.name}/{MACHINERY_MODULE}::unreached"

#: A module whose every test the module's own `pytestmark` keeps off Windows,
#: and the same module without it.
MARKED_MODULE = "test_planted_posix_module.py"
UNMARKED_MODULE = "test_planted_unmarked_module.py"
UNMARKED_SOURCE = "import conftest\n\n\ndef test_anything():\n    pass\n"
MARKED_SOURCE = (
    "import conftest\n\n"
    "pytestmark = [conftest.posix_only('terminal_input', 'a pseudo-terminal')]\n\n\n"
    "def test_anything():\n    pass\n"
)


@pytest.fixture
def planted_root(tmp_path: Path) -> Path:
    tests = tmp_path / TESTS_DIR.name
    tests.mkdir()
    (tests / COUNTERPART_MODULE).write_text(COUNTERPART_SOURCE, encoding="utf-8")
    (tests / MARKED_MODULE).write_text(MARKED_SOURCE, encoding="utf-8")
    (tests / UNMARKED_MODULE).write_text(UNMARKED_SOURCE, encoding="utf-8")
    (tests / MACHINERY_MODULE).write_text(MACHINERY_SOURCE, encoding="utf-8")
    return tmp_path


def skipping(counterpart: str) -> str:
    return (f"import conftest\n\n\n@conftest.skipped_on_windows({counterpart!r})\n"
            f"def test_it():\n    pass\n")


def together(*counterparts: str) -> str:
    """A skip naming every one of `counterparts`, which together check its test."""
    named = ", ".join(repr(counterpart) for counterpart in counterparts)
    return (f"import conftest\n\n\n@conftest.skipped_on_windows({named})\n"
            f"def test_it():\n    pass\n")


def machinery(helper: str, why: str = "a pseudo-terminal") -> str:
    """A test kept off Windows naming `helper`, whose body calls the planted helper."""
    return ("import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
            f"@conftest.posix_test_machinery({helper!r}, {why!r})\n"
            "def test_it():\n    a_pseudo_terminal()\n")


WELL_FORMED = (
    f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_checked_on_windows",
    f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::TestGrouped::test_method",
    f"{TESTS_DIR.name}/{UNMARKED_MODULE}::test_anything",
)


@pytest.mark.parametrize("counterpart", WELL_FORMED)
def test_a_skip_naming_a_test_that_runs_on_windows_is_allowed_and_its_control_is_not(
        planted_root: Path, counterpart: str):
    assert skip_problems(skipping(counterpart), planted_root) == []
    # The same skip with only the test's name changed to one nothing defines.
    missing = counterpart.rsplit(conftest.COUNTERPART_SEPARATOR, 1)[0] + "::test_nobody_wrote"
    assert skip_problems(skipping(missing), planted_root)


def test_a_skip_naming_several_tests_that_run_on_windows_is_allowed_and_its_control_is_not(
        planted_root: Path):
    # Every counterpart is checked: the same skip with only its last
    # counterpart changed to one nothing defines is reported.
    assert skip_problems(together(*WELL_FORMED), planted_root) == []
    *kept, last = WELL_FORMED
    missing = last.rsplit(conftest.COUNTERPART_SEPARATOR, 1)[0] + "::test_nobody_wrote"
    assert skip_problems(together(*kept, missing), planted_root)


#: A test kept off Windows by `posix_test_machinery` that reaches the helper
#: it names, by each route the check follows, with `{helper}` where the
#: helper is written.
MACHINERY_REACHED = {
    "in its own body":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it():\n    a_pseudo_terminal()\n",
    "through an attribute of its module":
        "import conftest\nimport test_planted_machinery as machinery\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it():\n    machinery.a_pseudo_terminal()\n",
    "through a name it was imported under":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal as pty\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it():\n    pty()\n",
    "through a fixture its own module defines":
        "import conftest\nimport pytest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "@pytest.fixture\ndef terminal():\n    return a_pseudo_terminal()\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it(terminal):\n    pass\n",
    "through a fixture the helper's module defines":
        "import conftest\nfrom test_planted_machinery import a_terminal_fixture\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it(a_terminal_fixture):\n    pass\n",
    "through a function its own module defines":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "def opened():\n    return a_pseudo_terminal()\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it():\n    opened()\n",
    "through a function the helper's module defines":
        "import conftest\nfrom test_planted_machinery import through_the_helpers_module\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "def test_it():\n    through_the_helpers_module()\n",
    "with the marker bound to a module-level name":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n"
        "MACHINERY = conftest.posix_test_machinery({helper}, 'a pty')\n"
        "ALSO_MACHINERY = MACHINERY\n\n\n"
        "@ALSO_MACHINERY\ndef test_it():\n    a_pseudo_terminal()\n",
    "with the marker in a pytest.param's marks":
        "import conftest\nimport pytest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "@pytest.mark.parametrize('case', [1, pytest.param(2, marks="
        "conftest.posix_test_machinery({helper}, 'a pty'))])\n"
        "def test_it(case):\n    a_pseudo_terminal()\n",
    "with the marker in its module's pytestmark":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n"
        "pytestmark = [conftest.posix_test_machinery({helper}, 'a pty')]\n\n\n"
        "def test_it():\n    a_pseudo_terminal()\n",
    "with the marker in its class's pytestmark":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "class TestIt:\n"
        "    pytestmark = conftest.posix_test_machinery({helper}, 'a pty')\n\n"
        "    def test_it(self):\n        a_pseudo_terminal()\n",
    "with the marker on its class":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n\n"
        "@conftest.posix_test_machinery({helper}, 'a pty')\n"
        "class TestIt:\n"
        "    def test_it(self):\n        a_pseudo_terminal()\n",
}


@pytest.mark.parametrize("route", sorted(MACHINERY_REACHED))
def test_a_machinery_skip_whose_test_reaches_its_helper_is_allowed_and_its_control_is_not(
        planted_root: Path, route: str):
    # The same test, with only the helper changed to one its module defines
    # and the test does not reach, is reported: reaching is what passes it.
    source = MACHINERY_REACHED[route]
    assert skip_problems(source.format(helper=repr(MACHINERY_HELPER)),
                         planted_root) == []
    assert skip_problems(source.format(helper=repr(UNREACHED_HELPER)),
                         planted_root)


#: A helper of each kind the planted module defines, each named by a test
#: that reaches it, with the same test naming the unreached helper as its
#: control.
MACHINERY_KINDS = {
    "a constant": ("MACHINERY_CONSTANT", "    assert MACHINERY_CONSTANT\n"),
    "a class": ("Terminal", "    Terminal()\n"),
}


@pytest.mark.parametrize("kind", sorted(MACHINERY_KINDS))
def test_a_machinery_skip_may_name_a_constant_or_a_class(planted_root: Path,
                                                         kind: str):
    name, body = MACHINERY_KINDS[kind]

    def marking(helper: str) -> str:
        return (f"import conftest\nfrom test_planted_machinery import {name}\n\n\n"
                f"@conftest.posix_test_machinery({helper!r}, 'a fifo')\n"
                f"def test_it():\n{body}")

    named = f"{TESTS_DIR.name}/{MACHINERY_MODULE}{conftest.COUNTERPART_SEPARATOR}{name}"
    assert skip_problems(marking(named), planted_root) == []
    assert skip_problems(marking(UNREACHED_HELPER), planted_root)


PLANTED_VIOLATIONS = {
    "a counterpart in a module that does not exist":
        skipping(f"{TESTS_DIR.name}/test_nobody_wrote.py::test_checked_on_windows"),
    "a counterpart naming a test its module does not define":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_nobody_wrote"),
    "a counterpart that is itself skipped on Windows":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_skipped_there_too"),
    "a counterpart that is itself posix_only":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_posix_only_there"),
    "a counterpart skipped on Windows through a module-level name":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_skipped_through_a_name"),
    "a counterpart posix_only through a name bound to another":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_posix_only_through_a_name"),
    "a counterpart posix_only in a pytest.param's marks":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_posix_only_in_a_param"),
    "a counterpart skipped on Windows in params held in a name":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}"
                 f"::test_skipped_in_a_param_through_a_name"),
    "a counterpart whose class's pytestmark is posix_only":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::TestKeptOff::test_method"),
    "a counterpart whose module's pytestmark is posix_only":
        skipping(f"{TESTS_DIR.name}/{MARKED_MODULE}::test_anything"),
    "a counterpart not written as path::test_name":
        skipping("the test that checks the same thing"),
    "a counterpart held in a name rather than written":
        "import conftest\nWHO = 'x'\n\n\n@conftest.skipped_on_windows(WHO)\ndef test_it():\n    pass\n",
    "a skipif asking sys.platform":
        "import sys\nimport pytest\n\n\n@pytest.mark.skipif(sys.platform == 'win32', reason='no terminal')\n"
        "def test_it():\n    pass\n",
    "a skipif asking os.name in pytestmark":
        "import os\nimport pytest\n\npytestmark = pytest.mark.skipif(os.name == 'nt', reason='no terminal')\n",
    "a skipif on the suite's own answer":
        "import conftest\nimport pytest\n\n\n@pytest.mark.skipif(conftest.ON_WINDOWS, reason='x')\n"
        "def test_it():\n    pass\n",
    "a skip under an if asking the system":
        "import os\nimport pytest\n\n\ndef test_it():\n    if os.name == 'nt':\n        pytest.skip('no terminal')\n",
    "an importorskip of a module one system lacks":
        "import pytest\n\n\ndef test_it():\n    pytest.importorskip('termios')\n",
    "a posix_only naming a module outside the platform layer":
        "import conftest\n\n\n@conftest.posix_only('story_picker', 'a pseudo-terminal')\n"
        "def test_it():\n    pass\n",
    "a posix_only naming its module through a name":
        "import conftest\nWHICH = 'terminal_input'\n\n\n"
        "@conftest.posix_only(WHICH, 'a pseudo-terminal')\ndef test_it():\n    pass\n",
    "a posix_only giving no reason":
        "import conftest\n\n\n@conftest.posix_only('terminal_input', '')\n"
        "def test_it():\n    pass\n",
    "a unittest skip asking the platform module":
        "import platform\nimport unittest\n\n\n@unittest.skipIf(platform.system() == 'Windows', 'x')\n"
        "def test_it():\n    pass\n",
    "a counterpart kept off Windows by posix_test_machinery":
        skipping(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_on_posix_machinery"),
    "a skip naming no counterpart":
        "import conftest\n\n\n@conftest.skipped_on_windows()\ndef test_it():\n    pass\n",
    "a second counterpart naming a test its module does not define":
        together(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_checked_on_windows",
                 f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_nobody_wrote"),
    "a second counterpart that is itself kept off Windows":
        together(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_checked_on_windows",
                 f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_posix_only_there"),
    "a first counterpart that is itself kept off Windows":
        together(f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_skipped_there_too",
                 f"{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_checked_on_windows"),
    "a second counterpart held in a name rather than written":
        "import conftest\nWHO = 'x'\n\n\n@conftest.skipped_on_windows("
        f"'{TESTS_DIR.name}/{COUNTERPART_MODULE}::test_checked_on_windows', WHO)\n"
        "def test_it():\n    pass\n",
    "a machinery marker whose helper is held in a name":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n"
        f"WHICH = {MACHINERY_HELPER!r}\n\n\n"
        "@conftest.posix_test_machinery(WHICH, 'a pseudo-terminal')\n"
        "def test_it():\n    a_pseudo_terminal()\n",
    "a machinery marker whose helper is not tests/<module>.py::<name>":
        machinery("a pseudo-terminal helper"),
    "a machinery marker whose helper's module is not under tests/":
        machinery(f"scripts/{MACHINERY_MODULE}::a_pseudo_terminal"),
    "a machinery marker whose helper's module does not exist":
        machinery(f"{TESTS_DIR.name}/test_nobody_wrote.py::a_pseudo_terminal"),
    "a machinery marker naming a helper its module does not define":
        machinery(f"{TESTS_DIR.name}/{MACHINERY_MODULE}::nobody_wrote"),
    "a machinery marker naming a helper its module only imports":
        machinery(f"{TESTS_DIR.name}/{MACHINERY_MODULE}::pytest"),
    "a machinery marker naming a helper the marked test does not reach":
        machinery(UNREACHED_HELPER),
    "a machinery marker giving no reason":
        machinery(MACHINERY_HELPER, why=""),
    "a machinery marker giving its reason through a name":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n"
        "WHY = 'a pseudo-terminal'\n\n\n"
        f"@conftest.posix_test_machinery({MACHINERY_HELPER!r}, WHY)\n"
        "def test_it():\n    a_pseudo_terminal()\n",
    "a machinery marker in a module's pytestmark, one of whose tests does not reach it":
        "import conftest\nfrom test_planted_machinery import a_pseudo_terminal\n\n"
        f"pytestmark = conftest.posix_test_machinery({MACHINERY_HELPER!r}, 'a pty')\n\n\n"
        "def test_reaching():\n    a_pseudo_terminal()\n\n\n"
        "def test_not_reaching():\n    pass\n",
}


@pytest.mark.parametrize("name", sorted(PLANTED_VIOLATIONS))
def test_the_rule_reports_each_planted_violation(planted_root: Path, name: str):
    assert skip_problems(PLANTED_VIOLATIONS[name], planted_root), name


def test_a_skip_for_another_reason_and_a_windows_only_test_are_not_reported(
        planted_root: Path):
    # Skips that do not decide by the system, and the marker for a test of
    # what only Windows can do, beside the planted direct skip above.
    allowed = (
        "import shutil\nimport pytest\nimport conftest\n\n\n"
        "@pytest.mark.skipif(shutil.which('jq') is None, reason='jq is not installed')\n"
        "def test_a():\n    pass\n\n\n"
        "@conftest.windows_only('the console mode call')\n"
        "def test_b():\n    pass\n\n\n"
        f"@conftest.posix_only({operating_system.LAYER[-1]!r}, 'what POSIX does')\n"
        "def test_d():\n    pass\n\n\n"
        "def test_c():\n    pytest.importorskip('yaml')\n"
    )
    assert skip_problems(allowed, planted_root) == []


def test_conftest_defines_the_markers_the_rule_reads():
    # The exemption for the markers' own bodies is spent on definitions that
    # exist, and the same bodies read outside a definition of that name are
    # reported, so the exemption is what keeps conftest clean.
    source = (TESTS_DIR / "conftest.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    defined = {node.name for node in ast.walk(tree)
               if isinstance(node, ast.FunctionDef)}
    assert set(MARKERS) <= defined
    assert skip_problems(source, HARNESS_ROOT) == []
    renamed = source
    for marker in MARKERS:
        renamed = renamed.replace(f"def {marker}(", f"def renamed_{marker}(")
    assert skip_problems(renamed, HARNESS_ROOT)
