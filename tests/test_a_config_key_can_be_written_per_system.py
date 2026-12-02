"""A configuration key can be written once per system.

A team on more than one system may need a key to differ by system — a test
command naming an interpreter by a Windows path on Windows and a POSIX path
elsewhere. A key written `key@windows` takes the place of `key` on Windows,
and `key@posix` does on macOS and Linux, list keys included. The choice is
made once, when the configuration is read, so every reader of the loaded
configuration sees one value and no suffix. A suffix naming neither system,
and a suffix on a key the harness does not read, are refused — on every
system, so a developer on a Mac also catches a mistyped Windows line — and
the refusal names the key.

The choice is tested on every machine by naming the system to the module,
and by telling the layer which system it is on for the loader, which names
none.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import harness_config
import operating_system
import per_system_config
from operating_system import POSIX, WINDOWS

from test_undeclared_config_keys import (  # noqa: F401 - fixtures used by name
    configure,
    run,
    sound_target,
    working_runner,
)

#: A key the harness reads, and a list key it reads, both taken from the
#: declaration rather than typed as a copy of it.
DECLARED = harness_config.declared_config_keys()
SCALAR_KEY = "test_command"
LIST_KEY = "architecture_docs"


def line_for(key: str, system: str) -> str:
    """How a line for `system` is written, from the module's own spelling."""
    return f"{key}{per_system_config.SEPARATOR}{per_system_config.SUFFIXES[system]}"


def other(system: str) -> str:
    return POSIX if system == WINDOWS else WINDOWS


def test_the_keys_this_module_writes_lines_for_are_ones_the_harness_reads():
    assert SCALAR_KEY in DECLARED
    assert LIST_KEY in DECLARED


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_a_line_for_this_system_takes_the_place_of_the_plain_key(system):
    config = {
        "workflow": "story-workflow",
        SCALAR_KEY: "plain",
        line_for(SCALAR_KEY, system): "mine",
        line_for(SCALAR_KEY, other(system)): "theirs",
        LIST_KEY: ["plain.md"],
        line_for(LIST_KEY, system): ["mine.md", "also-mine.md"],
    }
    resolved = per_system_config.resolve_lines(
        config, declared=DECLARED, system=system)
    assert resolved == {
        "workflow": "story-workflow",
        SCALAR_KEY: "mine",
        LIST_KEY: ["mine.md", "also-mine.md"],
    }
    # The plain keys keep the order they were written in.
    assert list(resolved) == ["workflow", SCALAR_KEY, LIST_KEY]


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_the_plain_key_stands_where_no_line_names_this_system(system):
    config = {SCALAR_KEY: "plain", line_for(SCALAR_KEY, other(system)): "theirs"}
    assert per_system_config.resolve_lines(
        config, declared=DECLARED, system=system) == {SCALAR_KEY: "plain"}


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_a_line_for_this_system_stands_alone_where_there_is_no_plain_key(system):
    config = {line_for(SCALAR_KEY, system): "mine"}
    assert per_system_config.resolve_lines(
        config, declared=DECLARED, system=system) == {SCALAR_KEY: "mine"}


MALFORMED = {
    "a suffix naming neither system": f"{SCALAR_KEY}{per_system_config.SEPARATOR}macos",
    "a suffix on a key nothing reads": line_for("test_comand", WINDOWS),
    "a suffix on a key nothing reads, for the other system": line_for("test_comand", POSIX),
}


@pytest.mark.parametrize("name", sorted(MALFORMED))
@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_a_line_that_cannot_apply_is_kept_as_written_on_every_system(name, system):
    key = MALFORMED[name]
    config = {SCALAR_KEY: "plain", key: "x"}
    resolved = per_system_config.resolve_lines(config, declared=DECLARED, system=system)
    assert resolved[key] == "x"
    assert per_system_config.malformed(config, DECLARED) == [key]
    problems = harness_config.undeclared_config_problems(resolved)
    assert any(key in problem for problem in problems), problems


def test_a_well_formed_line_is_not_reported_and_its_malformed_twin_is():
    good = {line_for(SCALAR_KEY, WINDOWS): "x"}
    bad = {f"{SCALAR_KEY}{per_system_config.SEPARATOR}win": "x"}
    assert per_system_config.malformed(good, DECLARED) == []
    assert per_system_config.malformed(bad, DECLARED) == list(bad)


