"""The tracker seam: for each job, whether an adapter, a command or nothing does it.

The harness asks a tracker to file a brief (`sync`), answer what is already
filed or fetch one brief (`query`), say one thing about one item (`item`),
record a passing suite run (`pass`), look a recorded pass up (`lookup`), say
what the tracker still needs set up (`setup`), close the brief a merged story
was planned from (`close`) and say, without writing, which of a story's
moments one item's column stands for and which stories' copies of their plans
the item carries (`status`). `lookup`, `setup`, `close`
and `status` are carried only by an adapter; the others are carried one of
three ways, and this module is the one place that decides which:

- **by the adapter the `tracker` block names**, run in this process —
  GitHub's and GitLab's are built in, see `github_tracker` and
  `gitlab_tracker`, and what their jobs share is `tracker_jobs`;
- **by the job's configured command** — `sync_command`, `filed_query_command`,
  `item_update_command` or `suite_pass_command` — for a tracker no adapter
  covers, exactly as before the block existed;
- **not at all**, where neither is configured.

A configuration naming an adapter together with any of the four command keys
is refused, naming each such key it carries: the jobs must agree about the
markers an item carries, and an adapter filing while a command answers dedupe
would quietly break dedupe. The block's own problems — no adapter or an
unknown one, a setting the adapter does not declare, a value of the wrong
kind — are refused in the words `adapters` gives. Entry points that may refuse
ask `problems` before any work; the paths that never refuse ask `carrier`,
take a problem as their reason and do nothing.

An adapter's job is also handed what is declared of the values a brief's
parts may hold (`Declared`): the target's own list of kinds, whose file the
configuration names, and the values the harness declares for the other parts.
A command is handed only the question, and asks for nothing more.

Whichever way a job is carried out, it answers as a command answers: an exit
status, what it printed on stdout and stderr, and whether it was stopped at
its bound. Each caller keeps its own reading of that answer, so what each job
promises the harness is the same whether a command or an adapter kept it.
`run_command` is the one place a configured command is split, launched,
bounded and read back; `command_transport`, `filed_query` and `item_update`
all go through it.

What a job said on stderr when it failed is kept by its end, through `tail`
and the one bound it cuts to, `ERROR_TAIL_LENGTH`: every tracker module that
carries a job's words into a reason shortens them here rather than with a
copy of its own. Where only the end of stderr was read — its last
`ERROR_READ_BYTES` bytes — `said_in_read` is the one reading of it back: a
character the read split at its start is dropped, and a read that came back
full opens with `CUT_MARK`, since words may have come before it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import adapters
import command_words
import harness_config
import process_tree

#: The configuration key the tracker block is read under.
TRACKER_KEY = "tracker"

#: The jobs a tracker is asked.
SYNC = "sync"
QUERY = "query"
ITEM = "item"
PASS = "pass"
LOOKUP = "lookup"
#: What the tracker still needs set up, asked by l5-init. Its question says
#: whether to check the live tracker; its answer's shape is
#: `tracker_jobs.setup_answer`'s.
SETUP = "setup"
#: How long one setup job may take before it is stopped, in seconds. It reads
#: a board and its automations at most, so a minute is generous; l5-init says
#: in one line where it passes.
SETUP_TIMEOUT_SECONDS = 60.0
#: Close the brief a merged story was planned from, asked by `l5-tracker
#: close` once per story a push to the default branch brought. Its question
#: carries one brief key, and it runs under item_update_timeout_seconds.
CLOSE = "close"
#: Which of a story's moments one item's column stands for, the column,
#: whether the item is closed, whether a board is configured and which
#: stories' copies of their plans the item carries, asked by `l5-reconcile`
#: once per story it compares. It reads and never writes; its question
#: carries one item key,
#: its answer's shape is `tracker_jobs.status_answer`'s, and it runs under
#: item_update_timeout_seconds.
STATUS = "status"
JOBS = (SYNC, QUERY, ITEM, PASS, LOOKUP, SETUP, CLOSE, STATUS)

#: How much of what a tracker job said is kept as the reason it failed, in
#: characters: a tail rather than the whole, because the reason goes into a
#: durable file and onto a terminal, and the tail rather than the head,
#: because a command's last words are the ones that say why it stopped. The
#: one statement of the bound; a module naming it holds it by reference.
ERROR_TAIL_LENGTH = 2048

#: The most bytes UTF-8 spends on one character.
UTF8_WIDEST_CHARACTER_BYTES = 4

#: How many bytes of a tracker job's stderr are read back, from its end, for
#: a reason cut to `ERROR_TAIL_LENGTH` characters: enough for every one of
#: those characters to be one of UTF-8's widest, so a tail written wholly in
#: them is still read whole.
ERROR_READ_BYTES = ERROR_TAIL_LENGTH * UTF8_WIDEST_CHARACTER_BYTES

#: The most characters of an item's text the dedupe answer carries: its
#: opening, and the rest of the text is never read there. Both adapters cut
#: an item's summary to it as they compose the item, and the harness cuts a
#: configured command's to it as it reads the answer, so it is declared here,
#: where both sides can reach it. Measured on 2026-12-10, it held the first
#: two paragraphs of three quarters of this repository's open and rejected
#: briefs. A fetch of one brief answers its body whole and is not held to it.
ITEM_SUMMARY_LENGTH = 1500

#: What opens a text `tail` cut, so a reader sees that words came before it.
CUT_MARK = "…"

#: The bits a byte that continues a UTF-8 character carries in its top two:
#: such a byte opens no character, so a read that begins on one began inside
#: a character.
_CONTINUATION_MASK, _CONTINUATION_BITS = 0xC0, 0x80


def tail(text: str, limit: int = ERROR_TAIL_LENGTH, *, cut: bool = False) -> str:
    """The end of `text`, stripped, cut to its last `limit` characters.

    The one shortening every tracker module carries a job's words through:
    where anything was cut, the text opens with `CUT_MARK`, so the bound is
    visible. `cut` says words were already cut before `text` was handed
    over, so it opens with the mark however short it is. A limit of zero
    keeps nothing of the words but the mark.
    """
    text = (text or "").strip()
    if len(text) <= limit and not cut:
        return text
    return CUT_MARK + text[max(0, len(text) - max(0, limit)):]


def said_in_read(stderr: bytes, limit: int = ERROR_READ_BYTES) -> str:
    """What a job said on stderr, from a read of its last `limit` bytes,
    cut to its end by `tail`.

    The one reading back of a limited read, for every caller that holds a
    job's stderr to `limit`. Where the read came back full — `limit` bytes,
    so words may have come before them — the bytes a character the read
    split leaves at its start are dropped rather than decoded into a
    replacement character, and the text opens with `CUT_MARK` whether or not
    `tail` cut anything more. A read that came back short is the whole of
    what was said, and is cut only where `tail` cuts it.
    """
    full = len(stderr) >= limit
    if full:
        start = 0
        while (start < min(len(stderr), UTF8_WIDEST_CHARACTER_BYTES - 1)
               and stderr[start] & _CONTINUATION_MASK == _CONTINUATION_BITS):
            start += 1
        stderr = stderr[start:]
    return tail(stderr.decode("utf-8", "replace"), cut=full)


def shipped() -> dict:
    """The tracker adapters the harness ships, by name.

    Imported inside the body so a module asking only whether a job is
    configured pulls in no adapter.
    """
    import github_tracker
    import gitlab_tracker

    return {github_tracker.NAME: lambda: github_tracker.ADAPTER,
            gitlab_tracker.NAME: lambda: gitlab_tracker.ADAPTER}


@dataclass(frozen=True)
class Outcome:
    """What a job answered, in the terms a command answers in.

    `returncode` is None where the job was stopped at its bound
    (`timed_out`) or never started (`launch_problem` says why, in the words
    a caller reports).
    """

    returncode: int | None
    stdout: bytes = b""
    stderr: bytes = b""
    timed_out: bool = False
    launch_problem: str = ""


def run_command(command: str, question: bytes, timeout: float, *,
                cwd: str | None = None, env: dict | None = None,
                stdout_limit: int | None = None,
                stderr_limit: int | None = None) -> Outcome:
    """Run one configured command on one question, under one bound.

    The split of the command line, the launch, the bound and the read-back of
    what it said, written once for every configured tracker command. It
    raises on nothing: a command that cannot be split or started comes back
    with `launch_problem` saying so.
    """
    try:
        argv = command_words.split(command)
    except ValueError as error:
        return Outcome(None, launch_problem=(
            f"the command could not be launched: {command!r} cannot be read "
            f"as an argument list: {error}"))
    if not argv:
        return Outcome(None, launch_problem=(
            f"the command could not be launched: {command!r} is an empty "
            "argument list"))
    try:
        run = process_tree.run_bounded(  # noqa: S603 - the command is the target's
            argv, timeout, input=question, stdout_limit=stdout_limit,
            stderr_limit=stderr_limit, cwd=cwd, env=env)
    except OSError as error:
        return Outcome(None, launch_problem=(
            f"the command could not be launched: {command}: {error}"))
    return Outcome(run.returncode, run.stdout, run.stderr, run.timed_out)


@dataclass(frozen=True)
class Command:
    """A job carried out by a configured command."""

    command: str

    def describe(self) -> str:
        return self.command

    def run(self, question: bytes, timeout: float, *, cwd=None, env=None,
            stdout_limit=None, stderr_limit=None) -> Outcome:
        return run_command(self.command, question, timeout, cwd=cwd, env=env,
                           stdout_limit=stdout_limit, stderr_limit=stderr_limit)


#: The schema a brief is held to, which declares each part it may carry.
BRIEF_SCHEMA = "story-brief"

#: The parts of a brief whose values are not written out in that schema: its
#: kind, filled in from a list of kinds, and its workflow, named as one of
#: the definitions the harness holds.
KIND_PART = "category"
WORKFLOW_PART = "workflow"


@dataclass(frozen=True)
class Declared:
    """What is declared of the values the parts of a brief may hold.

    `config` is the configuration naming the target's list of kinds and
    `target_root` the folder its path is read from; with neither, the list is
    the harness's own. Each answer is read afresh from where it is declared,
    when a job asks for it, so a job that asks for none reads nothing. The
    modules that read them are imported inside each body, so no import cycle
    forms around this one.
    """

    config: dict = field(default_factory=dict)
    target_root: str | None = None

    def _kinds_file(self) -> Path:
        return harness_config.brief_categories_file(
            Path(self.target_root or "."), self.config)

    def kinds(self):
        """The target's list of kinds as `story_brief.kind_list` reads it, or
        None where it cannot be read."""
        import story_brief

        return story_brief.kind_list(kinds_file=self._kinds_file())

    def values(self, part: str) -> tuple[tuple, str]:
        """Every value a brief's `part` may hold, in declared order, and "".

        Where what declares them cannot be read, none and why; and for a part
        the harness holds no list for, such as the area, none and "".

        A kind is one the target's list declares, never a name one of them
        replaced, since a new brief names a current kind. The other parts are
        read without that list, so one that cannot be read hides none of them.
        """
        import schema_validator

        if part == WORKFLOW_PART:
            return harness_config.workflow_names(schema_validator.HARNESS_ROOT), ""
        shape, unreadable = schema_validator.load_schema_or_reason(
            BRIEF_SCHEMA, None, self._kinds_file() if part == KIND_PART else None)
        if shape is None:
            return (), unreadable
        return tuple(shape["properties"].get(part, {}).get("enum") or ()), ""


@dataclass(frozen=True)
class AdapterJob:
    """A job carried out in this process by a shipped adapter.

    `config` is the configuration the adapter was chosen from, which names the
    target's list of kinds; the adapter's runner is handed what it declares,
    read against the folder the job runs in (`Declared`).
    """

    chosen: adapters.Chosen
    job: str
    config: dict = field(default_factory=dict)

    def describe(self) -> str:
        return f"the {self.chosen.adapter.name} adapter's {self.job} job"

    def run(self, question: bytes, timeout: float, *, cwd=None, env=None,
            stdout_limit=None, stderr_limit=None) -> Outcome:
        runner = self.chosen.adapter.runner
        try:
            return runner(self.job, question, self.chosen.settings,
                          timeout=timeout, cwd=cwd, env=env,
                          stdout_limit=stdout_limit, stderr_limit=stderr_limit,
                          declared=Declared(self.config, cwd))
        except Exception as error:  # noqa: BLE001 - a job answers; it never raises
            return Outcome(1, stderr=(
                f"{self.describe()} failed: {type(error).__name__}: {error}"
            ).encode("utf-8"))


def configured_commands(config: dict) -> dict:
    """Each job's configured command, for the jobs that carry one."""
    return {
        SYNC: config.get("sync_command"),
        QUERY: config.get("filed_query_command"),
        ITEM: config.get("item_update_command"),
        PASS: config.get("suite_pass_command"),
    }


