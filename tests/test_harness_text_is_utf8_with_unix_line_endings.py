"""Every text the harness reads or writes is UTF-8, every text file it writes
has Unix line endings, and every path it writes as text uses forward slashes,
on every system.

On Windows Python's default encoding is the locale's, its text writes turn
each line ending into a carriage return and a line feed, and a path rendered
with `str` carries backslashes. So the harness names UTF-8 wherever it opens
text, a file or a pipe; names `\\n` as the line ending wherever it writes a
text file; decodes a configured command's output with replacement, so output
that is not valid UTF-8 never stops a run; writes repository-relative paths
with forward slashes; installs the tracker script byte for byte; and checks
this repository out with Unix line endings through `.gitattributes`.

The writes are made for real, so on Windows they show what Windows writes.
What a Mac cannot show — that a write naming no line ending would have been
translated there — is held by a scan of the harness's own source, which is
its subject, with each rule shown reporting a planted violation.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import atomic_write
import command_transport
import conftest
import target_init

HARNESS_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRECTORIES = ("orchestration", "scripts", "hooks")

#: Text with what a careless write changes: line feeds, characters outside
#: ASCII, and a carriage return the writer was handed and must keep.
TEXT = "one\ntwo — caf\u00e9 \u2713\nkept\r\nend\n"


# --------------------------------------------------------------------------
# The writes, made for real.
# --------------------------------------------------------------------------


def test_a_whole_file_write_is_utf8_with_the_line_endings_it_was_given(tmp_path):
    path = atomic_write.write_text(tmp_path / "record.md", TEXT)
    assert path.read_bytes() == TEXT.encode("utf-8")


def test_a_json_record_is_utf8_with_unix_line_endings(tmp_path):
    path = atomic_write.write_json(tmp_path / "record.json", {"word": "caf\u00e9"})
    data = path.read_bytes()
    assert b"\r" not in data and data.endswith(b"}\n")


def test_an_append_is_utf8_with_the_line_endings_it_was_given(tmp_path):
    path = tmp_path / "history.jsonl"
    atomic_write.append_text(path, TEXT)
    atomic_write.append_text(path, "more\n")
    assert path.read_bytes() == (TEXT + "more\n").encode("utf-8")


def test_the_tracker_script_is_installed_byte_for_byte(tmp_path):
    templates = tmp_path / "templates"
    templates.mkdir()
    shipped = b"#!/usr/bin/env bash\nset -eu\r\necho caf\xc3\xa9\n"
    (templates / "tracker.sh").write_bytes(shipped)
    installed = tmp_path / "installed"
    installed.mkdir()
    target_init._install(templates, "*.sh", installed, mode=0o755)
    assert (installed / "tracker.sh").read_bytes() == shipped


def test_a_text_copy_would_not_have_kept_the_script_byte_for_byte(tmp_path):
    # The control for the byte comparison above: the copy it replaced, text in
    # and text out, does not keep these bytes on any system.
    template = tmp_path / "tracker.sh"
    template.write_bytes(b"set -eu\r\necho\n")
    copy = tmp_path / "copy.sh"
    copy.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    assert copy.read_bytes() != template.read_bytes()


def test_l5_init_installs_the_shipped_tracker_script_as_it_is_shipped(tmp_path):
    assert target_init.initialize(tmp_path) == 0
    shipped = sorted((HARNESS_ROOT / "templates" / "scripts").glob("*.sh"))
    assert shipped
    for script in shipped:
        installed = tmp_path / ".harness" / "scripts" / script.name
        assert installed.read_bytes() == script.read_bytes(), script.name
    assert b"\r\n" not in (tmp_path / ".harness" / "config.yaml").read_bytes()


def test_a_configured_command_whose_output_is_not_utf8_is_answered_and_never_raises(
        tmp_path):
    script = tmp_path / "tracker.py"
    script.write_text(
        "import sys\nsys.stdin.read()\n"
        "sys.stdout.buffer.write(b'filed \\xff\\xfe https://example.invalid/1\\n')\n"
        "sys.stderr.buffer.write(b'\\x80\\n')\n",
        encoding="utf-8")
    transport = command_transport.CommandTransport(
        command=conftest.interpreter_command(script), cwd=tmp_path)
    filing = transport.file({"key": "k-1", "title": "caf\u00e9"})
    assert filing is not None


def test_this_repository_checks_out_with_unix_line_endings_on_every_system():
    for relative in ("orchestration/launching.py", "scripts/l5-run",
                     "templates/scripts/github.sh", "README.md"):
        asked = subprocess.run(
            ["git", "-C", str(HARNESS_ROOT), "check-attr", "eol", "--", relative],
            capture_output=True, text=True, encoding="utf-8", check=True)
        assert asked.stdout.strip().endswith("eol: lf"), asked.stdout


# --------------------------------------------------------------------------
# The rules over the harness's own source.
# --------------------------------------------------------------------------

#: The keyword a text open names its encoding with, and the one a text write
#: names its line ending with.
ENCODING, NEWLINE = "encoding", "newline"
SUBPROCESS_CALLS = frozenset({"run", "Popen", "check_output", "call", "check_call",
                              "start", "start_agent"})
TEXT_FLAGS = frozenset({"text", "universal_newlines"})


def _keywords(call: ast.Call) -> set[str]:
    return {keyword.arg for keyword in call.keywords if keyword.arg}


def _unpacks(call: ast.Call) -> bool:
    return any(keyword.arg is None for keyword in call.keywords)


def _mode(call: ast.Call, position: int) -> str | None:
    """The mode an open names, `r` where it names none, None where it is not written."""
    for keyword in call.keywords:
        if keyword.arg == "mode":
            value = keyword.value
            return value.value if isinstance(value, ast.Constant) else None
    if len(call.args) > position:
        value = call.args[position]
        return value.value if isinstance(value, ast.Constant) else None
    return "r"


def text_problems(source: str) -> list[str]:
    """Every text open, read, write or pipe in `source` that leaves its encoding
    or its line ending to the system."""
    problems = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or _unpacks(node):
            continue
        func, named = node.func, _keywords(node)
        code = ast.unparse(node)
        attribute = func.attr if isinstance(func, ast.Attribute) else None
        if (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                and func.value.id == atomic_write.__name__):
            # The harness's own whole-file write, which names both itself.
            continue
        if attribute == "read_text" and ENCODING not in named:
            problems.append(f"reads text in the system's encoding: {code}")
        elif attribute == "write_text":
            if ENCODING not in named:
                problems.append(f"writes text in the system's encoding: {code}")
            if NEWLINE not in named:
                problems.append(f"writes the system's line endings: {code}")
        elif ((isinstance(func, ast.Name) and func.id == "open")
              or attribute in ("open", "fdopen")):
            position = 0 if attribute == "open" else 1
            mode = _mode(node, position)
            if mode is None or "b" in mode:
                continue
            if attribute == "open" and isinstance(func.value, ast.Name) \
                    and func.value.id in ("os", "tarfile", "zipfile", "io"):
                continue
            if ENCODING not in named:
                problems.append(f"opens text in the system's encoding: {code}")
            if set(mode) & set("wax+") and NEWLINE not in named:
                problems.append(f"writes the system's line endings: {code}")
        elif attribute in SUBPROCESS_CALLS or (
                isinstance(func, ast.Name) and func.id in SUBPROCESS_CALLS):
            texts = any(keyword.arg in TEXT_FLAGS and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value for keyword in node.keywords)
            if texts and ENCODING not in named:
                problems.append(f"decodes a child's output in the system's encoding: {code}")
    return problems


#: The definitions a name bound inside is bound for, and no further: each is a
#: scope of its own, which a definition nested in it also sees.
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _is_relative(node: ast.AST, bound: set[str]) -> bool:
    """Whether `node` is a relative path: a `relative_to` call, a name bound to
    one in a scope that sees it, or a `/`-join built on one."""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "relative_to"):
        return True
    if isinstance(node, ast.Name):
        return node.id in bound
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _is_relative(node.left, bound)
    return False


def _own_nodes(scope: ast.AST):
    """Every node inside `scope` that no definition nested in it holds; each
    nested definition is yielded itself, so it can be read as a scope."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _bindings(node: ast.AST) -> tuple[list[str], ast.AST | None]:
    """The names `node` binds and the value it binds them to, where it binds any."""
    if isinstance(node, ast.Assign):
        return ([target.id for target in node.targets
                 if isinstance(target, ast.Name)], node.value)
    if isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None \
            and isinstance(node.target, ast.Name):
        return [node.target.id], node.value
    return [], None


