"""story-294 and story-303 validation: l5-init says what is left to fill in, and installs what is missing.

A repository set up with l5-init used to be told nothing about the settings it
still had to fill in before a feature worked, and running l5-init a second
time only refused, saying the repository was already set up. Now every run of
l5-init ends with a list of what is left, grouped by feature, each entry
naming the setting, the line of the repository's own configuration to change
and what goes wrong until it is changed. Which settings the list can name is
said in one place only: a mark beside each such setting in the starter
configuration.

Running l5-init again in a repository already set up installs only what the
repository's own configuration names and lacks — its list of brief kinds —
names it, and changes nothing the repository already has. Its standards and
folders are its own once it is set up, so a re-run installs no starter
standard and makes none of the harness's folders, and a first setup writes
its configuration last, so one that stops partway is begun again by the next
run. The configuration a first setup writes states each number the harness
declares as the harness declares it when l5-init runs, filled in where the
starter configuration writes a figure, and a starter configuration carrying a
braced name the harness resolves nothing for is refused.

This module drives l5-init the way a developer does — the real script, run in
a repository under the test's temporary directory — and reads what it printed
and what it left on disk. It leaves alone how l5-init sets up a new repository,
which `tests/test_a_target_declares_the_kinds_its_briefs_are_filed_under.py`
holds, and what the inspection does with the settings the list names, which is
the inspection modules' subject.

The subjects:

  * **the list and the marks.** For a repository l5-init has just set up with
    no options, the printed list names exactly the settings the starter
    configuration marks, each under its own feature. The marks are read by
    this module's own walk of the template rather than by the harness's, and
    two harness copies plant the case each way: a mark added is listed, a
    mark removed is not. A mark that cannot be tied to a setting the harness
    declares, or that names a figure it resolves nothing for, is refused
    naming its line rather than dropped; a brace the starter configuration
    writes as it stands is no figure in a mark, and is printed as it stands.

  * **an entry.** Each names the line of the repository's configuration to
    change, or says the configuration has no line for it and where the
    starter configuration writes one, stating as a number each figure that
    line or the block it opens offers a setting at, and says what goes wrong
    until it is filled in. Where the configuration names a setting on more
    than one line, the line named is the one the harness reads the setting's
    value from on the system l5-init runs on, and the refusal of a test
    command names the same line. A figure an entry states is the one the
    harness declares or resolves for the repository, never one typed into
    the template.

  * **what fills a setting in.** A value other than the starter's that the
    harness can use takes a setting off the list, and the tracker leaves it
    once any of its jobs would be carried out; with nothing left, l5-init
    says so. A value the harness cannot use keeps it listed, judged by the
    harness's own reading of it: an empty test command, a cap its reader
    refuses, named with that reader's problem, source folders with nothing
    beneath, a list setting written as one value, a starter's read-only tool
    grants after a later starter changed them, and a tracker the seam refuses,
    listed with each problem rather than as no tracker set up.

  * **the re-run.** It installs a missing list of brief kinds and names it,
    making a folder only as that list's parent, leaves every file that
    existed before byte for byte as it was, changes nothing the second time,
    and refuses a test command or a configuration it cannot read before
    installing anything. It installs no starter standard, whether the
    repository deleted one, replaced the starters or moved its standards
    folder, nor one a later harness ships, and names no standards folder; and
    it makes none of the folders a fresh clone lacks.

  * **the first setup.** One that stops partway leaves no configuration,
    whether it stops on a starter standard or on the configuration's own
    write, and the next run leaves the repository as a setup that never
    stopped would.

  * **the numbers written.** Every declaration the starter configuration
    states, replaced by a number nothing else carries, is what the written
    configuration carries in place of its figure; no figure is left unfilled,
    and none sits on a line the configuration reader reads as a setting. A
    braced name nothing resolves, planted outside any mark, is refused on a
    first setup and on a re-run, naming its line, with nothing installed.

Every absence asserted here sits beside a reading that finds the thing present:
a setting missing from the list beside the same list carrying it before it was
filled in; nothing new on disk beside the file a re-run did install; a starter
standard a re-run did not install beside a first setup of the same harness
installing it; nothing installed by a refused run beside the run that then
installs it; no configuration left by a stopped setup beside the one the next
run writes; no figure in an entry beside the figures on the starter line it
sends the developer to. A mark's braces written as they stand are accepted
beside the same mark refused for a name nothing resolves.

Nothing here reaches a model, and nothing reads this repository's history:
each repository is one l5-init set up for the test, and each harness that
differs from this one is a copy the test built or, where the numbers written
are the subject, this harness with its declarations replaced for the test in
the process that sets the repository up.
"""
from __future__ import annotations

import contextlib
import dataclasses
import io
import itertools
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import adapters
import conftest
import command_transport
import disk_faults
import filed_query
import harness_config
import inspection
import item_update
import operating_system
import outbox_sweep
import schema_validator
import story_coordinator
import story_inspection
import suite_pass
import target_init
import tracker
from test_a_config_key_can_be_written_per_system import line_for as written_for
from test_a_config_key_can_be_written_per_system import other as other_system

REPO_ROOT = conftest.HARNESS_ROOT

#: The starter configuration this repository ships, which l5-init reads its
#: marks from.
TEMPLATE = REPO_ROOT / target_init.TEMPLATE_PATH

#: The starter standards this repository ships, which l5-init installs.
STARTER_STANDARDS = sorted((REPO_ROOT / "templates" / "standards").glob("*.md"))

#: The value this module writes into a setting to fill it in: one no starter
#: configuration gives, so it is never the starter's value.
FILLED_IN = "zzz-filled-in"

#: The command this module configures to set a tracker up by its command keys.
OUR_SYNC_COMMAND = "zzz-our-sync"


# ==========================================================================
# Reading what l5-init printed, and what the template marks
# ==========================================================================


#: An entry of the printed list: the setting, then where to change it in
#: parentheses, then what goes wrong until it is changed.
ENTRY = re.compile(
    r"^ {4}(?P<key>[a-z_][a-z0-9_]*) \((?P<where>.*?)\): (?P<said>.*)$")

#: A feature's heading in the printed list.
HEADING = re.compile(r"^ {2}(?P<feature>\S.*)$")


@dataclass(frozen=True)
class Listed:
    """One entry as the printed list carries it."""

    feature: str
    where: str
    said: str


@dataclass
class Listing:
    """The printed list: each entry by setting, and the feature headings in
    the order printed."""

    entries: dict[str, Listed] = field(default_factory=dict)
    headings: list[str] = field(default_factory=list)


def listing(output: str) -> Listing:
    """The list l5-init printed in `output`.

    The list opens at the unindented line above its first entry, so the
    indented names of what was installed, printed before it, are not read as
    its headings. Output carrying no entry carries no list.
    """
    lines = output.splitlines()
    first = next((index for index, line in enumerate(lines)
                  if ENTRY.match(line)), None)
    found = Listing()
    if first is None:
        return found
    opening = max(index for index in range(first)
                  if lines[index] and not lines[index].startswith(" "))
    feature = ""
    for line in lines[opening + 1:]:
        entry = ENTRY.match(line)
        if entry:
            found.entries[entry.group("key")] = Listed(
                feature, entry.group("where"), entry.group("said"))
            continue
        heading = HEADING.match(line)
        if heading:
            feature = heading.group("feature")
            found.headings.append(feature)
            continue
        if line and not line.startswith(" "):
            break
    return found


@dataclass(frozen=True)
class Marked:
    """One setting a template marks, read by this module's own walk.

    `line` is the setting's own line in the template, from 1.
    """

    key: str
    feature: str
    words: str
    line: int


def marked_settings(text: str) -> list[Marked]:
    """Every setting the template `text` marks, in the order written.

    Read with the harness's statement of what a mark looks like — the line
    opening one, the lines carrying it on, and the setting line it is tied
    to — but by a walk of this module's own, so a mark the harness's reader
    dropped is still counted here and the list is held against it.
    """
    lines = text.splitlines()
    found = []
    for index, line in enumerate(lines):
        opened = target_init.MARK.match(line)
        if opened is None:
            continue
        words = [opened.group("words").strip()]
        at = index + 1
        while target_init.MARK_CONTINUES.match(lines[at]):
            words.append(target_init.MARK_CONTINUES.match(lines[at]).group(
                "words").strip())
            at += 1
        setting = target_init.MARKED_SETTING.match(lines[at])
        assert setting, f"the mark at template line {index + 1} marks no setting"
        found.append(Marked(setting.group("key"), opened.group("feature").strip(),
                            " ".join(words), at + 1))
    return found


SHIPPED_MARKS = marked_settings(TEMPLATE.read_text(encoding="utf-8"))


def key_of_the_test_command() -> str:
    """The setting the starter configuration writes the test command into,
    read off the one template line carrying the command's slot."""
    (line,) = [one for one in TEMPLATE.read_text(encoding="utf-8").splitlines()
               if target_init.TEST_COMMAND_SLOT in one and not one.startswith("#")]
    return line.split(":", 1)[0]


def literal_words(words: str) -> list[str]:
    """A mark's words with each figure taken out: the pieces between them."""
    return [piece.strip() for piece in target_init.FIGURE.split(words)[::2]
            if piece.strip()]


# ==========================================================================
# A repository's configuration, read and changed as a developer would
# ==========================================================================


def config_file(target: Path) -> Path:
    return target / target_init.CONFIG_PATH


def config_text(target: Path) -> str:
    return config_file(target).read_text(encoding="utf-8")


def write_config(target: Path, text: str) -> None:
    """Unix line endings on every system, as l5-init writes the file."""
    config_file(target).write_bytes(text.encode("utf-8"))


def setting_line(key: str, *, commented: bool) -> re.Pattern:
    """A line setting `key`, written out, or commented out by its hash."""
    hashed = r"#\s*" if commented else ""
    return re.compile(rf"^{hashed}{re.escape(key)}(?:@[a-z]+)?\s*:")


def line_of(text: str, key: str) -> int:
    """The line a configuration's `text` sets `key` on, from 1; where nothing
    sets it, the line commenting it out."""
    lines = text.splitlines()
    for commented in (False, True):
        for number, line in enumerate(lines, start=1):
            if setting_line(key, commented=commented).match(line):
                return number
    raise AssertionError(f"the configuration has no line for {key}")


