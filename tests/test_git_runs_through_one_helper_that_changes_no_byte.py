"""Every module of the harness runs git through one helper, and the helper
changes no byte on the way in or out.

story-284. The fresh-clone check carried a story's uncommitted changes into
its clone as a patch it read from git and wrote back to git as text, and
Python rewrote line endings on both legs: reading turned every Windows line
ending, and every carriage return on its own, into a Unix one on every
system, and writing on Windows turned every Unix one into a Windows one. Each
module that ran git had its own small copy of that text-mode reading. The
story gave the harness `orchestration/git_process.py`, the one module that
starts git, and moved every module onto it.

This module holds what that helper promises and the rule that it is the only
one:

- what git writes comes back as the bytes it wrote, or as text in which no
  line ending is translated, whether the command was waited on or bounded
  against a remote;
- what a caller hands git reaches git as exactly the bytes given, or as the
  UTF-8 bytes of the text given, a surrogate-escaped byte going back out as
  the byte it came from. Writing through a text-mode pipe changes those bytes
  on Windows alone, so the round trip proves it there; here the call the
  helper makes is watched instead, for the text mode that would change them;
- a report of what git said can be appended to a run's records and printed
  whatever bytes git wrote, through the coordinator's waited-on and bounded
  routes alike;
- a git that cannot be started is the system's error to the caller, as each
  caller's own call made it; and
- no other Python program of the harness's source starts git itself, held by
  a scan of every program in `orchestration/`, `scripts/` and `hooks/`, with
  each route a start can take planted in a source and reported by the same
  scan, the helper's own starts reported once it is read without its
  exemption, and a source running git through the helper reported for
  nothing until git reaches a start of its own.

Every repository here is built by the suite's own fixtures and its own git
calls, never through the helper under test, so a fault in the helper cannot
hide inside the fixture that tests it. The suite turns git's line-ending
conversion off for every git it starts, so the bytes a test writes are the
bytes git stores.
"""
from __future__ import annotations

import ast
import io
import subprocess
from pathlib import Path, PurePosixPath

import pytest

import conftest
import git_process
import git_words
import launching
import machine_load
import process_tree
import story_coordinator
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    HOOKS,
    ORCHESTRATION,
    SCRIPTS,
    shipped_modules,
)

#: Every kind of byte a text-mode pipe changes, in one value: Windows line
#: endings, Unix ones, a carriage return on its own, bytes that are not
#: UTF-8, a NUL, and a carriage return as the very last byte.
AWKWARD = (b"windows\r\nunix\nalone\rin a line\r\n"
           b"not utf-8: \xff\xfe\x80\nnul: \x00\nlast\r")

#: Where the fixture commits those bytes, relative to the repository root.
AWKWARD_PATH = "awkward.bin"

#: The longest bound the coordinator gives a command sent to a remote. A
#: bounded command here is local and answers at once; it is handed the
#: harness's own longest bound so the bound is never the question.
BOUND = story_coordinator.PUSH_TIMEOUT_SECONDS

#: The keywords that make the subprocess module read and write a pipe as
#: text, translating line endings on the way.
TEXT_MODE = ("text", "universal_newlines", "encoding", "errors")


@pytest.fixture
def committed(target_root: Path) -> str:
    """The suite's sample target with `AWKWARD` committed, answering the
    revision that names the committed bytes."""
    (target_root / AWKWARD_PATH).write_bytes(AWKWARD)
    conftest.commit_setup(target_root, "bytes a text-mode pipe would change")
    return f"HEAD:{AWKWARD_PATH}"


def stored(root: Path, name: str) -> bytes:
    """The bytes of the object `name`, read by the suite's own git call."""
    return subprocess.run(["git", "-C", str(root), "cat-file", "blob", name],
                          capture_output=True, check=True).stdout


