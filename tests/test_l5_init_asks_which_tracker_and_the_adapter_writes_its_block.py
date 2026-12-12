"""l5-init asks which tracker a repository uses, and the adapter chosen writes its own block.

Setting a repository up used to write a starter configuration carrying every
built-in tracker's settings commented out, a second copy of what each
adapter's code declares, and never asked which tracker the repository used.
Now l5-init asks, at a terminal and before it writes anything: each adapter
the harness ships, the repository's own commands, or none for now; and
`--tracker` answers without a terminal. An adapter chosen writes its own
block, composed from its declaration, beneath the starter configuration's
marker line, or with the marker at the end of a configuration that has none.
The other two answers write nothing. Where a tracker is already written,
nothing is asked, and l5-init never switches a repository from one tracker to
another.

The subjects:

  * **the answers**, compared with what the harness ships, and an adapter
    added to or removed from what it ships changing them with no change to
    l5-init;
  * **the block**, found in what l5-init wrote as exactly what differs from
    the configuration before it, and read back through the harness's reader
    and the tracker seam as that adapter at its declared defaults, each
    setting with its description above it and the adapter's summary above
    the block;
  * **the other answers and no answer**: the repository's own commands,
    none, no terminal, the end of input, an interrupt, an answer that is none
    of them, and a configuration that already writes a tracker;
  * **the starter configuration**, which writes no setting any shipped adapter
    declares, and still offers the tracker block's shape and the marker.

l5-init is run as a developer runs it, through `conftest.initialise`, with no
terminal unless a case gives it one, and in this process where a case watches
the question being asked. Every run has the suite's fake `gh` and fake `glab`
in its environment, so none can reach a real tracker.

Every absence asserted has its control beside it: nothing written for a
tracker beside the same run with an adapter chosen, which writes its block;
nothing asked beside a terminal that is one, read where no tracker is
written; a refused run beside the run that then installs what it left
missing; and the scan of the starter configuration beside the same scan over
a copy with a setting planted in it.
"""
from __future__ import annotations

import contextlib
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import adapters
import conftest
import harness_config
import operating_system
import plan_approval
import plan_run_offer
import target_init
import tracker
import tracker_jobs
from test_a_config_key_can_be_written_per_system import line_for as written_for
from test_a_config_key_can_be_written_per_system import other as other_system
from test_l5_init_says_what_is_left_and_installs_what_is_missing import listing

HARNESS = conftest.HARNESS_ROOT

#: The adapters the harness ships, by name, in the order the seam gives them,
#: and every answer the question offers, in the order it offers them.
SHIPPED = list(tracker.shipped())
ANSWERS = [*SHIPPED, target_init.OWN_COMMANDS, target_init.NO_TRACKER]

#: An answer that is none of them.
NO_SUCH_ANSWER = "zzz-no-such-tracker"

#: A command this module configures to set a tracker up by a command key.
OUR_COMMAND = "zzz-our-sync"
SYNC_KEY = tracker.COMMAND_KEYS[tracker.SYNC]


def number_of(answer: str, answers=None) -> str:
    """The line that answers the question with `answer`: its number in the
    menu, then the end of the line."""
    return f"{(answers or ANSWERS).index(answer) + 1}\n"


#: A line of the question's menu: its number, then the answer it stands for.
MENU_LINE = re.compile(r"^\s*(?P<number>\d+)\.\s+(?P<answer>\S+?):")


def offered(output: str) -> list[str]:
    """The answers the question printed in `output` offered, in order; none
    where it was not asked. Numbered from one, each once."""
    found = [one for one in map(MENU_LINE.match, output.splitlines()) if one]
    assert [int(one["number"]) for one in found] == list(range(1, len(found) + 1)), \
        output
    return [one["answer"] for one in found]


# ==========================================================================
# A repository, and the fakes every run is given
# ==========================================================================


