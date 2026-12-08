"""Validation for #626: a tracker command's long error keeps its end.

When a tracker job fails, the reason the harness records is the end of what
the job said, because a command's last words are the ones that say why it
stopped. A configured query, item or pass command's error output is read
under a limit, and before this story that read kept its first bytes, so a
long error reached the reason by its middle. This module holds:

  * **a configured command's long error reaches the reason by its end.** A
    query command and an item command (the pass command goes through the
    same invocation) each write an error far longer than what is read of it,
    its first and last words distinct; the reason carries the last and not
    the first. The bounded run itself keeps the last bytes of a limited
    stderr and still the first bytes of a limited stdout.

  * **the limits hold on both carriers.** A zero limit keeps nothing, from a
    configured command and from an adapter job alike, beside no limit, which
    keeps everything; and an adapter job stopped at its bound answers within
    the limits it was given, its error by its end.

  * **one shortening, cut to one bound.** `tracker.tail` keeps the end of a
    text, marks a cut, and keeps a text within the bound whole.

  * **the bound and the shortening are each written once.** A scan of
    `orchestration/` and `scripts/` reports a module other than `tracker`
    that writes the tail bound's number again under its name, or writes a
    shortening that keeps a text's end behind the cut mark. Its silence over
    the shipped modules sits beside a planted copy of what four modules
    carried before this story, which it reports, and beside `tracker` read
    as any other module, which it reports too, so its exemption is what
    keeps it quiet.

Every bound, limit and mark is read from its declaration in `tracker`.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

import conftest
import filed_query
import item_update
import process_tree
import tracker
import tracker_jobs
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    ORCHESTRATION,
    SCRIPTS,
    shipped_modules,
)

#: The first and last words of every long error written here: tokens no
#: harness message carries, so finding one in a reason is finding what the
#: command said.
FIRST_WORDS = "xyzzy-the-error-begins-here"
LAST_WORDS = "xyzzy-the-error-ends-here"

#: A filler longer than any read of a command's error, from its declaration.
FILLER = "x" * (tracker.ERROR_READ_BYTES * 2)

LONG_ERROR = f"{FIRST_WORDS} {FILLER} {LAST_WORDS}"

#: The same words on a command's standard output, read from its start.
FIRST_PRINTED = "xyzzy-the-output-begins-here"
LAST_PRINTED = "xyzzy-the-output-ends-here"
LONG_OUTPUT = f"{FIRST_PRINTED} {FILLER} {LAST_PRINTED}"

#: The bound every command here runs under: a declared default, far longer
#: than a command that prints and exits takes.
BOUND = item_update.DEFAULT_TIMEOUT_SECONDS

#: An exit status that is neither success nor the transient code.
REFUSED = 3


def a_command(directory: Path, *, error: str, output: str = "", code: int = REFUSED) -> Path:
    """A program this module writes: it reads its question, prints `output`,
    says `error` on stderr and exits `code`."""
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / "says-a-lot.py"
    script.write_text(
        "import sys\n"
        "sys.stdin.read()\n"
        f"sys.stdout.write({output!r})\n"
        f"sys.stderr.write({error!r} + '\\n')\n"
        f"sys.exit({code})\n", encoding="utf-8")
    return script


# ===========================================================================
# A configured command's long error reaches the reason by its end
# ===========================================================================

def test_a_query_commands_long_error_reaches_the_reason_by_its_last_words(tmp_path):
    command = conftest.interpreter_command(a_command(tmp_path, error=LONG_ERROR))
    settings = filed_query.Settings(command=command, timeout=BOUND,
                                    max_items=filed_query.DEFAULT_MAX_ITEMS)

    text, reason = filed_query.run_bounded(settings, "{}", tmp_path)

    assert text is None
    assert LAST_WORDS in reason
    assert FIRST_WORDS not in reason
    assert reason.rstrip().endswith(LAST_WORDS)


def test_an_item_commands_long_error_reaches_the_reason_by_its_last_words(tmp_path):
    """The item command and the suite-pass command both go through this one
    invocation."""
    command = conftest.interpreter_command(a_command(tmp_path, error=LONG_ERROR))

    answer = item_update.invoke(command, BOUND, {"key": "xyzzy"}, tmp_path)

    assert answer.published is False
    assert LAST_WORDS in answer.reason
    assert FIRST_WORDS not in answer.reason


def test_a_short_error_reaches_the_reason_whole(tmp_path):
    """The control for the two cases above: an error within the read reaches
    the reason with its first words too, so their absence there is the cut."""
    short = f"{FIRST_WORDS} and {LAST_WORDS}"
    command = conftest.interpreter_command(a_command(tmp_path, error=short))
    settings = filed_query.Settings(command=command, timeout=BOUND,
                                    max_items=filed_query.DEFAULT_MAX_ITEMS)

    _text, reason = filed_query.run_bounded(settings, "{}", tmp_path)
    answer = item_update.invoke(command, BOUND, {"key": "xyzzy"}, tmp_path)

    assert short in reason
    assert short in answer.reason


def test_a_limited_read_keeps_the_end_of_stderr_and_the_start_of_stdout(tmp_path):
    script = a_command(tmp_path, error=LONG_ERROR, output=LONG_OUTPUT)
    limit = len(LAST_WORDS) * 4

    run = process_tree.run_bounded([sys.executable, str(script)], BOUND, input=b"",
                                   stdout_limit=limit, stderr_limit=limit)

    assert len(run.stderr) == limit and len(run.stdout) == limit
    assert run.stderr.decode("utf-8").rstrip().endswith(LAST_WORDS)
    assert FIRST_WORDS.encode("utf-8") not in run.stderr
    assert run.stdout.decode("utf-8").startswith(FIRST_PRINTED)
    assert LAST_PRINTED.encode("utf-8") not in run.stdout
    # The control: unlimited, both are read whole.
    whole = process_tree.run_bounded([sys.executable, str(script)], BOUND, input=b"")
    assert FIRST_WORDS.encode("utf-8") in whole.stderr
    assert LAST_PRINTED.encode("utf-8") in whole.stdout


# ===========================================================================
# The limits hold on both carriers
# ===========================================================================

#: What the adapter job below says on each stream.
SAID = [f"{FIRST_WORDS} {index}" for index in range(5)] + [LAST_WORDS]
PRINTED = f"{FIRST_PRINTED} {LAST_PRINTED}"


def a_job_that_says_a_lot(*, then=None):
    """An adapter's jobs, as `tracker_jobs.run` is handed them: one sync job
    that says every line of `SAID` and answers `PRINTED`, or, where `then` is
    given, prints `PRINTED` and raises `then`."""
    def sync(job, _question):
        for line in SAID:
            job.say(line)
        if then is not None:
            job.out.append(PRINTED)
            raise then
        return PRINTED
    return {tracker.SYNC: sync}


def make_job():
    return tracker_jobs.Job(conftest.tracker_settings(), BOUND, None, {})


def test_a_zero_limit_keeps_nothing_from_a_configured_command(tmp_path):
    command = tracker.Command(conftest.interpreter_command(
        a_command(tmp_path, error=LONG_ERROR, output=LONG_OUTPUT)))

    limited = command.run(b"", BOUND, stdout_limit=0, stderr_limit=0)

    assert (limited.stdout, limited.stderr) == (b"", b"")
    # The control: with no limit, the same command's output is all there.
    whole = command.run(b"", BOUND)
    assert LAST_WORDS.encode("utf-8") in whole.stderr
    assert LAST_PRINTED.encode("utf-8") in whole.stdout


@pytest.mark.parametrize("then", [None, tracker_jobs.Failure(tracker_jobs.TRANSIENT, "x"),
                                  RuntimeError("xyzzy: the job raised")],
                         ids=["answered", "failed", "raised"])
def test_a_zero_limit_keeps_nothing_from_an_adapter_job(then):
    limited = tracker_jobs.run(tracker.SYNC, b"", make_job, a_job_that_says_a_lot(then=then),
                               stdout_limit=0, stderr_limit=0)

    assert (limited.stdout, limited.stderr) == (b"", b"")
    # The control: with no limit, the same job's words are all there.
    whole = tracker_jobs.run(tracker.SYNC, b"", make_job, a_job_that_says_a_lot(then=then))
    assert LAST_WORDS.encode("utf-8") in whole.stderr


def test_a_zero_limit_keeps_nothing_where_the_job_is_not_one_the_adapter_answers():
    unknown = "xyzzy-no-such-job"
    assert unknown not in tracker_jobs.JOB_NAMES

    limited = tracker_jobs.run(unknown, b"", make_job, {}, stdout_limit=0, stderr_limit=0)

    assert limited.stderr == b""
    # The control: unlimited, the refusal names the job.
    assert unknown.encode("utf-8") in tracker_jobs.run(unknown, b"", make_job, {}).stderr


def test_an_adapter_job_stopped_at_its_bound_answers_within_its_limits():
    """The limit is the last line the job said, so its end is exactly that
    line; its stdout is held to the same limit from its start."""
    last_line = f"{LAST_WORDS}\n".encode("utf-8")
    limit = len(last_line)

    stopped = tracker_jobs.run(tracker.SYNC, b"", make_job,
                               a_job_that_says_a_lot(then=tracker_jobs.Expired()),
                               stdout_limit=limit, stderr_limit=limit)

    assert stopped.timed_out is True and stopped.returncode is None
    assert stopped.stderr == last_line
    assert stopped.stdout == f"{PRINTED}\n".encode("utf-8")[:limit]
    # The control: the same job unlimited answers every word it said.
    whole = tracker_jobs.run(tracker.SYNC, b"", make_job,
                             a_job_that_says_a_lot(then=tracker_jobs.Expired()))
    assert whole.timed_out is True
    assert all(line.encode("utf-8") in whole.stderr for line in SAID)
    assert PRINTED.encode("utf-8") in whole.stdout


# ===========================================================================
# One shortening, cut to one bound
# ===========================================================================

def test_the_shortening_keeps_the_end_of_a_text_and_marks_the_cut():
    text = f"{FIRST_WORDS} {LAST_WORDS}"
    limit = len(LAST_WORDS)

    cut = tracker.tail(text, limit)

    assert cut == tracker.CUT_MARK + LAST_WORDS
    # Within the bound a text is kept whole, stripped, and carries no mark.
    assert tracker.tail(f"  {text}\n", len(text)) == text
    # A zero bound keeps nothing of the words but the mark.
    assert tracker.tail(text, 0) == tracker.CUT_MARK


def test_the_shortening_cuts_to_the_one_declared_bound_by_default():
    long_text = f"{FIRST_WORDS} {FILLER} {LAST_WORDS}"
    assert len(long_text) > tracker.ERROR_TAIL_LENGTH

    cut = tracker.tail(long_text)

    assert cut.startswith(tracker.CUT_MARK)
    assert len(cut) == len(tracker.CUT_MARK) + tracker.ERROR_TAIL_LENGTH
    assert cut.endswith(LAST_WORDS)


# ===========================================================================
# The bound and the shortening are each written once
# ===========================================================================

#: The module the bound and the shortening are written in.
TRACKER_MODULE = Path(tracker.__file__).resolve()

#: The name the bound is declared under, which every copy before this story
#: wrote it under too.
BOUND_NAME = "ERROR_TAIL_LENGTH"


def _is_cut_mark(node: ast.AST) -> bool:
    """Whether `node` is the cut mark, written out or named."""
    if isinstance(node, ast.Constant):
        return node.value == tracker.CUT_MARK
    name = node.id if isinstance(node, ast.Name) else (
        node.attr if isinstance(node, ast.Attribute) else "")
    return name == "CUT_MARK"


def _keeps_the_end(node: ast.AST) -> bool:
    """Whether `node` takes a text from a position to its end: a slice with a
    start and no stop."""
    return (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice)
            and node.slice.lower is not None and node.slice.upper is None)


def _literal(node: ast.AST) -> bool:
    """Whether `node` is written out of literals alone."""
    return all(isinstance(one, (ast.Constant, ast.BinOp, ast.UnaryOp, ast.operator,
                                ast.unaryop))
               for one in ast.walk(node))


def copies_in(source: str) -> list[str]:
    """What `source` writes again of the bound or the shortening: an
    assignment of the bound's name to a value written out of literals rather
    than taken by reference, and a cut mark joined to a text's end."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(one, ast.Name) and one.id == BOUND_NAME for one in targets) \
                    and _literal(node.value):
                found.append(f"the bound written again at line {node.lineno}")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) \
                and _is_cut_mark(node.left) and _keeps_the_end(node.right):
            found.append(f"the shortening written again at line {node.lineno}")
    return found


