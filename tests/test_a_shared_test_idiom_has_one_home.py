"""A helper the suite shares has one home, and a second copy is reported.

The testing standard says a helper several modules need lives in one place —
`tests/conftest.py`, or the one module the rest of the suite already takes it
from — and every other module imports it from there, because two copies of
one helper are two answers that drift apart: a fix made for one system in one
copy leaves the other copy failing there. The idioms below were each copied
into several modules before they were given one home. This module reads every
module under `tests/` and, for each idiom, finds every definition that does
what the idiom does — recognized by what its code does, never by its name
alone — and reports each one that is not at the idiom's home:

  * the clone spy, a function that rebinds `run` and records what is handed
    to `git clone`, at home as `clone_argv` in `tests/test_clean_clone_check.py`;
  * the no-model guard, a function that rebinds `Popen` and, itself or through
    a function of its module it calls, refuses what starts Claude Code;
  * the configured-command helper, a function answering `shell_command` of
    one of its parameters, or of that parameter made a path, and nothing else;
  * the configuration-line command rule, at home as `yaml_command`, which
    answers the harness's own writer of a configured value: a function
    answering that writer of one of its parameters, or of it made text, and
    nothing else; or a command written into a configuration line by a rule of
    the module's own -- a JSON string written into a `key: value` line, the
    rule the writer retired; a function answering the JSON string of the text
    it was given; one writing a JSON string where a value opens with a quote;
    or a value enclosed in a quote by hand in a `key: value` line;
  * the kill helpers: the liveness probe asked with signal 0, the poll of a
    predicate until a deadline answering whether it held, the pid a fixture
    recorded read or reported inconclusive by a helper answering it, the
    report that a kill came back after the child's sleep, the order of the
    bounds, and the bounds themselves, declared again under the same name and
    with the same number by a module that uses the helpers;
  * the child-spawning fixture, a function answering a written command whose
    script backgrounds a child that writes its own pid before it sleeps, and
    in which the leader waits for that write before it records `$!`, at home
    as `spawns_a_child` in `tests/test_filed_query.py`;
  * the marker wait, a function answering whether a path it was given came to
    exist within a time it was given, through `wait_until` or through a clock
    loop of its own, at home as `waited_for` in `tests/test_filed_query.py`;
    and
  * the l5-init launcher, a function that starts a child program whose
    command names `scripts/l5-init` -- by a path ending in its name, by a name
    bound to one, conftest's among them, or by a parameter defaulting to
    one -- at home as `initialise`.

Each idiom's home is shown recognized in the real suite, so a recognizer that
stopped seeing anything cannot pass; a planted copy of each, under a name of
its own, is shown reported beside the real suite reporting none; and a
definition borrowing an idiom's name without doing what it does is shown not
reported.
"""
from __future__ import annotations

import ast
import functools
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest
import harness_config
import story_parser
import test_filed_query

TESTS_DIR = Path(__file__).resolve().parent

#: The name the harness's one writer of a configured value is called by.
CONFIGURED_VALUE_WRITER = harness_config.written_value.__name__

#: The characters a configured value may be enclosed in, as the configuration
#: reader reads them.
QUOTES = tuple(story_parser.QUOTES)

#: The module every helper below lives in but the clone spy, the child-spawning
#: fixture and the marker wait.
CONFTEST = Path(conftest.__file__).name

#: The module the clone spy has lived in since story-169, which the rest of
#: the suite imports it from.
CLONE_SPY_HOME = "test_clean_clone_check.py"

#: The module the kill cases' child-spawning fixture and marker wait live in,
#: which the other kill-case modules import them from.
KILL_CASE_CHILD_HOME = Path(test_filed_query.__file__).name

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


# --------------------------------------------------------------------------
# Reading a module.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Module:
    """One module's parsed source, and its module-level functions by name."""

    name: str
    tree: ast.Module

    @property
    def functions(self) -> dict[str, ast.AST]:
        return {node.name: node for node in self.tree.body
                if isinstance(node, FUNCTIONS)}


def _own_nodes(scope: ast.AST):
    """Every node of `scope` that no function nested in it holds."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, FUNCTIONS):
            stack.extend(ast.iter_child_nodes(node))


def _called(call: ast.Call) -> str:
    """The name a call is made by, however qualified."""
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _calls(nodes, name: str) -> bool:
    return any(isinstance(node, ast.Call) and _called(node) == name
               for node in nodes)


def _parameters(function: ast.AST) -> set[str]:
    arguments = function.args
    return {argument.arg for argument in
            (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)}


def _rebinds(nodes, attribute: str) -> bool:
    """Whether `nodes` rebind `attribute` on something: by `setattr`, as a
    fixture's monkeypatch does, or by assigning to it."""
    for node in nodes:
        if (isinstance(node, ast.Call) and _called(node) == "setattr"
                and len(node.args) >= 3
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value == attribute):
            return True
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Attribute) and target.attr == attribute
                for target in node.targets):
            return True
    return False


def _reached(function: ast.AST, module: Module) -> list[ast.AST]:
    """`function` and every function of its module it calls by name, transitively."""
    functions = module.functions
    seen: list[ast.AST] = []
    stack = [function]
    while stack:
        node = stack.pop()
        if any(node is other for other in seen):
            continue
        seen.append(node)
        stack += [functions[call.func.id] for call in ast.walk(node)
                  if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                  and call.func.id in functions]
    return seen


# --------------------------------------------------------------------------
# What each idiom does.
# --------------------------------------------------------------------------


