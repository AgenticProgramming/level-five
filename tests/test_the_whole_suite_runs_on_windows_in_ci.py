"""CI runs the whole suite on Windows, on every pull request and push to main,
as parallel shares of whole test modules on the oldest interpreter the project
supports, and one verdict reports the Windows result, holding the suite's
ceiling on inconclusive results over every share; nothing on Windows trusts a
pass recorded elsewhere or records one.

The Windows suite is a matrix of shares. Together they run the tests the
configured test command names: each share runs one command, narrowed only by
the suite's own split, `tests/whole_module_split.py`, whose split count is the
matrix's own size, so the number of shares is written once, and whose group is
the share's own number, each share listed once. Through the shipped split and
the times file the shares are given, every test the configured command
collects runs in exactly one of the shares the matrix lists, each module's
tests in the same one, and no share is dealt nothing. No share carries a
condition, and one failing cancels none of the others. Each share passes the
record option `tests/machine_load.py` declares, and hands the record over
whatever its suite's outcome, under a name no other share or attempt uses. The
verdict runs after the shares whatever their outcome, downloads every share's
record from every attempt of the run, runs the judgement `tests/machine_load.py`
provides over them, and fails unless every share passed. A failure of the
shares' suite step, of the judgement's step or of the step reading the shares'
result fails its job: none of those steps, and neither job, carries
`continue-on-error` set to anything but false, each of those steps runs
whenever the steps before it passed, and the judgement's line hands it nothing
but patterns matching the shares' records, so nothing after it on that line
can swallow its exit. Git is told to
accept long paths before a share checks out, which a Windows checkout of this
repository's deepest fixtures needs, and each share reports its slowest tests,
at whatever count it names.

The subject is the shipped workflow, `.github/workflows/tests.yml`, read as
the subset of YAML's block style it is written in. Every expectation is
derived rather than typed: the interpreter from the other jobs, the tests from
the configured test command, the record option and the judgement from
`tests/machine_load.py`, the split's options from `tests/whole_module_split.py`,
which takes the share count and the share by the names `tests/machine_load.py`
declares, and the pass script from the configured pass command. The tests the
configured command collects are collected once, in a run of their own, since
in CI this session's own collection is one share's; the shipped split is then
applied to that collection for each share the matrix lists. A share's command
is split by `command_words` told it is Windows, where it runs, and the
verdict's by `command_words` told it is POSIX, since bash reads it. The step reading the shares' result is run rather
than read, since whether it fails is decided by what its script exits with:
its own script, through the suite's POSIX shell, once for each result GitHub
gives a job a later job needs, passing only on success. What reading the
workflow cannot establish -- how
GitHub reports a matrix's result to the job that needs it, how it lists
artifacts across attempts, and how long a share takes -- is not asserted here.
Each check is shown reporting a copy of the shipped workflow with its property
taken away; the split's check is shown over a collection built for it, so no
control collects the suite again.
"""
from __future__ import annotations

import fnmatch
import functools
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path, PurePosixPath

import pytest

import command_words
import conftest
import machine_load
import whole_module_split
from operating_system import POSIX, WINDOWS

HARNESS_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = HARNESS_ROOT / ".github" / "workflows" / "tests.yml"


# --------------------------------------------------------------------------
# Reading the workflow
# --------------------------------------------------------------------------

#: A mapping key, and whatever follows it on its line.
KEY = re.compile(r"^([A-Za-z0-9_.-]+):(?:\s+(.*?))?\s*$")

#: The indicators of a block scalar: a value written on the lines below its
#: key, more deeply indented.
BLOCK_SCALARS = ("|", "|-", "|+", ">", ">-", ">+")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_content(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _scalar(text: str):
    """A scalar written on one line: a flow sequence of scalars, a quoted
    scalar or a plain one, each read as text."""
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(part.strip()) for part in text[1:-1].split(",")
                if part.strip()]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


class _Lines:
    def __init__(self, text: str):
        self.lines = text.splitlines()
        self.at = 0

    def next_indent(self) -> int | None:
        """The indent of the next line carrying content, skipping blank lines
        and comments, or None at the end."""
        while self.at < len(self.lines) and not _is_content(self.lines[self.at]):
            self.at += 1
        return _indent(self.lines[self.at]) if self.at < len(self.lines) else None

    def current(self) -> str:
        return self.lines[self.at].strip()


def _node(lines: _Lines, indent: int):
    if lines.current().startswith("-"):
        return _sequence(lines, indent)
    return _mapping(lines, indent)


def _mapping(lines: _Lines, indent: int) -> dict:
    found = {}
    while lines.next_indent() == indent and not lines.current().startswith("-"):
        key = KEY.match(lines.current())
        if key is None:
            raise ValueError(f"not read as a key: {lines.current()!r}")
        lines.at += 1
        found[key.group(1)] = _value(lines, indent, key.group(2) or "")
    return found


def _value(lines: _Lines, indent: int, rest: str):
    if rest in BLOCK_SCALARS:
        return _block_scalar(lines, indent)
    if rest:
        return _scalar(rest)
    deeper = lines.next_indent()
    if deeper is not None and deeper > indent:
        return _node(lines, deeper)
    if deeper == indent and lines.current().startswith("-"):
        return _sequence(lines, indent)
    return None


def _block_scalar(lines: _Lines, indent: int) -> str:
    body = []
    while lines.at < len(lines.lines):
        line = lines.lines[lines.at]
        if line.strip() and _indent(line) <= indent:
            break
        body.append(line)
        lines.at += 1
    return textwrap.dedent("\n".join(body)).strip("\n") + "\n"


def _sequence(lines: _Lines, indent: int) -> list:
    items = []
    while lines.next_indent() == indent and lines.current().startswith("-"):
        after = lines.current()[1:]
        inner = indent + 1 + _indent(after)
        content = after.strip()
        if KEY.match(content):
            # A mapping whose first key shares the dash's line: read that line
            # again as the mapping's first, at the indent its key stands at.
            lines.lines[lines.at] = " " * inner + content
            items.append(_mapping(lines, inner))
        else:
            lines.at += 1
            items.append(_scalar(content) if content else None)
    return items


def parsed(text: str) -> dict:
    """`text` read as the subset of YAML's block style the workflow is written
    in: mappings, sequences of mappings or of scalars, flow sequences of
    scalars, quoted and plain scalars, block scalars and comments. Every
    scalar is read as text, and a line the reader cannot place is an error
    naming it rather than a value quietly left out."""
    lines = _Lines(text)
    found = _mapping(lines, 0)
    if lines.next_indent() is not None:
        raise ValueError(f"not read: {lines.current()!r}")
    return found


def shipped() -> dict:
    """The shipped workflow, read afresh, so a test may change its copy."""
    return parsed(WORKFLOW.read_text(encoding="utf-8"))


