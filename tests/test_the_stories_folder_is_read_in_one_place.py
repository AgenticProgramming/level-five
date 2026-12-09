"""The stories folder's default, the reading of the setting that names the stories folder, and the configuration file's path are each written in one place: the configuration module.

Every module that found, listed or read a story artifact used to type the
stories folder's default for itself and read the setting naming the folder
out of the configuration itself, and every module that named the
configuration file typed its path. Two copies of one fact drift apart, and
one did: the planner was told to write into the default folder even where a
repository configured another. Since the story planned from the brief filed
under 668, the configuration module declares the default once, beside the
one reading of the setting, and declares the configuration file's path once,
and every other module asks there.

This module holds that over the shipped source, which is its subject: no
module under orchestration/, scripts/ or hooks/ other than the configuration
module types the stories folder's default, reads the stories-folder setting
out of a configuration, or types the configuration file's path. Prose may
name all three: a docstring, a bare string standing as documentation, and a
comment are not code. It leaves alone a path built from a variable, such as a
directory joined to a name read from a list, which writes neither path out.

What is looked for is derived rather than typed here: the setting's key from
the one reading itself, asked of a configuration that records what it is
asked; the default from that reading's declaration; and the configuration
file's path from its declaration. The shipped modules come from the walker
the platform-layer scan shares, and a read of a key out of a configuration is
recognised by the scan of the keys the harness reads.

Every absence asserted has its control: each kind planted in a source, in
each form a path is written in, is reported by the same reader; a source
naming all three in prose alone is reported for nothing, beside the same
names written as code, which are reported; and the configuration module's
own source, read as if it were not exempt, is reported for each kind, so it
is the exemption that keeps the shipped tree green and not a reader that sees
nothing.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path, PurePosixPath

import pytest

import harness_config
from test_config_keys_are_obeyed import keys_read_in
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    HOOKS,
    ORCHESTRATION,
    SCRIPTS,
    shipped_modules,
)

#: The one module allowed to write the three down.
THE_CONFIGURATION_MODULE = Path(harness_config.__file__).resolve()


class _Asking(dict):
    """A configuration holding nothing, recording each key asked of it."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list = []

    def get(self, key, default=None):
        self.asked.append(key)
        return default

    def __getitem__(self, key):
        self.asked.append(key)
        raise KeyError(key)

    def __contains__(self, key) -> bool:
        self.asked.append(key)
        return False


def the_setting() -> str:
    """The key the one reading of the stories folder reads, as it asks it.

    Refused unless it asks exactly one key and the configuration schema
    declares it: a scan for reads of a key nothing reads finds nothing.
    """
    probe = _Asking()
    harness_config.stories_dir(probe)
    asked = set(probe.asked)
    assert len(asked) == 1, f"the one reading asked {sorted(map(repr, asked))}"
    (key,) = asked
    assert key in harness_config.declared_config_keys(), key
    return key


SETTING = the_setting()
DEFAULT = harness_config.DEFAULT_STORIES_DIR
CONFIG_PATH = harness_config.CONFIG_PATH.as_posix()

DEFAULT_KIND = "types the stories folder's default"
READS_KIND = "reads the stories-folder setting out of a configuration"
CONFIG_KIND = "types the configuration file's path"
KINDS = (DEFAULT_KIND, READS_KIND, CONFIG_KIND)


def _spelling(path: str) -> re.Pattern:
    """A path written out, its parts separated by either slash, and not as a
    part of a longer name."""
    parts = PurePosixPath(path).parts
    assert len(parts) > 1, path
    return re.compile(r"(?<![\w.-])" + r"[/\\]+".join(map(re.escape, parts))
                      + r"(?!\.?[\w-])")


SPELLINGS = {DEFAULT_KIND: _spelling(DEFAULT), CONFIG_KIND: _spelling(CONFIG_PATH)}

#: What stands for a part of a path that is not written as a string.
UNWRITTEN = "\0"

#: The calls that join their arguments into a path.
PATH_CALLS = frozenset({"Path", "PurePath", "PurePosixPath", "PureWindowsPath",
                        "joinpath", "join"})


