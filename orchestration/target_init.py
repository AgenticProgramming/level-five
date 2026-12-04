"""Set a target repository up for the harness, or bring it up to date.

What `scripts/l5-init` does, held here so the script parses its arguments and
hands control over, which is what the architecture standard asks of scripts/.

**Setting up and bringing up to date are one install path.** Every file the
harness ships is installed where the repository lacks it and left alone where
it has it, and each one installed is named: the starter configuration,
carrying a commented tracker block for each adapter the harness ships; the
starter standards; the harness's own
list of the kinds a brief may be filed under, copied to the path the
repository's configuration names, so a new repository starts with a list of
its own to edit rather than one it cannot; and the harness's directories. So
the first run installs everything, a later run installs only what a newer
harness ships that the repository lacks, and a run that finds nothing missing
installs nothing and changes no file. A file the developer deleted on purpose
comes back and is named, so it can be deleted again. Nothing a repository has
is overwritten and no setting in an existing configuration is changed. No
tracker script is installed and no .harness/scripts/ is made: a repository
reaches GitHub or GitLab through the adapter the harness ships for it, named
in its tracker block, and any other tracker through commands of its own.

Starter standards go where the first run has always put them, whatever the
configuration names as its standards folder, so the harness keeps one reader
of that folder; a repository that moved its standards elsewhere is told the
file landed where nothing reads it.

The test command is written into a new starter configuration through
`harness_config.written_value`, the one writer of a configured value, so the
configuration reads back exactly the command given. A command no
configuration line can hold is refused before anything is created. A command
given where the configuration already exists is refused before anything is
written, naming the line to edit instead, and a configuration that exists and
cannot be read is reported with nothing installed.

**Every run ends by saying what is left to fill in.** The settings a
repository has to fill in before a feature works are listed, grouped by
feature, each with the line of the repository's own configuration to change
and what goes wrong until it is filled in. Which settings can be listed is
stated in the starter configuration alone, by a mark on each (`MARK`), so the
two cannot drift apart and no list of them is kept here. A marked setting is
left to fill in where the repository's configuration leaves it unset or holds
exactly the value the starter configuration gives it when l5-init is given no
options, read with `harness_config.config_from_text`, the one reading of a
configuration's text. The tracker is the exception: it is left to fill in
where `tracker.configured` carries out none of the tracker's jobs, because a
tracker is set up either by a block or by command keys. A name in braces in a
mark's words is a figure `FIGURES` resolves when l5-init runs: a setting's
name stands for the value the harness resolves for that setting in the
repository, and any other name for a value the harness declares that is no
setting's, such as the cap that switches the inspection off. Each is read
through `story_inspection`'s own readers, so this module never imports
`inspection`, which only `story_inspection` and `l5-inspect` may, and resolves
no figure a second time, and no figure is typed into the template. l5-init asks nothing, so it behaves alike with or
without a terminal.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import harness_config
import per_system_config
import story_inspection
import tracker

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The test command a repository is initialised with when it names none.
DEFAULT_TEST_COMMAND = "echo 'no test command configured'"

#: The directories every initialised repository's .harness/ holds.
HARNESS_SUBDIRECTORIES = ("standards", "docs", "stories", "runs", "logs")

#: A repository's configuration, from its root.
CONFIG_PATH = Path(".harness") / "config.yaml"

#: The starter configuration, from the harness root, and the slot in it the
#: test command is written into.
TEMPLATE_PATH = Path("templates") / "config.yaml"
TEST_COMMAND_SLOT = "{test_command}"

#: The line opening a mark in the starter configuration: the feature the
#: marked setting belongs to, in parentheses, then the first of the words
#: saying what goes wrong until it is filled in.
MARK = re.compile(r"^# Left to fill in \((?P<feature>[^)]+)\):(?P<words>.*)$")

#: A line carrying a mark's words on: a comment indented at least two spaces
#: past its hash.
MARK_CONTINUES = re.compile(r"^#\s{2,}(?P<words>\S.*)$")

#: The setting a mark is tied to: the line after the mark's words, the
#: setting written out or commented out by one hash and a space.
MARKED_SETTING = re.compile(r"^(?:# )?(?P<key>[a-z_][a-z0-9_]*):")

#: A figure in a mark's words: a name in braces, which `FIGURES` resolves.
FIGURE =re.compile(r"\{(?P<key>[a-z_][a-z0-9_]*)\}")

#: A top-level setting's line in a repository's configuration, written out or
#: commented out, under its plain key or a key written for one system:
#: `written` is the key as the line writes it, `key` the setting it names.
CONFIG_LINE = re.compile(
    r"^(?P<commented>#\s*)?"
    r"(?P<written>(?P<key>[a-z_][a-z0-9_]*)(?:@[a-z]+)?)\s*:")


class MarkProblem(ValueError):
    """A mark in the starter configuration that cannot be read as one.

    Raised rather than the mark being dropped, because a mark silently
    dropped is a setting silently left off the list.
    """


@dataclass(frozen=True)
class Mark:
    """One marked setting of the starter configuration.

    `line` is the setting's own line in the starter configuration, from 1.
    """

    feature: str
    key: str
    words: str
    line: int


@dataclass(frozen=True)
class Entry:
    """One setting a repository still has to fill in, as the list says it."""

    feature: str
    key: str
    where: str
    consequence: str


def _cap(config: dict):
    """`(cap, problem)`: the file cap the story inspection resolves for
    `config`, or, where it resolves none, why — the switched-off reason where
    the cap is the value that switches the inspection off."""
    cap, problem = story_inspection.max_files(config)
    if cap is None and not problem:
        return None, story_inspection.SWITCHED_OFF_REASON
    return cap, problem


def _switched_off(config: dict):
    """`(value, "")`: the value of the cap that switches the inspection off,
    as the harness declares it when l5-init runs. It is no setting's value,
    so it is the same for every repository."""
    return story_inspection.SWITCHED_OFF, ""


#: How each figure a mark may state is resolved, by the name the mark writes
#: in braces: a setting's name for the value the harness resolves for that
#: setting in the repository, and any other name for a value the harness
#: declares that is no setting's. Each resolver takes the repository's
#: configuration and answers `(value, problem)`, the value None where the
#: harness resolves none, with the problem saying why. Every figure is read
#: from where the harness declares or resolves it when l5-init runs, through
#: the story inspection's own readers, so none is resolved a second time here
#: and none is typed into the template. These are the figures, not the
#: settings the list can name: those are the marks'.
FIGURES = {
    story_inspection.MAX_FILES_KEY: _cap,
    story_inspection.MAX_COST_KEY: story_inspection.allowance,
    "inspection_switched_off": _switched_off,
}


def _figure(key: str, config: dict) -> str:
    """The figure `FIGURES` resolves for `key` under `config`, as an entry
    states it; where the harness resolves none, the problem it names, in
    brackets, stands in its place."""
    value, problem = FIGURES[key](config)
    if value is None:
        return f"[{problem}]"
    return f"{value:g}" if isinstance(value, float) else str(value)


def marks(text: str, declared) -> tuple[Mark, ...]:
    """Every mark in the starter configuration's `text`, in the order written.

    A mark is a `MARK` line and the `MARK_CONTINUES` lines beneath it, and it
    is tied to the setting on the line after them. A mark tied to no setting
    the harness reads (`declared`), saying nothing, naming a figure `FIGURES`
    cannot resolve, or marking a setting already marked raises `MarkProblem`
    naming its line.
    """
    lines = text.splitlines()
    found: list[Mark] = []
    index = 0
    while index < len(lines):
        opened = MARK.match(lines[index])
        if opened is None:
            index += 1
            continue
        where = f"{TEMPLATE_PATH.as_posix()} line {index + 1}"
        words = [opened.group("words").strip()]
        at = index + 1
        while at < len(lines) and MARK_CONTINUES.match(lines[at]):
            words.append(MARK_CONTINUES.match(lines[at]).group("words").strip())
            at += 1
        setting = MARKED_SETTING.match(lines[at]) if at < len(lines) else None
        if setting is None or setting.group("key") not in declared:
            after = repr(lines[at]) if at < len(lines) else "the end of the file"
            raise MarkProblem(
                f"{where} marks a setting to fill in, and what follows its "
                f"words, {after}, is not a setting the harness reads")
        said = " ".join(one for one in words if one)
        if not said:
            raise MarkProblem(
                f"{where} marks {setting.group('key')} and says nothing about "
                "what goes wrong until it is filled in")
        unresolved = sorted({one for one in FIGURE.findall(said)
                             if one not in FIGURES})
        if unresolved:
            raise MarkProblem(
                f"{where} names {', '.join(unresolved)} in braces, and the "
                "harness resolves no figure for it")
        if any(one.key == setting.group("key") for one in found):
            raise MarkProblem(
                f"{where} marks {setting.group('key')}, which an earlier mark "
                "already marks")
        found.append(Mark(feature=opened.group("feature").strip(),
                          key=setting.group("key"), words=said, line=at + 1))
        index = at + 1
    return tuple(found)


def starter_values(text: str) -> dict:
    """The values the starter configuration's `text` gives a repository when
    l5-init is given no options, read with the one reading of a
    configuration's text."""
    written = harness_config.written_value(DEFAULT_TEST_COMMAND)
    return harness_config.config_from_text(
        text.replace(TEST_COMMAND_SLOT, written))