def is_clone_spy(function: ast.AST, module: Module) -> bool:
    """Rebinds `run`, and records what it is handed where `clone` is asked."""
    return (_rebinds(_own_nodes(function), "run")
            and any(isinstance(node, ast.Constant) and node.value == "clone"
                    for node in ast.walk(function)))


def _names_claude(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str) \
                and "claude" in child.value.lower():
            return True
        if isinstance(child, ast.Name) and "claude" in child.id.lower():
            return True
        if isinstance(child, ast.Attribute) and "claude" in child.attr.lower():
            return True
    return False


def is_no_model_guard(function: ast.AST, module: Module) -> bool:
    """Rebinds `Popen`, and refuses what starts Claude Code, itself or through
    a function of its module it calls."""
    return (_rebinds(_own_nodes(function), "Popen")
            and any(isinstance(node, ast.Raise) for node in ast.walk(function))
            and any(_names_claude(reached) for reached in _reached(function, module)))


def _a_parameter(node: ast.AST, parameters: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in parameters
    return (isinstance(node, ast.Call) and _called(node) == "Path"
            and len(node.args) == 1 and _a_parameter(node.args[0], parameters))


def is_configured_command_helper(function: ast.AST, module: Module) -> bool:
    """Answers `shell_command` of one of its parameters, or of it made a path,
    and nothing more: a fake turned into a configured command."""
    parameters = _parameters(function)
    for node in _own_nodes(function):
        value = node.value if isinstance(node, ast.Return) else None
        if (isinstance(value, ast.Call) and _called(value) == "shell_command"
                and len(value.args) == 1 and not value.keywords
                and _a_parameter(value.args[0], parameters)):
            return True
    return False


def _json_string(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _called(node) == "dumps"


def _quote(node: ast.AST) -> bool:
    return any(isinstance(child, ast.Constant) and child.value in QUOTES
               for child in ast.walk(node))


def _a_parameter_as_text(node: ast.AST, parameters: set[str]) -> bool:
    """A parameter, or made a path, either as it is or made text by `str`."""
    if (isinstance(node, ast.Call) and _called(node) == "str"
            and len(node.args) == 1):
        node = node.args[0]
    return _a_parameter(node, parameters)


def _answers_the_writer(nodes, parameters: set[str]) -> bool:
    """Whether `nodes` answer the harness's writer of a configured value of a
    parameter, and of nothing more: the configuration-line command rule's
    home, or a second copy of it."""
    for node in nodes:
        value = node.value if isinstance(node, ast.Return) else None
        if (isinstance(value, ast.Call)
                and _called(value) == CONFIGURED_VALUE_WRITER
                and len(value.args) == 1 and not value.keywords
                and _a_parameter_as_text(value.args[0], parameters)):
            return True
    return False


#: The name of a key at the start of a configuration line, as it is written
#: before its colon.
LINE_KEY = re.compile(r"(?:^|\n)[ \t]*[A-Za-z_][A-Za-z0-9_@.-]*$")


def _opens_a_quoted_value(before: ast.AST, quote: str,
                          previous: ast.AST | None) -> bool:
    """Whether the literal `before` ends a configuration line's key, its
    colon, a space and `quote`: the key written in it, or interpolated just
    before it. Text that merely carries a colon -- a comment, a sentence --
    names no key there."""
    mark = f": {quote}"
    if not (isinstance(before, ast.Constant) and isinstance(before.value, str)
            and before.value.endswith(mark)):
        return False
    key = before.value[:-len(mark)]
    if key == "":
        return isinstance(previous, ast.FormattedValue)
    return LINE_KEY.search(key) is not None


def _writes_into_a_line_by_a_rule_of_its_own(nodes) -> bool:
    """Whether `nodes` write a value into a `key: value` line by a rule of
    their own: as its JSON string, the rule the harness's writer retired, or
    enclosed in a quote written on either side of it by hand."""
    for node in nodes:
        if not isinstance(node, ast.JoinedStr):
            continue
        values = node.values
        for index, (before, after) in enumerate(zip(values, values[1:])):
            if not isinstance(after, ast.FormattedValue):
                continue
            if (isinstance(before, ast.Constant)
                    and str(before.value).endswith(": ")
                    and _json_string(after.value)):
                return True
            previous = values[index - 1] if index else None
            following = values[index + 2] if index + 2 < len(values) else None
            if any(_opens_a_quoted_value(before, quote, previous)
                   and isinstance(following, ast.Constant)
                   and str(following.value).startswith(quote)
                   for quote in QUOTES):
                return True
    return False


def is_yaml_command_rule(function: ast.AST, module: Module) -> bool:
    """Answers the harness's writer of a configured value for a command it was
    given, or writes a command into a configuration line by a rule of its
    own: inline in a `key: value` line, as its JSON string or enclosed in a
    quote by hand; as the JSON string of the text it was given; or as a JSON
    string where a value opens with a quote."""
    parameters = _parameters(function)
    nodes = list(_own_nodes(function))
    if (_answers_the_writer(nodes, parameters)
            or _writes_into_a_line_by_a_rule_of_its_own(nodes)):
        return True
    for node in nodes:
        if (isinstance(node, ast.Return) and _json_string(node.value)
                and node.value.args and isinstance(node.value.args[0], ast.Call)
                and _called(node.value.args[0]) == "str"
                and _a_parameter(node.value.args[0].args[0], parameters)):
            return True
    return (any(_json_string(node) for node in nodes)
            and any(isinstance(node, ast.Call) and _called(node) == "startswith"
                    and _quote(node) for node in nodes))


def is_liveness_probe(function: ast.AST, module: Module) -> bool:
    """Asks whether a process is there by sending it signal 0."""
    return any(isinstance(node, ast.Call) and _called(node) == "kill"
               and len(node.args) == 2 and isinstance(node.args[1], ast.Constant)
               and node.args[1].value == 0
               for node in _own_nodes(function))


def _calls_a_parameter(node: ast.AST, parameters: set[str]) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in parameters)


def is_wait(function: ast.AST, module: Module) -> bool:
    """Polls a predicate it was handed, sleeping, until a monotonic deadline,
    and answers whether it held: what the predicate says once the patience is
    spent. A poll that fails or reports where its condition never holds is a
    wait of another kind."""
    parameters = _parameters(function)
    nodes = list(_own_nodes(function))
    return (any(isinstance(node, ast.While) for node in nodes)
            and _calls(nodes, "monotonic") and _calls(nodes, "sleep")
            and any(isinstance(node, ast.Return)
                    and _calls_a_parameter(node.value, parameters)
                    for node in nodes))


def _answers(nodes) -> bool:
    """Whether `nodes` return a value, as a helper does and a test does not."""
    return any(isinstance(node, ast.Return) and node.value is not None
               for node in nodes)


def _reads_an_integer_from_a_file(nodes) -> bool:
    """Whether `nodes` make an integer of what a file holds: `int()` of a
    `read_text`, directly or through a name the same code read it into."""
    nodes = list(nodes)
    integers = [node for node in nodes
                if isinstance(node, ast.Call) and _called(node) == "int" and node.args]
    if any(_calls(ast.walk(node.args[0]), "read_text") for node in integers):
        return True
    return (_calls(nodes, "read_text")
            and any(isinstance(node.args[0], ast.Name) for node in integers))


def is_spawned_child_pid(function: ast.AST, module: Module) -> bool:
    """Reads the pid a fixture recorded, answering none where it holds none,
    or reports the run inconclusive where none was recorded."""
    nodes = list(_own_nodes(function))
    reads = _reads_an_integer_from_a_file(nodes) and any(
        isinstance(node, ast.ExceptHandler) for node in nodes)
    reports = _calls(nodes, "inconclusive") and (
        _calls(nodes, "recorded_pid") or _reads_an_integer_from_a_file(nodes))
    return (reads or reports) and _answers(nodes)


def is_kill_landing_report(function: ast.AST, module: Module) -> bool:
    """Reports inconclusive where a parameter reached a bound by `>=`."""
    parameters = _parameters(function)
    for node in _own_nodes(function):
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Name)
                and node.test.left.id in parameters
                and any(isinstance(op, ast.GtE) for op in node.test.ops)
                and _calls(ast.walk(node), "inconclusive")):
            return True
    return False