def without_setting(text: str, key: str, *, commented_too: bool = False) -> str:
    """`text` with the lines setting `key` taken out — its own line and the
    indented lines beneath it — and, with `commented_too`, every line
    commenting it out as well."""
    kept = []
    dropping = False
    for line in text.splitlines(keepends=True):
        if setting_line(key, commented=False).match(line):
            dropping = True
            continue
        if dropping and line.startswith((" ", "\t")):
            continue
        dropping = False
        if commented_too and setting_line(key, commented=True).match(line):
            continue
        kept.append(line)
    return "".join(kept)


CONFIG_SCHEMA = schema_validator.load_schema(harness_config.CONFIG_SCHEMA_NAME)

#: The cap this module fills the story inspection's file cap in with: a
#: number no starter configuration gives, which the inspection's reader takes.
FILLED_IN_CAP = "7"


def usable_value(key: str) -> str:
    """A value of the repository's own for the text setting `key`, one its
    reader can use: the cap a number the story inspection takes, and any
    other setting `FILLED_IN`."""
    if key != story_inspection.MAX_FILES_KEY:
        return FILLED_IN
    cap, problem = story_inspection.max_files({key: FILLED_IN_CAP})
    assert cap is not None and problem == "", (cap, problem)
    return FILLED_IN_CAP


def filled_in(text: str, key: str) -> str:
    """`text` with the setting `key` filled in with a value of its declared
    kind that no starter configuration gives it and its reader can use.

    The tracker is set up the other way the harness reads one, by a job's
    command key, which is the exception the list makes for it.
    """
    if key == tracker.TRACKER_KEY:
        command = tracker.COMMAND_KEYS[tracker.SYNC]
        return text + f"{command}: {OUR_SYNC_COMMAND}\n"
    text = without_setting(text, key)
    if CONFIG_SCHEMA["properties"][key].get("type") == "array":
        return text + f"{key}:\n  - {FILLED_IN}\n"
    return text + f"{key}: {usable_value(key)}\n"


def snapshot(root: Path) -> dict[str, bytes | None]:
    """Every file under `root` with its bytes, and every directory with None,
    each by its path relative to `root`."""
    return {path.relative_to(root).as_posix():
            (path.read_bytes() if path.is_file() else None)
            for path in root.rglob("*")}


def set_up(tmp_path: Path, name: str = "set-up") -> Path:
    """A repository l5-init has set up with no options."""
    target = tmp_path / name
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    return target


def harness_directory(target: Path) -> Path:
    """The directory l5-init sets up in `target`: the one holding its
    configuration."""
    return config_file(target).parent


def installed_standard(target: Path, template: Path) -> Path:
    """Where l5-init put the starter standard `template` in `target`, found
    by its name rather than by a folder written here."""
    (found,) = [path for path in target.rglob(template.name) if path.is_file()]
    return found


# ==========================================================================
# The list names exactly what the template marks
# ==========================================================================


def test_a_freshly_set_up_repository_is_listed_every_marked_setting_and_nothing_else(
        tmp_path):
    """The settings the printed list names are the settings the starter
    configuration marks, one for one — a mark with no entry, or an entry with
    no mark, fails here — and l5-init names every file it installed.

    Among the marked settings are the test command, the cap on what a story's
    inspection takes in, the source folders and the tracker, each name read
    from where the harness states it rather than typed here. The stages' tool
    grants are marked too and held by the one-for-one comparison; nothing the
    harness ships states that key's name apart from the setting itself.
    """
    target = tmp_path / "fresh"
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    assert SHIPPED_MARKS, "the starter configuration marks nothing to hold the list to"

    printed = listing(result.stdout)
    assert sorted(printed.entries) == sorted(mark.key for mark in SHIPPED_MARKS), \
        result.stdout
    for key in (key_of_the_test_command(), story_inspection.MAX_FILES_KEY,
                inspection.SOURCE_DIRS_KEY, tracker.TRACKER_KEY):
        assert key in printed.entries, (key, result.stdout)

    installed = sorted(harness_directory(target).rglob("*"))
    assert installed
    for path in installed:
        assert harness_config.relative_text(path, target) in result.stdout, path


def harness_with_template(root: Path, change) -> Path:
    """A harness copy whose starter configuration is the shipped one changed
    by `change`, a function of its lines; answers the copy's l5-init."""
    script = conftest.harness_for_l5_init(root)
    copied = root / target_init.TEMPLATE_PATH
    lines = copied.read_text(encoding="utf-8").splitlines(keepends=True)
    copied.write_bytes("".join(change(lines)).encode("utf-8"))
    return script


#: The feature and the words of the mark planted below, which no mark the
#: harness ships carries.
PLANTED_FEATURE = "zzz a planted feature"
PLANTED_WORDS = "zzz what the planted mark says goes wrong."


def planted_mark_line(words: str = PLANTED_WORDS) -> str:
    """A mark's opening line with the planted feature and `words`, framed as
    the first mark the harness ships is framed, so its shape is the
    template's rather than one written here."""
    shipped = TEMPLATE.read_text(encoding="utf-8").splitlines()
    first = next(line for line in shipped if target_init.MARK.match(line))
    opened = target_init.MARK.match(first)
    return (first[:opened.start("feature")] + PLANTED_FEATURE
            + first[opened.end("feature"):opened.start("words")] + " "
            + words + "\n")


def unmarked_setting(lines: list[str]) -> int:
    """The index of the first setting the template writes out that no mark
    the harness ships names."""
    marked = {mark.key for mark in SHIPPED_MARKS}
    for index, line in enumerate(lines):
        found = re.match(r"^([a-z_][a-z0-9_]*):", line)
        if found and found.group(1) not in marked:
            return index
    raise AssertionError("the template writes out no setting it leaves unmarked")


def test_a_mark_added_to_the_template_is_listed_under_its_feature(tmp_path):
    """The planted control for one half of the comparison above: with a mark
    added above a setting the shipped template leaves unmarked, and nothing
    else changed, the list names that setting under the planted feature with
    the planted words — and still names exactly what the changed template
    marks."""
    def add(lines):
        at = unmarked_setting(lines)
        return lines[:at] + [planted_mark_line()] + lines[at:]

    script = harness_with_template(tmp_path / "harness", add)
    target = tmp_path / "planted"
    result = conftest.initialise(target, script=script)
    assert result.returncode == 0, result.stderr

    template = (tmp_path / "harness" / target_init.TEMPLATE_PATH).read_text(
        encoding="utf-8")
    marks = marked_settings(template)
    planted = [mark for mark in marks if mark.feature == PLANTED_FEATURE]
    assert len(planted) == 1, marks
    assert planted[0].key not in {mark.key for mark in SHIPPED_MARKS}

    printed = listing(result.stdout)
    assert sorted(printed.entries) == sorted(mark.key for mark in marks)
    entry = printed.entries[planted[0].key]
    assert entry.feature == PLANTED_FEATURE
    assert PLANTED_WORDS in entry.said


def test_a_mark_removed_from_the_template_is_not_listed(tmp_path):
    """The planted control for the other half: with the first shipped mark
    taken out, and nothing else changed, the list no longer names its setting
    — which a repository set up from the shipped template is listed, as the
    first test here shows — and still names exactly what the changed template
    marks."""
    removed = SHIPPED_MARKS[0]

    def remove(lines):
        opening = next(index for index, line in enumerate(lines)
                       if target_init.MARK.match(line))
        setting = removed.line - 1
        return lines[:opening] + lines[setting:]

    script = harness_with_template(tmp_path / "harness", remove)
    target = tmp_path / "unmarked"
    result = conftest.initialise(target, script=script)
    assert result.returncode == 0, result.stderr

    template = (tmp_path / "harness" / target_init.TEMPLATE_PATH).read_text(
        encoding="utf-8")
    marks = marked_settings(template)
    assert removed.key not in {mark.key for mark in marks}
    printed = listing(result.stdout)
    assert removed.key not in printed.entries, result.stdout
    assert sorted(printed.entries) == sorted(mark.key for mark in marks)
    assert printed.entries, "nothing was listed, so the absence above says nothing"


#: A setting name the harness declares nothing under, and a figure name it
#: resolves nothing for, each written into a planted mark below.
UNDECLARED_SETTING = "zzz_not_a_setting"
UNRESOLVED_FIGURE = "zzz_not_a_figure"


def above_an_unmarked_setting(lines: list[str], *planted: str) -> list[str]:
    """`lines` with `planted` put immediately above the first setting they
    write out that no shipped mark names."""
    at = unmarked_setting(lines)
    return lines[:at] + list(planted) + lines[at:]


def at_the_end(lines: list[str], *planted: str) -> list[str]:
    """`lines` with `planted` after the last of them."""
    if lines and not lines[-1].endswith("\n"):
        lines = [*lines[:-1], lines[-1] + "\n"]
    return lines + list(planted)


#: Marks that cannot be read as one: each a change of the template's lines
#: planting one, and the name its refusal must carry, where it has one.
BAD_MARKS = {
    "a mark followed by a setting the harness does not declare": (
        lambda lines: above_an_unmarked_setting(
            lines, planted_mark_line(), f"{UNDECLARED_SETTING}: {FILLED_IN}\n"),
        UNDECLARED_SETTING),
    "a mark with nothing after it": (
        lambda lines: at_the_end(lines, planted_mark_line()),
        None),
    "a mark naming a figure the harness resolves nothing for": (
        lambda lines: above_an_unmarked_setting(
            lines, planted_mark_line(f"{PLANTED_WORDS} {{{UNRESOLVED_FIGURE}}}")),
        UNRESOLVED_FIGURE),
}