def left_unfilled(mark: Mark, config: dict, starter: dict) -> bool:
    """Whether the setting `mark` names is still to fill in under `config`.

    The tracker is asked of the tracker module, which knows the two ways a
    tracker is set up; every other setting is unfilled where `config` leaves
    it unset or holds exactly the starter's value for it.
    """
    if mark.key == tracker.TRACKER_KEY:
        return not any(tracker.configured(config, job) for job in tracker.JOBS)
    value = config.get(mark.key)
    return value is None or value == starter.get(mark.key)


def line_for(text: str, key: str):
    """`(line, commented)` for the line of a configuration's `text` that
    `key`'s value is changed on, or None.

    The written-out line the configuration reader takes `key`'s value from on
    the system l5-init runs on. Which of the keys the top-level lines write
    for `key` — the plain key, or the key written for one system — governs is
    asked of `per_system_config.resolve_lines`, the reader's own choice, so a
    line written for this system is named in place of the plain key and a
    line written for the other system never is; and of the lines writing that
    key, the last is named, as the reader keeps the last. Where no written-out
    line sets `key` on this system, the first line commenting out the plain
    key or this system's key is named, and otherwise there is none.
    """
    written: dict[str, int] = {}
    commented: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        found = CONFIG_LINE.match(line)
        if found is None or found.group("key") != key:
            continue
        if found.group("commented"):
            commented.append((number, found.group("written")))
        else:
            written[found.group("written")] = number
    governing = _governing(written, key)
    if governing is not None:
        return written[governing], False
    for number, name in commented:
        if _governing([name], key) == name:
            return number, True
    return None


