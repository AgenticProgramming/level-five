"""A command the harness prints for a person runs as printed in the shell it
is printed for, every word whole, and the harness says on Windows that it is
PowerShell's.

PowerShell reads a bare `a,b` as an array, two arguments, and `@name` as
splatting, so a printed word holding `,` or `@` is quoted there. It reads the
typographic single quotation marks as single quotes as well as the apostrophe,
so a quoted word holding any of them doubles each as itself, or the quoted
string would end partway through. The command naming the files a rejected
plan left behind is printed by the same rule for the running system — one
`rm` naming every path on macOS and Linux, and on Windows PowerShell's
`Remove-Item`, which takes one path unless given a list, naming each path in a
list as a printed command writes a word: bare where PowerShell reads it whole,
quoted otherwise. Where the harness tells a person to run a printed command it
says, on Windows, that the command runs in PowerShell.

The decisions are tested on every system by naming the system to `launching`
or by answering for the running system as Windows; PowerShell itself reads
the printed commands on Windows.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import command_words
import conftest
import launching
import operating_system
import plan_approval
from operating_system import POSIX, WINDOWS

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: Words holding a typographic single quotation mark, one for each of U+2019,
#: U+2018 (with U+2019 closing it), U+201A and U+201B.
WORDS_HOLDING_A_TYPOGRAPHIC_QUOTE = (
    "O’Brien", "‘quoted’", "low‚mark", "reversed‛mark",
)

#: Words PowerShell reads as something else when they are written bare: an
#: array, a splat, or a quoted string opened partway through the word.
WORDS_POWERSHELL_READS_OTHERWISE = ("a,b", "@splatted", "brief@tracker", "1,2,3",
                                    *WORDS_HOLDING_A_TYPOGRAPHIC_QUOTE)

#: A program printing the words it was handed, as JSON.
PRINTS_ITS_WORDS = "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"

#: The characters PowerShell's language specification reads as a single
#: quote: the apostrophe and U+2018, U+2019, U+201A and U+201B. Stated here
#: rather than read from `launching`, so that this module is an independent
#: statement of PowerShell's rule and can catch a `launching` that misses one.
SINGLE_QUOTES = ("'", "‘", "’", "‚", "‛")


def powershell_quoted(word: str) -> str:
    """`word` in PowerShell's single quotes, each single quote inside doubled
    as itself, which is how PowerShell escapes a single-quoted string."""
    return "'" + "".join(character * 2 if character in SINGLE_QUOTES else character
                         for character in word) + "'"


@pytest.mark.parametrize("word", WORDS_POWERSHELL_READS_OTHERWISE)
def test_on_windows_a_word_powershell_reads_otherwise_is_printed_quoted(word):
    printed = launching.printed_command(["l5-run", "--story", word], system=WINDOWS)
    assert printed.endswith(" " + powershell_quoted(word)), printed


@pytest.mark.parametrize("word", WORDS_POWERSHELL_READS_OTHERWISE)
def test_on_posix_the_same_word_reads_back_whole(word):
    printed = launching.printed_command(["l5-run", "--story", word], system=POSIX)
    assert command_words.split(printed, system=POSIX) == ["l5-run", "--story", word]


@conftest.windows_only("PowerShell reads the printed command")
def test_on_windows_powershell_hands_the_printed_words_over_whole(tmp_path):
    program = tmp_path / "prints_its_words.py"
    program.write_text(PRINTS_ITS_WORDS, encoding="utf-8")
    # WORDS_POWERSHELL_READS_OTHERWISE carries the typographic quotes.
    words = [*WORDS_POWERSHELL_READS_OTHERWISE, "it's", "a key holding spaces"]
    printed = launching.printed_command([str(program), *words], system=WINDOWS)
    ran = subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                          "-Command", printed],
                         capture_output=True, text=True, encoding="utf-8",
                         check=True)
    assert json.loads(ran.stdout) == words


#: Files a rejected plan left behind, named as l5-plan names them.
LEFT_BEHIND = (".harness/stories/story 900.yaml", ".harness/stories/it's-901.yaml",
               ".harness/stories/O’Brien-902.yaml")


def test_on_posix_the_leftover_files_are_named_to_one_rm_each_whole():
    hint = launching.removal_hint(LEFT_BEHIND, system=POSIX)
    assert command_words.split(hint, system=POSIX) == [
        launching.POSIX_REMOVE_COMMAND, *LEFT_BEHIND]


def test_on_windows_the_leftover_files_are_a_quoted_list_for_remove_item():
    hint = launching.removal_hint(LEFT_BEHIND, system=WINDOWS)
    assert hint == (f"{launching.WINDOWS_REMOVE_COMMAND} "
                    + ", ".join(powershell_quoted(path) for path in LEFT_BEHIND))


def test_on_windows_the_hint_writes_each_path_as_a_printed_command_writes_a_word():
    read_whole = r"C:\work\story-900.yaml"
    needing_quotes = "C:\\Users\\O\u2019Brien\\story 901.yaml"

    written = {read_whole: read_whole,
               needing_quotes: powershell_quoted(needing_quotes)}

    hint = launching.removal_hint([read_whole, needing_quotes], system=WINDOWS)

    assert hint == (f"{launching.WINDOWS_REMOVE_COMMAND} {written[read_whole]}, "
                    f"{written[needing_quotes]}")
    # A printed command writes each of those paths, as a word, the same way.
    for path, as_written in written.items():
        printed = launching.printed_command(["l5-run", path], system=WINDOWS)
        assert printed.endswith(" " + as_written), printed


@conftest.windows_only("PowerShell runs the printed removal")
def test_on_windows_powershell_removes_every_file_the_hint_names(tmp_path):
    left = [tmp_path / Path(path).name for path in LEFT_BEHIND]
    for path in left:
        path.write_text("left behind\n", encoding="utf-8")
    assert [path.exists() for path in left] == [True] * len(left)
    hint = launching.removal_hint(left, system=WINDOWS)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", hint],
                   capture_output=True, check=True)
    assert [path.exists() for path in left] == [False] * len(left)


def answering_as(monkeypatch, system: str) -> None:
    """The running system answered as `system`, for whatever asks it."""
    monkeypatch.setattr(operating_system, "running", lambda: system)


def test_where_a_printed_command_runs_is_said_on_windows_and_nothing_is_added_elsewhere():
    assert launching.where_printed_commands_run(system=WINDOWS).strip()
    assert launching.where_printed_commands_run(system=POSIX) == ""


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_each_sentence_telling_a_person_to_run_a_command_says_where_it_runs(
        monkeypatch, tmp_path, system):
    answering_as(monkeypatch, system)
    where = launching.where_printed_commands_run(system=system)
    sentences = (
        plan_approval.offer_sentence(HARNESS_ROOT, "story-900"),
        plan_approval.go_back_sentence(HARNESS_ROOT, "story-900", None, None,
                                       tmp_path, {}),
    )
    for sentence in sentences:
        assert f"from a terminal{where};" in sentence, sentence


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_l5_plan_names_the_leftover_files_by_the_rule_for_the_system(
        monkeypatch, capsys, system):
    answering_as(monkeypatch, system)
    l5_plan = conftest.load_script("l5-plan")
    left = [Path(path) for path in LEFT_BEHIND]

    assert l5_plan.reject(left, [], "story-900") == 1

    said = capsys.readouterr().out
    where = launching.where_printed_commands_run(system=system)
    hint = launching.removal_hint([str(path) for path in left], system=system)
    assert f"remove them{where} with: {hint}" in said, said
