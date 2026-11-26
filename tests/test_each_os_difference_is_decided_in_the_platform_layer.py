"""Every operating-system difference is decided in the platform layer, and
nowhere else.

The harness runs on macOS, Linux and Windows. The architecture standard says
which modules may know that: the platform layer, the modules
`orchestration/operating_system.py` names in `LAYER`. No other module under
`orchestration/`, `scripts/` or `hooks/` asks which system it is on, imports a
module that exists on one system only, or names a process-creation setting
only one system honours; it calls the layer. And one module holds the stop of
a command and everything it started, so no other module names the POSIX-only
calls and signals that stop is made of.

This module holds that rule over the shipped source, which is its subject, and
shows each kind of violation reported by the same reader against a source
planted with it — a planted import, a planted question, a planted setting, a
planted stop — and against the real source of a layer module read as if it
were outside the layer, so the exemption is shown to be what keeps the layer's
own code from being reported rather than a reader that sees nothing.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

import operating_system

HARNESS_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = HARNESS_ROOT / "orchestration"
SCRIPTS = HARNESS_ROOT / "scripts"
HOOKS = HARNESS_ROOT / "hooks"

#: Modules that exist on one system only. The POSIX ones are absent from a
#: Windows interpreter, and the Windows ones from every other.
ONE_SYSTEM_MODULES = frozenset({
    "fcntl", "termios", "tty", "pty", "resource", "grp", "pwd", "posix",
    "syslog", "crypt", "spwd", "nis", "readline", "curses", "_curses",
    "msvcrt", "winreg", "_winreg", "_winapi", "winsound", "nt", "_overlapped",
})

#: The attributes that answer which system a process is on, by the module
#: they are read from.
SYSTEM_QUESTIONS = frozenset({
    ("os", "name"), ("os", "uname"), ("sys", "platform"),
    ("sys", "getwindowsversion"), ("platform", "system"),
    ("platform", "platform"), ("platform", "uname"), ("platform", "win32_ver"),
    ("platform", "win32_edition"), ("platform", "mac_ver"),
    ("platform", "freedesktop_os_release"),
})

#: The process-creation settings only one system honours: the `Popen`
#: keywords only POSIX takes or only Windows takes, and the Windows creation
#: flags and start-up structures `subprocess` defines there.
ONE_SYSTEM_SETTINGS = frozenset({
    "start_new_session", "preexec_fn", "process_group", "pass_fds",
    "restore_signals", "creationflags", "startupinfo",
})
ONE_SYSTEM_SETTING_NAMES = frozenset({
    "CREATE_NEW_PROCESS_GROUP", "CREATE_NEW_CONSOLE", "CREATE_NO_WINDOW",
    "DETACHED_PROCESS", "CREATE_BREAKAWAY_FROM_JOB", "STARTUPINFO",
    "STARTF_USESHOWWINDOW", "STARTF_USESTDHANDLES",
})

#: What the stop of a process tree is made of on POSIX, which exists there
#: only: the group calls and the signals Windows does not define.
ONE_SYSTEM_STOP = frozenset({
    ("os", "killpg"), ("os", "getpgid"), ("os", "setsid"), ("os", "setpgrp"),
    ("os", "getpgrp"), ("os", "tcgetpgrp"), ("os", "fork"), ("os", "forkpty"),
    ("signal", "SIGKILL"), ("signal", "SIGHUP"), ("signal", "SIGQUIT"),
    ("signal", "SIGALRM"), ("signal", "SIGCHLD"), ("signal", "SIGTSTP"),
    ("signal", "SIGCONT"), ("signal", "SIGTTOU"), ("signal", "SIGTTIN"),
    ("signal", "SIGUSR1"), ("signal", "SIGUSR2"), ("signal", "SIGWINCH"),
    ("signal", "CTRL_C_EVENT"), ("signal", "CTRL_BREAK_EVENT"),
})

IMPORTS = "imports a module that exists on one system only"
ASKS = "asks which system it is on"
SETTING = "names a process-creation setting only one system honours"
STOP = "names a stop only one system has"
KINDS = (IMPORTS, ASKS, SETTING, STOP)


def _module_names(tree: ast.Module) -> dict[str, str]:
    """Each local name the source binds to a module by `import`, and the module."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                names[alias.asname or top] = alias.name if alias.asname else top
    return names