def bounded(argv: list[str]) -> git_process.Bounded:
    """`argv` run through the helper's bounded form under `BOUND`.

    The command must have answered before anything can be asked of what it
    said, so an expiry is reported as the precondition it is.
    """
    answer = git_process.bounded(argv, bound=BOUND)
    if answer.timed_out:
        machine_load.inconclusive(
            f"a local git command was still running at the {BOUND}s bound the "
            f"harness gives a push, and it had to answer before anything could "
            f"be asked of what it wrote")
    return answer


# --------------------------------------------------------------------------
# What git writes comes back as it wrote it
# --------------------------------------------------------------------------


def test_what_git_writes_comes_back_as_the_bytes_it_wrote(target_root, committed):
    answer = git_process.git(target_root, "cat-file", "blob", committed,
                             as_bytes=True)

    assert answer.returncode == 0
    assert answer.stdout == AWKWARD


def test_what_git_writes_comes_back_as_text_with_no_line_ending_translated(
    target_root, committed,
):
    """Both treatments of a byte that is not UTF-8, and neither touches a line
    ending: replaced, the text is the bytes decoded with replacement; kept,
    it encodes back to exactly the bytes git wrote."""
    replaced = git_process.git(target_root, "cat-file", "blob", committed)
    kept = git_process.git(target_root, "cat-file", "blob", committed,
                           errors="surrogateescape")

    assert replaced.stdout == AWKWARD.decode("utf-8", errors="replace")
    assert kept.stdout.encode("utf-8", errors="surrogateescape") == AWKWARD


def test_the_coordinator_reads_git_keeping_every_byte_and_every_line_ending(
    target_root, committed,
):
    """The coordinator's own name for its calls into the helper keeps a byte
    that is not UTF-8, so a name it reads points at the file it named."""
    answer = story_coordinator._git(target_root, "cat-file", "blob", committed)

    assert answer.stdout.encode("utf-8", errors="surrogateescape") == AWKWARD


def test_a_bounded_command_hands_back_text_with_no_line_ending_translated(
    target_root, committed,
):
    answer = bounded(git_process.command(target_root, "cat-file", "blob",
                                         committed))

    assert answer.returncode == 0
    assert answer.stdout == AWKWARD.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------
# What a caller hands git reaches it as given
# --------------------------------------------------------------------------


@pytest.mark.parametrize("given", [
    pytest.param(AWKWARD, id="bytes"),
    pytest.param(AWKWARD.decode("utf-8", errors="surrogateescape"),
                 id="text carrying a surrogate-escaped byte"),
])
def test_what_a_caller_hands_git_reaches_it_as_exactly_those_bytes(
    target_root, given,
):
    """Git stores what it was handed, and the suite reads the stored object
    back by its own call."""
    written = git_process.git(target_root, "hash-object", "-w", "--stdin",
                              input=given)

    assert written.returncode == 0, written.stderr
    assert stored(target_root, written.stdout.strip()) == AWKWARD


def text_mode(options: dict) -> list[str]:
    """The text-mode keywords a call to the subprocess module was given."""
    return [keyword for keyword in TEXT_MODE if options.get(keyword)]


def test_the_helper_starts_git_through_no_text_mode_pipe(target_root, monkeypatch):
    """The half of the round trip above that only Windows can observe, watched
    here at the call the helper makes.

    A text-mode pipe turns every line feed git is handed into a carriage
    return and a line feed on Windows and nowhere else, so on this system the
    round trip passes either way. What can be seen here is the call itself:
    git's input is handed over as bytes, and neither that call nor one reading
    git's output asks for text mode. "Asks for no text mode" is an absence, so
    the same spy records a call that does ask for it, made beside the helper's,
    and the same reading reports it.
    """
    calls: list[dict] = []
    original = subprocess.run

    def spy(args, *rest, **options):
        calls.append(options)
        return original(args, *rest, **options)

    monkeypatch.setattr(subprocess, "run", spy)
    git_process.git(target_root, "hash-object", "--stdin",
                    input=AWKWARD.decode("utf-8", errors="surrogateescape"))
    git_process.git(target_root, "status", "--porcelain")
    subprocess.run(["git", "-C", str(target_root), "status"],
                   capture_output=True, text=True)

    *through_the_helper, control = calls
    assert len(through_the_helper) == 2, calls
    assert through_the_helper[0]["input"] == AWKWARD
    for options in through_the_helper:
        assert text_mode(options) == [], options
    assert text_mode(control), control