@pytest.mark.parametrize("case", sorted(BAD_MARKS))
def test_a_mark_that_cannot_be_read_as_one_is_refused_naming_its_line(
        case, tmp_path):
    """A mark that cannot be tied to a setting the harness declares, or that
    names a figure the harness resolves nothing for, is refused rather than
    dropped, since a mark dropped is a setting silently left off the list.
    Making the list from a harness copy carrying it raises `MarkProblem`
    naming the template and the planted mark's line, and l5-init run from
    that copy exits non-zero saying the same.

    The control is the same repository's list made from the shipped
    template, which raises nothing and names every shipped mark, so the
    refusal is the planted mark's rather than the copy's or the
    repository's."""
    plant, culprit = BAD_MARKS[case]
    target = set_up(tmp_path)
    text = config_text(target)
    config = harness_config.config_from_text(text)
    shipped = target_init.left_to_fill_in(config, text)
    assert sorted(entry.key for entry in shipped) == sorted(
        mark.key for mark in SHIPPED_MARKS)

    harness = tmp_path / "harness"
    script = harness_with_template(harness, plant)
    mark_line = planted_mark_number(harness)

    with pytest.raises(target_init.MarkProblem) as refused:
        target_init.left_to_fill_in(config, text, harness)
    said = str(refused.value)
    assert target_init.TEMPLATE_PATH.as_posix() in said, said
    assert re.search(rf"\bline {mark_line}\b", said), (mark_line, said)
    if culprit is not None:
        assert culprit in said, said

    result = conftest.initialise(target, script=script)
    assert result.returncode != 0, result.stdout
    assert said in result.stdout + result.stderr, result.stderr


def planted_mark_number(harness: Path) -> int:
    """The line, from 1, of the one mark with the planted feature in the
    starter configuration of the harness copy at `harness`."""
    copied = (harness / target_init.TEMPLATE_PATH).read_text(
        encoding="utf-8").splitlines()
    (number,) = [
        number for number, line in enumerate(copied, start=1)
        if (opened := target_init.MARK.match(line))
        and opened.group("feature").strip() == PLANTED_FEATURE]
    return number


def test_a_brace_written_as_it_stands_is_no_figure_in_a_mark_and_is_printed_as_it_stands(
        tmp_path):
    """The braces the starter configuration writes as they stand are no
    figures in a mark's words any more than on any other line: the test
    command's slot, the test-selection command's substitution point, and each
    workflow token in double braces, each named from where the harness
    declares it. A mark carrying every one of them, planted in a harness
    copy, is read without a refusal, and the entry l5-init run from that copy
    prints for the marked setting carries each brace exactly as written.

    The control is the same mark with a braced name the harness resolves
    nothing for written beside them, which is still refused, naming the
    template, the mark's line and that name — so the braces are accepted for
    what they are, and not because a mark's braces have stopped being read."""
    braces = [target_init.TEST_COMMAND_SLOT, story_coordinator.TEST_SUBSTITUTION,
              *("{{" + token + "}}"
                for token in harness_config.workflow_token_values({}))]
    words = " ".join([PLANTED_WORDS, *braces])

    harness = tmp_path / "harness"
    script = harness_with_template(harness, lambda lines: above_an_unmarked_setting(
        lines, planted_mark_line(words)))
    (planted,) = [mark for mark in target_init.read_starter(harness).marks
                  if mark.feature == PLANTED_FEATURE]
    target = tmp_path / "planted"
    result = conftest.initialise(target, script=script)
    assert result.returncode == 0, result.stderr
    said = listing(result.stdout).entries[planted.key].said
    for brace in braces:
        assert brace in said, (brace, said)

    refused_harness = tmp_path / "refused"
    harness_with_template(refused_harness, lambda lines: above_an_unmarked_setting(
        lines, planted_mark_line(f"{words} {{{UNRESOLVED_FIGURE}}}")))
    with pytest.raises(target_init.MarkProblem) as refused:
        target_init.read_starter(refused_harness)
    refusal = str(refused.value)
    assert target_init.TEMPLATE_PATH.as_posix() in refusal, refusal
    assert LINE_NUMBER.findall(refusal) == [
        str(planted_mark_number(refused_harness))], refusal
    assert UNRESOLVED_FIGURE in refusal, refusal


# ==========================================================================
# What an entry says
# ==========================================================================


def test_each_entry_says_where_to_change_its_setting_and_what_goes_wrong(
        tmp_path):
    """Each entry sits under its own feature, every feature heading printed
    once however the template interleaves them; names the repository's
    configuration and the line in it that sets, or comments out, the
    setting; and carries the words its mark says, figures aside."""
    target = tmp_path / "fresh"
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    text = config_text(target)
    printed = listing(result.stdout)

    assert len(printed.headings) == len(set(printed.headings)), printed.headings
    assert set(printed.headings) == {mark.feature for mark in SHIPPED_MARKS}
    for mark in SHIPPED_MARKS:
        entry = printed.entries[mark.key]
        assert entry.feature == mark.feature, (mark, entry)
        assert target_init.CONFIG_PATH.as_posix() in entry.where, entry
        assert re.search(rf"\bline {line_of(text, mark.key)}\b", entry.where), \
            (mark.key, entry.where)
        for piece in literal_words(mark.words):
            assert piece in entry.said, (piece, entry.said)


def test_a_setting_the_configuration_has_no_line_for_is_told_what_to_add(
        tmp_path):
    """With every line naming the setting taken out of the repository's
    configuration, its entry says where the starter configuration writes the
    line to add, rather than naming a line of the repository's own; the same
    entry before the lines were taken out named the repository's line and not
    the template's, which is the control for both."""
    starter = target_init.starter_values(TEMPLATE.read_text(encoding="utf-8"))
    mark = next(one for one in SHIPPED_MARKS
                if one.key != tracker.TRACKER_KEY
                and not isinstance(starter.get(one.key), (list, dict)))
    target = set_up(tmp_path)
    template_path = target_init.TEMPLATE_PATH.as_posix()

    before = listing(conftest.initialise(target).stdout).entries[mark.key]
    assert template_path not in before.where, before

    write_config(target, without_setting(config_text(target), mark.key,
                                         commented_too=True))
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    entry = listing(result.stdout).entries[mark.key]
    assert template_path in entry.where, entry
    assert re.search(rf"\bline {mark.line}\b", entry.where), (mark, entry)


#: The system the suite runs on, which the l5-init it starts runs on too, and
#: the other one, each as the platform layer names it.
THIS_SYSTEM = operating_system.running()
OTHER_SYSTEM = other_system(THIS_SYSTEM)

#: A line number as an entry or a refusal states one.
LINE_NUMBER = re.compile(r"\bline (\d+)\b")


@dataclass(frozen=True)
class Placeholder:
    """A freshly set-up configuration as its lines, and the one line among
    them naming the test command's setting, which holds the starter's
    placeholder.

    `at` is that line's index, from 0; `value` is what it writes after the
    setting's colon, line ending included.
    """

    lines: list[str]
    at: int
    key: str
    value: str


def placeholder(text: str, key: str) -> Placeholder:
    """Where a freshly set-up configuration's `text` writes `key`, which it
    must do on one written-out line and on no other line, commented out or
    not, so each case below writes every line that names it."""
    lines = text.splitlines(keepends=True)
    naming = [index for index, line in enumerate(lines)
              if setting_line(key, commented=False).match(line)
              or setting_line(key, commented=True).match(line)]
    assert len(naming) == 1, (key, naming)
    (at,) = naming
    assert setting_line(key, commented=False).match(lines[at]), lines[at]
    return Placeholder(lines, at, key, lines[at].split(":", 1)[1])


def a_line_for_the_other_system_above(start: Placeholder):
    """A line for the system the suite is not running on, holding a command of
    the test's own, written immediately above the placeholder. The harness
    reads the placeholder here, so its line is named, now one further down."""
    planted = f"{written_for(start.key, OTHER_SYSTEM)}: {FILLED_IN}\n"
    return (start.lines[:start.at] + [planted] + start.lines[start.at:],
            start.at + 2)


def the_plain_key_written_twice(start: Placeholder):
    """The plain key written as the configuration's opening line, with a value
    of the test's own, and the placeholder after it. The harness keeps the
    later line, so the placeholder's is named."""
    return [f"{start.key}: {FILLED_IN}\n", *start.lines], start.at + 2


def a_line_for_this_system_after_the_plain_key(start: Placeholder):
    """The plain key holding a value of the test's own, followed by a line for
    the system the suite runs on holding the placeholder. The harness reads
    this system's line in place of the plain key, so this system's line is
    named: the control showing that a line written for one system is named
    where it is the one read."""
    return (start.lines[:start.at]
            + [f"{start.key}: {FILLED_IN}\n",
               f"{written_for(start.key, THIS_SYSTEM)}:{start.value}"]
            + start.lines[start.at + 1:],
            start.at + 2)


def only_a_line_for_the_other_system(start: Placeholder):
    """The placeholder's line written for the other system in place of the
    plain key. Nothing sets the setting on this system, so the entry says the
    configuration has no line for it."""
    return (start.lines[:start.at]
            + [f"{written_for(start.key, OTHER_SYSTEM)}:{start.value}"]
            + start.lines[start.at + 1:],
            None)


#: Configurations naming the test command's setting on more than one line, or
#: on a line written for one system: each a change of a freshly set-up
#: configuration answering its lines and the line, from 1, its entry must
#: name, or None where the entry must say the configuration has no line.
LINE_CASES = {case.__name__: case for case in (
    a_line_for_the_other_system_above,
    the_plain_key_written_twice,
    a_line_for_this_system_after_the_plain_key,
    only_a_line_for_the_other_system,
)}


@pytest.mark.parametrize("case", sorted(LINE_CASES))
def test_an_entry_names_the_line_the_harness_reads_its_setting_from(
        case, tmp_path):
    """Where a configuration writes the test command's setting on more than
    one line, the entry names the line the harness reads the value from on
    the system l5-init runs on: a line for this system in place of the plain
    key, the last line where the key is written twice, and never a line for
    the other system. Where only the other system's line is left, the entry
    says the configuration has no line for the setting and names where the
    starter configuration writes one.

    The line each case expects is worked out from the text that case wrote,
    and the setting is listed in every case, since the value read is still
    the starter's placeholder or is unset. A test command given to the same
    configuration is refused naming the same line, since the refusal finds
    its line the same way.
    """
    target = set_up(tmp_path)
    key = key_of_the_test_command()
    lines, expected = LINE_CASES[case](placeholder(config_text(target), key))
    write_config(target, "".join(lines))

    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    printed = listing(result.stdout)
    assert key in printed.entries, result.stdout
    where = printed.entries[key].where

    if expected is None:
        (mark,) = [one for one in SHIPPED_MARKS if one.key == key]
        assert target_init.TEMPLATE_PATH.as_posix() in where, where
        assert LINE_NUMBER.findall(where) == [str(mark.line)], where
        return

    assert target_init.CONFIG_PATH.as_posix() in where, where
    assert LINE_NUMBER.findall(where) == [str(expected)], where

    refused = conftest.initialise(target, "--test-command", "zzz-another-command")
    assert refused.returncode != 0, refused.stdout
    assert LINE_NUMBER.findall(refused.stderr) == [str(expected)], refused.stderr


