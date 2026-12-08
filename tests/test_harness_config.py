"""What `harness_config` reads and writes: a target's configuration, and the
workflow definitions a harness root holds.

A configured value is read by one rule, the story parser's, and written into a
configuration line by one writer, which l5-init writes the test command
through. The values below are in the shapes a command joined by Windows' rules
takes — its first and last words each quoted, one quoted word, quotes escaped
with a backslash — and run on any system, by naming the system to
`command_words` where a command is joined.

The definitions used below are built by the fixture in `tests/conftest.py` and
written into roots these tests own. The subject is the reader — which names it
reports, and what it says about a name it cannot answer — and a definition is
its input, so reading `workflows/story-workflow.json` here would make what this
repository deploys into something the suite enforces, and would leave the
central case unexercised: a root that holds more than one definition, which
this repository is not.
"""
import inspect
import itertools
from pathlib import Path

import pytest

import conftest

import adapters
import command_words
import github_tracker
import harness_config
import operating_system
import per_system_config
import story_coordinator
import story_parser
import target_init
import tracker
from operating_system import POSIX, WINDOWS

#: Two definitions differing only in name. Nothing here loads a stage or runs
#: one, so the shape a workflow needs to be *runnable* is beside the point;
#: what matters is that the root holds two of them and that their names sort in
#: a known order.
FIRST = conftest.build_workflow(conftest.workflow_stage(),
                                name="alpha-workflow")
SECOND = conftest.build_workflow(conftest.workflow_stage(),
                                 name="beta-workflow")

#: A name neither definition carries.
UNDEFINED = "gamma-workflow"


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    """A harness root holding both definitions."""
    root = tmp_path / "harness"
    for workflow in (FIRST, SECOND):
        conftest.materialize_workflow(workflow, root)
    return root


def test_quoted_values_are_unquoted(tmp_path: Path):
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "config.yaml").write_text(
        'test_command: "echo ok"\n'
        'allowed_tools:\n'
        '  - "Bash(.venv/bin/python:*)"\n'
        "  - 'Bash(chmod:*)'\n"
        '  - Bash(ls:*)\n',
        encoding="utf-8",
    )
    config = harness_config.load_config(tmp_path)
    assert config["test_command"] == "echo ok"
    assert config["allowed_tools"] == [
        "Bash(.venv/bin/python:*)",
        "Bash(chmod:*)",
        "Bash(ls:*)",
    ]


# --------------------------------------------------------------------------
# How a configured value is read
# --------------------------------------------------------------------------

#: A key and a list no harness reader reads, so what is written under them is
#: only read back.
KEY = "zzz_value"
LIST = "zzz_list"

#: A program a Windows command line names, its path holding a space.
WINDOWS_PROGRAM = r"C:\Program Files\Git\bin\sh.exe"

#: A command line whose first and last words are each quoted, as Windows'
#: rules join a program and a last argument that each hold a space.
FIRST_AND_LAST_QUOTED = rf'"{WINDOWS_PROGRAM}" -c "pwd >> C:\work dir\log"'

#: A command line that is one quoted word.
ONE_QUOTED_WORD = f'"{WINDOWS_PROGRAM}"'

#: A command line enclosed in double quotes that it also holds, each escaped
#: with a backslash, as a JSON string writes them.
ESCAPED_QUOTES = r'"sh -c \"echo ok\""'


def configuration(root: Path, text: str) -> dict:
    """`text` as the configuration file of a target at `root`, as
    `load_config` reads it."""
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(text, encoding="utf-8",
                                                   newline="\n")
    return harness_config.load_config(root)


def test_a_value_whose_first_and_last_words_are_quoted_is_read_as_written(tmp_path):
    # The quote that opens it occurs between its first and last characters, so
    # no surrounding pair is stripped, on a value's line or as a list item.
    config = configuration(tmp_path, f"{KEY}: {FIRST_AND_LAST_QUOTED}\n"
                                     f"{LIST}:\n  - {FIRST_AND_LAST_QUOTED}\n")
    assert config[KEY] == FIRST_AND_LAST_QUOTED
    assert config[LIST] == [FIRST_AND_LAST_QUOTED]