def is_bound_order(function: ast.AST, module: Module) -> bool:
    """Compares three or more module constants in one ascending chain."""
    return any(isinstance(node, ast.Compare) and len(node.ops) >= 2
               and all(isinstance(op, ast.Lt) for op in node.ops)
               and all(isinstance(operand, ast.Name) and operand.id.isupper()
                       for operand in (node.left, *node.comparators))
               for node in _own_nodes(function))


def _literal_text(node: ast.AST) -> str:
    """The text `node` writes out literally, in the order it is written, with
    each interpolated value standing as `{}`; nothing of a nested function."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else ""
    if isinstance(node, ast.FormattedValue):
        return "{}"
    if isinstance(node, FUNCTIONS):
        return ""
    return "".join(_literal_text(child) for child in ast.iter_child_nodes(node))


def _body_without_docstring(function: ast.AST) -> list[ast.stmt]:
    body = list(function.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        return body[1:]
    return body


#: The child-spawning handshake, in the order a script writes it: the child
#: writes its own pid (`$$`) before it sleeps, it is backgrounded (`&`), and
#: the leader waits (`until` or `while`) before it records the child's pid
#: (`$!`).
HANDSHAKE = re.compile(r"\$\$.*?\bsleep\b.*?&.*?\b(?:until|while)\b.*?\$!",
                       re.DOTALL)


def is_child_spawning_fixture(function: ast.AST, module: Module) -> bool:
    """Answers a written command whose script backgrounds a child that writes
    its own pid before it sleeps, and in which the leader waits for that write
    before it records `$!`. A definition that writes the same script and
    answers nothing, such as a hook a repository runs, is not one."""
    nodes = list(_own_nodes(function))
    text = "".join(_literal_text(statement)
                   for statement in _body_without_docstring(function))
    return _answers(nodes) and HANDSHAKE.search(text) is not None


def _exists_of(node: ast.AST, parameters: set[str]) -> str | None:
    """The parameter `node` asks `exists` of, called or handed on uncalled."""
    if isinstance(node, ast.Call):
        node = node.func
    if (isinstance(node, ast.Attribute) and node.attr == "exists"
            and isinstance(node.value, ast.Name) and node.value.id in parameters):
        return node.value.id
    return None


def is_marker_wait(function: ast.AST, module: Module) -> bool:
    """Answers whether a path it was given came to exist within a time it was
    given: through `wait_until`, or through a clock loop of its own that
    answers the path's last look. A wait that reports inconclusive or fails
    where its path never appears is a wait of another kind."""
    parameters = _parameters(function)
    nodes = list(_own_nodes(function))
    for node in nodes:
        if not (isinstance(node, ast.Return)
                and isinstance(node.value, ast.Call)
                and _called(node.value) == "wait_until" and node.value.args):
            continue
        predicate = node.value.args[0]
        if isinstance(predicate, ast.Lambda):
            predicate = predicate.body
        path = _exists_of(predicate, parameters)
        if path and any(isinstance(argument, ast.Name)
                        and argument.id in parameters - {path}
                        for argument in (*node.value.args[1:],
                                         *(keyword.value
                                           for keyword in node.value.keywords))):
            return True
    if (_calls(nodes, "inconclusive") or _calls(nodes, "fail")
            or not any(isinstance(node, ast.While) for node in nodes)
            or not _calls(nodes, "monotonic") or not _calls(nodes, "sleep")):
        return False
    paths = {_exists_of(node.value, parameters) for node in nodes
             if isinstance(node, ast.Return) and node.value is not None} - {None}
    return any(isinstance(node, ast.Name) and node.id in parameters - paths
               for node in nodes) and bool(paths)


#: The calls that start a child program, by the name `subprocess` gives each.
CHILD_STARTS = ("run", "Popen", "call", "check_call", "check_output")

#: The name of the script the l5-init launcher starts, read off its home's
#: path to it.
L5_INIT_NAME = conftest.L5_INIT.name


def _names_l5_init(node: ast.AST, names: set[str]) -> bool:
    """Whether `node` names l5-init: a text whose last path part is its name,
    or a name or an attribute in `names`, the names bound to it."""
    for child in ast.walk(node):
        if (isinstance(child, ast.Constant) and isinstance(child.value, str)
                and re.split(r"[\\/]", child.value)[-1] == L5_INIT_NAME):
            return True
        if isinstance(child, ast.Name) and child.id in names:
            return True
        if isinstance(child, ast.Attribute) and child.attr in names:
            return True
    return False


def _bound_to_l5_init(statements, names: set[str]) -> set[str]:
    """`names`, and every name `statements` bind, by plain or annotated
    assignment, to a value naming l5-init through any of them, until no more
    are found."""
    bindings = []
    for node in statements:
        if isinstance(node, ast.Assign):
            bindings += [(target.id, node.value) for target in node.targets
                         if isinstance(target, ast.Name)]
        elif (isinstance(node, ast.AnnAssign) and node.value is not None
              and isinstance(node.target, ast.Name)):
            bindings.append((node.target.id, node.value))
    names = set(names)
    grew = True
    while grew:
        grew = False
        for name, value in bindings:
            if name not in names and _names_l5_init(value, names):
                names.add(name)
                grew = True
    return names


@functools.cache
def _conftest_names_for_l5_init() -> frozenset[str]:
    """The names conftest binds to a value naming l5-init, which another
    module reaches as conftest's attributes or imports by name."""
    return frozenset(_bound_to_l5_init(suite_modules()[CONFTEST].tree.body,
                                       set()))


