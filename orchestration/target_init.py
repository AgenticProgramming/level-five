"""Set a target repository up for the harness, or bring it up to date.

What `scripts/l5-init` does, held here so the script parses its arguments and
hands control over, which is what the architecture standard asks of scripts/.

**A first setup installs everything; a re-run installs only what the
repository's own configuration names and lacks.** A repository holding no
configuration is set up: the harness's directories, the starter standards,
the harness's own list of the kinds a brief may be filed under, copied to the
path the new configuration names so the repository starts with a list of its
own to edit, and the starter configuration, carrying a commented tracker block
for each adapter the harness ships. The configuration is written last, and
whole or not at all, so its existence means a setup finished: a setup that
raised partway, on a file it could not write or on the configuration's own
write, leaves no configuration, and the next run is a first setup again and
installs whatever that one did not.

Once a configuration exists, the repository's standards and folders are its
own. A re-run installs no starter standard, whether the repository deleted
one, replaced the starters with its own or reads its standards from another
folder, so the harness keeps one reader of the standards folder and a
starter a later harness ships reaches only repositories set up after it. It
makes none of the harness's directories either: whatever writes into one makes
it, so a fresh clone that lacks the ones git keeps no record of loses nothing,
and a re-run makes a folder only as the parent of a file it installs. What a
re-run does install is the list of brief kinds, where the configuration names
one of its own and nothing is there. A run that installs nothing changes no
file and says the repository is up to date. Nothing a repository has is
overwritten and no setting in an existing configuration is changed. No
tracker script is installed and no .harness/scripts/ is made: a repository
reaches GitHub or GitLab through the adapter the harness ships for it, named
in its tracker block, and any other tracker through commands of its own.

**The starter configuration states no number it did not read from the
harness.** Every number it states that the harness declares is a figure — a
name in braces — in the harness's own copy, and l5-init fills each one in
when it writes a repository's copy, through `FIGURES` and `_figure`, the same
map and the same statement of a figure the list below uses. Each is resolved
for the configuration being written. A repository's copy is a snapshot: a
later harness that changes a default leaves that copy's number as it was. The
starter configuration is read whole at the start of every run, before
anything is installed, and a braced name the harness resolves nothing for,
other than the braces written as they stand (`LITERAL_BRACES` and a workflow
token), is refused naming its line, as a mark that cannot be read is. Which
braces are figures is read by one rule (`_figures_on`) wherever a figure is
looked for, in a mark's words as on any other line, so a brace written as it
stands is accepted in a mark and printed as it stands.

The test command is written into a new configuration through
`harness_config.written_value`, the one writer of a configured value, after
the figures are filled, so the configuration reads back exactly the command
given, braces and all. A command no configuration line can hold is refused
before anything is created. A command given where the configuration already
exists is refused before anything is written, naming the line to edit
instead, and a configuration that exists and cannot be read is reported with
nothing installed.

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
tracker is set up either by a block or by command keys. A figure in a mark's
words is resolved for the repository each time l5-init runs, and so is each
figure on the starter line an entry tells a repository to add, where its
configuration has no line for the setting: the entry states it as a number,
since the line it points at carries the figure's name. The inspection's
figures, and the filed query's, are read through `story_inspection`'s own
readers, so this module never imports `inspection`, which only
`story_inspection` and `l5-inspect` may, nor the filed query, which only its
declared callers may. l5-init asks nothing, so it behaves alike with or
without a terminal.
"""
from __future__ import annotations

import itertools
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import adapters
import atomic_write
import command_transport
import harness_config
import outbox_sweep
import per_system_config
import story_coordinator
import story_inspection
import suite_pass
import tracker

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The item update's module, whose declarations figures read. Only the
#: callers the suite declares may import it, and l5-init publishes nothing, so
#: it is reached through the coordinator, a declared caller that already holds
#: it: a figure reads the declaration where it is, and no caller is added.
#: The filed query's declarations are under the same rule and are read through
#: `story_inspection.filed_query_defaults`.
ITEM_UPDATE = story_coordinator.item_update