def test_a_value_holding_its_enclosing_quote_escaped_is_read_as_written(tmp_path):
    # A backslash escapes nothing, so the escaped quotes are quotes between the
    # pair, which is then not stripped, and every backslash is kept.
    config = configuration(tmp_path, f"{KEY}: {ESCAPED_QUOTES}\n"
                                     f"{LIST}:\n  - {ESCAPED_QUOTES}\n")
    assert config[KEY] == ESCAPED_QUOTES
    assert config[LIST] == [ESCAPED_QUOTES]


def test_a_value_enclosed_whole_in_one_pair_is_read_without_it(tmp_path):
    # Its control: the same reader strips a pair whose quote occurs nowhere
    # between them -- a quoted Windows program, and a whole command line held
    # in single quotes -- and keeps the backslashes and double quotes inside.
    held = f"'{FIRST_AND_LAST_QUOTED}'"
    escaped = f"'{ESCAPED_QUOTES}'"
    config = configuration(tmp_path, f"{KEY}: {ONE_QUOTED_WORD}\n"
                                     f"{LIST}:\n  - {held}\n  - {escaped}\n")
    assert config[KEY] == WINDOWS_PROGRAM
    assert config[LIST] == [FIRST_AND_LAST_QUOTED, ESCAPED_QUOTES]


def test_the_configuration_reader_and_the_story_parser_read_quotes_by_one_function(
        tmp_path, monkeypatch):
    # The story parser's quote function stood in for by one that marks each
    # text it is handed, so a value or list item either reader read by a rule
    # of its own would come back unmarked. An empty text is handed back as it
    # is, so a key opening a list still opens one.
    def marking(text: str) -> str:
        return f"<{text}>" if text else text

    monkeypatch.setattr(story_parser, "unquote", marking)
    config = configuration(tmp_path, f"{KEY}: one\n{LIST}:\n  - two\n  - 'three'\n")
    assert config[KEY] == "<one>"
    assert config[LIST] == ["<two>", "<'three'>"]
    assert story_parser.parse("a: 'four'\n", {}) == {"a": "<'four'>"}


# --------------------------------------------------------------------------
# How a configured value is written
# --------------------------------------------------------------------------

#: Commands by their words, each joined below by Windows' rules and by POSIX's.
COMMANDS = {
    "one-quoted-word": [WINDOWS_PROGRAM],
    "first-and-last-words-quoted": [WINDOWS_PROGRAM, "-c", r"pwd >> C:\work dir\log"],
    "backslashes-and-double-quotes": ["sh", "-c", r'echo "a b" \ done'],
    "a-single-quote": ["sh", "-c", "echo it's done"],
    "one-word-with-a-space": ["a b"],
    "nothing-quoted": ["pytest", "-q"],
}


def read_back(root: Path, values: dict[str, str]) -> dict:
    """Each of `values`, written by the harness's writer under its key, as
    `load_config` reads the configuration they are written into."""
    return configuration(root, "".join(
        f"{key}: {harness_config.written_value(value)}\n"
        for key, value in values.items()))


@pytest.mark.parametrize("system", [WINDOWS, POSIX])
def test_a_command_joined_by_either_system_s_rules_is_read_back_exactly(
        tmp_path, system):
    joined = {f"zzz_{index}": command_words.join(words, system=system)
              for index, words in enumerate(COMMANDS.values())}
    config = read_back(tmp_path, joined)
    for key, words in zip(joined, COMMANDS.values()):
        assert config[key] == joined[key], (system, words)
        # And it splits back, by the same system's rules, into its words.
        assert command_words.split(config[key], system=system) == words