@functools.cache
def _module_names_for_l5_init(module: Module) -> frozenset[str]:
    """Conftest's names for l5-init, and every name `module` binds at its
    top level to a value naming it, read once for each module."""
    return frozenset(_bound_to_l5_init(module.tree.body,
                                       set(_conftest_names_for_l5_init())))


def _parameters_defaulting_to_l5_init(function: ast.AST,
                                      names: set[str]) -> set[str]:
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    paired = list(zip(positional[len(positional) - len(arguments.defaults):],
                      arguments.defaults))
    paired += [(argument, default) for argument, default
               in zip(arguments.kwonlyargs, arguments.kw_defaults)
               if default is not None]
    return {argument.arg for argument, default in paired
            if _names_l5_init(default, names)}


def is_l5_init_launcher(function: ast.AST, module: Module) -> bool:
    """Starts a child program whose command names l5-init: by a path ending
    in its name, by a name its module, conftest or the function itself binds
    to one, or by a parameter defaulting to one. A function that names
    l5-init without starting it, or starts another program, is not one."""
    nodes = list(_own_nodes(function))
    commands = [node.args[0] if node.args else next(
                    (keyword.value for keyword in node.keywords
                     if keyword.arg == "args"), None)
                for node in nodes
                if isinstance(node, ast.Call) and _called(node) in CHILD_STARTS]
    commands = [command for command in commands if command is not None]
    if not commands:
        return False
    names = set(_module_names_for_l5_init(module))
    names |= _parameters_defaulting_to_l5_init(function, names)
    names = _bound_to_l5_init(nodes, names)
    return any(_names_l5_init(command, names) for command in commands)


# --------------------------------------------------------------------------
# The idioms and their homes.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Idiom:
    """One shared idiom, the part of it a recognizer sees, and where it lives."""

    name: str
    home: str
    names: tuple[str, ...]
    recognizes: Callable[[ast.AST, Module], bool]