def config_file(target: Path) -> Path:
    return target / target_init.CONFIG_PATH


def config_text(target: Path) -> str:
    """The configuration's text exactly as written, line endings included."""
    return config_file(target).read_bytes().decode("utf-8")


def starter_text() -> str:
    """The configuration l5-init writes into a new repository given no test
    command and no tracker: the starter configuration with the default test
    command in its slot, written as the harness's one writer of a configured
    value writes it, and every figure filled in as a first setup fills it
    (`target_init.written_config`)."""
    return target_init.written_config(
        target_init.read_starter(HARNESS),
        harness_config.written_value(target_init.DEFAULT_TEST_COMMAND))


def restored_by_a_rerun(target: Path) -> Path:
    """The file a run in a repository already set up installs where it is
    missing: the list of brief kinds, at the path the repository's own
    configuration names. A re-run installs no starter standard, so a
    repository missing one gives a refused run nothing to have installed."""
    return harness_config.brief_categories_file(
        target, harness_config.load_config(target), HARNESS)


def snapshot(root: Path) -> dict[str, bytes | None]:
    """Every file under `root` with its bytes, and every directory with None."""
    return {path.relative_to(root).as_posix():
            (path.read_bytes() if path.is_file() else None)
            for path in root.rglob("*")}


@pytest.fixture
def fakes(tmp_path):
    """The fake `gh` and the fake `glab`, both named in one environment."""
    environment, gh = conftest.fake_tracker(tmp_path / "fakes")
    environment, glab = conftest.fake_glab(tmp_path / "fakes", environ=environment)
    return SimpleNamespace(environment=environment, gh=gh, glab=glab)


def run(fakes, target: Path, *arguments: str, reply: str | None = None):
    """l5-init run in `target` with the fakes named, at a terminal only where
    `reply` is given."""
    return conftest.initialise(target, *arguments, reply=reply, env=fakes.environment)


def asked_nothing(fakes) -> bool:
    """Whether neither fake was asked anything."""
    return (conftest.tracker_attempts(fakes.gh) == []
            and conftest.glab_requests(fakes.glab) == [])


@contextlib.contextmanager
def fakes_in_this_process(fakes):
    """This process's environment naming both fakes, for l5-init run here."""
    names = (*conftest.FAKE_TRACKER_ENVIRONMENT, *conftest.FAKE_GLAB_ENVIRONMENT)
    with conftest.tracker_environment(fakes.environment, names):
        yield


#: Read by `ATerminal` as Ctrl-C.
INTERRUPT = object()


class ATerminal:
    """A terminal on standard input, for l5-init asked in this process.

    It says it is a terminal, and has no descriptor, so the harness's one
    terminal check takes its word on every system. Each read takes the next
    reply, `INTERRUPT` raising KeyboardInterrupt where it is read, and the end
    of input once the replies run out. `on_read` is called at every read,
    before the reply is taken.
    """

    def __init__(self, *replies, on_read=None):
        self.replies = list(replies)
        self.on_read = on_read
        self.reads = 0

    def isatty(self) -> bool:
        return True

    def readline(self) -> str:
        self.reads += 1
        if self.on_read is not None:
            self.on_read()
        if not self.replies:
            return ""
        reply = self.replies.pop(0)
        if reply is INTERRUPT:
            raise KeyboardInterrupt
        return reply


def initialized_here(target: Path, terminal: ATerminal, fakes) -> int:
    """l5-init's work, done in this process with `terminal` on its input."""
    target.mkdir(parents=True, exist_ok=True)
    with fakes_in_this_process(fakes):
        return target_init.initialize(target, harness_root=HARNESS, stdin=terminal)


def set_up_with(fakes, target: Path, answer: str):
    """A repository l5-init set up with `--tracker answer`."""
    done = run(fakes, target, "--tracker", answer)
    assert done.returncode == 0, done.stderr
    return done