#: The characters every value of the exhaustive case below is made of: a
#: letter, a space and a backslash, and every character the story parser
#: declares a value may be enclosed in.
CHARACTERS = ("a", " ", "\\", *story_parser.QUOTES)

#: The longest value that case writes. A refused value holds every quote
#: character and one character more, which makes it read differently bare, so
#: one past the quote characters is the shortest that can be refused; one more
#: again lets a refused value also hold a character that is neither.
LONGEST = len(story_parser.QUOTES) + 2


def test_every_value_a_line_can_hold_is_written_so_it_reads_back_exactly(tmp_path):
    # Every value of up to LONGEST of CHARACTERS. Each one the writer answers
    # reads back exactly; each it refuses would not have read back written as
    # it stands, and holds every quote character; and a value lacking any
    # quote character is never refused, since enclosing it in one it lacks
    # reads back.
    values = ["".join(value) for length in range(1, LONGEST + 1)
              for value in itertools.product(CHARACTERS, repeat=length)]
    written, refused = {}, {}
    for index, value in enumerate(values):
        try:
            written[f"zzz_written_{index}"] = (
                value, harness_config.written_value(value))
        except harness_config.UnwritableValue:
            refused[f"zzz_refused_{index}"] = value
    assert written and refused

    config = configuration(tmp_path, "".join(
        [f"{key}: {text}\n" for key, (_value, text) in written.items()]
        + [f"{key}: {value}\n" for key, value in refused.items()]))
    for key, (value, _text) in written.items():
        assert config[key] == value, (value, config[key])
    for key, value in refused.items():
        assert config[key] != value, value
        assert all(quote in value for quote in story_parser.QUOTES), value


#: Values no configuration line can hold, by what keeps each out.
UNWRITABLE = {
    "empty": "",
    "a-line-break": "echo one\necho two",
    "a-comment-s-start": "pytest -k 'not slow' # quick",
    "no-enclosing-quote-reads-back": "'say \"hi\"'",
}


def names(message: str, value: str) -> bool:
    """Whether `message` names `value`: as written, or quoted where written as
    it is it would be lost in the text around it."""
    return repr(value) in message or (
        value.strip() != "" and "\n" not in value and value in message)


def test_a_value_no_line_can_hold_is_refused_naming_it_and_why():
    reasons = []
    for value in UNWRITABLE.values():
        with pytest.raises(harness_config.UnwritableValue) as refusal:
            harness_config.written_value(value)
        message = str(refusal.value)
        assert names(message, value), (value, message)
        # What is left once the value is taken out says why: a reason that
        # differs with what keeps each value out.
        reason = message.replace(repr(value), "")
        if value:
            reason = reason.replace(value, "")
        reasons.append(reason.strip())
    assert all(reasons), reasons
    assert len(set(reasons)) == len(reasons), reasons


# --------------------------------------------------------------------------
# What l5-init writes for the test command
# --------------------------------------------------------------------------

#: Test commands l5-init is handed below, each joined by a system's rules.
INITIAL_COMMANDS = {
    "one-quoted-word": command_words.join(COMMANDS["one-quoted-word"],
                                          system=WINDOWS),
    "first-and-last-words-quoted": command_words.join(
        COMMANDS["first-and-last-words-quoted"], system=WINDOWS),
    "one-word-with-a-space": command_words.join(COMMANDS["one-word-with-a-space"],
                                                system=POSIX),
    "nothing-quoted": command_words.join(COMMANDS["nothing-quoted"], system=POSIX),
}


@pytest.mark.parametrize("command", list(INITIAL_COMMANDS.values()),
                         ids=list(INITIAL_COMMANDS))
def test_l5_init_writes_the_test_command_so_it_reads_back_exactly(tmp_path, command):
    assert target_init.initialize(tmp_path, command) == 0
    assert harness_config.load_config(tmp_path)["test_command"] == command