IDIOMS = (
    Idiom("the clone spy", CLONE_SPY_HOME, ("clone_argv",), is_clone_spy),
    Idiom("the no-model guard", CONFTEST,
          (conftest.refuse_a_model.__name__,), is_no_model_guard),
    Idiom("the configured-command helper", CONFTEST,
          (conftest.fake_command.__name__,), is_configured_command_helper),
    Idiom("the configuration-line command rule", CONFTEST,
          (conftest.yaml_command.__name__,), is_yaml_command_rule),
    Idiom("the kill helpers' liveness probe", CONFTEST,
          (conftest.alive.__name__,), is_liveness_probe),
    Idiom("the kill helpers' wait", CONFTEST,
          (conftest.wait_until.__name__,), is_wait),
    Idiom("the kill helpers' spawned child's pid", CONFTEST,
          (conftest.recorded_pid.__name__, conftest.spawned_child_pid.__name__),
          is_spawned_child_pid),
    Idiom("the kill helpers' report of a kill after the child's sleep", CONFTEST,
          (conftest.the_kill_landed_before_the_child_could_write.__name__,),
          is_kill_landing_report),
    Idiom("the kill helpers' order of their bounds", CONFTEST,
          (conftest.the_kill_bounds_are_in_order.__name__,), is_bound_order),
    # Named so that neither begins as the kill helpers' names do: a module
    # that takes only the marker wait is not held to the kill helpers' bounds.
    Idiom("the child-spawning fixture", KILL_CASE_CHILD_HOME,
          (test_filed_query.spawns_a_child.__name__,), is_child_spawning_fixture),
    Idiom("the marker wait", KILL_CASE_CHILD_HOME,
          (test_filed_query.waited_for.__name__,), is_marker_wait),
    Idiom("the l5-init launcher", CONFTEST,
          (conftest.initialise.__name__,), is_l5_init_launcher),
)

#: The names a module that uses the kill helpers calls them by, read off the
#: homes above.
KILL_HELPERS = frozenset(name for idiom in IDIOMS
                         if idiom.name.startswith("the kill helpers")
                         for name in idiom.names)


def _numeric_constants(tree: ast.Module) -> dict[str, int | float]:
    """The module-level names `tree` binds to a written number, with the number."""
    found = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                and type(node.value.value) in (int, float)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    found[target.id] = node.value.value
    return found


def module_definitions(module: Module, idiom: Idiom) -> list[str]:
    """Every definition in `module` that does what `idiom` does, as `module::name`."""
    return [f"{module.name}::{node.name}" for node in ast.walk(module.tree)
            if isinstance(node, FUNCTIONS) and idiom.recognizes(node, module)]


def module_bounds(module: Module, declared: Mapping[str, int | float]) -> list[str]:
    """Every bound of `declared` that `module` declares again, under the same
    name and with the same number, where it uses the kill helpers, as
    `module::name`. A module's own bound under the same name and another
    number is its own, and is not a copy."""
    if module.name == CONFTEST or not any(
            isinstance(node, ast.Call) and _called(node) in KILL_HELPERS
            for node in ast.walk(module.tree)):
        return []
    return [f"{module.name}::{bound}"
            for bound, value in _numeric_constants(module.tree).items()
            if bound in declared and declared[bound] == value]


def module_problems(module: Module, declared: Mapping[str, int | float]) -> list[str]:
    """Every definition of a shared idiom in `module` that is not at its home."""
    problems = []
    for idiom in IDIOMS:
        homes = {f"{idiom.home}::{name}" for name in idiom.names}
        problems += [f"{found} is a second copy of {idiom.name}, whose home is "
                     f"{idiom.home}; take it from there"
                     for found in module_definitions(module, idiom)
                     if found not in homes]
    problems += [f"{found} declares again a bound of the kill helpers, whose "
                 f"home is {CONFTEST}; take it from there"
                 for found in module_bounds(module, declared)]
    return problems


def one_home_problems(modules: Mapping[str, Module]) -> list[str]:
    """Every definition of a shared idiom across `modules` not at its home."""
    declared = _numeric_constants(modules[CONFTEST].tree)
    return [problem for name in sorted(modules)
            for problem in module_problems(modules[name], declared)]


@functools.cache
def suite_modules() -> dict[str, Module]:
    """Every module under `tests/`, parsed once for the whole session."""
    return {path.name: Module(path.name, ast.parse(path.read_text(encoding="utf-8")))
            for path in sorted(TESTS_DIR.glob("*.py"))}


@functools.cache
def suite_problems() -> tuple[str, ...]:
    return tuple(one_home_problems(suite_modules()))


def with_planted(source: str) -> list[str]:
    """What the check reports over the real suite with `source` planted beside it."""
    declared = _numeric_constants(suite_modules()[CONFTEST].tree)
    planted = Module(PLANTED_MODULE, ast.parse(source))
    return [*suite_problems(), *module_problems(planted, declared)]


# --------------------------------------------------------------------------
# The real suite.
# --------------------------------------------------------------------------


def test_every_shared_idiom_in_the_suite_is_defined_only_at_its_home():
    assert list(suite_problems()) == []


@pytest.mark.parametrize("idiom", IDIOMS, ids=lambda idiom: idiom.name)
def test_each_idiom_is_recognized_at_its_home(idiom: Idiom):
    # What lets the absence above mean something: each recognizer sees the
    # definition at the idiom's home, so one that had stopped seeing anything
    # would fail here rather than pass the suite clean.
    found = module_definitions(suite_modules()[idiom.home], idiom)
    assert {f"{idiom.home}::{name}" for name in idiom.names} <= set(found), found


def ordered_bounds() -> list[str]:
    """The bounds the home's order of its bounds compares, read off its code."""
    function = suite_modules()[CONFTEST].functions[
        conftest.the_kill_bounds_are_in_order.__name__]
    return [node.id for node in ast.walk(function) if isinstance(node, ast.Name)
            and node.id.isupper()]


def test_the_kill_bounds_are_declared_at_their_home():
    # The same for the bounds: the home declares with a number each bound its
    # order compares, so the check of their copies has bounds to look for.
    declared = _numeric_constants(suite_modules()[CONFTEST].tree)
    assert ordered_bounds()
    assert set(ordered_bounds()) <= set(declared)