#: Figures this module puts in place of what the harness declares, each one
#: no template or harness would carry, so a figure an entry states is told to
#: have come from the declaration rather than from text typed beside it.
DECLARED_CAP = 4321
DECLARED_ALLOWANCE = 9.87
DECLARED_OFF = 97531

#: An allowance a repository sets for itself.
OWN_ALLOWANCE = "0.37"

#: A number standing on its own in prose: not part of a word such as a
#: command's name, and not part of a longer number.
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")


def test_every_figure_an_entry_states_is_one_the_harness_declares_or_resolves(
        tmp_path, monkeypatch):
    """The story's rule that a figure the list states is the value the harness
    declares or resolves for that repository, never a copy typed into the
    template.

    The declarations the inspection's figures come from — the default cap,
    the per-invocation allowance and the value that switches the inspection
    off — are replaced for this test by numbers nothing else carries, and the
    list is made for a repository l5-init has just set up. Every number its
    entries state must then be one of those, and the cap and the allowance
    must be there, which is what keeps the first check from passing on a list
    that states no figure at all. A repository that sets its own allowance is
    told that allowance and not the declared one.
    """
    target = set_up(tmp_path)
    text = config_text(target)
    monkeypatch.setattr(story_inspection, "DEFAULT_MAX_FILES", DECLARED_CAP)
    monkeypatch.setattr(inspection, "DEFAULT_MAX_COST_USD", DECLARED_ALLOWANCE)
    monkeypatch.setattr(story_inspection, "SWITCHED_OFF", DECLARED_OFF)
    declared = {str(DECLARED_CAP), f"{DECLARED_ALLOWANCE:g}", str(DECLARED_OFF)}

    said = " ".join(entry.consequence for entry in target_init.left_to_fill_in(
        harness_config.config_from_text(text), text))
    assert str(DECLARED_CAP) in said, said
    assert f"{DECLARED_ALLOWANCE:g}" in said, said
    assert set(NUMBER.findall(said)) <= declared, said

    own_text = text + f"{inspection.MAX_COST_KEY}: {OWN_ALLOWANCE}\n"
    said = " ".join(entry.consequence for entry in target_init.left_to_fill_in(
        harness_config.config_from_text(own_text), own_text))
    assert OWN_ALLOWANCE in said, said
    assert f"{DECLARED_ALLOWANCE:g}" not in said, said
    assert set(NUMBER.findall(said)) <= {str(DECLARED_CAP), OWN_ALLOWANCE,
                                          str(DECLARED_OFF)}, said


# ==========================================================================
# What fills a setting in
# ==========================================================================


@pytest.mark.parametrize("key", [mark.key for mark in SHIPPED_MARKS])
def test_a_filled_in_setting_drops_off_the_list_and_no_other_does(key, tmp_path):
    """Filled in with a value other than the starter's that its reader can
    use — the tracker by a job's command key, so that the harness's own
    tracker reading carries the job out — the setting is no longer listed
    when l5-init runs again, and every other marked setting still is. The
    same repository's list carried it before it was filled in, which is the
    control for its absence."""
    target = set_up(tmp_path)
    assert key in listing(conftest.initialise(target).stdout).entries

    write_config(target, filled_in(config_text(target), key))
    if key == tracker.TRACKER_KEY:
        config = harness_config.load_config(target)
        assert any(tracker.configured(config, job) for job in tracker.JOBS)
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    printed = listing(result.stdout)
    assert key not in printed.entries, result.stdout
    assert sorted(printed.entries) == sorted(
        mark.key for mark in SHIPPED_MARKS if mark.key != key)


def test_with_every_marked_setting_filled_in_l5_init_says_nothing_is_left(
        tmp_path):
    """No entry is printed, and l5-init prints the sentence it composes for a
    list with nothing in it — which the same repository's output did not
    carry while its settings were at the starter's values."""
    target = set_up(tmp_path)
    nothing_left = target_init.said([])
    before = conftest.initialise(target)
    assert nothing_left not in before.stdout
    assert listing(before.stdout).entries

    text = config_text(target)
    for mark in SHIPPED_MARKS:
        text = filled_in(text, mark.key)
    write_config(target, text)
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    assert listing(result.stdout).entries == {}
    assert nothing_left in result.stdout, result.stdout


# ==========================================================================
# What the harness cannot use is not filled in
# ==========================================================================


def rewritten(target: Path, key: str, line: str) -> None:
    """`target`'s configuration with every line setting `key` replaced by
    `line`, written at the end."""
    write_config(target, without_setting(config_text(target), key) + line)


def listed_after(tmp_path: Path, key: str, line: str) -> Listed | None:
    """The entry l5-init lists for `key` once the configuration of a
    repository it set up writes `key` as `line`, or None."""
    target = set_up(tmp_path)
    rewritten(target, key, line)
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    return listing(result.stdout).entries.get(key)


TEST_COMMAND_KEY = key_of_the_test_command()
CAP_KEY = story_inspection.MAX_FILES_KEY
SOURCE_KEY = inspection.SOURCE_DIRS_KEY

#: Marked settings written so the harness cannot use what is there, each as
#: the line written; each must stay listed. Where the harness's own reader
#: names a problem for it, the entry carries that problem.
UNUSABLE = {
    "a-test-command-with-nothing-after-it": (TEST_COMMAND_KEY, f"{TEST_COMMAND_KEY}:\n"),
    "a-test-command-quoted-empty": (TEST_COMMAND_KEY, f'{TEST_COMMAND_KEY}: ""\n'),
    "a-cap-with-nothing-after-it": (CAP_KEY, f"{CAP_KEY}:\n"),
    "a-cap-written-as-a-word": (CAP_KEY, f"{CAP_KEY}: zzz-many\n"),
    "source-folders-with-nothing-beneath": (SOURCE_KEY, f"{SOURCE_KEY}:\n"),
}


@pytest.mark.parametrize("case", sorted(UNUSABLE))
def test_a_marked_setting_holding_what_its_reader_cannot_use_stays_listed(case, tmp_path):
    """Anything written there used to take the setting off the list. Now each
    stays listed, and the cap names the problem the story inspection's own
    reader finds in it. The same settings filled in with a usable value of
    the repository's own leave the list, as the filled-in test above shows."""
    key, line = UNUSABLE[case]
    entry = listed_after(tmp_path, key, line)
    assert entry is not None, (case, line)
    if key == CAP_KEY:
        _, problem = story_inspection.max_files(harness_config.config_from_text(line))
        assert problem and problem in entry.said, (problem, entry.said)


def test_the_cap_that_switches_the_inspection_off_leaves_the_list(tmp_path):
    """Chosen on purpose, it is no setting left to fill in. A cap written as
    a word, in the case above, stays listed, which is the control."""
    switched_off = f"{CAP_KEY}: {story_inspection.SWITCHED_OFF}\n"
    assert listed_after(tmp_path, CAP_KEY, switched_off) is None


#: Every setting the configuration schema declares as a list, and those of
#: them the starter configuration marks.
LIST_KEYS = sorted(key for key, declared in CONFIG_SCHEMA["properties"].items()
                   if declared.get("type") == "array")
MARKED_LIST_KEYS = [key for key in LIST_KEYS if key in {mark.key for mark in SHIPPED_MARKS}]
UNMARKED_LIST_KEYS = [key for key in LIST_KEYS if key not in MARKED_LIST_KEYS]


@pytest.mark.parametrize("key", LIST_KEYS)
def test_a_list_setting_written_as_one_value_is_listed_with_its_problem(key, tmp_path):
    """Whether or not the starter configuration marks it, a list setting
    written as one value on its line is listed, carrying the problem the
    harness's reading of the declared kinds names — the problem every harness
    command refuses the configuration for. A marked one is listed under its
    own feature, an unmarked one under the feature for settings every command
    refuses. Written as a list of the repository's own, it leaves the list,
    which is the control."""
    assert MARKED_LIST_KEYS and UNMARKED_LIST_KEYS
    line = f"{key}: {FILLED_IN}\n"
    (problem,) = harness_config.list_setting_problems(harness_config.config_from_text(line))
    entry = listed_after(tmp_path / "one-value", key, line)
    assert entry is not None, key
    assert problem in entry.said, entry.said
    if key in UNMARKED_LIST_KEYS:
        assert entry.feature == target_init.REFUSED_FEATURE, entry

    assert listed_after(tmp_path / "a-list", key, f"{key}:\n  - {FILLED_IN}\n") is None


ALLOWED_TOOLS = "allowed_tools"


def a_later_starter_list(lines: list[str]) -> list[str]:
    """The starter configuration's lines with the last grant of its
    allowed_tools list taken out: a later starter's own list, every grant of
    which some starter has offered."""
    opening = lines.index(f"{ALLOWED_TOOLS}:\n")
    items = [index for index in range(opening + 1, len(lines))
             if lines[index].startswith("  - ")]
    last = max(index for index in items
               if all(lines[at].startswith("  - ") for at in range(opening + 1, index + 1)))
    return lines[:last] + lines[last + 1:]