def strings_in(node) -> list[str]:
    """Every key and scalar in `node`, however deep."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [text for key, value in node.items()
                for text in [key, *strings_in(value)]]
    if isinstance(node, list):
        return [text for value in node for text in strings_in(value)]
    return []


#: A GitHub Actions expression, `${{ ... }}`.
EXPRESSION = re.compile(r"\$\{\{\s*(.*?)\s*\}\}")


def expression(body: str) -> str:
    """The expression `body`, written as one word: the form `resolved` leaves
    every expression in."""
    return "${{" + body + "}}"


#: A variable read out of the environment by the expression context.
CONTEXT_VARIABLE = re.compile(r"\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

#: A variable read out of the environment by PowerShell or by a POSIX shell.
SHELL_VARIABLE = re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)"
                            r"|\$\{([A-Za-z_][A-Za-z0-9_]*)\}"
                            r"|\$([A-Za-z_][A-Za-z0-9_]*)")


def resolved(text: str, *environments) -> str:
    """`text` with each variable it reads out of the environment replaced by
    the value the first of `environments` declaring it gives -- a step's, its
    job's, then the workflow's -- and every expression written as one word."""
    def value(name: str, written: str) -> str:
        for environment in environments:
            if isinstance(environment, dict) and name in environment:
                return str(environment[name])
        return written

    text = CONTEXT_VARIABLE.sub(lambda m: value(m.group(1), m.group(0)), text)
    text = SHELL_VARIABLE.sub(
        lambda m: value(next(group for group in m.groups() if group),
                        m.group(0)), text)
    return EXPRESSION.sub(lambda m: expression(m.group(1)), text)


def steps_of(job: dict) -> list[dict]:
    return [step for step in job.get("steps") or [] if isinstance(step, dict)]


def step_text(workflow: dict, job: dict, step: dict, key: str) -> str:
    """What `step` writes under `key`, its variables resolved."""
    return resolved(str(step.get(key) or ""), step.get("env"), job.get("env"),
                    workflow.get("env"))


#: An action, as a step names it before its version.
def uses(step: dict, action: str) -> bool:
    return str(step.get("uses", "")).split("@", 1)[0] == action


CHECKOUT = "actions/checkout"
UPLOAD = "actions/upload-artifact"
DOWNLOAD = "actions/download-artifact"


# --------------------------------------------------------------------------
# The jobs
# --------------------------------------------------------------------------

def share_job(workflow: dict) -> tuple[str, dict]:
    """The key and body of the one job that runs on Windows: the shares."""
    found = [(key, job) for key, job in workflow["jobs"].items()
             if str(job.get("runs-on", "")).startswith("windows")]
    assert len(found) == 1, [key for key, _ in found]
    return found[0]


def needs_of(job: dict) -> list[str]:
    needs = job.get("needs") or []
    return [needs] if isinstance(needs, str) else list(needs)


def verdict_job(workflow: dict) -> dict:
    """The one job that runs after the shares: the verdict."""
    key, _ = share_job(workflow)
    found = [job for job in workflow["jobs"].values() if key in needs_of(job)]
    assert len(found) == 1, f"{len(found)} jobs need the shares"
    return found[0]


def configured_words() -> list[str]:
    return command_words.split(conftest.repository_config()["test_command"])


#: The flag by which an interpreter runs a module as a program.
RUN_A_MODULE = "-m"


def runner_module() -> str:
    """The module the configured test command runs its tests with."""
    words = configured_words()
    return words[words.index(RUN_A_MODULE) + 1]


def suite_step(job: dict) -> dict:
    """The one step of `job` that runs the suite."""
    runner = runner_module()
    found = [step for step in steps_of(job)
             if runner in str(step.get("run") or "").split()]
    assert len(found) == 1, f"{len(found)} steps run the suite"
    return found[0]


def share_words(workflow: dict) -> list[str]:
    """The words of the shares' suite command, its variables resolved."""
    _, job = share_job(workflow)
    step = suite_step(job)
    return command_words.split(step_text(workflow, job, step, "run"),
                               system=WINDOWS)


def after_the_runner(words: list[str]) -> list[str]:
    runner = runner_module()
    return words[words.index(runner) + 1:] if runner in words else []


def values_of(words: list[str], option: str) -> list[str]:
    """Every value `words` hand `option`, as `option value` or
    `option=value`."""
    values = []
    for index, word in enumerate(words):
        if word == option and index + 1 < len(words):
            values.append(words[index + 1])
        elif word.startswith(option + "="):
            values.append(word.split("=", 1)[1])
    return values


def share_dimension(job: dict) -> tuple[str, list[str]] | None:
    """The share job's one matrix dimension and its values, or None where the
    matrix is not one list."""
    matrix = (job.get("strategy") or {}).get("matrix") or {}
    if len(matrix) != 1:
        return None
    (name, values), = matrix.items()
    if not isinstance(values, list):
        return None
    return name, [str(value) for value in values]


def the_share(job: dict) -> str | None:
    """The expression by which a share's steps read its own number."""
    dimension = share_dimension(job)
    return None if dimension is None else expression(f"matrix.{dimension[0]}")


# --------------------------------------------------------------------------
# The checks, each saying what stops the shipped workflow having a property
# --------------------------------------------------------------------------

def python_versions(job: dict) -> list[str]:
    return [str(step["with"]["python-version"]) for step in steps_of(job)
            if isinstance(step.get("with"), dict)
            and "python-version" in step["with"]]


def interpreter_problems(workflow: dict) -> list[str]:
    """What stops the shares running on the interpreter the other jobs set
    up."""
    key, job = share_job(workflow)
    versions = python_versions(job)
    if not versions:
        return ["the shares set up no interpreter"]
    return [f"{other} sets up {python_versions(lines)}, where the shares set "
            f"up {versions}"
            for other, lines in workflow["jobs"].items()
            if other != key and python_versions(lines)
            and python_versions(lines) != versions]


#: pytest's option asking for a report of the slowest tests, which takes the
#: count as `--durations=N` or as the word after it.
DURATIONS = "--durations"

#: The times file the split deals the modules by and writes each test's time
#: to, and its flag asking for that write, as `tests/whole_module_split.py`
#: declares them.
DURATIONS_PATH = whole_module_split.DURATIONS_PATH_OPTION
STORE_DURATIONS = whole_module_split.STORE_DURATIONS_OPTION

#: The split's options that are handed a value: the share count and the
#: share, which the split takes by the names `tests/machine_load.py` reads a
#: share's record by, and the times file.
SPLIT_OPTIONS = (machine_load.SPLIT_COUNT_OPTION,
                 machine_load.SPLIT_GROUP_OPTION, DURATIONS_PATH)