def _governing(written, key: str) -> str | None:
    """Which of the keys in `written`, each a way of writing `key`, the
    configuration reader takes `key`'s value from on this system, or None
    where none of them sets it here."""
    return per_system_config.resolve_lines(
        {name: name for name in written}).get(key)


def _where(mark: Mark, config_text: str) -> str:
    """Where in the repository's configuration `mark`'s setting is changed."""
    config = CONFIG_PATH.as_posix()
    found = line_for(config_text, mark.key)
    if found is None:
        return (f"{config} has no line for it: add a {mark.key} line, written "
                "as the harness's starter configuration writes it at "
                f"{TEMPLATE_PATH.as_posix()} line {mark.line}")
    number, commented = found
    if commented:
        return (f"{config} line {number}, commented out there: uncomment it "
                "and fill it in")
    return f"{config} line {number}"


def _figures_in(words: str, config: dict) -> str:
    """`words` with each figure replaced as `_figure` states it for `config`."""
    return FIGURE.sub(lambda found: _figure(found.group("key"), config), words)


def left_to_fill_in(config: dict, config_text: str,
                    harness_root: Path | None = None) -> list[Entry]:
    """What a repository whose configuration is `config`, written as
    `config_text`, still has to fill in.

    Grouped by feature, the features in the order the starter configuration
    first marks each, and within one feature in the order its marks are
    written — so a feature keeps its place however much of the list is
    filled in. Raises `MarkProblem` where a mark in the starter configuration
    cannot be read as one.
    """
    harness_root = harness_root or HARNESS_ROOT
    template = (harness_root / TEMPLATE_PATH).read_text(encoding="utf-8")
    starter = starter_values(template)
    found = marks(template, harness_config.declared_config_keys(harness_root))
    features = list(dict.fromkeys(mark.feature for mark in found))
    return [
        Entry(feature=mark.feature, key=mark.key,
              where=_where(mark, config_text),
              consequence=_figures_in(mark.words, config))
        for mark in sorted(found, key=lambda one: features.index(one.feature))
        if left_unfilled(mark, config, starter)
    ]