#: Each job's command key, for naming a key in a refusal.
COMMAND_KEYS = {
    SYNC: "sync_command",
    QUERY: "filed_query_command",
    ITEM: "item_update_command",
    PASS: "suite_pass_command",
}


@dataclass(frozen=True)
class Choice:
    """How this configuration says each job is carried out, or why it cannot be."""

    chosen: adapters.Chosen | None
    commands: dict
    problems: tuple[str, ...]


def choose(config: dict) -> Choice:
    """Read the tracker block and the command keys into one choice."""
    block = config.get("tracker")
    commands = {job: command for job, command in configured_commands(config).items()
                if command}
    if block is None:
        return Choice(None, commands, ())
    chosen, problems = adapters.read_block(block, shipped())
    problems = [f"{TRACKER_KEY}: {problem}" for problem in problems]
    if isinstance(block, dict) and block.get(adapters.ADAPTER_KEY) and commands:
        named = ", ".join(COMMAND_KEYS[job] for job in COMMAND_KEYS if job in commands)
        problems.insert(0, (
            f"{TRACKER_KEY}: names an adapter together with {named}; a "
            "configuration reaches its tracker through an adapter or through "
            "command keys, never both, because every job must agree about the "
            "markers an item carries and a mix would quietly break dedupe. "
            f"Remove {named} to use the adapter, or remove the {TRACKER_KEY} "
            "block to keep the commands"))
    if problems:
        return Choice(None, commands, tuple(problems))
    return Choice(chosen, commands, ())