#: What the shares hand pytest that the configured command does not, each
#: with its value: the split's options and the record option.
ADDED_BY_THE_SHARES = (*SPLIT_OPTIONS, machine_load.RECORD_OPTION)


def without(words: list[str], options) -> list[str]:
    """`words` with each of `options` taken out, with the value handed it."""
    kept, handed = [], False
    for word in words:
        if handed:
            handed = False
        elif word in options:
            handed = True
        elif word.split("=", 1)[0] not in options:
            kept.append(word)
    return kept


def positional(words: list[str]) -> list[str]:
    """The words after the runner's module name that are not options."""
    return [word for word in after_the_runner(words) if not word.startswith("-")
            and not word.isdigit() and word != "auto"]


def option_names(words: list[str]) -> set[str]:
    return {word.split("=", 1)[0] for word in after_the_runner(words)
            if word.startswith("-")}


def collection_problems(workflow: dict) -> list[str]:
    """What stops the shares running the tests the configured command runs,
    narrowed by nothing but the split."""
    words = share_words(workflow)
    configured = configured_words()
    problems = []
    tests = positional(without(words, ADDED_BY_THE_SHARES))
    if tests != positional(configured):
        problems.append(f"the shares run {tests}, where the configured "
                        f"command runs {positional(configured)}")
    added = (option_names(words) - option_names(configured)
             - {DURATIONS, STORE_DURATIONS} - set(ADDED_BY_THE_SHARES))
    if added:
        problems.append(f"the shares pass {sorted(added)}, which neither the "
                        f"configured command nor the split passes")
    return problems


#: GitHub's count of the jobs a matrix makes.
JOB_TOTAL = expression("strategy.job-total")


def count_problems(workflow: dict) -> list[str]:
    """What stops the shares being the first through the last of the split
    count, each once, with the count written once."""
    _, job = share_job(workflow)
    problems = []
    dimension = share_dimension(job)
    if dimension is None:
        problems.append("the share job's matrix is not one list of shares, "
                        "so its jobs are not one for each share")
    else:
        shares = dimension[1]
        numbers = sorted(int(share) for share in shares if share.isdigit())
        if len(numbers) != len(shares) or numbers != list(
                range(1, len(shares) + 1)):
            problems.append(f"the shares are {shares}, where a split into "
                            f"{len(shares)} has groups 1 to {len(shares)}, "
                            f"each once")
    count = values_of(share_words(workflow), machine_load.SPLIT_COUNT_OPTION)
    if count != [JOB_TOTAL]:
        problems.append(f"the split count is {count}, where {JOB_TOTAL}, the "
                        f"matrix's own size, writes the number of shares once")
    return problems


def group_problems(workflow: dict) -> list[str]:
    """What stops each share running one command, differing only in its
    group, which is the share's own number."""
    _, job = share_job(workflow)
    share = the_share(job)
    if share is None:
        return ["the share job's matrix has no one list of shares to take a "
                "group from"]
    words = share_words(workflow)
    problems = []
    group = values_of(words, machine_load.SPLIT_GROUP_OPTION)
    if group != [share]:
        problems.append(f"the shares run group {group}, where each share's "
                        f"group is its own number, {share}")
    if " ".join(words).count("matrix.") != 1:
        problems.append("the suite command reads the matrix beyond its group, "
                        "so the shares run different commands")
    return problems


def jobs_of_the_matrix(workflow: dict) -> list[tuple[str, list[str]]]:
    """Each job the share matrix makes, by its share, beside the words of the
    suite command it runs as GitHub renders them for it: the matrix's size in
    place of its count of jobs, and the job's own share in place of the
    matrix's."""
    _, job = share_job(workflow)
    dimension, share = share_dimension(job), the_share(job)
    if dimension is None:
        return []
    shares = dimension[1]
    words = share_words(workflow)
    return [(value, [word.replace(JOB_TOTAL, str(len(shares))).replace(
                share, value) for word in words]) for value in shares]


def _whole_number_handed(words: list[str], option: str
                         ) -> tuple[int | None, str | None]:
    """The whole number `words` hand `option`, None where they hand it none,
    and what is wrong where they hand it something else."""
    handed = values_of(words, option)
    if len(handed) > 1:
        return None, f"it hands {option} more than one value, {handed}"
    if handed and not handed[0].isdigit():
        return None, f"it hands {option} {handed[0]!r}, not a whole number"
    return (int(handed[0]) if handed else None), None


def what_a_job_runs(words: list[str], collected: list[str]
                    ) -> tuple[list[str], str | None]:
    """The tests among `collected` that a share whose suite command is
    `words` runs, by the shipped split, and what stops its split being made
    where something does, in which case it runs none.

    The share count, the share and the times file are read off the command
    and handed to the call by which a share makes its split, the times file
    from the checkout's root, where the step runs, with that root as the
    run's root folder, which is the one a share's pytest settles on for a
    times file inside the checkout. So what is applied is what a share would
    make of them, the split's refusal of a times file naming no test module
    under the root folder among it."""
    shares, wrong = _whole_number_handed(words, machine_load.SPLIT_COUNT_OPTION)
    share, wrong_too = _whole_number_handed(words,
                                            machine_load.SPLIT_GROUP_OPTION)
    paths = values_of(words, DURATIONS_PATH)
    if wrong or wrong_too:
        return [], wrong or wrong_too
    if len(paths) > 1:
        return [], f"it hands {DURATIONS_PATH} more than one file, {paths}"
    try:
        split = whole_module_split.split_made(
            shares, share, HARNESS_ROOT / paths[0] if paths else None,
            HARNESS_ROOT)
    except whole_module_split.Refused as refused:
        return [], str(refused)
    return list(collected) if split is None else split.kept(collected), None


def whole_module_problems(workflow: dict, collected: list[str]) -> list[str]:
    """What stops every test of `collected` running in exactly one of the
    shares the matrix lists, each module's tests in the same one, when each
    share's job runs its suite command through the shipped split; and a share
    dealt nothing, whose run fails for collecting nothing."""
    jobs = jobs_of_the_matrix(workflow)
    if not jobs:
        return ["the share job's matrix is not one list of shares, so which "
                "tests each share runs cannot be worked out"]
    problems = []
    runs_in: dict[str, list[str]] = {nodeid: [] for nodeid in collected}
    for share, words in jobs:
        kept, refused = what_a_job_runs(words, collected)
        if refused:
            problems.append(f"share {share}'s split cannot be made: {refused}")
        elif not kept:
            problems.append(f"share {share} is dealt no test, and a run that "
                            f"collects nothing fails")
        for nodeid in kept:
            runs_in[nodeid].append(share)
    nowhere = sorted(nodeid for nodeid, shares in runs_in.items() if not shares)
    if nowhere:
        problems.append(f"{len(nowhere)} tests run in no share, {nowhere[0]} "
                        f"among them")
    again = sorted(nodeid for nodeid, shares in runs_in.items()
                   if len(shares) > 1)
    if again:
        problems.append(f"{len(again)} tests run in more than one share, "
                        f"{again[0]} in shares {runs_in[again[0]]} among them")
    modules: dict[str, set[str]] = {}
    for nodeid, shares in runs_in.items():
        modules.setdefault(whole_module_split.module_of(nodeid),
                           set()).update(shares)
    divided = sorted(module for module, shares in modules.items()
                     if len(shares) > 1)
    if divided:
        problems.append(f"{len(divided)} modules have tests in more than one "
                        f"share, {divided[0]} in shares "
                        f"{sorted(modules[divided[0]])} among them")
    return problems