def test_an_earlier_starters_read_only_grants_stay_listed_after_a_later_starter_changes_them(
        tmp_path):
    """A repository set up by this harness keeps the starter's read-only
    allowed_tools list. Run by a later harness whose starter offers a
    different list — so the repository's no longer equals the starter's — it
    is still listed, because it still grants nothing of its own; with a
    grant of its own added, it leaves the list."""
    assert ALLOWED_TOOLS in {mark.key for mark in SHIPPED_MARKS}
    target = set_up(tmp_path)
    script = harness_with_template(tmp_path / "later-harness", a_later_starter_list)
    later = target_init.starter_values(
        (tmp_path / "later-harness" / target_init.TEMPLATE_PATH).read_text(encoding="utf-8"))
    held = harness_config.load_config(target)[ALLOWED_TOOLS]
    assert later[ALLOWED_TOOLS] != held and set(later[ALLOWED_TOOLS]) < set(held)

    still = conftest.initialise(target, script=script)
    assert still.returncode == 0, still.stderr
    assert ALLOWED_TOOLS in listing(still.stdout).entries, still.stdout

    rewritten(target, ALLOWED_TOOLS, f"{ALLOWED_TOOLS}:\n"
              + "".join(f"  - {harness_config.written_value(one)}\n"
                        for one in [*held, "Bash(zzz-our-own-build:*)"]))
    own = conftest.initialise(target, script=script)
    assert own.returncode == 0, own.stderr
    assert ALLOWED_TOOLS not in listing(own.stdout).entries, own.stdout


#: Tracker configurations the tracker seam refuses, each as text appended to
#: a repository set up with no tracker.
REFUSED_TRACKERS = {
    "an-adapter-beside-a-command-key": lambda: (
        conftest.tracker_block_text()
        + f"{tracker.COMMAND_KEYS[tracker.SYNC]}: {OUR_SYNC_COMMAND}\n"),
    "an-adapter-the-harness-does-not-ship": lambda: (
        f"{tracker.TRACKER_KEY}:\n  {adapters.ADAPTER_KEY}: zzz-no-such-adapter\n"),
    "a-setting-the-adapter-does-not-declare": lambda: conftest.tracker_block_text(
        zzz_not_a_setting="zzz"),
}


@pytest.mark.parametrize("case", sorted(REFUSED_TRACKERS))
def test_a_tracker_the_harness_refuses_is_listed_with_each_problem_and_never_as_none_set_up(
        case, tmp_path):
    """The tracker entry carries every problem the tracker seam names and
    says every harness command refuses the configuration until it is
    corrected, and none of the mark's words saying no tracker is set up —
    which the same repository's entry carried before the tracker was
    written, the control."""
    (mark,) = [one for one in SHIPPED_MARKS if one.key == tracker.TRACKER_KEY]
    target = set_up(tmp_path)
    before = listing(conftest.initialise(target).stdout).entries[tracker.TRACKER_KEY]
    pieces = literal_words(mark.words)
    assert pieces and all(piece in before.said for piece in pieces)

    write_config(target, config_text(target) + REFUSED_TRACKERS[case]())
    problems = tracker.problems(harness_config.load_config(target))
    assert problems, case
    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    entry = listing(result.stdout).entries[tracker.TRACKER_KEY]
    for problem in problems:
        assert problem in entry.said, (problem, entry.said)
    assert target_init.REFUSED_UNTIL_CORRECTED in entry.said
    assert not any(piece in entry.said for piece in pieces), entry.said


# ==========================================================================
# Running l5-init again
# ==========================================================================


def up_to_date_words() -> str:
    """What l5-init says when a run installs nothing, as the harness composes
    it, from just past the folder it names: so it is found in what a run
    printed whatever path that run was started in, and no word of it is
    typed here."""
    placeholder = Path("zzz-placeholder")
    composed = io.StringIO()
    with contextlib.redirect_stdout(composed):
        target_init._say_installed(placeholder, [], True)
    said = composed.getvalue().strip()
    folder = str(placeholder / harness_directory(placeholder).name)
    assert said.startswith(folder) and said[len(folder):].strip(), said
    return said[len(folder):]


def kinds_list(target: Path) -> Path:
    """Where `target`'s configuration names its list of brief kinds, read
    through the one resolver of that setting."""
    return harness_config.brief_categories_file(
        target, harness_config.load_config(target))


def shown(path: Path, target: Path) -> str:
    """`path` as l5-init names it, and as `snapshot` keys it: from `target`."""
    return harness_config.relative_text(path, target)


def test_a_rerun_installs_what_is_missing_names_it_and_changes_nothing_else(
        tmp_path):
    """In a repository already set up — its configuration edited, a starter
    standard rewritten as its own, a file of its own added — with its list of
    brief kinds taken away, l5-init exits zero, puts the list back as the
    harness ships it, names it, leaves every file that was there byte for
    byte as it was, and prints the list of what is left for the repository
    as it stands.

    The list of brief kinds is the one thing a re-run installs: a starter
    standard and a folder of the harness's taken away in the same repository
    stay away and are not named, which the tests below hold case by case.
    The list being named is what shows the reading of what was named can see
    a path. Run once more, with nothing missing, l5-init changes nothing,
    names nothing and says the repository is up to date, which the first
    re-run, having installed the list, did not say."""
    target = set_up(tmp_path)
    harness_dir = harness_directory(target)
    write_config(target, config_text(target) + "# a note of this repository's own\n")
    assert len(STARTER_STANDARDS) > 1, "the harness ships one starter standard"
    rewritten = installed_standard(target, STARTER_STANDARDS[0])
    removed = installed_standard(target, STARTER_STANDARDS[-1])
    rewritten.write_bytes(b"# Our own standard\n- ours\n")
    (harness_dir / "zzz-ours.md").write_bytes(b"# Ours\n")
    (target / "zzz-ours.md").write_bytes(b"# Ours too\n")
    kinds = kinds_list(target)
    shipped_kinds = harness_config.brief_categories_file(target, {})
    assert kinds != shipped_kinds, "the configuration names no list of its own"
    removed.unlink()
    kinds.unlink()
    emptied = next(harness_dir / sub for sub in target_init.HARNESS_SUBDIRECTORIES
                   if not any((harness_dir / sub).iterdir()))
    emptied.rmdir()
    before = snapshot(target)

    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    after = snapshot(target)
    for path, held in before.items():
        assert after.get(path) == held, path
    assert set(after) - set(before) == {shown(kinds, target)}
    assert kinds.read_bytes() == shipped_kinds.read_bytes()
    assert shown(kinds, target) in result.stdout, result.stdout
    for path in (removed, emptied):
        assert not path.exists(), path
        assert shown(path, target) not in result.stdout, (path, result.stdout)
    assert sorted(listing(result.stdout).entries) == sorted(
        mark.key for mark in SHIPPED_MARKS)
    assert up_to_date_words() not in result.stdout, result.stdout

    again = conftest.initialise(target)
    assert again.returncode == 0, again.stderr
    assert snapshot(target) == after
    assert shown(kinds, target) not in again.stdout, again.stdout
    assert up_to_date_words() in again.stdout, again.stdout


#: A starter standard a later harness ships and this one does not.
ADDED_STANDARD = "zzz-added-by-a-later-harness.md"


def test_a_starter_standard_a_later_harness_ships_reaches_only_a_first_setup(
        tmp_path):
    """A repository set up by this harness, run again by a copy of it that
    ships one more starter standard and differs in nothing else, is left
    exactly as it was: the standard is not installed and not named, and
    l5-init says the repository is up to date. Once a repository is set up its
    standards are its own, so a starter a later harness ships reaches only
    repositories set up after it.

    The control is a first setup by that same later harness, which installs
    the standard byte for byte and names it — so the copy does ship it, and
    the reading of what was installed can see it appear."""
    target = set_up(tmp_path)
    script = conftest.harness_for_l5_init(tmp_path / "later-harness")
    shipped = tmp_path / "later-harness" / "templates" / "standards" / ADDED_STANDARD
    shipped.write_bytes(b"# A standard a later harness ships\n")
    before = snapshot(target)

    result = conftest.initialise(target, script=script)
    assert result.returncode == 0, result.stderr
    assert snapshot(target) == before
    assert ADDED_STANDARD not in result.stdout + result.stderr, result.stdout
    assert up_to_date_words() in result.stdout, result.stdout

    fresh = tmp_path / "set-up-by-the-later-harness"
    first = conftest.initialise(fresh, script=script)
    assert first.returncode == 0, first.stderr
    installed = installed_standard(fresh, shipped)
    assert installed.read_bytes() == shipped.read_bytes()
    assert shown(installed, fresh) in first.stdout, first.stdout


def test_a_test_command_given_where_the_configuration_exists_is_refused_naming_the_line(
        tmp_path):
    """Refused before anything is written: the list of brief kinds the
    repository lacks stays missing and no file changes, and what l5-init says
    names the test command's setting and the line of the configuration that
    sets it. The same repository run again without the option installs that
    list, which shows there was something the refused run could have
    installed."""
    target = set_up(tmp_path)
    missing = kinds_list(target)
    missing.unlink()
    key = key_of_the_test_command()
    line = line_of(config_text(target), key)
    before = snapshot(target)

    refused = conftest.initialise(target, "--test-command", "zzz-another-command")
    assert refused.returncode != 0
    assert snapshot(target) == before
    said = refused.stdout + refused.stderr
    assert key in said, said
    assert re.search(rf"\bline {line}\b", said), said

    allowed = conftest.initialise(target)
    assert allowed.returncode == 0, allowed.stderr
    assert missing.is_file()


def test_a_configuration_that_cannot_be_read_is_reported_and_nothing_is_installed(
        tmp_path):
    """A configuration whose bytes are not text: l5-init exits non-zero naming
    the file, the list of brief kinds the repository lacks stays missing, and
    no file changes. With the configuration readable again, the same run
    installs that list, which is the control for the absence."""
    target = set_up(tmp_path)
    readable = config_file(target).read_bytes()
    missing = kinds_list(target)
    missing.unlink()
    config_file(target).write_bytes(b"\xff\xfe\xfa not text\n")
    before = snapshot(target)

    result = conftest.initialise(target)
    assert result.returncode != 0
    assert snapshot(target) == before
    assert target_init.CONFIG_PATH.name in result.stdout + result.stderr

    config_file(target).write_bytes(readable)
    assert conftest.initialise(target).returncode == 0
    assert missing.is_file()