def problems(config: dict) -> list[str]:
    """Every tracker problem this configuration carries, for an entry point to refuse."""
    return list(choose(config).problems)


def carrier(config: dict, job: str):
    """What carries `job` out, or None; and the problem that stops it, or "".

    Returns `(carrier, problem)`. A carrier has `run(...)` and `describe()`.
    Where the configuration has a tracker problem, there is no carrier and
    the problem is the reason; where nothing is configured for the job, there
    is no carrier and no problem.
    """
    choice = choose(config)
    if choice.problems:
        return None, "; ".join(choice.problems)
    if choice.chosen is not None:
        return AdapterJob(choice.chosen, job, config), ""
    command = choice.commands.get(job)
    if command:
        return Command(command), ""
    return None, ""


def configured(config: dict, job: str) -> bool:
    """Whether `job` would be carried out at all under this configuration."""
    found, problem = carrier(config, job)
    return found is not None and not problem


def adapter_named(config: dict) -> str:
    """The name of the adapter the tracker block names, or "" where none is usable."""
    choice = choose(config)
    if choice.chosen is None:
        return ""
    return choice.chosen.adapter.name


#: What an entry point refusing a tracker problem says after the problems.
REFUSAL_GUIDANCE = (
    "Correct the tracker block or the command keys in that file; nothing was "
    "done."
)