def test_a_git_that_cannot_be_started_is_the_systems_error_to_the_caller(
    target_root, tmp_path, monkeypatch,
):
    """Each caller decides what an unstartable git means, as it always has,
    because the helper hands it the system's error: a waited-on command
    raises it, and a bounded one, which raises on nothing, answers it."""
    nowhere = tmp_path / "a-directory-holding-no-programs"
    nowhere.mkdir()
    monkeypatch.setenv("PATH", str(nowhere))

    with pytest.raises(OSError):
        git_process.git(target_root, "status")
    answer = git_process.bounded(git_process.command(target_root, "status"),
                                 bound=BOUND)
    assert answer.returncode is None
    assert answer.spawn_problem


# --------------------------------------------------------------------------
# A report of what git said is always writable
# --------------------------------------------------------------------------


#: The git alias the fixture below defines, and what it writes before the
#: bytes that are not UTF-8.
SPEAKING = "say-what-is-not-utf8"
SAID = "git could not go on:"


@pytest.fixture
def speaking(target_root: Path) -> Path:
    """A repository holding a git command that fails writing bytes that are
    not UTF-8 to its error stream.

    An alias run through git's own shell, so the bytes come from `printf` on
    every system rather than from how one system hands a program its
    arguments.
    """
    subprocess.run(
        ["git", "-C", str(target_root), "config", f"alias.{SPEAKING}",
         f"!printf '{SAID} \\377\\376\\n' >&2; exit 1"],
        check=True)
    return target_root


def test_a_report_of_what_git_said_can_be_recorded_and_printed_whatever_it_wrote(
    speaking, tmp_path,
):
    """Through both of the coordinator's routes: a command it waits on, whose
    ordinary output it keeps byte for byte, and a command it bounds against a
    remote."""
    raw = subprocess.run(["git", "-C", str(speaking), SPEAKING],
                         capture_output=True)
    # The fixture is hostile: what git wrote cannot be read as UTF-8, so a
    # report that kept it would carry a byte no file or terminal takes.
    assert raw.returncode != 0
    with pytest.raises(UnicodeDecodeError):
        raw.stderr.decode("utf-8")

    waited = story_coordinator._git(speaking, SPEAKING)
    remote = story_coordinator._bounded_remote(
        git_process.command(speaking, SPEAKING), act=SPEAKING, bound=BOUND)
    if remote.timed_out:
        machine_load.inconclusive(
            f"a local git command was still running at the {BOUND}s bound, and "
            f"it had to answer before anything could be asked of its report")
    reports = [git_words.said(waited, "git said nothing"),
               story_coordinator._remote_detail(remote)]

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict")
    for report in reports:
        assert SAID in report, report
        story_coordinator.append_event(run_dir, report)
        print(report, file=printed)
    printed.flush()

    log = (run_dir / "events.log").read_text(encoding="utf-8")
    for report in reports:
        assert report in log


# --------------------------------------------------------------------------
# No other program of the harness starts git
# --------------------------------------------------------------------------


#: The program the helper starts, as the helper declares it.
PROGRAM = git_process.GIT

#: The helper, the one module of the harness's source that may start git.
HELPER = Path(git_process.__file__).resolve()