# ==========================================================================
# Reading the block l5-init wrote
# ==========================================================================


def marker_cut(text: str) -> int:
    """Where the line after the configuration's one marker line begins."""
    lines = text.splitlines(keepends=True)
    (at,) = [index for index, line in enumerate(lines)
             if line.rstrip("\r\n") == target_init.BLOCK_MARKER]
    return len("".join(lines[:at + 1]))


def inserted_beneath_the_marker(before: str, after: str) -> str:
    """What `after` holds that `before` does not, which must be all of it
    written immediately beneath `before`'s marker line, every other character
    as it was."""
    cut = marker_cut(before)
    head, tail = before[:cut], before[cut:]
    assert after.startswith(head), "a character above the marker changed"
    assert after.endswith(tail), "a character below the marker changed"
    assert len(after) > len(before), "nothing was written"
    return after[cut:len(after) - len(tail)]


def comments_above(lines: list[str], index: int) -> str:
    """The comment lines immediately above `lines[index]`, their words joined
    by single spaces."""
    words: list[str] = []
    at = index - 1
    while at >= 0 and lines[at].lstrip().startswith("#"):
        words.insert(0, lines[at].lstrip()[1:].strip())
        at -= 1
    return " ".join(" ".join(words).split())


def holds_the_adapters_block(block_text: str, adapter: adapters.Adapter) -> None:
    """`block_text`, read alone through the harness's reader and the tracker
    seam, is a block naming `adapter`: every setting it declares written out,
    each read back at its declared default, with no problem; each setting's
    description in the comments immediately above it; and the adapter's
    summary in the comments immediately above the block."""
    read = harness_config.config_from_text(block_text)
    assert list(read) == [tracker.TRACKER_KEY], read
    block = read[tracker.TRACKER_KEY]
    assert block[adapters.ADAPTER_KEY] == adapter.name
    assert set(block) - {adapters.ADAPTER_KEY} == set(adapter.declared())
    choice = tracker.choose(read)
    assert choice.problems == (), choice.problems
    assert choice.chosen.adapter.name == adapter.name
    assert choice.chosen.settings == adapter.defaults()

    lines = block_text.splitlines()
    (opening,) = [index for index, line in enumerate(lines)
                  if line == f"{tracker.TRACKER_KEY}:"]
    assert adapter.summary, f"the {adapter.name} adapter declares no summary"
    assert comments_above(lines, opening) == " ".join(adapter.summary.split())
    for setting in adapter.settings:
        (at,) = [index for index, line in enumerate(lines)
                 if re.match(rf"^\s+{re.escape(setting.name)}:", line)]
        assert setting.description, setting.name
        assert comments_above(lines, at) == " ".join(setting.description.split()), \
            setting.name


def names_the_adapter_at_its_defaults(target: Path, adapter: adapters.Adapter) -> None:
    """The repository's whole configuration, read back, reaches its tracker
    through `adapter` alone, at every declared default, with no problem."""
    config = harness_config.load_config(target)
    assert tracker.problems(config) == []
    assert tracker.adapter_named(config) == adapter.name
    assert tracker.choose(config).chosen.settings == adapter.defaults()


# ==========================================================================
# The question and its answers
# ==========================================================================


def test_at_a_terminal_l5_init_asks_before_writing_anything_offering_what_the_harness_ships(
        tmp_path, capsys, fakes):
    """At a terminal, in a repository with no configuration, the question is
    read while the repository still holds nothing, and offers each adapter
    the harness ships, then the repository's own commands, then none, and
    nothing else. Answered none, nothing is written for a tracker.

    The control for "held nothing" is the same repository after the run,
    which holds what l5-init installed, so the look taken at the read could
    see a file had there been one."""
    target = tmp_path / "asked"
    target.mkdir()
    seen: list[list[str]] = []
    terminal = ATerminal(number_of(target_init.NO_TRACKER),
                         on_read=lambda: seen.append(sorted(
                             one.name for one in target.iterdir())))

    assert initialized_here(target, terminal, fakes) == 0
    printed = capsys.readouterr().out

    assert offered(printed) == ANSWERS
    assert seen == [[]], seen
    assert any(target.iterdir())
    assert config_text(target) == starter_text()
    assert asked_nothing(fakes)