def _bound_relative(scope: ast.AST, inherited: set[str]) -> set[str]:
    """`inherited` with every name `scope` binds to a relative path."""
    bound = set(inherited)
    while True:
        grown = set(bound)
        for node in _own_nodes(scope):
            names, value = _bindings(node)
            if value is not None and _is_relative(value, grown):
                grown.update(names)
        if grown == bound:
            return bound
        bound = grown


def _rendered(node: ast.AST) -> ast.AST | None:
    """What `node` renders as text: the argument of a `str()`, or the value an
    f-string interpolates. None where it renders nothing."""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "str" and node.args):
        return node.args[0]
    if isinstance(node, ast.FormattedValue):
        return node.value
    return None


def path_problems(source: str) -> list[str]:
    """Every relative path in `source` rendered with the system's separator.

    Rendered by `str()` or interpolated into an f-string, where what is
    rendered is a `relative_to` call, a name bound from one, or a `/`-join
    built on either, rather than its `as_posix()`. Each problem opens with the
    definition it is in, `in <name>:`, which is what an exemption names.
    """
    problems: list[str] = []

    def visit(scope: ast.AST, inherited: set[str], where: str) -> None:
        bound = _bound_relative(scope, inherited)
        for node in _own_nodes(scope):
            if isinstance(node, SCOPES):
                visit(node, bound, getattr(node, "name", "<lambda>"))
                continue
            rendered = _rendered(node)
            if rendered is not None and _is_relative(rendered, bound):
                shown = (ast.unparse(node) if isinstance(node, ast.Call)
                         else "f'{" + ast.unparse(rendered) + "}'")
                problems.append(f"in {where}: renders a relative path with the "
                                f"system's separator: {shown}")

    visit(ast.parse(source), set(), "<module>")
    return problems