#: The calls that start a process, by the module each is called through:
#: the subprocess module's, the operating system's own, asyncio's, and the
#: harness's start of a process tree and its one bounded run, which a command
#: sent to a remote is run through.
STARTS = {
    "subprocess": frozenset({"run", "Popen", "call", "check_call",
                             "check_output", "getoutput", "getstatusoutput"}),
    "os": frozenset({"system", "popen", "execl", "execle", "execlp", "execlpe",
                     "execv", "execve", "execvp", "execvpe", "spawnl",
                     "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve",
                     "spawnvp", "spawnvpe", "posix_spawn", "posix_spawnp"}),
    "asyncio": frozenset({"create_subprocess_exec",
                          "create_subprocess_shell"}),
    process_tree.__name__: frozenset({process_tree.start.__name__,
                                      process_tree.run_bounded.__name__}),
}

#: The modules whose starts may name the program in any positional argument:
#: the operating system's own take a mode, a path and an argument list in
#: different places.
ANY_POSITION = frozenset({"os"})

#: The keyword a subprocess start may be handed its argument list by.
ARGUMENT_LIST = "args"

#: The keyword a start is handed its environment by.
ENVIRONMENT = "env"

#: The environment the harness gives a command sent to a remote, which no
#: program but git is started with.
REMOTE_ENVIRONMENT = (launching.__name__,
                      launching.remote_git_environment.__name__)

#: The calls whose answer is the argument list they are handed.
PASSING_THROUGH = frozenset({"list", "tuple"})

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def names_the_program(word: str) -> bool:
    """Whether `word`, the first word of a command, names git by any path."""
    name = PurePosixPath(word.replace("\\", "/")).name
    return name.removesuffix(".exe") == PROGRAM


def _assignment(node: ast.AST) -> tuple[list[str], ast.expr | None]:
    """The names `node` binds by assignment, and the value it binds them to."""
    if isinstance(node, ast.Assign):
        return ([target.id for target in node.targets
                 if isinstance(target, ast.Name)], node.value)
    if (isinstance(node, ast.AnnAssign) and node.value is not None
            and isinstance(node.target, ast.Name)):
        return [node.target.id], node.value
    if isinstance(node, ast.NamedExpr):
        return [node.target.id], node.value
    return [], None


def _parameters(function: ast.AST) -> tuple[list[str], set[str]]:
    """A function's positional parameters in order, and all of its parameters."""
    arguments = function.args
    positional = [one.arg for one in arguments.posonlyargs + arguments.args]
    every = set(positional) | {one.arg for one in arguments.kwonlyargs}
    every |= {one.arg for one in (arguments.vararg, arguments.kwarg) if one}
    return positional, every


