import ast
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

HARNESS_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_ROOT / "orchestration"))
# This directory too, explicitly rather than relied on: pytest prepends it when
# it imports this file, but a nested run under a different import mode would
# not, and a ceiling that silently failed to install is exactly the quiet
# disappearance it exists to prevent.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import context_assembler  # noqa: E402
import harness_config  # noqa: E402
import markdown_fences  # noqa: E402
import plan_approval  # noqa: E402
import plan_mandate  # noqa: E402
import story_coordinator  # noqa: E402
import story_inspection  # noqa: E402
import worktrees  # noqa: E402

# --------------------------------------------------------------------------
# The ceiling on inconclusive results.
#
# Installed from the one statement of its hooks in `tests/machine_load.py`
# rather than imported or re-declared here hook by hook: pytest finds a hook by
# looking for it as an attribute of this module, the bodies belong beside the
# helper whose reports they count, and the suites
# `tests/test_no_test_bounds_the_machine.py` builds install the same set the
# same way, so a hook added there reaches this file and those suites alike.
# `tests/machine_load.py` says what the distinction is and why the ceiling is
# not advisory; `tests/test_no_test_bounds_the_machine.py` shows it firing.
# --------------------------------------------------------------------------
import machine_load  # noqa: E402

machine_load.install_the_ceiling(globals())

# --------------------------------------------------------------------------
# The suite's own split into shares.
#
# `tests/whole_module_split.py` deals each of CI's Windows shares whole test
# modules, and says how. It is registered as a plugin of its own rather than
# bound into this module's namespace as the ceiling's hooks are, because
# several of its hooks have the names the ceiling's have, and a module holds
# one function under a name. Given none of its options it changes nothing.
# Named rather than imported here first: pytest rewrites the assertions of a
# plugin it imports itself, and warns of one imported before it could.
# --------------------------------------------------------------------------
pytest_plugins = ["whole_module_split"]


# --------------------------------------------------------------------------
# Running on every system.
#
# The suite runs on Windows as well as on macOS and Linux. Which system it is
# on is the platform layer's question and is asked there, not again here; a
# test that must skip on one system says so through the markers below,
# and a fake program a test starts is one both systems run: a Python file
# started through the interpreter running the suite, never a file with a
# shebang put on PATH, which Windows will not start.
# --------------------------------------------------------------------------
import command_words  # noqa: E402
import launching  # noqa: E402
import operating_system  # noqa: E402

#: Whether the suite is running on Windows, as the platform layer answers it.
ON_WINDOWS = operating_system.running() == operating_system.WINDOWS

#: The separator between a module's path and a test's name in a counterpart
#: a Windows skip names: `tests/test_x.py::test_y`, as pytest names a test.
COUNTERPART_SEPARATOR = "::"


def _listed(words: Sequence[str]) -> str:
    """`words` as a sentence lists them: `a`, `a and b`, `a, b and c`."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def skipped_on_windows(*counterparts: str):
    """Skip a test on Windows, naming the tests that check the same thing there.

    Each of `counterparts` is a test as pytest names it from the repository
    root, `tests/<module>.py::<test>`. One, where one test checks on Windows
    everything the skipped test checks; several, where no one test does and
    they do together, and the reason says so. The testing standard allows a
    skip on Windows only where other tests check the same behaviour on
    Windows, and never names a control as its case's counterpart: a control
    checks that its case can fail, not what its case checks.
    tests/test_a_windows_skip_names_the_test_that_checks_windows.py holds every
    use of this marker to naming tests that exist and run on Windows.
    """
    if not counterparts:
        raise TypeError("skipped_on_windows names at least one counterpart")
    together = " together" if len(counterparts) > 1 else ""
    return pytest.mark.skipif(
        ON_WINDOWS,
        reason=f"checked on Windows by {_listed(counterparts)}{together}")


def posix_test_machinery(helper: str, why: str):
    """Skip a test on Windows: it needs test machinery only macOS and Linux have.

    For a test whose subject needs a facility only those systems give a test
    — a pseudo-terminal, a process group, a fifo, a file name only their file
    systems hold — and only where no harness code the test reaches goes
    unchecked on Windows by the skip. `helper` names the helper, fixture or
    constant under `tests/` that needs the facility, as
    `tests/<module>.py::<name>`, and `why` says what it needs. A control is
    kept off Windows this way exactly where the case it controls is, because
    the control drives the same machinery. Like `skipped_on_windows` and
    `posix_only`, it keeps the test off Windows, so no skip may name a test it
    marks as a counterpart.
    tests/test_a_windows_skip_names_the_test_that_checks_windows.py holds every
    use of this marker to naming a helper the marked test reaches, and a reason.
    """
    return pytest.mark.skipif(
        ON_WINDOWS,
        reason=f"needs {helper}, which uses what only macOS and Linux give a "
               f"test: {why}")


def windows_only(why: str):
    """Skip a test everywhere but Windows: what it calls exists only there.

    For the Windows half of a platform module calling Windows itself. The
    logic deciding which half runs is tested on every system by naming the
    system to the module, and is never marked this way.
    """
    return pytest.mark.skipif(
        not ON_WINDOWS, reason=f"calls Windows itself, which only Windows has: {why}")


class _AbsentModule:
    """Stands in for a module this system does not have, and says so when used.

    So a test module that drives a pseudo-terminal or a POSIX terminal mode
    still loads on Windows: what it cannot do there fails at the test that
    does it, naming the module, rather than stopping the whole suite from
    loading.
    """

    def __init__(self, name: str, error: ImportError):
        self._name = name
        self._error = error

    def __getattr__(self, attribute: str):
        raise ModuleNotFoundError(
            f"{self._name}.{attribute} was used, and {self._name} does not "
            f"exist on this system: {self._error}")


def module_where_it_exists(name: str):
    """The module `name`, or a stand-in raising where it is used if it is absent.

    For the modules that exist on one system only — `pty`, `termios`, `fcntl`
    — which a test module imports where it loads.
    """
    try:
        return importlib.import_module(name)
    except ImportError as error:
        return _AbsentModule(name, error)


def interpreter_command(script: Path, *arguments: str) -> str:
    """A configured command that runs `script` through the suite's interpreter.

    Joined by the running system's own rules, which the harness splits it back
    by, so the command a test configures is one both systems start.
    """
    return command_words.join([sys.executable, str(script), *arguments])


def a_program(directory: Path, name: str) -> Path:
    """An empty file named `name` in `directory`, standing in for a program.

    For the tests of how a program the harness starts is found, which drive
    what only Windows does on every system by naming the system to the lookup:
    the lookup reads only whether a file of that name is there, so an empty
    one is a program to it.
    """
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / name
    program.write_bytes(b"")
    return program


def fake_claude_environment(script: Path, environ=None) -> dict:
    """An environment in which the harness starts `script` as Claude Code.

    `script` is a Python file standing in for the CLI. It is named through
    `launching.CLAUDE_COMMAND_VARIABLE`, which names the command started in
    place of `claude` on every system, and started through the interpreter
    running the suite, so the same fake runs on Windows, where a file named
    `claude` on PATH is not a program. `environ` is the environment to start
    from, the process's own where it is None.
    """
    environment = dict(os.environ if environ is None else environ)
    environment[launching.CLAUDE_COMMAND_VARIABLE] = interpreter_command(script)
    return environment


def posix_only(module: str, why: str):
    """Skip a test on Windows: it tests the POSIX half of `module` calling POSIX.

    For the macOS and Linux half of a platform module calling what only those
    systems have — a pseudo-terminal, a terminal mode, a process group, a POSIX
    lock. The testing standard skips a test of what only one system can do on
    the other system, for the reason that it cannot run there. `module` is the
    platform module whose POSIX half the test calls, named as
    `operating_system.LAYER` names it, and its Windows half has tests of its
    own. The logic deciding which half runs is tested on every system by naming
    the system to the module, and is never marked this way.
    tests/test_a_windows_skip_names_the_test_that_checks_windows.py holds every
    use of this marker to naming a module of the layer.
    """
    return pytest.mark.skipif(
        ON_WINDOWS,
        reason=f"calls {module}'s POSIX half, which Windows does not have: {why}")


# --------------------------------------------------------------------------
# Where a marker is applied.
#
# Which tests a call of one of the markers above marks, read from a module's
# source rather than from a collection, so a module is read the same way on
# every system whichever tests its markers skip there. Its one home is here:
# tests/test_a_windows_skip_names_the_test_that_checks_windows.py reads it to
# find the tests a skip keeps off Windows, and
# tests/test_the_whole_suite_runs_on_windows_in_ci.py to find the modules
# that mark a test with `windows_only`.
# --------------------------------------------------------------------------

#: The name pytest reads a module's or a class's marks from.
PYTESTMARK = "pytestmark"


def called_name(node: ast.Call) -> str:
    """The name a call is made by, however qualified."""
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def parent_nodes(tree: ast.Module) -> dict[ast.AST, ast.AST]:
    """Each node of `tree` beside the node holding it."""
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def assigned(statement: ast.stmt) -> tuple[list[str], ast.AST | None]:
    """The names `statement` binds by assignment, and the value it binds them to."""
    if isinstance(statement, ast.Assign):
        return ([target.id for target in statement.targets
                 if isinstance(target, ast.Name)], statement.value)
    if (isinstance(statement, ast.AnnAssign) and statement.value is not None
            and isinstance(statement.target, ast.Name)):
        return [statement.target.id], statement.value
    return [], None


def tests_in(definition: ast.AST) -> list[ast.AST]:
    """The tests `definition` is: itself, or every test a class holds."""
    if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return [definition]
    if isinstance(definition, ast.ClassDef):
        held = []
        for node in definition.body:
            if isinstance(node, ast.ClassDef) or (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name.startswith("test")):
                held += tests_in(node)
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
            marked += tests_in(node)
        elif isinstance(node, ast.ClassDef):
            marked += _decorated_through(node.body, names)
    return marked


def _bound_through(scope: list[ast.stmt], names: set[str]) -> set[str]:
    """`names` with every name `scope` binds to a value naming one of them."""
    names = set(names)
    while True:
        grown = set(names)
        for statement in scope:
            bound, value = assigned(statement)
            if value is not None and _references(value, grown):
                grown.update(bound)
        if grown == names:
            return names
        names = grown


def _held_by_pytestmark(scope_owner: ast.AST, tree: ast.Module,
                        names: set[str]) -> list[ast.AST]:
    """Every test a `pytestmark` holding one of `names` covers, from `scope_owner` down.

    `names` are those `scope_owner`'s own statements bind to the marker call.
    Where they reach `pytestmark`, every test of the module, or of the class
    `scope_owner` is, is covered; and each class beneath it at any depth whose
    own statements bind its `pytestmark` to one of those names, grown again
    over that class's body, has its tests covered too.
    """
    covered = []
    if PYTESTMARK in names:
        covered += (tests_in(scope_owner) if isinstance(scope_owner, ast.ClassDef)
                    else [test for statement in tree.body
                          for test in tests_in(statement)])
    for node in scope_owner.body:
        if isinstance(node, ast.ClassDef):
            covered += _held_by_pytestmark(node, tree,
                                           _bound_through(node.body, names))
    return covered


def marked_tests(node: ast.Call, tree: ast.Module,
                 parents: dict[ast.AST, ast.AST]) -> list[ast.AST]:
    """The tests the marker call `node` marks.

    The definition it decorates, a test a class it decorates holds, every
    test a `pytestmark` it is bound to covers, or every test decorated through
    a name it is bound to — directly, in a `pytest.param`'s marks, or through
    another name bound to that one. A name it is bound to that a module's or
    a class's `pytestmark` then holds, directly or through another such name,
    marks every test that `pytestmark` covers, a class's naming a module-level
    name among them. A marker applied inside a test's own body marks that
    test. `parents` is `parent_nodes(tree)`.
    """
    child, ancestor = node, parents.get(node)
    while ancestor is not None:
        if isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
            if child in ancestor.decorator_list:
                return tests_in(ancestor)
            return [ancestor] if ancestor.name.startswith("test") else []
        if isinstance(ancestor, (ast.Assign, ast.AnnAssign)):
            scope_owner = parents.get(ancestor)
            scope = getattr(scope_owner, "body", tree.body)
            names, _ = assigned(ancestor)
            if PYTESTMARK in names:
                if isinstance(scope_owner, ast.ClassDef):
                    return tests_in(scope_owner)
                return [test for statement in tree.body
                        for test in tests_in(statement)]
            bound = _bound_through(scope, set(names))
            covered = (_held_by_pytestmark(scope_owner, tree, bound)
                       if isinstance(scope_owner, (ast.Module, ast.ClassDef))
                       else [])
            marked = []
            for test in covered + _decorated_through(tree.body, bound):
                if not any(test is listed for listed in marked):
                    marked.append(test)
            return marked
        child, ancestor = ancestor, parents.get(ancestor)
    return []


def tests_marked_by(tree: ast.Module, marker: str) -> list[ast.AST]:
    """Every test a call of the marker named `marker` marks in `tree`.

    A call that marks no test — the marker's own definition holds none, and
    a source written into a string is not a call — adds nothing.
    """
    parents = parent_nodes(tree)
    return [test for node in ast.walk(tree)
            if isinstance(node, ast.Call) and called_name(node) == marker
            for test in marked_tests(node, tree, parents)]


def posix_shell() -> str:
    """The POSIX shell a fake written as a shell script is started through.

    `/bin/sh` on macOS and Linux, the program every such fake's first line
    named. On Windows, the `sh` Git for Windows installs, which the harness's
    documented prerequisites already require: found beside the `git` on PATH,
    else as `sh` on PATH.
    """
    if not ON_WINDOWS:
        return "/bin/sh"
    git = shutil.which("git")
    if git:
        for directory in Path(git).resolve().parents:
            for candidate in (directory / "bin" / "sh.exe",
                              directory / "usr" / "bin" / "sh.exe"):
                if candidate.is_file():
                    return str(candidate)
    found = shutil.which("sh")
    if found:
        return found
    raise RuntimeError(
        "no POSIX shell was found: on Windows the suite needs Git for Windows, "
        "whose sh starts the fakes written as shell scripts")


def shell_argv(script: Path, *arguments: str) -> list[str]:
    """The words that start a fake written as a shell script, naming its shell.

    Never by the script's first line, which Windows does not read. The path is
    written with forward slashes, which a POSIX shell reads on every system.
    """
    return [posix_shell(), launching.posix_path(script), *arguments]


def _without_spaces(path: str) -> str:
    """`path` in a form holding no space, where Windows can give one.

    Git for Windows installs under `C:\\Program Files`, and a configured
    command naming its shell there is quoted by Windows' rules, which a
    fixture writing the command into a YAML line as it stands would have YAML
    read as a quoted scalar. Windows' short name for the same file holds no
    space, so the command carries no quote. Where Windows gives no short name
    the path is answered as it is. Never asked on macOS or Linux.
    """
    if not any(character.isspace() for character in path):
        return path
    import ctypes

    size = ctypes.windll.kernel32.GetShortPathNameW(path, None, 0)
    if not size:
        return path
    buffer = ctypes.create_unicode_buffer(size)
    if not ctypes.windll.kernel32.GetShortPathNameW(path, buffer, size):
        return path
    return buffer.value


def shell_command(script: Path, *arguments: str) -> str:
    """A configured command that starts a shell-script fake by naming its shell.

    Joined by the running system's own rules, which the harness splits it back
    by. On Windows the shell is named by a path holding no space where Windows
    gives one, so the command is written into a configuration line unquoted.
    """
    argv = shell_argv(script, *arguments)
    if ON_WINDOWS:
        argv[0] = _without_spaces(argv[0])
    return command_words.join(argv)


def shell_program(script: Path, *, write: bool = True) -> Path:
    """The program, started as one word, that runs the shell-script fake `script`.

    For what the harness starts as a single program rather than splitting as
    a configured command: a verification runner, which stands in for a suite
    command's first word, and a command whose absence a test makes by removing
    it, which must fail to start rather than start a shell that cannot find
    it. On macOS and Linux that program is `script` itself, which its
    `#!/bin/sh` first line starts, as every such fake always was. Windows
    reads no first line, so there the program is a command script written
    beside `script`, its name with `.cmd` appended, that starts `script`
    through `posix_shell()` with every argument it was given; removing the
    program is removing that file. Where `write` is false only the program's
    path is answered, for a target configured to name a program its machine
    does not have yet.
    """
    if not ON_WINDOWS:
        return script
    launcher = script.with_name(script.name + ".cmd")
    if not write:
        return launcher
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(f'@"{posix_shell()}" "%~dp0{script.name}" %*\r\n',
                        encoding="utf-8")
    return launcher


# --------------------------------------------------------------------------
# A fake as a configured command, and a configured command in a configuration
# line.
#
# One home for each, which every module configuring a fake takes it from: a
# fix one system needs, made in a copy, leaves the other copies failing there.
# The second is the harness's own writer of a configured value, so the suite
# writes a command into a line exactly as l5-init does and states no rule of
# its own for it. tests/test_a_shared_test_idiom_has_one_home.py reports a
# second definition, and a module writing a command into a line by a rule of
# its own.
# --------------------------------------------------------------------------


def fake_command(command) -> str:
    """The configured command that runs the fake `command`.

    A path is a fake written as a shell script, started by naming its shell
    through `shell_command`, which both systems start, since Windows does not
    read a script's first line. It is started that way whether or not anything
    has been written at the path yet, so a fixture may configure a fake before
    it writes it. Text is configured exactly as written: a command already
    joined, or one nothing can start, which a test hands over as text.
    """
    if isinstance(command, Path):
        return shell_command(command)
    return str(command)


def yaml_command(command) -> str:
    """`command` as written after `key: ` in a configuration line, reading back whole.

    What `harness_config.written_value`, the harness's one writer of a
    configured value, answers for it: the command bare where the configuration
    reader reads it back bare, otherwise enclosed in a quote it does not hold.
    A command joined by Windows' rules opens with a double quote wherever its
    first word holds a space, and ends with one wherever its last does; the
    writer gives the text the reader reads back as exactly that command. A
    command no line can hold raises the writer's refusal, naming it and why.
    """
    return harness_config.written_value(str(command))


#: The fake verification runner's script: it prints the words it was given on
#: one line and succeeds, as `/bin/echo` did where a test named that.
ECHOING_RUNNER = '#!/bin/sh\necho "$@"\n'


def echoing_runner(directory: Path) -> Path:
    """A verification runner, written under `directory`, that prints its arguments.

    It exits 0, so the suite command it stands in front of passes, and what it
    prints is the command it was handed. Started as one word through
    `shell_program`, as the harness starts a verification runner, so the same
    fake runs on Windows, which has no `/bin/echo`.
    """
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / "echoing-runner.sh"
    script.write_text(ECHOING_RUNNER, encoding="utf-8")
    script.chmod(0o755)
    return shell_program(script)


def shared_into(target: Path, at: Path) -> None:
    """Put the real `target` at `at` in a tree a test builds, as cheaply as the system allows.

    A symlink on macOS and Linux, as every fixture sharing the real thing
    always made. On Windows a symlink needs Developer Mode or an elevated
    process, so where one cannot be made the target is copied instead — never
    linked by a junction, which a cleanup that followed it would empty. A copy
    takes a current access time, as the testing standard asks of every copy a
    test makes.
    """
    try:
        at.symlink_to(target, target_is_directory=target.is_dir())
        return
    except OSError:
        if not ON_WINDOWS:
            raise
    if target.is_dir():
        shutil.copytree(target, at, symlinks=True,
                        copy_function=story_coordinator.copy_with_current_access_time)
    else:
        shutil.copyfile(target, at)


#: Everyone, as Windows names the group every user is in, whose right to
#: list a directory `refuse_listing` denies there.
_EVERYONE = "*S-1-1-0"


def refuse_listing(directory: Path) -> None:
    """Make `directory` one this process can write into and cannot list.

    No read bit on macOS and Linux, as every such fixture always set. Windows
    keeps no such bit on a directory, so there the right to list it is denied
    to everyone. A caller still checks the directory really refuses, because a
    process with the privilege to read past it lists it anyway.
    """
    if not ON_WINDOWS:
        directory.chmod(0o300)
        return
    subprocess.run(["icacls", str(directory), "/deny", f"{_EVERYONE}:(RD)"],
                   check=True, capture_output=True)


def allow_listing(directory: Path) -> None:
    """Undo `refuse_listing`, so `directory` can be listed and removed again."""
    if not ON_WINDOWS:
        directory.chmod(0o700)
        return
    subprocess.run(["icacls", str(directory), "/remove:d", _EVERYONE],
                   check=True, capture_output=True)


def refuse_reading(path: Path) -> None:
    """Make the file `path` one this process cannot read.

    No permission bits at all on macOS and Linux, as every such fixture always
    set. Windows keeps no read bit on a file, so there the right to read its
    data is denied to everyone. A caller still checks the file really refuses,
    because a process with the privilege to read past it reads it anyway.
    """
    if not ON_WINDOWS:
        path.chmod(0o000)
        return
    subprocess.run(["icacls", str(path), "/deny", f"{_EVERYONE}:(RD)"],
                   check=True, capture_output=True)


def allow_reading(path: Path) -> None:
    """Undo `refuse_reading`, so `path` can be read and removed again."""
    if not ON_WINDOWS:
        path.chmod(0o644)
        return
    subprocess.run(["icacls", str(path), "/remove:d", _EVERYONE],
                   check=True, capture_output=True)


#: The program that starts a harness script on Windows with a stand-in for a
#: terminal on its standard input. Windows has no pseudo-terminal a test can
#: hand a child, so the stand-in answers that standard input is a terminal and
#: reads the replies from the file the test wrote them to; everything else is
#: the stream's own. The script is run as the main module, with its own
#: directory first on the import path, as starting it by its path would.
TERMINAL_STAND_IN = (
    "import os, runpy, sys\n"
    "class Terminal:\n"
    "    def __init__(self, stream):\n"
    "        self._stream = stream\n"
    "    def isatty(self):\n"
    "        return True\n"
    "    def __iter__(self):\n"
    "        return iter(self._stream)\n"
    "    def __getattr__(self, name):\n"
    "        return getattr(self._stream, name)\n"
    "sys.stdin = Terminal(sys.stdin)\n"
    "sys.argv = sys.argv[1:]\n"
    "sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)


def run_at_a_terminal(command: Sequence[str], *, reply: str | None = None,
                      **options) -> subprocess.CompletedProcess:
    """Run `command` with a terminal for its standard input, the replies waiting.

    `command` is an interpreter and a harness script, then its arguments.
    `reply` is what the developer types, the approving answer where it is None.
    On macOS and Linux this is `a_terminal_for_stdin`'s pseudo-terminal,
    exactly as the modules calling it always ran. On Windows, which has none,
    the script starts through `TERMINAL_STAND_IN` with the replies in a file,
    cut where a reply types `END_OF_INPUT`, so the end of the file is the end
    of input where a pty would have delivered it. Every other option is
    `subprocess.run`'s; text is decoded as UTF-8, which is what every harness
    entry point writes, wherever a caller asks for text and names no encoding.
    """
    reply = APPROVES if reply is None else reply
    command = [str(word) for word in command]
    if (options.get("text") or options.get("universal_newlines")) \
            and "encoding" not in options:
        options["encoding"] = "utf-8"
    if not ON_WINDOWS:
        with a_terminal_for_stdin(reply) as stdin:
            return subprocess.run(command, stdin=stdin, **options)
    import tempfile

    with tempfile.TemporaryFile() as replies:
        replies.write(reply.partition(END_OF_INPUT)[0].encode("utf-8"))
        replies.seek(0)
        return subprocess.run(
            [command[0], "-c", TERMINAL_STAND_IN, *command[1:]],
            stdin=replies, **options)


# --------------------------------------------------------------------------
# A terminal held in this process, and the short account a run prints.
#
# A stream that answers it is a terminal and keeps what was written to it is
# what a test hands code that behaves differently at a terminal: the story
# list drawn by l5-run, the console a usage-limit question writes to on
# Windows, the replies a terminal holds on a system with no pty, and the run's
# own short account, which draws colour and redraws a line in place only
# there. One class, here, rather than one per module.
#
# The readers below find the parts of the account a run prints — its header
# between two rules, the lines that follow it, and the summary between the
# last two rules — by the rule `run_display` draws, read off the module that
# draws it, so no test types the rule or its length.
# --------------------------------------------------------------------------
import run_display  # noqa: E402


class ATerminalStream(io.StringIO):
    """A stream that says it is a terminal and keeps what was written to it.

    Read back with `getvalue`. Given `text`, it holds that text for a reader
    to its end, after which a read returns nothing — the end of input a pty
    gives after the replies it was handed. `encoding` is the encoding it says
    it takes: None, as an in-memory stream says, unless a test names one, such
    as an encoding that cannot encode a symbol the run's account draws.
    """

    def __init__(self, text: str = "", *, encoding: str | None = None):
        super().__init__(text)
        self._encoding = encoding

    @property
    def encoding(self):
        return self._encoding

    def isatty(self) -> bool:
        return True


def _rule_ends(line: str) -> bool:
    """Whether `line` ends in a rule the run's account draws, the symbol or
    its stand-in repeated across the line bound. A rule a terminal shares with
    a prompt printed before it sits at the end of that prompt's line."""
    stripped = line.rstrip()
    return any(stripped.endswith(mark * run_display.LINE_BOUND)
               for mark in run_display.SYMBOLS[run_display.RULE])


def _is_a_rule(line: str) -> bool:
    """Whether `line` is a rule the run's account draws, and nothing else."""
    return any(line.strip() == mark * run_display.LINE_BOUND
               for mark in run_display.SYMBOLS[run_display.RULE])


@dataclass
class PrintedAccount:
    """The parts of the short account a run printed.

    `header` is what the header holds between its two rules; `body` every
    line after the header's closing rule up to the summary's opening rule, or
    to the end where no summary was printed; `summary` what the summary holds
    between its two rules, empty where none was printed; `opens_with_header`
    whether the header's opening rule is the first line printed; and
    `ends_with_summary` whether the summary's closing rule is the last.
    """

    header: list[str]
    body: list[str]
    summary: list[str]
    opens_with_header: bool
    ends_with_summary: bool


def printed_account(text: str) -> PrintedAccount:
    """The account a run printed in `text`, read by its rules.

    Fails where `text` holds no header set off by two rules, so a test reading
    the parts never reads them out of output that has none.
    """
    lines = text.splitlines()
    rules = [index for index, line in enumerate(lines) if _rule_ends(line)]
    assert len(rules) >= 2, f"no header set off by two rules in:\n{text}"
    summarised = len(rules) >= 4
    end = rules[-2] if summarised else len(lines)
    printed = [line for line in lines if line.strip()]
    return PrintedAccount(
        header=lines[rules[0] + 1:rules[1]],
        body=lines[rules[1] + 1:end],
        summary=lines[rules[-2] + 1:rules[-1]] if summarised else [],
        opens_with_header=_is_a_rule(printed[0]),
        ends_with_summary=summarised and _is_a_rule(printed[-1]),
    )


def printed_summary(text: str) -> list[str]:
    """What the last summary in `text` holds between its two rules.

    Read on its own, for output captured after the run's header was read
    elsewhere. Fails where `text` holds no two rules.
    """
    lines = text.splitlines()
    rules = [index for index, line in enumerate(lines) if _is_a_rule(line)]
    assert len(rules) >= 2, f"no summary set off by two rules in:\n{text}"
    return lines[rules[-2] + 1:rules[-1]]


def has_a_header(text: str) -> bool:
    """Whether `text` holds a run's header at all: two rules or more."""
    return sum(1 for line in text.splitlines() if _rule_ends(line)) >= 2


@pytest.fixture(autouse=True)
def _a_short_account_of_its_own():
    """Start every test with the run's short account holding no run, and end it so.

    `run_display` keeps what a summary needs in one record for the process, as
    the one run a process makes needs it, and a test process makes many runs.
    Emptied before and after each test, nothing one test's run left — a step
    still open, a header shown, a watch on a long step — reaches what another
    test prints.
    """
    run_display.forget()
    yield
    run_display.forget()


# --------------------------------------------------------------------------
# A command killed with everything it started.
#
# The bounds every kill case shares, and the helpers each one decides by: a
# child's pid polled out of the process table, the pid a fixture recorded, and
# the two preconditions reported through `machine_load.inconclusive` rather
# than failed. One home, which every module with a kill case reads, so the
# bounds stay in the order the cases rest on. The pid is asked of POSIX's
# process table, so a test deciding by it is kept off Windows by the marker
# its subject calls for, and the same stop is checked there by
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py.
# --------------------------------------------------------------------------

#: How long a command that is meant to be killed is asked to run. Far longer
#: than any bound a kill case gives it, so a test that observed it finish
#: would be observing the kill not happening rather than a race.
LONGER_THAN_ANY_BOUND = 45

#: The bound a killed command is given, and the wall-clock ceiling the killed
#: call must come back inside. The ceiling is far below the sleep and far above
#: the bound, so it separates a kill from a wait without being a stopwatch on a
#: loaded machine.
KILL_BOUND_SECONDS = 1.0
KILL_CEILING_SECONDS = 20.0

#: The bound a process-group kill case gives the command it kills. Larger than
#: the one above because it is asked for something more: the command must have
#: *got somewhere* — started an interpreter and backgrounded a child — before
#: the kill arrives, where a bound that only has to be exceeded is satisfied by
#: a command that never started at all. The headroom is not load-bearing: a run
#: in which the child was not backgrounded in time reports inconclusive through
#: `spawned_child_pid` rather than failing, so this number decides how often
#: that is reported rather than whether the suite is red.
SPAWN_BOUND_SECONDS = 5.0

#: How long the child a kill case's fixture backgrounds sleeps before writing
#: its marker. Longer than the bound its leader is killed at, so a child killed
#: with the group never reaches the write: that is what lets the marker
#: separate a child that was killed from one that finished its sleep, since
#: both leave the process table and only the second leaves the marker behind.
#: Only a control, which waits for the marker to *appear*, sits through it.
CHILD_SLEEP_SECONDS = 8

#: How long a poll waits for a process to disappear or a marker to appear.
PATIENCE_SECONDS = 20.0


def the_kill_bounds_are_in_order() -> bool:
    """Whether the bounds stand in the order every kill case rests on.

    The call is killed at the spawn bound before the child's sleep could end,
    and the leader is still sleeping when the bound kills it, so a marker's
    absence says the kill landed in time.
    """
    return SPAWN_BOUND_SECONDS < CHILD_SLEEP_SECONDS < LONGER_THAN_ANY_BOUND


def wait_until(predicate, patience: float = PATIENCE_SECONDS) -> bool:
    """Poll `predicate` until it holds or the patience runs out.

    A poll rather than a sleep: a fast machine pays for none of this, and a
    slow one is given the patience rather than held to a number.
    """
    deadline = time.monotonic() + patience
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def alive(pid: int) -> bool:
    """Whether a process this test did not parent is still there.

    Asked with signal 0, which only POSIX has: on Windows `os.kill` ends the
    process it names, which is why every caller is kept off Windows.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def recorded_pid(child_pid: Path) -> int | None:
    """The pid a fixture recorded at `child_pid`, or None where it has none yet.

    A fixture records it with a shell redirect, which creates and truncates
    the file before anything is written into it. So a path that is absent, one
    that is there holding nothing, and one caught mid-write all mean the same
    thing here: no pid has been recorded.
    """
    try:
        recorded = child_pid.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        return int(recorded)
    except ValueError:
        return None


def spawned_child_pid(child_pid: Path) -> int:
    """The pid the fixture command recorded, or an inconclusive report.

    Whether the command got as far as backgrounding its child before its bound
    expired is a precondition of a kill case's question rather than the
    question: a machine loaded enough that an interpreter has not reached its
    first line inside `SPAWN_BOUND_SECONDS` has told the test nothing about
    process groups either way. Widening the bound would only move the load at
    which the same thing happens, so what it reports instead is that the run
    could not be conducted, through the one route the testing standard allows.

    The precondition is that a pid was *recorded*, not that the path is there:
    a command killed partway through its redirect leaves the path behind
    holding nothing. Nothing is waited for: the call has returned and the
    command is dead, so what the file holds now is what it will hold. Every
    fixture whose pid this reads records it only once the child is running its
    own commands.
    """
    pid = recorded_pid(child_pid)
    if pid is None:
        machine_load.inconclusive(
            f"the command was killed at the {SPAWN_BOUND_SECONDS:g}s bound "
            f"before the child this test is about was running and its pid "
            f"recorded, so nothing could be established about the group")
    return pid


def the_kill_landed_before_the_child_could_write(came_back_after: float) -> None:
    """Nothing where the kill landed inside the child's sleep, and an
    inconclusive report where it may not have.

    A kill case decides "killed with the group" by the child's marker being
    absent, and that absence means something only where the kill reached the
    group before the child's `CHILD_SLEEP_SECONDS` sleep could end. The child
    is started after the call is made and the kill is sent before the call
    returns, so a call that came back in less than the sleep is a kill that
    landed inside it. A call that came back later is a machine that held the
    kill past the sleep, and has told the test nothing about the group either
    way, so that is reported through the one route, naming the sleep and how
    long the call took, rather than failed. `came_back_after` is measured
    around the whole call, which can only make the report more frequent.

    What it decides by rests on the bounds' order, which is checked first.
    """
    assert the_kill_bounds_are_in_order(), (
        "the spawn bound, the child's sleep and the leader's sleep are out of "
        "order, so a marker's absence no longer says the kill landed in time")
    if came_back_after >= CHILD_SLEEP_SECONDS:
        machine_load.inconclusive(
            f"the call came back {came_back_after:.1f}s after it was made, not "
            f"inside the {CHILD_SLEEP_SECONDS:g}s the child sleeps before "
            f"writing its marker, so the kill may have landed after the child "
            f"had written and its marker says nothing about the group")


# --------------------------------------------------------------------------
# Loading the shipped workflow the way a run loads it.
#
# A workflow declaration may reference the target's configuration -- the
# implementer's create restriction is the token `{{tests_dir}}` -- and the
# reference is resolved when the definition loads. A module that wants the
# definition a run of *this* repository executes therefore has to load it
# against *this* repository's configuration, which is what these two do. A
# module that learns the restricted prefix must learn it this way rather than
# by reading `workflows/story-workflow.json` as text, where it would find the
# token rather than the value.
# --------------------------------------------------------------------------


def repository_config(root: Path = HARNESS_ROOT) -> dict:
    """This repository's own `.harness/config.yaml`, loaded."""
    return harness_config.load_config(root)