#: Test commands carrying braces, by what the braces are elsewhere in the
#: starter configuration: a name l5-init fills in there as a figure, the
#: test-selection command's substitution point, the slot the command itself is
#: written into, and names nothing resolves, single and doubled.
BRACED_COMMANDS = {
    "a-figure-s-name": f"pytest -k {{{next(iter(target_init.FIGURES))}}}",
    "the-substitution-point": f"pytest {story_coordinator.TEST_SUBSTITUTION}",
    "the-command-s-own-slot": f"echo {target_init.TEST_COMMAND_SLOT}",
    "names-nothing-resolves": "echo {zzz_nothing_resolves} {{zzz_nor_this}}",
}


@pytest.mark.parametrize("command", list(BRACED_COMMANDS.values()),
                         ids=list(BRACED_COMMANDS))
def test_l5_init_writes_a_test_command_carrying_braces_exactly_as_given(
        tmp_path, command):
    """The figures are filled in before the command is placed, so a brace in
    the command is the command's: a figure's name is not filled in, the
    substitution point and the slot are not replaced, and a name nothing
    resolves is not refused, since the refusal holds the starter
    configuration rather than what a developer hands l5-init. The
    configuration reads back exactly the command given."""
    assert target_init.initialize(tmp_path, command) == 0
    assert harness_config.load_config(tmp_path)["test_command"] == command


@pytest.mark.parametrize("command", list(UNWRITABLE.values()), ids=list(UNWRITABLE))
def test_l5_init_refuses_a_test_command_no_line_can_hold_and_creates_nothing(
        tmp_path, capsys, command):
    target = tmp_path / "target"
    target.mkdir()
    with pytest.raises(harness_config.UnwritableValue) as refusal:
        harness_config.written_value(command)

    assert target_init.initialize(target, command) != 0
    assert list(target.iterdir()) == []
    # Named on stderr with the reason, as the writer refused it.
    assert str(refusal.value) in capsys.readouterr().err

    # The control for that empty listing: the same target, handed a command a
    # line can hold, holds what l5-init creates.
    assert target_init.initialize(target, INITIAL_COMMANDS["nothing-quoted"]) == 0
    assert list(target.iterdir()) != []


# --------------------------------------------------------------------------
# The names a harness root holds
# --------------------------------------------------------------------------


def test_workflow_names_reports_every_definition_under_a_root_sorted(harness):
    assert harness_config.workflow_names(harness) == tuple(
        sorted((FIRST["name"], SECOND["name"])))


def test_a_root_with_no_workflows_directory_holds_no_definitions(tmp_path):
    """Its control is the same root once a definition is written into it, so
    the empty answer is a fact about the root rather than a reader that reports
    nothing whatever it is given."""
    bare = tmp_path / "bare"
    bare.mkdir()
    assert harness_config.workflow_names(bare) == ()

    conftest.materialize_workflow(FIRST, bare)
    assert harness_config.workflow_names(bare) == (FIRST["name"],)


def test_the_names_reported_are_the_names_load_workflow_takes(harness):
    """Otherwise a refusal could list names that cannot be asked for."""
    for name in harness_config.workflow_names(harness):
        assert harness_config.load_workflow(harness, name, {})["name"] == name


# --------------------------------------------------------------------------
# The refusal for a name no definition answers
# --------------------------------------------------------------------------


def test_loading_a_name_with_no_definition_raises_naming_both_halves(harness):
    """The name asked for and the names the harness holds, so the refusal is
    actionable without listing the directory."""
    with pytest.raises(harness_config.UnknownWorkflow) as excinfo:
        harness_config.load_workflow(harness, UNDEFINED, {})

    unknown = excinfo.value
    assert unknown.workflow == UNDEFINED
    assert unknown.problems
    reported = " ".join(unknown.problems)
    assert UNDEFINED in reported
    for name in harness_config.workflow_names(harness):
        assert name in reported, name