class _Source:
    """One module's source, read for every place it starts git.

    A start is a call `STARTS` names. Its command is git where it is an
    argument list whose first word is git, a command line whose first word
    is, or anything the module binds to one or answers one from: a name
    assigned one, a list spreading one, a function of the module returning
    one, the helper's own constant or argument list. A function of the module
    that hands a start its own parameter as the command is a start of its own
    for that parameter, so a call handing it git is reported however many
    wrappers deep. A start given the environment a remote git command runs in
    is reported whatever its command, since nothing but git is started with
    it.
    """

    def __init__(self, source: str, helper_answers: frozenset[str]):
        self.tree = ast.parse(source)
        self.helper_answers = helper_answers
        self.modules: dict[str, str] = {}
        self.imported: dict[str, tuple[str, str]] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    self.modules[alias.asname or top] = (
                        alias.name if alias.asname else top)
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    self.imported[alias.asname or alias.name] = (
                        node.module, alias.name)
        self.scope: dict[ast.AST, ast.AST] = {}
        self._enclose(self.tree, self.tree)
        self.functions = {node.name: node for node in ast.walk(self.tree)
                          if isinstance(node, FUNCTIONS)}
        self.bindings: dict[ast.AST, dict[str, list[ast.expr]]] = {}
        for node in ast.walk(self.tree):
            names, value = _assignment(node)
            if value is not None:
                where = self.bindings.setdefault(self.scope[node], {})
                for name in names:
                    where.setdefault(name, []).append(value)
        self.calls = [node for node in ast.walk(self.tree)
                      if isinstance(node, ast.Call)]
        self.answering: set[str] = set()
        self.spawners: dict[str, set[str]] = {}
        self._settle()

    def _enclose(self, node: ast.AST, scope: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            self.scope[child] = scope
            self._enclose(child, child if isinstance(child, FUNCTIONS) else scope)

    def _settle(self) -> None:
        """Grow the functions answering git and the functions starting their
        parameters until neither grows."""
        while True:
            answering = {
                name for name, function in self.functions.items()
                if any(isinstance(node, ast.Return) and node.value is not None
                       and self.is_command(node.value, function)
                       for node in ast.walk(function))}
            grown = not answering <= self.answering
            self.answering |= answering
            for call in self.calls:
                function = self.scope[call]
                if not isinstance(function, FUNCTIONS):
                    continue
                for command in self.commands_of(call):
                    carried = (self.carried(command, function)
                               - self.spawners.get(function.name, set()))
                    if carried:
                        self.spawners.setdefault(function.name, set()).update(
                            carried)
                        grown = True
            if not grown:
                return

    def bound(self, name: str, scope: ast.AST) -> list[ast.expr]:
        local = self.bindings.get(scope, {})
        if name in local:
            return local[name]
        return self.bindings.get(self.tree, {}).get(name, [])

    def _from_helper(self, name: str) -> bool:
        value = getattr(git_process, name, None)
        return isinstance(value, str) and names_the_program(value)

    def is_program(self, expr: ast.AST, scope: ast.AST,
                   seen: frozenset = frozenset()) -> bool:
        """Whether `expr` is git's name."""
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            return names_the_program(expr.value)
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            return (self.modules.get(expr.value.id) == git_process.__name__
                    and self._from_helper(expr.attr))
        if isinstance(expr, ast.Name) and expr.id not in seen:
            if expr.id in self.imported:
                module, name = self.imported[expr.id]
                return module == git_process.__name__ and self._from_helper(name)
            return any(self.is_program(value, scope, seen | {expr.id})
                       for value in self.bound(expr.id, scope))
        return False

    def is_command(self, expr: ast.AST, scope: ast.AST,
                   seen: frozenset = frozenset()) -> bool:
        """Whether `expr` is a command that runs git."""
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            words = expr.value.split()
            return bool(words) and names_the_program(words[0])
        if isinstance(expr, ast.JoinedStr):
            first = expr.values[0] if expr.values else None
            return self.is_command(first, scope, seen) if isinstance(
                first, ast.Constant) else False
        if isinstance(expr, (ast.List, ast.Tuple)):
            if not expr.elts:
                return False
            first = expr.elts[0]
            if isinstance(first, ast.Starred):
                return self.is_command(first.value, scope, seen)
            return self.is_program(first, scope, seen)
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            return self.is_command(expr.left, scope, seen)
        if isinstance(expr, ast.IfExp):
            return (self.is_command(expr.body, scope, seen)
                    or self.is_command(expr.orelse, scope, seen))
        if isinstance(expr, ast.Call):
            func = expr.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                return (self.modules.get(func.value.id) == git_process.__name__
                        and func.attr in self.helper_answers)
            if not isinstance(func, ast.Name):
                return False
            if func.id in PASSING_THROUGH and expr.args:
                return self.is_command(expr.args[0], scope, seen)
            if func.id in self.imported:
                module, name = self.imported[func.id]
                return (module == git_process.__name__
                        and name in self.helper_answers)
            return func.id in self.answering
        if isinstance(expr, ast.Name) and expr.id not in seen:
            return self.is_program(expr, scope, seen) or any(
                self.is_command(value, scope, seen | {expr.id})
                for value in self.bound(expr.id, scope))
        return False

    def carried(self, expr: ast.AST, function: ast.AST,
                seen: frozenset = frozenset()) -> set[str]:
        """The parameters of `function` that `expr` hands on as a command."""
        _, parameters = _parameters(function)
        if isinstance(expr, ast.Name):
            if expr.id in seen:
                return set()
            found = {expr.id} if expr.id in parameters else set()
            for value in self.bindings.get(function, {}).get(expr.id, []):
                found |= self.carried(value, function, seen | {expr.id})
            return found
        if (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name)
                and expr.func.id in PASSING_THROUGH and expr.args):
            return self.carried(expr.args[0], function, seen)
        if isinstance(expr, (ast.List, ast.Tuple)) and expr.elts:
            first = expr.elts[0]
            return self.carried(
                first.value if isinstance(first, ast.Starred) else first,
                function, seen)
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            return self.carried(expr.left, function, seen)
        if isinstance(expr, ast.IfExp):
            return (self.carried(expr.body, function, seen)
                    | self.carried(expr.orelse, function, seen))
        return set()

    def started_through(self, call: ast.Call) -> str | None:
        """The module `call` starts a process through, or None."""
        func = call.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            module = self.modules.get(func.value.id)
            if module in STARTS and func.attr in STARTS[module]:
                return module
        if isinstance(func, ast.Name) and func.id in self.imported:
            module, name = self.imported[func.id]
            if module in STARTS and name in STARTS[module]:
                return module
        return None

    def commands_of(self, call: ast.Call) -> list[ast.expr]:
        """What `call` hands a start as the command: a start's own argument
        list, or what it hands a function of the module in the place that
        function starts."""
        module = self.started_through(call)
        if module is not None:
            positional = (list(call.args) if module in ANY_POSITION
                          else list(call.args[:1]))
            return positional + [keyword.value for keyword in call.keywords
                                 if keyword.arg == ARGUMENT_LIST]
        if not (isinstance(call.func, ast.Name)
                and call.func.id in self.spawners
                and call.func.id in self.functions):
            return []
        positional, _ = _parameters(self.functions[call.func.id])
        found = []
        for name in self.spawners[call.func.id]:
            if name in positional and positional.index(name) < len(call.args):
                found.append(call.args[positional.index(name)])
            found += [keyword.value for keyword in call.keywords
                      if keyword.arg == name]
        return found

    def _remote_environment(self, expr: ast.AST, scope: ast.AST,
                            seen: frozenset = frozenset()) -> bool:
        """Whether `expr` is the environment a remote git command runs in."""
        if isinstance(expr, ast.Name):
            return expr.id not in seen and any(
                self._remote_environment(value, scope, seen | {expr.id})
                for value in self.bound(expr.id, scope))
        if not isinstance(expr, ast.Call):
            return False
        func = expr.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            return (self.modules.get(func.value.id), func.attr) == REMOTE_ENVIRONMENT
        if isinstance(func, ast.Name):
            return self.imported.get(func.id) == REMOTE_ENVIRONMENT
        return False

    def starts(self) -> list[str]:
        found = []
        for call in self.calls:
            scope = self.scope[call]
            if any(self.is_command(command, scope)
                   for command in self.commands_of(call)):
                found.append(f"line {call.lineno}: {ast.unparse(call)}")
            elif self.started_through(call) and any(
                    self._remote_environment(keyword.value, scope)
                    for keyword in call.keywords if keyword.arg == ENVIRONMENT):
                found.append(f"line {call.lineno}: {ast.unparse(call)}, "
                             f"in the environment a remote git command runs in")
        return found