#: `load_workflow` gained a required `config` argument when a workflow
#: declaration became able to reference configuration. A module that recovers
#: an entry point out of git to compare its behaviour against today's is
#: comparing the change that story made, not the arity of a call that story
#: never touched, so the recovered call site is repointed — minimally, at the
#: one line, keeping the recovered code otherwise byte for byte what it was.
#: Without it the recovered script raises TypeError and the comparison stops
#: being about its own subject.
HISTORICAL_WORKFLOW_LOADS = (
    # scripts/l5-plan
    ('harness_config.load_workflow(\n'
     '        HARNESS_ROOT, config.get("workflow", "story-workflow")\n'
     '    )',
     'harness_config.load_workflow(\n'
     '        HARNESS_ROOT, config.get("workflow", "story-workflow"), config\n'
     '    )'),
    # orchestration/story_coordinator.py
    ('harness_config.load_workflow(harness_root, '
     'config.get("workflow", "story-workflow"))',
     'harness_config.load_workflow(harness_root, '
     'config.get("workflow", "story-workflow"), config)'),
)


def repointed_at_todays_signature(source: str) -> str:
    """Recovered source, with each historical `load_workflow` call repointed.

    Only that call is touched, and only where it appears; everything else the
    revision carried is byte for byte what it was.
    """
    for old, new in HISTORICAL_WORKFLOW_LOADS:
        source = source.replace(old, new)
    return source


#: Where today's coordinator states the one derivation of a stage's declared
#: path restrictions: the two declaration keys, the restriction object, the
#: per-stage accessor and the whole-workflow reader. Bounded by the definition
#: that follows it rather than by a line count, so the slice moves with the
#: source instead of going quietly wrong when something is added between them.
RESTRICTION_DERIVATION_OPENS = "#: The workflow key declaring what a stage may not"
RESTRICTION_DERIVATION_CLOSES = "def stage_exception_problems("


def with_todays_restriction_derivation(source: str) -> str:
    """Recovered coordinator source, given today's restriction derivation.

    `context_assembler.workflow_context` reads a stage's restrictions through
    the coordinator rather than off a declaration key, so a harness mixing
    today's assembler with a coordinator recovered from before that derivation
    existed dies on the import — and the recovered script then fails on the
    import rather than on its own behaviour, which stops the comparison being
    about its own subject. That is the hazard `HISTORICAL_WORKFLOW_LOADS`
    repairs from the other direction, and this is the same repair.

    The derivation is sliced verbatim out of today's module rather than
    restated here, so nothing under tests/ carries a second copy of a rule the
    coordinator owns; a recovered source that already defines it is returned
    untouched, and everything else the revision carried stays byte for byte
    what it was.
    """
    if "def stage_restrictions(" in source:
        return source
    today = (HARNESS_ROOT / "orchestration" / "story_coordinator.py").read_text(
        encoding="utf-8")
    opening = today.index(RESTRICTION_DERIVATION_OPENS)
    closing = today.index(RESTRICTION_DERIVATION_CLOSES, opening)
    return f"{source}\n\n{today[opening:closing].rstrip()}\n"


#: The name today's coordinator is loaded under inside a harness whose own
#: `story_coordinator` was recovered from an earlier revision, so the two are
#: never one module and neither shadows the other in `sys.modules`.
TODAYS_COORDINATOR_MODULE = "story_coordinator_as_it_is_today"

#: What `with_todays_coordinator_for_what_it_lacks` appends to a recovered
#: coordinator: a module-level `__getattr__`, which Python asks only for a
#: name the module itself does not define (PEP 562). Today's coordinator is
#: loaded once, on the first such name, from the file it is in today.
ANSWERED_FROM_TODAY = '''

def __getattr__(name):
    # Appended by tests/conftest.py's with_todays_coordinator_for_what_it_lacks:
    # a name this recovered coordinator never defined is answered by today's.
    if name.startswith("__"):
        raise AttributeError(name)
    import importlib.util
    import sys
    today = sys.modules.get({module!r})
    if today is None:
        spec = importlib.util.spec_from_file_location({module!r}, {path!r})
        today = importlib.util.module_from_spec(spec)
        sys.modules[{module!r}] = today
        try:
            spec.loader.exec_module(today)
        except BaseException:
            del sys.modules[{module!r}]
            raise
    try:
        return getattr(today, name)
    except AttributeError:
        raise AttributeError(
            f"module {{__name__!r}} has no attribute {{name!r}}") from None
'''


def with_todays_coordinator_for_what_it_lacks(source: str) -> str:
    """Recovered coordinator source, answering each name it lacks from today's.

    The hazard `with_todays_restriction_derivation` repairs, met again from a
    module that reaches further into the coordinator. Since story-285 today's
    `plan_commit.push_commit` pushes through the run's push,
    `story_coordinator.push_story_branch`, and words what it reports through
    `_remote_detail` and `exited_zero_account`. A harness mixing today's
    `plan_commit` with a coordinator recovered from before those existed dies
    on the push with an AttributeError, and the recovered script then fails on
    a name rather than on its own behaviour, which stops the comparison being
    about its own subject.

    Slicing the push into the recovered source, as the restriction derivation
    is sliced, would carry everything the push reaches -- the bounded remote
    run, the read-back and the accounts of what the remote holds -- into a
    namespace whose other names are the recovered ones. So instead a name the
    recovered module does not define is looked up in today's coordinator,
    loaded beside it under `TODAYS_COORDINATOR_MODULE`, where each of today's
    functions runs among today's own names. A name the recovered coordinator
    does define is still its own, so everything the recovered script and the
    recovered coordinator do between them is what they did; nothing under
    tests/ carries a copy of what today's coordinator says, and everything the
    revision carried stays byte for byte what it was.
    """
    today = HARNESS_ROOT / "orchestration" / "story_coordinator.py"
    return source + ANSWERED_FROM_TODAY.format(
        module=TODAYS_COORDINATOR_MODULE, path=str(today))


def shipped_workflow(root: Path = HARNESS_ROOT,
                     name: str = "story-workflow") -> dict:
    """The named workflow under `root`, resolved against this repository's config.

    `root` is a harness root, which is this repository unless a test has
    mirrored one; the configuration stays this repository's, because a
    mirrored harness root has no target configuration of its own.
    """
    return harness_config.load_workflow(root, name, repository_config())


# --------------------------------------------------------------------------
# The one honest baseline resolution the per-story validation files share.
#
# A per-story assertion that its story left some path alone must not be
# written as `git diff HEAD -- <path>`. That asks whether the working tree is
# dirty there, which is a question about whoever is working *now*: the
# coordinator commits the working tree in `_complete`, so on the finished
# branch the answer is "clean" for every path in the repository and the
# assertion holds no matter what the story did.
#
# Resolve the story's own run commit instead — the commit that added that
# story's validation file — and bound the comparison at both ends: that
# commit against its parent. The answer survives a commit, a rebase and a
# squash merge, because it is a search through the file's own history rather
# than a pinned SHA or a fixed distance back from HEAD. While the story is
# still in flight the file has no adding commit, and the working tree
# against HEAD *is* the correct pre-story baseline.
#
# The repository parameter exists so this same code path can be exercised
# against a synthetic history in which the story is already committed — the
# condition this repository cannot be in while these tests decide whether it
# commits.
# --------------------------------------------------------------------------


class NothingToCompareAgainst(RuntimeError):
    """The history does not reach the commit that added the validation file.

    Raised rather than degrading to a baseline that would make the caller's
    assertion vacuous: a comparison with nothing to compare against is worse
    than no comparison, because it reports green.
    """


@dataclass(frozen=True)
class StoryRange:
    """The commit range one story's own change occupies.

    `endpoint` is None while the story is still uncommitted, in which case
    the end of the range is the working tree.
    """

    baseline: str
    endpoint: str | None

    @property
    def committed(self) -> bool:
        return self.endpoint is not None

    def diff_command(self, repo: Path, *options: str) -> list[str]:
        revisions = [self.baseline] if self.endpoint is None else [self.baseline,
                                                                  self.endpoint]
        return ["git", "-C", str(repo), "diff", *revisions, *options]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
    )


# --------------------------------------------------------------------------
# Which story a validation module validates, declared rather than inferred
#
# The resolution above identifies a story by the commit that *added* the
# module validating it, which reads the module's current path. That is
# exactly right until the module is renamed: a rename commit adds the new
# path, so every differential assertion in the module would then compare the
# rename against its parent, find nothing, and pass. Vacuously green is the
# defect class story-015, story-016, story-026, story-029 and story-031 each
# removed, and a rename is not worth reintroducing it.
#
# So a module may *declare* the historical path whose add-commit identifies
# its story, and the resolution consults the declaration instead of the
# module's name. A declaration rather than a derivation, deliberately:
#
#   - it survives every future rename, because nothing about it is derived
#     from the name;
#   - it survives a module merged from two stories, which no rename
#     heuristic does — such a module declares both origins and each call
#     says which one it means;
#   - and `git log --follow`, the derivation that was weighed against it,
#     is documented as a heuristic on a single path. It recovers the
#     add-commit after a pure rename and fails on a content-editing rename
#     and on a split — silently, into the same green this exists to avoid.
#
# A module with no entry resolves its own path, exactly as before, so a
# module written after this costs nothing to declare.
# --------------------------------------------------------------------------


STORY_ORIGINS: dict[str, tuple[str, ...]] = {
    "test_changed_files_records.py": ("tests/test_story_002_validation.py",),
    "test_artifact_schemas.py": ("tests/test_story_004_validation.py",),
    "test_schema_directed_parsing.py": ("tests/test_story_005_validation.py",),
    "test_single_story_reader.py": ("tests/test_story_006_single_reader.py",),
    "test_stage_output_ownership.py": ("tests/test_story_007_validation.py",),
    "test_planner_injection.py": ("tests/test_story_008_validation.py",
                                  "tests/test_story_009_validation.py"),
    "test_attempt_archiving.py": ("tests/test_story_010_validation.py",),
    "test_execution_history.py": ("tests/test_story_011_validation.py",),
    "test_retry_history.py": ("tests/test_story_012_validation.py",),
    "test_schema_inventory_location.py": ("tests/test_story_013_validation.py",),
    "test_clean_clone_check.py": ("tests/test_story_014_validation.py",
                                  "tests/test_story_033_validation.py"),
    "test_shared_baseline_resolution.py": ("tests/test_story_015_validation.py",),
    "test_contract_assertions_bite.py": ("tests/test_story_016_validation.py",),
    "test_revert_check.py": ("tests/test_story_017_validation.py",),
    "test_revert_baseline.py": ("tests/test_story_019_validation.py",),
    "test_escalation_resume.py": ("tests/test_story_020_validation.py",),
    "test_foreign_work_refusal.py": ("tests/test_story_021_validation.py",),
    "test_required_output_freshness.py": ("tests/test_story_022_validation.py",),
    "test_plan_commit.py": ("tests/test_story_023_validation.py",),
    "test_escalation_summary.py": ("tests/test_story_024_validation.py",),
    "test_plan_time_validation.py": ("tests/test_story_025_validation.py",),
    "test_baseline_resolution_is_single.py": ("tests/test_story_026_validation.py",),
    "test_rerun_refusal.py": ("tests/test_story_027_validation.py",),
    "test_retry_routing.py": ("tests/test_story_028_validation.py",),
    "test_git_history_loading_retired.py": ("tests/test_story_029_validation.py",),
    "test_branch_base.py": ("tests/test_story_030_validation.py",),
    "test_mutation_controls.py": ("tests/test_story_031_validation.py",),
    "test_plan_assignment_refusal.py": ("tests/test_story_032_validation.py",),
    "test_resume_guard.py": ("tests/test_story_034_validation.py",),
    "test_stage_tool_grants.py": ("tests/test_story_035_validation.py",),
    "test_self_routing_retry.py": ("tests/test_story_036_validation.py",),
    "test_stage_baseline.py": ("tests/test_story_037_validation.py",),
}


def declared_origins(validation_file: Path) -> tuple[str, ...]:
    """The origins `validation_file`'s module declares, if it declares any."""
    return STORY_ORIGINS.get(Path(validation_file).name, ())


def _origin_path(validation_file: Path, repo: Path,
                 origin: str | None) -> str:
    """The path whose add-commit identifies the story to resolve.

    Undeclared, that is the module's own path — the behaviour every module
    had before declarations existed. Declared once, it is the declaration.
    Declared several times it is the one the caller named, and a caller that
    named none is refused rather than silently given a lineage: a module
    merged from two stories has two answers, and picking one is how a
    comparison ends up bounded at the wrong story's commits.
    """
    declared = declared_origins(validation_file)
    if not declared:
        if origin is not None:
            raise NothingToCompareAgainst(
                f"{_relative_to(validation_file, repo)} declares no origin in "
                f"STORY_ORIGINS, so {origin} cannot be the one it meant"
            )
        return _relative_to(validation_file, repo)
    if origin is None:
        if len(declared) == 1:
            return declared[0]
        raise NothingToCompareAgainst(
            f"{Path(validation_file).name} declares {len(declared)} origins "
            f"({', '.join(declared)}), so this call must name which one it "
            f"means rather than being given one of them"
        )
    if origin not in declared:
        raise NothingToCompareAgainst(
            f"{Path(validation_file).name} declares {', '.join(declared)}, "
            f"not {origin}"
        )
    return origin


def _completion_commit_after(repo: Path, run_commit: str,
                             story_id: str) -> str | None:
    """The commit that finished `story_id`, at or after `run_commit`.

    The recognition is `story_coordinator.completion_commits` — subject shape
    for that story together with `COMPLETION_COMMIT_MARKER` — reused whole
    rather than re-spelled here, so what identifies a finished run is one fact
    wherever it is asked. That reader answers newest-first over everything
    reachable from HEAD, so this walks it oldest-first and takes the first
    commit `run_commit` is an ancestor of: the completion that ended the run
    the escalation belongs to, not a later one.

    Returns None when no completion follows, which is a story that escalated
    and has not yet resumed.
    """
    for line in reversed(story_coordinator.completion_commits(
            repo, "HEAD", story_id)):
        sha = line.split(" ", 1)[0]
        if _git(repo, "merge-base", "--is-ancestor", run_commit,
                sha).returncode != 0:
            continue
        resolved = _git(repo, "rev-parse", "--verify", sha)
        if resolved.returncode == 0:
            return resolved.stdout.strip()
    return None


def story_commit_range(validation_file: Path,
                       repo: Path = HARNESS_ROOT,
                       origin: str | None = None) -> StoryRange:
    """The commit range of the story `validation_file`'s module validates.

    Where the story *begins* is the *oldest* commit that added the file
    identifying it, and that is unchanged: it is what stops a later
    revert-and-restore of the file being mistaken for the story's own run, and
    what stops a planning or hotfix commit on the same story — which modifies
    the file rather than adding it — from ever being returned. Both hazards
    were hit; both stay defended, and the baseline is that commit's parent
    whatever the endpoint turns out to be.

    Where the story *ends* is not always that same commit. A story whose
    validation file was already in the tree when it escalated had that file
    added by the escalation commit, and a range ending there excludes
    everything the story did after it resumed — silently, because comparing
    less is not an error. So when the oldest add is an escalation commit, the
    endpoint advances past every escalation belonging to that story to the
    commit that completed it. Both are recognised from what the commits record
    about themselves — `ESCALATION_COMMIT_MARKER` in the subject the
    coordinator writes, and the completion subject together with
    `COMPLETION_COMMIT_MARKER` — never by ordering, counting or position.

    A story that escalated and has not resumed has no completion commit, so
    its endpoint is None: the end of the range is the working tree, which is
    the case an uncommitted story already resolves to and the only reading
    under which a validation module runs while its own story is in flight.

    Since story-240 the coordinator also commits partway through a run: a
    checkpoint before a repair resting on the story's own code, the repair
    itself, and the roll-back of one a verification rejected. A checkpoint
    captures the run's work so far, so it is usually the commit that added the
    validation file, and a range ending there would stop short of the repair
    and everything after it. So when the oldest add is one of those mid-run
    commits, the endpoint advances past it exactly as it advances past an
    escalation: to the commit that completed the story, or to the working tree
    while the story is still running. The mid-run commit is recognised by
    `story_coordinator.mid_run_story`, the coordinator's one recognizer for
    them, never by a spelling of its marker here.

    Which file identifies the story is `STORY_ORIGINS`' answer when the
    module declares one, and the module's own path otherwise.
    """
    relative = _origin_path(validation_file, repo, origin)
    log = _git(repo, "log", "--diff-filter=A", "--format=%H", "--", relative)
    if log.returncode != 0:
        raise NothingToCompareAgainst(
            f"git log failed for {relative} in {repo}: {log.stderr.strip()}"
        )
    additions = log.stdout.split()
    if not additions:
        if _committed(repo, relative):
            raise NothingToCompareAgainst(
                f"{relative} is committed in {repo} but this history does not "
                f"reach the commit that added it, so the comparison has "
                f"nothing to compare against"
            )
        return StoryRange(baseline="HEAD", endpoint=None)
    run_commit = additions[-1]
    parent = _git(repo, "rev-parse", "--verify", "--quiet", f"{run_commit}^")
    if parent.returncode != 0:
        raise NothingToCompareAgainst(
            f"the commit that added {relative} ({run_commit[:12]}) has no "
            f"parent in this history, so the comparison has nothing to "
            f"compare against"
        )
    baseline = parent.stdout.strip()
    mid_run = story_coordinator.mid_run_story(
        _git(repo, "log", "-1", "--format=%s", run_commit).stdout.strip())
    if mid_run is not None:
        return StoryRange(baseline=baseline,
                          endpoint=_completion_commit_after(repo, run_commit,
                                                            mid_run))
    subject = _git(repo, "log", "-1", "--format=%s", run_commit).stdout.strip()
    escalated = story_coordinator.escalated_story(subject)
    if escalated is None:
        return StoryRange(baseline=baseline, endpoint=run_commit)
    return StoryRange(baseline=baseline,
                      endpoint=_completion_commit_after(repo, run_commit,
                                                        escalated))


def story_diff(paths: list[str], *, validation_file: Path,
               repo: Path = HARNESS_ROOT, diff_filter: str | None = None,
               options: tuple[str, ...] = (),
               origin: str | None = None) -> str:
    """The diff `validation_file`'s own story made to `paths`.

    Empty output means the story left those paths alone. Callers assert on
    emptiness; `options` and `diff_filter` only shape what a non-empty
    result looks like and which change kinds it counts.
    """
    command = story_commit_range(validation_file, repo,
                                 origin).diff_command(repo, *options)
    if diff_filter is not None:
        command.append(f"--diff-filter={diff_filter}")
    command += ["--", *paths]
    return subprocess.run(
        command, capture_output=True, text=True, check=True,
    ).stdout


# --------------------------------------------------------------------------
# The one reader of a repository file's text at a bound
#
# Eleven modules under tests/ carried a private copy of `git show <rev>:<path>`
# — usually a `pre_story`/`at_story_endpoint` pair resolved through
# `story_commit_range` above. One question, eleven answers, and each copy was
# a place the both-ends bounding could be re-derived slightly differently;
# the architecture document records six repairs of exactly that.
#
# So the reader lives here, beside the resolution it is built on, and
# `tests/test_baseline_honesty.py` holds the suite to it: no module under
# tests/ other than this one invokes git for a repository file's text.
# --------------------------------------------------------------------------


BASELINE = "baseline"
ENDPOINT = "endpoint"


def _resolved_revision(*, revision: str | None, validation_file: Path | None,
                       bound: str | None, repo: Path,
                       origin: str | None = None) -> str | None:
    """The revision a caller named, directly or as one end of a story's range.

    Returns None only for the endpoint of a story still in flight, which has
    no commit yet and whose correct answer is the working tree.
    """
    if revision is not None:
        if validation_file is not None or bound is not None:
            raise TypeError("name a revision or a story bound, not both")
        return revision
    if validation_file is None or bound is None:
        raise TypeError("name either a revision or a validation file and bound")
    if bound not in (BASELINE, ENDPOINT):
        raise ValueError(f"bound must be {BASELINE!r} or {ENDPOINT!r}")
    return getattr(story_commit_range(validation_file, repo, origin), bound)


def repository_file_at(relative: str, *, revision: str | None = None,
                       validation_file: Path | None = None,
                       bound: str | None = None,
                       repo: Path = HARNESS_ROOT,
                       origin: str | None = None) -> str:
    """One repository file's text, at a revision or at a story's own bound.

    `bound=BASELINE` is the parent of the commit that added `validation_file`;
    `bound=ENDPOINT` is that commit itself, falling back to the working tree
    while the story is still in flight, which is the only moment the working
    tree is that story's endpoint. Reading an endpoint from the working tree
    at any other moment is the trap the architecture document records under
    the HEAD-baseline bullets, and it is written here once so no caller can
    re-derive it wrongly.
    """
    resolved = _resolved_revision(revision=revision,
                                  validation_file=validation_file,
                                  bound=bound, repo=repo, origin=origin)
    if resolved is None:
        return (Path(repo) / relative).read_text(encoding="utf-8")
    result = _git(repo, "show", f"{resolved}:{relative}")
    if result.returncode != 0:
        raise NothingToCompareAgainst(
            f"{relative} cannot be read at {resolved} in {repo}: "
            f"{result.stderr.strip()}"
        )
    return result.stdout


def revision_carrying(relative: str, *needles: str,
                      repo: Path = HARNESS_ROOT) -> str:
    """The newest revision at which one line of `relative` carries every needle.

    A search rather than a pinned sha, for the reason the architecture
    document records under the baseline bullets: a sha survives neither a
    rebase nor a squash merge, and a rebased-away sha is *unreachable in a
    clone* even while it still resolves in the working repository — which is
    exactly how a suite that passed locally failed in the clean clone.

    Several needles, and all of them on **one line**, because what a caller is
    looking for is a sentence rather than a document: a later revision can
    carry the same phrase in a different sentence — a document describing a
    check quotes the very figure the check is about — and a whole-document
    search answers with that revision instead. Requiring the needles together
    on a line is what makes the sentence, not the phrase, the thing found.

    Raises `NothingToCompareAgainst` when no revision carries the text, so a
    search that finds nothing cannot degrade into a caller reading whatever
    the working tree happens to hold.
    """
    if not needles:
        raise ValueError("revision_carrying needs at least one needle")
    result = _git(repo, "log", "--format=%H", "--", relative)
    if result.returncode != 0:
        raise NothingToCompareAgainst(
            f"the history of {relative} cannot be read in {repo}: "
            f"{result.stderr.strip()}"
        )
    for revision in result.stdout.split():
        try:
            text = repository_file_at(relative, revision=revision, repo=repo)
        except NothingToCompareAgainst:
            # `git log -- <path>` reports the commit that *removed* the path
            # as well as the ones that wrote it; a revision holding no blob
            # answers the question with a no rather than an error.
            continue
        if any(all(needle in line for needle in needles)
               for line in text.splitlines()):
            return revision
    raise NothingToCompareAgainst(
        f"no revision of {relative} in {repo} carries {list(needles)!r} "
        f"on one line"
    )


def function_source(source: str, name: str) -> str:
    """One top-level function's own text, decorators included.

    Decorators are part of what a comparison of a function's source is about —
    `_escalate` carries one that decides when its work is committed — so they
    are included, as `inspect.getsource` includes them.
    """
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            lines = source.splitlines(keepends=True)
            return "".join(lines[first - 1:node.end_lineno])
    raise AssertionError(f"{name} is not defined at the top level of this source")


def function_source_at(relative: str, name: str, *, revision: str | None = None,
                       validation_file: Path | None = None,
                       bound: str | None = None,
                       repo: Path = HARNESS_ROOT,
                       origin: str | None = None) -> str:
    """A named function's source, read out of a file's text at a bound.

    The text half of what a differential test used to get by loading the file
    as a module: comparing what a function *says* needs no running module, and
    a module recovered out of history stops running as soon as anything it
    imports changes shape.
    """
    return function_source(
        repository_file_at(relative, revision=revision,
                           validation_file=validation_file, bound=bound,
                           repo=repo, origin=origin),
        name)


# --------------------------------------------------------------------------
# The two loaders, and the only place under tests/ that builds a module
# --------------------------------------------------------------------------


def load_mutant(source_path: Path, replacements: Sequence[tuple[str, str]], *,
                name: str, tmp_path: Path):
    """A working-tree module with named substitutions applied, as its own module.

    Deliberately takes a *path in the working tree* and the substitutions to
    make in it, rather than arbitrary source text. Every mutation-loading
    caller under tests/ mutates today's code to show a check can fail, and
    taking a path means source recovered out of git history is not a value
    this helper naturally accepts — the practice being retired cannot come
    back through it without a caller reading the history itself, which
    `tests/test_baseline_honesty.py` reports.

    Each `old` must occur, so a mutation whose anchor has moved fails as
    itself rather than as a mutant that silently changed nothing.
    """
    source = source_path.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in source, (name, old)
        source = source.replace(old, new, 1)
    module_path = Path(tmp_path) / f"{name}.py"
    module_path.write_text(source, encoding="utf-8")
    return _load_module(name, module_path)


def load_script(script_name: str, *, name: str | None = None):
    """One of `scripts/`'s extensionless entry points, as a module.

    They have no `.py` suffix, so they cannot be imported; a loader named
    explicitly is the only way to call `main` or `report` directly. One
    helper rather than one per module, for the reason the reader above is
    shared.
    """
    module_name = name or f"{script_name.replace('-', '_')}_under_test"
    return _load_module(module_name, HARNESS_ROOT / "scripts" / script_name)


def load_hook(hook_name: str):
    """One of `hooks/`'s programs, as a module, for the reason `load_script` loads a script."""
    return _load_module(f"{Path(hook_name).stem}_under_test",
                        HARNESS_ROOT / "hooks" / hook_name)


def _load_module(name: str, path: Path):
    """Build and execute a module. The one construction site under tests/.

    Registered in `sys.modules` before execution because `@dataclass` resolves
    a field's annotations through `sys.modules[cls.__module__]`, which is None
    for a module that has been created but never registered; removed
    afterwards so the real module of that name is never shadowed.
    """
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        loader.exec_module(module)
    finally:
        sys.modules.pop(name, None)
    return module


def _relative_to(path: Path, repo: Path) -> str:
    resolved = Path(path)
    if resolved.is_absolute():
        return resolved.resolve().relative_to(Path(repo).resolve()).as_posix()
    return resolved.as_posix()


def _committed(repo: Path, relative: str) -> bool:
    return _git(repo, "cat-file", "-e", f"HEAD:{relative}").returncode == 0

#: The first story whose own artifact was written by an l5-plan that stamps a
#: mandate, and therefore the first whose artifact the mandate requirement can
#: be applied to. It is the id after story-087's, because story-087's own
#: artifact was written by the l5-plan that predates the stamping it adds — the
#: same shape as every story that lands an enforcement rule and is the last one
#: that rule does not cover.
#:
#: Defined once here and imported by both corpus modules, which validate an
#: artifact older than it against the story schema with the mandate
#: requirement dropped and nothing else about the schema relaxed. Committed
#: artifacts are execution records and are never edited to satisfy a contract
#: written after them, which is why the boundary is a constant rather than a
#: sweep over the corpus.
#:
#: FIRST_SCHEMA_ERA_STORY keeps its own two definitions and the test asserting
#: they agree: this is a separate era with a separate boundary, and folding the
#: older one is not this constant's business.
MANDATE_ERA_STORY = "story-088"

def menu_answer(choice) -> str:
    """The line that answers the approval menu with `choice`.

    Composed from the menu's own declaration — the number the choice is
    answered by — rather than typed, so a change to which number answers a
    choice reaches every module that drives a script through a terminal.
    """
    return f"{choice.number}\n"


#: What a pre-loaded reply says to the approval menu l5-plan offers at the end
#: of planning, where approving and exiting is what lets a run reach a commit
#: and push without starting a run of the story it committed.
APPROVES = menu_answer(plan_approval.APPROVE_AND_EXIT)

#: The answer that approves and starts the run — at the end of planning, and
#: the only approving answer l5-run's menu for a waiting plan offers.
APPROVES_AND_RUNS = menu_answer(plan_approval.APPROVE_AND_RUN)

#: The answer that rejects the plan, at either place.
REJECTS = menu_answer(plan_approval.REJECT)

#: The answer that opens the full plan, after which the menu is offered again.
READS = menu_answer(plan_approval.READ)

#: What a pty delivers to a reader when Ctrl-D is typed at the start of a line:
#: a read that returns nothing, which is the end of input.
END_OF_INPUT = "\x04"


@contextlib.contextmanager
def a_terminal_for_stdin(reply: str = APPROVES):
    """A pty to hand a child as stdin, with the replies already waiting in it.

    l5-plan stamps a mandate only where stdin is a terminal, because a terminal
    is where the developer it asks for approval is. A module whose subject is
    something else — what a session commits, where it commits it, what it
    refuses, what it prints afterwards — therefore needs its invocation to have
    one, or the artifact is refused for the block nobody conferred and the
    module's own subject is never reached.

    The default reply answers the approval menu with approve and exit, which
    is what lets the run reach a commit at all without starting a run of the
    story it committed — a module about committing should not start a run. That
    menu is what a session that wrote a story is asked. Since story-268 a
    session that ended with a draft and no story is asked something else
    instead — whether to go back to the session, keep the draft or discard it —
    and a module driving that question passes the replies it needs, in the
    order the script asks them: a reply that goes back to the session is
    followed by the answer to whatever that session's next end asks.

    They are written before the child starts because a question nothing answers
    is a test that hangs rather than one that fails, and the end of input is
    written after them for the same reason: both questions ask again on an
    answer naming no choice on offer, so a reply that does not settle one meets
    the end of input — which rejects the plan at the menu and keeps the draft
    at the other question — rather than a read that never returns. A reply
    that settles the question never reaches it. Nothing else about the
    invocation changes: stdout and stderr stay the caller's, so a module that
    captures them still captures them.
    """
    # Imported here rather than where the module loads: `pty` exists on macOS
    # and Linux only, and the suite loads on Windows too.
    import pty

    master, slave = pty.openpty()
    try:
        os.write(master, reply.encode() + END_OF_INPUT.encode())
        yield slave
    finally:
        os.close(slave)
        os.close(master)


def schema_without_the_mandate_requirement(schema: dict) -> dict:
    """The story schema with `mandate` dropped from its top-level required list.

    Only the requirement is dropped. Every property, every nested required list
    and every type constraint is the shipped schema's own, so an artifact
    predating the mandate era is still held to the whole of the contract that
    existed when it was written.
    """
    relaxed = dict(schema)
    relaxed["required"] = [
        name for name in schema["required"] if name != "mandate"
    ]
    return relaxed