#: The renders the separator rule is not held to, by the source and the
#: definition each is in, with why. Each is one the rule reports, which a test
#: below shows, so an exemption cannot outlive the render it is for.
EXEMPT_RENDERS = {
    ("orchestration/plan_run_offer.py", "_typed_path"): (
        "the script's path in the command printed for a person to paste, which "
        "is written in the running system's own form because that is how the "
        "shell a person types it into reads a path; it is never written into a "
        "record, an event, a prompt or a git argument"),
}


def exempt(relative: str, problem: str) -> bool:
    """Whether `problem`, reported in the source at `relative`, is exempt."""
    return any(relative == source and problem.startswith(f"in {where}:")
               for source, where in EXEMPT_RENDERS)


def harness_sources() -> list[Path]:
    sources = []
    for directory in SOURCE_DIRECTORIES:
        for path in sorted((HARNESS_ROOT / directory).iterdir()):
            if path.is_file() and (path.suffix == ".py" or (
                    path.read_bytes()[:2] == b"#!"
                    and b"python" in path.read_bytes().split(b"\n", 1)[0])):
                sources.append(path)
    return sources


def test_the_rules_read_every_source_directory():
    read = {path.parent.name for path in harness_sources()}
    assert read == set(SOURCE_DIRECTORIES)


@pytest.mark.parametrize("rule", [text_problems, path_problems],
                         ids=["encoding and line endings", "separators"])
def test_the_harness_source_leaves_no_encoding_line_ending_or_separator_to_the_system(rule):
    problems = []
    for path in harness_sources():
        relative = path.relative_to(HARNESS_ROOT).as_posix()
        problems += [f"{relative}: {problem}"
                     for problem in rule(path.read_text(encoding="utf-8"))
                     if not exempt(relative, problem)]
    assert problems == []


@pytest.mark.parametrize("source, where", sorted(EXEMPT_RENDERS))
def test_each_exempt_render_is_one_the_rule_reports_and_says_why(source, where):
    # The control for the exemption the assertion above spends: the rule does
    # report the render, so the exemption is what passes it, and it says why.
    assert EXEMPT_RENDERS[source, where].strip()
    reported = path_problems((HARNESS_ROOT / source).read_text(encoding="utf-8"))
    assert any(problem.startswith(f"in {where}:") for problem in reported), reported
    assert all(exempt(source, problem) for problem in reported
               if problem.startswith(f"in {where}:"))
    assert not exempt("orchestration/elsewhere.py", f"in {where}: anything")