#: The functions of the helper that answer an argument list starting git,
#: read off the helper's own source, so a module starting one of them itself
#: is reported.
HELPER_ANSWERS = frozenset(
    _Source(HELPER.read_text(encoding="utf-8"), frozenset()).answering)


def git_starts(source: str) -> list[str]:
    """Every place in `source` that starts git itself, as the code it is and
    the line it is on."""
    return _Source(source, HELPER_ANSWERS).starts()


def shown(path: Path) -> str:
    """`path` as a report names it: from the harness root, or by its own name
    where it lies outside the harness, as a planted module does."""
    try:
        return path.relative_to(HARNESS_ROOT).as_posix()
    except ValueError:
        return path.name


def problems_outside_the_helper(modules) -> list[str]:
    """Every start of git in a module of `modules` that is not the helper."""
    return [f"{shown(path)} {start}"
            for path in modules if path.resolve() != HELPER
            for start in git_starts(path.read_text(encoding="utf-8"))]


def test_no_program_of_the_harness_but_the_helper_starts_git():
    """The rule the architecture standard states, over every Python program
    of the harness's source: git is started by the helper and by no other
    module, whether the command is waited on or bounded against a remote.
    The controls below show the same scan reporting each route a start can
    take, and the helper's own starts once it is read as any other module."""
    covered = shipped_modules()
    # The scan has something to read in each place the rule names, the
    # extensionless scripts among them, and the helper it exempts is one.
    for directory in (ORCHESTRATION, SCRIPTS, HOOKS):
        assert any(path.parent == directory for path in covered), directory
    assert HELPER in {path.resolve() for path in covered}

    assert problems_outside_the_helper(covered) == []