#: pytest's option listing the tests a run collects, without running them.
COLLECT_ONLY = "--collect-only"


@pytest.fixture(scope="module")
def configured_collection() -> list[str]:
    """Every test the configured test command collects, collected once, in a
    run of its own, rather than read off this session, whose collection in
    CI is one share's. Its tests are the configured command's, and nothing
    else of that command decides which tests are collected."""
    command = [sys.executable, RUN_A_MODULE, runner_module(),
               *positional(configured_words()), COLLECT_ONLY, "-q",
               "-p", "no:cacheprovider"]
    collection = subprocess.run(command, cwd=HARNESS_ROOT, capture_output=True,
                                text=True)
    printed = collection.stdout + collection.stderr
    assert collection.returncode == 0, printed
    # The node ids are the lines before the first blank one; each names a
    # module the checkout holds, so what was read is the collection rather
    # than whatever the run printed first.
    nodeids = collection.stdout.split("\n\n", 1)[0].splitlines()
    assert nodeids, printed
    assert all((HARNESS_ROOT / whole_module_split.module_of(nodeid)).is_file()
               for nodeid in nodeids), nodeids[:20]
    return nodeids


@functools.cache
def built_collection() -> tuple[str, ...]:
    """A collection the split's controls deal in place of the configured
    command's, so no control collects the suite again: modules of one to
    three tests each, three for every share the shipped matrix lists, so a
    share left out or added is dealt modules a job runs too often or never."""
    _, job = share_job(shipped())
    modules = 3 * len(share_dimension(job)[1])
    return tuple(f"tests/test_built_{module}.py::test_{test}"
                 for module in range(modules) for test in range(1 + module % 3))


def whole_module_problems_over_a_built_collection(workflow: dict) -> list[str]:
    return whole_module_problems(workflow, list(built_collection()))


def condition_problems(workflow: dict) -> list[str]:
    """What stops every share running on every trigger, to its end whatever
    another share's outcome."""
    _, job = share_job(workflow)
    problems = []
    if job.get("if") is not None:
        problems.append(f"the shares run only if {job['if']}")
    fail_fast = (job.get("strategy") or {}).get("fail-fast")
    if str(fail_fast).lower() != "false":
        problems.append(f"fail-fast is {fail_fast}, where GitHub cancels every "
                        f"other share once one fails unless it is false")
    return problems


def unwrapped(value) -> str | None:
    """A job's or a step's value with or without `${{ }}` around it, read as
    the one expression it is, or None where it has none."""
    if value is None:
        return None
    text = str(value).strip()
    whole = EXPRESSION.fullmatch(text)
    return (whole.group(1) if whole else text).strip()


def runs_whatever_came_before(condition) -> bool:
    """Whether a job's or a step's condition is `always()`, which GitHub runs
    whatever the outcome of what came before it."""
    return unwrapped(condition) == "always()"


def verdict_problems(workflow: dict) -> list[str]:
    """What stops the verdict running whatever the shares' outcome."""
    condition = verdict_job(workflow).get("if")
    if runs_whatever_came_before(condition):
        return []
    return [f"the verdict runs only if {condition or 'every share succeeded'}, "
            f"and GitHub reads a check skipped because a share failed as a "
            f"passing one"]


def record_path(workflow: dict) -> str | None:
    """The path the shares' suite command writes its record to."""
    paths = values_of(share_words(workflow), machine_load.RECORD_OPTION)
    return paths[0] if len(paths) == 1 else None


def handing_over(workflow: dict) -> list[dict]:
    """The share job's steps uploading the record its suite writes."""
    _, job = share_job(workflow)
    path = record_path(workflow)
    return [step for step in steps_of(job) if uses(step, UPLOAD)
            and path is not None
            and resolved(str((step.get("with") or {}).get("path") or ""),
                         step.get("env"), job.get("env"),
                         workflow.get("env")) == path]


#: GitHub's number of the attempt a job runs in.
RUN_ATTEMPT = expression("github.run_attempt")

#: The attempts each share's artifact name is rendered for: more than one
#: digit's worth, so a name that runs a share's number and an attempt's
#: together is seen colliding.
ATTEMPTS = range(1, 13)


def artifact_names(workflow: dict) -> dict[tuple[str, int], str]:
    """The name each share's record is handed over under on each attempt
    `ATTEMPTS` names, by share and attempt."""
    _, job = share_job(workflow)
    steps, share = handing_over(workflow), the_share(job)
    if len(steps) != 1 or share is None:
        return {}
    name = resolved(str((steps[0].get("with") or {}).get("name") or ""),
                    steps[0].get("env"), job.get("env"), workflow.get("env"))
    return {(number, attempt): name.replace(share, number).replace(
                RUN_ATTEMPT, str(attempt))
            for number in share_dimension(job)[1] for attempt in ATTEMPTS}


def handing_over_problems(workflow: dict) -> list[str]:
    """What stops every share handing its record over whatever its outcome,
    under a name no other share or attempt uses."""
    if record_path(workflow) is None:
        return [f"the shares' suite command does not hand "
                f"{machine_load.RECORD_OPTION} one path"]
    steps = handing_over(workflow)
    if len(steps) != 1:
        return [f"{len(steps)} steps of the share job upload the record at "
                f"{record_path(workflow)}"]
    problems = []
    if not runs_whatever_came_before(steps[0].get("if")):
        problems.append("the record is handed over only if the share's suite "
                        "passed")
    names = artifact_names(workflow)
    if len(set(names.values())) != len(names):
        problems.append("the record is handed over under one name for two "
                        "shares or two attempts")
    return problems


def judgement() -> str:
    """The judgement, as the verdict names it from the checkout's root."""
    return Path(machine_load.__file__).resolve().relative_to(
        HARNESS_ROOT).as_posix()


def judgement_words(line: str) -> list[str] | None:
    """The words of `line` where it runs the judgement, or None."""
    try:
        words = command_words.split(line, system=POSIX)
    except ValueError:
        return None
    return words if len(words) > 1 and words[1] == judgement() else None