#: The test command a repository is initialised with when it names none.
DEFAULT_TEST_COMMAND = "echo 'no test command configured'"

#: The directories a first setup makes in a repository's .harness/.
HARNESS_SUBDIRECTORIES = ("standards", "docs", "stories", "runs", "logs")

#: A repository's configuration, from its root.
CONFIG_PATH = Path(".harness") / "config.yaml"

#: The starter configuration, from the harness root, and the slot in it the
#: test command is written into.
TEMPLATE_PATH = Path("templates") / "config.yaml"
TEST_COMMAND_SLOT = "{test_command}"

#: The braces the starter configuration writes as they stand, which no figure
#: fills: the test command's slot, replaced by the command exactly as given,
#: and the test-selection command's substitution point, which the harness
#: replaces with a nominated test. A workflow token — a name the workflow
#: declarations may reference, in double braces — is written as it stands too.
LITERAL_BRACES = (TEST_COMMAND_SLOT, story_coordinator.TEST_SUBSTITUTION)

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

#: A line setting a value, once the hash and space commenting it out are
#: taken off: the marked setting's own line, or a line of the block it opens,
#: indented past it. `value` is what the line writes after the key's colon.
OFFERED_SETTING = re.compile(r"^\s*(?P<key>[a-z_][a-z0-9_]*):(?P<value>.*)$")

#: A figure in the starter configuration: a name in braces, which `FIGURES`
#: resolves.
FIGURE = re.compile(r"\{(?P<key>[a-z_][a-z0-9_]*)\}")

#: A top-level setting's line in a repository's configuration, written out or
#: commented out, under its plain key or a key written for one system:
#: `written` is the key as the line writes it, `key` the setting it names.
CONFIG_LINE = re.compile(
    r"^(?P<commented>#\s*)?"
    r"(?P<written>(?P<key>[a-z_][a-z0-9_]*)(?:@[a-z]+)?)\s*:")

#: The kinds of tracker adapter setting a number is declared for.
NUMBER_KINDS = (adapters.POSITIVE_INTEGER, adapters.NON_NEGATIVE_NUMBER)


class MarkProblem(ValueError):
    """A starter configuration l5-init cannot read: a mark it cannot read as
    one, or a braced name it resolves no figure for.

    Raised rather than the mark or the name being passed over, because a mark
    silently dropped is a setting silently left off the list, and a name
    passed over is a number left unfilled in a repository's configuration.
    """


@dataclass(frozen=True)
class Mark:
    """One marked setting of the starter configuration.

    `line` is the setting's own line in the starter configuration, from 1.
    `offered` holds `(setting, value)` for each line, of the setting's own
    and the block it opens, that writes a figure in its value: the name the
    line sets and its value as the starter configuration writes it, figures
    braced, so an entry telling a repository to add the line can state each
    figure resolved for that repository.
    """

    feature: str
    key: str
    words: str
    line: int
    offered: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Entry:
    """One setting a repository still has to fill in, as the list says it."""

    feature: str
    key: str
    where: str
    consequence: str


@dataclass(frozen=True)
class Starter:
    """The harness's starter configuration, read whole at the start of a run.

    `text` is the harness's own copy as written, figures and the test
    command's slot included; `marks` the marks it carries; and `values` the
    values it gives a repository when l5-init is given no options.
    """

    text: str
    marks: tuple[Mark, ...]
    values: dict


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


def _lowest_severity(config: dict):
    """`(severity, "")`: the lowest severity the inspection's scale defines."""
    return story_inspection.severity_scale()[0], ""


def _highest_severity(config: dict):
    """`(severity, "")`: the highest severity the inspection's scale defines."""
    return story_inspection.severity_scale()[1], ""


def _mandate_depth(config: dict):
    """`(depth, "")`: the bound the coordinator's own reading of the setting
    resolves for `config`, which falls back to its declared default itself."""
    return story_coordinator.mandate_max_depth(config), ""