def test_the_helper_starts_git_and_only_its_exemption_keeps_it_from_the_report():
    """The control on the exemption: the helper's own starts, waited on and
    bounded alike, are what the scan reports once the helper is read as any
    other module, and the exemption, by its path alone, is what keeps them
    out of the report above."""
    own = git_starts(HELPER.read_text(encoding="utf-8"))
    tree_start = f"{process_tree.__name__}.{process_tree.run_bounded.__name__}("

    assert any(tree_start in start for start in own), own
    assert any(tree_start not in start for start in own), own
    assert problems_outside_the_helper([HELPER]) == []


#: Each route a module could take to start git itself, planted in a source.
#: `<git>` stands for the program the helper starts and `<helper>` for the
#: helper's module, each put in by `planted`.
PLANTED_STARTS = {
    "a wrapper of its own reading git through a text-mode pipe": (
        "import subprocess\n\n\n"
        "def _git(root, *args):\n"
        "    return subprocess.run([\"<git>\", \"-C\", str(root), *args],\n"
        "                          capture_output=True, text=True)\n"),
    "git's bytes read at module level": (
        "import subprocess\n\n"
        "HEAD = subprocess.check_output([\"<git>\", \"rev-parse\", \"HEAD\"])\n"),
    "a command line handed to a shell": (
        "import os\n\nos.system(\"<git> fetch --quiet\")\n"),
    "a command line formatted for a shell": (
        "import subprocess\n\n\n"
        "def status(root):\n"
        "    return subprocess.run(f\"<git> -C {root} status\", shell=True)\n"),
    "an argument list bound to a name and spread into another": (
        "import subprocess\n\n\n"
        "def add(root, paths):\n"
        "    argv = [\"<git>\", \"-C\", str(root)]\n"
        "    return subprocess.run([*argv, \"add\", \"--\", *paths])\n"),
    "the program held in a constant of the module": (
        "import subprocess\n\nBINARY = \"<git>\"\n\n\n"
        "def status():\n"
        "    return subprocess.Popen([BINARY, \"status\"])\n"),
    "the program held in the helper's own constant": (
        "import subprocess\nimport <helper>\n\n"
        "subprocess.call([<helper>.GIT, \"status\"])\n"),
    "the helper's argument list started directly": (
        "import subprocess\nimport <helper>\n\n\n"
        "def status(root):\n"
        "    return subprocess.run(<helper>.command(root, \"status\"), text=True)\n"),
    "a start imported under a name of its own": (
        "from subprocess import run as spawn\n\nspawn([\"<git>\", \"log\"])\n"),
    "the subprocess module imported under a name of its own": (
        "import subprocess as sp\n\nsp.call([\"<git>\", \"gc\"])\n"),
    "the argument list handed by keyword": (
        "import subprocess\n\nsubprocess.run(args=[\"<git>\", \"status\"])\n"),
    "an argument list a function of the module builds": (
        "import subprocess\n\n\n"
        "def _argv(root, *args):\n"
        "    return [\"<git>\", \"-C\", str(root), *args]\n\n\n"
        "def status(root):\n"
        "    return subprocess.run(_argv(root, \"status\"))\n"),
    "a wrapper started with the argument list its caller hands it": (
        "import subprocess\n\n\n"
        "def _start(argv):\n"
        "    return subprocess.run(list(argv), capture_output=True)\n\n\n"
        "def status(root):\n"
        "    return _start([\"<git>\", \"-C\", str(root), \"status\"])\n"),
    "a remote command bounded through the process tree by a wrapper of a wrapper": (
        "import process_tree\n\n\n"
        "def _bounded(argv, *, bound):\n"
        "    process = process_tree.start(argv)\n"
        "    process.wait(bound)\n"
        "    return process\n\n\n"
        "def _bounded_fetch(argv):\n"
        "    return _bounded(argv, bound=20)\n\n\n"
        "def fetch(root):\n"
        "    return _bounded_fetch([\"<git>\", \"-C\", str(root), \"fetch\"])\n"),
    "a start given the environment a remote git command runs in": (
        "import launching\nimport process_tree\n\n\n"
        "def _bounded_remote(argv):\n"
        "    return process_tree.start(\n"
        "        argv, env=launching.remote_git_environment())\n"),
    "the process replaced by git": (
        "import os\n\nos.execvp(\"<git>\", [\"<git>\", \"status\"])\n"),
    "a start awaited": (
        "import asyncio\n\n\n"
        "async def status():\n"
        "    return await asyncio.create_subprocess_exec(\"<git>\", \"status\")\n"),
}


