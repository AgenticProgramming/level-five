"""The configuration a new repository is given offers every setting the harness
understands.

`l5-init` writes `templates/config.yaml` into every repository it sets up, and
that file is where a team first learns which settings exist. Several declared
settings used to be missing from it, so a new repository could not discover
them at all. Every key `schemas/harness-config.schema.json` declares is now in
the template, either set or commented out with the contract that governs it
written above it, and this module keeps it that way for keys declared later:
the declared set is read from the schema each time, so a key added there and
not to the template turns this red, with no list here to update.

What it holds:

  * every declared key is set or commented out in the template, and a
    commented-out key, uncommented, loads as that key;
  * every key commented out has prose directly above it, so a reader meets
    what the key means before the line that would set it;
  * what l5-init writes is the template, so what the template offers is what
    a new repository is given.

A commented-out key is recognised as a declared key's name at the head of a
comment, so prose that happens to open with a word and a colon is read as
prose. Each check is a function over a declared set and a template rather than
an inline assertion, so it is shown reporting what it looks for: a schema
declaring a key the template does not offer, the template with a set key's
line and a commented-out key's line taken out, and a commented-out key with
its contract taken away.

The template and the schema are read as they ship because they are the
subject: the claim is about what this repository gives a new one, and
`tests/test_baseline_honesty.py` records why. Nothing here invokes a model.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import conftest
import harness_config

REPO_ROOT = conftest.HARNESS_ROOT
TEMPLATE = REPO_ROOT / "templates" / "config.yaml"
TEMPLATE_TEXT = TEMPLATE.read_text(encoding="utf-8")
SCHEMA = REPO_ROOT / "schemas" / f"{harness_config.CONFIG_SCHEMA_NAME}.schema.json"
DECLARED = harness_config.declared_config_keys(REPO_ROOT)

#: The one substitution l5-init makes in the template before writing it.
TEST_COMMAND_SLOT = "{test_command}"

#: A comment opening with a name and its colon, in the form the loader reads
#: once the marker is gone. It is a commented-out key only where the name is a
#: declared key.
COMMENTED_NAME = re.compile(r"^#\s*([a-z_][a-z0-9_]*):(\s|$)")
#: A list item belonging to a commented-out key above it.
COMMENTED_ITEM = re.compile(r"^#\s+- ")


def commented_key(line: str, declared) -> str | None:
    """The declared key `line` comments out, or None."""
    match = COMMENTED_NAME.match(line)
    return match.group(1) if match and match.group(1) in declared else None


def commented_keys(text: str, declared) -> list[str]:
    return [key for key in (commented_key(line, declared)
                            for line in text.splitlines()) if key]


def loaded(text: str, tmp_path: Path, name: str) -> dict:
    """`text` as the harness loads a configuration file, with the one
    substitution l5-init makes."""
    root = tmp_path / name
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(
        text.replace(TEST_COMMAND_SLOT, "echo tests-ok"), encoding="utf-8")
    return harness_config.load_config(root)


def uncommented(text: str, declared) -> str:
    """The template with every commented-out key, and the list items beneath
    one, uncommented — what a person enabling every offered setting writes —
    and nothing else changed."""
    lines, in_key = [], False
    for line in text.splitlines():
        if commented_key(line, declared):
            lines.append(line.lstrip("#").lstrip())
            in_key = True
        elif in_key and COMMENTED_ITEM.match(line):
            lines.append(line[1:])
        else:
            lines.append(line)
            in_key = False
    return "\n".join(lines) + "\n"


def offering_problems(declared, text: str, tmp_path: Path) -> list[str]:
    """Every declared key `text` neither sets nor offers commented out, read
    through the loader once every commented-out key is enabled — so a key
    commented out in a form the loader would not read is not offered."""
    offered = set(loaded(uncommented(text, declared), tmp_path, "offered"))
    return [f"{key} is declared and the template does not offer it"
            for key in declared if key not in offered]


def uncontracted(text: str, declared) -> list[str]:
    """Every commented-out key whose line directly above is not prose: blank,
    a setting, or another commented-out key or its list item."""
    lines = text.splitlines()
    found = []
    for index, line in enumerate(lines):
        key = commented_key(line, declared)
        if not key:
            continue
        above = lines[index - 1] if index else ""
        prose = (above.startswith("#") and above.lstrip("#").strip()
                 and not commented_key(above, declared)
                 and not COMMENTED_ITEM.match(above))
        if not prose:
            found.append(key)
    return found


def test_the_starter_config_offers_every_declared_key(tmp_path):
    """Read from the schema, so a key declared later is held here with no
    edit to this module. Both forms are in use and no key is both, so
    "offered" is not one form standing in for the other."""
    assert DECLARED
    assert offering_problems(DECLARED, TEMPLATE_TEXT, tmp_path) == []
    set_keys = set(loaded(TEMPLATE_TEXT, tmp_path, "as-written"))
    commented = commented_keys(TEMPLATE_TEXT, DECLARED)
    assert set_keys and commented
    assert set_keys.isdisjoint(commented)


def test_every_key_commented_out_carries_its_contract_above_it():
    assert commented_keys(TEMPLATE_TEXT, DECLARED)
    assert uncontracted(TEMPLATE_TEXT, DECLARED) == []


def test_a_key_declared_later_and_not_offered_is_reported(tmp_path):
    """The control for the coverage: a copy of the schema declaring one more
    key, read through the same reader the harness uses, is reported against
    the template as it ships."""
    root = tmp_path / "schema-with-one-more-key"
    (root / "schemas").mkdir(parents=True)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    schema["properties"]["zzz_declared_later"] = {
        "type": "string", "description": "a key the template never heard of"}
    (root / "schemas" / SCHEMA.name).write_text(json.dumps(schema),
                                                encoding="utf-8")
    declared = harness_config.declared_config_keys(root)

    assert offering_problems(declared, TEMPLATE_TEXT, tmp_path) == [
        "zzz_declared_later is declared and the template does not offer it"]


def test_a_key_taken_out_of_the_template_is_reported(tmp_path):
    """The template with one commented-out key's line and one set key's line
    removed reports both, so neither form is passed over."""
    commented = commented_keys(TEMPLATE_TEXT, DECLARED)[0]
    setting = next(key for key, value in sorted(
        loaded(TEMPLATE_TEXT, tmp_path, "as-written").items())
        if isinstance(value, str))
    kept = [line for line in TEMPLATE_TEXT.splitlines()
            if commented_key(line, DECLARED) != commented
            and not line.startswith(f"{setting}:")]

    assert offering_problems(DECLARED, "\n".join(kept) + "\n", tmp_path) == [
        f"{key} is declared and the template does not offer it"
        for key in DECLARED if key in (commented, setting)]


def test_a_commented_out_key_without_its_contract_is_reported():
    """Its prose removed, the first commented-out key is reported; so is a
    key directly beneath another commented-out key, and prose opening with a
    word and a colon still counts as prose."""
    lines = TEMPLATE_TEXT.splitlines()
    first = next(index for index, line in enumerate(lines)
                 if commented_key(line, DECLARED))
    contract_starts = first
    while contract_starts and lines[contract_starts - 1].startswith("#"):
        contract_starts -= 1
    stripped = lines[:contract_starts] + lines[first:]
    assert uncontracted("\n".join(stripped), DECLARED) == \
        [commented_key(lines[first], DECLARED)]

    one, two = DECLARED[0], DECLARED[1]
    stacked = f"# a contract\n# {one}: 1\n# {two}: 2\n"
    assert uncontracted(stacked, DECLARED) == [two]
    prose = f"# the contract, ending on its point: it is this one\n# {one}: 1\n"
    assert uncontracted(prose, DECLARED) == []


def test_l5_init_writes_what_the_template_offers(tmp_path):
    """What a new repository is given is the template, so every key offered
    there reaches it."""
    target = tmp_path / "fresh"
    target.mkdir()
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "l5-init"),
         "--test-command", "echo tests-ok"],
        cwd=target, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    written = (target / ".harness" / "config.yaml").read_text(encoding="utf-8")
    assert written == TEMPLATE_TEXT.replace(TEST_COMMAND_SLOT, "echo tests-ok")