def _pause_wait_when_unset(config: dict):
    """`(seconds, "")`: the bound on an unattended wait the coordinator's own
    reading resolves where the setting is unset. It is no setting's value, so
    the starter's own line setting one does not change it."""
    return story_coordinator.pause_wait_bound({}), ""


def _transient_exit_code(config: dict):
    """`(code, "")`: the exit code a configured command reports a transient
    failure with, as the transport declares it."""
    return command_transport.TRANSIENT_EXIT_CODE, ""


def _written_or_default(key: str, default):
    """A resolver for a setting whose module exposes no reading of it that
    takes a configuration: `(value, "")`, the value being what the
    configuration writes for `key`, as written, or, where it writes none,
    what `default` answers — the declaration, read when l5-init runs, so a
    replaced declaration is followed."""
    def resolve(config: dict):
        written = config.get(key)
        return (default() if written is None else written), ""
    return resolve


def _adapter_number(adapter: str, setting: str, field: str):
    """A resolver for a number a shipped tracker adapter declares for one of
    its settings: `field` is `default` or `maximum`. The declaration is read
    through the tracker seam each time, so a replaced one is followed."""
    def resolve(config: dict):
        make = tracker.shipped().get(adapter)
        found = [one for one in make().settings
                 if one.name == setting] if make else []
        if not found:
            return None, f"the {adapter} adapter declares no {setting}"
        return getattr(found[0], field), ""
    return resolve


def _adapter_figures() -> dict:
    """A figure for each number a shipped tracker adapter declares: its
    name and a numeric setting's, joined by an underscore, for the setting's
    default, and that name with `_maximum` after it for the most the setting
    may be, where the adapter declares a most."""
    figures = {}
    for name, make in tracker.shipped().items():
        for setting in make().settings:
            if setting.kind not in NUMBER_KINDS:
                continue
            figures[f"{name}_{setting.name}"] = _adapter_number(
                name, setting.name, "default")
            if setting.maximum is not None:
                figures[f"{name}_{setting.name}_maximum"] = _adapter_number(
                    name, setting.name, "maximum")
    return figures


#: How each figure the starter configuration may state is resolved, by the
#: name it writes in braces, whether in a mark's words or anywhere else, and
#: read as a figure by `_figures_on` alone. A
#: top-level setting's name stands for the value the harness resolves for
#: that setting in the configuration it is resolved for — its default where
#: that configuration leaves it unset — read through the harness's own reading
#: of the setting where one takes a configuration, and otherwise as the
#: configuration writes it or from the default its module declares. A shipped
#: tracker adapter's name joined to one of its numeric settings' names stands
#: for that setting's declared default, and with `_maximum` after it for the
#: most it may be. Any other name stands for a value the harness declares that
#: is no setting's, such as the cap that switches the inspection off.
#:
#: Each resolver takes the configuration and answers `(value, problem)`, the
#: value None where the harness resolves none, with the problem saying why.
#: Every figure is read from where the harness declares or resolves it when
#: l5-init runs, the inspection's through the story inspection's own readers,
#: so none is typed here or into the starter configuration. A figure in a mark
#: is resolved for the repository each time the list is made; a figure
#: anywhere in the starter configuration is resolved for the new
#: configuration when a first setup writes it; and a figure on a starter line
#: an entry tells a repository to add is resolved for the repository too.
#: These are the figures, not the settings the list can name: those are the
#: marks'.
FIGURES = {
    story_inspection.MAX_FILES_KEY: _cap,
    story_inspection.MAX_COST_KEY: story_inspection.allowance,
    story_inspection.MAX_FINDINGS_KEY: story_inspection.findings_limit,
    story_inspection.MIN_SEVERITY_KEY: story_inspection.severity_floor,
    "inspection_switched_off": _switched_off,
    "inspection_lowest_severity": _lowest_severity,
    "inspection_highest_severity": _highest_severity,
    outbox_sweep.TIMEOUT_KEY: _written_or_default(
        outbox_sweep.TIMEOUT_KEY,
        lambda: command_transport.DEFAULT_TIMEOUT_SECONDS),
    outbox_sweep.LIMIT_KEY: outbox_sweep.sweep_limit,
    **{key: _written_or_default(
        key, lambda key=key: story_inspection.filed_query_defaults()[key])
       for key in story_inspection.filed_query_defaults()},
    ITEM_UPDATE.TIMEOUT_KEY: _written_or_default(
        ITEM_UPDATE.TIMEOUT_KEY, lambda: ITEM_UPDATE.DEFAULT_TIMEOUT_SECONDS),
    suite_pass.TIMEOUT_KEY: _written_or_default(
        suite_pass.TIMEOUT_KEY, lambda: suite_pass.DEFAULT_TIMEOUT_SECONDS),
    story_coordinator.MANDATE_MAX_DEPTH_KEY: _mandate_depth,
    "pause_wait_when_unset": _pause_wait_when_unset,
    "transient_exit_code": _transient_exit_code,
    **_adapter_figures(),
}