def planted(template: str) -> str:
    return (template.replace("<git>", PROGRAM)
            .replace("<helper>", git_process.__name__))


@pytest.mark.parametrize("route", sorted(PLANTED_STARTS))
def test_the_scan_reports_git_started_by_each_route_planted_in_a_source(route):
    assert git_starts(planted(PLANTED_STARTS[route]))


def test_a_planted_module_is_reported_by_the_scan_the_harness_is_held_to(tmp_path):
    """The control on the scan over paths: a module planted beside the
    harness's own is reported, by its name, by the same function the
    harness's programs are held to."""
    module = tmp_path / "planted_git_start.py"
    module.write_text(planted(PLANTED_STARTS[
        "a wrapper of its own reading git through a text-mode pipe"]),
        encoding="utf-8")

    problems = problems_outside_the_helper([*shipped_modules(), module])

    assert problems
    assert all(problem.startswith(module.name) for problem in problems), problems


#: A module running git through the helper in every form the helper has,
#: beside starts of programs that are not git. Nothing here starts git.
THROUGH_THE_HELPER = (
    "import subprocess\nimport <helper>\nimport process_tree\n\n\n"
    "def act(root, runner, argv):\n"
    "    <helper>.git(root, \"status\", as_bytes=True)\n"
    "    <helper>.run([\"<git>\", \"clone\", \"--quiet\", str(root), \"clone\"])\n"
    "    <helper>.bounded(<helper>.command(root, \"fetch\"), bound=20)\n"
    "    subprocess.run([runner, *argv[1:]], cwd=root)\n"
    "    process_tree.start(argv)\n"
    "    return subprocess.run([\"sh\", \"-c\", \"true\"])\n"
)

#: The one line that makes that module start git: git handed to the start
#: its function makes of a parameter.
GIT_REACHES_A_START = "\n\nact(\".\", \"<git>\", [])\n"


def test_git_run_through_the_helper_is_reported_for_nothing_until_it_reaches_a_start():
    """Running git through the helper is the route the rule allows, so the
    module is reported for nothing; and that absence is the scan's answer
    rather than a scan reading nothing, because the same module is reported
    once git is handed to a start of its own."""
    assert git_starts(planted(THROUGH_THE_HELPER)) == []
    assert git_starts(planted(THROUGH_THE_HELPER + GIT_REACHES_A_START))