def said(entries: list[Entry]) -> str:
    """The list as l5-init prints it: grouped by feature, in the order each
    feature is first marked, or a line saying nothing is left."""
    if not entries:
        return ("Nothing is left to fill in: every setting the starter "
                "configuration marks is filled in.")
    features: list[str] = []
    for entry in entries:
        if entry.feature not in features:
            features.append(entry.feature)
    lines = ["Left to fill in, by feature:"]
    for feature in features:
        lines.append(f"  {feature}")
        lines.extend(
            f"    {entry.key} ({entry.where}): {entry.consequence}"
            for entry in entries if entry.feature == feature)
    return "\n".join(lines)


def initialize(target: Path, test_command: str | None = None,
               harness_root: Path | None = None) -> int:
    """Set `target` up, or bring it up to date; zero when it is either.

    `test_command` is the command a new configuration is written with, None
    where none was given. Where `target` holds no configuration, everything
    the harness ships is installed, the configuration written with the test
    command or with `DEFAULT_TEST_COMMAND`; a test command no configuration
    line can hold is refused, exit one, named with the reason on stderr,
    before anything is created. Where it holds one, a test command given is
    refused before anything is written, naming the line to edit, and a
    configuration that cannot be read is reported with nothing installed,
    both exit one; otherwise every shipped file the repository lacks is
    installed. Either way each file and directory installed is named, and the
    list of what is left to fill in is printed for the repository as it then
    stands. A file that cannot be written raises, exiting non-zero naming it,
    as it always has.
    """
    harness_root = harness_root or HARNESS_ROOT
    templates = harness_root / "templates"
    harness_dir = target / ".harness"
    config_file = target / CONFIG_PATH
    existing = config_file.is_file()

    if existing:
        if test_command is not None:
            print(_test_command_refusal(config_file), file=sys.stderr)
            return 1
        try:
            config_text = config_file.read_text(encoding="utf-8")
            config = harness_config.load_config(target)
        except (OSError, ValueError) as error:
            print(f"{config_file} cannot be read, so nothing was installed: "
                  f"{error}", file=sys.stderr)
            return 1
    else:
        try:
            written = harness_config.written_value(
                DEFAULT_TEST_COMMAND if test_command is None else test_command)
        except harness_config.UnwritableValue as refusal:
            print(f"The test command is refused: {refusal}", file=sys.stderr)
            return 1

    installed: list[Path] = []
    for sub in HARNESS_SUBDIRECTORIES:
        directory = harness_dir / sub
        if not directory.exists():
            directory.mkdir(parents=True)
            installed.append(directory)

    if not existing:
        config_text = (templates / TEMPLATE_PATH.name).read_text(
            encoding="utf-8").replace(TEST_COMMAND_SLOT, written)
        # Unix line endings on every system, so the configuration a Windows
        # developer initializes is the file a Mac developer would have.
        config_file.write_text(config_text, encoding="utf-8", newline="\n")
        installed.append(config_file)
        config = harness_config.load_config(target)

    standards = _install(templates / "standards", "*.md",
                         harness_dir / "standards")
    installed.extend(standards)
    brief_list = install_brief_categories(target, harness_root, config)
    if brief_list is not None:
        installed.append(brief_list)

    _say_installed(target, installed, existing)
    unread = _standards_nothing_reads(target, config, standards)
    if unread:
        print(unread)
    print()
    print(said(left_to_fill_in(config, config_text, harness_root)))
    if not existing:
        print()
        print(
            "Next: replace the starter standards in .harness/standards/, edit "
            "the kinds of brief in the list the configuration names if this "
            "repository files different ones, then plan a story with l5-plan."
        )
    return 0