# --------------------------------------------------------------------------
# Controls: a planted copy of each idiom, under a name of its own.
# --------------------------------------------------------------------------

PLANTED_MODULE = "test_planted_copies.py"

PLANTED_COPIES = {
    "the clone spy": (
        "import subprocess\nimport pytest\nimport story_coordinator\n\n\n"
        "@pytest.fixture\n"
        "def clones_seen(monkeypatch):\n"
        "    seen = []\n"
        "    original = subprocess.run\n\n"
        "    def spy(args, *rest, **kwargs):\n"
        "        if list(args[:2]) == ['git', 'clone']:\n"
        "            seen.append(list(args))\n"
        "        return original(args, *rest, **kwargs)\n\n"
        "    monkeypatch.setattr(story_coordinator.subprocess, 'run', spy)\n"
        "    return seen\n",
        "clones_seen"),
    "the no-model guard": (
        "import pytest\nimport agent_runner\n\n\n"
        "@pytest.fixture(autouse=True)\n"
        "def guard(monkeypatch):\n"
        "    real = agent_runner.subprocess.Popen\n\n"
        "    def guarded(command, *args, **kwargs):\n"
        "        first = command[0] if isinstance(command, (list, tuple)) else command\n"
        "        if str(first).endswith('claude'):\n"
        "            raise AssertionError('a model was invoked')\n"
        "        return real(command, *args, **kwargs)\n\n"
        "    monkeypatch.setattr(agent_runner.subprocess, 'Popen', guarded)\n",
        "guard"),
    "the no-model guard, refusing through a function of its module": (
        "import agent_runner\nimport launching\n\n\n"
        "def models(command):\n"
        "    return command[0] == launching.CLAUDE\n\n\n"
        "def refusing(monkeypatch):\n"
        "    real = agent_runner.subprocess.Popen\n\n"
        "    def guarded(command, *args, **kwargs):\n"
        "        if models(command):\n"
        "            raise AssertionError('no')\n"
        "        return real(command, *args, **kwargs)\n\n"
        "    monkeypatch.setattr(agent_runner.subprocess, 'Popen', guarded)\n",
        "refusing"),
    "the configured-command helper": (
        "from pathlib import Path\nimport conftest\n\n\n"
        "def as_configured(command) -> str:\n"
        "    if isinstance(command, Path):\n"
        "        return conftest.shell_command(command)\n"
        "    return str(command)\n",
        "as_configured"),
    "the configured-command helper, made a path": (
        "from pathlib import Path\nfrom conftest import shell_command\n\n\n"
        "def started(relative: str) -> str:\n"
        "    return shell_command(Path(relative))\n",
        "started"),
    # The retired JSON-string rule, in each shape it was copied in.
    "the configuration-line command rule, a JSON string inline in a line": (
        "import json\n\n\n"
        "def configure(config, **settings):\n"
        "    config.write_text(''.join(f'{key}: {json.dumps(value)}\\n'\n"
        "                              for key, value in settings.items()),\n"
        "                      encoding='utf-8', newline='\\n')\n",
        "configure"),
    "the configuration-line command rule, a JSON string as a function": (
        "import json\n\n\n"
        "def quoted_for_yaml(command) -> str:\n"
        "    return json.dumps(str(command))\n",
        "quoted_for_yaml"),
    "the configuration-line command rule, a JSON string where a value opens "
    "with a quote": (
        "import json\n\n\n"
        "def written(value) -> str:\n"
        "    text = str(value)\n"
        "    return json.dumps(text) if text.startswith(('\"', \"'\")) else text\n",
        "written"),
    # A rule of the module's own that is not JSON: a quote written by hand on
    # either side of the value, after a key interpolated or written out.
    "the configuration-line command rule, a quote by hand after a key "
    "interpolated": (
        "def configure(config, **settings):\n"
        "    config.write_text(''.join(f\"{key}: '{value}'\\n\"\n"
        "                              for key, value in settings.items()),\n"
        "                      encoding='utf-8')\n",
        "configure"),
    "the configuration-line command rule, a quote by hand after a key "
    "written out": (
        "def with_the_command(config, command):\n"
        "    config.write_text(f'test_command: \"{command}\"\\n', encoding='utf-8')\n",
        "with_the_command"),
    # The home's own shape under a name of its own: the harness's writer
    # answered again rather than taken from the home.
    "the configuration-line command rule, the harness's writer answered again": (
        "import harness_config\n\n\n"
        "def as_a_setting(command) -> str:\n"
        f"    return harness_config.{CONFIGURED_VALUE_WRITER}(str(command))\n",
        "as_a_setting"),
    "the kill helpers' liveness probe": (
        "import os\n\n\n"
        "def still_there(pid):\n"
        "    try:\n"
        "        os.kill(pid, 0)\n"
        "    except ProcessLookupError:\n"
        "        return False\n"
        "    return True\n",
        "still_there"),
    "the kill helpers' wait": (
        "import time\n\n\n"
        "def polled(predicate, patience=20.0):\n"
        "    deadline = time.monotonic() + patience\n"
        "    while time.monotonic() < deadline:\n"
        "        if predicate():\n"
        "            return True\n"
        "        time.sleep(0.05)\n"
        "    return predicate()\n",
        "polled"),
    "the kill helpers' spawned child's pid": (
        "import machine_load\n\n\n"
        "def the_pid(child_pid):\n"
        "    try:\n"
        "        pid = int(child_pid.read_text(encoding='utf-8').strip())\n"
        "    except (OSError, ValueError):\n"
        "        machine_load.inconclusive('no pid was recorded')\n"
        "    return pid\n",
        "the_pid"),
    "the kill helpers' report of a kill after the child's sleep": (
        "import machine_load\n\nSLEEP = 8\n\n\n"
        "def landed_in_time(came_back_after):\n"
        "    if came_back_after >= SLEEP:\n"
        "        machine_load.inconclusive('the kill came back late')\n",
        "landed_in_time"),
    "the kill helpers' order of their bounds": (
        "SPAWN, SLEEP, LEADER = 5.0, 8, 45\n\n\n"
        "def ordered():\n"
        "    assert SPAWN < SLEEP < LEADER\n",
        "ordered"),
    "the child-spawning fixture": (
        "from test_filed_query import fixture_command\n\n\n"
        "def leader_and_child(directory, marker, pid):\n"
        "    up = pid.with_name(pid.name + '.up')\n"
        "    return fixture_command(\n"
        "        directory, 'leads.sh',\n"
        "        f\"sh -c 'echo $$ > {up}; sleep 9; touch {marker}' &\\n\"\n"
        "        f'while [ ! -s {up} ]; do sleep 0.1; done\\n'\n"
        "        f'echo $! > {pid}\\n')\n",
        "leader_and_child"),
    "the child-spawning fixture, written to a file it answers": (
        "def backgrounding(directory, marker, pid):\n"
        "    up = pid.with_name('up')\n"
        "    script = directory / 'leads.sh'\n"
        "    script.write_text(\n"
        "        '#!/bin/sh\\n'\n"
        "        f\"sh -c 'echo $$ > {up}; sleep 9; touch {marker}' &\\n\"\n"
        "        f'until [ -s {up} ]; do sleep 0.1; done\\n'\n"
        "        f'echo $! > {pid}\\n', encoding='utf-8')\n"
        "    return script\n",
        "backgrounding"),
    "the marker wait": (
        "from conftest import wait_until\n\n\n"
        "def appeared(flag, patience):\n"
        "    return wait_until(lambda: flag.exists(), patience)\n",
        "appeared"),
    "the marker wait, a clock loop of its own": (
        "import time\n\n\n"
        "def came_to_exist(flag, limit):\n"
        "    end = time.monotonic() + limit\n"
        "    while time.monotonic() < end:\n"
        "        if flag.exists():\n"
        "            return True\n"
        "        time.sleep(0.1)\n"
        "    return flag.exists()\n",
        "came_to_exist"),
    # The shape the suite's own copies took before they were given a home: a
    # fixture or a test starting the script by its path.
    "the l5-init launcher": (
        "import subprocess\nimport sys\nfrom pathlib import Path\n\n"
        "SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'\n\n\n"
        "def test_it(tmp_path):\n"
        "    result = subprocess.run(\n"
        f"        [sys.executable, str(SCRIPTS / '{L5_INIT_NAME}'),\n"
        "         '--test-command', 'echo tests-ok'],\n"
        "        cwd=tmp_path, capture_output=True, text=True, timeout=120)\n"
        "    assert result.returncode == 0, result.stderr\n",
        "test_it"),
    "the l5-init launcher, through conftest's path to it": (
        "import subprocess\nimport sys\nimport conftest\n\n\n"
        "def started(target):\n"
        "    return subprocess.Popen([sys.executable, str(conftest.L5_INIT)],\n"
        "                            cwd=target)\n",
        "started"),
    # The home's own shape under a name of its own.
    "the l5-init launcher, through a parameter defaulting to it": (
        "import subprocess\nimport sys\nfrom pathlib import Path\n\n"
        f"SCRIPT = Path('scripts') / '{L5_INIT_NAME}'\n\n\n"
        "def brought_up_to_date(target, *arguments, script=SCRIPT):\n"
        "    return subprocess.run([sys.executable, str(script), *arguments],\n"
        "                          cwd=target, capture_output=True, text=True)\n",
        "brought_up_to_date"),
    "the l5-init launcher, through a command built first": (
        "import subprocess\nimport sys\n\n\n"
        "def set_up(target):\n"
        f"    command = [sys.executable, 'scripts/{L5_INIT_NAME}']\n"
        "    return subprocess.check_output(command, cwd=target)\n",
        "set_up"),
}


