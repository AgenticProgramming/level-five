"""The suite loads on a system without the Unix-only modules.

The testing standard says the suite runs on Windows as well as on macOS and
Linux, and a test module that imports `pty`, `termios` or `fcntl` where it
loads stops the whole suite from loading on Windows, not one test. So every
module under `tests/` imports such a module, where it needs one, where it is
used, or binds it through `conftest.module_where_it_exists`, which stands in a
module that says what is missing when a test there uses it.

This is held on any machine by importing every module under `tests/` in a
child interpreter in which an import of a Unix-only module made from the
repository's own source — the suite's or the harness's — fails exactly as it
would on Windows. The standard library's own imports, which take their Windows
branch there, are left alone. A planted module importing one where it loads is
reported, beside the same module binding it through conftest, which is not.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from test_every_entry_point_starts_without_a_module_only_unix_has import UNIX_ONLY

TESTS_DIR = Path(__file__).resolve().parent
HARNESS_ROOT = TESTS_DIR.parent

#: The child: a finder refusing a Unix-only import made from a file under
#: the root it is given, then each named module imported, and the failures
#: printed as one JSON object.
IMPORTER = """\
import importlib.abc, json, os, sys
root, tests, suite, orchestration = (os.path.realpath(path) for path in sys.argv[1:5])
names = sys.argv[5:]
sys.path[:0] = [tests, suite, orchestration]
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
        if name.split(".")[0] in unix_only:
            where = importer()
            if where.startswith(root + os.sep):
                raise ModuleNotFoundError(
                    "No module named " + repr(name) + ", imported by " + where,
                    name=name)
        return None

sys.meta_path.insert(0, WindowsHasNoSuchModule())
for loaded in [m for m in sys.modules if m.split(".")[0] in unix_only]:
    if loaded != "posix":
        del sys.modules[loaded]
failed = {{}}
for name in names:
    try:
        __import__(name)
    except BaseException as error:
        failed[name] = type(error).__name__ + ": " + str(error)
print(json.dumps(failed))
""".format(unix_only=UNIX_ONLY)


def modules_that_do_not_load(tests: Path, root: Path, names: list[str]) -> dict[str, str]:
    ran = subprocess.run(
        [sys.executable, "-c", IMPORTER, str(root), str(tests), str(TESTS_DIR),
         str(HARNESS_ROOT / "orchestration"), *names],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=tests)
    assert ran.returncode == 0, ran.stderr
    return json.loads(ran.stdout.strip().splitlines()[-1])


def test_every_module_under_tests_loads_without_the_unix_only_modules():
    names = ["conftest", *sorted(path.stem for path in TESTS_DIR.glob("test_*.py"))]
    assert len(names) > 1
    assert modules_that_do_not_load(TESTS_DIR, HARNESS_ROOT, names) == {}


def test_a_module_importing_one_where_it_loads_is_reported(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_planted_terminal.py").write_text(
        "import pty\n\n\ndef test_it():\n    pty.openpty()\n", encoding="utf-8")
    (tests / "test_planted_bound.py").write_text(
        "import conftest\n\npty = conftest.module_where_it_exists('pty')\n\n\n"
        "def test_it():\n    pty.openpty()\n", encoding="utf-8")
    # The suite's own conftest is found beside them, as it is for every module.
    failed = modules_that_do_not_load(
        tests, tmp_path, ["test_planted_terminal", "test_planted_bound"])
    assert list(failed) == ["test_planted_terminal"], failed