def _called(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        # A string's own join joins words, not a path.
        if isinstance(func.value, ast.Constant):
            return ""
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _written(node: ast.AST) -> str:
    """The path `node` writes out, its parts joined as the expression joins
    them, with `UNWRITTEN` for every part that is not a string."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return f"{_written(node.left)}/{_written(node.right)}"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _written(node.left) + _written(node.right)
    if isinstance(node, ast.Call) and _called(node) in PATH_CALLS:
        parts = [_written(argument) for argument in node.args]
        if isinstance(node.func, ast.Attribute) and node.func.attr == "joinpath":
            parts.insert(0, _written(node.func.value))
        return "/".join(parts)
    if isinstance(node, (ast.Tuple, ast.List)):
        return "/".join(_written(element) for element in node.elts)
    if isinstance(node, ast.JoinedStr):
        return "".join(_written(part.value) if isinstance(part, ast.FormattedValue)
                       else _written(part) for part in node.values)
    return UNWRITTEN


def _prose(tree: ast.Module) -> set[int]:
    """Every node inside a string standing alone as a statement: a docstring,
    or a bare string documenting what precedes it. It does nothing, so it is
    prose rather than code."""
    found: set[int] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr)
                and isinstance(node.value, (ast.Constant, ast.JoinedStr))
                and (isinstance(node.value, ast.JoinedStr)
                     or isinstance(node.value.value, str))):
            found.update(id(inner) for inner in ast.walk(node.value))
    return found


def violations(path: Path) -> list[tuple[str, str]]:
    """Every place in the module at `path` that writes one of the three
    down, each as its kind, one of `KINDS`, and where it is."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    prose = _prose(tree)
    found: set[tuple[str, str]] = set()
    for node in ast.walk(tree):
        if id(node) in prose or not isinstance(node, ast.expr):
            continue
        written = _written(node)
        if written == UNWRITTEN:
            continue
        for kind, spelling in SPELLINGS.items():
            if spelling.search(written):
                found.add((kind, f"line {node.lineno}"))
    if SETTING in keys_read_in(path):
        found.add((READS_KIND, f"reads {SETTING!r}"))
    return sorted(found)


def problems(modules, exempt: set[Path]) -> list[str]:
    """Every violation in a module of `modules` that is not one of `exempt`."""
    found = []
    for path in modules:
        if path.resolve() in exempt:
            continue
        for kind, where in violations(path):
            found.append(f"{path.relative_to(HARNESS_ROOT).as_posix()} {kind}: {where}")
    return found


def test_no_module_but_the_configuration_module_writes_down_the_folder_its_reading_or_the_file():
    """Over every shipped module. The scan has something to read in each
    place the rule names, and the module it exempts is one of them; and that
    module, read as if it were not exempt, is reported for each kind, which
    is the control: the declarations and the one reading are found where
    they are, so it is the exemption that keeps the tree green."""
    covered = shipped_modules()
    for directory in (ORCHESTRATION, SCRIPTS, HOOKS):
        assert any(path.parent == directory for path in covered), directory
    assert THE_CONFIGURATION_MODULE in {path.resolve() for path in covered}

    assert problems(covered, {THE_CONFIGURATION_MODULE}) == []

    reported = problems([THE_CONFIGURATION_MODULE], set())
    assert {kind for kind in KINDS if any(f" {kind}: " in line for line in reported)} \
        == set(KINDS), reported


def test_the_one_reading_answers_the_configured_folder_as_written_or_the_default():
    """Nothing refused and nothing resolved: what the configuration names,
    whatever it is, and the default where it names nothing."""
    assert harness_config.stories_dir({}) == DEFAULT
    for configured in ("zzz-plans", "zzz-plans/held-here/", ["zzz-a", "zzz-b"]):
        assert harness_config.stories_dir({SETTING: configured}) == configured


# --------------------------------------------------------------------------
# Controls: each kind planted in a source, in each form a path is written in,
# is reported; prose naming all three is not, beside the same names as code.
# --------------------------------------------------------------------------

D0, D1 = PurePosixPath(DEFAULT).parts[0], "/".join(PurePosixPath(DEFAULT).parts[1:])
C0, C1 = PurePosixPath(CONFIG_PATH).parts[0], "/".join(PurePosixPath(CONFIG_PATH).parts[1:])
WINDOWS_DEFAULT = DEFAULT.replace("/", "\\\\")

PLANTED = {
    DEFAULT_KIND: {
        "a-string": f'STORIES = "{DEFAULT}"\n',
        "a-string-with-backslashes": f'STORIES = "{WINDOWS_DEFAULT}"\n',
        "a-joined-path": f'def where(root):\n    return root / "{D0}" / "{D1}"\n',
        "a-path-of-parts": f'from pathlib import Path\nSTORIES = Path("{D0}", "{D1}")\n',
        "parts-in-a-tuple": f'STORIES = ("{D0}", "{D1}")\n',
        "an-f-string": f'def where(root, name):\n    return f"{{root}}/{DEFAULT}/{{name}}.yaml"\n',
        "a-default-read-beside-a-key":
            f'def read(settings):\n    return settings.get("zzz", "{DEFAULT}")\n',
    },
    READS_KIND: {
        "a-get": f'def read(config):\n    return config.get("{SETTING}", "zzz")\n',
        "a-subscript": f'def read(config):\n    return config["{SETTING}"]\n',
        "a-get-through-a-name": f'KEY = "{SETTING}"\n\n\ndef read(config):\n'
                                f'    return config.get(KEY)\n',
        "inside-an-f-string": f'def where(config):\n    return f"{{config.get(\'{SETTING}\')}}/x"\n',
    },
    CONFIG_KIND: {
        "a-string": f'CONFIG = "{CONFIG_PATH}"\n',
        "a-joined-path": f'def where(root):\n    return root / "{C0}" / "{C1}"\n',
        "a-path-joined-to-a-name":
            f'from pathlib import Path\nCONFIG = Path("{C0}") / "{C1}"\n',
        "a-joinpath": f'def where(root):\n    return root.joinpath("{C0}", "{C1}")\n',
        "in-a-message": f'def refuse(root):\n    return f"No {CONFIG_PATH} under {{root}}"\n',
        "a-path-inside-an-f-string":
            f'def refuse(root):\n    return f"{{root / \'{C0}\' / \'{C1}\'}} is wrong"\n',
    },
}


def a_module(tmp_path: Path, source: str, name: str = "planted") -> Path:
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8")
    return path


#: A short name for each kind, for the ids of the cases below.
KIND_IDS = {DEFAULT_KIND: "the-default", READS_KIND: "the-reading",
            CONFIG_KIND: "the-configuration-path"}


def planted_cases() -> list:
    """Each kind and each form it is planted in, refused unless every kind
    is planted in at least one form: a kind with no planted case is a kind
    the scan is never shown to report."""
    assert all(PLANTED.get(kind) for kind in KINDS), sorted(PLANTED)
    return [pytest.param(kind, form, id=f"{KIND_IDS[kind]}-{form}")
            for kind, forms in PLANTED.items() for form in forms]


@pytest.mark.parametrize("kind,form", planted_cases())
def test_the_reader_reports_each_kind_planted_in_a_source(kind, form, tmp_path):
    reported = violations(a_module(tmp_path, PLANTED[kind][form]))
    assert kind in [found for found, _ in reported], (form, reported)


#: Prose naming all three: a module's, a function's and a class's docstring,
#: a bare string documenting a name, and a comment.
PROSE = (
    f'"""Reads {DEFAULT}/ through config.get("{SETTING}") and {CONFIG_PATH}."""\n'
    f'# {DEFAULT} and {CONFIG_PATH}, and config["{SETTING}"]\n'
    f'LIMIT = 1\n'
    f'"""Not {DEFAULT}, nor {CONFIG_PATH}."""\n\n\n'
    f'def read(settings):\n'
    f'    """Where config.get("{SETTING}", "{DEFAULT}") reads {CONFIG_PATH}."""\n'
    f'    return settings\n\n\n'
    f'class Reader:\n'
    f'    """{DEFAULT} and {CONFIG_PATH}."""\n'
)

#: The same names written as code.
AS_CODE = (
    f'STORIES = "{DEFAULT}"\n'
    f'CONFIG = "{CONFIG_PATH}"\n\n\n'
    f'def read(config):\n'
    f'    return config.get("{SETTING}")\n'
)


def test_prose_naming_all_three_is_reported_for_nothing_and_the_same_names_as_code_are(
        tmp_path):
    assert violations(a_module(tmp_path, PROSE, "prose")) == []
    reported = violations(a_module(tmp_path, PROSE + AS_CODE, "prose_and_code"))
    assert {kind for kind, _ in reported} == set(KINDS), reported