def judgement_lines(workflow: dict, job: dict) -> list[list[str]]:
    """The words of each line of `job` that runs the judgement."""
    return [words for step in steps_of(job)
            for line in step_text(workflow, job, step, "run").splitlines()
            if (words := judgement_words(line))]


def judging_steps(workflow: dict, job: dict) -> list[dict]:
    """The steps of `job` with a line that runs the judgement."""
    return [step for step in steps_of(job)
            if any(judgement_words(line) for line in
                   step_text(workflow, job, step, "run").splitlines())]


def matches(path: str, pattern: str) -> bool:
    """Whether `path` matches the glob `pattern` as a shell expands it: part
    by part, a `*` never crossing a `/`."""
    paths, patterns = path.split("/"), pattern.split("/")
    return len(paths) == len(patterns) and all(
        fnmatch.fnmatchcase(part, glob) for part, glob in zip(paths, patterns))


def landing(workflow: dict) -> dict[tuple[str, int], str]:
    """Where the verdict's downloads put each share's record on each attempt.

    Only a download given this run's id lists every attempt's artifacts. One
    given a pattern puts each artifact it matches in a folder of its own,
    named for the artifact, under its path, unless it merges them into one
    folder, where records of one name overwrite each other; one given a single
    artifact's name puts that artifact's files in its path itself."""
    verdict = verdict_job(workflow)
    record = PurePosixPath(record_path(workflow) or "").name
    found = {}
    for key, artifact in artifact_names(workflow).items():
        for step in steps_of(verdict):
            given = step.get("with") or {}
            if not (uses(step, DOWNLOAD) and given.get("run-id")):
                continue
            folder = str(given.get("path") or ".").rstrip("/")
            if given.get("name"):
                if given["name"] == artifact:
                    found[key] = f"{folder}/{record}"
                    break
            elif (str(given.get("merge-multiple")).lower() != "true"
                    and fnmatch.fnmatchcase(artifact,
                                            str(given.get("pattern") or "*"))):
                found[key] = f"{folder}/{artifact}/{record}"
                break
    return found


def judging_problems(workflow: dict) -> list[str]:
    """What stops the verdict running the judgement `tests/machine_load.py`
    provides over every share's record from every attempt."""
    names = artifact_names(workflow)
    if not names:
        return ["no share's record is handed over to judge"]
    problems = []
    landed = landing(workflow)
    missed = sorted(set(names) - set(landed))
    if missed:
        problems.append(f"the verdict downloads, from every attempt, no "
                        f"record of share {missed[0][0]} on attempt "
                        f"{missed[0][1]}, among others")
    judged = [words[2:] for words in judgement_lines(workflow,
                                                     verdict_job(workflow))]
    if not judged:
        problems.append(f"the verdict does not run {judgement()}")
    unjudged = sorted(key for key, file in landed.items()
                      if not any(matches(file, pattern)
                                 for arguments in judged
                                 for pattern in arguments))
    if judged and unjudged:
        problems.append(f"the judgement is not handed the record of share "
                        f"{unjudged[0][0]} on attempt {unjudged[0][1]}, among "
                        f"others")
    return problems


#: The result GitHub gives a matrix job every one of whose jobs succeeded.
SUCCESS = "success"


def result_problems(workflow: dict) -> list[str]:
    """What stops the verdict failing unless every share passed."""
    key, _ = share_job(workflow)
    verdict = verdict_job(workflow)
    result = expression(f"needs.{key}.result")
    for step in steps_of(verdict):
        text = step_text(workflow, verdict, step, "run")
        if (result in text and SUCCESS in text
                and "needs." not in str(step.get("if") or "")):
            return []
    return [f"no step of the verdict fails on {result} being other than "
            f"{SUCCESS}"]


def shares_result(workflow: dict) -> str:
    """The expression by which the verdict reads the shares' combined result."""
    key, _ = share_job(workflow)
    return expression(f"needs.{key}.result")


def result_steps(workflow: dict) -> list[dict]:
    """The verdict's steps whose env or run reads the shares' combined
    result."""
    verdict, result = verdict_job(workflow), shares_result(workflow)
    return [step for step in steps_of(verdict)
            if result in step_text(workflow, verdict, step, "run")
            or any(result in resolved(str(value))
                   for value in (step.get("env") or {}).values())]


#: The conditions under which a step runs whenever every step before it
#: passed: GitHub's default, written out, and those that run after a failure
#: too. A step with no condition runs under the first.
RUNS_AFTER_A_PASS = ("success()", "always()", "!cancelled()")


def runs_whenever_what_came_before_passed(condition) -> bool:
    return condition is None or unwrapped(condition) in RUNS_AFTER_A_PASS


def may_fail(node: dict) -> bool:
    """Whether a job or a step carries `continue-on-error` set to anything
    but false, under which its failure fails nothing."""
    value = node.get("continue-on-error")
    return value is not None and unwrapped(value).lower() != "false"


#: The steps whose failure decides the Windows result, by what each does.
SUITE_STEP = "the shares' suite step"
JUDGEMENT_STEP = "the judgement's step"
RESULT_STEP = "the step reading the shares' result"


def deciding_steps(workflow: dict) -> dict[str, list[dict]]:
    """Each of the steps whose failure decides the Windows result, found as
    the checks above find it."""
    verdict = verdict_job(workflow)
    return {SUITE_STEP: [suite_step(share_job(workflow)[1])],
            JUDGEMENT_STEP: judging_steps(workflow, verdict),
            RESULT_STEP: result_steps(workflow)}


def swallowed_failure_problems(workflow: dict) -> list[str]:
    """What lets a failure of the shares' suite, of the judgement or of the
    step reading the shares' result leave its job, and so the Windows check,
    passing. Every other step may still carry on past an error."""
    problems = []
    for which, steps in deciding_steps(workflow).items():
        if not steps:
            problems.append(f"no step is {which}, to be seen failing its job")
        for step in steps:
            if may_fail(step):
                problems.append(f"{which} carries continue-on-error: "
                                f"{step['continue-on-error']}, so its failure "
                                f"fails nothing")
            if not runs_whenever_what_came_before_passed(step.get("if")):
                problems.append(f"{which} runs only if {step['if']}, so it is "
                                f"passed over where every step before it "
                                f"passed")
    for which, job in (("the share job", share_job(workflow)[1]),
                       ("the verdict", verdict_job(workflow))):
        if may_fail(job):
            problems.append(f"{which} carries continue-on-error: "
                            f"{job['continue-on-error']}, so its failure fails "
                            f"nothing")
    return problems