def _imported_module(node: ast.Call) -> str | None:
    """The module an `importlib.import_module` or `__import__` call names, if literal."""
    func = node.func
    called = (func.attr if isinstance(func, ast.Attribute)
              else func.id if isinstance(func, ast.Name) else "")
    if called not in ("import_module", "__import__") or not node.args:
        return None
    first = node.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def violations(source: str) -> list[tuple[str, str]]:
    """Every place in `source` that decides an operating-system difference.

    Each is the kind, one of `KINDS`, and the code it was found in.
    """
    tree = ast.parse(source)
    modules = _module_names(tree)
    found: list[tuple[str, str]] = []

    def qualified(node: ast.AST) -> tuple[str, str] | None:
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in modules):
            return modules[node.value.id], node.attr
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in ONE_SYSTEM_MODULES:
                    found.append((IMPORTS, f"import {alias.name}"))
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            if top in ONE_SYSTEM_MODULES:
                found.append((IMPORTS, f"from {node.module} import ..."))
            for alias in node.names:
                pair = (node.module, alias.name)
                if pair in SYSTEM_QUESTIONS:
                    found.append((ASKS, f"from {node.module} import {alias.name}"))
                if pair in ONE_SYSTEM_STOP:
                    found.append((STOP, f"from {node.module} import {alias.name}"))
                if alias.name in ONE_SYSTEM_SETTING_NAMES:
                    found.append((SETTING, f"from {node.module} import {alias.name}"))
        elif isinstance(node, ast.Call):
            named = _imported_module(node)
            if named and named.split(".")[0] in ONE_SYSTEM_MODULES:
                found.append((IMPORTS, ast.unparse(node)))
            for keyword in node.keywords:
                if keyword.arg in ONE_SYSTEM_SETTINGS:
                    found.append((SETTING, ast.unparse(node)))
        elif isinstance(node, ast.Attribute):
            pair = qualified(node)
            if pair in SYSTEM_QUESTIONS:
                found.append((ASKS, ast.unparse(node)))
            elif pair in ONE_SYSTEM_STOP:
                found.append((STOP, ast.unparse(node)))
            elif node.attr in ONE_SYSTEM_SETTING_NAMES:
                found.append((SETTING, ast.unparse(node)))
        elif isinstance(node, ast.Name) and node.id in ONE_SYSTEM_SETTING_NAMES:
            found.append((SETTING, node.id))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and node.value in ONE_SYSTEM_SETTINGS):
            # A setting handed over by name, as `Popen(**{"start_new_session": True})`.
            found.append((SETTING, repr(node.value)))
    return found


def _is_python_script(path: Path) -> bool:
    first = path.read_text(encoding="utf-8").split("\n", 1)[0]
    return first.startswith("#!") and "python" in first


def shipped_modules() -> list[Path]:
    """Every Python module the rule covers: orchestration/, scripts/ and hooks/."""
    modules = sorted(ORCHESTRATION.glob("*.py"))
    modules += sorted(path for path in SCRIPTS.iterdir()
                      if path.is_file() and _is_python_script(path))
    modules += sorted(HOOKS.glob("*.py"))
    return modules


def layer_modules() -> set[Path]:
    """The platform layer's modules, as `operating_system.LAYER` declares them."""
    return {ORCHESTRATION / f"{name}.py" for name in operating_system.LAYER}


def problems_outside_the_layer(modules, layer) -> list[str]:
    """Every violation in a module of `modules` that is not one of `layer`."""
    problems = []
    for path in modules:
        if path in layer:
            continue
        for kind, code in violations(path.read_text(encoding="utf-8")):
            problems.append(
                f"{path.relative_to(HARNESS_ROOT).as_posix()} {kind}: {code}")
    return problems