@pytest.mark.parametrize("name", sorted(PLANTED_COPIES))
def test_a_planted_copy_of_each_idiom_is_reported_beside_the_real_suite(name: str):
    source, defined = PLANTED_COPIES[name]
    problems = with_planted(source)
    assert [problem for problem in problems
            if problem.startswith(f"{PLANTED_MODULE}::{defined} ")], problems


def test_a_planted_bound_declared_again_by_a_module_using_the_helpers_is_reported():
    # A module that reads the helpers from their home and declares one of
    # their bounds again with a number is reported; the same declaration in a
    # module that uses no kill helper is that module's own constant.
    bound = ordered_bounds()[0]
    value = _numeric_constants(suite_modules()[CONFTEST].tree)[bound]
    using = (f"import conftest\n\n{bound} = {value!r}\n\n\n"
             f"def test_it():\n    conftest.{conftest.alive.__name__}(1)\n")
    not_using = f"{bound} = {value!r}\n\n\ndef test_it():\n    pass\n"
    # A module's own bound under the same name and another number is its own.
    own = using.replace(f"{bound} = {value!r}", f"{bound} = {value * 10!r}")
    assert with_planted(own) == list(suite_problems())
    reported = with_planted(using)
    assert [problem for problem in reported
            if problem.startswith(f"{PLANTED_MODULE}::{bound} ")], reported
    assert with_planted(not_using) == list(suite_problems())


