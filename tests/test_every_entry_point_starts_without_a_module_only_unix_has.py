"""Every entry point loads without a module that exists only on Unix, and
starts with the one call that readies its streams for every system.

On Windows the harness used to stop at start-up, because its entry points
loaded `fcntl`, `termios`, `tty` and `select`-on-stdin code where they were
imported. Now every Unix-only module is imported, where it is needed at all,
inside the platform layer's Unix half, so nothing an entry point loads at
import names one. This is checked on any machine by loading each entry point
in a child interpreter in which an import of a Unix-only module made by the
harness's own source fails exactly as it would on Windows; the standard
library's own imports, which take their Windows branch there, are left alone.

Each command-line entry point's main block also opens with
`launching.startup()`, which makes its standard streams UTF-8 and, on Windows,
keeps the current directory out of program lookup, before anything else runs.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import launching

HARNESS_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = HARNESS_ROOT / "orchestration"
SCRIPTS = HARNESS_ROOT / "scripts"
HOOKS = HARNESS_ROOT / "hooks"
BRIEF_FILING = ORCHESTRATION / "brief_filing.py"

#: Modules a Windows interpreter does not have.
UNIX_ONLY = ("fcntl", "termios", "tty", "pty", "resource", "grp", "pwd",
             "syslog", "crypt", "readline", "curses", "posix")

#: The marker the child prints where a blocked import was attempted.
BLOCKED = "a module only Unix has was imported by"

#: The child: a finder refusing a Unix-only import made from a file under one
#: of the directories it is given, then the entry point loaded as a module.
LOADER = """\
import importlib.abc, importlib.machinery, importlib.util, os, sys
directories = [os.path.realpath(d) for d in sys.argv[2:]]
unix_only = set({unix_only!r})

def importer():
    frame = sys._getframe(2)
    while frame is not None:
        name = frame.f_code.co_filename
        if not name.startswith("<") and "importlib" not in name:
            return os.path.realpath(name)
        frame = frame.f_back
    return ""

class WindowsHasNoSuchModule(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] not in unix_only:
            return None
        where = importer()
        if any(where.startswith(d + os.sep) for d in directories):
            print({blocked!r}, where, "importing", name, file=sys.stderr)
            raise ModuleNotFoundError("No module named " + repr(name), name=name)
        return None

sys.meta_path.insert(0, WindowsHasNoSuchModule())
for loaded in [m for m in sys.modules if m.split(".")[0] in unix_only]:
    if loaded != "posix":
        del sys.modules[loaded]
path = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("entry_point_under_test", path)
spec = importlib.util.spec_from_loader("entry_point_under_test", loader)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
loader.exec_module(module)
print("loaded")
""".format(unix_only=UNIX_ONLY, blocked=BLOCKED)


def load_without_unix_modules(entry_point: Path, *directories: Path):
    return subprocess.run(
        [sys.executable, "-c", LOADER, str(entry_point), *map(str, directories)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=entry_point.parent)


def is_python_script(path: Path) -> bool:
    first = path.read_text(encoding="utf-8").split("\n", 1)[0]
    return first.startswith("#!") and "python" in first


SCRIPT_ENTRY_POINTS = sorted(path for path in SCRIPTS.iterdir()
                             if path.is_file() and is_python_script(path))
HOOK_ENTRY_POINTS = sorted(HOOKS.glob("*.py"))
ENTRY_POINTS = [*SCRIPT_ENTRY_POINTS, BRIEF_FILING, *HOOK_ENTRY_POINTS]


def test_the_entry_points_are_found():
    assert SCRIPTS / "l5-run" in SCRIPT_ENTRY_POINTS
    assert HOOK_ENTRY_POINTS
    assert BRIEF_FILING.is_file()


@pytest.mark.parametrize("entry_point", ENTRY_POINTS, ids=lambda path: path.name)
def test_an_entry_point_loads_where_the_unix_only_modules_do_not_exist(entry_point):
    loaded = load_without_unix_modules(entry_point, ORCHESTRATION, SCRIPTS, HOOKS)
    assert BLOCKED not in loaded.stderr, loaded.stderr
    assert loaded.returncode == 0, loaded.stderr
    assert loaded.stdout.strip().endswith("loaded")


def test_an_entry_point_that_loads_a_unix_only_module_is_reported(tmp_path):
    # The control: a planted entry point importing one of them where it loads,
    # and one importing a harness module that does, are both stopped there.
    planted = tmp_path / "l5-planted"
    planted.write_text("#!/usr/bin/env python3\nimport termios\n", encoding="utf-8")
    refused = load_without_unix_modules(planted, tmp_path)
    assert BLOCKED in refused.stderr and refused.returncode != 0
    helper = tmp_path / "helper_module.py"
    helper.write_text("import fcntl\n", encoding="utf-8")
    through = tmp_path / "l5-through"
    through.write_text(f"import sys\nsys.path.insert(0, {str(tmp_path)!r})\n"
                       "import helper_module\n", encoding="utf-8")
    refused = load_without_unix_modules(through, tmp_path)
    assert BLOCKED in refused.stderr and refused.returncode != 0
    # And a lazy import inside a function, as the platform layer's halves
    # make, is not loaded by loading the module.
    lazy = tmp_path / "l5-lazy"
    lazy.write_text("def lock():\n    import fcntl\n    return fcntl\n", encoding="utf-8")
    assert load_without_unix_modules(lazy, tmp_path).returncode == 0


# --------------------------------------------------------------------------
# The start-up call opens every command-line entry point's main block.
# --------------------------------------------------------------------------

#: The call, read off the platform layer's own definition of it.
STARTUP_MODULE = launching.__name__
STARTUP_CALL = launching.startup.__name__


def main_block(source: str) -> ast.If | None:
    """The module-level `if __name__ == "__main__":` block that runs the entry point."""
    for node in ast.parse(source).body:
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Name)
                and node.test.left.id == "__name__"
                and len(node.test.comparators) == 1
                and isinstance(node.test.comparators[0], ast.Constant)
                and node.test.comparators[0].value == "__main__"):
            return node
    return None


def opens_with_startup(source: str) -> bool:
    block = main_block(source)
    if block is None or not block.body:
        return False
    first = block.body[0]
    return (isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
            and isinstance(first.value.func, ast.Attribute)
            and first.value.func.attr == STARTUP_CALL
            and isinstance(first.value.func.value, ast.Name)
            and first.value.func.value.id == STARTUP_MODULE)


COMMAND_LINE_ENTRY_POINTS = [*SCRIPT_ENTRY_POINTS, BRIEF_FILING]


@pytest.mark.parametrize("entry_point", COMMAND_LINE_ENTRY_POINTS,
                         ids=lambda path: path.name)
def test_a_command_line_entry_point_makes_the_startup_call_before_anything_else(
        entry_point):
    source = entry_point.read_text(encoding="utf-8")
    assert main_block(source) is not None, entry_point
    assert opens_with_startup(source), entry_point


def test_a_main_block_that_does_anything_first_is_reported():
    call = f"{STARTUP_MODULE}.{STARTUP_CALL}()"
    good = (f'import {STARTUP_MODULE}\n\nif __name__ == "__main__":\n'
            f"    {call}\n    main()\n")
    assert opens_with_startup(good)
    late = (f'import {STARTUP_MODULE}\n\nif __name__ == "__main__":\n'
            f"    main()\n    {call}\n")
    missing = 'if __name__ == "__main__":\n    main()\n'
    assert not opens_with_startup(late)
    assert not opens_with_startup(missing)
    assert not opens_with_startup("main()\n")