#: A standards folder a repository moved its standards to, and a standard of
#: its own it keeps there or in place of the starter standards.
MOVED_STANDARDS = "zzz-our-standards"
OUR_STANDARD = "zzz-our-own-standard.md"


def deleted_a_starter(target: Path) -> None:
    """The repository deleted one starter standard."""
    installed_standard(target, STARTER_STANDARDS[0]).unlink()


def replaced_the_starters(target: Path) -> None:
    """The repository replaced the starter standards with one of its own, in
    the folder l5-init put them in, as l5-init's own advice says to."""
    folder = installed_standard(target, STARTER_STANDARDS[0]).parent
    for template in STARTER_STANDARDS:
        installed_standard(target, template).unlink()
    (folder / OUR_STANDARD).write_bytes(b"# Our own standard\n- ours\n")


def moved_the_standards_folder(target: Path) -> None:
    """The repository reads its standards from a folder of its own, holding a
    standard of its own, and took away the folder l5-init put the starters
    in."""
    folder = installed_standard(target, STARTER_STANDARDS[0]).parent
    key = standards_key(target, folder)
    moved = target / MOVED_STANDARDS
    moved.mkdir()
    (moved / OUR_STANDARD).write_bytes(b"# Our own standard\n- ours\n")
    write_config(target, without_setting(config_text(target), key)
                 + f"{key}: {MOVED_STANDARDS}\n")
    assert harness_config.load_config(target)[key] == MOVED_STANDARDS
    shutil.rmtree(folder)


#: What a repository already set up did with the starter standards: each a
#: change of the repository after its first setup.
STANDARDS_CASES = {case.__name__: case for case in (
    deleted_a_starter,
    replaced_the_starters,
    moved_the_standards_folder,
)}


def folders_named(output: str, target: Path, folders) -> list[str]:
    """Each of `folders` that `output` names, as l5-init names a path."""
    return [text for text in (shown(folder, target) for folder in folders)
            if text in output]


@pytest.mark.parametrize("case", sorted(STANDARDS_CASES))
def test_a_rerun_installs_no_starter_standard_and_names_no_standards_folder(
        case, tmp_path):
    """Once a repository is set up its standards are its own: whether it
    deleted a starter standard, replaced the starters with its own, or reads
    its standards from another folder, l5-init run again installs no starter
    standard anywhere, leaves the disk exactly as it found it, names no
    starter standard, names neither the folder the starters were put in nor
    the one the repository moved to, and says the repository is up to date.

    The control is a first setup by the same harness, which installs every
    starter standard byte for byte and names each, and whose output the same
    reading of folders finds naming the folder they went in — so the absences
    above are not a harness that ships nothing, or a reading that cannot see a
    folder named."""
    target = set_up(tmp_path)
    folders = (installed_standard(target, STARTER_STANDARDS[0]).parent,
               target / MOVED_STANDARDS)
    STANDARDS_CASES[case](target)
    before = snapshot(target)

    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    assert snapshot(target) == before
    said = result.stdout + result.stderr
    for template in STARTER_STANDARDS:
        assert template.name not in said, (template.name, said)
    assert folders_named(said, target, folders) == [], said
    assert up_to_date_words() in result.stdout, result.stdout

    fresh = tmp_path / "first-setup"
    first = conftest.initialise(fresh)
    assert first.returncode == 0, first.stderr
    for template in STARTER_STANDARDS:
        installed = installed_standard(fresh, template)
        assert installed.read_bytes() == template.read_bytes(), installed
        assert shown(installed, fresh) in first.stdout, first.stdout
    assert folders_named(first.stdout, fresh, (
        installed_standard(fresh, STARTER_STANDARDS[0]).parent,)), first.stdout


def folders_holding_no_file(root: Path) -> list[Path]:
    """Every folder under `root` with no file anywhere beneath it, deepest
    first: the folders a fresh clone of a repository that committed every file
    lacks, since git keeps a record of files alone."""
    return sorted((path for path in root.rglob("*")
                   if path.is_dir()
                   and not any(one.is_file() for one in path.rglob("*"))),
                  key=lambda path: len(path.parts), reverse=True)


def as_a_fresh_clone(target: Path) -> list[Path]:
    """`target` with the folders a fresh clone of it lacks taken away, among
    them the run and log folders a first setup leaves empty; answers them."""
    lacking = folders_holding_no_file(harness_directory(target))
    for folder in lacking:
        folder.rmdir()
    return lacking


def test_a_rerun_makes_none_of_the_folders_a_fresh_clone_lacks(tmp_path):
    """In a fresh clone of a repository already set up, which lacks every
    folder git keeps no record of, l5-init creates none of them, names none,
    leaves the disk as it found it and says the repository is up to date:
    whatever writes into one of those folders makes it.

    The control is the same clone with its list of brief kinds deleted as
    well: the same re-run restores the list and names it, so the snapshot
    taken around a run does see a path appear, and l5-init does not say the
    repository is up to date when it installed something."""
    target = set_up(tmp_path)
    lacking = as_a_fresh_clone(target)
    assert lacking, "a first setup left no folder empty, so a clone lacks none"
    before = snapshot(target)

    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    assert snapshot(target) == before
    for folder in lacking:
        assert shown(folder, target) not in result.stdout, (folder, result.stdout)
    assert up_to_date_words() in result.stdout, result.stdout

    kinds = kinds_list(target)
    kinds.unlink()
    before = snapshot(target)
    restored = conftest.initialise(target)
    assert restored.returncode == 0, restored.stderr
    assert set(snapshot(target)) - set(before) == {shown(kinds, target)}
    assert shown(kinds, target) in restored.stdout, restored.stdout
    assert up_to_date_words() not in restored.stdout, restored.stdout


#: Where a repository's configuration moves its list of brief kinds to: into
#: a folder nothing has made.
KINDS_IN_A_NEW_FOLDER = "zzz-a-new-folder/zzz-our-kinds.json"


def test_a_rerun_makes_a_folder_only_as_the_parent_of_a_file_it_installs(
        tmp_path):
    """A configuration naming its list of brief kinds in a folder that does
    not exist gets that folder made and the list installed in it, as the
    harness ships it, and the list is named. In the same run, in a repository
    lacking every folder a fresh clone lacks, nothing else is made: the
    folder made is the list's parent and no other."""
    target = set_up(tmp_path)
    key = harness_config.BRIEF_CATEGORIES_FILE_KEY
    write_config(target, without_setting(config_text(target), key)
                 + f"{key}: {KINDS_IN_A_NEW_FOLDER}\n")
    named = kinds_list(target)
    assert not named.parent.exists(), named
    lacking = as_a_fresh_clone(target)
    assert lacking, "a first setup left no folder empty, so a clone lacks none"
    before = snapshot(target)

    result = conftest.initialise(target)
    assert result.returncode == 0, result.stderr
    after = snapshot(target)
    assert set(after) - set(before) == {shown(named.parent, target),
                                        shown(named, target)}
    for path, held in before.items():
        assert after[path] == held, path
    assert named.read_bytes() == harness_config.brief_categories_file(
        target, {}).read_bytes()
    assert shown(named, target) in result.stdout, result.stdout


def standards_key(target: Path, folder: Path) -> str:
    """The setting of `target`'s configuration naming `folder`, the one
    l5-init put the starter standards in: read off the configuration it
    wrote, rather than written here."""
    config = harness_config.load_config(target)
    (key,) = [name for name, value in config.items()
              if isinstance(value, str) and value.strip()
              and (target / value).resolve() == folder.resolve()]
    return key


# ==========================================================================
# A first setup that stops partway
# ==========================================================================


def test_a_first_setup_that_stops_partway_leaves_no_configuration_and_the_next_run_finishes_it(
        tmp_path):
    """A first setup that cannot write a starter standard — a file stands
    where the folder for them goes — exits non-zero and leaves no
    configuration, so the repository is not taken for one already set up. With
    the obstacle gone, the next run is a first setup again: it writes the
    configuration, which the check for its absence then finds, names it, each
    starter standard and the list of brief kinds, and leaves the repository
    exactly as a first setup that never stopped leaves one, byte for byte.

    Where that folder goes is read off a first setup made beside it rather
    than written here, and that setup is what the finished one is held to."""
    complete = set_up(tmp_path, "never-stopped")
    folder = installed_standard(complete, STARTER_STANDARDS[0]).parent
    target = tmp_path / "stopped"
    obstacle = target / folder.relative_to(complete)
    obstacle.parent.mkdir(parents=True)
    obstacle.write_bytes(b"a file where l5-init puts the starter standards\n")

    stopped = conftest.initialise(target)
    assert stopped.returncode != 0, stopped.stdout
    assert not config_file(target).exists()

    obstacle.unlink()
    finished = conftest.initialise(target)
    assert finished.returncode == 0, finished.stderr
    assert config_file(target).is_file()
    assert snapshot(target) == snapshot(complete)
    named = [config_file(target), kinds_list(target),
             *(installed_standard(target, one) for one in STARTER_STANDARDS)]
    for path in named:
        assert shown(path, target) in finished.stdout, (path, finished.stdout)


def test_a_first_setup_whose_configuration_write_is_refused_leaves_no_configuration_and_the_next_run_writes_it(
        tmp_path, monkeypatch):
    """The configuration's existence is what says a first setup finished, so
    the configuration's own write, the last thing a first setup does, leaves
    no file when the disk refuses it, rather than an empty or a cut-off one
    the next run would take for a finished setup.

    The disk refuses every write made on the configuration's path, whatever
    route the write takes there, the way a full disk refuses it, and takes
    every other write; a write refused partway keeps the first half of what it
    was handed, as a disk filling partway does. The first setup raises that
    refusal, the disk records refusing a write on the configuration's path,
    and afterwards nothing is at that path. Every other path a first setup
    leaves — its folders, the starter standards and the list of brief kinds —
    is there byte for byte, and nothing else is, so the refusal met the
    configuration's write after the rest and left no temporary beside it.

    The next run, with nothing refused, is a first setup again: it writes the
    configuration, names it, and leaves the repository byte for byte as a
    first setup made beside it with nothing refused leaves one, which is the
    control showing a first setup does write a configuration at that path."""
    complete = set_up(tmp_path, "never-refused")
    configuration = shown(config_file(complete), complete)
    assert snapshot(complete)[configuration], "the setup beside it wrote nothing"
    target = tmp_path / "refused"
    target.mkdir()

    disk = disk_faults.Disk(disk_faults.on(config_file(target)))
    with disk.installed(monkeypatch):
        with pytest.raises(OSError) as refused:
            target_init.initialize(target)
    assert refused.value.errno == disk_faults.FULL, refused.value
    assert [one.path for one in disk.refused] == [
        disk_faults.absolute(config_file(target))], disk.refused
    assert not config_file(target).exists()
    assert snapshot(target) == {path: held for path, held
                                in snapshot(complete).items()
                                if path != configuration}

    finished = conftest.initialise(target)
    assert finished.returncode == 0, finished.stderr
    assert shown(config_file(target), target) in finished.stdout, finished.stdout
    assert snapshot(target) == snapshot(complete)