def judgement_argument_problems(workflow: dict) -> list[str]:
    """What lets the line that runs the judgement go on past it, into
    something that can swallow its exit: a word it hands the judgement that is
    not a pattern matching a share's record where the verdict's downloads put
    it."""
    lines = judgement_lines(workflow, verdict_job(workflow))
    if not lines:
        return [f"the verdict does not run {judgement()}"]
    landed = list(landing(workflow).values())
    problems = []
    for words in lines:
        if not words[2:]:
            problems.append(f"{judgement()} is handed nothing to judge")
        problems += [f"the judgement's line hands {judgement()} {word!r}, which "
                     f"matches no share's record"
                     for word in words[2:]
                     if not any(matches(file, word) for file in landed)]
    return problems


#: Each result GitHub gives a job that a later job needs, beside whether the
#: verdict passes on it.
NEEDED_RESULTS = {SUCCESS: True, "failure": False, "cancelled": False,
                  "skipped": False}


def result_exit_problems(workflow: dict) -> list[str]:
    """What stops each step reading the shares' result exiting zero for
    success and non-zero for every other result, run as a script.

    Its own run text, unresolved, is written to a file of its own with the
    line endings it has, since Git's `sh` on Windows reads a carriage return
    as part of a word, and started through the suite's POSIX shell, once for
    each result: bound through each variable the step's or its job's env
    binds to the shares' result, and put in place of the expression where
    the text writes it itself."""
    steps = result_steps(workflow)
    if not steps:
        return ["no step of the verdict reads the shares' result, to be run"]
    verdict, result = verdict_job(workflow), shares_result(workflow)
    problems = []
    with tempfile.TemporaryDirectory() as scratch:
        for index, step in enumerate(steps):
            environment = {**(verdict.get("env") or {}),
                           **(step.get("env") or {})}
            bound = [name for name, value in environment.items()
                     if resolved(str(value)) == result]
            for outcome, passes in NEEDED_RESULTS.items():
                text = EXPRESSION.sub(
                    lambda m: outcome if expression(m.group(1)) == result
                    else m.group(0), str(step.get("run") or ""))
                script = Path(scratch) / f"result-step-{index}-{outcome}.sh"
                script.write_bytes(text.encode("utf-8"))
                ran = subprocess.run(
                    conftest.shell_argv(script),
                    env={**os.environ, **{name: outcome for name in bound}},
                    capture_output=True, text=True)
                if (ran.returncode == 0) != passes:
                    problems.append(
                        f"{step.get('name') or 'the result step'} exits "
                        f"{ran.returncode} where the shares' result is "
                        f"{outcome}: {(ran.stdout + ran.stderr).strip()}")
    return problems


#: The entry point that looks up and records a trusted pass: the tracker
#: adapter's lookup and pass jobs, run by CI from a checkout of the harness.
PASS_ENTRY_POINT = HARNESS_ROOT / "scripts" / "l5-tracker"


def recorded_pass_script() -> str:
    """The script that looks up and records a trusted pass, as a workflow step
    names it: its path from the repository's root."""
    assert PASS_ENTRY_POINT.is_file(), PASS_ENTRY_POINT
    return PASS_ENTRY_POINT.relative_to(HARNESS_ROOT).as_posix()


def pass_problems(workflow: dict) -> list[str]:
    """What has the shares or the verdict look up or record a trusted pass."""
    script = recorded_pass_script()
    return [f"{script}, which looks up and records a trusted pass, is named "
            f"in {which}"
            for which, job in (("the shares", share_job(workflow)[1]),
                               ("the verdict", verdict_job(workflow)))
            if any(script in text for text in strings_in(job))]


# --------------------------------------------------------------------------
# The shipped workflow has each property
# --------------------------------------------------------------------------

def test_the_reader_finds_every_job_its_runner_the_shares_and_the_verdict():
    workflow = shipped()
    assert workflow["jobs"]
    assert all(job.get("runs-on") for job in workflow["jobs"].values())
    share_job(workflow)
    verdict_job(workflow)


def test_the_shares_run_on_windows_on_the_interpreter_the_other_jobs_set_up():
    assert interpreter_problems(shipped()) == []


def test_the_shares_run_the_configured_tests_narrowed_only_by_the_split():
    assert collection_problems(shipped()) == []


def test_the_shares_are_every_group_of_a_split_count_written_once():
    assert count_problems(shipped()) == []


def test_each_share_runs_one_command_differing_only_in_its_group():
    assert group_problems(shipped()) == []


def test_every_collected_test_runs_in_exactly_one_share_with_its_module_whole(
        configured_collection):
    assert whole_module_problems(shipped(), configured_collection) == []


def test_every_share_runs_on_every_trigger_and_none_cancels_another():
    assert condition_problems(shipped()) == []


def test_the_verdict_runs_whatever_the_shares_outcome():
    assert verdict_problems(shipped()) == []


def test_every_share_hands_its_record_over_whatever_its_outcome():
    assert handing_over_problems(shipped()) == []


def test_the_verdict_judges_every_shares_record_by_the_suites_own_judgement():
    assert judging_problems(shipped()) == []


def test_the_verdict_fails_unless_every_share_passed():
    assert result_problems(shipped()) == []


def test_the_step_reading_the_shares_result_fails_for_every_result_but_success():
    assert result_exit_problems(shipped()) == []


def test_a_failure_of_the_shares_suite_the_judgement_or_the_result_fails_its_job():
    assert swallowed_failure_problems(shipped()) == []


def test_the_judgement_is_handed_nothing_but_the_shares_records():
    assert judgement_argument_problems(shipped()) == []


def test_neither_the_shares_nor_the_verdict_looks_for_a_pass_or_records_one():
    assert pass_problems(shipped()) == []


def reports_slowest_tests(words: list[str]) -> bool:
    """Whether a suite command's words ask pytest for its slowest tests, at
    any count."""
    for index, word in enumerate(words):
        if re.fullmatch(re.escape(DURATIONS) + r"=\d+", word):
            return True
        if word == DURATIONS and index + 1 < len(words) \
                and words[index + 1].isdigit():
            return True
    return False


def test_the_shares_report_their_slowest_tests():
    """Whatever count they name: the count is the job's to choose."""
    words = share_words(shipped())
    assert reports_slowest_tests(words), words


def test_the_shares_let_git_accept_long_paths_before_they_check_out():
    steps = steps_of(share_job(shipped())[1])
    checkout = next(index for index, step in enumerate(steps)
                    if uses(step, CHECKOUT))
    before = " ".join(str(step.get("run") or "") for step in steps[:checkout])
    assert re.search(r"git config\b.*\bcore\.longpaths\s+true", before), before


# --------------------------------------------------------------------------
# Each check reports a copy of the workflow with its property taken away
# --------------------------------------------------------------------------

def _shares(workflow: dict) -> dict:
    return share_job(workflow)[1]


def _changed_suite(workflow: dict, change) -> None:
    step = suite_step(_shares(workflow))
    before = str(step["run"])
    step["run"] = change(before)
    assert step["run"] != before, "the copy was not changed"