def _figure(key: str, config: dict) -> str:
    """The figure `FIGURES` resolves for `key` under `config`, as an entry
    states it and as a written configuration carries it; where the harness
    resolves none, the problem it names, in brackets, stands in its place."""
    value, problem = FIGURES[key](config)
    if value is None:
        return f"[{problem}]"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _figures_on(line: str):
    """Each figure `line` writes, as a match of `FIGURE`: every braced name
    but the braces written as they stand, a `LITERAL_BRACES` entry or a
    workflow token in double braces.

    The one reading of which braces are figures, for a mark's words, for a
    line of the starter configuration and for a value it offers alike, so a
    brace accepted in one is accepted in every one and filled in none."""
    tokens = harness_config.workflow_token_values({})
    for found in FIGURE.finditer(line):
        if found.group(0) in LITERAL_BRACES:
            continue
        doubled = (line[found.start() - 1:found.start()] == "{"
                   and line[found.end():found.end() + 1] == "}")
        if doubled and found.group("key") in tokens:
            continue
        yield found


def unresolved_figures(text: str) -> None:
    """Raise `MarkProblem` naming the first line of the starter
    configuration's `text` that writes a braced name `FIGURES` resolves
    nothing for, outside the braces written as they stand."""
    for number, line in enumerate(text.splitlines(), start=1):
        unresolved = sorted({found.group("key") for found in _figures_on(line)
                             if found.group("key") not in FIGURES})
        if unresolved:
            raise MarkProblem(
                f"{TEMPLATE_PATH.as_posix()} line {number} names "
                f"{', '.join(unresolved)} in braces, and the harness resolves "
                "no figure for it")


def filled_in(text: str, config: dict) -> str:
    """The starter configuration's `text` with every figure replaced as
    `_figure` states it for `config`, and every other character, the braces
    written as they stand among them, as it was."""
    return "".join(
        _fill_line(line, config) for line in text.splitlines(keepends=True))


def _fill_line(line: str, config: dict) -> str:
    """`line` with each figure on it replaced as `_figure` states it for
    `config`, and the braces written as they stand left as they are. Each
    figure the list states — in a mark's words, or on a line it tells a
    repository to add — is filled here too."""
    pieces, at = [], 0
    for found in _figures_on(line):
        pieces.append(line[at:found.start()])
        pieces.append(_figure(found.group("key"), config))
        at = found.end()
    pieces.append(line[at:])
    return "".join(pieces)


