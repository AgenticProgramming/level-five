"""Load harness configuration and workflow definitions.

The target repository's .harness/config.yaml is written in a deliberately
small line format of the harness's own. It borrows YAML's look — `key: value`
pairs, lists of `- item` lines, and one level of block (a key whose indented
lines beneath it are its own `key: value` pairs and lists, as the `tracker`
block is written) — but is read by the rules the next paragraph and
`config_from_text`, the one reading `load_config` hands a file's text to,
state rather than by YAML's, so a line YAML would read
differently, or refuse, is read as those rules say. Parsing it directly keeps
the harness free of third-party dependencies. The story parser reads nested
blocks too, but by the story dialect's rule that a trailing `#` is part of a
value, so configuration reads its block under its own rules instead.

A `#` begins a comment wherever it falls on a line, inside quotes as well,
so no value holds one. Every value, on a `key: value` line or as a list item,
is read by `configured_value`: a value enclosed whole in one pair of matching
quotes, with that quote character nowhere between them, is read without the
pair, and any other is read as written, with nothing inside read as an
escape. That quote rule is the story parser's own, called rather than
restated. `written_value` is the one writer of a value into a line, and it
decides what to write by asking `configured_value` what each candidate reads
back as.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

import per_system_config
import schema_validator
import story_parser

# The declaration of which keys the harness reads, beside the artifact
# schemas. It is also what a target's config file is checked against at
# pre-flight: a key the schema does not declare refuses the run.
CONFIG_SCHEMA_NAME = "harness-config"

#: The configuration file's path from a target's root: the one place it is
#: typed, so every module that finds, reads, installs or names the file takes
#: it from here. Written with forward slashes, which every system reads as the
#: same file, and which is the form git is handed a path in; joined to a root
#: it becomes that system's own path.
CONFIG_PATH = PurePosixPath(".harness/config.yaml")


def undeclared_config_problems(
    config: dict, harness_root: Path | None = None
) -> list[str]:
    """One problem per key a loaded config carries that the schema does not declare.

    The declared set is the set of keys the harness reads, so a key outside
    it is a key nothing will ever act on — a retired name left behind after
    a rename, or a mistyping of a declared one. Either is refused rather
    than ignored, because ignoring it lets the run fall through to a
    default and quietly do something other than what the config asked for.

    Each problem names the offending key and lists the declared set, the
    shape the routing refusal takes: a bare "unknown key" would leave the
    developer to find the vocabulary themselves. Problems come back in the
    order the config carries the keys, and an empty list is the whole of
    "this config carries none".
    """
    declared = declared_config_keys(harness_root)
    listed = ", ".join(declared)
    return [
        f"'{key}' is not a key the harness reads; it reads: {listed}"
        + _per_system_hint(key)
        for key in config
        if key not in declared
    ]


def _per_system_hint(key: str) -> str:
    """What a key carrying a per-system suffix that cannot apply is told."""
    base, suffix = per_system_config.split_key(key)
    if suffix is None:
        return ""
    written = " or ".join(
        f"{base}{per_system_config.SEPARATOR}{name}"
        for name in per_system_config.SUFFIXES.values())
    return f" (a line for one system is written {written})"


def target_root(start: Path) -> Path | None:
    """The nearest ancestor holding .harness/config.yaml, or None.

    The walk itself, made without a disposition: a caller that must stop says
    so through `find_target_root` below, and a caller that must answer rather
    than exit — a hook whose every failure path yields no decision — reads this
    one. Two walks would be two answers to where a target begins, so there is
    one, in the shape `build_transport`/`sweep` and `resolve_settings`/`query`
    already take.
    """
    for candidate in [start, *start.parents]:
        if (candidate / CONFIG_PATH).is_file():
            return candidate
    return None


def find_target_root(start: Path) -> Path:
    found = target_root(start)
    if found is None:
        sys.exit(f"No {CONFIG_PATH} found here or above. Run l5-init first.")
    return found


#: What begins a comment, wherever on a line it falls: the reader cuts a line
#: there before reading anything else on it, and the writer refuses a value
#: holding it.
COMMENT = "#"


def configured_value(text: str) -> str:
    """The value `text`, written after `key: ` or after a list item's `- `, reads as.

    The one reading of a value: whatever follows a comment's start is cut,
    the surrounding space is dropped, and a surrounding pair of quotes is
    stripped by the story parser's `unquote` — only where that quote
    character occurs nowhere between them, so a command line whose first and
    last words are each quoted reads as written. Nothing inside is read as an
    escape. `load_config` reads every value and list item through this, and
    `written_value` asks it what each text it might write reads back as.
    """
    return story_parser.unquote(text.split(COMMENT, 1)[0].strip())


class UnwritableValue(ValueError):
    """A value no configuration line can hold, named with the reason."""


def written_value(value: str) -> str:
    """The text that, written after `key: `, `load_config` reads back as `value`.

    The value bare where it reads back bare, otherwise enclosed in the first
    quote character it does not hold that reads back. Which text reads back
    is decided by asking `configured_value`, so the rule is stated once. A
    value no line can hold raises `UnwritableValue` naming the value and why:
    an empty one, which opens a list rather than reading as a value; one
    holding a line break, since a value is read from one line; one holding a
    comment's start; or one no enclosing quote reads back.
    """
    if not value:
        why = "an empty value opens a list rather than being read as a value"
    elif value.splitlines() != [value]:
        why = "it holds a line break, and a value is read from a single line"
    elif COMMENT in value:
        why = f"it holds {COMMENT!r}, which begins a comment wherever it falls"
    else:
        candidates = [value, *(f"{quote}{value}{quote}"
                               for quote in story_parser.QUOTES)]
        for text in candidates:
            if configured_value(text) == value:
                return text
        quotes = " and ".join(story_parser.QUOTES)
        why = (f"written bare it reads back as {configured_value(value)!r}, "
               f"and it holds every quote character ({quotes}) a value "
               f"could be enclosed in")
    raise UnwritableValue(
        f"{value!r} cannot be written into a configuration line: {why}")


def load_config(target_root: Path) -> dict:
    """The target's configuration, read from its `.harness/config.yaml`.

    The file is read as UTF-8 and handed to `config_from_text`, the one
    reading of a configuration's text, so a caller holding text that is not
    yet a target's file — `l5-init` reading the starter configuration's
    values — reads it by the same rules.
    """
    path = target_root / CONFIG_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"No {CONFIG_PATH} under {target_root}; run l5-init first."
        )
    return config_from_text(path.read_text(encoding="utf-8"))


def config_from_text(text: str) -> dict:
    """A configuration's text, each value read by `configured_value`.

    A line is cut at its first `COMMENT`, wherever it falls. A `key: value`
    line sets the key. A key with nothing after it opens a list, and each
    `- item` line beneath it appends an item — unless the lines beneath it
    are indented `key: value` lines, which makes it a block: a mapping of
    those keys, ended by the next unindented line. Inside a block a key with
    nothing after it opens a list of `- item` lines indented beneath it, and
    nothing nests deeper. Every value and item is read through
    `configured_value`, and each per-system line is resolved for this
    system before the configuration is answered — inside a block as well,
    and a block written `key@windows` takes the place of `key` whole.
    """
    lines = [raw.split(COMMENT, 1)[0].rstrip()
             for raw in text.splitlines()]
    lines = [line for line in lines if line.strip()]
    config: dict = {}
    current_list: list | None = None
    block: dict | None = None
    for position, line in enumerate(lines):
        if not line[:1].isspace() and block is not None:
            block, current_list = None, None
        if line.lstrip().startswith("- ") and current_list is not None:
            current_list.append(configured_value(line.strip()[2:]))
        elif ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip(), configured_value(value)
            into = config if block is None else block
            if value:
                into[key] = value
                current_list = None
            elif block is None and _opens_block(lines, position):
                block = config[key] = {}
                current_list = None
            else:
                into[key] = current_list = []
    for key, value in config.items():
        if isinstance(value, dict):
            config[key] = per_system_config.resolve_lines(value)
    return _for_this_system(config)


def _opens_block(lines: list[str], position: int) -> bool:
    """Whether the key with nothing after it at `position` opens a block.

    It does where the next line is indented and is not a list item: the
    lines beneath it are its own `key: value` lines.
    """
    if position + 1 >= len(lines):
        return False
    following = lines[position + 1]
    return (following[:1].isspace()
            and not following.lstrip().startswith("- ")
            and ":" in following)


def _for_this_system(config: dict) -> dict:
    """`config` with each `key@windows` and `key@posix` line resolved for here.

    The choice is `per_system_config`'s, made once at load so no reader of the
    loaded configuration knows a suffix exists. A suffixed key naming neither
    system, or on a key the harness does not read, is left as written, so
    `undeclared_config_problems` refuses the run naming it. Where the declared
    keys cannot be read, every well-formed suffix is resolved, and a base the
    harness does not read is refused by that same check under its own name.
    """
    try:
        declared = declared_config_keys()
    except ValueError:
        declared = None
    return per_system_config.resolve_lines(config, declared=declared)


@dataclass(frozen=True)
class MovedCommand:
    """One configured command whose value the tree has moved on from.

    `held` is the value the caller is still acting on — the dictionary the run
    loaded before anything else happened — and `now` is the value the target's
    configuration file carries at the moment the comparison was made. Both are
    rendered rather than compared by a reader: what a caller owes its reader is
    the two values side by side, so a reader can tell an empty answer from a
    stale path without opening the file.
    """

    key: str
    held: str
    now: str

    def describe(self) -> str:
        """The two values, said once, so no caller spells them a second time.

        Each caller adds its own consequence after this: what a stale filed
        query means is not what a stale sync command means, and neither is a
        sentence this module is in a position to write.
        """
        return (
            f"{self.key} moved under this run: it holds {self.held}, and the "
            f"target's configuration now names {self.now}"
        )


def _rendered_value(value) -> str:
    """One configured value as a reader meets it in a report.

    An unset key is *said* rather than rendered as an empty string, because a
    report whose two halves are `''` and `'x'` reads as a value that lost its
    contents rather than as one that was never there.
    """
    if value is None or value == "" or value == [] or value == {}:
        return "nothing"
    if isinstance(value, dict):
        settings = ", ".join(f"{key}: {setting}" for key, setting in value.items())
        return f"a block of {settings}"
    return f"'{value}'"


def moved_command(config: dict, target_root: Path, key: str):
    """Whether the value a caller holds for `key` is the value the tree carries.

    A run reads its target's configuration once, before the run directory
    exists, and threads that one dictionary through to the end. That is
    deliberate and this does not change it: the pre-flight that refuses an
    undeclared key does so exactly once from the loaded dictionary, so a run
    cannot quietly exercise something other than what it was launched under,
    and re-reading the file to *act* on would give that up.

    What this adds is noticing rather than re-reading. It answers with a
    `MovedCommand` where the two values disagree and with `None` where they
    agree, and **nothing routes on the answer**: the loaded dictionary stays the
    one every decision, check and status is made from, and a caller reports a
    move and then does exactly what it would have done without it.

    A configuration file that is absent, unreadable or unparseable answers
    "nothing moved". This is a report about a run whose work is done -- the
    coordinator asks it with the end-of-run notes just ahead of the completion
    commit, the inspection and the sweep after it -- so it may not become the
    thing that fails: a caller with no answer is left saying nothing, which is
    what it said before this existed.
    """
    try:
        current = load_config(Path(target_root))
    except Exception:  # noqa: BLE001 - noticing may not become a failure
        return None
    held, now = config.get(key), current.get(key)
    if held == now:
        return None
    return MovedCommand(
        key=key, held=_rendered_value(held), now=_rendered_value(now)
    )


#: Where a target keeps its cross-run history when it says nothing about it,
#: spelled the way runs_dir's and logs_dir's own fallbacks are spelled at the
#: sites that read them.
DEFAULT_HISTORY_DIR = ".harness/history"


def history_dir(target_root: Path, config: dict) -> Path:
    """The directory holding the target's cross-run history logs.

    Resolved against the target root exactly as runs_dir and logs_dir are, and
    resolved *once per run* rather than at each site that appends a record: a
    keyword argument with a default can be omitted at one call site and
    silently drop a record, which is the one failure mode an append-only store
    cannot have.
    """
    return target_root / config.get("history_dir", DEFAULT_HISTORY_DIR)


#: Where a target keeps its story artifacts when it says nothing about it: the
#: one place the default is typed, beside the one reading below.
DEFAULT_STORIES_DIR = ".harness/stories"


def stories_dir(config: dict):
    """The stories directory `config` names, from the target root: the value
    as written, or `DEFAULT_STORIES_DIR` where it names none.

    The one reading of the setting. Every module that finds, lists, reads or
    tells a planner of a story artifact asks here, so no two of them can
    disagree about which directory a repository keeps its stories in. Nothing
    is refused here and nothing is resolved: each caller joins the answer to
    the root it reads from, or hands it to git, as it did before, and a caller
    for which a value that is not one directory is a problem says so itself.
    """
    return config.get("stories_dir", DEFAULT_STORIES_DIR)


#: The prefix a segment named for a moment carries, so that such a segment can
#: never be read as a story id: a story id names a story, and this names when.
MOMENT_SEGMENT_PREFIX = "at-"


def moment_segment_name(when: datetime | None = None) -> str:
    """The name a record with no story to name is written under.

    Derived from the moment it is written — down to the microsecond, so two
    writers with no story that happen to write in the same second do not
    share a file — and carrying a prefix no story id carries.
    """
    when = datetime.now() if when is None else when
    return MOMENT_SEGMENT_PREFIX + when.strftime("%Y-%m-%dT%H-%M-%S-%f")


def history_segment(history_directory: Path, story_id: str) -> Path:
    """Where a record goes: the one segment of the history a writer appends to.

    A record for a story goes to `<history_directory>/<story-id>/`, and a
    record with no story — a broad-mode inspection, which has none to name —
    goes to a segment named for the moment it is written. Every writer resolves
    its segment through this one function — the run through its event write
    path, l5-plan for the mandate it records, l5-inspect for a broad-mode
    inspection — so the three cannot disagree about where a story's records
    are.

    Two branches therefore never append to the same file: each run's records
    are in a segment named for the story, and the merge between two stories'
    branches has nothing to reconcile. The root-level files under the history
    directory hold every record written before the segments existed and are
    left exactly where they are; a log is read as the root-level file, if
    present, followed by every segment's file of that name.
    """
    return history_directory / (story_id or moment_segment_name())


#: The key naming a target's own list of the kinds a brief may be filed under.
BRIEF_CATEGORIES_FILE_KEY = "brief_categories_file"


def brief_categories_file(
    target_root: Path, config: dict, harness_root: Path | None = None
) -> Path:
    """The file a target's kinds of brief are read from.

    The configured path, resolved against the target root, where the target
    names one; otherwise the harness's own list at the harness root given,
    located where schema_validator locates it. This is the one reading of the
    key: every caller that tells an agent the kinds or holds a brief to them
    asks here, so two callers cannot disagree about which list a repository
    keeps. Whether the file can be loaded is the loader's question, asked by
    each caller where a failure is that caller's to report; a path is returned
    either way and nothing here falls back.
    """
    configured = config.get(BRIEF_CATEGORIES_FILE_KEY)
    if configured:
        return Path(target_root) / configured
    return schema_validator.vocabulary_file(
        schema_validator.BRIEF_CATEGORIES_VOCABULARY, harness_root
    )


def brief_categories_problems(
    target_root: Path, config: dict, harness_root: Path | None = None
) -> list[str]:
    """One problem naming the file a target names for its kinds of brief where
    that file cannot be loaded, in the shape every pre-flight refusal
    enumerates; empty where it loads, and where the target names none.

    The refusal every entry point makes before it starts any work, so l5-run,
    l5-plan, l5-inspect and l5-assist refuse a broken list in the same words,
    and none of them goes on with the harness's list in its place. A target
    naming no file reads the harness's own list exactly as it did before a
    target could name one, so nothing is asked of it here.
    """
    path = brief_categories_file(target_root, config, harness_root)
    if path == schema_validator.vocabulary_file(
        schema_validator.BRIEF_CATEGORIES_VOCABULARY, harness_root
    ):
        return []
    try:
        schema_validator.load_vocabulary_file(path)
    except ValueError as error:
        # The loader's refusal names the file, so it is not named twice.
        return [f"the list of brief kinds cannot be loaded: {error}"]
    return []


#: The key naming the permission mode the two sessions the harness opens at the
#: developer's terminal start in: the planning interview l5-plan runs and the
#: session l5-assist starts. It governs those two and nothing else -- not the
#: short classifying turn l5-plan runs first, which keeps a mode of its own, and
#: not the stage and Inspector invocations, which run under permission_mode.
INTERACTIVE_PERMISSION_MODE_KEY = "interactive_permission_mode"

#: The mode both terminal sessions start in where a target names none, or names
#: an empty value: the mode both scripts passed as a literal before the key
#: existed, so a target that writes nothing here starts both sessions exactly as
#: it did before. Spelled once, here, rather than once in each script.
DEFAULT_INTERACTIVE_PERMISSION_MODE = "acceptEdits"


@dataclass(frozen=True)
class InteractivePermissionMode:
    """The permission mode a terminal session is started in, and its source.

    `mode` is what the session's command line carries. `named` is whether the
    target's configuration chose it, which is what decides whether a script
    says so before the session starts: a target naming nothing gets the default
    and no new output. `problems` is why the configured value cannot be put on
    a command line at all, in the shape every pre-flight refusal enumerates;
    where it is not empty, `mode` is the default and a caller refuses rather
    than starting anything.
    """

    mode: str
    named: bool
    problems: tuple[str, ...] = ()

    def announcement(self, session: str) -> str:
        """The one sentence both scripts print, just before the session starts,
        when the target named a mode.

        It names the mode that was asked for and the key that asked, because
        what Claude Code does with the request is not something this harness
        can see. Claude Code's permission-modes documentation,
        https://code.claude.com/docs/en/permission-modes, says a mode the
        session cannot use, such as auto where the account, model or
        organisation lacks it, starts the session in Manual, and does not say
        whether a notice is shown; Claude Code 2.1.311, tried during planning,
        refused a value it did not recognise while parsing its arguments. In
        either case this line is what tells the developer which mode was asked
        for and which setting asked.
        """
        return (
            f"the {session} asks Claude Code for permission mode {self.mode}, "
            f"which {INTERACTIVE_PERMISSION_MODE_KEY} in the target's "
            f"configuration names."
        )


def interactive_permission_mode(config: dict) -> InteractivePermissionMode:
    """The one reading of interactive_permission_mode.

    A value is passed to Claude Code as written: the harness keeps no list of
    permission modes, so a name it does not recognise is Claude Code's to
    refuse. What is refused here is only a value the loader read as a list with
    entries, because a list cannot be one argument on a command line; it is
    named with the key and the value. Absent, empty, and an empty list all mean
    the target named nothing, and the session gets the default.
    """
    configured = config.get(INTERACTIVE_PERMISSION_MODE_KEY)
    if isinstance(configured, list):
        if not configured:
            return InteractivePermissionMode(
                DEFAULT_INTERACTIVE_PERMISSION_MODE, named=False
            )
        return InteractivePermissionMode(
            DEFAULT_INTERACTIVE_PERMISSION_MODE,
            named=False,
            problems=(
                f"{INTERACTIVE_PERMISSION_MODE_KEY} is written as a list "
                f"({configured!r}); it names one permission mode, written "
                f"as a single value",
            ),
        )
    if configured is None or configured == "":
        return InteractivePermissionMode(
            DEFAULT_INTERACTIVE_PERMISSION_MODE, named=False
        )
    return InteractivePermissionMode(str(configured), named=True)


#: The directory, beside orchestration/ in the harness, holding the skills the
#: harness ships to the two sessions it opens at the developer's terminal: the
#: planning interview l5-plan runs and the session l5-assist starts. Each loads
#: it for the session with --plugin-dir, so nothing is installed into the target
#: and a session started in any target has them. Named once, here, rather than
#: once in each launcher.
PLUGIN_DIR_NAME = "plugin"


def plugin_dir(harness_root: Path) -> Path:
    """The plugin directory of the harness at `harness_root`.

    Derived from the root a launcher resolves from its own location rather than
    from this module's, so a harness copied whole answers with its own copy.
    Both terminal sessions are started with what this returns.
    """
    return Path(harness_root) / PLUGIN_DIR_NAME


#: The variable each of those two sessions is started with holding the root of
#: the harness that started it, so a skill can name an entry point without a
#: path relative to wherever the developer happened to be standing. The skills
#: under the plugin directory read it, and fall back to a path relative to
#: themselves where it is unset. It is put into those sessions' environments and
#: no other: the short classifying turn l5-plan runs first is given no skill.
HARNESS_ROOT_VARIABLE = "L5_HARNESS_ROOT"

#: The variable those same two sessions are started with holding the
#: interpreter running the harness, beside the root, so a skill starts an
#: entry point through it on every system rather than by the entry point's
#: shebang, which Windows does not read.
INTERPRETER_VARIABLE = "L5_INTERPRETER"


#: Where a target keeps the raw output of the agents a run invokes when it says
#: nothing about it, spelled the way runs_dir's and history_dir's own fallbacks
#: are spelled at the sites that read them.
DEFAULT_LOGS_DIR = ".harness/logs"


def relative_text(path, root) -> str:
    """`path` relative to `root`, written with forward slashes on every system.

    The one way the harness writes a repository- or run-relative path into
    text — a record, an event, a message, a prompt or a git argument — so a
    path reads the same on Windows as on macOS and Linux. A path not beneath
    `root` is written whole, as the system names it, since there is nothing
    it is relative to.
    """
    try:
        return Path(path).relative_to(Path(root)).as_posix()
    except ValueError:
        return str(path)


def run_log_path(target_root: Path, config: dict, story_id: str) -> Path:
    """The run's own log file: where the raw stream of a run's work is kept.

    Resolved against the target root from the configured logs directory and the
    story id, in the shape `history_dir` beside it has. It lives here rather
    than being spelled at each site because there are now two of them — the run
    that creates the directory and appends the agent stream to it, and the
    inspection that appends its detail to the same file, whichever of the two
    a run makes — the one before the judging stage or the one after a
    completed story — and two
    spellings of one path are two answers about which file that is, one of
    which would append somewhere nobody reads.
    """
    return (
        target_root / config.get("logs_dir", DEFAULT_LOGS_DIR) / f"{story_id}.log"
    )


def declared_config_keys(harness_root: Path | None = None) -> tuple[str, ...]:
    """The keys the harness reads, declared in schemas/harness-config.schema.json.

    The schema ships with the harness code, so it is resolved relative to
    this module's package exactly as the artifact schemas are, and read
    through schema_validator.load_schema so schemas/ keeps one reader.

    Two things read it. The coverage asserts set equality against the keys
    the harness actually reads, and `undeclared_config_problems` checks a
    loaded config against it at pre-flight, so a key the schema does not
    declare refuses the run rather than being silently ignored.

    A missing, unparseable or wrong-shaped schema raises ValueError naming
    the path, rather than degrading to an empty or partial tuple, which
    would silently make that coverage vacuous instead of red.
    """
    path = schema_validator.schemas_dir(harness_root) / f"{CONFIG_SCHEMA_NAME}.schema.json"
    try:
        schema = schema_validator.load_schema(CONFIG_SCHEMA_NAME, harness_root)
    except OSError as error:
        raise ValueError(f"{path} could not be read: {error}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not parseable as JSON: {error}") from error
    if not isinstance(schema, dict):
        raise ValueError(f"{path}: expected an object, found {type(schema).__name__}")
    properties = schema.get("properties")
    if not isinstance(properties, dict) or not properties:
        raise ValueError(f"{path}: 'properties' must be a non-empty object of key declarations")
    for key in properties:
        if not isinstance(key, str) or not key:
            raise ValueError(f"{path}: every declared property must be a key name")
    return tuple(properties)


#: The kind the configuration schema declares a list setting as.
LIST_KIND = "array"


def declared_kinds(harness_root: Path | None = None) -> dict[str, str]:
    """The kind schemas/harness-config.schema.json declares each key as, by key:
    its JSON Schema type, or "" where it declares none.

    Read through `schema_validator.load_schema`, as `declared_config_keys`
    reads the keys, and raising ValueError where that does.
    """
    declared_config_keys(harness_root)
    properties = schema_validator.load_schema(CONFIG_SCHEMA_NAME, harness_root)["properties"]
    return {key: (value.get("type") if isinstance(value, dict)
                  and isinstance(value.get("type"), str) else "")
            for key, value in properties.items()}


def list_setting_problems(config: dict, harness_root: Path | None = None) -> list[str]:
    """One problem per setting the schema declares as a list that `config`
    holds as one text, in the order the configuration carries them.

    A list setting written as one value on its key's line — `source_dirs:
    src/`, or `source_dirs: []` meant as an empty list — is read as text, and
    a reader taking it as a list would read it letter by letter, so it is
    refused before any work. A setting written with nothing after it reads as
    an empty list, which is a list, and is not this problem; each problem says
    so, beside how to write each entry, so whoever meant an empty list is told
    how to write one.
    """
    kinds = declared_kinds(harness_root)
    return [
        f"{key}: {value!r} is written as one value on its line, and the harness "
        f"reads {key} as a list; write each entry on its own - line beneath it, "
        f"or, for an empty list, write {key}: with nothing after it"
        for key, value in config.items()
        if kinds.get(key) == LIST_KIND and isinstance(value, str)
    ]


def list_setting_refusal_header(target_root: Path) -> str:
    """The line an entry point refusing a list setting written as one value
    opens with."""
    return (f"{Path(target_root) / CONFIG_PATH} writes a list "
            "setting as one value:")


#: What an entry point refusing a list setting written as one value says after
#: the problems.
LIST_SETTING_GUIDANCE = (
    "Write each entry on its own - line beneath its key, and an empty list as "
    "its key with nothing after it; nothing was done.")


def list_setting_refusal_text(target_root: Path, problems: list[str]) -> str:
    """The whole refusal, for an entry point that prints it and exits."""
    return "\n".join([list_setting_refusal_header(target_root),
                      *(f"  - {problem}" for problem in problems),
                      LIST_SETTING_GUIDANCE])


#: A workflow declaration references configuration as `{{key}}`, and only as
#: a whole list entry. A general mechanism -- any declaration reaching any
#: config key -- was considered and rejected: one key needs this, and a
#: narrow token leaves every existing reader of a loaded workflow untouched.
_WORKFLOW_TOKEN = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")


def workflow_token_values(config: dict) -> dict[str, str | None]:
    """The configuration a workflow declaration may reference, by token name.

    Written as a literal read per key rather than a lookup by whatever name
    the definition happens to carry, so the keys this resolution reads are
    visible to a reader -- and to the scan that holds the declared set equal
    to the set the harness reads -- exactly like every other configured key.
    That the mapping has two entries, each named as a literal read, is the
    narrowness: a declared key outside this set -- `branch_prefix` among them
    -- stays unreferable, so the set is narrow rather than general. `tests_dir`
    resolves to a single string; `architecture_docs` resolves to a list, whose
    entries `_resolve_tokens` splices into the declaration in place of the
    token entry.
    """
    return {
        "tests_dir": config.get("tests_dir"),
        "architecture_docs": config.get("architecture_docs"),
    }


def configured_workflow(config: dict) -> str:
    """The workflow a target configuration names, and the fallback where none.

    **The one place the fallback is spelled.** What a target configures when it
    configures nothing is one fact, and it now has more than one reader: a run
    resolves it as the last of the three places a workflow can be named, and an
    inspection supplies it into a finding that named none. Two spellings of one
    fallback are two spellings that can disagree, and the disagreement would be
    invisible — a run and a brief filed by the inspection of that same run would
    simply name different workflows, each correct by its own reading.

    The value is the target's own declared name where it declares one, and is
    read with no judgement about it: whether a definition of that name exists is
    `load_workflow`'s question and `workflow_names`' vocabulary, and a name this
    returns that no definition answers is refused there rather than here.
    """
    return config.get("workflow", "story-workflow")


def workflow_names(harness_root: Path) -> tuple[str, ...]:
    """The names of the workflow definitions a harness root holds, sorted.

    A name here is a name `load_workflow` takes: the stem of a definition
    under workflows/, so the two cannot disagree about what a workflow is
    called. It exists so a refusal can list what is available beside what was
    asked for, and both l5-plan and the coordinator report an unknown name
    from this one place.

    A root with no workflows directory holds no definitions rather than
    raising, so the refusal it produces says exactly that.
    """
    directory = harness_root / "workflows"
    if not directory.is_dir():
        return ()
    return tuple(sorted(path.stem for path in directory.glob("*.json")))


class UnknownWorkflow(ValueError):
    """A workflow was asked for by a name no definition under workflows/ has.

    Carries `problems` in the shape every pre-flight refusal enumerates, like
    UnresolvedWorkflowToken beside it, so a caller turns it into a refusal
    rather than composing its own wording. The problem names the workflow
    asked for and the definitions the harness holds, so it is actionable
    without listing the directory.
    """

    def __init__(self, workflow: str, names: tuple[str, ...]):
        self.workflow = workflow
        self.names = names
        listed = ", ".join(names) if names else "no workflow definitions"
        self.problems = [
            f"'{workflow}' is not a workflow the harness defines; it defines: {listed}"
        ]
        super().__init__(self.problems[0])


class UnresolvedWorkflowToken(ValueError):
    """A loaded workflow carries a reference the configuration cannot answer.

    Carries `problems` in the shape every pre-flight refusal enumerates, so
    the coordinator turns it into a refusal rather than composing its own
    wording for it.
    """

    def __init__(self, workflow: str, tokens: list[str]):
        self.workflow = workflow
        self.tokens = tokens
        referable = ", ".join(f"{{{{{name}}}}}" for name in workflow_token_values({}))
        self.problems = [
            f"'{{{{{token}}}}}' is not a configuration reference the harness "
            f"resolves; a workflow declaration may reference {referable}, and "
            f"only as a whole list entry"
            for token in tokens
        ]
        super().__init__("; ".join(self.problems))


def _resolve_tokens(value, values: dict[str, str | None], unresolved: list[str]):
    """Substitute every `{{key}}` list entry, dropping the ones with no value.

    A token whose configured value is a list splices that list's entries into
    the declaration in place of the token entry; a token whose value is a
    single string replaces the entry with that string. An unset or empty value
    resolves the entry *out of the list* rather than to an empty string: a
    restriction whose prefix is "" is a prefix every path is under, which is the
    opposite of the "this target declares none" the absence means, and an empty
    list splices in nothing for the same reason. Every other token-shaped string
    -- one naming a key outside the narrow set, or a resolvable one somewhere a
    list entry cannot be dropped from -- is collected as unresolved for the
    caller to refuse on.
    """
    if isinstance(value, dict):
        return {key: _resolve_tokens(item, values, unresolved)
                for key, item in value.items()}
    if isinstance(value, list):
        resolved = []
        for item in value:
            match = _WORKFLOW_TOKEN.fullmatch(item) if isinstance(item, str) else None
            if match is None:
                resolved.append(_resolve_tokens(item, values, unresolved))
                continue
            name = match.group(1)
            if name not in values:
                unresolved.append(name)
                continue
            configured = values[name]
            if isinstance(configured, list):
                resolved.extend(configured)
            elif configured:
                resolved.append(configured)
        return resolved
    if isinstance(value, str):
        unresolved.extend(_WORKFLOW_TOKEN.findall(value))
    return value


def load_workflow(harness_root: Path, name: str, config: dict) -> dict:
    """The workflow definition, with its configuration references resolved.

    Resolution happens once, when the definition loads, so `stage_restrictions`
    and every reader of a loaded workflow reads exactly what it read when the
    declaration was a literal directory. `config` is required rather than
    defaulted: a caller that omitted it would silently load a definition with
    the configured entries missing, which is a quieter wrong answer than a
    TypeError.

    A name with no definition raises UnknownWorkflow naming what the harness
    does hold. The signature is unchanged by that: the refusal is raised where
    the definition cannot be read, so every existing caller keeps working and
    the two callers that let a work item choose a name report an unknown one
    identically.
    """
    path = harness_root / "workflows" / f"{name}.json"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise UnknownWorkflow(name, workflow_names(harness_root)) from error
    definition = json.loads(text)
    unresolved: list[str] = []
    resolved = _resolve_tokens(definition, workflow_token_values(config), unresolved)
    if unresolved:
        raise UnresolvedWorkflowToken(name, unresolved)
    return resolved


def load_rules(harness_root: Path) -> dict:
    path = harness_root / "rules" / "execution-rules.json"
    return json.loads(path.read_text(encoding="utf-8"))