def test_the_refusal_says_how_a_line_for_one_system_is_written():
    key = MALFORMED["a suffix naming neither system"]
    [problem] = harness_config.undeclared_config_problems({key: "x"})
    for system in operating_system.SYSTEMS:
        assert line_for(SCALAR_KEY, system) in problem, problem


# --------------------------------------------------------------------------
# The loader: the choice is made once, at load, for the system the layer
# reports, and no reader sees a suffix.
# --------------------------------------------------------------------------


def write_config(root: Path, lines: list[str]) -> Path:
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return root


PER_SYSTEM_LINES = [
    "workflow: story-workflow",
    f"{SCALAR_KEY}: .venv/bin/python -m pytest tests/ -q",
    f"{line_for(SCALAR_KEY, WINDOWS)}: .venv\\Scripts\\python.exe -m pytest tests -q",
    f"{line_for(SCALAR_KEY, POSIX)}: .venv/bin/python3 -m pytest tests/ -q",
    f"{LIST_KEY}:",
    "  - docs/plain.md",
    f"{line_for(LIST_KEY, WINDOWS)}:",
    "  - docs\\windows.md",
]


@pytest.mark.parametrize("system,test_command,documents", [
    (WINDOWS, ".venv\\Scripts\\python.exe -m pytest tests -q", ["docs\\windows.md"]),
    (POSIX, ".venv/bin/python3 -m pytest tests/ -q", ["docs/plain.md"]),
])
def test_the_loaded_configuration_carries_the_one_value_for_this_system(
        tmp_path, monkeypatch, system, test_command, documents):
    monkeypatch.setattr(operating_system, "running", lambda: system)
    config = harness_config.load_config(write_config(tmp_path, PER_SYSTEM_LINES))
    assert config[SCALAR_KEY] == test_command
    assert config[LIST_KEY] == documents
    assert not [key for key in config if per_system_config.SEPARATOR in key]
    assert harness_config.undeclared_config_problems(config) == []


def test_a_configuration_without_per_system_lines_loads_as_it_always_did(tmp_path):
    lines = [line for line in PER_SYSTEM_LINES
             if not line.split(":")[0].count(per_system_config.SEPARATOR)
             and not line.endswith("windows.md")]
    config = harness_config.load_config(write_config(tmp_path, lines))
    assert config == {
        "workflow": "story-workflow",
        SCALAR_KEY: ".venv/bin/python -m pytest tests/ -q",
        LIST_KEY: ["docs/plain.md"],
    }


# --------------------------------------------------------------------------
# The refusal: a run whose configuration carries a line that cannot apply is
# refused on every system, naming the key, before anything is created.
# --------------------------------------------------------------------------


def lines_resolved_for(monkeypatch, system: str) -> None:
    """Name `system` to the resolution of per-system lines, and to nothing else.

    A whole run told it is on the other system would reach that system's half
    of the platform layer — on Windows told POSIX, an import of `fcntl` — so
    the run is left on the system it is on and only the configuration's lines
    are resolved as `system` would resolve them.
    """
    resolve_lines = per_system_config.resolve_lines

    def resolved_for_system(config, *, declared=None, **_system_asked_for):
        return resolve_lines(config, declared=declared, system=system)

    monkeypatch.setattr(per_system_config, "resolve_lines", resolved_for_system)


@pytest.mark.parametrize("name", sorted(MALFORMED))
@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_a_run_whose_configuration_carries_a_line_that_cannot_apply_is_refused(
        sound_target, harness_root, capsys, monkeypatch, name, system):
    configure(sound_target, **{MALFORMED[name]: "whatever"})
    lines_resolved_for(monkeypatch, system)
    code, _, run_dir = run(sound_target, harness_root)
    assert code != 0
    refusal = capsys.readouterr().err
    assert MALFORMED[name] in refusal, refusal
    assert not run_dir.exists()


def test_the_same_run_with_a_well_formed_line_for_the_other_system_is_not_refused(
        sound_target, harness_root, capsys):
    # The control for the refusal above: a line for the system this run is not
    # on is resolved away, and the run is not refused for it.
    running = operating_system.running()
    configure(sound_target, **{line_for(SCALAR_KEY, other(running)): "whatever"})
    code, _, _ = run(sound_target, harness_root)
    assert line_for(SCALAR_KEY, other(running)) not in capsys.readouterr().err
    assert code == 0