#: An adapter the harness does not ship, declaring a setting of every kind,
#: for a harness this module plants it into.
PLANTED_SETTINGS = (
    adapters.Setting("zzz_column", adapters.TEXT, "zzz Inbox",
                     "Where a planted brief lands."),
    adapters.Setting("zzz_kinds", adapters.TEXT_LIST, ("zzz-one", "zzz-two"),
                     "The kinds a planted tracker defers."),
    adapters.Setting("zzz_attempts", adapters.POSITIVE_INTEGER, 4,
                     "How many times a planted read is asked."),
    adapters.Setting("zzz_wait", adapters.NON_NEGATIVE_NUMBER, 0.5,
                     "How many seconds a planted read waits."),
    adapters.Setting("zzz_nothing", adapters.TEXT, "",
                     "A planted setting left empty."),
)


def planted_adapter(asked: list) -> adapters.Adapter:
    """The planted adapter, whose runner records each job it is asked and
    answers a setup job with nothing still to set up."""
    def runner(job, question, settings, *, timeout, cwd=None, env=None,
               stdout_limit=None, stderr_limit=None, declared=None):
        asked.append((job, question))
        return tracker.Outcome(0, stdout=tracker_jobs.setup_answer([], []).encode())

    return adapters.Adapter(
        name="zzz-planted", settings=PLANTED_SETTINGS, runner=runner,
        summary="A tracker this module planted, which the harness does not ship.")


def test_an_adapter_added_to_or_removed_from_what_the_harness_ships_changes_the_answers(
        tmp_path, capsys, monkeypatch, fakes):
    """With the first shipped adapter taken out of what the harness ships and
    the planted one put in, and nothing else changed, the question offers the
    planted adapter and not the one taken out; chosen, the planted adapter
    writes its own block, which reads back as it at its declared defaults —
    so the answers and the block both come from what the seam ships. The
    first test here, run on what the harness really ships, offers the one
    taken out, which is the control for its absence. On the run that wrote
    the block, the adapter's setup job was asked from its settings alone."""
    asked: list = []
    planted = planted_adapter(asked)
    shipped = {name: make for name, make in tracker.shipped().items()
               if name != SHIPPED[0]}
    shipped[planted.name] = lambda: planted
    monkeypatch.setattr(tracker, "shipped", lambda: dict(shipped))
    answers = [*shipped, target_init.OWN_COMMANDS, target_init.NO_TRACKER]

    target = tmp_path / "planted"
    assert initialized_here(target, ATerminal(number_of(planted.name, answers)),
                            fakes) == 0
    printed = capsys.readouterr().out

    assert offered(printed) == answers
    assert SHIPPED[0] not in offered(printed)
    holds_the_adapters_block(
        inserted_beneath_the_marker(starter_text(), config_text(target)), planted)
    names_the_adapter_at_its_defaults(target, planted)
    assert [job for job, _ in asked] == [tracker.SETUP]
    assert tracker_jobs.read_setup_question(asked[0][1]).live is False