def marks(text: str, declared) -> tuple[Mark, ...]:
    """Every mark in the starter configuration's `text`, in the order written.

    A mark is a `MARK` line and the `MARK_CONTINUES` lines beneath it, and it
    is tied to the setting on the line after them. A mark tied to no setting
    the harness reads (`declared`), saying nothing, naming a figure `FIGURES`
    cannot resolve, or marking a setting already marked raises `MarkProblem`
    naming its line. Its words are read for figures as every line is
    (`_figures_on`), so a brace written as it stands is no figure there
    either, and is printed as it stands.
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
        unresolved = sorted({one.group("key") for one in _figures_on(said)
                             if one.group("key") not in FIGURES})
        if unresolved:
            raise MarkProblem(
                f"{where} names {', '.join(unresolved)} in braces, and the "
                "harness resolves no figure for it")
        if any(one.key == setting.group("key") for one in found):
            raise MarkProblem(
                f"{where} marks {setting.group('key')}, which an earlier mark "
                "already marks")
        found.append(Mark(feature=opened.group("feature").strip(),
                          key=setting.group("key"), words=said, line=at + 1,
                          offered=_offered(lines, at)))
        index = at + 1
    return tuple(found)


def _offered(lines: list[str], at: int) -> tuple[tuple[str, str], ...]:
    """`(setting, value)` for each line, of the setting at index `at` of the
    starter configuration's `lines` and the block it opens, whose value
    writes a figure: the name the line sets and its value as written.

    The block is the lines beneath the setting indented past it and commented
    out as it is — the tracker's block beneath its commented `tracker:` line,
    say — so a line a repository is told to add is read whole."""
    hashed = "# " if lines[at].startswith("# ") else ""

    def in_block(line: str) -> bool:
        return line.startswith(hashed) and line[len(hashed):][:1].isspace()

    block = itertools.takewhile(in_block, lines[at + 1:])
    offered = []
    for line in [lines[at], *block]:
        setting = OFFERED_SETTING.match(line[len(hashed):])
        if setting and any(_figures_on(setting.group("value"))):
            offered.append((setting.group("key"),
                            setting.group("value").strip()))
    return tuple(offered)


def starter_values(text: str) -> dict:
    """The values the starter configuration's `text` gives a repository when
    l5-init is given no options, read with the one reading of a
    configuration's text."""
    written = harness_config.written_value(DEFAULT_TEST_COMMAND)
    return harness_config.config_from_text(
        text.replace(TEST_COMMAND_SLOT, written))


def read_starter(harness_root: Path | None = None) -> Starter:
    """The harness's starter configuration, read whole: its text, its marks
    and the values it gives a repository.

    Raises `MarkProblem` naming the line where a mark cannot be read as one
    (`marks`) or a braced name outside the braces written as they stand is
    one the harness resolves no figure for (`unresolved_figures`). The marks
    are read first, so a mark naming a figure nothing resolves is named as
    the mark it is.
    """
    harness_root = harness_root or HARNESS_ROOT
    text = (harness_root / TEMPLATE_PATH).read_text(encoding="utf-8")
    found = marks(text, harness_config.declared_config_keys(harness_root))
    unresolved_figures(text)
    return Starter(text=text, marks=found, values=starter_values(text))


def written_config(starter: Starter, written_command: str) -> str:
    """The configuration a first setup writes: the starter configuration with
    each figure filled in for the configuration being written, and then the
    test command's slot replaced by `written_command`, the command as
    `harness_config.written_value` writes it. The figures are filled first,
    so a brace in the command is written exactly as given."""
    config = harness_config.config_from_text(
        starter.text.replace(TEST_COMMAND_SLOT, written_command))
    return filled_in(starter.text, config).replace(
        TEST_COMMAND_SLOT, written_command)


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


def _where(mark: Mark, config_text: str, config: dict) -> str:
    """Where in the repository's configuration `mark`'s setting is changed.

    Where the configuration has no line for it, the entry names the starter
    configuration's line to add, and states each figure that line, or the
    block it opens, writes in a value as the number resolved for the
    repository (`config`), as the mark's words are stated: the line pointed
    at carries the figure's name, which no repository can use as it stands.
    """
    path = CONFIG_PATH.as_posix()
    found = line_for(config_text, mark.key)
    if found is None:
        filled = [f"{setting} at {_fill_line(value, config)}"
                  for setting, value in mark.offered]
        return (f"{path} has no line for it: add a {mark.key} line, written "
                "as the harness's starter configuration writes it at "
                f"{TEMPLATE_PATH.as_posix()} line {mark.line}"
                + (f", with {_joined(filled)}" if filled else ""))
    number, commented = found
    if commented:
        return (f"{path} line {number}, commented out there: uncomment it "
                "and fill it in")
    return f"{path} line {number}"