#: The mandate a fixture story carries, written once here and appended to every
#: story artifact the suite builds. Since story-087 the coordinator refuses at
#: pre-flight to run work whose mandate does not resolve to a human, so a
#: fixture story without one is refused before any module's own subject is
#: reached — which is why this is a shared constant rather than a line in each
#: module's own story text: what a fixture carries to get past a pre-flight is
#: not the subject of any of them.
#:
#: A source of kind human and no id, so the walk terminates in one hop with no
#: lookup consulted, which is what every artifact a real l5-plan stamps carries.
MANDATE_SOURCE_KIND = "human"
MANDATE_IDENTITY = "A Developer <developer@example.com>"

#: The same mandate as a structure, for a check driven at the validator against
#: a story it builds rather than at a document it writes. The block below is
#: composed from it, so the two cannot drift apart.
MANDATE_VALUE = {
    "source": {"kind": MANDATE_SOURCE_KIND},
    "conferred_at": "2026-08-28 09:00:00",
    "conferred_by": MANDATE_IDENTITY,
    "recorded_by": "l5-plan",
}

#: The line the block opens with, which is also how a text is split into what
#: precedes the mandate and the mandate itself.
MANDATE_OPENING = "\nmandate:\n"

MANDATE_BLOCK = (
    MANDATE_OPENING +
    "  source:\n"
    f"    kind: {MANDATE_VALUE['source']['kind']}\n"
    f"  conferred_at: {MANDATE_VALUE['conferred_at']}\n"
    f"  conferred_by: {MANDATE_VALUE['conferred_by']}\n"
    f"  recorded_by: {MANDATE_VALUE['recorded_by']}\n"
)

def with_one_more_constraint(story: str, line: str) -> str:
    """`story` with `line` added to the array that precedes its mandate block.

    A module that amends a story so it differs from what a run recorded used to
    append the line to the whole text. Since story-087 an artifact ends with its
    mandate, and a line appended after that lands inside the block and makes the
    artifact unparseable — so the line goes where it went before the block
    existed, at the end of the last array, and the mandate stays last.
    """
    head, marker, mandate = story.partition(MANDATE_OPENING)
    assert marker, f"this story carries no mandate to amend around: {story!r}"
    return head + line + marker + mandate


#: The note a run writes about the mandate above, once the run directory exists
#: to record it in. Spelled once here because several modules pin a clean run's
#: whole event stream as an exact equality and would otherwise each carry their
#: own copy of a message none of them is about; a module that *is* about the
#: note reads the coordinator's own composition rather than this.
#:
#: Zero hops because the source is a human, which the walk terminates on without
#: consulting any lookup.
MANDATE_NOTE = (
    f"mandate resolved in 0 hop(s): source kind '{MANDATE_SOURCE_KIND}', "
    f"conferred by {MANDATE_IDENTITY}"
)

STORY = """\
story:
  id: story-001
  title: Sample story for coordinator tests
  description: |
    A stand-in story used to exercise the workflow deterministically.

tasks:
  - do the sample work

acceptance_criteria:
  - the sample behavior exists
  - existing behavior is preserved

scope:
  modify:
    - src/
  do_not_modify:
    - rules/

verification_requirements:
  - confirm the sample behavior

constraints:
  - preserve existing behavior
""" + MANDATE_BLOCK


#: The line of a target's configuration that switches the story inspection off
#: with the value that says so on purpose. A run inspects its change by
#: default, through `agent_runner.run_agent` rather than the runner a test
#: hands `run_story`, so a target a test writes for itself carries this line
#: wherever the test is not about the inspection: without it the run would
#: reach for Claude Code to inspect.
INSPECTION_SWITCHED_OFF = (
    f"{story_inspection.MAX_FILES_KEY}: {story_inspection.SWITCHED_OFF}\n")

#: The same choice as a loaded configuration holds it, for a test that hands
#: the coordinator a configuration rather than writing one: an empty one, or
#: none at all, is a target that wrote nothing, which is inspected.
INSPECTION_SWITCHED_OFF_CONFIG = harness_config.config_from_text(
    INSPECTION_SWITCHED_OFF)


def with_file_cap(config: str, cap) -> str:
    """`config` with its story-inspection file cap set to `cap`.

    Set in place of the line that sets it now, so a fixture about the
    inspection says one thing about the cap rather than writing a second line
    beside the shared configuration's; added at the end where no line sets it.
    `cap` None leaves no line setting it, which is a target that wrote nothing
    and is inspected at the harness's declared default.
    """
    prefix = f"{story_inspection.MAX_FILES_KEY}:"
    setting = "" if cap is None else f"{story_inspection.MAX_FILES_KEY}: {cap}\n"
    lines = config.splitlines(keepends=True)
    written: list[str] = []
    placed = False
    for line in lines:
        if not line.startswith(prefix):
            written.append(line)
        elif not placed:
            written.append(setting)
            placed = True
    if not placed and setting:
        if written and not written[-1].endswith("\n"):
            written.append("\n")
        written.append(setting)
    return "".join(written)


def repaired_slugs(run_dir: Path, artifact: str) -> tuple:
    """The routed findings a run counts as repaired, as the one reading of
    where every finding of the run stands answers it: every part of each
    one's fix asked for was started. `run_dir` may be an earlier entry's
    directory, read as the run it held."""
    return tuple(slug for slug, stand in story_inspection.where_findings_stand(
        run_dir, artifact).items()
        if stand.kind != story_inspection.OWN
        and stand.state == story_inspection.REPAIRED)


def own_repaired_keys(run_dir: Path, artifact: str) -> tuple:
    """The findings the checking stage raised itself that a run counts as
    repaired, read as `repaired_slugs` reads the routed ones."""
    return tuple(slug for slug, stand in story_inspection.where_findings_stand(
        run_dir, artifact).items()
        if stand.kind == story_inspection.OWN
        and stand.state == story_inspection.REPAIRED)


def own_left_findings(run_dir: Path, artifact: str) -> list:
    """The findings the checking stage raised itself that a run would send on
    — left, or with a part of its fix never started — each as the entry it is
    filed with, carrying the finding as written: what the one reading of
    where every finding of the run stands answers."""
    stands = story_inspection.where_findings_stand(run_dir, artifact)
    left: list = []
    for stand in stands.values():
        if (stand.kind != story_inspection.OWN
                or stand.state not in story_inspection.SENT_ON):
            continue
        entry = story_inspection._sent_on_entry(stand) or {}
        left.append({**entry, **({"finding": stand.finding}
                                 if isinstance(stand.finding, dict) else {})})
    return left


#: The sample target's configuration. It switches the story inspection off
#: (`INSPECTION_SWITCHED_OFF`), for the reason that line states; a test about
#: the inspection sets the cap in place of that line, through `with_file_cap`.
CONFIG = """\
workflow: {workflow}
branch_prefix: story/
permission_mode: acceptEdits
stories_dir: .harness/stories
runs_dir: .harness/runs
logs_dir: .harness/logs
standards_dir: .harness/standards
architecture_docs:
  - .harness/docs/ARCHITECTURE.md
test_command: echo tests-ok
tests_dir: tests/
""" + INSPECTION_SWITCHED_OFF


#: The script that sets a repository up for the harness, or brings one already
#: set up up to date.
L5_INIT = HARNESS_ROOT / "scripts" / "l5-init"


def initialise(target: Path, *arguments: str, script: Path = L5_INIT,
               reply: str | None = None,
               env: dict | None = None) -> subprocess.CompletedProcess:
    """Run l5-init in `target` as a developer runs it there, making `target`
    first where it does not exist, and answer what it printed and exited.

    The one way the suite runs it, shared by every module that does, so a
    change to how it is started is made once. `script` names a copy of it in a
    harness a test built, where a test needs l5-init to read that harness's
    templates rather than this repository's.

    l5-init asks which tracker a repository uses only where it finds a
    terminal, so it is handed none — the null device on its standard input —
    unless a test gives it one with `reply`: then it runs at a terminal
    (`run_at_a_terminal`) with `reply` typed and the end of input after it, so
    a question nothing answers meets the end of input rather than waiting.
    `env` is its environment, this process's where None. What it prints is
    read as UTF-8, which is what every harness entry point writes.
    """
    target.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(script), *arguments]
    if reply is not None:
        return run_at_a_terminal(command, reply=reply, cwd=target,
                                 capture_output=True, text=True, env=env)
    return subprocess.run(command, cwd=target, capture_output=True, text=True,
                          encoding="utf-8", stdin=subprocess.DEVNULL, env=env)


def harness_for_l5_init(root: Path) -> Path:
    """A copy of what l5-init reads, at `root`, for a test to change and run.

    The programs it imports, the schemas and the templates as they ship, and
    the script itself, copied rather than linked so a change made to the copy
    reaches nothing here. Answers the copy of the script, for `initialise`'s
    `script`.
    """
    for tree in ("orchestration", "schemas", "templates"):
        shutil.copytree(HARNESS_ROOT / tree, root / tree,
                        ignore=shutil.ignore_patterns("__pycache__"),
                        copy_function=story_coordinator.copy_with_current_access_time)
    (root / "scripts").mkdir()
    script = root / "scripts" / L5_INIT.name
    story_coordinator.copy_with_current_access_time(L5_INIT, script)
    return script


@pytest.fixture
def configured_workflow() -> str:
    """The workflow `target_root` configures its target to run.

    A seam rather than a literal at the write below: a module that has built
    its own workflow overrides this with the built definition's name, and the
    same target fixture then drives a run under a definition this repository
    does not ship. Defaulted to the shipped name so a module that has not been
    converted configures exactly what it configured before.
    """
    return "story-workflow"


#: Settings written into the sample target's own git configuration before its
#: first `git add`, so that no git command run in it — or in a copy of its
#: files, which carries `.git/config` with it — leaves work running after it
#: returns. A git clone of the target carries none of them, because a clone
#: never copies its source's own configuration: cloning from the quiet target
#: is safe, but a git command run inside the clone can start maintenance
#: there. `maintenance.auto` is the one switch every automatic maintenance task
#: starts through; `gc.auto 0` covers a git older than automatic maintenance,
#: which runs `git gc --auto` after a commit instead; `core.fsmonitor` stops a
#: file-system monitor daemon a developer's global configuration would
#: otherwise start. A repository's own configuration is read after the global
#: one, so these hold whatever the global one says.
QUIET_GIT_SETTINGS = (
    ("maintenance.auto", "false"),
    ("gc.auto", "0"),
    ("core.fsmonitor", "false"),
)


#: The one setting the suite makes for every git command it starts: git's
#: line-ending conversion off, so a file a test writes with Unix line endings
#: is added, committed and cloned with exactly those bytes, and no add warns
#: that it will convert them. Git for Windows turns `core.autocrlf` on in its
#: system configuration, and with it on, a repository a test builds holds
#: bytes other than the ones the test wrote.
#:
#: Why it lives in the environment rather than beside `QUIET_GIT_SETTINGS` in
#: a repository's configuration: those are written into the repositories
#: `build_sample_target` builds, and reach those repositories and their copies
#: alone. This one has to reach every repository any module builds or clones
#: and every git the harness, or a program the suite runs, starts — nested
#: suites included — and only the environment reaches all of those. It is
#: handed to git through git's environment configuration, `GIT_CONFIG_COUNT`
#: with its `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` pairs, which git
#: reads as it reads a `-c` on its command line, after every configuration
#: file. It is not made by setting `GIT_CONFIG_NOSYSTEM`, which would drop
#: every other system setting with it, the long-paths setting the Windows CI
#: job writes into git's system configuration among them. It changes
#: `core.autocrlf` and nothing else, and a test whose subject is conversion
#: lifts it for itself through `lift_line_ending_setting`.
LINE_ENDING_SETTING = ("core.autocrlf", "false")

#: The variable naming how many settings git reads from its environment.
GIT_CONFIG_COUNT = "GIT_CONFIG_COUNT"

#: The variables holding the key and the value of the setting numbered `n`.
GIT_CONFIG_KEY = "GIT_CONFIG_KEY_{n}"
GIT_CONFIG_VALUE = "GIT_CONFIG_VALUE_{n}"

_GIT_CONFIG_VARIABLE = re.compile(r"GIT_CONFIG_(?:COUNT|KEY_\d+|VALUE_\d+)")


def git_environment_settings(environ) -> list[tuple[str, str]]:
    """The settings `environ` hands git through its environment, in git's order."""
    count = int(environ.get(GIT_CONFIG_COUNT) or 0)
    return [(environ.get(GIT_CONFIG_KEY.format(n=n), ""),
             environ.get(GIT_CONFIG_VALUE.format(n=n), ""))
            for n in range(count)]


def with_git_environment_settings(environ, settings) -> dict[str, str]:
    """A copy of `environ` handing git exactly `settings` through its environment.

    Only the counted variables are rewritten; every other variable, the ones
    naming git's configuration files among them, is copied as it was.
    """
    copy = {name: value for name, value in environ.items()
            if not _GIT_CONFIG_VARIABLE.fullmatch(name)}
    if settings:
        copy[GIT_CONFIG_COUNT] = str(len(settings))
        for n, (key, value) in enumerate(settings):
            copy[GIT_CONFIG_KEY.format(n=n)] = key
            copy[GIT_CONFIG_VALUE.format(n=n)] = value
    return copy


def with_line_ending_setting(environ) -> dict[str, str]:
    """`environ` with the suite's line-ending setting after the settings it carries.

    Nothing is added where the last word `environ` already gives git on the
    key is the suite's own value — a worker or a nested session inherits the
    setting from the session that started it — so the setting is made once
    however deep the sessions go, and an outer session's settings are kept.
    """
    settings = git_environment_settings(environ)
    key, value = LINE_ENDING_SETTING
    said = [given for named, given in settings if named.lower() == key.lower()]
    if said and said[-1] == value:
        return dict(environ)
    return with_git_environment_settings(environ, [*settings, LINE_ENDING_SETTING])


def without_line_ending_setting(environ) -> dict[str, str]:
    """`environ` handing git no line-ending setting, so a repository's own decides."""
    key = LINE_ENDING_SETTING[0].lower()
    return with_git_environment_settings(
        environ, [(named, given) for named, given in git_environment_settings(environ)
                  if named.lower() != key])


def lift_line_ending_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lift the suite's line-ending setting for the calling test alone.

    For a test whose subject is conversion: every git it starts afterwards,
    directly or through the harness, reads `core.autocrlf` from the
    configuration files alone, and `monkeypatch` puts the suite's setting back
    when the test ends.
    """
    lifted = without_line_ending_setting(os.environ)
    for name in list(os.environ):
        if _GIT_CONFIG_VARIABLE.fullmatch(name) and name not in lifted:
            monkeypatch.delenv(name)
    for name, value in lifted.items():
        if _GIT_CONFIG_VARIABLE.fullmatch(name):
            monkeypatch.setenv(name, value)


# Made when conftest is imported, so it holds in every session and every
# worker before any test starts a git, and every program started afterwards
# inherits it.
os.environ.update({
    name: value
    for name, value in with_line_ending_setting(os.environ).items()
    if _GIT_CONFIG_VARIABLE.fullmatch(name)
})


def build_sample_target(root: Path, workflow: str) -> None:
    """Write the sample target repository at `root`, configured for `workflow`.

    This is what `target_root` used to do inline for every test, and it is
    what the session template below does once per set of build inputs. Every
    command it ran before is still run as it was — `git init -q` with no `-b`,
    so the branch the target stands on is whatever git's own configuration
    chooses; the identity; `git add -A`; `git commit -q -m initial` — and one
    thing is added: before the first `git add`, the settings in
    `QUIET_GIT_SETTINGS` are written into the new repository's configuration.

    Why they are written. On git's default settings a commit starts a
    maintenance process that detaches and goes on after the commit returns,
    holding a lock file under `.git` until it ends, and a file-system monitor
    a developer's configuration enables leaves a socket under `.git`. A copy
    lists a directory and then copies what it listed, so a file git is still
    writing in the background can vanish in between — `target_root`'s copy
    then fails before the test starts, which is how CI met it — and a socket
    cannot be copied at all. With the settings in the repository's own
    configuration, nothing runs in the background here or in a copy of its
    files, since such a copy carries `.git/config` with it.

    Why here rather than in the copy. The copy stays strict: a copy that
    skipped files which vanish could hand a test a half-copied repository
    without saying so, and a git clone per test would spawn git on the
    per-test path the template exists to keep free of processes and hand each
    test a remote and refs the build never had. So git's background work is
    turned off at its source. Each setting is written under `check=True`, so a
    setting that cannot be written stops the build with git's own error rather
    than handing out a repository that might still run maintenance.
    """
    for sub in (".harness/standards", ".harness/stories", ".harness/runs", ".harness/logs", ".harness/docs", "src"):
        (root / sub).mkdir(parents=True)
    (root / ".harness" / "config.yaml").write_text(
        CONFIG.format(workflow=workflow), encoding="utf-8")
    (root / ".harness" / "stories" / "story-001.yaml").write_text(STORY, encoding="utf-8")
    (root / ".harness" / "standards" / "coding.md").write_text("# Coding Standards\n- keep it simple\n", encoding="utf-8")
    (root / ".harness" / "standards" / "testing.md").write_text("# Testing Standards\n- test everything\n", encoding="utf-8")
    (root / ".harness" / "docs" / "ARCHITECTURE.md").write_text("# Sample Architecture\n", encoding="utf-8")
    (root / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    for key, value in QUIET_GIT_SETTINGS:
        subprocess.run(["git", "config", key, value], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=root, check=True)


@pytest.fixture(scope="session")
def sample_target_templates(tmp_path_factory: pytest.TempPathFactory) -> dict[tuple[str, ...], Path]:
    """The session's sample-target templates, keyed by everything their build is given.

    Building the sample target spawns git several times, and most of the suite
    asks for one; the tree is the same for every test that hands the build the
    same inputs, so it is built once per set of inputs per session — under
    `-n auto`, once per worker — and copied per test. The key is the tuple of
    arguments `build_sample_target` is called with after the root, which
    `target_template` states once and uses both to look the template up and to
    build it; today that is the configured workflow name alone. So a module
    that overrides `configured_workflow` gets a template built for the
    workflow it named, two sets of inputs never share one, and an input added
    to the build later joins the key with no second edit. The mapping starts
    empty and `target_template` fills it the first time a set of inputs is
    asked for.

    Nothing returns a template to a test: `target_root` copies it, and a test
    that mutates its copy leaves the template as it was built. `git init` runs
    in a fresh directory of its own, never inside a worktree, so the template's
    `.git` is a real directory rather than a `gitdir:` pointer and a copy of it
    is a repository of its own.
    """
    return {}


@pytest.fixture
def target_template(sample_target_templates: dict[tuple[str, ...], Path],
                    tmp_path_factory: pytest.TempPathFactory,
                    configured_workflow: str) -> Path:
    """The template `target_root` copies for the inputs this test gives the build.

    The build's inputs are stated once, as `inputs` — today the configured
    workflow name alone — and that one value is both the key the template is
    found under and, unpacked after the root, the arguments
    `build_sample_target` is called with. A fixture that gives the build a
    second setting adds it to `inputs` and the key follows by construction,
    so a template built with one value is never handed to a test that asked
    for another. Exposed so a test can assert the template is untouched after
    a test has mutated its copy. The first test in a session asking for a set
    of inputs builds it; every later one finds it.
    """
    inputs = (configured_workflow,)
    template = sample_target_templates.get(inputs)
    if template is None:
        template = tmp_path_factory.mktemp("sample-target-template") / "sample-target"
        build_sample_target(template, *inputs)
        sample_target_templates[inputs] = template
    return template


@pytest.fixture
def target_root(tmp_path: Path, target_template: Path) -> Path:
    """A sample target repository of this test's own, at the path it always had.

    A copy of the session template rather than a fresh build, so the per-test
    path spawns no process; `symlinks=True` carries `.git` faithfully, and the
    copy holds the same files and the same single commit the build wrote. It
    carries the template's git configuration too, so the settings
    `build_sample_target` writes hold in the copy as well: no git command a
    test runs in its target, or in a copy of the target's files it makes the
    same way in turn, starts maintenance, garbage collection or a file-system
    monitor that outlives the command. The copy stays strict — a file that
    cannot be copied fails it — because with that background work switched off
    nothing under the template should change while it is read.
    Each file is copied by the coordinator's own copy, which keeps the
    template's content, permission bits and modification times, as the copy it
    replaced did, and gives each file the moment of copying as its access
    time, so nothing a test finds in its target looks unused to the cleaner
    `set_modification_time` below describes.
    """
    root = tmp_path / "sample-target"
    shutil.copytree(target_template, root, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    return root


def commit_setup(root: Path, message: str = "setup for this test") -> None:
    """Commit what a test set up in a target repository after building it.

    story-021 added a clean-tree pre-flight: `run_story` refuses a fresh run
    whose target tree already holds work no stage produced, naming the paths,
    because a run commits the tree it ends on and so has to start from one it
    can account for. A test's own setup — the story artifact it installs, the
    config key it overrides — is part of the repository the run starts *from*,
    not something the run produced, so committing it is exactly what the
    refusal asks for and leaves every assertion pointed where it was.

    It lives here rather than being copied per module for the same reason the
    baseline resolution above does: one home for one fact.
    """
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", message],
                   cwd=root, check=True)


def set_modification_time(path: Path, when: float | None = None, *,
                          ns: int | None = None) -> Path:
    """Set a file's modification time and leave its access time where it is.

    The one way a test in this suite makes a file look old, or newer than it
    was: `when` in seconds since the epoch, or `ns` in nanoseconds, exactly one
    of them, as `os.utime` takes its two forms. A time in seconds is rounded
    down to the nanosecond, as `os.utime` rounds one, so a file set here has
    the modification time it would have had if both its times had been set to
    `when`. The modification time is the one every age and every freshness
    signature is read from, so it is the only time a test needs to move.

    The access time is left alone because the suite builds its repositories
    in the temporary folder, which macOS empties once a day of every file
    whose creation time and access time are both more than three days old.
    Setting a past moment moves a file's creation time back with it on APFS,
    and reading a file stamped that way does not refresh its access time, so a
    file whose access time was set into the past as well looks abandoned from
    the moment it is written, and can be deleted between the moment a test
    writes it and the moment the test reads it. Two plans were lost that way
    on 20 November 2026, in the middle of a suite run.
    `tests/test_no_test_makes_a_file_look_unused.py` holds every module under
    `tests/` to this route.

    A time that cannot be set raises `OSError` naming the path, rather than
    leave the file with times the test did not ask for. Returns the path, so a
    caller can set it and use it in one expression.
    """
    if (when is None) == (ns is None):
        raise TypeError("set_modification_time takes a time in seconds or in "
                        "nanoseconds, and exactly one of them")
    if ns is None:
        whole, fraction = divmod(when, 1)
        ns = int(whole) * 1_000_000_000 + int(fraction * 1_000_000_000)
    path = Path(path)
    try:
        os.utime(path, ns=(path.stat().st_atime_ns, ns))
    except OSError as error:
        raise OSError(
            f"Could not set the modification time of {path}: {error}"
        ) from error
    return path


#: The branch name `story_coordinator.base_branch` falls back to when a
#: repository states no base and publishes no `origin/HEAD`. Fixture
#: repositories are built on it so that the base the harness resolves is a
#: branch that exists, whatever `init.defaultBranch` the machine running the
#: suite happens to carry.
BASE_BRANCH_FALLBACK = "main"


def init_repository(root: Path,
                    message: str = "the tree this starts from") -> None:
    """Make `root` a git repository with everything under it committed.

    `build_sample_target` above does this for the target it builds. This is the
    same act for a root a module built itself, and it is what every fixture
    that drives `scripts/l5-plan` needs: since story-117 planning happens in a
    worktree cut from the base, so a directory that is not a repository is one
    no plan can be written in.

    The initial branch is named rather than inherited. A repository built here
    publishes no `origin/HEAD` and configures no `base_branch`, so the base
    resolves to `story_coordinator.base_branch`'s documented last resort, the
    literal below. Left to `git init`, the branch would be whatever the
    machine's `init.defaultBranch` says — `main` on a developer's laptop that
    has set it, `master` on a runner that has not — and a worktree cut from a
    branch that does not exist refuses the invocation. The fixture states the
    name so that what these tests exercise is the harness rather than the
    machine's git configuration.
    """
    subprocess.run(["git", "init", "-q", "-b", BASE_BRANCH_FALLBACK],
                   cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"],
                   cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", message],
                   cwd=root, check=True)


#: The settings git builds an identity from, which every repository this
#: file builds sets and which `git_names_nobody` takes away.
GIT_IDENTITY_KEYS = ("user.name", "user.email")


def git_names_nobody(root: Path, scratch: Path) -> dict[str, str]:
    """Make git name nobody in the repository at `root`, and say how.

    The identity the repository's own configuration gives is unset, and the
    variables returned point git's global configuration at an empty file
    written under `scratch` and turn its system configuration off, so neither
    the identity of whoever runs the suite nor one the machine's own git
    configuration carries can answer in its place. Whatever asks git must be
    handed those variables: a child's environment takes them as they are, and
    git started in the test's own process takes them through
    `monkeypatch.setenv`.

    A commit needs an identity, so a caller whose code under test commits gives
    git its author and committer through git's own `GIT_AUTHOR_*` and
    `GIT_COMMITTER_*` variables, which a commit reads and `git config` does not.

    It establishes what it claims rather than leaving that to its caller: each
    setting must be there to unset, so the unset is shown to remove something,
    and git is then asked for each under the variables returned and must give
    neither, so a caller cannot pass because git was answering from somewhere
    this did not reach.
    """
    for key in GIT_IDENTITY_KEYS:
        unset = subprocess.run(["git", "-C", str(root), "config", "--unset", key],
                               capture_output=True, text=True)
        assert unset.returncode == 0, (key, unset.stderr)
    nobody = scratch / "an-empty-git-config"
    nobody.parent.mkdir(parents=True, exist_ok=True)
    nobody.write_text("", encoding="utf-8")
    environment = {"GIT_CONFIG_GLOBAL": str(nobody), "GIT_CONFIG_NOSYSTEM": "1"}
    for key in GIT_IDENTITY_KEYS:
        asked = subprocess.run(["git", "-C", str(root), "config", key],
                               env={**os.environ, **environment},
                               capture_output=True, text=True)
        assert asked.returncode != 0 and not asked.stdout.strip(), \
            (key, asked.stdout)
    return environment


#: The story every target this file builds carries, and so the story every
#: helper below resolves a run root for unless a caller names another.
SAMPLE_STORY_ID = "story-001"


def run_root_for(root: Path, story_id: str = SAMPLE_STORY_ID) -> Path:
    """The tree a run of `story_id` invoked from `root` works in.

    Since story-117 a run does not work in the tree it was invoked from. It
    works in a worktree of its own, cut from the base and living outside the
    repository, unless the invoked tree is already standing on the story branch
    or a worktree for that branch already exists. So `root / runs_dir /
    story_id` is no longer where a run writes, and a fixture that computes it
    that way hands its fake runner a directory the coordinator is not reading.

    Resolved through the coordinator's own `resolve_run_root` rather than
    rebuilt here, so that a test and the run it drives cannot disagree about
    where the run works, and so this stays one derivation rather than a second
    one beside the harness's. It answers the same path before the run — where
    the worktree is going to be cut — and after it, where `worktrees.find` then
    finds the tree standing on the branch, so a fixture may resolve it once and
    use it on both sides of the run.

    That same-path promise is what licenses holding the answer for the rest of
    a test, and asking the coordinator costs two to four git commands, so the
    answer is held — but only once the tree it names exists and stands on the
    story branch. An answer naming a tree that does not exist yet, before a run
    cuts it or after a refusal, is never held: those are the calls a test makes
    to check that nothing was created. A held answer is handed back only while
    its tree still exists and its HEAD still names the branch, both read from
    files rather than asked of git; once the test removes or re-cuts the tree,
    or moves it onto another branch, the next call asks again. Where the tree
    still stands on the branch the coordinator would answer with that tree
    whatever else the test changed — `resolve_run_root` asks for an existing
    worktree before it derives a path — so changing where trees are configured
    to go does not change the answer either. A move this cannot see is dropped
    with `drop_held_run_roots` at the move. Nothing held outlives its test: an
    autouse fixture below empties the holding before and after every test.
    """
    config = harness_config.load_config(root)
    branch = story_coordinator.story_branch(config, story_id)
    key = (str(root), branch)
    held = _HELD_RUN_ROOTS.get(key)
    if held is not None and _stands_on(held, branch):
        return held
    _HELD_RUN_ROOTS.pop(key, None)
    path = story_coordinator.resolve_run_root(root, config, branch).path
    if _stands_on(path, branch):
        _HELD_RUN_ROOTS[key] = path
    return path


#: `run_root_for`'s held answers for the test now running, keyed by the
#: invoked root and the story branch. Emptied around every test by the autouse
#: fixture below, and by `drop_held_run_roots` at a move a test makes.
_HELD_RUN_ROOTS: dict[tuple[str, str], Path] = {}


def drop_held_run_roots() -> None:
    """Drop every answer `run_root_for` holds, so its next call asks again.

    For a test that changes where its run lives in a way the held answer's own
    check cannot see; removing, re-cutting or re-branching the tree is seen.
    """
    _HELD_RUN_ROOTS.clear()


@pytest.fixture(autouse=True)
def _run_roots_are_held_for_one_test():
    """Hold `run_root_for`'s answers for one test and no longer."""
    _HELD_RUN_ROOTS.clear()
    yield
    _HELD_RUN_ROOTS.clear()


# --------------------------------------------------------------------------
# No test starts a real inhibitor of idle sleep
#
# `l5-run` and `l5-inspect` hold the machine from idle sleep while they work,
# through `caffeinate` on macOS and `systemd-inhibit` on Linux, each found on
# PATH. A test driving either command — through its `main`, or as a process
# that inherits this one's environment — would otherwise start the real one
# and depend on the power management of the machine it runs on. So every test
# finds a stand-in for each first on its PATH, holding nothing: the one for
# `caffeinate` ends when the process it was told to wait for does, and the one
# for `systemd-inhibit` runs the command it was handed, which ends when the
# harness process does. A test of the hold itself starts it through the seams
# `keep_awake.held_awake` takes, as `tests/test_a_long_command_keeps_the_machine_awake.py`
# does, and meets neither.
# --------------------------------------------------------------------------

#: Each program a long command holds the machine awake through, and the
#: stand-in every test finds in its place.
INHIBITOR_STAND_INS = {
    "caffeinate": """\
#!/bin/sh
# Stands in for caffeinate: holds nothing, and ends when the process named
# after -w does.
pid=""
while [ $# -gt 0 ]; do
    if [ "$1" = "-w" ]; then pid="$2"; fi
    shift
done
[ -n "$pid" ] || exit 0
while kill -0 "$pid" 2>/dev/null; do sleep 1; done
""",
    "systemd-inhibit": """\
#!/bin/sh
# Stands in for systemd-inhibit: holds nothing, and runs the command it was
# handed after its own options.
while [ $# -gt 0 ]; do
    case "$1" in --*) shift ;; *) break ;; esac
done
[ $# -gt 0 ] || exit 0
exec "$@"
""",
}