def problems(modules: dict[str, str], exempt: str) -> list[str]:
    """Every copy in a module of `modules` other than `exempt`, by its path."""
    return [f"{path}: {copy}" for path, source in sorted(modules.items()) if path != exempt
            for copy in copies_in(source)]


def scanned() -> dict[str, str]:
    """The shipped modules the rule covers, `orchestration/` and `scripts/`."""
    return {path.relative_to(HARNESS_ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in shipped_modules() if path.parent in (ORCHESTRATION, SCRIPTS)}


def tracker_path() -> str:
    return TRACKER_MODULE.relative_to(HARNESS_ROOT).as_posix()


def test_the_bound_and_the_shortening_are_written_only_in_tracker():
    modules = scanned()
    # The premise: the scan reads both directories, the tracker module among
    # them, and modules that name the bound by reference.
    assert tracker_path() in modules
    assert any(path.startswith(f"{SCRIPTS.name}/") for path in modules)
    assert [path for path, source in modules.items()
            if path != tracker_path() and BOUND_NAME in source]

    assert problems(modules, tracker_path()) == []


def test_tracker_read_as_any_other_module_is_reported():
    """The control for the silence above: the scan sees the one statement of
    each, so it is the exemption that keeps the tracker module quiet."""
    reported = problems({tracker_path(): TRACKER_MODULE.read_text(encoding="utf-8")},
                        exempt="")
    assert [one for one in reported if "bound" in one]
    assert [one for one in reported if "shortening" in one]


#: What `command_transport`, `filed_query`, `item_update` and `tracker_jobs`
#: each carried before this story: the bound's number and a shortening of
#: their own.
PLANTED_COPY = f'''
{BOUND_NAME} = {tracker.ERROR_TAIL_LENGTH}


def _tail(text: str) -> str:
    text = (text or "").strip()
    if len(text) <= {BOUND_NAME}:
        return text
    return "{tracker.CUT_MARK}" + text[-{BOUND_NAME}:]
'''

#: The same module holding both by reference, as the modules do now.
BY_REFERENCE = f'''
import tracker

{BOUND_NAME} = tracker.{BOUND_NAME}


def said(text: str) -> str:
    return tracker.tail(text)
'''


def test_a_planted_copy_of_the_bound_and_the_shortening_is_reported():
    planted = f"{ORCHESTRATION.name}/xyzzy_planted.py"

    reported = problems({planted: PLANTED_COPY}, tracker_path())

    assert len([one for one in reported if "bound" in one]) == 1, reported
    assert len([one for one in reported if "shortening" in one]) == 1, reported
    assert all(one.startswith(planted) for one in reported)
    # Held by reference, the same module is not reported.
    assert problems({planted: BY_REFERENCE}, tracker_path()) == []