def _joined(items: list[str]) -> str:
    """`items` as ordinary English: one is itself, two are "A and B", and
    more are "A, B and C"."""
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def left_to_fill_in(config: dict, config_text: str,
                    harness_root: Path | None = None, *,
                    starter: Starter | None = None) -> list[Entry]:
    """What a repository whose configuration is `config`, written as
    `config_text`, still has to fill in.

    Grouped by feature, the features in the order the starter configuration
    first marks each, and within one feature in the order its marks are
    written — so a feature keeps its place however much of the list is
    filled in. `starter` is the starter configuration already read, and it is
    read from `harness_root` where none is given, raising `MarkProblem` where
    it cannot be read.
    """
    starter = starter or read_starter(harness_root)
    found = starter.marks
    features = list(dict.fromkeys(mark.feature for mark in found))
    return [
        Entry(feature=mark.feature, key=mark.key,
              where=_where(mark, config_text, config),
              consequence=_fill_line(mark.words, config))
        for mark in sorted(found, key=lambda one: features.index(one.feature))
        if left_unfilled(mark, config, starter.values)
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
    where none was given. First the starter configuration is read whole, and
    one it cannot read — a mark it cannot read as one, or a braced name it
    resolves no figure for — is refused, exit one, naming the line on stderr,
    before anything is installed.

    Where `target` holds no configuration, it is set up: the configuration's
    text is worked out first, its figures filled in and the test command, or
    `DEFAULT_TEST_COMMAND`, placed, and a test command no configuration line
    can hold is refused, exit one, named with the reason on stderr, before
    anything is created. Then the harness's directories, the starter
    standards and the list of brief kinds are installed where each is
    missing, and the configuration is written last, whole or not at all
    (`atomic_write.write_text`), so a setup that raises partway, its own
    write included, leaves none and the next run sets the repository up
    again.

    Where it holds one, a test command given is refused before anything is
    written, naming the line to edit, and a configuration that cannot be read
    is reported with nothing installed, both exit one; otherwise the list of
    brief kinds is installed where the configuration names one of its own
    and nothing is there, and nothing else is.

    Either way each file and directory installed is named, and the list of
    what is left to fill in is printed for the repository as it then stands.
    A file that cannot be written raises, exiting non-zero naming it, as it
    always has.
    """
    harness_root = harness_root or HARNESS_ROOT
    templates = harness_root / "templates"
    harness_dir = target / ".harness"
    config_file = target / CONFIG_PATH
    existing = config_file.is_file()

    try:
        starter = read_starter(harness_root)
    except MarkProblem as problem:
        print(f"The harness's starter configuration cannot be read, so "
              f"nothing was installed: {problem}", file=sys.stderr)
        return 1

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
        config_text = written_config(starter, written)
        config = harness_config.config_from_text(config_text)

    directories: list[Path] = []
    standards: list[Path] = []
    if not existing:
        for sub in HARNESS_SUBDIRECTORIES:
            directory = harness_dir / sub
            if not directory.exists():
                directory.mkdir(parents=True)
                directories.append(directory)
        standards = _install(templates / "standards", "*.md",
                             harness_dir / "standards")
    brief_list = install_brief_categories(target, harness_root, config)
    if not existing:
        # Written last, and whole or not at all through the harness's one
        # temporary-and-replace write: its existence is what says a setup
        # finished, so a write cut off partway must leave no file rather than
        # an empty or a partial one. That write puts Unix line endings on
        # every system, so the configuration a Windows developer initializes
        # is the file a Mac developer would have.
        atomic_write.write_text(config_file, config_text)

    installed = [*directories, *([] if existing else [config_file]),
                 *standards, *([] if brief_list is None else [brief_list])]
    _say_installed(target, installed, existing)
    print()
    print(said(left_to_fill_in(config, config_text, starter=starter)))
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
    own and is left as it is. The folder it goes in is made where it is
    missing, the one folder a re-run makes.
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