@pytest.mark.parametrize("name", SHIPPED)
@pytest.mark.parametrize("when", ["setting-up", "a-later-run"])
def test_tracker_writes_the_chosen_adapters_block_beneath_the_marker(
        name, when, tmp_path, fakes):
    """`--tracker` naming a shipped adapter writes that adapter's block
    beneath the marker line, every other character of the configuration as it
    was, with Unix line endings, whether it is the run setting the repository
    up or a later run in a repository set up with no tracker. The block reads
    back as the adapter at its declared defaults, and the whole configuration
    reaches its tracker through it."""
    adapter = tracker.shipped()[name]()
    target = tmp_path / "chosen"
    if when == "a-later-run":
        set_up_with(fakes, target, target_init.NO_TRACKER)
    before = config_text(target) if when == "a-later-run" else starter_text()

    set_up_with(fakes, target, name)

    holds_the_adapters_block(inserted_beneath_the_marker(before, config_text(target)),
                             adapter)
    names_the_adapter_at_its_defaults(target, adapter)
    assert b"\r" not in config_file(target).read_bytes()
    for offer in adapter.offers:
        installed = target.joinpath(*offer.installs_to.split("/"))
        if installed.exists():
            assert b"\r" not in installed.read_bytes(), installed


#: Configurations a repository wrote for itself with no marker line: one
#: ending with a line break, one ending without, and one written with
#: Windows line endings.
NO_MARKER = {
    "ending-with-a-line-break": b"workflow: story-workflow\ntest_command: echo zzz\n",
    "ending-without-one": b"workflow: story-workflow\ntest_command: echo zzz",
    "windows-line-endings": b"workflow: story-workflow\r\ntest_command: echo zzz\r\n",
}


@pytest.mark.parametrize("case", sorted(NO_MARKER))
def test_a_configuration_with_no_marker_gets_the_marker_and_the_block_at_its_end(
        case, tmp_path, fakes):
    """Where the configuration has no marker line, every byte it held is kept
    as it was, its lines unbroken, and after them come the marker line and
    the adapter's block, with Unix line endings, which reads back as the
    adapter at its declared defaults beside the repository's own settings."""
    adapter = tracker.shipped()[SHIPPED[0]]()
    target = tmp_path / "unmarked"
    config_file(target).parent.mkdir(parents=True)
    original = NO_MARKER[case]
    config_file(target).write_bytes(original)

    set_up_with(fakes, target, adapter.name)

    written = config_file(target).read_bytes()
    assert written.startswith(original)
    added = written[len(original):].decode("utf-8")
    assert "\r" not in added
    assert written.decode("utf-8").splitlines()[:len(original.splitlines())] == \
        original.decode("utf-8").splitlines()
    (marker,) = [index for index, line in enumerate(added.splitlines())
                 if line == target_init.BLOCK_MARKER]
    holds_the_adapters_block("\n".join(added.splitlines()[marker + 1:]) + "\n", adapter)
    names_the_adapter_at_its_defaults(target, adapter)
    assert harness_config.load_config(target)["test_command"] == "echo zzz"


def first_line_naming(text: str, key: str) -> int:
    """The first line of a configuration's `text` writing `key`, written out
    or commented out, from 1."""
    return next(number for number, line in enumerate(text.splitlines(), start=1)
                if re.match(rf"^#?\s*{re.escape(key)}\s*:", line))


def test_choosing_the_repositorys_own_commands_writes_nothing_and_names_each_command_keys_line(
        tmp_path, fakes):
    """The configuration is the starter's, byte for byte, and what l5-init
    prints names each of the command keys with the line of the configuration
    that writes it. Nothing is installed for a tracker: the repository holds
    exactly what a repository answered none holds, while one that chose an
    adapter holds its block and every file that adapter offers, which is the
    control for both absences."""
    commands = tmp_path / "commands"
    done = set_up_with(fakes, commands, target_init.OWN_COMMANDS)
    assert config_text(commands) == starter_text()
    text = config_text(commands)
    for key in tracker.COMMAND_KEYS.values():
        line = first_line_naming(text, key)
        assert any(key in printed and re.search(rf"\bline {line}\b", printed)
                   for printed in done.stdout.splitlines()), (key, line, done.stdout)

    nothing = tmp_path / "nothing"
    set_up_with(fakes, nothing, target_init.NO_TRACKER)
    assert sorted(snapshot(commands)) == sorted(snapshot(nothing))

    chose = tmp_path / "chose"
    adapter = next(tracker.shipped()[name]() for name in SHIPPED
                   if tracker.shipped()[name]().offers)
    set_up_with(fakes, chose, adapter.name)
    assert config_text(chose) != starter_text()
    for offer in adapter.offers:
        assert chose.joinpath(*offer.installs_to.split("/")).is_file()
        assert not commands.joinpath(*offer.installs_to.split("/")).exists()