#: Definitions taking an idiom's name, or calling its pieces, without doing
#: what it does: none of them is reported.
NOT_COPIES = (
    # A spy rebinding run that records something other than a clone.
    "import subprocess\n\n\ndef fetches_seen(monkeypatch):\n"
    "    original = subprocess.run\n\n"
    "    def spy(args, *rest, **kwargs):\n"
    "        return original(args, *rest, **kwargs)\n\n"
    "    monkeypatch.setattr(subprocess, 'run', spy)\n",
    # Popen rebound to refuse a start that is not Claude Code's.
    "import subprocess\n\n\ndef no_git(monkeypatch):\n"
    "    def refused(command, *args, **kwargs):\n"
    "        raise FileNotFoundError('git')\n\n"
    "    monkeypatch.setattr(subprocess, 'Popen', refused)\n",
    # Named as a home is, and doing something else.
    "import os\n\n\ndef alive(pid):\n    return pid in os.listdir('.')\n\n\n"
    "def fake_command(command):\n    return command\n\n\n"
    "def yaml_command(command):\n    return str(command)\n",
    # shell_command called with more than the fake: a command of its own.
    "import conftest\n\n\ndef syncing(script):\n"
    "    return conftest.shell_command(script, 'sync')\n",
    # A wait on a fixed clock that polls nothing it was handed.
    "import time\n\n\ndef settle():\n    while time.monotonic() < 0:\n"
    "        time.sleep(0.01)\n",
    # A poll that fails where its condition never holds, rather than answering.
    "import time\nimport pytest\n\n\ndef wait_out(condition, limit):\n"
    "    deadline = time.monotonic() + limit\n"
    "    while not condition():\n"
    "        if time.monotonic() >= deadline:\n"
    "            pytest.fail('a hang')\n"
    "        time.sleep(0.1)\n",
    # A test reading the pid a fixture recorded, which answers nothing.
    "import machine_load\n\n\ndef test_it(tmp_path):\n"
    "    pid = int((tmp_path / 'pid').read_text(encoding='utf-8'))\n"
    "    if pid < 0:\n"
    "        machine_load.inconclusive('no child')\n",
    # The child-spawning handshake written into a hook a repository runs, and
    # answering nothing: the shape of the pre-push hook in
    # tests/test_a_completed_run_pushes_its_branch.py.
    "def a_hook(root, marker, pid, then):\n"
    "    up = pid.with_name('up')\n"
    "    hook = root / '.git' / 'hooks' / 'pre-push'\n"
    "    hook.write_text(\n"
    "        '#!/bin/sh\\n'\n"
    "        f\"sh -c 'echo $$ > {up}; sleep 9; touch {marker}' &\\n\"\n"
    "        f'until [ -s {up} ]; do sleep 0.1; done\\n'\n"
    "        f'echo $! > {pid}\\n' + then, encoding='utf-8')\n"
    "    hook.chmod(0o755)\n",
    # The handshake described in a docstring alone, by a command that spawns
    # nothing.
    "def lands(directory):\n"
    "    \"\"\"Unlike the one whose child writes $$ and then will sleep, & whose\n"
    "    leader waits until it can record $!, this spawns nothing.\"\"\"\n"
    "    return directory / 'lands.sh'\n",
    # A wait for a path that reports inconclusive where it never appears and
    # answers the path rather than whether it came: the shape of
    # wait_for_the_session_to_write in tests/test_plan_commit.py.
    "import time\nimport machine_load\n\n\n"
    "def written_by_then(path, deadline):\n"
    "    expires = time.monotonic() + deadline\n"
    "    while not path.exists():\n"
    "        if time.monotonic() >= expires:\n"
    "            machine_load.inconclusive('never written')\n"
    "        time.sleep(0.05)\n"
    "    return path\n",
    # A wait on a path's existence with no time of its own.
    "from conftest import wait_until\n\n\ndef there(flag):\n"
    "    return wait_until(flag.exists)\n",
    # A child started from another script beside l5-init.
    "import subprocess\nimport sys\nfrom pathlib import Path\n\n"
    "SCRIPTS = Path('scripts')\n\n\n"
    "def another(target):\n"
    "    return subprocess.run(\n"
    "        [sys.executable, str(SCRIPTS / 'zzz-another-script')], cwd=target)\n",
    # l5-init named and read, never started.
    "from pathlib import Path\n\n\n"
    "def its_usage():\n"
    f"    return (Path('scripts') / '{L5_INIT_NAME}').read_text(encoding='utf-8')\n",
    # l5-init started through its home.
    "import conftest\n\n\n"
    "def set_up(target):\n"
    "    return conftest.initialise(target, '--test-command', 'echo tests-ok')\n",
)


@pytest.mark.parametrize("source", NOT_COPIES)
def test_a_definition_not_doing_what_an_idiom_does_is_not_reported(source: str):
    assert [problem for problem in with_planted(source)
            if problem.startswith(PLANTED_MODULE)] == []
    # Its control: the same planted module with a copy beside it is reported,
    # so the filter above is reading the planted module's problems.
    copy, defined = PLANTED_COPIES["the kill helpers' liveness probe"]
    assert [problem for problem in with_planted(source + "\n\n" + copy)
            if problem.startswith(f"{PLANTED_MODULE}::{defined} ")]