# ==========================================================================
# The numbers a new configuration is written with
# ==========================================================================


def figures_on(line: str) -> list[re.Match]:
    """Each figure `line` writes, read by this module's own walk: a name in
    braces, in the shape the harness states a figure takes (`FIGURE`), other
    than the braces the starter configuration writes as they stand — an entry
    of `LITERAL_BRACES`, or a name in double braces, the form a workflow token
    takes."""
    return [found for found in target_init.FIGURE.finditer(line)
            if found.group(0) not in target_init.LITERAL_BRACES
            and not (line[max(found.start() - 1, 0):found.start()] == "{"
                     and line[found.end():found.end() + 1] == "}")]


def unfilled(text: str) -> list[str]:
    """Every figure `text` still writes, by the line it is on."""
    return [line for line in text.splitlines() if figures_on(line)]


def filled_figures(template: str, written: str,
                   command: str) -> list[tuple[str, str]]:
    """`(figure, number)` for each figure of `template`, the starter
    configuration, and what `written`, the configuration a first setup wrote
    from it with the test command written as `command`, carries in its place.

    Read line against line: a line carrying no figure must be written exactly
    as it stands — the test command's slot holding the command — and a line
    carrying figures must match it with something in place of each.
    """
    template_lines, written_lines = template.splitlines(), written.splitlines()
    assert len(template_lines) == len(written_lines)
    filled = []
    for number, (line, wrote) in enumerate(
            zip(template_lines, written_lines), start=1):
        found = figures_on(line)
        if not found:
            assert wrote == line.replace(target_init.TEST_COMMAND_SLOT, command), \
                (number, line, wrote)
            continue
        pattern, at = "", 0
        for figure in found:
            pattern += re.escape(line[at:figure.start()]) + "(.+?)"
            at = figure.end()
        pattern += re.escape(line[at:])
        matched = re.fullmatch(pattern, wrote)
        assert matched, (number, line, wrote)
        filled.extend((figure.group("key"), value)
                      for figure, value in zip(found, matched.groups()))
    return filled


#: Where the numbers this module puts in place of the harness's declarations
#: start. The figures test checks that the starter configuration carries none
#: of them before it relies on that.
REPLACEMENTS_FROM = 7301


@dataclass
class Replaced:
    """The declarations replaced for one test, each by a number nothing else
    carries. `stated` holds each replacement as a written configuration
    states it; `by_setting` the one each setting's default was replaced by,
    by the setting's name; and `by_adapter_setting` the one each shipped
    tracker adapter's numeric setting's default was replaced by, by the
    adapter's name and the setting's."""

    stated: set[str] = field(default_factory=set)
    by_setting: dict[str, str] = field(default_factory=dict)
    by_adapter_setting: dict[tuple[str, str], str] = field(default_factory=dict)


def replacement(original, number: int):
    """`(value, stated)`: a value of `original`'s type made from `number`, and
    how a written configuration states it. A float gets a fraction, so a
    replacement that lost it, or a figure written as some other number, does
    not pass for it."""
    if isinstance(original, float):
        stated = f"{number}.5"
        return float(stated), stated
    if isinstance(original, str):
        return str(number), str(number)
    return number, str(number)


def replace_every_declaration(monkeypatch) -> Replaced:
    """Replace, for this test, every value the harness declares that the
    starter configuration states: each by a number nothing else carries.

    Each is replaced where it is declared, beside the module that reads it:
    the inspection's bounds and the scale of its severities; the file cap and
    the value that switches the inspection off; the bounds on syncing,
    sweeping, filed queries, item updates and suite passes; the mandate
    depth and the bound on an unattended wait when unset; the exit code a
    transient failure is reported with; and the numbers each shipped tracker
    adapter declares for its settings, replaced in what the tracker seam
    answers. A setting's own default is recorded by the setting's name, the
    name a figure standing for it is written under, and an adapter setting's
    default by the adapter's name and the setting's.
    """
    numbers = itertools.count(REPLACEMENTS_FROM)
    replaced = Replaced()

    def replace(module, name: str, setting: str | None = None) -> None:
        value, stated = replacement(getattr(module, name), next(numbers))
        monkeypatch.setattr(module, name, value)
        replaced.stated.add(stated)
        if setting is not None:
            replaced.by_setting[setting] = stated

    replace(story_inspection, "DEFAULT_MAX_FILES", story_inspection.MAX_FILES_KEY)
    replace(story_inspection, "SWITCHED_OFF")
    replace(inspection, "DEFAULT_MAX_FINDINGS", inspection.MAX_FINDINGS_KEY)
    replace(inspection, "DEFAULT_MAX_COST_USD", inspection.MAX_COST_KEY)
    # The floor's default has to lie on the scale, or the harness resolves no
    # floor at all: the lowest, the floor and the highest, in that order.
    lowest, floor, highest = next(numbers), next(numbers), next(numbers)
    monkeypatch.setattr(inspection, "MIN_SEVERITY_RANGE", (lowest, highest))
    monkeypatch.setattr(inspection, "DEFAULT_MIN_SEVERITY", floor)
    replaced.stated |= {str(lowest), str(floor), str(highest)}
    replaced.by_setting[inspection.MIN_SEVERITY_KEY] = str(floor)
    replace(command_transport, "DEFAULT_TIMEOUT_SECONDS", outbox_sweep.TIMEOUT_KEY)
    replace(command_transport, "TRANSIENT_EXIT_CODE")
    replace(outbox_sweep, "DEFAULT_MAX_ENTRIES", outbox_sweep.LIMIT_KEY)
    replace(filed_query, "DEFAULT_TIMEOUT_SECONDS", filed_query.TIMEOUT_KEY)
    replace(filed_query, "DEFAULT_MAX_ITEMS", filed_query.MAX_ITEMS_KEY)
    replace(item_update, "DEFAULT_TIMEOUT_SECONDS", item_update.TIMEOUT_KEY)
    replace(suite_pass, "DEFAULT_TIMEOUT_SECONDS", suite_pass.TIMEOUT_KEY)
    replace(story_coordinator, "DEFAULT_MANDATE_MAX_DEPTH",
            story_coordinator.MANDATE_MAX_DEPTH_KEY)
    replace(story_coordinator, "NO_PAUSE_WAIT")

    shipped = {}
    for name, make in tracker.shipped().items():
        adapter = make()
        settings = []
        for setting in adapter.settings:
            if isinstance(setting.default, (int, float)) and not isinstance(
                    setting.default, bool):
                # The default first and the most after it, so the most a
                # setting may be stays above its default.
                default, stated = replacement(setting.default, next(numbers))
                changed = {"default": default}
                replaced.stated.add(stated)
                replaced.by_adapter_setting[(name, setting.name)] = stated
                if setting.maximum is not None:
                    changed["maximum"], stated = replacement(
                        setting.maximum, next(numbers))
                    replaced.stated.add(stated)
                setting = dataclasses.replace(setting, **changed)
            settings.append(setting)
        shipped[name] = dataclasses.replace(adapter, settings=tuple(settings))
    monkeypatch.setattr(tracker, "shipped", lambda: {
        name: (lambda adapter=adapter: adapter)
        for name, adapter in shipped.items()})
    return replaced


#: A test command of this module's own.
OUR_COMMAND = "zzz-run-our-tests"


def test_each_figure_written_into_a_new_configuration_follows_its_declaration(
        tmp_path, monkeypatch):
    """Every value the harness declares that the starter configuration states
    is replaced, for this test, by a number nothing else carries, and a
    repository is set up. The configuration written carries, in place of
    every figure, one of those replacements, and every replacement is stated
    somewhere — so no figure is filled from a number typed into the harness or
    the template, and no declaration the template states is left typed. A
    figure standing for a setting carries that setting's replaced default
    wherever it is written. Every line carrying no figure is written exactly
    as it stands, and the file carries no figure left unfilled, where the
    same reading finds figures in the starter configuration."""
    replaced = replace_every_declaration(monkeypatch)
    template = TEMPLATE.read_text(encoding="utf-8")
    for stated in replaced.stated:
        assert not re.search(rf"(?<![\w.]){re.escape(stated)}(?![\w.])",
                             template), (stated, "the template carries it")

    target = tmp_path / "fresh"
    target.mkdir()
    assert target_init.initialize(target, OUR_COMMAND) == 0
    written = config_text(target)
    filled = filled_figures(template, written,
                            harness_config.written_value(OUR_COMMAND))
    assert filled, "the starter configuration states no figure to follow"

    stated = {number for _figure, number in filled}
    assert stated - replaced.stated == set(), [
        (figure, number) for figure, number in filled
        if number not in replaced.stated]
    assert replaced.stated - stated == set(), "a declaration stated nowhere"
    for setting, number in replaced.by_setting.items():
        assert {value for figure, value in filled if figure == setting} == {
            number}, (setting, number)

    assert unfilled(written) == []
    assert unfilled(template), "the starter configuration carries no figure"


def starter_settings(text: str) -> dict:
    """What the configuration reader takes from a starter configuration's
    `text`, a command of this module's own in the test command's slot."""
    return harness_config.config_from_text(text.replace(
        target_init.TEST_COMMAND_SLOT, harness_config.written_value(OUR_COMMAND)))