@pytest.fixture(scope="session")
def inhibitor_stand_ins(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The directory holding the stand-ins, written once per session."""
    directory = tmp_path_factory.mktemp("inhibitor-stand-ins")
    for name, script in INHIBITOR_STAND_INS.items():
        (directory / name).write_text(script, encoding="utf-8")
        (directory / name).chmod(0o755)
    return directory


@pytest.fixture(autouse=True)
def _no_real_inhibitor_of_idle_sleep(inhibitor_stand_ins: Path, monkeypatch):
    """Put the stand-ins first on this test's PATH, and only for this test.

    Not on Windows: there the hold is a call the harness makes in its own
    process rather than a program it finds on PATH, and Windows would not
    start these scripts.
    """
    if ON_WINDOWS:
        return
    monkeypatch.setenv(
        "PATH", f"{inhibitor_stand_ins}{os.pathsep}{os.environ.get('PATH', '')}")


#: The Claude Code a test starts where it names none of its own, on every
#: system. It starts nothing and says so, so a test that never meant to reach
#: Claude Code fails naming that rather than running the developer's own.
UNNAMED_CLAUDE_STAND_IN = (
    "import sys\n"
    "print('no fake Claude Code was named for this test: name one through '\n"
    "      'conftest.fake_claude_environment', file=sys.stderr)\n"
    "sys.exit(1)\n"
)


@pytest.fixture(scope="session")
def unnamed_claude_stand_in(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The stand-in, written once per session."""
    path = tmp_path_factory.mktemp("claude-stand-in") / "claude_stand_in.py"
    path.write_text(UNNAMED_CLAUDE_STAND_IN, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _a_claude_code_that_starts_nothing(unnamed_claude_stand_in: Path, monkeypatch):
    """Name a Claude Code that starts nothing, on every system, for every test.

    Two things need it. `l5-plan`, `l5-assist`, `l5-run` and `l5-inspect` each
    refuse before they do anything where Claude Code cannot be started, and a
    Windows CI runner has no `claude.exe` on PATH. And a story run inspects
    its change by default, through `agent_runner.run_agent` rather than the
    runner a test hands `run_story`, so a test naming no Claude Code would
    otherwise start the developer's own — `claude` found on PATH, or whatever
    `launching.CLAUDE_COMMAND_VARIABLE` names in the environment the suite was
    started from — spending a real allowance on every inspection. So this one
    is named through that variable before every test, in place of whatever
    the environment named, which reaches every entry point's check and
    answers nothing if it is ever started. A test naming its own fake, or
    deleting the variable to test the lookup, does so after this and wins.
    """
    monkeypatch.setenv(launching.CLAUDE_COMMAND_VARIABLE,
                       interpreter_command(unnamed_claude_stand_in))


# --------------------------------------------------------------------------
# No model.
#
# The one guard a module runs every test under where nothing it does should
# reach a model. Each such module keeps its own control, which drives
# `agent_runner.run_agent` and expects the guard to fire.
# --------------------------------------------------------------------------

#: What the guard raises, which each module's control matches.
A_MODEL_WAS_INVOKED = "a model was invoked"


def starts_a_model(command) -> bool:
    """Whether `command`, as `subprocess.Popen` is handed it, starts Claude Code.

    It does where its words begin with the words the harness would start
    Claude Code with on the running system, asked of `launching` now rather
    than once: that is the suite's stand-in or the fake the test names, or,
    where a test deleted the variable, the program the lookup resolves. Where
    the harness can start no Claude Code there are no such words. It does too where its first
    word ends in `claude`, as the guard always refused on macOS and Linux.
    """
    if isinstance(command, (list, tuple)):
        words = [str(word) for word in command]
    else:
        words = [str(command)]
    if not words:
        return False
    try:
        claude = [str(word) for word in launching.claude_command()]
    except launching.ClaudeUnavailable:
        claude = []
    if claude and words[:len(claude)] == claude:
        return True
    return words[0].endswith(launching.CLAUDE)


def refuse_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn the one call that would reach a model into a failure.

    `agent_runner.run_agent` is the only place in the harness that starts the
    CLI, and `subprocess.Popen` is the call it reaches. The guard wraps `Popen`
    rather than replacing it, because `subprocess.run` — which every git call a
    test makes goes through — is built on it; what it refuses is a command
    `starts_a_model` says starts Claude Code, raising `A_MODEL_WAS_INVOKED`.
    """
    import agent_runner

    real = agent_runner.subprocess.Popen

    def guarded(command, *args, **kwargs):
        if starts_a_model(command):
            raise AssertionError(A_MODEL_WAS_INVOKED)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(agent_runner.subprocess, "Popen", guarded)


def _stands_on(tree: Path, branch: str) -> bool:
    """Whether `tree` exists and its HEAD names `branch`, read from its files.

    A linked worktree's `.git` is a file naming its git directory; a main
    tree's is the directory itself. Anything that cannot be read answers no,
    which only ever costs a fresh answer from the coordinator.
    """
    marker = Path(tree) / ".git"
    try:
        if marker.is_dir():
            git_dir = marker
        else:
            text = marker.read_text(encoding="utf-8").strip()
            if not text.startswith("gitdir:"):
                return False
            git_dir = Path(text[len("gitdir:"):].strip())
            if not git_dir.is_absolute():
                git_dir = Path(tree) / git_dir
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return False
    return head == f"ref: refs/heads/{branch}"


def run_dir_for(root: Path, story_id: str = SAMPLE_STORY_ID) -> Path:
    """The run directory a run of `story_id` invoked from `root` writes into.

    `run_root_for` above says which tree, and the configured `runs_dir` under
    it says where in that tree, exactly as `run_story` composes the two.
    """
    config = harness_config.load_config(root)
    runs_dir = config.get("runs_dir", ".harness/runs")
    return run_root_for(root, story_id) / runs_dir / story_id


def worktree_a_run_left(root: Path, story_id: str = SAMPLE_STORY_ID) -> Path:
    """The tree a run of `story_id` worked in, created as that run would have.

    Since story-117 a run that got anywhere has a worktree of its own, standing
    on the story branch and holding its run directory. A test standing in for a
    run that got that far — a crashed one, an escalated one, one whose tree the
    test wants to dirty — needs that tree to exist, and creating a plain
    directory at its path is not the same thing: it is exactly what the next
    run's `git worktree add` refuses to write into.
    """
    tree = run_root_for(root, story_id)
    if not tree.exists():
        config = harness_config.load_config(root)
        branch = story_coordinator.story_branch(config, story_id)
        start = None if story_coordinator.branch_exists(Path(root), branch) \
            else "HEAD"
        made = worktrees.add(Path(root), tree, branch, start)
        assert not made.problems, made.problems
    return tree


def run_directory_a_run_left(root: Path,
                             story_id: str = SAMPLE_STORY_ID) -> Path:
    """The run directory of a run a test is standing in for, created.

    The tree above, with the run directory inside it, which is where a test
    that hand-writes a state.json has to write it for the next run to read it.
    """
    worktree_a_run_left(root, story_id)
    directory = run_dir_for(root, story_id)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def log_path_for(root: Path, story_id: str = SAMPLE_STORY_ID) -> Path:
    """The stage log a run of `story_id` invoked from `root` appends to.

    The run root's, for `run_dir_for`'s reason: the log is written in the tree
    the run works in. A refused run has no such tree, so the same expression
    says both "the log a run wrote" and "the log a refusal did not write".
    The path is the coordinator's own derivation, so an unset `logs_dir`
    falls back exactly where the coordinator's does.
    """
    config = harness_config.load_config(root)
    return harness_config.run_log_path(run_root_for(root, story_id), config,
                                       story_id)


# --------------------------------------------------------------------------
# Building a history instead of reaching for this repository's own
#
# The five resolvers above answer a question about a commit graph, and they are
# the sanctioned route to *this* repository's. What they are not is a source of
# ordinary inputs. A module that wanted a sentence, an earlier version of a
# function, or the set of paths some past change touched was using the history
# as an instrument, and its answers then moved when something was committed,
# renamed, squashed or rebased -- none of which is a property of the code under
# test. story-051 measured the price: a pinned revision rebased away by a
# squash merge, then a content search that collided with the story's own
# documentation, and a whole retry budget spent on one sentence.
#
# So a test that needs a commit graph builds one, exactly as a test that needs
# a workflow builds one. `constructed_story` is that builder: a repository
# under a temporary directory in which one story has already run and committed,
# with the paths it respected and the paths it violated named by the caller. It
# is the same shape `target_root` builds for a run, and the same shape the
# pre-story control family in `tests/test_shared_baseline_resolution.py`
# established -- generalised here once rather than copied into each of the
# modules that needs it.
#
# And a test that needs a *text* this repository once carried -- the source of
# a file before a repair, the wording of a document before a correction --
# carries it as a committed fixture under `tests/history-fixtures/` and reads
# it with `history_fixture`. Committed, so it is evidence the repository holds
# rather than an answer git recomputes; read from the working tree, so no
# rebase, squash or rename moves it.
# --------------------------------------------------------------------------


#: Where a constructed story's validation file sits inside a repository a test
#: builds. Deliberately not the name of any module under `tests/`: the
#: resolution consults `STORY_ORIGINS` by basename, and a constructed
#: repository holds exactly one story, whose only lineage is its own path.
CONSTRUCTED_VALIDATION_REL = "tests/test_constructed_story_validation.py"

#: What the builder writes as the constructed story's own validation file. Its
#: content is irrelevant to every assertion -- what matters is the commit that
#: adds it -- so it is a file that would run if anybody ran it.
CONSTRUCTED_VALIDATION_SOURCE = "def test_the_constructed_story():\n    assert True\n"


def _sample_under(guarded: str) -> tuple[str, str]:
    """A file the guarded pathspec covers, and a second one it would also cover.

    A pathspec naming a directory -- `schemas/`, or `.harness/stories` -- is
    covered by anything beneath it, and a pathspec naming a file is covered by
    itself. The second name is what an *addition* inside the story's own run
    commit looks like, which is the case a `--diff-filter=MD` assertion
    deliberately lets through.
    """
    if guarded.endswith("/") or not Path(guarded).suffix:
        base = guarded.rstrip("/")
        return f"{base}/kept.txt", f"{base}/brand-new.txt"
    return guarded, f"{guarded}.new"


def constructed_story(tmp_path: Path, *,
                      respected: Sequence[str] = (),
                      violated: Sequence[str] = (),
                      violation: str = "modify",
                      validation_rel: str = CONSTRUCTED_VALIDATION_REL,
                      name: str = "constructed-story") -> Path:
    """A repository in which one story has already run and committed.

    Commit 1 is the pre-story state: every path named in `respected` and in
    `violated` exists there. Commit 2 is the story's own run commit -- it adds
    the validation file, makes an unrelated change the story is entitled to,
    and touches each path in `violated` and nothing else.

    That is the shape of a finished branch, and the shape in which `git diff
    HEAD` reports nothing no matter what the story did. `story_diff` bounded at
    the story's own range reports the violated paths and stays empty for the
    respected ones, which is what lets a scope assertion be *checked* here
    rather than recalled out of a history that moves.

    `violation` says how the run commit touches a violated path: `modify`
    rewrites it, `delete` removes it, and `add` leaves it alone and adds a
    sibling beside it instead.
    """
    if violation not in ("modify", "delete", "add"):
        raise ValueError(f"violation must be modify, delete or add, not "
                         f"{violation!r}")
    root = Path(tmp_path) / name
    root.mkdir(parents=True)
    _run_git(root, "init", "-q")
    for guarded in (*respected, *violated):
        subject, _ = _sample_under(guarded)
        _write(root, subject, "the pre-story content\n")
    _write(root, "unrelated.txt", "something the story may touch\n")
    _commit(root, "pre-story")

    _write(root, validation_rel, CONSTRUCTED_VALIDATION_SOURCE)
    _write(root, "unrelated.txt", "the story's own legitimate change\n")
    for guarded in violated:
        subject, sibling = _sample_under(guarded)
        if violation == "modify":
            _write(root, subject, "rewritten inside the story's own run commit\n")
        elif violation == "delete":
            (root / subject).unlink()
        else:
            _write(root, sibling, "an addition inside the story's own run commit\n")
    _commit(root, "the story's own run commit")
    return root


def constructed_story_diff(root: Path, paths: Sequence[str], **kwargs) -> str:
    """`story_diff` for the story `constructed_story` built.

    The caller's own predicate keeps its shape -- empty means the constructed
    story left those paths alone -- and the repository it asks is the one the
    test built.
    """
    return story_diff(list(paths),
                      validation_file=Path(root) / kwargs.pop(
                          "validation_rel", CONSTRUCTED_VALIDATION_REL),
                      repo=Path(root), **kwargs)


#: The story a constructed escalation or completion commit names. A number
#: this repository does not carry, so a constructed history can never be
#: mistaken for its own.
CONSTRUCTED_STORY_ID = "story-900"

#: The title a constructed completion commit's subject carries. Only its
#: presence matters -- the subject shape is `<story-id>: <title>` and an empty
#: title is not a completion -- so it says what the story is for.
CONSTRUCTED_STORY_TITLE = "A story a test built for itself"


def _escalation_message(story_id: str, stage: str) -> str:
    """The message the coordinator writes when a run escalates.

    Composed through the coordinator's own writer rather than spelled here, so
    a constructed history carries the subject and body a real escalation
    carries and a change to either moves this with it.
    """
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=f"story/{story_id}",
                                       current_stage=stage)
    return story_coordinator.escalation_commit_message(
        state, "the constructed story stopped here")


def _completion_message(story_id: str, title: str, *,
                        amended: bool = False) -> str:
    """The message the coordinator writes when a run finishes, likewise.

    `amended` asks for the form `_complete` writes when it rewrites this
    story's own escalation commit rather than adding a commit on top of it.
    Composed through the coordinator either way, so a constructed history
    never carries a second spelling of the subject or the marker.
    """
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=f"story/{story_id}")
    return story_coordinator.completion_commit_message(state, title,
                                                       amended=amended)


def build_history(root: Path, commits: Sequence[dict]) -> list[str]:
    """A repository built commit by commit, returning each commit's sha.

    Each entry describes one commit: `write` maps a repository-relative path to
    its text, `delete` names paths to remove, `rename` maps an old path to a
    new one, and `message` names the commit. It exists so a module proving one
    of the resolvers can build the *shape* it is about -- a rename, a
    revert-and-restore, a squash -- rather than a repository plus four
    hand-rolled `subprocess` calls beside it.

    Renames are applied first, then writes, then deletions, so one commit can
    move a path and rewrite it at its new name -- which is the rename this
    repository actually made, and the one that silently empties a read bounded
    by a path's own add-commit.
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    _run_git(root, "init", "-q")
    shas = []
    for index, entry in enumerate(commits):
        for old, new in entry.get("rename", {}).items():
            (root / new).parent.mkdir(parents=True, exist_ok=True)
            _run_git(root, "mv", old, new)
        for relative, text in entry.get("write", {}).items():
            _write(root, relative, text)
        for relative in entry.get("delete", ()):
            (root / relative).unlink()
        shas.append(_commit(root, entry.get("message", f"commit {index + 1}")))
    return shas


#: The trunk a constructed story branch is cut from and merged back into.
#: Named rather than left to `git init`'s default, which differs by git
#: version and by the developer's own configuration.
CONSTRUCTED_TRUNK = "trunk"


#: The three branch shapes a completion can reach a trunk in. The keys are
#: what `story_branch_on_trunk` builds and what a parametrised test derives
#: its cases from, so no module writes a fourth name of its own.
#:
#:   `amended`      -- one commit carrying both the work the escalation
#:                     committed and the completion message: what `_complete`
#:                     leaves since story-065.
#:   `added`        -- the escalation commit with a separate *empty* completion
#:                     commit on top of it: the way the harness built one
#:                     before story-065, and the shape a rebase drops.
#:   `unescalated`  -- one ordinary completion commit carrying the work: a run
#:                     that never escalated.
BRANCH_SHAPES = ("amended", "added", "unescalated")

#: What the story's own commit writes into the branch, so that every shape
#: above carries the same tree and the shapes differ in their commits alone.
CONSTRUCTED_WORK_REL = "work.py"


def story_branch_on_trunk(tmp_path: Path, *, shape: str,
                          story_id: str = CONSTRUCTED_STORY_ID,
                          title: str = CONSTRUCTED_STORY_TITLE,
                          stage: str | None = None,
                          name: str | None = None) -> Path:
    """A repository with a moved-on trunk and a story branch of `shape`.

    The input a merge assertion needs: `CONSTRUCTED_TRUNK` holds the pre-story
    commit and one commit of its own made after the branch was cut -- so a
    merge is a real merge and a rebase has something to replay onto -- and
    `story/<story_id>` holds the story, built in one of `BRANCH_SHAPES`.

    Every shape leaves the same tree on the branch. What differs is the commits
    the trunk is asked to take, which is the whole subject of a merge-method
    assertion. The escalation commit names `stage`, which defaults to the
    coordinator's verifying stage.
    """
    if shape not in BRANCH_SHAPES:
        raise ValueError(f"shape must be one of {BRANCH_SHAPES}, not {shape!r}")
    if stage is None:
        stage = VERIFYING_STAGE
    root = Path(tmp_path) / (name or f"{shape}-branch")
    root.mkdir(parents=True)
    _run_git(root, "init", "-q")
    _run_git(root, "config", "user.email", "t@t")
    _run_git(root, "config", "user.name", "t")
    _write(root, "unrelated.txt", "something the story may touch\n")
    _commit(root, "pre-story")
    _run_git(root, "branch", "-M", CONSTRUCTED_TRUNK)

    _run_git(root, "checkout", "-q", "-b", f"story/{story_id}")
    _write(root, CONSTRUCTED_WORK_REL, "the work the story committed\n")
    if shape == "unescalated":
        _commit(root, _completion_message(story_id, title))
    else:
        _commit(root, _escalation_message(story_id, stage))
        if shape == "amended":
            _amend(root, _completion_message(story_id, title, amended=True))
        else:
            _commit(root, _completion_message(story_id, title))

    _run_git(root, "checkout", "-q", CONSTRUCTED_TRUNK)
    _write(root, "trunk-moved.txt", "a commit the trunk took meanwhile\n")
    _commit(root, "the trunk moved on while the story was in flight")
    return root


def merge_commit(root: Path, branch: str, trunk: str = CONSTRUCTED_TRUNK
                 ) -> str:
    """`branch` taken by `trunk` as a merge commit: every commit preserved."""
    root = Path(root)
    _run_git(root, "checkout", "-q", trunk)
    _run_git(root, "merge", "-q", "--no-ff", "-m",
             f"Merge branch '{branch}'", branch)
    return _run_git(root, "rev-parse", "HEAD").strip()


#: What a squash merge writes before each folded commit when it composes the
#: merge commit's body. The forge's own default, reproduced here because the
#: body is exactly what decides whether a completion survives a squash.
SQUASH_BULLET = "* "


def squash_merge(root: Path, branch: str, trunk: str = CONSTRUCTED_TRUNK, *,
                 pull_request_title: str = "Land the story (#7)") -> str:
    """`branch` taken by `trunk` as one squashed commit.

    A real `git merge --squash` for the tree, then the commit the forge makes
    of it: the pull request's *title* as the subject -- which is why matching a
    completion against `%s` alone found nothing -- and the folded commits'
    whole messages as the body, oldest first, each led by `SQUASH_BULLET`.

    The body is composed from the branch's own commits rather than from
    `.git/SQUASH_MSG`, whose `Squashed commit of the following:` form is git's
    and not the one a story reaches a trunk in.
    """
    root = Path(root)
    _run_git(root, "checkout", "-q", trunk)
    _run_git(root, "merge", "-q", "--squash", branch)
    log = _run_git(root, "log", "--reverse", "--format=%B%x00",
                   f"{trunk}..{branch}")
    folded = [message.strip("\n") for message in log.split("\0")
              if message.strip()]
    body = "\n\n".join(
        SQUASH_BULLET + message.replace("\n", "\n  ").strip()
        for message in folded)
    _run_git(root, "commit", "-q", "-m", pull_request_title, "-m", body)
    return _run_git(root, "rev-parse", "HEAD").strip()


def rebase_merge(root: Path, branch: str, trunk: str = CONSTRUCTED_TRUNK
                 ) -> str:
    """`branch` replayed onto `trunk` and fast-forwarded, as a forge rebases.

    `--no-keep-empty --empty=drop` rather than the bare command, because bare
    `git rebase` *keeps* a commit that was already empty before the replay and
    a forge's rebase-merge does not -- it replays each commit as a cherry-pick,
    and a cherry-pick of an empty commit produces nothing. Dropping is what
    this repository's own trunk shows: two escalated stories reached it
    carrying their escalation commit and nothing saying they had finished,
    which is the defect story-065 exists to repair. Reproducing the forge
    rather than the local default is the whole point of driving a real rebase
    here.
    """
    root = Path(root)
    _run_git(root, "checkout", "-q", branch)
    _run_git(root, "rebase", "-q", "--no-keep-empty", "--empty=drop", trunk)
    _run_git(root, "checkout", "-q", trunk)
    _run_git(root, "merge", "-q", "--ff-only", branch)
    return _run_git(root, "rev-parse", "HEAD").strip()


#: The three ways a trunk takes a branch, by the name a reader knows each by.
#: A module parametrises over this mapping rather than naming the methods
#: itself, so a method added here is a method every merge assertion drives.
MERGE_METHODS = {
    "merge commit": merge_commit,
    "squash merge": squash_merge,
    "rebase merge": rebase_merge,
}


def _write(root: Path, relative: str, text: str) -> Path:
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _run_git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, check=True).stdout


def _commit(root: Path, message: str) -> str:
    _run_git(root, "add", "-A")
    _run_git(root, "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-q", "--allow-empty", "-m", message)
    return _run_git(root, "rev-parse", "HEAD").strip()


def _amend(root: Path, message: str) -> str:
    """HEAD's message replaced, its tree kept: the shape `_complete` amends to."""
    _run_git(root, "add", "-A")
    _run_git(root, "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-q", "--amend", "--allow-empty", "-m", message)
    return _run_git(root, "rev-parse", "HEAD").strip()


#: Where a text this repository once carried is kept, once committed. A
#: directory rather than a module, and a `.py.txt` suffix rather than `.py`, so
#: the suite's own scans -- each of which globs `tests/*.py` -- neither collect
#: a fixture as a test module nor report the very defect a pre-repair fixture
#: exists to carry.
HISTORY_FIXTURES = Path(__file__).resolve().parent / "history-fixtures"


def history_fixture(name: str) -> str:
    """A text this repository once carried, read from the fixture that holds it.

    The alternative is `git show <revision>:<path>`, which answers the same
    question until the revision is rebased away, the path is renamed or the
    branch is squashed -- and then answers a different one, or none. A
    committed fixture is the same evidence with none of that: it is in the tree
    this repository ships, it is diffable, and a story that changes it changes
    it visibly.

    Raises rather than returning empty, so a fixture that has been moved fails
    as itself rather than as an assertion that has stopped seeing anything.
    """
    path = HISTORY_FIXTURES / name
    if not path.is_file():
        raise AssertionError(
            f"{name} is not carried under {HISTORY_FIXTURES.name}/; a text this "
            f"repository once carried is committed there rather than resolved "
            f"out of the commit graph")
    return path.read_text(encoding="utf-8")


def first_retry_route(workflow: dict) -> tuple[str, str]:
    """The first retry category a workflow declares, and where it routes.

    story-028 replaced the verifier's constant `on_failure.retry_stage` with
    a category-keyed routing table, so a verdict recommending a retry has to
    name a category for the coordinator to route it on. A test that drives a
    retry reads the pair off the loaded workflow here rather than writing its
    own derivation of it, for the same reason the baseline resolution above
    lives here: one home for one fact.
    """
    for stage in workflow["stages"]:
        routes = stage.get("on_failure", {}).get("retry_routing", {})
        for category, route in routes.items():
            return category, route["stage"]
    raise AssertionError("the loaded workflow declares no retry routes")


def echo_guidance(entries: Sequence[str], *,
                  unmet: str | None = "the retry did not close this") -> list[dict]:
    """The `guidance_outcomes` a verdict must carry to account for `entries`.

    story-050 made a failed verdict answer the guidance that directed the
    attempt it judges, entry by entry: every `current_focus` focus and every
    `preserve_behavior` string, echoed verbatim. A verdict that does not is
    escalated by the coordinator as a mismatch, so any fixture whose fake
    verifier fails a *retried* attempt has to echo the guidance in force for
    it. That composition lives here rather than once per module, for the same
    reason the baseline resolution and the retry route do.

    `unmet` marks every entry as not met, which is the ordinary under-delivery
    case and routes exactly as a failed verdict always has. Passing `None`
    reports every entry met. That alone is not the contradiction the
    defective-guidance branch exists for since story-263: a failed verdict
    meeting every entry is treated as guidance that sanctioned its failure
    only where one of its blocking issues falls under an entry in force, which
    `placing_issues_under` composes. Met in full with no issue placed, it
    routes as an ordinary failure.
    """
    return [
        {"guidance": entry} if unmet is None
        else {"guidance": entry, "unmet": unmet}
        for entry in entries
    ]


def placing_issues_under(verdict: dict, entries: Sequence[str]) -> dict:
    """`verdict` with every blocking issue placed under an entry in force.

    The composition a fixture needs to drive the defective-guidance re-run
    since story-263: each blocking issue names the first of `entries` as the
    entry it falls under, through the field the coordinator declares, so the
    name is read rather than typed. With no entries in force the verdict is
    returned untouched, because no issue can fall under guidance that is not
    there. The blocking issues are copied, so the verdict handed in is left
    as it was.
    """
    if not entries:
        return verdict
    field = story_coordinator.GUIDANCE_ENTRY_FIELD
    return {
        **verdict,
        "blocking_issues": [
            {**issue, field: entries[0]}
            for issue in verdict.get("blocking_issues", [])
        ],
    }


def guidance_in_force(run_dir: Path) -> list[str]:
    """The guidance entries the coordinator recorded as directing this attempt.

    Read off `state.json`, which is where story-050 put the routing input for
    the defective-guidance check: a fake verifier that answers this answers
    exactly what the coordinator will compare it against, whichever path
    routed the attempt — including a correction or repair pass, which writes
    no guidance and so leaves none in force.
    """
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    return list(state.get("guidance_in_force", []))


def answering_guidance(verdict: dict, run_dir: Path, *,
                       unmet: str | None = "the retry did not close this") -> dict:
    """`verdict` with the guidance in force accounted for, when there is any.

    The one call a fixture whose subject is something else needs: a failed
    verdict on a retried attempt reports every entry unmet, and a verdict with
    no guidance in force is returned untouched, so a first verification
    carries no `guidance_outcomes` key at all.
    """
    entries = guidance_in_force(run_dir)
    if not entries or verdict.get("status") != "failed":
        return verdict
    return {**verdict, "guidance_outcomes": echo_guidance(entries, unmet=unmet)}


class TimeModuleWith:
    """The time module as one orchestration module reads it, with the
    functions named here replaced and every other one the real module's.

    Installed with `monkeypatch.setattr(module, "time", ...)`, so only that
    module's reads move: a stage clock read off a counter a test advances, or
    the moment a claim is judged against, without anything here waiting and
    without reaching into the clock every other module in the process reads.
    It replaces readings rather than reading anything itself, which is what
    keeps a module using it off `tests/test_no_test_bounds_the_machine.py`'s
    list of modules that read a clock.
    """

    def __init__(self, **replaced):
        self._replaced = dict(replaced)

    def __getattr__(self, name: str):
        if name in self._replaced:
            return self._replaced[name]
        return getattr(time, name)


@pytest.fixture
def harness_root() -> Path:
    return HARNESS_ROOT


# --------------------------------------------------------------------------
# Building a workflow instead of reaching for the shipped one
#
# Almost every module under tests/ that loads `workflows/story-workflow.json`
# is not testing that definition. It is testing a mechanism -- does the
# coordinator self-route, route a retry, refuse a malformed declaration,
# enforce a boundary -- and it reached for the live artifact to avoid writing a
# stage name or a restricted prefix into the test. The rule that produced that
# is right and stays: a test writes no stage name, no prefix and no artifact
# name of its own. What was wrong is *which* workflow the names were derived
# from. Deriving them from what this repository happens to deploy makes a
# deployment fact into something the suite enforces: story-047 granted one
# stage a `max_self_routes` budget, a correct one-line change, and reddened
# four assertions in a module with nothing to say about whether that grant was
# right.
#
# So a test builds the workflow it needs and derives its names from that. The
# builder is deliberately small and compositional rather than one canonical
# fixture: a single definition serving thirty modules accretes until it is a
# second shipped workflow with the same coupling. A test asks for the stages it
# needs and the declarations it is about; every key it does not ask for is
# absent from what it gets, so a module can build a case this repository does
# not deploy.
#
# It resolves nothing this repository ships. `build_workflow` reads no file at
# all -- no workflow, no configuration, no rules -- which is a property
# `tests/test_shipped_workflow_is_valid.py` demonstrates by running it against
# a filesystem where this repository is not reachable rather than by asserting
# about its source.
# --------------------------------------------------------------------------


#: The one stage name the harness itself writes. `story_coordinator` keys its
#: verdict handling on the stage of this name, and admits an inspection
#: declaration on it and on no other, so a built workflow whose run must reach
#: a verdict has to call that stage this. It is a fact about the harness rather
#: than about what this repository deploys, so it is read from the one place
#: orchestration declares it rather than restated: a copy here would be a
#: second statement of a declared value, free to disagree with the first. A
#: module that needs it derives it from the fixture exactly as it derives every
#: other name -- rather than spelling it at a call site.
#: `tests/test_shipped_workflow_is_valid.py` holds orchestration to declaring it
#: once, and `tests/test_an_inspection_is_declared_only_on_the_stage_that_judges.py`
#: shows the verdict handling and the declaration check both reading it.
VERIFYING_STAGE = story_coordinator.VERIFYING_STAGE

#: The artifact names the *harness* writes down, as distinct from the ones a
#: workflow declares. `context_assembler.build_context` reads each of these off
#: the run directory by a fixed name to fill a prompt placeholder, and
#: `story_coordinator` reads the verdict by a fixed name to route on it, so a
#: built workflow whose run must reach those code paths has to call its
#: artifacts these. They are facts about the harness rather than about what this
#: repository deploys — changing the shipped workflow does not change one of
#: them — and they are held here, once, so that a module that needs one derives
#: it from the fixture rather than spelling it at a call site. The one of them
#: orchestration declares as a named constant, the tester's results record, is
#: read from that constant as `VERIFYING_STAGE` is. The others are written here
#: because the harness reads each by a literal no named constant holds.
#: `tests/test_shipped_workflow_is_valid.py` holds the harness to them. The
#: clean-clone record is the exception since story-286: the coordinator reads
#: it off the judging stage's `clean_clone` declaration and hands it to every
#: stage, so `CLEAN_CLONE_RESULT` is only the name the fixtures here declare it
#: under, and a module proving the name is read off the declaration declares a
#: name of its own.
CHANGED_FILES = "changed-files.json"
TESTER_CHANGED_FILES = "tester-changed-files.json"
DOCUMENTER_CHANGED_FILES = "documenter-changed-files.json"
IMPLEMENTATION_SUMMARY = "implementation-summary.md"
TEST_RESULTS = story_coordinator.TEST_RESULTS_RECORD
DOCUMENTATION_REPORT = "documentation-report.md"
VERIFICATION_RESULT = "verification-result.json"
RETRY_GUIDANCE = "retry-guidance.json"
CLEAN_CLONE_RESULT = "clean-clone-result.json"
CLAIM_SUPPORT_RESULT = "claim-support-result.json"


class StageRef:
    """A reference to a stage of the workflow being built, by position.

    A route names its destination stage, and the destination's name is
    assigned by the builder rather than by the caller -- so a caller that
    wanted to write the name would have to know what the builder was going to
    choose. It names the position instead and the builder substitutes the
    name, which keeps the rule intact from the caller's side: the test never
    writes a stage name, it points at one.
    """

    __slots__ = ("index",)

    def __init__(self, index: int):
        self.index = index

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"StageRef({self.index})"


def workflow_stage(*, name: str | None = None, prompt: str | None = None,
                   outputs: Sequence[str] | None = None,
                   changed_files: str | None = None,
                   may_not_create: Sequence[str] | None = None,
                   may_only_change: Sequence[str] | None = None,
                   max_self_routes: object = None,
                   max_bookkeeping_self_routes: object = None,
                   revert_check: dict | None = None,
                   clean_clone: dict | None = None,
                   retry_routing: dict | None = None,
                   schemas: dict | None = None,
                   **extra) -> dict:
    """One stage declaration, carrying exactly what the caller asked for.

    Every argument defaults to a sentinel meaning "not asked for", and an
    argument not asked for produces no key: a stage built with no
    `max_self_routes` declares no budget, which is a different thing from
    declaring zero, and the coordinator treats the two differently. `extra`
    exists so a test needing a key nobody has needed yet can pass it without
    the builder growing an argument for it first -- but a key more than one
    module needs should become an argument here rather than being spelled at
    each call site.

    `max_self_routes` is checked against a sentinel rather than against None
    because zero and False are both values a test builds deliberately, to
    drive the pre-flight that refuses a budget which is not a count.
    `max_bookkeeping_self_routes` is checked on exactly those terms and for
    exactly that reason, and the distinction matters more there: an absent
    bookkeeping budget means the stage never opted into the split, while a
    declared zero is a deliberate refusal of it, and the coordinator spends
    the two differently. A stage built without it declares none.
    """
    declaration: dict = {"name": name} if name is not None else {}
    if prompt is not None:
        declaration["prompt"] = prompt
    if outputs is not None:
        declaration["outputs"] = list(outputs)
    if changed_files is not None:
        declaration["changed_files"] = changed_files
    if may_not_create is not None:
        declaration["may_not_create"] = list(may_not_create)
    if may_only_change is not None:
        declaration["may_only_change"] = list(may_only_change)
    if max_self_routes is not None:
        declaration["max_self_routes"] = max_self_routes
    if max_bookkeeping_self_routes is not None:
        declaration["max_bookkeeping_self_routes"] = max_bookkeeping_self_routes
    if revert_check is not None:
        declaration["revert_check"] = dict(revert_check)
    if clean_clone is not None:
        declaration["clean_clone"] = dict(clean_clone)
    if retry_routing is not None:
        declaration["on_failure"] = {"retry_routing":
                                     {category: dict(route)
                                      for category, route in retry_routing.items()}}
    if schemas is not None:
        declaration["schemas"] = dict(schemas)
    declaration.update(extra)
    return declaration


def _substitute_refs(value, names: list[str]):
    """Replace every StageRef in a built definition with the stage's name."""
    if isinstance(value, StageRef):
        if not 0 <= value.index < len(names):
            raise AssertionError(
                f"this workflow has {len(names)} stages, so {value!r} names "
                f"nothing; a route must point at a stage the builder built")
        return names[value.index]
    if isinstance(value, dict):
        return {key: _substitute_refs(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [_substitute_refs(item, names) for item in value]
    return value


#: What a built definition says it is for when its caller does not care. Every
#: definition must carry an applies_when -- the coordinator refuses one that
#: does not at pre-flight -- so a builder with no default would make every
#: coordinator-driven run in the suite refuse for a reason no module is about.
#: A test whose subject *is* the field states it, by passing applies_when.
BUILT_APPLIES_WHEN = (
    "the built workflow is the one to plan under, which is what a fixture "
    "says when the assertion it serves is about something else"
)


def build_workflow(*stages: dict, name: str = "built-workflow",
                   applies_when: str = BUILT_APPLIES_WHEN) -> dict:
    """A workflow definition assembled from what the caller asked for.

    Reads nothing. Every stage the caller did not describe is absent, every
    key a stage did not ask for is absent, and the names are the builder's --
    positional unless a caller named one -- so a test derives its stage names
    from the definition it built exactly as it used to derive them from the
    definition this repository ships.

    A stage's `prompt` defaults to a file named for the stage, because
    `materialize_workflow` writes one per stage and the coordinator loads a
    template by the name the declaration carries.

    `applies_when` is the one key that is defaulted rather than absent-unless-
    asked-for, because it is the one key a definition is required to carry:
    without a default every built definition would be refused at pre-flight.
    A caller states it to say something about the field, and passes None to
    build a definition that carries none.
    """
    names = [stage.get("name") or f"stage-{index + 1}"
             for index, stage in enumerate(stages)]
    if len(set(names)) != len(names):
        raise AssertionError(f"two stages of {name} share a name: {names}")
    built = []
    for stage_name, stage in zip(names, stages):
        declaration = {"name": stage_name,
                       "prompt": stage.get("prompt", f"{stage_name}.md")}
        for key, value in stage.items():
            if key in ("name", "prompt"):
                continue
            declaration[key] = value
        built.append(_substitute_refs(declaration, names))
    definition: dict = {"name": name, "stages": built}
    if applies_when is not None:
        definition["applies_when"] = applies_when
    return definition


#: The context fields a materialized stage prompt renders. Named here, in the
#: fixture, for the same reason the builder assigns stage names here: a module
#: asserting on a rendered prompt derives the field it is looking for from what
#: the fixture declares rather than from what this repository's own templates
#: happen to say today. A test needing a field this does not list passes its
#: own template to `materialize_workflow`.
BUILT_PROMPT_FIELDS = (
    "story", "acceptance_criteria", "stage_exceptions", "run_dir",
    "test_command", "tests_dir", "repository_standards", "testing_standards",
    "architecture_docs", "architecture_doc_paths", "workflow_stages",
    "stage_path_restrictions", "retry_routes", "blocked_paths",
    "changed_files", "tester_changed_files", "documenter_changed_files",
    "implementation_summary", "documentation_report", "test_results",
    "verification_result", "latest_verifier_finding", "retry_guidance",
    "clean_clone_result", "revert_check_result", "self_route_result",
    "retry_state",
)

#: The shared partial the assembler resolves before injecting it, mirrored here
#: so a run against a built harness root renders a `{{harness_layer}}` the way a
#: run against a deployed one does. Its text is the fixture's own.
BUILT_HARNESS_LAYER = """\
[Built Harness Layer]

Blocked paths:
{{blocked_paths}}

Granted commands:
{{allowed_tools}}
"""


def shared_texts_named(template: str) -> list[str]:
    """The files of the shared texts a stage's template names, read off the
    harness's own table of them."""
    named = set(context_assembler.PLACEHOLDER.findall(template))
    return [file for placeholder, file in context_assembler.SHARED_TEXTS.items()
            if placeholder in named]


def prompt_as_given(prompt: str | Path, root: Path = HARNESS_ROOT) -> str:
    """A stage's prompt as the stage is given it: its template with every
    shared text the template names put in place.

    The one reader of what a prompt states. A sentence may be in the template
    or in a shared text the template names, and may move between the two, so a
    test asking what a stage is told reads it here and never off one file. The
    placeholders a run fills with its own state are left as written, so a test
    can still find the slot something is rendered under.

    `prompt` is a template's file name, read beneath `root`, or the path of
    one, read where it is with the shared texts beside it.
    """
    path = Path(prompt)
    if not path.is_absolute():
        path = Path(root) / "prompts" / path

    def put_in_place(match: re.Match[str]) -> str:
        name = context_assembler.SHARED_TEXTS.get(match.group(1))
        if name is None:
            return match.group(0)
        return (path.parent / name).read_text(encoding="utf-8")

    return context_assembler.PLACEHOLDER.sub(
        put_in_place, path.read_text(encoding="utf-8"))


def built_stage_prompt(stage_name: str) -> str:
    """The template `materialize_workflow` writes for a stage it was given.

    Every field the fixture declares, labelled on its own line with the
    placeholder on the line below it, so a module asserting that some artifact
    reached a stage can find the span by the label it derived from
    `BUILT_PROMPT_FIELDS` -- and so a multi-line value renders as a block the
    way it does in the shipped templates rather than trailing off a label.

    The verifying stage's template omits the retry-guidance field, mirroring
    the division the harness itself draws: guidance is *written by* the stage
    that judges an attempt and *read by* the stage the retry is routed to, so
    rendering it back into the judge's own prompt would make the two renderings
    of one attempt indistinguishable. A fixture-level fact, stated here once,
    rather than a template a module has to compose for itself.
    """
    omitted = {"retry_guidance"} if stage_name == VERIFYING_STAGE else set()
    lines = [f"# {stage_name}", "", "{{harness_layer}}", ""]
    for field in BUILT_PROMPT_FIELDS:
        if field in omitted:
            continue
        lines += [f"{field}:", f"{{{{{field}}}}}", ""]
    return "\n".join(lines)


def materialize_workflow(workflow: dict, root: Path, *,
                         prompts: dict[str, str] | None = None,
                         rules: dict | None = None,
                         copy: Sequence[str] = (),
                         shipped_root: Path = HARNESS_ROOT) -> Path:
    """Write a built workflow into a harness root the caller owns.

    The point of the builder is a definition a test can *run*, not one it can
    only inspect: a converted module has to exercise the same code path the
    module reading the shipped definition exercised, which means a real
    coordinator loading a real file. So the definition is written where a run
    finds it, and a prompt template is written for every stage it declares --
    the shipped templates are named for the shipped stages and a built
    workflow's stages are not.

    `rules` and `schemas` are the harness's, not the workflow's, and a test
    converting away from the shipped *workflow* is not thereby building its own
    rule set: they are linked at the shipped ones unless the caller supplies
    otherwise, exactly as the probe-harness idiom this generalises did.

    Returns the root, so a fixture can be one line.
    """
    root = Path(root)
    (root / "workflows").mkdir(parents=True, exist_ok=True)
    (root / "workflows" / f"{workflow['name']}.json").write_text(
        json.dumps(workflow, indent=2) + "\n", encoding="utf-8")

    prompt_dir = root / "prompts"
    prompt_dir.mkdir(exist_ok=True)
    (prompt_dir / "harness-layer.md").write_text(BUILT_HARNESS_LAYER,
                                                 encoding="utf-8")
    supplied = prompts or {}
    for stage in workflow["stages"]:
        text = supplied.get(stage["name"], built_stage_prompt(stage["name"]))
        (prompt_dir / stage["prompt"]).write_text(text, encoding="utf-8")
        # A run refuses a stage whose template names a shared text that is not
        # there, so the root carries each one a template names: the shipped
        # one, unless the caller wrote its own.
        for name in shared_texts_named(text):
            if not (prompt_dir / name).exists():
                shutil.copyfile(shipped_root / "prompts" / name,
                                prompt_dir / name)

    if rules is None:
        if not (root / "rules").exists():
            (root / "rules").symlink_to(shipped_root / "rules")
    else:
        (root / "rules").mkdir(exist_ok=True)
        (root / "rules" / "execution-rules.json").write_text(
            json.dumps(rules, indent=2) + "\n", encoding="utf-8")
    if not (root / "schemas").exists():
        (root / "schemas").symlink_to(shipped_root / "schemas")
    # Copied rather than linked, and only when asked for: an entry point under
    # `scripts/` resolves its own harness root as `Path(__file__).resolve()`,
    # and `resolve()` follows a symlink straight back to this repository --
    # which would load the shipped workflow and undo the whole point of
    # building one. A caller driving a run through an entry point asks for the
    # directories it needs; every other caller pays nothing. Copied by the
    # coordinator's copy, so a file from a checkout days old does not reach
    # the temporary folder carrying an access time that looks unused there.
    for name in copy:
        destination = root / name
        if not destination.exists():
            shutil.copytree(shipped_root / name, destination,
                            ignore=shutil.ignore_patterns("__pycache__"),
                            copy_function=story_coordinator.copy_with_current_access_time)
    return root


# --------------------------------------------------------------------------
# Reading the kinds a brief may be filed under out of prose
#
# Several modules ask whether a text uses one of those kinds *as a kind* — a
# prompt that states its questions by them, a shipped text carrying a copy of
# the list — and they ask it with one reader, here, rather than each with its
# own. Every reader is handed the names it looks for rather than resolving
# them, so a module asks about the kinds the shipped vocabulary declares, or
# about kinds a fixture invented, through the same code.
#
# Most of the names the vocabulary holds are ordinary English words, so the
# reader is not a search for the word: "does the change add complexity the
# problem does not have?" uses the word for the thing itself, and "is this a
# complexity problem?" uses it as a label. Moved here from
# `tests/test_planner_receives_the_standards.py`, where it was first written,
# together with the reader of the Inspector's bulleted list from
# `tests/test_a_brief_is_not_only_a_defect.py`.
# --------------------------------------------------------------------------


def whole_word(name: str) -> str:
    """`name` bounded, so a longer word carrying it is not a use of it."""
    return rf"(?<![\w-]){re.escape(name)}(?![\w-])"


#: A name coined by joining words is not something an ordinary sentence
#: writes, so its presence is the filing vocabulary being adopted whatever
#: the surrounding words do. Which names are of that kind is read off their
#: own form here rather than listed, so a name added to the vocabulary later
#: is read the same way as the ones there today.
WORD_JOIN = re.compile(r"[-_ ]")

#: The nouns a classification is stated with. A name qualifying one of them
#: — "a complexity problem" — is the name applied as a label rather than the
#: word used for the thing itself, which is what "does the change add
#: complexity the problem does not have?" does with the same word.
CLASSIFYING_NOUNS = (
    r"problems?", r"questions?", r"categor(?:y|ies)", r"class(?:es)?",
    r"kinds?", r"shapes?", r"findings?", r"issues?", r"concerns?",
    r"defects?", r"labels?", r"tags?",
)

#: The phrases that apply a classification to something, which put the name
#: after them rather than before a noun.
CLASSIFYING_PHRASES = (
    r"classified as", r"categori[sz]ed as", r"filed under", r"files? under",
    r"falls? under", r"counts? as", r"recorded as", r"reported as", r"tagged",
)


def coined_name(name: str) -> bool:
    """Whether a kind's name is a label built by joining words rather than
    a single word English also has an ordinary use for."""
    return len(WORD_JOIN.split(name)) > 1


def label_uses(name: str) -> tuple[str, ...]:
    """The constructions that state something by `name` rather than using
    the word for the thing it ordinarily means: the name qualifying a noun
    that states a classification, a phrase that applies one putting the name
    after it, and the name standing as the label of its own item, which is
    how a list keyed by kinds is written."""
    bounded = whole_word(name)
    return (
        rf"{bounded}\s+(?:{'|'.join(CLASSIFYING_NOUNS)})(?![\w-])",
        rf"(?:{'|'.join(CLASSIFYING_PHRASES)})\s+{bounded}",
        rf"^\s*(?:[-*]\s*)?{bounded}\s*[:—-]",
    )


def kinds_used_by(text: str, names: Sequence[str]) -> list[str]:
    """Which of `names` the text uses as a kind, in the order `names` gives.

    A coined name carries the vocabulary wherever it appears, so any
    whole-word use of one is reported; a single word is reported only where
    it is used as a label. That second reading errs towards silence
    deliberately: the failure it exists to catch is a text stating things by
    kind, and that is a labelling use.
    """
    used = []
    for name in names:
        patterns = (whole_word(name),) if coined_name(name) else label_uses(name)
        if any(re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
               for pattern in patterns):
            used.append(name)
    return used


#: A bullet naming a kind, as the Inspector's rendered prompt writes one: the
#: name in lower case at the start of the line, then an em dash, then what it
#: means.
CATEGORY_BULLET = re.compile(r"^- ([a-z][a-z-]*) — ", re.MULTILINE)


def categories_the_prompt_lists(text: str) -> list[str]:
    """The kinds a text lists as bullets of that form, in its order."""
    return CATEGORY_BULLET.findall(text)


# --------------------------------------------------------------------------
# The sections of a configured document, read as the section-status partial
# defines them.
#
# `prompts/section-status-layer.md` says what a section is — a heading and
# everything beneath it up to the next heading of the same or a higher level —
# that a section states its status on the first line beneath its heading that
# is not blank, and that a mark covers the subsections beneath it carrying no
# mark of their own. More than one module reads a configured document that
# way: `tests/test_a_planned_section_is_kept_as_intent.py`, for the marks the
# documents carry, and `tests/test_validation_module_naming.py`, which leaves
# the sections marked planned out of the paths it holds to the tree. So the
# reading is written once, here. The marks themselves are not: they are the
# partial's to state, and every caller hands in the marks it read from it.
# --------------------------------------------------------------------------


#: A markdown heading, its level the number of hashes opening it.
MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s")


@dataclass(frozen=True)
class DocumentSection:
    """One heading of a document, with the lines it holds before the next
    heading of any level.

    `status` is the first line beneath the heading that is not blank,
    stripped — the line a section states its status on — or empty where
    another heading follows first. `lines` runs from the heading line up to
    the next heading, so a subsection's lines are its own section's and not
    its parent's; which sections a mark covers is `governing_marks`'s answer.
    """
    heading: str
    level: int
    status: str
    lines: tuple[str, ...]


def _document_lines(text: str) -> list[str]:
    """A document's lines as the shared fence reading counts them: split at
    each line feed, a carriage return before one dropped, and no empty line
    after a final line feed."""
    lines = [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]
    if lines[-1] == "":
        lines.pop()
    return lines


def _document_parts(text: str) -> tuple[list[str], list[DocumentSection]]:
    """The lines before a document's first heading, and its sections.

    Which lines lie inside a fenced code block is the harness's own answer,
    `markdown_fences.fenced_lines`, so the suite holds no second rule for a
    fence. A line inside one that opens with a hash is code — a shell
    comment, a YAML comment — and not a heading.
    """
    preamble: list[str] = []
    found: list[tuple[str, int, list[str]]] = []
    for line, fenced in zip(_document_lines(text), markdown_fences.fenced_lines(text)):
        heading = None if fenced else MARKDOWN_HEADING.match(line)
        if heading:
            found.append((line.strip(), len(heading.group(1)), [line]))
        elif found:
            found[-1][2].append(line)
        else:
            preamble.append(line)
    sections = [
        DocumentSection(
            heading=heading, level=level,
            status=next((line.strip() for line in lines[1:] if line.strip()),
                        ""),
            lines=tuple(lines))
        for heading, level, lines in found]
    return preamble, sections


def document_sections(text: str) -> list[DocumentSection]:
    """Every heading of a document outside a fenced block, in order."""
    return _document_parts(text)[1]


def governing_marks(sections: Sequence[DocumentSection],
                    marks: Sequence[str]) -> list[str | None]:
    """The mark governing each section, in the order the sections come.

    A section whose status line opens with one of `marks` is governed by that
    mark. One opening with none of them is governed by whatever governs the
    nearest section above it at a higher level, since a mark covers the
    subsections beneath it carrying no mark of their own, and by None where
    nothing above it carries one. A line that seems meant as a mark but is
    none of `marks` is not one, so the section reads as carrying none.
    """
    assert marks, "no mark was handed in, so every section would read as unmarked"
    governing: list[str | None] = []
    enclosing: list[tuple[int, str | None]] = []
    for section in sections:
        while enclosing and enclosing[-1][0] >= section.level:
            enclosing.pop()
        own = next((mark for mark in marks
                    if section.status.startswith(mark)), None)
        mark = own if own is not None else (
            enclosing[-1][1] if enclosing else None)
        enclosing.append((section.level, mark))
        governing.append(mark)
    return governing


def text_outside_sections_marked(text: str, mark: str,
                                 marks: Sequence[str]) -> str:
    """A document's text with every section `mark` governs taken out, its
    heading with it.

    `marks` are every mark a section may carry, so a subsection carrying
    another of them is kept although the section above it is taken out. What
    comes before the first heading is kept.
    """
    assert mark in marks, (mark, marks)
    preamble, sections = _document_parts(text)
    kept = list(preamble)
    for section, governing in zip(sections, governing_marks(sections, marks)):
        if governing != mark:
            kept.extend(section.lines)
    return "\n".join(kept)


# ---------------------------------------------------------------------------
# The fake ssh: an `ssh` the suite writes, standing in for the OpenSSH client
#
# One home for it, beside the fake `gh` and the fake `glab`, and started the
# same way: both tracker adapters ask ssh which server a push address's host
# stands for, and `launching.ssh_command` starts whatever
# `launching.SSH_COMMAND_VARIABLE` names in its place on every system, so the
# fake is named there, through the interpreter running the suite. The
# environments `fake_tracker` and `fake_glab` hand back name it, so no adapter
# test asks the machine's own ssh, whose answer depends on the settings of
# whoever runs the suite.
#
# It answers a host as itself — what ssh answers for a host no setting names —
# unless a test tells it the server that host connects to, and it records every
# start, so a test reads which hosts it was asked about, and whether it was
# started at all, from the fake's own record.
# ---------------------------------------------------------------------------

#: Where the fake keeps every start it was made: one JSON file.
SSH_LEDGER_VARIABLE = "L5_FAKE_SSH_LEDGER"

#: How a test tells the fake which server a host connects to: entries of a
#: host, `SSH_SERVER_SEPARATOR` and the server, joined by `SSH_ENTRY_SEPARATOR`.
#: A host named in none answers as itself.
SSH_SERVERS_VARIABLE = "L5_FAKE_SSH_SERVERS"
SSH_SERVER_SEPARATOR = "="
SSH_ENTRY_SEPARATOR = ","

#: Set, the fake writes its value on stderr and exits `SSH_ERROR_EXIT`: an ssh
#: that could not read its settings.
SSH_FAIL_VARIABLE = "L5_FAKE_SSH_FAILS_SAYING"

#: Set, the fake prints every setting but the server and exits zero.
SSH_NO_SERVER_VARIABLE = "L5_FAKE_SSH_NAMES_NO_SERVER"

#: A number of seconds the fake sleeps after recording its start and before
#: answering: an ssh that has stopped answering, for a job's bound to be
#: reached on.
SSH_SLEEP_VARIABLE = "L5_FAKE_SSH_SLEEPS"

#: The option `ssh -G` prints the server it would connect to under, and the
#: status ssh exits with when an error occurred: facts about OpenSSH the fake
#: holds, from its manual page. The option is OpenSSH's own, so it is stated
#: here apart from the harness's spelling of it (`tracker_jobs.SSH_SERVER_OPTION`),
#: and a harness reading another option is caught rather than agreed with.
SSH_PRINTS_THE_SERVER_AS = "hostname"
SSH_ERROR_EXIT = 255

#: What the fake prints as the user a host is reached as.
SSH_FAKE_USER = "xyzzy-fake-ssh-user"

FAKE_SSH = '''
"""A fake `ssh`, standing in for the OpenSSH client. It connects to nothing.

It answers a start carrying `-G` before its last word, HOST -- print the
settings ssh would use to reach HOST, and exit -- and refuses any start
without `-G`, which is every way of asking ssh to connect. Every start is
recorded before it is answered, under `asked`, with its whole argv and the
host it asked about (null where it asked without `-G`).

It prints the settings one per line, as `ssh -G` does: the host as asked, the
user, the server it would connect to under SERVER_OPTION, the port and two
more. The server is the host itself unless SERVERS names another for it. Told
to FAIL, it writes that on stderr and exits ERROR_EXIT; told NO_SERVER, it
prints every setting but the server; told to SLEEP, it waits that many seconds
after recording its start.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
argv = sys.argv[1:]
ledger = os.environ["@LEDGER@"]
with open(ledger, encoding="utf-8") as handle:
    state = json.load(handle)
host = argv[-1] if len(argv) >= 2 and "-G" in argv[:-1] else None
state["asked"].append({"argv": argv, "host": host})
with open(ledger, "w", encoding="utf-8") as handle:
    json.dump(state, handle)
if host is None:
    sys.stderr.write("ssh: the fake answers ssh -G HOST alone, not %s\\n" % " ".join(argv))
    sys.exit(@ERROR_EXIT@)
seconds = os.environ.get("@SLEEP@")
if seconds:
    import time
    time.sleep(float(seconds))
failing = os.environ.get("@FAIL@")
if failing:
    sys.stderr.write("ssh: " + failing + "\\n")
    sys.exit(@ERROR_EXIT@)
servers = {}
for entry in (os.environ.get("@SERVERS@") or "").split("@ENTRY@"):
    named, _, server = entry.partition("@PAIR@")
    if named and server:
        servers[named] = server
print("host " + host)
print("user @USER@")
if not os.environ.get("@NO_SERVER@"):
    print("@SERVER_OPTION@ " + servers.get(host, host))
print("port 22")
print("hostbasedauthentication no")
print("addressfamily any")
'''

#: Each placeholder in `FAKE_SSH` and the value written in its place.
_FAKE_SSH_NAMES = {
    "@LEDGER@": SSH_LEDGER_VARIABLE,
    "@SERVERS@": SSH_SERVERS_VARIABLE,
    "@ENTRY@": SSH_ENTRY_SEPARATOR,
    "@PAIR@": SSH_SERVER_SEPARATOR,
    "@FAIL@": SSH_FAIL_VARIABLE,
    "@NO_SERVER@": SSH_NO_SERVER_VARIABLE,
    "@SLEEP@": SSH_SLEEP_VARIABLE,
    "@SERVER_OPTION@": SSH_PRINTS_THE_SERVER_AS,
    "@ERROR_EXIT@": str(SSH_ERROR_EXIT),
    "@USER@": SSH_FAKE_USER,
}


def fake_ssh_text() -> str:
    """The fake `ssh`'s program, every placeholder written in."""
    text = FAKE_SSH
    for placeholder, value in _FAKE_SSH_NAMES.items():
        text = text.replace(placeholder, value)
    left = re.findall(r"@[A-Z_]+@", text)
    assert not left, f"placeholders the fake ssh was not given a value for: {left}"
    return text


def fake_ssh(tmp_path: Path, *, environ: dict | None = None) -> tuple[dict, Path]:
    """The fake `ssh` written under `tmp_path`, an environment naming it, and its ledger.

    The environment is `environ` (this process's where None) with the fake
    named in `launching.SSH_COMMAND_VARIABLE` and the ledger in
    `SSH_LEDGER_VARIABLE`. A ledger already under `tmp_path` is kept, so a
    test that writes the fake `gh` and the fake `glab` into one directory
    reads one record of every ssh start either adapter made.
    """
    directory = tmp_path / "fake-ssh"
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / "ssh.py"
    program.write_text(fake_ssh_text(), encoding="utf-8")
    ledger = tmp_path / "ssh-ledger.json"
    if not ledger.is_file():
        ledger.write_text(json.dumps({"asked": []}), encoding="utf-8")
    environment = dict(os.environ if environ is None else environ)
    environment.update(fake_ssh_overrides(program, ledger))
    return environment, ledger


def fake_ssh_overrides(program: Path, ledger: Path) -> dict:
    """What `fake_ssh` puts into the environment it hands back."""
    return {launching.SSH_COMMAND_VARIABLE: interpreter_command(program),
            SSH_LEDGER_VARIABLE: str(ledger)}


#: The names a process driving the fake `ssh` needs in its environment.
FAKE_SSH_ENVIRONMENT = tuple(fake_ssh_overrides(Path("ssh.py"), Path("ledger")))


def ssh_connects(servers: dict[str, str]) -> dict:
    """What an environment carries for the fake `ssh` to answer each host in
    `servers` with the server it names, as an SSH setting naming a `HostName`
    for that host would."""
    return {SSH_SERVERS_VARIABLE: SSH_ENTRY_SEPARATOR.join(
        f"{host}{SSH_SERVER_SEPARATOR}{server}" for host, server in servers.items())}


def ssh_fails(saying: str) -> dict:
    """What an environment carries for the fake `ssh` to fail, saying `saying`."""
    return {SSH_FAIL_VARIABLE: saying}


def ssh_names_no_server() -> dict:
    """What an environment carries for the fake `ssh` to print no server."""
    return {SSH_NO_SERVER_VARIABLE: "1"}


def ssh_sleeps(seconds: float) -> dict:
    """What an environment carries for the fake `ssh` to sleep `seconds`
    before answering."""
    return {SSH_SLEEP_VARIABLE: str(seconds)}


def ssh_starts(environment: dict) -> list[dict]:
    """Every start of the fake `ssh` the environment names, in order: each its
    argv and the host it asked about, None where it asked in another shape.

    The environment must name the fake and its ledger must be there, so a
    test whose environment does not reach the fake fails here rather than
    reading no starts.
    """
    assert SSH_LEDGER_VARIABLE in environment, (
        f"the environment names no fake ssh ledger under {SSH_LEDGER_VARIABLE}")
    ledger = Path(environment[SSH_LEDGER_VARIABLE])
    assert ledger.is_file(), f"the fake ssh's ledger is not at {ledger}"
    return json.loads(ledger.read_text(encoding="utf-8"))["asked"]


def ssh_hosts_asked(environment: dict) -> list[str | None]:
    """The host each start of the fake `ssh` asked about, in order."""
    return [one["host"] for one in ssh_starts(environment)]


#: Each way ssh can give no answer for a host: it cannot be started, it exits
#: non-zero, or it prints no server. `ssh_giving_no_answer` makes each.
SSH_NO_ANSWER = ("cannot-be-started", "exits-non-zero", "names-no-server")

#: What the fake ssh says when it is told to fail, and a program name no
#: machine has, standing for an ssh that is not installed.
SSH_REFUSAL = "xyzzy: the fake ssh could not read its settings"
MISSING_SSH = "no-ssh-was-ever-installed-here"


def ssh_giving_no_answer(how: str, directory: Path) -> tuple[dict, str | None]:
    """What an environment carries for ssh to give no answer the way `how`,
    one of `SSH_NO_ANSWER`, names, and the words of ssh's own a failure that
    follows carries, where there are any: the fake's refusal, or the name of
    the program that is not there. An ssh that cannot be started is named
    under `directory`, where nothing is."""
    if how == "cannot-be-started":
        missing = directory / MISSING_SSH
        return {launching.SSH_COMMAND_VARIABLE: command_words.join([str(missing)])}, MISSING_SSH
    if how == "exits-non-zero":
        return ssh_fails(SSH_REFUSAL), SSH_REFUSAL
    assert how == "names-no-server", how
    return ssh_names_no_server(), None


# ---------------------------------------------------------------------------
# Push addresses: the forms git writes a remote's address in
#
# One home for them. Both tracker adapters read a push address through one
# shared reading, the module whose subject is that reading drives it in this
# process, and each adapter's own module drives the same forms through its
# pass and lookup jobs; written here once, the three read the same syntaxes.
# Each form is keyed by a name saying how it is written, which a test hands
# pytest as the case's id. What each should read as is the test's to say.
# ---------------------------------------------------------------------------

#: An IPv6 address from the range set aside for documentation, which git's
#: addresses write in brackets.
BRACKETED_HOST = "2001:db8::1"

#: A port other than SSH's own, for a form that writes one.
A_PORT = "2222"


def push_addresses_reaching(host: str, path: str) -> dict[str, str]:
    """Each form of a push address with which git reaches `host` over SSH and
    asks it for the repository `path`: the scp-like form, with and without a
    slash after the colon and ending in a slash; and the `ssh://` form, as it
    is, with an empty port, with a port, and ending in a slash."""
    return {
        PLAIN_PUSH_FORM: f"git@{host}:{path}.git",
        "scp-like-with-a-slash-after-the-colon": f"git@{host}:/{path}.git",
        "scp-like-ending-in-a-slash": f"git@{host}:{path}.git/",
        "ssh-url": f"ssh://git@{host}/{path}.git",
        "ssh-url-with-an-empty-port": f"ssh://git@{host}:/{path}.git",
        "ssh-url-with-a-port": f"ssh://git@{host}:{A_PORT}/{path}.git",
        "ssh-url-ending-in-a-slash": f"ssh://git@{host}/{path}.git/",
    }


#: The plain form among those `push_addresses_reaching` answers, the scp-like
#: one, which both adapter modules hold the forms below to.
PLAIN_PUSH_FORM = "scp-like"

#: The forms `push_addresses_reaching` answers whose path git reads as the
#: plain form's though it is written otherwise: a slash after the colon, a
#: slash at the end, or an empty port. Both adapter modules drive each through
#: their pass and lookup jobs, held to the plain form.
PUSH_FORMS_READ_AS_THE_PLAIN_ONE = (
    "scp-like-with-a-slash-after-the-colon",
    "scp-like-ending-in-a-slash",
    "ssh-url-with-an-empty-port",
    "ssh-url-ending-in-a-slash",
)

#: The port a provider's server for SSH over port 443 takes, where an address
#: writes it.
SSH_OVER_HTTPS_PORT = "443"


def push_addresses_over_port_443(server: str, path: str) -> list[str]:
    """The push addresses naming `server`, a provider's server for SSH over
    port 443, for the repository `path`: the scp-like form first, then the
    `ssh://` form writing the port, as GitLab documents it. Both adapter
    modules drive them, with ssh giving no answer for the server."""
    return [f"git@{server}:{path}.git",
            f"ssh://git@{server}:{SSH_OVER_HTTPS_PORT}/{path}.git"]


def push_addresses_in_brackets(host: str, path: str) -> dict[str, str]:
    """Each form of a push address writing `host` in brackets, asking for the
    repository `path`: the scp-like form, and the `ssh://` form without and
    with a port."""
    return {
        "scp-like": f"git@[{host}]:{path}.git",
        "ssh-url": f"ssh://git@[{host}]/{path}.git",
        "ssh-url-with-a-port": f"ssh://git@[{host}]:{A_PORT}/{path}.git",
    }


def push_addresses_naming_no_server(path: str) -> dict[str, str]:
    """Each form of a push address with which git would reach no server, each
    ending in `path` as an address reaching a server would: a `file://`
    address naming a host, written in small letters and in capitals; a drive
    path, a slash after its colon and a backslash; and an address handing the
    push to a helper program."""
    return {
        "a-file-url-naming-localhost": f"file://localhost/{path}.git",
        "a-file-url-in-capitals-naming-a-host": f"FILE://xyzzy-files.invalid/{path}.git",
        "a-drive-path-with-a-slash": f"C:/{path}.git",
        "a-drive-path-with-a-backslash": f"C:\\{path}.git",
        "a-helper-program": f"gcrypt::git@xyzzy-helper.invalid:{path}.git",
    }


def names_host_alone(line: str, host: str) -> bool:
    """Whether `line` names `host` as a host of its own, rather than only as
    the end of a longer name — `example.com` inside `ssh.example.com`."""
    return re.search(rf"(?<![\w.-]){re.escape(host)}(?![\w-])", line) is not None


# ---------------------------------------------------------------------------
# The fake tracker: a `gh` the suite writes, standing in for GitHub
#
# One home for it. The GitHub adapter reaches GitHub only by starting gh, and
# `launching.gh_command` starts whatever `launching.GH_COMMAND_VARIABLE` names
# in its place on every system, so the fake is named there — through the
# interpreter running the suite, which Windows starts as readily as macOS and
# Linux. The same environment serves a job the test runs in its own process
# (handed to the adapter as its `env`, or set into this process's environment
# with `tracker_environment`) and an entry point the test runs as a separate
# process, which inherits it.
# ---------------------------------------------------------------------------

#: Where the fake keeps what it holds and what it was asked: one JSON file.
TRACKER_LEDGER_VARIABLE = "L5_STUB_LEDGER"

#: How a test tells the fake to refuse a call: a comma-separated list of call
#: names, each refused every time, or refused a count of times and answered
#: afterwards where `REFUSAL_SEPARATOR` and a count follow it. A second
#: separator and a count after that answer the call that many times before the
#: refusing starts, so a job is refused partway: `refused_after` writes one.
#: The counts spent are held in the ledger, because every call is a fresh
#: process.
TRACKER_FAIL_VARIABLE = "L5_STUB_FAILS_AT"
TRACKER_REFUSAL_SEPARATOR = ":"


def refused_after(answered: int, call: str, *, times: int | None = None) -> str:
    """What tells the fake `gh`, in `TRACKER_FAIL_VARIABLE`, or the fake
    `glab`, in `GLAB_FAIL_VARIABLE`, to answer `call` `answered` times and
    refuse it after that: every time, or `times` times and then answer again."""
    return TRACKER_REFUSAL_SEPARATOR.join(
        [call, "" if times is None else str(times), str(answered)])


#: Set, it makes the fake `gh` read `OR` between a search's terms as though it
#: asked for all of them, as an older GitHub Enterprise server may.
TRACKER_OR_AS_ALL_VARIABLE = "L5_STUB_READS_OR_AS_ALL"

#: The one qualifier of an issue search the fake `gh` reads, GitHub's own: it
#: leaves out the issues closed as completed. A fact about GitHub the fake
#: holds, stated here apart from the adapter's spelling of it
#: (`github_tracker.NOT_COMPLETED`), so an adapter that spells it another way
#: is caught rather than agreed with.
TRACKER_NOT_COMPLETED = "-reason:completed"

#: Call names a test names in `TRACKER_EMPTY_VARIABLE` are answered with
#: nothing and a zero exit: a tracker that was reached and had nothing to say.
TRACKER_EMPTY_VARIABLE = "L5_STUB_ANSWERS_NOTHING_AT"

#: Set, it makes the read of an item's board field values answer with no such
#: node while the item is in fact on the board.
TRACKER_OMIT_VARIABLE = "L5_STUB_ITEM_READ_REPORTS_NOTHING"

#: Who a status the fake is asked to post is created by; where it is unset the
#: creator is `TRACKER_STUB_ACCOUNT`, an account no repository a test names is
#: owned by.
TRACKER_POSTS_AS_VARIABLE = "L5_STUB_POSTS_AS"
TRACKER_STUB_ACCOUNT = "the-stubs-own-account"

#: The most nodes one page of a GraphQL connection carries — an item's field
#: values, an issue's blockers and a board's fields and items alike. Unset, a
#: page holds as many as the query asks for; set small, an answer arrives over
#: several pages, which is what makes "read whole, by paging" something the
#: fake can show.
TRACKER_PAGE_SIZE_VARIABLE = "L5_STUB_PAGE_SIZE"

#: How a test makes the fake take its time: a comma-separated list of a call
#: name, `TRACKER_REFUSAL_SEPARATOR` and a number of seconds the fake sleeps
#: before answering that call — a tracker that has stopped answering, for a
#: job's bound to be reached on.
TRACKER_SLEEP_VARIABLE = "L5_STUB_SLEEPS_AT"

#: The names the ledger records each call under, and a test names to fail one.
#: A project subcommand answers to its own name (`item-add`, `item-edit`,
#: `view`); every other call carries one of these.
LABEL_CREATE_CALL = "label-create"
#: The read of the labels the repository holds.
LABEL_LIST_CALL = "label-list"
LABEL_ADD_CALL = "issue-edit"
ISSUE_CREATE_CALL = "issue-create"
ISSUE_VIEW_CALL = "issue-view"
ISSUE_LIST_CALL = "issue-list"
#: Fails only a search carrying more than one quoted term: the batched form.
BATCHED_SEARCH_CALL = "batched-search"
#: The read of one item's own board field values.
GRAPHQL_CALL = "api-graphql"
#: The key an item among a project's items carries, set true, where the item
#: is archived, as GitHub names the item's own flag. The fake's read of the
#: items a board holds answers it only where that read asks for archived
#: items. A board field's key is its name lower-cased (`board_key`), so this
#: key, which is not, cannot be taken for one.
BOARD_ITEM_ARCHIVED_KEY = "isArchived"
STATUS_READ_CALL = "status-read"
STATUS_CREATE_CALL = "status-create"
#: The read of what an issue is blocked by, and the write adding a blocker.
DEPENDENCY_READ_CALL = "dependency-read"
DEPENDENCY_ADD_CALL = "dependency-add"
#: The read of the address of the repository a bare number resolves against.
REPOSITORY_READ_CALL = "browse"
#: Closing one issue of the repository the fake stands for.
ISSUE_CLOSE_CALL = "issue-close"
#: The read of a board's automations, by the board's node id.
WORKFLOWS_READ_CALL = "workflows-read"
#: The read of the repository's Actions variables.
VARIABLE_LIST_CALL = "variable-list"
#: The read of the organization's Actions variables shared with the repository.
ORGANIZATION_VARIABLES_CALL = "organization-variables"
#: The read of a repository through `gh repo view`: its default branch, asked
#: with no repository named, or a repository's current address, named by an
#: address of it. One call, told apart by what is asked.
REPOSITORY_VIEW_CALL = REPOSITORY_ADDRESS_READ_CALL = "repo-view"
#: The read of the fields a board holds, by the board's node id, each with its
#: type and, for a single-select one, its options.
BOARD_FIELDS_CALL = "board-fields"
#: The read of the items the board's own filter answers for an issue's number,
#: and the read of every item the board holds, both by the board's node id and
#: each item naming the issue it holds: the reads an issue's item is found by.
BOARD_FILTER_CALL = "board-filter"
BOARD_ITEMS_CALL = "board-items"

#: Set true on a board item the fake holds, it keeps the item out of what the
#: board's filter answers, while the read of every item still names it: an
#: item added moments ago, which the filter does not answer yet.
TRACKER_UNSEEN_BY_THE_FILTER = "unseen_by_the_filter"

#: The address of the repository the fake stands for, which each issue's
#: address begins with.
TRACKER_REPOSITORY = "https://tracker.invalid"

#: What the fake says refusing an address that names no issue, as gh 2.95.0
#: says it: the address quoted whole, any user information it carries
#: included, where `%s` stands.
TRACKER_INVALID_ISSUE_FORMAT = 'invalid issue format: "%s"'

FAKE_GH = '''
"""A fake `gh`, standing in for GitHub and its project board. It reaches no
network.

It answers exactly the invocations the GitHub adapter makes and refuses
anything else, which is what keeps it a fake tracker rather than a second
implementation:

  issue create        files an issue whose body is --body, or the file
                      --body-file names, or stdin where that is "-"; prints
                      its URL. A --label the repository does not hold is
                      refused before anything is filed, as gh does.
  issue list --search matches quoted terms against each issue's body, joined
                      as GitHub's search joins them: terms beside each other
                      are all required, OR asks for either side of it and
                      binds more loosely than that, and parentheses group. So
                      `"a" OR "b" -reason:completed` leaves the completed
                      issues out of what carries b alone, and
                      `("a" OR "b") -reason:completed` out of both. That is
                      the one qualifier it reads; any other word outside
                      quotes is refused. Told to read OR as all, it answers
                      only the issues carrying every side of one. Matches are
                      answered in the order the fake holds them.
                      --limit is honoured, so a filled page is something the
                      fake can produce. --json answers a JSON list of the
                      fields asked for; --jq is refused, since the adapter
                      reads a search's issues whole.
  issue view          one issue by URL or number: with --jq, the one field
                      asked for, bare; without, a JSON object of the fields
                      asked for (id, number, url, body, title, state,
                      labels), its labels each an object carrying its name,
                      as gh answers them.
                      An issue of another repository is reached by its
                      address alone, and a number reaches only the
                      repository the fake stands for. An address is read as
                      gh reads one: the repository's address, case ignored,
                      then /issues/ and the number, whatever follows the
                      number ignored; the url answered is the issue's own.
                      An address under the repository's former address
                      reaches its issue, as GitHub redirects a former name,
                      and is answered the issue's url under the current one.
                      An address with no number after /issues/ is refused
                      with gh's `invalid issue format`, quoting the address
                      whole, user information included, as gh quotes it.
  issue edit          --body-file replaces the body (stdin where "-");
                      --add-label adds a label the repository holds, and
                      refuses one it does not, as gh does.
  label create        gives the repository a label with the --color and
                      --description given; a create over one that exists is
                      refused unless --force is passed, and with it replaces
                      the colour and description given, as gh does.
  label list --json   the labels the repository holds, oldest first, each
                      with the fields asked for (name, color, description);
                      --search keeps those whose name or description carries
                      the text, case ignored, and --limit is honoured, at
                      gh's default of 30 where none is given.
  project view / item-add / item-edit
                      the project's id, an item added (or the one already
                      there) and one single-select value set by ids.
  issue close         closes one issue of the repository the fake stands
                      for, by number or URL, whatever its state.
  api graphql         an item's field values by its node id, archived or not
                      (a value held in a field whose type is SINGLE_SELECT
                      with the field's name, and one in a field of any other
                      type as an empty node, as GitHub answers a value the
                      query asks nothing of),
                      an issue's blockers by its node id, the fields a board
                      holds (`fields`, each its id, its name, its type as
                      `dataType` and, where that is SINGLE_SELECT, its
                      options) and the items it holds (`items`, each an
                      item's id and, as `content`, the node id of the issue
                      it stands for) by the board's node id, addBlockedBy,
                      and a board's automations (its `workflows`, each a name
                      and whether it is enabled) by the board's node id; any
                      other query is refused. Each list but the automations
                      is paged as GitHub pages one: the `first` so many from
                      the list's start or after the `after` cursor, or the
                      `last` so many from its end or before the `before`
                      cursor, in the list's own order either way, saying of
                      the page only what the query's pageInfo asks. Where the
                      query hands `items` a `query`, only what the board's
                      filter answers for it is answered: for # and an issue's
                      number, the item standing for that issue and every item
                      holding that number as a field's value, as GitHub
                      answered on 2026-12-10, less any item marked unseen by
                      the filter; the fake takes no other filter. The items a
                      board holds are those in the states the query's
                      `archivedStates` names, ARCHIVED and NOT_ARCHIVED, and
                      NOT_ARCHIVED alone where it names none, as GitHub's
                      schema defaults it: an archived item is answered only
                      where ARCHIVED is named. A query or mutation declaring a
                      variable it requires ($name: Type!, with no default)
                      that the call does not pass is refused in GitHub's
                      words, as GitHub refuses it, whatever else the call
                      passes.
  api (statuses)      a commit's statuses read newest first, and one status
                      posted, created by POSTS_AS or the stub's account.
  browse --no-browser the address of the repository the fake stands for,
                      which every issue's address begins with; where the
                      repository has a former address, that one, as gh
                      prints the address the clone's remote names, which
                      keeps a name GitHub has since replaced.
  variable list       the repository's Actions variables, by name.
  api (organization variables)
                      the organization's Actions variables shared with the
                      repository, by name, as GitHub pages them: per_page at
                      a time (10 where none is asked, 30 at most), each page
                      a document of total_count and variables. Without
                      --paginate only the first page is answered; with it,
                      every page, one document after another with nothing
                      between them, as gh writes them.
  repo view --json defaultBranchRef
                      the repository's default branch, asked with no
                      repository named.
  repo view <address> --json url
                      the current address of the repository the fake stands
                      for, named by that address or by its former address,
                      case ignored, as GitHub redirects a former name; a
                      repository named any other way is refused, as gh
                      refuses one it cannot resolve.

A repository's former address is the one GitHub named it by before it was
renamed or moved, which `former_address` in the ledger holds; it has none
where that holds none.

A label is held as GitHub holds one: its name is unique without regard to
letter case, so a label named in any case is the one the repository holds,
spelled as the repository spells it.

Every invocation is recorded before it is answered, under `attempts` (its
name) and `invocations` (its name and its whole argv), so a call asked twice
is told from one asked once, and what travelled on a command line is
readable. Every issue search it answers is recorded under `search_answers`,
with the numbers of the issues it answered in the order it answered them, so
which issues a search offered is readable too. Every read of a board's items
through its filter is recorded the same way, under `filter_answers`, with the
ids of every item the filter answers, whichever page was asked for.
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
if sys.stdin is not None:
    sys.stdin.reconfigure(encoding="utf-8")


def flag(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


argv = sys.argv[1:]
ledger = os.environ["@LEDGER@"]
with open(ledger, encoding="utf-8") as handle:
    state = json.load(handle)
issues = state["issues"]
projects = state["projects"]


def save():
    with open(ledger, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def refuse(message):
    sys.stderr.write(message + "\\n")
    sys.exit(1)


def still_spared(call, count):
    """Whether `call` is among the first `count` a refusal of it spares,
    counting the ones it has spared."""
    spent = state["spared"].get(call, 0)
    if spent >= count:
        return False
    state["spared"][call] = spent + 1
    save()
    return True


def told_to_fail(call):
    for entry in (os.environ.get("@FAIL@", "") or "").split(","):
        name, _, rest = entry.partition("@SEPARATOR@")
        if name != call:
            continue
        limit, _, spared = rest.partition("@SEPARATOR@")
        if spared and still_spared(call, int(spared)):
            return False
        if not limit:
            return True
        spent = state["refusals"].get(call, 0)
        if spent >= int(limit):
            return False
        state["refusals"][call] = spent + 1
        save()
        return True
    return False


def told_to_answer_nothing(call):
    return call in (os.environ.get("@EMPTY@", "") or "").split(",")


def variables(argv):
    return dict(pair.split("=", 1) for index, pair in enumerate(argv)
                if index and argv[index - 1] in ("-f", "-F") and "=" in pair)


STATUS_ENDPOINT = re.compile(
    r"^repos/(?P<repository>[^/]+/[^/]+)/"
    r"(?:commits/(?P<read>[^/?]+)/statuses|statuses/(?P<create>[^/?]+))"
    r"(?:[?].*)?$")


def status_call(argv):
    if argv[:1] != ["api"] or argv[1:2] == ["graphql"]:
        return None
    posting = (flag(argv, "--method", "GET") or "GET").upper() == "POST"
    for word in argv[1:]:
        found = STATUS_ENDPOINT.match(word)
        if found is None:
            continue
        if found.group("read") and not posting:
            return ("@STATUS_READ@", found.group("repository"), found.group("read"))
        if found.group("create") and posting:
            return ("@STATUS_CREATE@", found.group("repository"),
                    found.group("create"))
        return None
    return None


ORGANIZATION_VARIABLES = re.compile(
    r"^repos/[^/]+/[^/]+/actions/organization-variables(?:[?](?P<query>.*))?$")


def organization_variables_asked(argv):
    """The endpoint's match where argv reads the organization variables
    shared with the repository, else None."""
    if argv[:1] != ["api"] or argv[1:2] == ["graphql"]:
        return None
    if (flag(argv, "--method", "GET") or "GET").upper() != "GET":
        return None
    for word in argv[1:]:
        found = ORGANIZATION_VARIABLES.match(word)
        if found is not None:
            return found
    return None


def lacking_variables(asked):
    """What GitHub says of each variable the call's query or mutation
    requires and the call does not pass: one it declares non-null, as
    $name: Type!, with no default."""
    declared = asked.get("query", "").split("{")[0]
    return ["Variable $%s of type %s was provided invalid value" % (one, kind)
            for one, kind, default in re.findall(
                r"[$](\\w+)\\s*:\\s*([\\w\\[\\]!]+)\\s*(=?)", declared)
            if kind.endswith("!") and not default and one not in asked]


def graphql_call(argv):
    asked = variables(argv)
    if lacking_variables(asked):
        return "a graphql query lacking a variable it requires"
    if "blocking" in asked and "addBlockedBy" in asked.get("query", ""):
        return "@DEPENDENCY_ADD@"
    if "issue" in asked and "blockedBy" in asked.get("query", ""):
        return "@DEPENDENCY_READ@"
    if "item" in asked and "fieldValues" in asked.get("query", ""):
        return "@GRAPHQL@"
    if "project" in asked and "workflows" in asked.get("query", ""):
        return "@WORKFLOWS_READ@"
    if "project" in asked and arguments_of("fields", asked.get("query", "")) is not None:
        return "@BOARD_FIELDS@"
    if "project" in asked and arguments_of("items", asked.get("query", "")) is not None:
        return "@BOARD_ITEMS@" if filter_asked(asked) is None else "@BOARD_FILTER@"
    return "a graphql query the stub does not answer"


def arguments_of(connection, query):
    """The arguments the query hands the list named `connection`, as it writes
    them, or None where it asks for no such list."""
    found = re.search(r"(?:^|[^A-Za-z])%s[(]([^)]*)[)]" % connection, query)
    return found.group(1) if found else None


def filter_asked(asked):
    """What a read of a board's items asks the board's filter for: the value
    of the variable the query hands the list as its `query` argument, or None
    where it hands it none."""
    given = arguments_of("items", asked.get("query", "")) or ""
    named = re.search(r"(?:^|[^A-Za-z])query\\s*:\\s*[$](\\w+)", given)
    return asked.get(named.group(1), "") if named else None


def filtered(items, project, text):
    """Those of `items` the board's filter answers for `text`, # and an
    issue's number: the one standing for that issue, and each holding that
    number as a field's value."""
    found = re.match(r"^#([0-9]+)$", text)
    if found is None:
        refuse("the stub filters a board's items by # and an issue's number, not by %r" % text)
    keys = [board_key(field["name"]) for field in project["fields"]]

    def answers(item):
        issue = issue_by(item["url"])
        return ((issue is not None and str(issue["number"]) == found.group(1))
                or any(item.get(key) == found.group(1) for key in keys))

    return [item for item in items if answers(item) and not item.get("@UNSEEN@")]


def archived_states(query):
    """The item states a read of a board's items asks for: the names inside
    the query's archivedStates argument, or NOT_ARCHIVED alone where it names
    none, as GitHub's schema defaults the argument."""
    found = re.search(r"archivedStates[ ,:\\t\\n]*\\[([^\\]]*)\\]", query)
    if found is None:
        return {"NOT_ARCHIVED"}
    return set(re.findall(r"[A-Z_]+", found.group(1)))


def item_state(item):
    return "ARCHIVED" if item.get("@ARCHIVED@") else "NOT_ARCHIVED"


def call_name(argv):
    status = status_call(argv)
    if status is not None:
        return status[0]
    if argv[:2] == ["api", "graphql"]:
        return graphql_call(argv)
    if organization_variables_asked(argv) is not None:
        return "@ORGANIZATION_VARIABLES@"
    named = {
        ("issue", "create"): "@ISSUE_CREATE@",
        ("issue", "view"): "@ISSUE_VIEW@",
        ("issue", "edit"): "@LABEL_ADD@",
        ("issue", "list"): "@ISSUE_LIST@",
        ("issue", "close"): "@ISSUE_CLOSE@",
        ("label", "create"): "@LABEL_CREATE@",
        ("label", "list"): "@LABEL_LIST@",
        ("variable", "list"): "@VARIABLE_LIST@",
        ("repo", "view"): "@REPO_VIEW@",
    }
    if argv[:1] == ["project"] and len(argv) > 1:
        return argv[1]
    if argv[:1] == ["browse"]:
        return "@BROWSE@"
    return named.get(tuple(argv[:2]), "something the stub does not do")


def board_key(name):
    return name.replace(" ", "").lower()


def search_terms(text):
    """The terms a search quotes."""
    return [term for term in re.findall(r'"([^"]*)"', text) if term]


def matches_search(text):
    """What the search `text` asks of an issue, as a function of the issue.
    A search quoting no term matches no issue."""
    words = re.findall(r'"[^"]*"|[()]|[^\\s()"]+', text)
    unread = [word for word in words
              if word[0] != '"' and word not in ("(", ")", "OR", "@NOT_COMPLETED@")]
    if unread:
        refuse("the stub reads no such word in a search: %s" % " ".join(unread))
    either = all if os.environ.get("@OR_AS_ALL@") else any

    def alternatives(left, issue):
        found = [together(left, issue)]
        while left and left[0] == "OR":
            left.pop(0)
            found.append(together(left, issue))
        return either(found)

    def together(left, issue):
        found = []
        while left and left[0] not in ("OR", ")"):
            word = left.pop(0)
            if word == "(":
                found.append(alternatives(left, issue))
                left.pop(0)
            elif word == "@NOT_COMPLETED@":
                found.append(issue.get("stateReason") != "COMPLETED")
            else:
                found.append(word.strip('"') in issue["body"])
        return all(found)

    return lambda issue: bool(search_terms(text)) and alternatives(list(words), issue)


def record_issue_call(command):
    state["issue_calls"].append({"command": command, "argv": argv})
    save()


def the_body(argv):
    given = flag(argv, "--body-file")
    if given == "-":
        return sys.stdin.read()
    if given is not None:
        with open(given, encoding="utf-8") as handle:
            return handle.read()
    return flag(argv, "--body", "")


ISSUE_ADDRESS = re.compile(r"^(?P<repository>.+)/issues/(?P<number>[0-9]+)(?:[/?#].*)?$")


def addressed_at(issue):
    return ((issue.get("repository") or state["repository"]).casefold(), issue["number"])


def resolved(repository):
    """`repository`, an address of a repository, as GitHub resolves it: the
    address of the repository the fake stands for where it names that one by
    its current or its former address, case ignored, and itself otherwise."""
    named = repository.rstrip("/").casefold()
    if named in [one.casefold() for one in (state["repository"], state["former_address"])
                 if one]:
        return state["repository"]
    return repository


def malformed_address(reference):
    """Whether `reference` is written as an address that names no issue, as
    gh reads one: it carries a scheme and no number after /issues/."""
    return "://" in reference and ISSUE_ADDRESS.match(reference.strip()) is None


def issue_by(reference):
    found = [issue for issue in issues
             if reference in (issue["url"], str(issue["number"]),
                              "#%d" % issue["number"], node_of(issue))]
    found += [issue for issue in state["issues_elsewhere"] if reference == node_of(issue)]
    asked = ISSUE_ADDRESS.match(reference.strip())
    if not found and asked is not None:
        wanted = (resolved(asked.group("repository")).casefold(), int(asked.group("number")))
        found = [issue for issue in issues + state["issues_elsewhere"]
                 if addressed_at(issue) == wanted]
    return found[0] if found else None


def node_of(issue):
    return issue.get("node") or "I_%d" % issue["number"]


def held_label(name):
    """The label the repository holds under `name`, spelled as it holds it,
    or None: GitHub holds label names unique without regard to letter case."""
    found = [one for one in state["labels"] if one.casefold() == name.casefold()]
    return found[0] if found else None


def label_record(name):
    details = state["label_details"].get(name, {})
    return {"name": name, "color": details.get("color", ""),
            "description": details.get("description", "")}


def page(nodes, asked, connection):
    """One page of `nodes`, the list named `connection`, as the query asks for
    it: from its start or its end, as many as it asks for and at most
    @PAGE_SIZE@, and of the page itself only what its pageInfo asks."""
    query = asked.get("query", "")
    wanted = re.search(r"(first|last)\\s*:\\s*([0-9]+)", arguments_of(connection, query))
    if wanted is None:
        refuse("You must provide a `first` or `last` value to properly paginate the "
               "`%s` connection." % connection)
    size = min(int(wanted.group(2)),
               int(os.environ.get("@PAGE_SIZE@") or 0) or int(wanted.group(2)))
    if wanted.group(1) == "last":
        end = int(asked.get("before") or len(nodes))
        start = max(end - size, 0)
    else:
        start = int(asked.get("after") or 0)
        end = min(start + size, len(nodes))
    about = {"hasNextPage": end < len(nodes),
             "endCursor": str(end) if end < len(nodes) else None,
             "hasPreviousPage": start > 0,
             "startCursor": str(start) if start > 0 else None}
    told = re.search(r"pageInfo\\s*[{]([^}]*)[}]", query)
    return {"pageInfo": {one: about[one] for one in (told.group(1) if told else "").split()},
            "nodes": nodes[start:end]}


name = call_name(argv)
state["attempts"].append(name)
state["invocations"].append({"call": name, "argv": argv})
save()

for entry in (os.environ.get("@SLEEP@", "") or "").split(","):
    sleeping, _, seconds = entry.partition("@SEPARATOR@")
    if sleeping == name and seconds:
        import time
        time.sleep(float(seconds))

if told_to_answer_nothing(name):
    sys.exit(0)

if argv[:2] == ["issue", "create"]:
    if told_to_fail("@ISSUE_CREATE@"):
        refuse("the stub was told to fail at issue create")
    # gh reads an empty --label as no label, and refuses to create an issue
    # naming one the repository does not hold, before anything is filed.
    named = [one for one in [flag(argv, "--label", "")] if one]
    for label in named:
        if held_label(label) is None:
            refuse("could not add label: '%s' not found" % label)
    number = len(issues) + 1
    issue = {
        "number": number,
        "title": flag(argv, "--title", ""),
        "body": the_body(argv),
        "labels": [held_label(label) for label in named],
        "url": "%s/issues/%d" % (state["repository"], number),
        "state": "OPEN",
        "stateReason": None,
    }
    issues.append(issue)
    save()
    print(issue["url"])
elif argv[:2] == ["issue", "view"]:
    if told_to_fail("@ISSUE_VIEW@"):
        refuse("the stub was told to fail at issue view")
    if malformed_address(argv[2]):
        refuse('@INVALID_ISSUE_FORMAT@' % argv[2])
    found = issue_by(argv[2])
    if found is None:
        refuse("GraphQL: Could not resolve to an issue or pull request with "
               "the number of %s." % argv[2])
    shown = dict(found, id=node_of(found))
    shown["labels"] = [{"name": one} for one in found.get("labels") or []]
    asked_for = [one for one in (flag(argv, "--json", "") or "").split(",") if one]
    if "--jq" in argv:
        print(shown.get(asked_for[0]) or "" if asked_for else shown["body"])
    else:
        print(json.dumps({one: shown.get(one) for one in asked_for}))
elif argv[:2] == ["issue", "edit"]:
    record_issue_call("@LABEL_ADD@")
    if told_to_fail("@LABEL_ADD@"):
        refuse("the stub was told to fail at issue edit")
    found = issue_by(argv[2])
    if found is None:
        refuse("no issue is filed under %s" % argv[2])
    if "--body-file" in argv:
        found["body"] = the_body(argv)
        save()
        print(found["url"])
        sys.exit(0)
    added = flag(argv, "--add-label")
    if added is None:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    if held_label(added) is None:
        refuse("could not add label: '%s' not found" % added)
    if held_label(added) not in found["labels"]:
        found["labels"].append(held_label(added))
    save()
    print(found["url"])
elif argv[:2] == ["label", "create"]:
    record_issue_call("@LABEL_CREATE@")
    if told_to_fail("@LABEL_CREATE@"):
        refuse("the stub was told to fail at label create")
    label = argv[2]
    held = held_label(label)
    if held is not None and "--force" not in argv:
        refuse("label with name \\"%s\\" already exists; use `--force` to "
               "update its color and description" % label)
    given = {"color": flag(argv, "--color"),
             "description": flag(argv, "--description")}
    if held is None:
        state["labels"].append(label)
        state["label_details"][label] = {one: value or ""
                                         for one, value in given.items()}
    else:
        # gh's forced create updates the label it collides with, setting each
        # of the colour and description it was given.
        details = state["label_details"].setdefault(held, {})
        details.update({one: value for one, value in given.items() if value})
    save()
elif argv[:2] == ["label", "list"]:
    record_issue_call("@LABEL_LIST@")
    if told_to_fail("@LABEL_LIST@"):
        refuse("the stub was told to fail at label list")
    fields = [one for one in (flag(argv, "--json", "") or "").split(",") if one]
    if not fields or "--jq" in argv or "--web" in argv:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    unknown = [one for one in fields if one not in ("name", "color", "description")]
    if unknown:
        refuse("Unknown JSON field: %s" % ", ".join(unknown))
    limit = int(flag(argv, "--limit", "30"))
    if limit < 1:
        refuse("invalid limit: %d" % limit)
    held = [label_record(name) for name in state["labels"]]
    text = (flag(argv, "--search", "") or "").casefold()
    if text:
        held = [one for one in held
                if text in one["name"].casefold()
                or text in one["description"].casefold()]
    print(json.dumps([{one: label[one] for one in fields} for label in held[:limit]]))
elif argv[:2] == ["issue", "list"]:
    state["searches"].append(flag(argv, "--search", "") or "")
    save()
    if told_to_fail("@ISSUE_LIST@"):
        refuse("the stub was told to fail at issue list")
    search = flag(argv, "--search", "") or ""
    if len(search_terms(search)) > 1 and told_to_fail("@BATCHED_SEARCH@"):
        refuse("the stub was told to fail at a batched search")
    if "--jq" in argv:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    fields = (flag(argv, "--json", "") or "").split(",")
    matches = matches_search(search)
    matched = [issue for issue in issues if matches(issue)]
    limit = flag(argv, "--limit")
    if limit is not None:
        matched = matched[:int(limit)]
    state.setdefault("search_answers", []).append(
        {"search": search, "answered": [issue["number"] for issue in matched]})
    save()
    print(json.dumps([{one: issue.get(one) for one in fields}
                      for issue in matched]))
elif argv[:2] == ["issue", "close"]:
    record_issue_call("@ISSUE_CLOSE@")
    if told_to_fail("@ISSUE_CLOSE@"):
        refuse("the stub was told to fail at issue close")
    found = issue_by(argv[2]) if len(argv) > 2 else None
    if found is None or found not in issues:
        refuse("GraphQL: Could not resolve to an issue or pull request with "
               "the number of %s." % (argv[2] if len(argv) > 2 else ""))
    found["state"] = "CLOSED"
    found["stateReason"] = "COMPLETED"
    save()
    print("Closed issue #%d (%s)" % (found["number"], found["title"]))
elif argv[:2] == ["variable", "list"]:
    if told_to_fail("@VARIABLE_LIST@"):
        refuse("the stub was told to fail at variable list")
    fields = [one for one in (flag(argv, "--json", "") or "").split(",") if one]
    if fields != ["name"]:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    print(json.dumps([{"name": one} for one in state["variables"]]))
elif name == "@ORGANIZATION_VARIABLES@":
    if told_to_fail(name):
        refuse("the stub was told to fail at the organization variables read")
    query = organization_variables_asked(argv).group("query") or ""
    asked_size = re.search(r"(?:^|&)per_page=([0-9]+)(?:&|$)", query)
    size = min(int(asked_size.group(1)) if asked_size else 10, 30) or 10
    held = state["organization_variables"]
    pages = [held[at:at + size] for at in range(0, len(held), size)] or [[]]
    if "--paginate" not in argv:
        pages = pages[:1]
    sys.stdout.write("".join(
        json.dumps({"total_count": len(held),
                    "variables": [{"name": one} for one in shown]})
        for shown in pages))
elif argv[:2] == ["api", "graphql"]:
    asked = variables(argv)
    if name == "@GRAPHQL@":
        state["calls"].append({"command": name, "argv": argv})
        save()
        if told_to_fail(name):
            refuse("the stub was told to fail at api graphql")
        wanted = asked.get("item")
        holding = [project for project in projects.values()
                   for one in project["items"] if one["id"] == wanted]
        if os.environ.get("@OMIT@") or not holding:
            print(json.dumps({"data": {"node": None}}))
        else:
            project = holding[0]
            item = [one for one in project["items"] if one["id"] == wanted][0]
            # An empty node stands for a value of a type the query's fragment
            # does not match, as the real answer carries one: one for every
            # item, and one for each value held in a field of another type
            # than the single-select one the query asks for.
            nodes = [{}]
            for field in project["fields"]:
                held = item.get(board_key(field["name"]))
                if held and field["type"] == "SINGLE_SELECT":
                    nodes.append({"name": held, "field": {"name": field["name"]}})
                elif held:
                    nodes.append({})
            print(json.dumps({"data": {"node": {
                "fieldValues": page(nodes, asked, "fieldValues")}}}))
    elif name in ("@BOARD_FIELDS@", "@BOARD_FILTER@", "@BOARD_ITEMS@"):
        state["calls"].append({"command": name, "argv": argv})
        save()
        if told_to_fail(name):
            refuse("the stub was told to fail at %s" % name)
        held = [project for project in projects.values()
                if project["id"] == asked.get("project")]
        if not held:
            refuse("GraphQL: Could not resolve to a node with the global id "
                   "of '%s'" % asked.get("project"))
        nodes = []
        if name == "@BOARD_FIELDS@":
            for field in held[0]["fields"]:
                about = {"id": field["id"], "name": field["name"]}
                if "dataType" in asked["query"]:
                    about["dataType"] = field["type"]
                if "options" in asked["query"] and field["type"] == "SINGLE_SELECT":
                    about["options"] = [{"id": one["id"], "name": one["name"]}
                                        for one in field.get("options", [])]
                nodes.append(about)
            print(json.dumps({"data": {"node": {"fields": page(nodes, asked, "fields")}}}))
            sys.exit(0)
        states = archived_states(asked["query"])
        items = [item for item in held[0]["items"] if item_state(item) in states]
        if name == "@BOARD_FILTER@":
            items = filtered(items, held[0], filter_asked(asked))
            state["filter_answers"].append({"filter": filter_asked(asked),
                                            "answered": [item["id"] for item in items]})
            save()
        for item in items:
            standing_for = issue_by(item["url"])
            nodes.append({"id": item["id"],
                          "content": {"id": node_of(standing_for)} if standing_for else {}})
        print(json.dumps({"data": {"node": {"items": page(nodes, asked, "items")}}}))
    elif name in ("@DEPENDENCY_READ@", "@DEPENDENCY_ADD@"):
        state["dependency_calls"].append({"command": name, "argv": argv})
        save()
        if told_to_fail(name):
            refuse("the stub was told to fail at %s" % name)
        issue = issue_by(asked.get("issue", ""))
        if issue is None:
            refuse("GraphQL: Could not resolve to a node with the global id "
                   "of '%s'" % asked.get("issue"))
        held = state["dependencies"].setdefault(issue["url"], [])
        if name == "@DEPENDENCY_READ@":
            nodes = [{"id": node_of(issue_by(url))} for url in held]
            print(json.dumps({"data": {"node": {
                "blockedBy": page(nodes, asked, "blockedBy")}}}))
        else:
            blocking = issue_by(asked.get("blocking", ""))
            if blocking is None:
                refuse("GraphQL: Could not resolve to a node with the global "
                       "id of '%s'" % asked.get("blocking"))
            if blocking["url"] not in held:
                held.append(blocking["url"])
            save()
            print(json.dumps({"data": {"addBlockedBy": {"clientMutationId": None}}}))
    elif name == "@WORKFLOWS_READ@":
        if told_to_fail(name):
            refuse("the stub was told to fail at %s" % name)
        held = [project for project in projects.values()
                if project["id"] == asked.get("project")]
        if not held:
            print(json.dumps({"data": {"node": None}}))
        else:
            nodes = [{"name": one["name"], "enabled": one["enabled"]}
                     for one in held[0].get("workflows", [])]
            print(json.dumps({"data": {"node": {"workflows": {"nodes": nodes}}}}))
    elif lacking_variables(asked):
        refuse("gh: " + "\\n".join(lacking_variables(asked)))
    else:
        refuse("the stub was asked for a graphql query it does not answer: %s"
               % " ".join(argv))
elif status_call(argv) is not None:
    name, repository, commit = status_call(argv)
    state["status_calls"].append({"command": name, "argv": argv,
                                  "host": flag(argv, "--hostname", "") or ""})
    save()
    if told_to_fail(name):
        refuse("the stub was told to fail at %s" % name)
    held = state["statuses"].setdefault(repository, {}).setdefault(commit, [])
    if name == "@STATUS_READ@":
        print(json.dumps(list(reversed(held))))
    else:
        fields = variables(argv)
        status = {
            "url": "https://api.tracker.invalid/repos/%s/statuses/%s"
                   % (repository, commit),
            "state": fields.get("state"),
            "context": fields.get("context"),
            "description": fields.get("description"),
            "creator": {"login": os.environ.get("@POSTS_AS@") or "@STUB_ACCOUNT@"},
            "created_at": "2026-01-01T00:00:%02dZ" % len(held),
        }
        held.append(status)
        save()
        print(json.dumps(status))
elif argv[:1] == ["browse"]:
    if told_to_fail("@BROWSE@"):
        refuse("the stub was told to fail at browse")
    if argv[1:] != ["--no-browser"]:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    print(state["former_address"] or state["repository"])
elif argv[:2] == ["repo", "view"]:
    if told_to_fail("@REPO_VIEW@"):
        refuse("the stub was told to fail at repo view")
    if argv[2:] == ["--json", "defaultBranchRef"]:
        print(json.dumps({"defaultBranchRef": {"name": state["default_branch"]}}))
        sys.exit(0)
    named = argv[2] if len(argv) > 2 else ""
    if not named or named.startswith("-") or argv[3:] != ["--json", "url"]:
        refuse("the stub was asked for something it does not do: %s"
               % " ".join(argv))
    if resolved(named) != state["repository"]:
        refuse("GraphQL: Could not resolve to a Repository with the name '%s'."
               % named)
    print(json.dumps({"url": state["repository"]}))
elif argv[:1] == ["project"]:
    subcommand = argv[1]
    state["calls"].append({"command": subcommand, "argv": argv})
    save()
    if told_to_fail(subcommand):
        refuse("the stub was told to fail at project %s" % subcommand)
    if subcommand == "item-edit":
        project_id = flag(argv, "--project-id")
        owned = [one for one in projects.values() if one["id"] == project_id]
        if not owned:
            refuse("no project is known by the id %s" % project_id)
        project = owned[0]
        fields = [one for one in project["fields"]
                  if one["id"] == flag(argv, "--field-id")]
        options = [one for one in (fields[0].get("options", []) if fields else [])
                   if one["id"] == flag(argv, "--single-select-option-id")]
        items = [one for one in project["items"] if one["id"] == flag(argv, "--id")]
        if not (fields and options and items):
            refuse("project %s has no such item, field or option: %s"
                   % (project_id, " ".join(argv)))
        items[0][board_key(fields[0]["name"])] = options[0]["name"]
        save()
        print(json.dumps(items[0]))
    else:
        owner = flag(argv, "--owner")
        project = projects.get("%s/%s" % (owner, argv[2]))
        if project is None:
            refuse("no project %s is owned by %s" % (argv[2], owner))
        if subcommand == "view":
            print(json.dumps({"id": project["id"], "title": project["title"]}))
        elif subcommand == "item-add":
            url = flag(argv, "--url")
            found = [one for one in project["items"] if one["url"] == url]
            if found:
                item = found[0]
            else:
                item = {"id": "PVTI_%d" % (len(project["items"]) + 1), "url": url}
                project["items"].append(item)
                save()
            print(json.dumps({"id": item["id"], "type": "Issue",
                              "url": item["url"]}))
        else:
            refuse("the stub was asked for something it does not do: %s"
                   % " ".join(argv))
else:
    refuse("the stub was asked for something it does not do: %s"
           % " ".join(argv))
'''

#: Each placeholder in `FAKE_GH` and the value written in its place.
_FAKE_GH_NAMES = {
    "@LEDGER@": TRACKER_LEDGER_VARIABLE,
    "@FAIL@": TRACKER_FAIL_VARIABLE,
    "@SEPARATOR@": TRACKER_REFUSAL_SEPARATOR,
    "@EMPTY@": TRACKER_EMPTY_VARIABLE,
    "@OMIT@": TRACKER_OMIT_VARIABLE,
    "@POSTS_AS@": TRACKER_POSTS_AS_VARIABLE,
    "@STUB_ACCOUNT@": TRACKER_STUB_ACCOUNT,
    "@PAGE_SIZE@": TRACKER_PAGE_SIZE_VARIABLE,
    "@SLEEP@": TRACKER_SLEEP_VARIABLE,
    "@OR_AS_ALL@": TRACKER_OR_AS_ALL_VARIABLE,
    "@NOT_COMPLETED@": TRACKER_NOT_COMPLETED,
    "@LABEL_CREATE@": LABEL_CREATE_CALL,
    "@LABEL_LIST@": LABEL_LIST_CALL,
    "@LABEL_ADD@": LABEL_ADD_CALL,
    "@ISSUE_CREATE@": ISSUE_CREATE_CALL,
    "@ISSUE_VIEW@": ISSUE_VIEW_CALL,
    "@ISSUE_LIST@": ISSUE_LIST_CALL,
    "@BATCHED_SEARCH@": BATCHED_SEARCH_CALL,
    "@GRAPHQL@": GRAPHQL_CALL,
    "@ARCHIVED@": BOARD_ITEM_ARCHIVED_KEY,
    "@STATUS_READ@": STATUS_READ_CALL,
    "@STATUS_CREATE@": STATUS_CREATE_CALL,
    "@DEPENDENCY_READ@": DEPENDENCY_READ_CALL,
    "@DEPENDENCY_ADD@": DEPENDENCY_ADD_CALL,
    "@BROWSE@": REPOSITORY_READ_CALL,
    "@ISSUE_CLOSE@": ISSUE_CLOSE_CALL,
    "@WORKFLOWS_READ@": WORKFLOWS_READ_CALL,
    "@VARIABLE_LIST@": VARIABLE_LIST_CALL,
    "@ORGANIZATION_VARIABLES@": ORGANIZATION_VARIABLES_CALL,
    "@REPO_VIEW@": REPOSITORY_ADDRESS_READ_CALL,
    "@INVALID_ISSUE_FORMAT@": TRACKER_INVALID_ISSUE_FORMAT,
    "@BOARD_FIELDS@": BOARD_FIELDS_CALL,
    "@BOARD_FILTER@": BOARD_FILTER_CALL,
    "@BOARD_ITEMS@": BOARD_ITEMS_CALL,
    "@UNSEEN@": TRACKER_UNSEEN_BY_THE_FILTER,
}


def fake_gh_text() -> str:
    """The fake `gh`'s program, every placeholder written in."""
    text = FAKE_GH
    for placeholder, value in _FAKE_GH_NAMES.items():
        text = text.replace(placeholder, value)
    left = re.findall(r"@[A-Z_]+@", text)
    assert not left, f"placeholders the fake gh was not given a value for: {left}"
    return text


def empty_tracker_state(projects: dict | None = None) -> dict:
    """What the fake holds before anything is asked of it."""
    return {
        "issues": [], "projects": projects or {},
        # The address of the repository the fake stands for, and the one
        # GitHub named it by before it was renamed or moved, which the
        # clone's remote still names; None where it never was.
        "repository": TRACKER_REPOSITORY, "former_address": None,
        # Issues of other repositories, each reached by its address alone.
        "issues_elsewhere": [],
        # The labels the repository holds, by name in the order they were
        # made, and each one's colour and description by name.
        "labels": [], "label_details": {},
        # Every board call (project subcommands and the reads of an item's
        # values and of the board's fields and items), every issue or label
        # call, every status call and every dependency call, each kept
        # whatever it answered.
        "calls": [], "issue_calls": [], "status_calls": [],
        "dependency_calls": [],
        # Statuses by repository then commit; blockers by issue URL.
        "statuses": {}, "dependencies": {},
        # One entry per `issue list --search`, in order.
        "searches": [],
        # One entry per `issue list --search` the fake answered, in order: the
        # search, and the numbers of the issues it answered, in the order it
        # answered them.
        "search_answers": [],
        # One entry per read of a board's items through its filter, in order:
        # what the filter was asked for, and the ids of the items it answers.
        "filter_answers": [],
        # One entry per invocation of any kind, in order: its name, and its
        # name with its whole argv.
        "attempts": [], "invocations": [],
        # How many times each named call has already been refused, and how many
        # it was answered before a refusal that spares some of them started.
        "refusals": {}, "spared": {},
        # The repository's Actions variables, by name, the organization's
        # shared with it, by name, and its default branch.
        "variables": [], "organization_variables": [],
        "default_branch": BASE_BRANCH_FALLBACK,
    }


def board_automations(enabled: dict[str, bool]) -> list[dict]:
    """A board's automations as the fake holds them under a project's
    `workflows`: each name the test gives, on or off as it says."""
    return [{"name": name, "enabled": on} for name, on in enabled.items()]


def fake_tracker(tmp_path: Path, *, projects: dict | None = None,
                 environ: dict | None = None) -> tuple[dict, Path]:
    """The fake `gh` written under `tmp_path`, an environment naming it, and its ledger.

    `projects` is the boards the fake starts with, keyed `<owner>/<number>`.
    The environment is `environ` (this process's where None) with the fake
    named in `launching.GH_COMMAND_VARIABLE` and the ledger in
    `TRACKER_LEDGER_VARIABLE`, and the fake `ssh` named as `fake_ssh` names
    it, so a pass whose server comes from an SSH push address asks the fake.
    """
    directory = tmp_path / "fake-gh"
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / "gh.py"
    program.write_text(fake_gh_text(), encoding="utf-8")
    ledger = tmp_path / "tracker-ledger.json"
    ledger.write_text(json.dumps(empty_tracker_state(projects)), encoding="utf-8")
    environment, _ = fake_ssh(tmp_path, environ=environ)
    environment.update(fake_tracker_overrides(program, ledger))
    return environment, ledger


def fake_tracker_overrides(program: Path, ledger: Path) -> dict:
    """What `fake_tracker` puts into the environment it hands back for the fake `gh`."""
    return {launching.GH_COMMAND_VARIABLE: interpreter_command(program),
            TRACKER_LEDGER_VARIABLE: str(ledger)}


#: The names a process driving the fake needs in its environment, for a test
#: that sets them into its own process rather than handing an environment over:
#: the fake `gh`'s and the fake `ssh`'s.
FAKE_TRACKER_ENVIRONMENT = (*fake_tracker_overrides(Path("gh.py"), Path("ledger")),
                            *FAKE_SSH_ENVIRONMENT)


@contextlib.contextmanager
def tracker_environment(environment: dict, names: Sequence[str] | None = None):
    """This process's environment carrying the fake's names from `environment`.

    For a job the harness itself runs in this process through the tracker
    seam, which hands the adapter this process's environment. `names` are the
    names set, the fake `gh`'s and the fake `ssh`'s where None; the fake
    `glab`'s and the fake `ssh`'s are `FAKE_GLAB_ENVIRONMENT`.
    """
    names = FAKE_TRACKER_ENVIRONMENT if names is None else tuple(names)
    previous = {name: os.environ.get(name) for name in names}
    os.environ.update({name: environment[name] for name in names})
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def tracker_ledger(ledger: Path) -> dict:
    """Everything the fake holds and was asked, as it holds it now."""
    return json.loads(ledger.read_text(encoding="utf-8"))


def rewrite_tracker_ledger(ledger: Path, change) -> None:
    """Change what the fake holds between calls: `change` is handed the state
    and edits it in place — an issue closed, a board field taken away."""
    state = tracker_ledger(ledger)
    change(state)
    ledger.write_text(json.dumps(state), encoding="utf-8")


def seed_label(ledger: Path, name: str, *, color: str, description: str) -> None:
    """Give the fake's repository the label `name`, carrying `color` and
    `description`, as though the repository had made it itself."""
    def give(state: dict) -> None:
        state["labels"].append(name)
        state["label_details"][name] = {"color": color, "description": description}
    rewrite_tracker_ledger(ledger, give)


def seed_tracker_issue_elsewhere(ledger: Path, repository: str, number: int, *,
                                 body: str = "") -> str:
    """Give the fake `gh` issue `number` of another repository, the one at the
    address `repository`, carrying `body`, and answer the issue's address.

    The fake reaches it by its address alone: a number reaches only the
    repository the fake stands for, whatever that holds at the same number.
    """
    url = f"{repository}/issues/{number}"

    def give(state: dict) -> None:
        held = state["issues_elsewhere"]
        held.append({"number": number, "repository": repository, "url": url,
                     "node": f"I_elsewhere_{len(held) + 1}",
                     "title": f"an issue of another repository, number {number}",
                     "body": body, "labels": [], "state": "OPEN", "stateReason": None})

    rewrite_tracker_ledger(ledger, give)
    return url


def seed_tracker_issues(ledger: Path, bodies: Sequence[str], *, state: str = "OPEN",
                        reason: str | None = None) -> list[str]:
    """Give the fake `gh`'s own repository one more issue per body, as though
    somebody had filed them, in one rewrite of its ledger, and answer their
    addresses. Each is in `state`, closed for `reason` where it is closed for
    one, both as GitHub spells them."""
    made: list[str] = []

    def give(held: dict) -> None:
        for body in bodies:
            number = len(held["issues"]) + 1
            url = "%s/issues/%d" % (held["repository"], number)
            held["issues"].append({"number": number,
                                   "title": f"an issue seeded as number {number}",
                                   "body": body, "labels": [], "url": url, "state": state,
                                   "stateReason": reason})
            made.append(url)

    rewrite_tracker_ledger(ledger, give)
    return made


def seed_tracker_issue(ledger: Path, *, body: str = "", state: str = "OPEN") -> str:
    """Give the fake `gh`'s own repository one more issue carrying `body`, as
    though somebody had filed it, in `state` as GitHub spells one, and answer
    the issue's address."""
    (made,) = seed_tracker_issues(ledger, [body], state=state)
    return made


def filed_body(paths: Sequence[str], *, text: str = "xyzzy: what the brief says",
               keys: Sequence[str] = ()) -> str:
    """The body of an issue a brief about `paths` was filed as, for a test
    seeding one: its text, then a key marker for each of `keys` and a path
    marker for each path, each the line the harness writes it on."""
    import tracker_jobs

    markers = [*(f"{tracker_jobs.KEY_MARKER_PREFIX}{one}" for one in keys),
               *(f"{tracker_jobs.PATH_MARKER_PREFIX}{one}" for one in paths)]
    return "\n\n".join([text, "\n".join(tracker_jobs.marker_line(one) for one in markers)])


def put_on_the_board(ledger: Path, board: str, url: str, values: dict | None = None, *,
                     seen_by_the_filter: bool = True) -> str:
    """Give the fake `gh`'s board `board` (keyed `<owner>/<number>`) an item
    holding the issue at `url`, carrying `values` — its single-select values,
    each keyed as `test_filed_query.gh_column_key` keys a field's column — and
    answer the item's id. An item not `seen_by_the_filter` is left out of what
    the board's filter answers and named only by the read of every item."""
    made: list[str] = []

    def give(held: dict) -> None:
        items = held["projects"][board]["items"]
        item = {"id": f"PVTI_seeded_{len(items) + 1}", "url": url, **(values or {})}
        if not seen_by_the_filter:
            item[TRACKER_UNSEEN_BY_THE_FILTER] = True
        items.append(item)
        made.append(item["id"])

    rewrite_tracker_ledger(ledger, give)
    return made[0]


def rename_tracker_repository(ledger: Path, former: str) -> None:
    """Make `former` the address GitHub named the fake `gh`'s repository by
    before it was renamed or moved, and the one the clone's remote still
    names: browse prints it, and `repo view` and an issue's address under it
    resolve to the repository, as GitHub redirects a former name."""
    def rename(state: dict) -> None:
        state["former_address"] = former

    rewrite_tracker_ledger(ledger, rename)


def tracker_issue_elsewhere(ledger: Path, url: str) -> dict:
    """The issue of another repository the fake `gh` was given at `url`."""
    (found,) = [one for one in tracker_ledger(ledger)["issues_elsewhere"] if one["url"] == url]
    return found


def tracker_label(ledger: Path, name: str) -> dict | None:
    """The label the fake's repository holds under `name`, case ignored as
    GitHub ignores it: its name as held, its colour and its description."""
    state = tracker_ledger(ledger)
    held = [one for one in state["labels"] if one.casefold() == name.casefold()]
    if not held:
        return None
    details = state["label_details"].get(held[0], {})
    return {"name": held[0], "color": details.get("color", ""),
            "description": details.get("description", "")}


def tracker_attempts(ledger: Path, call: str | None = None) -> list[str]:
    """Every invocation the fake was made, by name and in order, optionally of one call."""
    return [name for name in tracker_ledger(ledger)["attempts"]
            if call is None or name == call]


def tracker_invocations(ledger: Path, call: str | None = None) -> list[list[str]]:
    """The argv of every invocation the fake was made, optionally of one call."""
    return [one["argv"] for one in tracker_ledger(ledger)["invocations"]
            if call is None or one["call"] == call]


#: The setting each built-in tracker adapter declares for how long a refused
#: read waits before it is asked again. Every drive against a fake sets it to
#: zero unless the drive names its own: no drive against a fake is a dropped
#: connection, and none measures the wait.
RETRY_WAIT_SETTING = "read_retry_seconds"


def _github_adapter():
    import github_tracker

    return github_tracker


def _gitlab_adapter():
    import gitlab_tracker

    return gitlab_tracker


def _without_a_retry_wait(block: dict, adapter=None) -> dict:
    declared = (adapter or _github_adapter().ADAPTER).declared()
    assert RETRY_WAIT_SETTING in declared, (
        f"the adapter declares no {RETRY_WAIT_SETTING}; it declares {declared}")
    # A list setting is held as the configuration reader holds one: a list.
    return {RETRY_WAIT_SETTING: "0",
            **{name: list(value) if isinstance(value, tuple) else value
               for name, value in block.items()}}


def adapter_settings(adapter, **block) -> dict:
    """`adapter`'s settings as a tracker block carrying `block` reads them.

    Read through the adapter convention against the adapter's own declaration,
    so every setting `block` leaves out is at its declared default and a value
    is read by its declared kind.
    """
    import adapters

    settings, problems = adapters.read_settings(adapter,
                                                _without_a_retry_wait(block, adapter))
    assert not problems, problems
    return settings


def tracker_settings(**block) -> dict:
    """The GitHub adapter's settings as a tracker block carrying `block` reads them."""
    return adapter_settings(_github_adapter().ADAPTER, **block)


def gitlab_settings(**block) -> dict:
    """The GitLab adapter's settings as a tracker block carrying `block` reads them."""
    return adapter_settings(_gitlab_adapter().ADAPTER, **block)


def adapter_block(adapter, **block) -> dict:
    """A configuration naming `adapter` with `block` beside it, as
    `harness_config.load_config` reads one: values as text or lists of text."""
    import adapters
    import tracker

    return {tracker.TRACKER_KEY: {adapters.ADAPTER_KEY: adapter.name,
                                  **_without_a_retry_wait(block, adapter)}}


def tracker_block(**block) -> dict:
    """A configuration naming the GitHub adapter with `block` beside it."""
    return adapter_block(_github_adapter().ADAPTER, **block)


def gitlab_block(**block) -> dict:
    """A configuration naming the GitLab adapter with `block` beside it."""
    return adapter_block(_gitlab_adapter().ADAPTER, **block)


def configuration_text(config: dict) -> str:
    """The lines a configuration file carries for `config`, a mapping of
    blocks, each a mapping of settings, as `adapter_block` answers one.

    Each value is written by `harness_config.written_value`, the harness's own
    writer of a configured value, and a list as `- item` lines beneath its key.
    """
    lines = []
    for key, settings in config.items():
        lines.append(f"{key}:")
        for name, value in settings.items():
            if isinstance(value, (list, tuple)) or value == "":
                # An empty value is written as a key with nothing after it,
                # which the reader holds as an empty list and a text setting
                # reads as empty text.
                lines.append(f"  {name}:")
                lines.extend(f"    - {harness_config.written_value(one)}"
                             for one in value)
            else:
                lines.append(f"  {name}: {harness_config.written_value(str(value))}")
    return "\n".join(lines) + "\n"


def tracker_block_text(**block) -> str:
    """The lines a configuration file carries for `tracker_block(**block)`."""
    return configuration_text(tracker_block(**block))


def gitlab_block_text(**block) -> str:
    """The lines a configuration file carries for `gitlab_block(**block)`."""
    return configuration_text(gitlab_block(**block))


@dataclass(frozen=True)
class TrackerRun:
    """What one adapter job answered, as text."""

    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool


def run_adapter_job(module, job: str, question, settings: dict, environment: dict, *,
                    timeout: float = 60.0, cwd: Path | None = None) -> TrackerRun:
    """One job of the adapter `module` declares, run in this process.

    `question` is a document (dumped as JSON) or bytes as a job is handed
    them. `timeout` is the job's bound, handed to the adapter, which holds
    every call of its tool to what is left of it.
    """
    asked = question if isinstance(question, bytes) else \
        json.dumps(question).encode("utf-8")
    outcome = module.run_job(
        job, asked, settings, timeout=timeout,
        cwd=None if cwd is None else str(cwd), env=environment)
    return TrackerRun(outcome.returncode,
                      outcome.stdout.decode("utf-8", "replace"),
                      outcome.stderr.decode("utf-8", "replace"),
                      outcome.timed_out)


def run_tracker_job(job: str, question, settings: dict, environment: dict, *,
                    timeout: float = 60.0, cwd: Path | None = None) -> TrackerRun:
    """One job of the GitHub adapter, run in this process against the fake `gh`."""
    return run_adapter_job(_github_adapter(), job, question, settings, environment,
                           timeout=timeout, cwd=cwd)


def run_gitlab_job(job: str, question, settings: dict, environment: dict, *,
                   timeout: float = 60.0, cwd: Path | None = None) -> TrackerRun:
    """One job of the GitLab adapter, run in this process against the fake `glab`."""
    return run_adapter_job(_gitlab_adapter(), job, question, settings, environment,
                           timeout=timeout, cwd=cwd)


def lines_printed(answer: TrackerRun) -> list[str]:
    """Every line an adapter job printed, on either stream."""
    return [line for line in (answer.stdout + answer.stderr).splitlines() if line.strip()]


def time_runs_out_after(calls: int, made) -> TimeModuleWith:
    """The clock one adapter job reads, on which the job's bound passes once
    `made()`, how many calls the fake it asks has been made, reaches `calls`.

    Stands in for an adapter module's own `time`, so a job's time runs out
    partway at a point the test chooses rather than where the machine gets to
    in some number of seconds. No time passes on it before that, and its first
    reading is the one the job counts its bound from, so a job with no calls
    to make before its time runs out is given a start like any other.
    """
    started: list[bool] = []

    def monotonic() -> float:
        if not started:
            started.append(True)
            return 0.0
        return float("inf") if made() >= calls else 0.0

    return TimeModuleWith(monotonic=monotonic)


# ---------------------------------------------------------------------------
# A fake filed-query command: a tracker no adapter covers, asked what is filed
#
# One program and one ledger, started through the interpreter running the
# suite. It answers each question from the items its ledger holds, as an
# adapter answers one: the items carrying an asked path, each with the asked
# paths it carries. What it records is every question it was asked.
# ---------------------------------------------------------------------------

#: What the fake says on stderr where it refuses a question.
FILED_QUERY_REFUSAL = "xyzzy: the fake filed-query command was told to refuse"

#: Why the fake says it left a path it did not cover.
FILED_QUERY_LEFT = "xyzzy: the fake filed-query command did not get to it"

FAKE_FILED_QUERY = '''
"""A fake filed-query command. It reaches no tracker."""
import json
import sys

ledger = sys.argv[1]
with open(ledger, encoding="utf-8") as handle:
    state = json.load(handle)
question = json.loads(sys.stdin.buffer.read().decode("utf-8"))
state["questions"].append(question)
with open(ledger, "w", encoding="utf-8") as handle:
    json.dump(state, handle)

if state["answers"] is not None and len(state["questions"]) > state["answers"]:
    sys.stderr.write(state["refusal"] + "\\n")
    sys.exit(3)
able = [path for path in question["paths"] if path not in state["never_covers"]]
covered = able if state["covers"] is None else able[:state["covers"]]
items = []
for item in state["items"]:
    carried = [path for path in covered if path in item["paths"]]
    if carried:
        items.append(dict(item, paths=carried))
document = {"items": items}
left = [path for path in dict.fromkeys(question["paths"]) if path not in covered]
if left:
    document["unchecked"] = [{"path": path, "reason": state["left"]} for path in left]
sys.stdout.buffer.write(json.dumps(document).encode("utf-8"))
'''


def fake_filed_query(directory: Path, items: Sequence[dict], *, covers: int | None = None,
                     never_covers: Sequence[str] = (), answers: int | None = None
                     ) -> tuple[str, Path]:
    """A configured filed-query command answering from `items`, and its ledger.

    Each item is one the filed-items schema takes, its `paths` the paths it is
    filed against. The command covers every asked path in one answer unless
    told otherwise: `covers` is how many of them one answer covers, and
    `never_covers` names paths no answer does, each path left out named as
    unchecked. `answers` is how many questions it answers before it refuses
    every one after. It writes its program and its ledger under `directory`.
    """
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / "what-is-filed.py"
    program.write_text(FAKE_FILED_QUERY, encoding="utf-8")
    ledger = directory / "what-was-asked.json"
    ledger.write_text(json.dumps({
        "items": list(items), "covers": covers, "never_covers": list(never_covers),
        "answers": answers, "refusal": FILED_QUERY_REFUSAL, "left": FILED_QUERY_LEFT,
        "questions": []}), encoding="utf-8")
    return interpreter_command(program, str(ledger)), ledger


def filed_query_questions(ledger: Path) -> list[list[str]]:
    """The paths of each question the fake filed-query command was asked, in order."""
    return [one["paths"] for one in json.loads(ledger.read_text(encoding="utf-8"))["questions"]]


# ---------------------------------------------------------------------------
# The fake glab: a `glab` the suite writes, standing in for GitLab
#
# One home for it, beside the fake `gh`, and started the same way: the GitLab
# adapter reaches GitLab only by starting glab, and `launching.glab_command`
# starts whatever `launching.GLAB_COMMAND_VARIABLE` names in its place on
# every system, so the fake is named there, through the interpreter running
# the suite.
#
# It answers as GitLab does where a wrong design would differ. Its issue
# search reads every term as AND and matches a term anywhere in the fields it
# searches, so it over-matches and cannot OR. A page holds at most what one of
# GitLab's does, so a listing longer than that comes back over several pages.
# On the Free tier, its default, it keeps every label of a scope and refuses a
# blocking link; on Premium it holds one label per scope. It answers only the
# newest status of a name unless asked for all of them. Its member lists carry
# GitLab's access levels, and an inherited member only in the list that
# includes inherited ones.
# ---------------------------------------------------------------------------

#: Where the fake keeps what it holds and what it was asked: one JSON file.
GLAB_LEDGER_VARIABLE = "L5_FAKE_GLAB_LEDGER"

#: Call names the fake refuses, written as the fake `gh`'s refusals are: each
#: refused every time, or a count of times where `TRACKER_REFUSAL_SEPARATOR`
#: and a count follow it, or only after a count of them was answered
#: (`refused_after`).
GLAB_FAIL_VARIABLE = "L5_FAKE_GLAB_FAILS_AT"

#: Call names the fake carries out and then answers with nothing and a zero
#: exit: a response lost after the request it answers was made.
GLAB_SILENT_VARIABLE = "L5_FAKE_GLAB_ANSWERS_NOTHING_AT"

#: A call name, `TRACKER_REFUSAL_SEPARATOR` and a number of seconds the fake
#: sleeps before answering that call: a GitLab that has stopped answering.
GLAB_SLEEP_VARIABLE = "L5_FAKE_GLAB_SLEEPS_AT"

#: A page number every listing refuses to answer.
GLAB_UNREADABLE_PAGE_VARIABLE = "L5_FAKE_GLAB_UNREADABLE_PAGE"

#: Who a status the fake is asked to post is created by; where it is unset the
#: author is `GLAB_STUB_ACCOUNT`, a member of no project.
GLAB_POSTS_AS_VARIABLE = "L5_FAKE_GLAB_POSTS_AS"
GLAB_STUB_ACCOUNT = "the-fake-glabs-own-account"

#: What opens every refusal the fake was told to make, after glab's own
#: `glab: `, so a failure carrying what glab said can be told by it.
GLAB_TOLD_TO_REFUSE = "the fake glab was told to refuse"

#: What the Free tier answers a request for a blocking link with.
GLAB_FREE_REFUSES_BLOCKING = ("403 Forbidden: blocked issues are not available "
                              "on this project's tier")

#: What the fake answers a `--hostname` carrying a colon or a slash with, as
#: `glab api` refuses one: its `validate` checks the value through
#: `glinstance.HostnameValidator`, which takes a server's name alone, so a
#: server handed over with its port, or with a path, is refused before
#: anything is asked of GitLab. A fact about glab the fake holds, and no value
#: the adapter declares.
GLAB_REFUSES_HOSTNAME = "error parsing --hostname: invalid hostname"

#: The characters `glab api` refuses in a `--hostname`.
GLAB_HOSTNAME_REFUSES = (":", "/")

#: The most items one page of a GitLab listing holds, whatever `per_page`
#: asks: a fact about GitLab the fake holds, from GitLab's REST API
#: documentation, stated here apart from the page size the adapter asks for
#: (`gitlab_tracker.PAGE_SIZE`), so an adapter that asks for more than GitLab
#: gives is caught rather than agreed with.
GITLAB_MOST_PER_PAGE = 100

#: What separates a scoped label's scope from its value, GitLab's way: a
#: label's scope is everything before its last `::` (GitLab's "Scoped labels"
#: documentation). A fact about GitLab the fake holds, like the page size.
GITLAB_SCOPE_SEPARATOR = "::"

#: The tiers the fake answers as.
GITLAB_FREE = "free"
GITLAB_PREMIUM = "premium"

#: The host the fake's addresses name, and the project the target's git remote
#: names, which glab's `:id` placeholder is resolved to.
GLAB_HOST = "gitlab.invalid"
GLAB_REMOTE_PROJECT = "a-group/a-project"

#: How the fake writes an issue's address from its host, project and number.
GLAB_ISSUE_ADDRESS = "https://%s/%s/-/issues/%d"

#: The id the fake gives the first project and the first user it holds.
GLAB_FIRST_PROJECT_ID = 501
GLAB_FIRST_USER_ID = 7001

#: The names the fake records each request under, and a test names to refuse
#: one, sleep at one or lose one's answer.
GLAB_PROJECT_READ = "project-read"
GLAB_ISSUE_LIST = "issue-list"
#: A listing of issues carrying `search`: what the fake answers by its search.
GLAB_ISSUE_SEARCH = "issue-search"
GLAB_ISSUE_READ = "issue-read"
GLAB_ISSUE_CREATE = "issue-create"
GLAB_ISSUE_EDIT = "issue-edit"
GLAB_LINK_LIST = "link-list"
GLAB_LINK_CREATE = "link-create"
GLAB_STATUS_CREATE = "status-create"
GLAB_STATUS_LIST = "status-list"
#: The member list that includes inherited members, and the one that does not.
GLAB_MEMBER_LIST = "member-list"
GLAB_DIRECT_MEMBER_LIST = "direct-member-list"
#: The read of the account glab is logged in as, whose web address tells
#: where the GitLab serves its web pages.
GLAB_USER_READ = "user-read"
#: The listing of a project's issue boards, each with its lists.
GLAB_BOARD_LIST = "board-list"
#: An edit of one issue carrying `state_event`: its close or its reopening.
GLAB_ISSUE_STATE = "issue-state"
GLAB_UNANSWERED = "something-the-fake-glab-does-not-do"

FAKE_GLAB = '''
"""A fake `glab`, standing in for GitLab. It reaches no network.

It answers `glab api` alone -- a method, perhaps a host, perhaps a header, a
body on stdin (`--input -`) and one endpoint -- and refuses anything else:
another subcommand, `--paginate`, a body read from a file, and a field given
on the command line (`-f`, `-F`, `--field`, `--raw-field`), which is where an
issue body must never travel. It refuses a `--hostname` carrying a colon or a
slash, as `glab api` does, so a server handed over with its port is refused
as glab refuses it. Every request is recorded before it is answered or
refused, with its name, its whole argv, its host, its method, its endpoint
and the body it carried; a listing's record also names the issue numbers it
answered.

  GET  projects/P                          the project; `:id` is the one the
                                           target's remote names
  GET  projects/P/issues                   `state`, `labels` (each one named,
                                           case ignored), `search` (every term,
                                           AND, matched anywhere in the fields
                                           `in` names), `sort`, `page`,
                                           `per_page` (at most MOST_PER_PAGE)
  GET  projects/P/issues/N                 one issue
  POST projects/P/issues                   title, description and labels; any
                                           label the project lacks is made
  PUT  projects/P/issues/N                 title, description, labels,
                                           remove_labels, add_labels; Premium
                                           holds one label per scope. A body
                                           carrying state_event is recorded
                                           as STATE: close closes the issue,
                                           reopen opens it
  GET  projects/P/boards                   the project's boards, each with its
                                           lists, each list by its label
  GET  projects/P/issues/N/links           linked issues, link_type from N's side
  POST projects/P/issues/N/links           one link between two issues; a
                                           blocking one only on Premium
  POST projects/P/statuses/SHA             a status, by POSTS_AS or the account
  GET  projects/P/repository/commits/SHA/statuses
                                           newest first; the newest per name
                                           unless all=true
  GET  projects/P/members(/all)            direct (and inherited) members
  GET  user                                the account glab is logged in as,
                                           POSTS_AS or the account, its web
                                           address beneath the web root of
                                           the GitLab on the host asked

It stands for one GitLab at whatever host a request names, serving its pages
beneath `root` ("" at the root of its server, a path such as /gitlab under a
sub-path), so every web address it answers -- an issue's, a project's, the
account's -- begins with the host and that root, while the API is asked for a
project by its path alone. A project `servers` places on another server is
held by another GitLab, at the root of that server: it is answered only to a
request naming that server, which answers no other project, and its addresses
carry that server. An issue the ledger gives a `web_url` of its own is
answered with it, null included.
"""
import json
import os
import sys
from urllib.parse import parse_qsl, unquote

sys.stdout.reconfigure(encoding="utf-8")
if sys.stdin is not None:
    sys.stdin.reconfigure(encoding="utf-8")

argv = sys.argv[1:]
ledger = os.environ["@LEDGER@"]
with open(ledger, encoding="utf-8") as handle:
    state = json.load(handle)


def save():
    with open(ledger, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def refuse(message):
    sys.stderr.write("glab: " + message + "\\n")
    sys.exit(1)


VALUED = ("--method", "-X", "--hostname", "--header", "-H", "--input")
ON_THE_COMMAND_LINE = ("-f", "-F", "--field", "--raw-field")


def read_request(words):
    if words[:1] != ["api"]:
        return None, "the fake answers glab api alone, not %s" % " ".join(words[:1])
    asked = {"method": "GET", "host": "", "input": None, "endpoint": None}
    rest = words[1:]
    index = 0
    while index < len(rest):
        word = rest[index]
        if word in ON_THE_COMMAND_LINE:
            return None, "a field was given on the command line (%s)" % word
        if word in VALUED:
            if index + 1 >= len(rest):
                return None, "%s names nothing" % word
            value = rest[index + 1]
            if word in ("--method", "-X"):
                asked["method"] = value.upper()
            elif word == "--hostname":
                asked["host"] = value
            elif word == "--input":
                asked["input"] = value
            index += 2
            continue
        if word.startswith("-"):
            return None, "the fake takes no %s" % word
        if asked["endpoint"] is not None:
            return None, "a second endpoint, %s" % word
        asked["endpoint"] = word
        index += 1
    if asked["endpoint"] is None:
        return None, "no endpoint was named"
    return asked, ""


LITERAL = ("issues", "links", "statuses", "repository", "commits", "members", "all",
           "boards")


def route(asked):
    path, _, query = asked["endpoint"].partition("?")
    parts = path.split("/")
    query = dict(parse_qsl(query, keep_blank_values=True))
    if parts == ["user"]:
        return ("@USER_READ@" if asked["method"] == "GET" else "@UNANSWERED@"), "", [], query
    if len(parts) < 2 or parts[0] != "projects" or not parts[1]:
        return "@UNANSWERED@", "", [], query
    rest = parts[2:]
    shape = tuple(one if one in LITERAL else "*" for one in rest)
    names = {
        ("GET", ()): "@PROJECT_READ@",
        ("GET", ("issues",)): "@ISSUE_SEARCH@" if query.get("search") else "@ISSUE_LIST@",
        ("POST", ("issues",)): "@ISSUE_CREATE@",
        ("GET", ("issues", "*")): "@ISSUE_READ@",
        ("PUT", ("issues", "*")): "@ISSUE_EDIT@",
        ("GET", ("issues", "*", "links")): "@LINK_LIST@",
        ("POST", ("issues", "*", "links")): "@LINK_CREATE@",
        ("POST", ("statuses", "*")): "@STATUS_CREATE@",
        ("GET", ("repository", "commits", "*", "statuses")): "@STATUS_LIST@",
        ("GET", ("members",)): "@DIRECT_MEMBER_LIST@",
        ("GET", ("members", "all")): "@MEMBER_LIST@",
        ("GET", ("boards",)): "@BOARD_LIST@",
    }
    return names.get((asked["method"], shape), "@UNANSWERED@"), parts[1], rest, query


def still_spared(call, count):
    """Whether `call` is among the first `count` a refusal of it spares,
    counting the ones it has spared."""
    spent = state["spared"].get(call, 0)
    if spent >= count:
        return False
    state["spared"][call] = spent + 1
    save()
    return True


def told(variable, call):
    for entry in (os.environ.get(variable, "") or "").split(","):
        name, _, rest = entry.partition("@SEPARATOR@")
        if name != call:
            continue
        limit, _, spared = rest.partition("@SEPARATOR@")
        if spared and still_spared(call, int(spared)):
            return False
        if not limit:
            return True
        spent = state["refusals"].get(call, 0)
        if spent >= int(limit):
            return False
        state["refusals"][call] = spent + 1
        save()
        return True
    return False


def server_of(project):
    return state["servers"].get(project, state["host"])


def root_of(server):
    return "" if server in state["servers"].values() else state["root"]


def served(project, host):
    asked = host or state["host"]
    if project in state["servers"]:
        return state["servers"][project] == asked
    return asked not in state["servers"].values()


def project_named(segment, host):
    if segment == ":id":
        return state["remote_project"]
    named = unquote(segment)
    for path, number in state["projects"].items():
        if named in (path, str(number)) and served(path, host):
            return path
    return None


def web_address(project):
    server = server_of(project)
    return "https://%s%s/%s" % (server, root_of(server), project)


def address(issue):
    server = server_of(issue["project"])
    return "@ADDRESS@" % (server + root_of(server), issue["project"], issue["iid"])


def shown(issue):
    return {"id": issue["id"], "iid": issue["iid"],
            "project_id": state["projects"][issue["project"]],
            "title": issue["title"], "description": issue["description"],
            "labels": list(issue["labels"]), "state": issue["state"],
            "web_url": issue["web_url"] if "web_url" in issue else address(issue),
            "created_at": issue["created_at"]}


def issue_at(project, iid):
    found = [one for one in state["issues"]
             if one["project"] == project and str(one["iid"]) == str(iid)]
    return found[0] if found else None


def carries(issue, label):
    return any(one.casefold() == label.casefold() for one in issue["labels"])


def listed(text):
    return [one.strip() for one in str(text or "").split(",") if one.strip()]


def scope_of(label):
    return label.rsplit("@SCOPE@", 1)[0] if "@SCOPE@" in label else ""


def add_labels(issue, labels):
    for label in labels:
        if state["tier"] == "@PREMIUM@" and scope_of(label):
            issue["labels"] = [one for one in issue["labels"]
                               if scope_of(one) != scope_of(label)]
        if not carries(issue, label):
            issue["labels"].append(label)


def remove_labels(issue, labels):
    issue["labels"] = [one for one in issue["labels"]
                       if not any(one.casefold() == label.casefold() for label in labels)]


def page_of(items, query):
    if query.get("page", "1") == os.environ.get("@UNREADABLE_PAGE@"):
        refuse("500 Internal Server Error: page %s could not be read"
               % query.get("page", "1"))
    try:
        size = min(int(query.get("per_page") or 20), @MOST_PER_PAGE@)
        page = int(query.get("page") or 1)
    except ValueError:
        refuse("400 Bad request - page and per_page are whole numbers")
    start = (page - 1) * size
    return items[start:start + size]


def user_id(name):
    if name not in state["users"]:
        state["users"][name] = @FIRST_USER_ID@ + len(state["users"])
    return state["users"][name]


def shown_status(status):
    return {"id": status["id"], "sha": status["sha"], "ref": "main",
            "name": status["name"], "status": status["status"],
            "description": status["description"], "target_url": status["target_url"],
            "author": {"id": user_id(status["author"]), "username": status["author"]},
            "created_at": status["created_at"]}


asked, problem = read_request(argv)
if asked and any(one in asked["host"] for one in @HOSTNAME_REFUSES@):
    problem = "@REFUSES_HOSTNAME@"
name, segment, rest, query = route(asked) if asked else ("@UNANSWERED@", "", [], {})
body = None
if asked and asked["input"] is not None:
    if asked["input"] != "-":
        problem = problem or "a body was read from %s and not from stdin" % asked["input"]
    else:
        given = sys.stdin.read()
        try:
            body = json.loads(given) if given.strip() else {}
        except ValueError:
            problem = problem or "the body on stdin is not JSON"
if name == "@ISSUE_EDIT@" and isinstance(body, dict) and "state_event" in body:
    name = "@ISSUE_STATE@"
record = {"call": name, "argv": argv, "host": asked["host"] if asked else "",
          "method": asked["method"] if asked else "",
          "endpoint": asked["endpoint"] if asked else "", "body": body}
state["invocations"].append(record)
save()
if problem:
    refuse(problem)
if name == "@UNANSWERED@":
    refuse("the fake glab was asked for something it does not do: " + " ".join(argv))

for entry in (os.environ.get("@SLEEP@", "") or "").split(","):
    sleeping, _, seconds = entry.partition("@SEPARATOR@")
    if sleeping == name and seconds:
        import time
        time.sleep(float(seconds))

if told("@FAIL@", name):
    refuse("@TOLD_TO_REFUSE@ " + name)

project = None if name == "@USER_READ@" else project_named(segment, asked["host"])
if project is None and name != "@USER_READ@":
    refuse("404 Project Not Found")
body = body or {}
silent = name in (os.environ.get("@SILENT@", "") or "").split(",")


def answered(items):
    record["answered"] = [one.get("iid") for one in items]
    return items


if name == "@USER_READ@":
    account = os.environ.get("@POSTS_AS@") or "@STUB_ACCOUNT@"
    server = asked["host"] or state["host"]
    answer = {"id": user_id(account), "username": account,
              "web_url": "https://%s%s/%s" % (server, root_of(server), account)}
elif name == "@PROJECT_READ@":
    answer = {"id": state["projects"][project], "path_with_namespace": project,
              "web_url": web_address(project)}
elif name in ("@ISSUE_LIST@", "@ISSUE_SEARCH@"):
    held = [one for one in state["issues"] if one["project"] == project]
    wanted = query.get("state", "all")
    if wanted in ("opened", "closed"):
        held = [one for one in held if one["state"] == wanted]
    for label in listed(query.get("labels")):
        held = [one for one in held if carries(one, label)]
    terms = (query.get("search") or "").split()
    fields = listed(query.get("in")) or ["title", "description"]
    held = [one for one in held
            if all(any(term.casefold() in (one.get(field) or "").casefold()
                       for field in fields) for term in terms)]
    held.sort(key=lambda one: one["iid"], reverse=query.get("sort", "desc") != "asc")
    answer = answered([shown(one) for one in page_of(held, query)])
elif name == "@ISSUE_READ@":
    issue = issue_at(project, rest[1])
    if issue is None:
        refuse("404 Not found")
    answer = shown(issue)
elif name == "@ISSUE_CREATE@":
    if not body.get("title"):
        refuse("400 Bad request - title is missing")
    number = 1 + max([one["iid"] for one in state["issues"] if one["project"] == project],
                     default=0)
    issue = {"id": len(state["issues"]) + 1, "iid": number, "project": project,
             "title": body["title"], "description": body.get("description") or "",
             "labels": [], "state": "opened",
             "created_at": "2026-01-01T00:%02d:00Z" % (len(state["issues"]) % 60)}
    add_labels(issue, listed(body.get("labels")))
    state["issues"].append(issue)
    answer = shown(issue)
elif name == "@ISSUE_EDIT@":
    issue = issue_at(project, rest[1])
    if issue is None:
        refuse("404 Not found")
    for field in ("title", "description"):
        if field in body:
            issue[field] = body[field]
    if "labels" in body:
        issue["labels"] = []
        add_labels(issue, listed(body["labels"]))
    remove_labels(issue, listed(body.get("remove_labels")))
    add_labels(issue, listed(body.get("add_labels")))
    answer = shown(issue)
elif name == "@ISSUE_STATE@":
    issue = issue_at(project, rest[1])
    if issue is None:
        refuse("404 Not found")
    states = {"close": "closed", "reopen": "opened"}
    if body.get("state_event") not in states:
        refuse("400 Bad request - state_event does not have a valid value")
    issue["state"] = states[body["state_event"]]
    answer = shown(issue)
elif name == "@BOARD_LIST@":
    answer = page_of([{"id": one["id"], "name": one["name"], "lists": one["lists"]}
                      for one in state["boards"] if one["project"] == project], query)
elif name == "@LINK_LIST@":
    issue = issue_at(project, rest[1])
    if issue is None:
        refuse("404 Not found")
    here = [project, issue["iid"]]
    answer = []
    for link in state["links"]:
        if link["source"] == here:
            other, kind = link["target"], link["link_type"]
        elif link["target"] == here:
            other = link["source"]
            kind = "is_blocked_by" if link["link_type"] == "blocks" else link["link_type"]
        else:
            continue
        answer.append(dict(shown(issue_at(*other)), link_type=kind,
                           issue_link_id=link["id"]))
    answered(answer)
elif name == "@LINK_CREATE@":
    source = issue_at(project, rest[1])
    target_project = project_named(str(body.get("target_project_id", "")), asked["host"])
    target = issue_at(target_project, body.get("target_issue_iid")) if target_project else None
    if source is None or target is None:
        refuse("404 Not found")
    kind = body.get("link_type") or "relates_to"
    if kind not in ("relates_to", "blocks", "is_blocked_by"):
        refuse("400 Bad request - link_type does not have a valid value")
    if kind != "relates_to" and state["tier"] != "@PREMIUM@":
        refuse("@BLOCKS_REFUSAL@")
    ends = [[project, source["iid"]], [target_project, target["iid"]]]
    if ends[0] == ends[1]:
        refuse("400 Bad request - an issue cannot be linked to itself")
    if any(sorted([link["source"], link["target"]]) == sorted(ends)
           for link in state["links"]):
        refuse("409 Conflict: Issue(s) already assigned")
    if kind == "is_blocked_by":
        ends, kind = [ends[1], ends[0]], "blocks"
    state["links"].append({"id": len(state["links"]) + 1, "source": ends[0],
                           "target": ends[1], "link_type": kind})
    answer = {"source_issue": shown(issue_at(*ends[0])),
              "target_issue": shown(issue_at(*ends[1])), "link_type": kind}
elif name == "@STATUS_CREATE@":
    if body.get("state") not in ("pending", "running", "success", "failed", "canceled",
                                 "skipped"):
        refuse("400 Bad request - state does not have a valid value")
    author = os.environ.get("@POSTS_AS@") or "@STUB_ACCOUNT@"
    status = {"id": len(state["statuses"]) + 1, "project": project, "sha": rest[1],
              "name": body.get("name") or body.get("context") or "default",
              "status": body["state"], "description": body.get("description"),
              "target_url": body.get("target_url"), "author": author,
              "created_at": "2026-01-01T00:00:%02dZ" % (len(state["statuses"]) % 60)}
    state["statuses"].append(status)
    answer = shown_status(status)
elif name == "@STATUS_LIST@":
    held = [one for one in state["statuses"]
            if one["project"] == project and one["sha"] == rest[2]]
    if query.get("name"):
        held = [one for one in held if one["name"] == query["name"]]
    held.sort(key=lambda one: one["id"], reverse=True)
    if query.get("all") != "true":
        newest = {}
        for one in held:
            newest.setdefault(one["name"], one["id"])
        held = [one for one in held if newest[one["name"]] == one["id"]]
    answer = [shown_status(one) for one in page_of(held, query)]
else:
    held = [one for one in state["members"] if one["project"] == project
            and (name == "@MEMBER_LIST@" or not one["inherited"])]
    users = listed(query.get("user_ids"))
    answer = [{"id": user_id(one["username"]), "username": one["username"],
               "access_level": one["access_level"], "state": "active"} for one in held]
    answer = page_of([one for one in answer if not users or str(one["id"]) in users],
                     query)

save()
if not silent:
    print(json.dumps(answer))
'''

#: Each placeholder in `FAKE_GLAB` and the value written in its place.
_FAKE_GLAB_NAMES = {
    "@LEDGER@": GLAB_LEDGER_VARIABLE,
    "@FAIL@": GLAB_FAIL_VARIABLE,
    "@SILENT@": GLAB_SILENT_VARIABLE,
    "@SLEEP@": GLAB_SLEEP_VARIABLE,
    "@SEPARATOR@": TRACKER_REFUSAL_SEPARATOR,
    "@UNREADABLE_PAGE@": GLAB_UNREADABLE_PAGE_VARIABLE,
    "@POSTS_AS@": GLAB_POSTS_AS_VARIABLE,
    "@STUB_ACCOUNT@": GLAB_STUB_ACCOUNT,
    "@TOLD_TO_REFUSE@": GLAB_TOLD_TO_REFUSE,
    "@BLOCKS_REFUSAL@": GLAB_FREE_REFUSES_BLOCKING,
    "@REFUSES_HOSTNAME@": GLAB_REFUSES_HOSTNAME,
    "@HOSTNAME_REFUSES@": repr(GLAB_HOSTNAME_REFUSES),
    "@MOST_PER_PAGE@": str(GITLAB_MOST_PER_PAGE),
    "@SCOPE@": GITLAB_SCOPE_SEPARATOR,
    "@PREMIUM@": GITLAB_PREMIUM,
    "@ADDRESS@": GLAB_ISSUE_ADDRESS,
    "@FIRST_USER_ID@": str(GLAB_FIRST_USER_ID),
    "@PROJECT_READ@": GLAB_PROJECT_READ,
    "@ISSUE_LIST@": GLAB_ISSUE_LIST,
    "@ISSUE_SEARCH@": GLAB_ISSUE_SEARCH,
    "@ISSUE_READ@": GLAB_ISSUE_READ,
    "@ISSUE_CREATE@": GLAB_ISSUE_CREATE,
    "@ISSUE_EDIT@": GLAB_ISSUE_EDIT,
    "@LINK_LIST@": GLAB_LINK_LIST,
    "@LINK_CREATE@": GLAB_LINK_CREATE,
    "@STATUS_CREATE@": GLAB_STATUS_CREATE,
    "@STATUS_LIST@": GLAB_STATUS_LIST,
    "@MEMBER_LIST@": GLAB_MEMBER_LIST,
    "@DIRECT_MEMBER_LIST@": GLAB_DIRECT_MEMBER_LIST,
    "@USER_READ@": GLAB_USER_READ,
    "@BOARD_LIST@": GLAB_BOARD_LIST,
    "@ISSUE_STATE@": GLAB_ISSUE_STATE,
    "@UNANSWERED@": GLAB_UNANSWERED,
}


def fake_glab_text() -> str:
    """The fake `glab`'s program, every placeholder written in."""
    text = FAKE_GLAB
    for placeholder, value in _FAKE_GLAB_NAMES.items():
        text = text.replace(placeholder, value)
    left = re.findall(r"@[A-Z_]+@", text)
    assert not left, f"placeholders the fake glab was not given a value for: {left}"
    return text


def empty_glab_state(*, tier: str = GITLAB_FREE, projects: Sequence[str] = (),
                     root: str = "", servers: dict | None = None) -> dict:
    """What the fake `glab` holds before anything is asked of it: the project
    the target's remote names, each of `projects` and each project `servers`
    places on another server, and nothing in them; its pages served beneath
    `root`."""
    servers = dict(servers or {})
    held = [GLAB_REMOTE_PROJECT]
    for one in [*projects, *servers]:
        if one not in held:
            held.append(one)
    return {
        "tier": tier, "host": GLAB_HOST, "remote_project": GLAB_REMOTE_PROJECT,
        # The path the fake's GitLab serves its web pages beneath, "" at the
        # root of its server, and each project another GitLab holds, by the
        # server that GitLab is on.
        "root": root, "servers": servers,
        "projects": {path: GLAB_FIRST_PROJECT_ID + index for index, path in enumerate(held)},
        "issues": [], "links": [], "statuses": [], "members": [],
        # Each project's issue boards, each with its lists by label.
        "boards": [],
        # Each user's id by name, given the first time the fake names one.
        "users": {},
        # One entry per request of any kind, in order, whatever it answered.
        "invocations": [],
        # How many times each named call has already been refused, and how many
        # it was answered before a refusal that spares some of them started.
        "refusals": {}, "spared": {},
    }


def fake_glab(tmp_path: Path, *, tier: str = GITLAB_FREE, projects: Sequence[str] = (),
              environ: dict | None = None, root: str = "",
              servers: dict | None = None) -> tuple[dict, Path]:
    """The fake `glab` written under `tmp_path`, an environment naming it, and its ledger.

    The environment is `environ` (this process's where None) with the fake
    named in `launching.GLAB_COMMAND_VARIABLE` and the ledger in
    `GLAB_LEDGER_VARIABLE`, and the fake `ssh` named as `fake_ssh` names it,
    so a pass whose server comes from an SSH push address asks the fake.
    `root` is the path its GitLab serves its web pages beneath, "" at the
    root of its server; `servers` places a project on another server, held
    by another GitLab at the root of that server.
    """
    directory = tmp_path / "fake-glab"
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / "glab.py"
    program.write_text(fake_glab_text(), encoding="utf-8")
    ledger = tmp_path / "glab-ledger.json"
    ledger.write_text(json.dumps(empty_glab_state(tier=tier, projects=projects, root=root,
                                                  servers=servers)),
                      encoding="utf-8")
    environment, _ = fake_ssh(tmp_path, environ=environ)
    environment.update(fake_glab_overrides(program, ledger))
    return environment, ledger


def fake_glab_overrides(program: Path, ledger: Path) -> dict:
    """What `fake_glab` puts into the environment it hands back for the fake `glab`."""
    return {launching.GLAB_COMMAND_VARIABLE: interpreter_command(program),
            GLAB_LEDGER_VARIABLE: str(ledger)}


#: The names a process driving the fake `glab` needs in its environment: the
#: fake `glab`'s and the fake `ssh`'s.
FAKE_GLAB_ENVIRONMENT = (*fake_glab_overrides(Path("glab.py"), Path("ledger")),
                         *FAKE_SSH_ENVIRONMENT)


def glab_environment(environment: dict):
    """This process's environment carrying the fake `glab`'s names, for a job
    the harness runs in this process through the tracker seam."""
    return tracker_environment(environment, FAKE_GLAB_ENVIRONMENT)


def glab_ledger(ledger: Path) -> dict:
    """Everything the fake `glab` holds and was asked, as it holds it now."""
    return json.loads(ledger.read_text(encoding="utf-8"))


def rewrite_glab_ledger(ledger: Path, change) -> None:
    """Change what the fake `glab` holds between calls: `change` is handed the
    state and edits it in place."""
    state = glab_ledger(ledger)
    change(state)
    ledger.write_text(json.dumps(state), encoding="utf-8")


def glab_requests(ledger: Path, call: str | None = None) -> list[dict]:
    """Every request the fake `glab` was made, in order, optionally of one call:
    each its name, argv, host, method, endpoint and body."""
    return [one for one in glab_ledger(ledger)["invocations"]
            if call is None or one["call"] == call]


def glab_issues(ledger: Path, project: str | None = None) -> list[dict]:
    """The issues the fake `glab` holds, in the order they were made."""
    return [one for one in glab_ledger(ledger)["issues"]
            if project is None or one["project"] == project]


def glab_issue(ledger: Path, iid: int, project: str = GLAB_REMOTE_PROJECT) -> dict:
    """One issue the fake `glab` holds, by its number in its project."""
    (found,) = [one for one in glab_issues(ledger, project) if one["iid"] == iid]
    return found


def glab_issue_address(iid: int, project: str = GLAB_REMOTE_PROJECT, *,
                       server: str = GLAB_HOST, root: str = "") -> str:
    """The address the fake `glab` gives an issue: on its own server where
    `server` is not named, beneath `root` where its GitLab is under a sub-path."""
    return GLAB_ISSUE_ADDRESS % (server + root, project, iid)


def seed_glab_issues(ledger: Path, descriptions: Sequence[str], *,
                     labels: Sequence[str] = (), state: str = "opened",
                     project: str = GLAB_REMOTE_PROJECT) -> list[int]:
    """Give the fake `glab` one issue per description, as though somebody had
    filed them, in one rewrite of its ledger, and answer their numbers."""
    made: list[int] = []

    def give(held: dict) -> None:
        for description in descriptions:
            number = 1 + max([one["iid"] for one in held["issues"]
                              if one["project"] == project], default=0)
            held["issues"].append({
                "id": len(held["issues"]) + 1, "iid": number, "project": project,
                "title": f"an issue seeded as number {number}",
                "description": description, "labels": list(labels), "state": state,
                "created_at": "2025-12-31T00:00:00Z"})
            made.append(number)

    rewrite_glab_ledger(ledger, give)
    return made


def seed_glab_issue(ledger: Path, *, description: str = "", labels: Sequence[str] = (),
                    state: str = "opened", project: str = GLAB_REMOTE_PROJECT) -> int:
    """Give the fake `glab` one issue, and answer its number in its project."""
    (number,) = seed_glab_issues(ledger, [description], labels=labels, state=state,
                                 project=project)
    return number


def seed_glab_status(ledger: Path, sha: str, *, name: str, author: str, description: str,
                     state: str = "success", project: str = GLAB_REMOTE_PROJECT) -> None:
    """Give the fake `glab` a commit status, as though `author` had posted it,
    later than every status it already holds."""
    def give(held: dict) -> None:
        held["statuses"].append({
            "id": len(held["statuses"]) + 1, "project": project, "sha": sha,
            "name": name, "status": state, "description": description,
            "target_url": None, "author": author,
            "created_at": "2025-12-31T00:00:00Z"})
    rewrite_glab_ledger(ledger, give)


def seed_glab_board(ledger: Path, labels: Sequence[str], *,
                    project: str = GLAB_REMOTE_PROJECT) -> None:
    """Give the fake `glab`'s `project` one more issue board, holding one list
    for each of `labels`, in order."""
    def give(held: dict) -> None:
        number = len(held["boards"]) + 1
        held["boards"].append({
            "project": project, "id": number, "name": f"board {number}",
            "lists": [{"id": number * 100 + index, "position": index,
                       "label": {"id": number * 1000 + index, "name": label}}
                      for index, label in enumerate(labels)]})
    rewrite_glab_ledger(ledger, give)


def gitlab_scoped(scope: str, value: str) -> str:
    """The scoped label for `value` under `scope`, written as GitLab writes one."""
    return f"{scope}{GITLAB_SCOPE_SEPARATOR}{value}"


def gitlab_setting(name: str) -> str:
    """One setting of the GitLab adapter a test drives by name.

    Resolved against the adapter's declaration, so a setting renamed or
    dropped there fails while the module naming it is collected, naming it,
    rather than becoming an override that quietly overrides nothing.
    """
    declared = _gitlab_adapter().ADAPTER.declared()
    assert name in declared, (
        f"the GitLab adapter declares no {name!r}; it declares {declared}")
    return name


def seed_glab_member(ledger: Path, username: str, role: str, *,
                     project: str = GLAB_REMOTE_PROJECT, inherited: bool = False) -> None:
    """Make `username` a member of the fake's `project` at `role`, a role named
    as the GitLab adapter's configuration names one and given the access level
    the adapter's own table of GitLab's roles gives it; an inherited member is
    answered only by the member list that includes inherited ones."""
    import gitlab_tracker

    level = gitlab_tracker.ROLES[role]
    rewrite_glab_ledger(ledger, lambda held: held["members"].append(
        {"project": project, "username": username, "access_level": level,
         "inherited": inherited}))