PLANTED_TEXT = {
    "a read naming no encoding": "Path('x').read_text()\n",
    "a write naming no encoding": "Path('x').write_text('t', newline='\\n')\n",
    "a write naming no line ending": "Path('x').write_text('t', encoding='utf-8')\n",
    "an open for reading naming no encoding": "open('x')\n",
    "an open for appending naming no line ending": "open('x', 'a', encoding='utf-8')\n",
    "a path opened for writing naming neither": "Path('x').open('w')\n",
    "a descriptor opened as text naming no encoding": "os.fdopen(3, 'w', newline='\\n')\n",
    "a child read as text in the system's encoding":
        "subprocess.run(['git', 'log'], capture_output=True, text=True)\n",
    "a bounded child read as text in the system's encoding":
        "process_tree.start(['x'], stdout=subprocess.PIPE, universal_newlines=True)\n",
}


@pytest.mark.parametrize("name", sorted(PLANTED_TEXT))
def test_the_text_rule_reports_each_planted_violation(name):
    assert text_problems(PLANTED_TEXT[name]), name


def test_the_text_rule_passes_what_the_harness_writes_and_reports_its_twin():
    good = ("Path('x').read_text(encoding='utf-8')\n"
            "Path('x').write_text('t', encoding='utf-8', newline='\\n')\n"
            "open('x', 'rb')\nopen('x', 'a', encoding='utf-8', newline='\\n')\n"
            "subprocess.run(['git'], text=True, encoding='utf-8', errors='replace')\n")
    assert text_problems(good) == []
    assert text_problems(good.replace(", newline='\\n')", ")"))
    # The harness's own whole-file write names both itself, and is passed.
    assert text_problems("atomic_write.write_text(path, text)\n") == []


def test_the_separator_rule_reports_a_planted_violation_and_passes_its_twin():
    assert path_problems("str(path.relative_to(root))\n")
    assert path_problems("path.relative_to(root).as_posix()\n") == []


#: Each form a relative path was rendered in with the system's separator,
#: planted, beside its twin written with forward slashes, which passes.
PLANTED_RENDERS = {
    "a relative path interpolated into an f-string": (
        "text = f'kept at {path.relative_to(root)}'\n",
        "text = f'kept at {path.relative_to(root).as_posix()}'\n"),
    "a name bound from relative_to, rendered by str": (
        "def render(path, root):\n"
        "    relative = path.relative_to(root)\n"
        "    return str(relative)\n",
        "def render(path, root):\n"
        "    relative = path.relative_to(root)\n"
        "    return relative.as_posix()\n"),
    "a name bound from relative_to, interpolated into an f-string": (
        "def render(path, root):\n"
        "    relative: Path = path.relative_to(root)\n"
        "    return f'archived under {relative}'\n",
        "def render(path, root):\n"
        "    relative: Path = path.relative_to(root)\n"
        "    return f'archived under {relative.as_posix()}'\n"),
    "a /-join built from a relative path, rendered by str": (
        "text = str(path.relative_to(root) / 'entry-1')\n",
        "text = (path.relative_to(root) / 'entry-1').as_posix()\n"),
    "a /-join built from a bound name, interpolated into an f-string": (
        "def render(path, root):\n"
        "    relative = path.relative_to(root)\n"
        "    return f'{relative / \"entry-1\"}'\n",
        "def render(path, root):\n"
        "    relative = path.relative_to(root)\n"
        "    return f'{(relative / \"entry-1\").as_posix()}'\n"),
    "a name bound to a /-join built from one, seen by a nested definition": (
        "def render(path, root):\n"
        "    child = path.relative_to(root) / 'entry-1'\n"
        "    def shown():\n"
        "        return str(child)\n"
        "    return shown()\n",
        "def render(path, root):\n"
        "    child = path.relative_to(root) / 'entry-1'\n"
        "    def shown():\n"
        "        return child.as_posix()\n"
        "    return shown()\n"),
}


@pytest.mark.parametrize("name", sorted(PLANTED_RENDERS))
def test_the_separator_rule_reports_each_planted_form_and_passes_its_twin(name):
    planted, twin = PLANTED_RENDERS[name]
    assert path_problems(planted), name
    assert path_problems(twin) == [], name


def test_a_name_bound_in_one_definition_is_not_read_in_another():
    # The rule reads a binding only where it is seen: a parameter of the same
    # name in another definition is not a relative path, and is not reported,
    # while the same render inside the binding definition is.
    source = ("def bind(path, root):\n"
              "    relative = path.relative_to(root)\n"
              "    return relative.as_posix()\n\n\n"
              "def elsewhere(relative):\n"
              "    return str(relative)\n")
    assert path_problems(source) == []
    assert path_problems(source.replace("return relative.as_posix()",
                                        "return str(relative)"))