def figures_in_values(value) -> list[str]:
    """Every figure written in a value the configuration reader took, however
    deep in a block or a list it sits."""
    if isinstance(value, dict):
        return [one for item in value.values() for one in figures_in_values(item)]
    if isinstance(value, (list, tuple)):
        return [one for item in value for one in figures_in_values(item)]
    if isinstance(value, str):
        return [found.group(0) for found in figures_on(value)]
    return []


#: A setting commented out by one hash and a space, as the starter
#: configuration offers one.
COMMENTED_OUT_SETTING = re.compile(r"^# [a-z_][a-z0-9_]*: ")


def test_no_figure_sits_on_a_line_the_configuration_reader_reads_as_a_setting():
    """A figure is filled in only in a repository's copy, so in the harness's
    own copy every figure sits where the configuration reader reads nothing.
    Otherwise the starter's values, which the list compares a repository's
    settings with, would carry a brace no repository's copy carries, and a
    setting still at the starter's value would be taken for filled in. No
    value the reader takes from the starter configuration carries a figure.

    The control is the same starter configuration with one commented-out
    setting carrying a figure uncommented, in whose values the same reading
    finds that figure."""
    template = TEMPLATE.read_text(encoding="utf-8")
    assert starter_settings(template), "the reader takes nothing to look in"
    assert figures_in_values(starter_settings(template)) == []

    lines = template.splitlines(keepends=True)
    at = next(index for index, line in enumerate(lines)
              if COMMENTED_OUT_SETTING.match(line) and figures_on(line))
    uncommented = [*lines[:at], lines[at][2:], *lines[at + 1:]]
    assert figures_in_values(starter_settings("".join(uncommented))) == [
        found.group(0) for found in figures_on(lines[at])]


def offered(lines: list[str], mark: Marked) -> tuple[list[str], dict]:
    """The lines of the starter configuration's `lines` an entry for `mark`
    sends a repository with no line for its setting to — the setting's own
    line and the block it opens — and what they set, read by the
    configuration reader as a repository adding them uncommented would.

    Read by this module's own walk: the block is the lines beneath the
    setting indented past it and commented out the way it is."""
    at = mark.line - 1
    hashed = "# " if lines[at].startswith("# ") else ""
    taken = [lines[at]]
    for line in lines[at + 1:]:
        if not (line.startswith(hashed) and line[len(hashed):][:1].isspace()):
            break
        taken.append(line)
    return taken, harness_config.config_from_text(
        "".join(line[len(hashed):] + "\n" for line in taken))


def offered_defaults(values: dict, replaced: Replaced) -> list[tuple[str, str]]:
    """`(setting, number)` for each value in `values`, what a starter line and
    its block set, that writes a figure, the number being the default this
    test replaced that setting's declaration with. A starter line offers a
    setting at its default, so that is the number a repository adding the
    line is to write: a top-level setting's own, and in a tracker block the
    default the block's adapter declares for the setting."""
    found = []
    for key, value in values.items():
        if isinstance(value, dict):
            adapter = value[adapters.ADAPTER_KEY]
            found.extend((setting, replaced.by_adapter_setting[(adapter, setting)])
                         for setting, one in value.items()
                         if figures_in_values(one))
        elif figures_in_values(value):
            found.append((key, replaced.by_setting[key]))
    return found


#: A number standing on its own in an entry: not part of a word, a path or a
#: longer number, though a full stop or a comma may follow it.
STATED_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?!\w|\.\d)")


def test_an_entry_sending_a_repository_to_a_starter_line_states_each_figure_on_it_as_the_number_resolved(
        tmp_path, monkeypatch):
    """Where a repository's configuration has no line for a marked setting,
    its entry sends the developer to the starter configuration's line for it,
    and that line, or the block it opens, may offer a setting at a figure — a
    name in braces, which no repository can write as it stands. The entry
    states, for each setting so offered, the number the harness resolves for
    the repository, so no figure is left for the developer to resolve.

    A repository is set up, and every declaration the starter configuration
    states is then replaced, for this test, by a number nothing else carries,
    so the numbers an entry states cannot have been read off the repository's
    own copy, which carries the declarations as they were. With every line for
    each setting whose starter line offers a figure taken out of its
    configuration, the entry for each names the template and the starter
    line, names each setting offered at a figure, and states the replaced
    default of each, a top-level setting's own and a tracker block's setting
    as the block's adapter declares it. Every other number it states is a
    replacement too, and it carries no figure. The settings offered, and the
    defaults expected, are read by this module's own walk of the template.

    The control is the template: the cap on a story's inspection and the
    tracker are among the settings whose starter lines offer a figure, and the
    same reading of figures that finds none in an entry finds them on the
    lines it sends the developer to — so an entry naming the starter line
    without the numbers fails here."""
    target = set_up(tmp_path)
    replaced = replace_every_declaration(monkeypatch)
    lines = TEMPLATE.read_text(encoding="utf-8").splitlines()
    expected = {}
    for mark in SHIPPED_MARKS:
        sent_to, values = offered(lines, mark)
        defaults = offered_defaults(values, replaced)
        if defaults:
            expected[mark] = (sent_to, defaults)
    assert {story_inspection.MAX_FILES_KEY, tracker.TRACKER_KEY} <= {
        mark.key for mark in expected}, expected

    text = config_text(target)
    for mark in expected:
        text = without_setting(text, mark.key, commented_too=True)
    entries = {entry.key: entry for entry in target_init.left_to_fill_in(
        harness_config.config_from_text(text), text)}

    for mark, (sent_to, defaults) in expected.items():
        assert any(figures_on(line) for line in sent_to), sent_to
        where = entries[mark.key].where
        assert target_init.TEMPLATE_PATH.as_posix() in where, where
        stated = STATED_NUMBER.findall(where)
        assert str(mark.line) in stated, (mark.line, where)
        stated.remove(str(mark.line))
        for setting, number in defaults:
            assert setting in where, (setting, where)
            assert number in stated, (setting, number, where)
            stated.remove(number)
        assert set(stated) <= replaced.stated, (stated, where)
        assert figures_on(where) == [], where


# ==========================================================================
# A braced name the harness resolves nothing for
# ==========================================================================


#: What this module adds to a figure's name to misspell it, and a name in
#: double braces that no workflow token is.
MISSPELLING = "_zzz"
UNKNOWN_TOKEN = "zzz_not_a_token"


def misspelled(lines: list[str], at: int):
    """`lines` with the first figure on the line at index `at` misspelled;
    answers them, that line's number and the misspelled name."""
    line = lines[at]
    figure = figures_on(line)[0]
    wrong = figure.group("key") + MISSPELLING
    changed = line[:figure.start("key")] + wrong + line[figure.end("key"):]
    return [*lines[:at], changed, *lines[at + 1:]], at + 1, wrong


def misspelled_in_prose(lines: list[str]):
    """A figure in a comment's prose, outside any mark, misspelled."""
    return misspelled(lines, next(
        index for index, line in enumerate(lines)
        if figures_on(line) and not target_init.MARK.match(line)
        and not target_init.MARK_CONTINUES.match(line)
        and not target_init.MARKED_SETTING.match(line)))


def misspelled_on_a_commented_out_setting(lines: list[str]):
    """The figure a commented-out setting is offered at, misspelled."""
    return misspelled(lines, next(
        index for index, line in enumerate(lines)
        if COMMENTED_OUT_SETTING.match(line) and figures_on(line)))


def an_unknown_name_in_double_braces(lines: list[str]):
    """A comment naming, in double braces, a name no workflow token is."""
    planted = at_the_end(lines, "# {{" + UNKNOWN_TOKEN + "}}\n")
    return planted, len(planted), UNKNOWN_TOKEN


#: Braced names nothing resolves, planted outside any mark: each a function
#: of the starter configuration's lines answering the changed lines, the
#: planted line's number and the name planted.
UNRESOLVED_CASES = {case.__name__: case for case in (
    misspelled_in_prose,
    misspelled_on_a_commented_out_setting,
    an_unknown_name_in_double_braces,
)}


@pytest.mark.parametrize("case", sorted(UNRESOLVED_CASES))
def test_a_braced_name_nothing_resolves_is_refused_naming_its_line_before_anything_is_installed(
        case, tmp_path):
    """A starter configuration carrying, outside any mark, a braced name the
    harness resolves no figure for is refused on every run, rather than the
    name being written into a repository's configuration. Reading it raises
    `MarkProblem` naming the template, the planted line and the name; a first
    setup from a harness copy carrying it exits non-zero saying so and leaves
    the repository empty; and a re-run of a repository already set up exits
    non-zero saying so and changes nothing, though the repository lacks its
    list of brief kinds.

    The control is the shipped starter configuration: reading it raises
    nothing, and the same runs from it set the empty repository up and
    restore the other one's list — so the refusal is the planted name's, and
    each run had something it would have installed."""
    shipped = TEMPLATE.read_text(encoding="utf-8").splitlines(keepends=True)
    planted, number, culprit = UNRESOLVED_CASES[case](shipped)
    harness = tmp_path / "harness"
    script = harness_with_template(harness, lambda _lines: planted)

    with pytest.raises(target_init.MarkProblem) as refused:
        target_init.read_starter(harness)
    said = str(refused.value)
    assert target_init.TEMPLATE_PATH.as_posix() in said, said
    assert LINE_NUMBER.findall(said) == [str(number)], (number, said)
    assert culprit in said, said

    fresh = tmp_path / "first-setup"
    first = conftest.initialise(fresh, script=script)
    assert first.returncode != 0, first.stdout
    assert said in first.stderr, first.stderr
    assert list(fresh.iterdir()) == []

    target = set_up(tmp_path)
    kinds = kinds_list(target)
    kinds.unlink()
    before = snapshot(target)
    rerun = conftest.initialise(target, script=script)
    assert rerun.returncode != 0, rerun.stdout
    assert said in rerun.stderr, rerun.stderr
    assert snapshot(target) == before

    assert target_init.read_starter(REPO_ROOT).marks
    assert conftest.initialise(fresh).returncode == 0
    assert config_file(fresh).is_file()
    assert conftest.initialise(target).returncode == 0
    assert kinds.is_file()