def refusal_header(target_root) -> str:
    """The line an entry point refusing a tracker problem opens with."""
    return (f"{Path(target_root) / harness_config.CONFIG_PATH} reaches its "
            "tracker in a way the harness cannot use:")


def refusal_text(target_root, found: list[str]) -> str:
    """The whole refusal, for an entry point that prints it and exits."""
    return "\n".join([refusal_header(target_root),
                      *(f"  - {problem}" for problem in found),
                      REFUSAL_GUIDANCE])


def moved(config: dict, target_root, job: str) -> list:
    """What moved under this run among the settings that decide who does `job`.

    The `tracker` block and, for a job that has one, its command key, each
    compared by `harness_config.moved_command` between `config` — what the
    caller holds and acted on — and what the target's configuration file
    carries now. Nothing routes on the answer; a caller reports it.
    """
    import harness_config

    keys = [TRACKER_KEY] + ([COMMAND_KEYS[job]] if job in COMMAND_KEYS else [])
    found = (harness_config.moved_command(config, target_root, key) for key in keys)
    return [one for one in found if one is not None]


def environment(extra: dict | None = None) -> dict:
    """This process's environment with `extra` added, for a job's child."""
    child = dict(os.environ)
    child.update(extra or {})
    return child


def cwd_of(target_root: Path | None) -> str | None:
    """A working directory for a job, as a carrier takes it."""
    return str(target_root) if target_root is not None else None