def test_a_defined_name_raises_nothing(harness):
    """The control for the refusal above: the same root and the same call,
    differing only in the name asked for."""
    assert harness_config.load_workflow(
        harness, FIRST["name"], {})["name"] == FIRST["name"]


def test_the_refusal_from_a_root_holding_nothing_says_so(tmp_path):
    empty = tmp_path / "empty"
    (empty / "workflows").mkdir(parents=True)

    with pytest.raises(harness_config.UnknownWorkflow) as excinfo:
        harness_config.load_workflow(empty, UNDEFINED, {})

    assert "no workflow definitions" in " ".join(excinfo.value.problems)


def test_load_workflow_keeps_the_signature_every_caller_uses():
    """The refusal is raised where the definition cannot be read, so no caller
    had to change to gain it — including the historical callers recovered under
    `tests/history-fixtures/`."""
    assert list(inspect.signature(harness_config.load_workflow).parameters) == [
        "harness_root", "name", "config"]


# --------------------------------------------------------------------------
# A block: a key whose indented lines beneath it are its own settings
# --------------------------------------------------------------------------

#: A key no harness reader reads, written with a block beneath it, so what is
#: written under it is only read back.
BLOCK = "zzz_block"


def per_system(key: str, system: str) -> str:
    """`key` written as the line for `system` alone, by the suffix the
    per-system reader declares for it."""
    return f"{key}{per_system_config.SEPARATOR}{per_system_config.SUFFIXES[system]}"


def as_running_on(monkeypatch, system: str) -> None:
    """The platform layer answering `system` as the one running, so the
    loader resolves its per-system lines for that system."""
    monkeypatch.setattr(operating_system, "running", lambda: system)


def test_a_key_whose_indented_lines_are_settings_reads_as_a_mapping(tmp_path):
    # The block ends at the next unindented line, which is read as a key of
    # the configuration again and not as a setting of the block.
    config = configuration(tmp_path, f"{BLOCK}:\n  first: one\n  second: two\n"
                                     f"{KEY}: after\n")
    assert config[BLOCK] == {"first": "one", "second": "two"}
    assert config[KEY] == "after"


def test_inside_a_block_a_key_with_nothing_after_it_opens_a_list(tmp_path):
    config = configuration(tmp_path, f"{BLOCK}:\n  names:\n    - one\n    - two\n"
                                     "  last: three\n  none:\n")
    assert config[BLOCK] == {"names": ["one", "two"], "last": "three", "none": []}


def test_a_key_with_items_beneath_it_is_still_a_list(tmp_path):
    # A key with nothing beneath it is still an empty list, as before blocks;
    # and, as the control that the reader can tell the two apart, the same
    # file's key with indented settings beneath it reads as a block.
    config = configuration(tmp_path, f"{LIST}:\n  - one\n  - two\n{KEY}:\n"
                                     f"{BLOCK}:\n  first: one\n")
    assert config[LIST] == ["one", "two"]
    assert config[KEY] == []
    assert config[BLOCK] == {"first": "one"}


def test_a_comment_cuts_every_line_inside_a_block(tmp_path):
    # The opening line's comment leaves a key with nothing after it, a value's
    # comment leaves the value, an indented comment is no setting, and an
    # unindented comment is no line at all, so it ends nothing.
    config = configuration(tmp_path, f"{BLOCK}:  # the block opens here\n"
                                     "  first: one  # said after the value\n"
                                     "  # second: two\n"
                                     "# a comment between two settings\n"
                                     "  third: three\n")
    assert config[BLOCK] == {"first": "one", "third": "three"}
    # The control for the absence of `second`: the same line without its
    # marker is read as a setting of the block.
    uncommented = configuration(tmp_path / "uncommented",
                                f"{BLOCK}:\n  second: two\n")
    assert uncommented[BLOCK] == {"second": "two"}