def _option_value_replaced(workflow: dict, option: str, value: str) -> None:
    _changed_suite(workflow, lambda run: re.sub(
        re.escape(option) + r"(=|\s+)\S+", f"{option} {value}", run, count=1))


def _another_interpreter(workflow: dict) -> None:
    for step in steps_of(_shares(workflow)):
        if isinstance(step.get("with"), dict) and "python-version" in step["with"]:
            step["with"]["python-version"] = f"not {step['with']['python-version']}"


def _a_path_beside_the_tests(workflow: dict) -> None:
    runner = runner_module()
    _changed_suite(workflow, lambda run: run.replace(
        f" {runner} ", f" {runner} somewhere_else ", 1))


def _a_narrowing_option(workflow: dict) -> None:
    # A flag handed no value, so the tests the shares name are unchanged and
    # only the options the shares pass say what narrows them.
    _changed_suite(workflow, lambda run: run.rstrip() + " --last-failed")


def _the_count_typed(workflow: dict) -> None:
    _option_value_replaced(workflow, machine_load.SPLIT_COUNT_OPTION,
                           str(len(share_dimension(_shares(workflow))[1])))


def _a_share_listed_twice(workflow: dict) -> None:
    matrix = _shares(workflow)["strategy"]["matrix"]
    name, values = share_dimension(_shares(workflow))
    matrix[name] = [*values, values[0]]


def _a_second_dimension(workflow: dict) -> None:
    _shares(workflow)["strategy"]["matrix"]["another"] = ["a", "b"]


def _the_group_typed(workflow: dict) -> None:
    _option_value_replaced(workflow, machine_load.SPLIT_GROUP_OPTION, "1")


def _a_count_beyond_the_matrix(workflow: dict) -> None:
    _option_value_replaced(workflow, machine_load.SPLIT_COUNT_OPTION,
                           str(len(share_dimension(_shares(workflow))[1]) + 1))


def _options_taken_out(*options: str):
    def take_away(workflow: dict) -> None:
        for option in options:
            _changed_suite(workflow, lambda run, option=option: re.sub(
                re.escape(option) + r"(=|\s+)\S+", "", run))
    return take_away


def _a_times_file_not_there(workflow: dict) -> None:
    _option_value_replaced(workflow, DURATIONS_PATH,
                           "a-times-file-nothing-wrote.json")


@functools.cache
def _a_folder_kept_for_the_session() -> tempfile.TemporaryDirectory:
    """A temporary directory made once and kept until the session ends, as
    long as this cache holds it."""
    return tempfile.TemporaryDirectory()


def _a_times_file_naming_no_module(workflow: dict) -> None:
    # A times file every share refuses at configuration, since it names no
    # test module of the checkout, while a split that took it without the
    # root folder would read it and deal by count.
    times = Path(_a_folder_kept_for_the_session().name) / "times.json"
    times.write_text("{}\n", encoding="utf-8")
    # One word as the share's command is split, in forward-slash form, since
    # the replacement reads a Windows path's backslashes as escapes.
    _option_value_replaced(workflow, DURATIONS_PATH, command_words.join(
        [times.as_posix()], system=WINDOWS))


def _the_matrix_read_beyond_the_group(workflow: dict) -> None:
    share = the_share(_shares(workflow))
    _changed_suite(workflow, lambda run: run.rstrip()
                   + f" {DURATIONS}={share}")


def _a_condition_on_the_shares(workflow: dict) -> None:
    _shares(workflow)["if"] = "github.event_name == 'push'"


def _fail_fast_on(workflow: dict) -> None:
    _shares(workflow)["strategy"]["fail-fast"] = "true"


def _fail_fast_at_its_default(workflow: dict) -> None:
    del _shares(workflow)["strategy"]["fail-fast"]


def _the_verdict_unconditioned(workflow: dict) -> None:
    del verdict_job(workflow)["if"]


def _the_verdict_on_success(workflow: dict) -> None:
    verdict_job(workflow)["if"] = "success()"


def _no_record_option(workflow: dict) -> None:
    _changed_suite(workflow, lambda run: re.sub(
        re.escape(machine_load.RECORD_OPTION) + r"(=|\s+)\S+", "", run))


def _handed_over_only_on_success(workflow: dict) -> None:
    del handing_over(workflow)[0]["if"]


def _uploaded_from_elsewhere(workflow: dict) -> None:
    handing_over(workflow)[0]["with"]["path"] = "elsewhere.json"


def _a_name_without(workflow: dict, reads) -> None:
    given = handing_over(workflow)[0]["with"]
    before = str(given["name"])
    given["name"] = EXPRESSION.sub(
        lambda m: "" if reads(expression(m.group(1))) else m.group(0), before)
    assert given["name"] != before, "the copy was not changed"


def _a_name_without_the_attempt(workflow: dict) -> None:
    _a_name_without(workflow, lambda read: read == RUN_ATTEMPT)


def _a_name_without_the_share(workflow: dict) -> None:
    share = the_share(_shares(workflow))
    _a_name_without(workflow, lambda read: read == share)


def _downloads(workflow: dict) -> list[dict]:
    return [step for step in steps_of(verdict_job(workflow))
            if uses(step, DOWNLOAD)]


def _one_shares_download(workflow: dict) -> None:
    first = next(iter(artifact_names(workflow).values()))
    for step in _downloads(workflow):
        step["with"].pop("name", None)
        step["with"]["pattern"] = first


def _this_attempts_download_only(workflow: dict) -> None:
    for step in _downloads(workflow):
        step["with"].pop("run-id", None)


def _downloads_merged(workflow: dict) -> None:
    for step in _downloads(workflow):
        step["with"]["merge-multiple"] = "true"


def _one_shares_judgement(workflow: dict) -> None:
    first = next(iter(landing(workflow).values()))
    for step in steps_of(verdict_job(workflow)):
        lines = str(step.get("run") or "").splitlines()
        if not any(judgement() in line.split() for line in lines):
            continue
        step["run"] = "\n".join(
            line.split(judgement())[0] + f"{judgement()} {first}"
            if judgement() in line.split() else line
            for line in lines) + "\n"


def _another_judgement(workflow: dict) -> None:
    for step in steps_of(verdict_job(workflow)):
        if judgement() in str(step.get("run") or ""):
            step["run"] = str(step["run"]).replace(judgement(),
                                                   "tests/another_judgement.py")


def _the_result_unread(workflow: dict) -> None:
    key, _ = share_job(workflow)
    verdict = verdict_job(workflow)
    result = expression(f"needs.{key}.result")
    verdict["steps"] = [step for step in steps_of(verdict)
                        if result not in step_text(workflow, verdict, step, "run")]


def _the_deciding_step(workflow: dict, which: str) -> dict:
    steps = deciding_steps(workflow)[which]
    assert len(steps) == 1, f"{len(steps)} steps are {which}"
    return steps[0]