def test_choosing_none_writes_nothing_for_a_tracker_and_asks_no_tracker_anything(
        tmp_path, fakes):
    """The configuration is the starter's, byte for byte, and neither fake was
    asked anything. The same run choosing an adapter writes its block."""
    target = tmp_path / "none"
    set_up_with(fakes, target, target_init.NO_TRACKER)
    assert config_text(target) == starter_text()
    assert asked_nothing(fakes)

    chose = tmp_path / "chose"
    set_up_with(fakes, chose, SHIPPED[0])
    assert config_text(chose) != starter_text()


def says_how_to_choose(output: str) -> bool:
    """Whether a line of `output` names the option that chooses a tracker and
    every answer it takes."""
    return any("--tracker" in line and all(answer in line for answer in ANSWERS)
               for line in output.splitlines())


def test_with_no_terminal_and_no_tracker_option_nothing_is_written_and_how_to_choose_is_said(
        tmp_path, fakes):
    """No question is printed, the configuration is the starter's byte for
    byte, the tracker is listed as still to set up, and a line names the
    option and every answer it takes. The question printed at a terminal, in
    the test below, is the control for its absence here."""
    target = tmp_path / "no-terminal"
    done = run(fakes, target)
    assert done.returncode == 0, done.stderr
    assert offered(done.stdout) == []
    assert config_text(target) == starter_text()
    assert tracker.TRACKER_KEY in listing(done.stdout).entries, done.stdout
    assert says_how_to_choose(done.stdout), done.stdout


def test_the_end_of_input_at_the_question_is_answered_as_none(tmp_path, fakes):
    """At a terminal that reaches the end of input before any answer, the
    question is printed, nothing is written for a tracker, l5-init exits zero
    and a line says how to choose one."""
    target = tmp_path / "ended"
    done = run(fakes, target, reply="")
    assert done.returncode == 0, done.stderr
    assert offered(done.stdout) == ANSWERS
    assert config_text(target) == starter_text()
    assert says_how_to_choose(done.stdout + done.stderr), done.stdout


def test_an_answer_typed_at_a_terminal_writes_that_adapters_block(tmp_path, fakes):
    """l5-init itself, run at a terminal, asks the question and takes the
    number typed: the first shipped adapter's block is written."""
    adapter = tracker.shipped()[SHIPPED[0]]()
    target = tmp_path / "typed"
    done = run(fakes, target, reply=number_of(adapter.name))
    assert done.returncode == 0, done.stderr
    assert offered(done.stdout) == ANSWERS
    holds_the_adapters_block(
        inserted_beneath_the_marker(starter_text(), config_text(target)), adapter)


@pytest.mark.parametrize("when", ["setting-up", "a-later-run"])
def test_an_interrupt_at_the_question_exits_as_the_harness_interrupted_prompts_do_writing_nothing(
        when, tmp_path, capsys, fakes):
    """Interrupted at the question, l5-init exits with the status the
    harness's other interrupted prompts exit with, and the repository is
    exactly as it was: empty where it was being set up, and every byte as it
    was where it had been set up with no tracker. The control is the same
    repository answered with an adapter, which then writes."""
    target = tmp_path / "interrupted"
    target.mkdir()
    if when == "a-later-run":
        set_up_with(fakes, target, target_init.NO_TRACKER)
    before = snapshot(target)

    code = initialized_here(target, ATerminal(INTERRUPT), fakes)

    assert code == plan_approval.INTERRUPTED_EXIT_CODE
    assert snapshot(target) == before
    assert initialized_here(target, ATerminal(number_of(SHIPPED[0])), fakes) == 0
    assert snapshot(target) != before