def test_a_value_inside_a_block_is_read_as_a_value_line_reads_it(tmp_path):
    held = f"'{FIRST_AND_LAST_QUOTED}'"
    config = configuration(tmp_path, f"{BLOCK}:\n  first: {FIRST_AND_LAST_QUOTED}\n"
                                     f"  second: {ONE_QUOTED_WORD}\n"
                                     f"  names:\n    - {held}\n"
                                     f"{KEY}: {ONE_QUOTED_WORD}\n")
    assert config[BLOCK] == {"first": FIRST_AND_LAST_QUOTED,
                             "second": WINDOWS_PROGRAM,
                             "names": [FIRST_AND_LAST_QUOTED]}
    assert config[BLOCK]["second"] == config[KEY]


def test_a_block_is_read_by_the_one_quote_function(tmp_path, monkeypatch):
    # The quote function stood in for by one marking each text it is handed,
    # as above, so a setting or item the block read by a rule of its own
    # would come back unmarked.
    def marking(text: str) -> str:
        return f"<{text}>" if text else text

    monkeypatch.setattr(story_parser, "unquote", marking)
    config = configuration(tmp_path, f"{BLOCK}:\n  first: 'one'\n"
                                     "  names:\n    - two\n")
    assert config[BLOCK] == {"first": "<'one'>", "names": ["<two>"]}


@pytest.mark.parametrize("system", [WINDOWS, POSIX])
def test_a_per_system_line_inside_a_block_resolves_for_the_running_system(
        tmp_path, monkeypatch, system):
    as_running_on(monkeypatch, system)
    config = configuration(tmp_path, f"{BLOCK}:\n"
                                     f"  {per_system('first', WINDOWS)}: for-{WINDOWS}\n"
                                     f"  {per_system('first', POSIX)}: for-{POSIX}\n"
                                     "  second: for-both\n")
    assert config[BLOCK] == {"first": f"for-{system}", "second": "for-both"}


#: Two settings the GitHub adapter declares as text, read off its declaration.
FIRST_SETTING, SECOND_SETTING = [setting.name for setting in github_tracker.ADAPTER.settings
                                 if setting.kind == adapters.TEXT][:2]


def tracker_blocks_text() -> str:
    """A tracker block for every system and one written for Windows alone,
    the Windows one leaving out a setting the other carries."""
    named = f"  {adapters.ADAPTER_KEY}: {github_tracker.NAME}\n"
    return (f"{tracker.TRACKER_KEY}:\n{named}"
            f"  {FIRST_SETTING}: everywhere\n  {SECOND_SETTING}: also-everywhere\n"
            f"{per_system(tracker.TRACKER_KEY, WINDOWS)}:\n{named}"
            f"  {FIRST_SETTING}: on-windows\n")


def test_a_tracker_block_written_for_windows_takes_the_place_of_the_block_whole(
        tmp_path, monkeypatch):
    # Whole: the setting the Windows block leaves out is not carried over from
    # the block it replaces.
    as_running_on(monkeypatch, WINDOWS)
    config = configuration(tmp_path, tracker_blocks_text())
    assert config[tracker.TRACKER_KEY] == {adapters.ADAPTER_KEY: github_tracker.NAME,
                                           FIRST_SETTING: "on-windows"}
    assert not [key for key in config if per_system_config.SEPARATOR in key]
    assert tracker.problems(config) == []


def test_the_tracker_block_written_for_windows_is_dropped_elsewhere(
        tmp_path, monkeypatch):
    as_running_on(monkeypatch, POSIX)
    config = configuration(tmp_path, tracker_blocks_text())
    assert config[tracker.TRACKER_KEY] == {adapters.ADAPTER_KEY: github_tracker.NAME,
                                           FIRST_SETTING: "everywhere",
                                           SECOND_SETTING: "also-everywhere"}
    assert not [key for key in config if per_system_config.SEPARATOR in key]
    assert tracker.problems(config) == []