def test_the_rule_covers_every_module_under_the_three_directories():
    # The scan has something to read in each place the rule names, the
    # extensionless scripts among them, and the layer it exempts exists.
    covered = shipped_modules()
    for directory in (ORCHESTRATION, SCRIPTS, HOOKS):
        assert any(path.parent == directory for path in covered), directory
    assert SCRIPTS / "l5-run" in covered
    assert layer_modules() <= set(covered)
    for path in layer_modules():
        assert path.is_file(), path


def test_no_module_outside_the_platform_layer_decides_an_os_difference():
    assert problems_outside_the_layer(shipped_modules(), layer_modules()) == []


# --------------------------------------------------------------------------
# Controls: the same reader reports each kind of violation planted in a
# source, and reports a layer module's own code once it is read as outside.
# --------------------------------------------------------------------------

PLANTED = {
    IMPORTS: (
        "import fcntl\n",
        "import os\n\ndef f():\n    import msvcrt\n    return msvcrt\n",
        "from termios import tcflush\n",
        "import importlib\nlock = importlib.import_module('fcntl')\n",
    ),
    ASKS: (
        "import os\nWINDOWS = os.name == 'nt'\n",
        "import sys\nif sys.platform == 'win32':\n    pass\n",
        "import platform\nNAME = platform.system()\n",
        "from sys import platform\n",
    ),
    SETTING: (
        "import subprocess\nsubprocess.Popen(['x'], start_new_session=True)\n",
        "import subprocess\nsubprocess.run(['x'], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)\n",
        "import subprocess\nOPTIONS = {'start_new_session': True}\nsubprocess.Popen(['x'], **OPTIONS)\n",
        "from subprocess import CREATE_NO_WINDOW\n",
    ),
    STOP: (
        "import os, signal\nos.killpg(os.getpgid(1), signal.SIGKILL)\n",
        "from os import killpg\n",
        "import signal as s\nKILL = s.SIGKILL\n",
    ),
}


@pytest.mark.parametrize("kind,source", [
    (kind, source) for kind, sources in PLANTED.items() for source in sources])
def test_the_reader_reports_each_kind_of_violation_planted_in_a_source(
        kind: str, source: str):
    assert kind in [found for found, _ in violations(source)], source


def test_every_kind_has_a_planted_control():
    assert set(PLANTED) == set(KINDS)


def test_a_source_deciding_nothing_is_reported_for_nothing_and_its_control_is():
    # The absence the tree-wide test asserts, on a source of this module's own,
    # beside the same source with one setting added.
    clean = "import os\nimport subprocess\nsubprocess.run(['git', 'status'], env=dict(os.environ))\n"
    assert violations(clean) == []
    planted = clean.replace("env=", "start_new_session=True, env=")
    assert [kind for kind, _ in violations(planted)] == [SETTING]


def test_the_layer_is_exempt_by_its_declaration_and_nothing_else():
    # The layer's own modules, read once as the layer and once as if no module
    # were declared to be in it: the same code is reported the second time, so
    # it is the declaration in LAYER that keeps the shipped tree green rather
    # than a reader that cannot see what those modules do.
    layer = sorted(layer_modules())
    assert problems_outside_the_layer(layer, set(layer)) == []
    reported = problems_outside_the_layer(layer, set())
    assert reported
    assert all(any(line.startswith(path.relative_to(HARNESS_ROOT).as_posix())
                   for path in layer) for line in reported)


def test_the_layer_holds_the_decisions_the_rule_moves_there():
    # Read in the other direction: the decisions are in the layer, so the
    # exemption is spent on modules that actually make them.
    decided = {kind for path in layer_modules()
               for kind, _ in violations(path.read_text(encoding="utf-8"))}
    assert decided == set(KINDS)