@pytest.mark.parametrize("when", ["setting-up", "a-later-run"])
def test_an_answer_that_is_none_of_them_is_refused_listing_them_with_nothing_written(
        when, tmp_path, fakes):
    """`--tracker` given a word no answer is exits non-zero, naming the word
    and every answer, and writes nothing, even where the list of brief kinds
    is missing. The same repository run with an answer it takes is set up, or
    has the missing list put back, which is the control."""
    target = tmp_path / "refused"
    target.mkdir()
    if when == "a-later-run":
        set_up_with(fakes, target, target_init.NO_TRACKER)
        restored_by_a_rerun(target).unlink()
    before = snapshot(target)

    refused = run(fakes, target, "--tracker", NO_SUCH_ANSWER)

    assert refused.returncode != 0
    assert snapshot(target) == before
    said = refused.stdout + refused.stderr
    assert NO_SUCH_ANSWER in said
    for answer in ANSWERS:
        assert answer in said, (answer, said)
    set_up_with(fakes, target, target_init.NO_TRACKER)
    assert snapshot(target) != before


# ==========================================================================
# A configuration that already writes a tracker
# ==========================================================================


THIS_SYSTEM = operating_system.running()

#: Ways a configuration already writes a tracker, each a line appended to a
#: repository set up with no tracker, or, for the block, the answer that
#: writes it.
WRITTEN = {
    "a-tracker-block": None,
    "a-command-key": f"{SYNC_KEY}: {OUR_COMMAND}\n",
    "a-command-key-for-this-system": f"{written_for(SYNC_KEY, THIS_SYSTEM)}: {OUR_COMMAND}\n",
    "a-command-key-for-the-other-system":
        f"{written_for(SYNC_KEY, other_system(THIS_SYSTEM))}: {OUR_COMMAND}\n",
}


def already_set_up(fakes, target: Path, case: str) -> None:
    """A repository whose configuration writes a tracker the way `case` says."""
    line = WRITTEN[case]
    if line is None:
        set_up_with(fakes, target, SHIPPED[0])
        return
    set_up_with(fakes, target, target_init.NO_TRACKER)
    config_file(target).write_bytes((config_text(target) + line).encode("utf-8"))


@pytest.mark.parametrize("case", sorted(WRITTEN))
def test_where_a_tracker_is_written_for_any_system_nothing_is_asked(
        case, tmp_path, capsys, fakes):
    """A terminal on l5-init's input is never read and no question is
    printed, and l5-init exits zero. The stream is a terminal the harness
    would ask at, and the first test here shows it read where no tracker is
    written, which are the controls for the silence."""
    target = tmp_path / "written"
    already_set_up(fakes, target, case)
    terminal = ATerminal(number_of(target_init.NO_TRACKER))
    assert plan_run_offer.can_prompt(terminal)

    assert initialized_here(target, terminal, fakes) == 0

    assert terminal.reads == 0
    assert offered(capsys.readouterr().out) == []


#: Each written tracker, and the answer naming what it sets up.
SAME = {"a-tracker-block": SHIPPED[0], "a-command-key": target_init.OWN_COMMANDS}


@pytest.mark.parametrize("case", sorted(SAME))
def test_tracker_naming_what_is_already_set_up_changes_nothing_and_says_so(
        case, tmp_path, fakes):
    """Every byte of the repository is as it was, l5-init exits zero, and a
    line it prints names the option and the answer given."""
    target = tmp_path / "same"
    already_set_up(fakes, target, case)
    before = snapshot(target)

    done = run(fakes, target, "--tracker", SAME[case])

    assert done.returncode == 0, done.stderr
    assert snapshot(target) == before
    assert any(f"--tracker {SAME[case]}" in line for line in done.stdout.splitlines()), \
        done.stdout