def _set_on_a_step(which: str, key: str, value: str):
    def take_away(workflow: dict) -> None:
        _the_deciding_step(workflow, which)[key] = value
    return take_away


def _set_on_a_job(job, key: str, value: str):
    def take_away(workflow: dict) -> None:
        job(workflow)[key] = value
    return take_away


def _the_judgements_exit_swallowed(workflow: dict) -> None:
    step = _the_deciding_step(workflow, JUDGEMENT_STEP)
    before = str(step["run"])
    step["run"] = "\n".join(line + " || true" if judgement_words(line)
                            else line for line in before.splitlines()) + "\n"
    assert step["run"] != before, "the copy was not changed"


def _a_failed_share_passed(workflow: dict) -> None:
    step = _the_deciding_step(workflow, RESULT_STEP)
    before = str(step["run"])
    step["run"] = re.sub(r"\bexit\s+[1-9][0-9]*", "exit 0", before)
    assert step["run"] != before, "the copy was not changed"


def _the_pass_scripts_steps(workflow: dict) -> list[dict]:
    script = recorded_pass_script()
    found = [step for job in workflow["jobs"].values() for step in steps_of(job)
             if any(script in text for text in strings_in(step))]
    assert found, "no job's step names the pass script to copy"
    return found


def _a_pass_looked_up_by_a_share(workflow: dict) -> None:
    _shares(workflow)["steps"] += _the_pass_scripts_steps(workflow)


def _a_pass_recorded_by_the_verdict(workflow: dict) -> None:
    verdict_job(workflow)["steps"] += _the_pass_scripts_steps(workflow)


#: Each check, beside a change to a copy of the workflow that takes away the
#: property it holds.
TAKEN_AWAY = {
    "the shares on an interpreter of their own":
        (interpreter_problems, _another_interpreter),
    "a path beside the configured tests":
        (collection_problems, _a_path_beside_the_tests),
    "an option narrowing what the shares collect":
        (collection_problems, _a_narrowing_option),
    "the split count typed beside the matrix":
        (count_problems, _the_count_typed),
    "a share listed twice": (count_problems, _a_share_listed_twice),
    "a second dimension in the matrix": (count_problems, _a_second_dimension),
    "every share told one group": (group_problems, _the_group_typed),
    "the matrix read beyond the group":
        (group_problems, _the_matrix_read_beyond_the_group),
    "a share listed twice, so its modules run twice and the last share's in "
    "none":
        (whole_module_problems_over_a_built_collection, _a_share_listed_twice),
    "every share told one group, so its modules run in every share":
        (whole_module_problems_over_a_built_collection, _the_group_typed),
    "a split count beyond the shares the matrix lists":
        (whole_module_problems_over_a_built_collection,
         _a_count_beyond_the_matrix),
    "the shares split by nothing, so each runs every test":
        (whole_module_problems_over_a_built_collection,
         _options_taken_out(machine_load.SPLIT_COUNT_OPTION,
                            machine_load.SPLIT_GROUP_OPTION)),
    "the shares given no times file to deal by":
        (whole_module_problems_over_a_built_collection,
         _options_taken_out(DURATIONS_PATH)),
    "the shares given a times file that is not there":
        (whole_module_problems_over_a_built_collection,
         _a_times_file_not_there),
    "the shares given a times file naming no test module of the checkout":
        (whole_module_problems_over_a_built_collection,
         _a_times_file_naming_no_module),
    "a condition on the shares":
        (condition_problems, _a_condition_on_the_shares),
    "fail-fast on": (condition_problems, _fail_fast_on),
    "fail-fast left at its default":
        (condition_problems, _fail_fast_at_its_default),
    "the verdict at GitHub's default condition":
        (verdict_problems, _the_verdict_unconditioned),
    "the verdict run only on success":
        (verdict_problems, _the_verdict_on_success),
    "no record option": (handing_over_problems, _no_record_option),
    "the record handed over only when the suite passed":
        (handing_over_problems, _handed_over_only_on_success),
    "the record uploaded from another path":
        (handing_over_problems, _uploaded_from_elsewhere),
    "the record's name without the attempt":
        (handing_over_problems, _a_name_without_the_attempt),
    "the record's name without the share":
        (handing_over_problems, _a_name_without_the_share),
    "a download of one share's record":
        (judging_problems, _one_shares_download),
    "a download of this attempt's records only":
        (judging_problems, _this_attempts_download_only),
    "the downloads merged into one folder":
        (judging_problems, _downloads_merged),
    "the judgement handed one share's record":
        (judging_problems, _one_shares_judgement),
    "a judgement other than the suite's":
        (judging_problems, _another_judgement),
    "the shares' result unread": (result_problems, _the_result_unread),
    "the shares' suite step allowed to fail":
        (swallowed_failure_problems,
         _set_on_a_step(SUITE_STEP, "continue-on-error", "true")),
    "the judgement's step allowed to fail":
        (swallowed_failure_problems,
         _set_on_a_step(JUDGEMENT_STEP, "continue-on-error", "true")),
    "the result step allowed to fail":
        (swallowed_failure_problems,
         _set_on_a_step(RESULT_STEP, "continue-on-error", "true")),
    "the share job allowed to fail":
        (swallowed_failure_problems,
         _set_on_a_job(_shares, "continue-on-error", "true")),
    "the verdict allowed to fail":
        (swallowed_failure_problems,
         _set_on_a_job(verdict_job, "continue-on-error", "true")),
    "the shares' suite step never run":
        (swallowed_failure_problems, _set_on_a_step(SUITE_STEP, "if", "false")),
    "the judgement's step never run":
        (swallowed_failure_problems,
         _set_on_a_step(JUDGEMENT_STEP, "if", "false")),
    "the result step never run":
        (swallowed_failure_problems, _set_on_a_step(RESULT_STEP, "if", "false")),
    "the result step run only on a failure":
        (swallowed_failure_problems,
         _set_on_a_step(RESULT_STEP, "if", "${{ failure() }}")),
    "the judgement's exit swallowed":
        (judgement_argument_problems, _the_judgements_exit_swallowed),
    "the result step passing a failed share":
        (result_exit_problems, _a_failed_share_passed),
    "a pass looked up by the shares":
        (pass_problems, _a_pass_looked_up_by_a_share),
    "a pass recorded by the verdict":
        (pass_problems, _a_pass_recorded_by_the_verdict),
}


@pytest.mark.parametrize("taken_away", sorted(TAKEN_AWAY))
def test_each_check_reports_the_workflow_with_its_property_taken_away(
        taken_away):
    check, take_away = TAKEN_AWAY[taken_away]
    workflow = shipped()
    assert check(workflow) == [], "the shipped workflow lacks the property"
    take_away(workflow)
    assert check(workflow), taken_away