def _test_command_refusal(config_file: Path) -> str:
    """Why a test command given where the configuration exists is refused,
    naming the line to edit."""
    try:
        found = line_for(config_file.read_text(encoding="utf-8"),
                         "test_command")
    except (OSError, ValueError):
        found = None
    if found is None:
        edit = "add a test_command line to it"
    else:
        edit = f"edit its test_command line, line {found[0]}"
    return (f"--test-command is refused: {config_file} already exists, and "
            "l5-init never changes a setting in an existing configuration. "
            f"To change the test command, {edit}. Nothing was written.")


def _say_installed(target: Path, installed: list[Path], existing: bool) -> None:
    """Name each file and directory installed, or say nothing was missing."""
    def shown(path: Path) -> str:
        text = harness_config.relative_text(path, target)
        return f"{text}/" if path.is_dir() else text

    if installed:
        print("Installed:" if existing else f"Initialized {target / '.harness'}:")
        for path in installed:
            print(f"  {shown(path)}")
    else:
        print(f"{target / '.harness'} is up to date: nothing was missing, so "
              "nothing was installed.")


def _standards_nothing_reads(target: Path, config: dict,
                             standards: list[Path]) -> str:
    """What to say where a starter standard was installed into a folder this
    repository's configuration does not read its standards from, or ""."""
    declared = config.get("standards_dir")
    if not standards or not isinstance(declared, str) or not declared:
        return ""
    reads = (target / declared).resolve()
    if reads == standards[0].parent.resolve():
        return ""
    names = ", ".join(harness_config.relative_text(one, target)
                      for one in standards)
    return (f"This repository's configuration reads its standards from "
            f"{declared}, so nothing reads {names}: move or delete "
            f"{'it' if len(standards) == 1 else 'them'}.")


def _install(source: Path, pattern: str, destination: Path,
             mode: int | None = None) -> list[Path]:
    """Copy every template under `source` matching `pattern` into
    `destination` where it holds nothing by that name, in name order, give
    each `mode` where one is named, and answer the paths installed.

    The one copy loop, so installing a file is written once. A path that
    already holds anything is left as it is. Each is copied byte for byte, so
    a template keeps its Unix line endings on every system.
    """
    installed: list[Path] = []
    for template in sorted(source.glob(pattern)):
        copy = destination / template.name
        if copy.exists():
            continue
        copy.write_bytes(template.read_bytes())
        if mode is not None:
            copy.chmod(mode)
        installed.append(copy)
    return installed


def install_brief_categories(target: Path, harness_root: Path | None = None,
                             config: dict | None = None) -> Path | None:
    """Copy the harness's own list of brief kinds to where the repository's
    configuration names this repository's list, byte for byte, where nothing
    is there; answer the path installed, or None.

    The path is read off the repository's configuration — `config`, or the
    one loaded from `target` — through the one resolver of the key, so the
    starter configuration is the one place a new repository's path is stated
    and moving it there moves where the copy lands with no other edit. A
    configuration naming no list of its own reads the harness's, and nothing
    is copied for it. A file already at the named path is this repository's
    own and is left as it is.
    """
    harness_root = harness_root or HARNESS_ROOT
    if config is None:
        config = harness_config.load_config(target)
    shipped = harness_config.brief_categories_file(target, {}, harness_root)
    named = harness_config.brief_categories_file(target, config, harness_root)
    if named == shipped or named.exists():
        return None
    named.parent.mkdir(parents=True, exist_ok=True)
    named.write_bytes(shipped.read_bytes())
    return named