#: Each written tracker beside an answer naming something else.
OTHER = [(case, answer) for case, same in SAME.items()
         for answer in ANSWERS if answer != same]


@pytest.mark.parametrize("case,answer", OTHER)
def test_tracker_naming_anything_else_is_refused_saying_what_to_edit_with_nothing_written(
        case, answer, tmp_path, fakes):
    """Refused, exiting non-zero, before anything is written: the list of
    brief kinds taken away stays missing and no byte changes. What l5-init
    says names the configuration, the setting already written there, and that
    items already filed stay where they were filed. The same repository run
    with no option puts the list back, so there was something the refused
    run could have installed."""
    target = tmp_path / "other"
    already_set_up(fakes, target, case)
    restored = restored_by_a_rerun(target)
    restored.unlink()
    before = snapshot(target)

    refused = run(fakes, target, "--tracker", answer)

    assert refused.returncode != 0
    assert snapshot(target) == before
    said = refused.stdout + refused.stderr
    assert target_init.CONFIG_PATH.name in said, said
    written = tracker.TRACKER_KEY if case == "a-tracker-block" else SYNC_KEY
    assert written in said, said
    assert "filed" in said, said

    allowed = run(fakes, target)
    assert allowed.returncode == 0, allowed.stderr
    assert restored.is_file()


# ==========================================================================
# The starter configuration
# ==========================================================================


#: Every setting a shipped adapter declares, by name.
ADAPTER_SETTINGS = sorted({setting.name for make in tracker.shipped().values()
                           for setting in make().settings})


def adapter_settings_written(text: str) -> list[str]:
    """Every line of a configuration's `text` writing a setting some shipped
    adapter declares, written out or commented out, at any indentation."""
    found = []
    for line in text.splitlines():
        match = re.match(r"^\s*#?\s*([a-z_][a-z0-9_]*)\s*:", line)
        if match and match.group(1) in ADAPTER_SETTINGS:
            found.append(line)
    return found


def test_the_starter_configuration_writes_no_setting_any_shipped_adapter_declares():
    """Commented or not: each adapter's settings are written by the block it
    composes, and nowhere else. The planted controls are below."""
    assert ADAPTER_SETTINGS
    template = (HARNESS / target_init.TEMPLATE_PATH).read_text(encoding="utf-8")
    assert adapter_settings_written(template) == []


@pytest.mark.parametrize("name", SHIPPED)
@pytest.mark.parametrize("how", ["commented", "written-out"])
def test_the_same_scan_reports_an_adapter_setting_planted_in_the_starter_configuration(
        name, how):
    """The control the silence above needs, on the starter configuration's
    own text: a line writing one setting each shipped adapter declares,
    commented as the removed blocks wrote theirs or written out, is
    reported."""
    setting = tracker.shipped()[name]().settings[0]
    planted = (f"#   {setting.name}: zzz-planted" if how == "commented"
               else f"  {setting.name}: zzz-planted")
    template = (HARNESS / target_init.TEMPLATE_PATH).read_text(encoding="utf-8")
    assert adapter_settings_written(template + planted + "\n") == [planted]


def test_the_starter_configuration_still_offers_the_tracker_blocks_shape_and_the_marker():
    """A commented tracker line followed by a commented adapter line, and the
    marker line l5-init writes beneath, once."""
    lines = (HARNESS / target_init.TEMPLATE_PATH).read_text(encoding="utf-8").splitlines()
    opened = [index for index, line in enumerate(lines)
              if line == f"# {tracker.TRACKER_KEY}:"]
    assert opened, "the starter configuration has no commented tracker line"
    assert any(re.match(rf"^#\s+{adapters.ADAPTER_KEY}:", lines[index + 1])
               for index in opened)
    assert lines.count(target_init.BLOCK_MARKER) == 1
