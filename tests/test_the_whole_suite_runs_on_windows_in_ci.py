"""CI runs the whole suite on Windows, on every pull request and push to main,
on the oldest interpreter the project supports, trusting no pass recorded
elsewhere and recording none.

The harness's clean-clone check runs on the developer's machine, and a pass
made there says nothing about Windows, so the Windows job never looks for a
trusted pass and never writes one. It runs the suite every time, on the same
interpreter the other job runs, against the same tests the configured test
command names, with git told to accept long paths, which a Windows checkout of
this repository's deepest fixtures needs, and with pytest asked to report the
suite's slowest tests, so a slow Windows run says where its time went; the
check of that report accepts whatever count the command names.

The subject is the shipped workflow, `.github/workflows/tests.yml`, read as
text: each job is the block under its key in `jobs:`. Every expectation is
derived — the interpreter from the other job, the tests from the configured
test command, the record step from the configured pass command — so the job
is held to agreeing with them rather than to a copy. The configured commands
are split by `command_words`, the rule the harness splits them by, and a run
line by the same rule, so the two are compared word for word.
"""
from __future__ import annotations

import re
from pathlib import Path

import command_words
import conftest

HARNESS_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = HARNESS_ROOT / ".github" / "workflows" / "tests.yml"

JOB_KEY = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
SETTING = re.compile(r"^\s*-?\s*([A-Za-z_-]+):\s*(.*?)\s*$")


def jobs(text: str) -> dict[str, list[str]]:
    """Each job's lines, by its key, from a workflow's `jobs:` section."""
    found: dict[str, list[str]] = {}
    inside, current = False, None
    for line in text.splitlines():
        if line.startswith("jobs:"):
            inside = True
            continue
        if not inside:
            continue
        if line and not line.startswith(" ") and not line.startswith("#"):
            break
        key = JOB_KEY.match(line)
        if key:
            current = key.group(1)
            found[current] = []
        elif current is not None and not line.lstrip().startswith("#"):
            found[current].append(line)
    return found


def setting(lines: list[str], name: str) -> list[str]:
    """Every value written for `name` in a job's lines, quotes taken off."""
    values = []
    for line in lines:
        match = SETTING.match(line)
        if match and match.group(1) == name:
            values.append(match.group(2).strip("'\""))
    return values


def job_level(lines: list[str], name: str) -> list[str]:
    """Values written for `name` as a key of the job itself, not of a step."""
    return [line.split(":", 1)[1].strip() for line in lines
            if line.startswith(f"    {name}:")]


def positional(words: list[str]) -> list[str]:
    """The words after the runner's module name that are not options."""
    after = words[words.index("pytest") + 1:]
    return [word for word in after if not word.startswith("-")
            and not word.isdigit() and word != "auto"]


def windows_jobs(text: str) -> dict[str, list[str]]:
    return {name: lines for name, lines in jobs(text).items()
            if any(value.startswith("windows") for value in setting(lines, "runs-on"))}


def the_windows_job() -> list[str]:
    found = windows_jobs(WORKFLOW.read_text(encoding="utf-8"))
    assert len(found) == 1, sorted(found)
    return next(iter(found.values()))


def other_jobs() -> list[list[str]]:
    text = WORKFLOW.read_text(encoding="utf-8")
    windows = windows_jobs(text)
    return [lines for name, lines in jobs(text).items() if name not in windows]


def test_the_reader_finds_every_job_and_its_runner():
    every = jobs(WORKFLOW.read_text(encoding="utf-8"))
    assert len(every) >= 2
    assert all(setting(lines, "runs-on") for lines in every.values())


def test_a_job_runs_on_windows_on_the_interpreter_the_other_job_runs():
    versions = setting(the_windows_job(), "python-version")
    assert versions
    for lines in other_jobs():
        assert setting(lines, "python-version") == versions


def test_the_windows_job_runs_on_every_trigger_the_workflow_declares():
    # No condition on the job itself, so every pull request and every push to
    # main that starts the workflow starts it.
    assert job_level(the_windows_job(), "if") == []


def suite_runs(lines: list[str]) -> list[str]:
    """The run lines of a job that start the suite."""
    return [value for value in setting(lines, "run") if "pytest" in value]


def test_the_windows_job_runs_the_tests_the_configured_command_runs():
    configured = command_words.split(conftest.repository_config()["test_command"])
    runs = suite_runs(the_windows_job())
    assert runs, "the Windows job runs no suite"
    for command in runs:
        assert positional(command_words.split(command)) == positional(configured), command


#: pytest's option asking for a report of the slowest tests, which takes the
#: count as `--durations=N` or as the word after it.
DURATIONS = "--durations"


def reports_slowest_tests(words: list[str]) -> bool:
    """Whether a suite command's words ask pytest for its slowest tests, at any count."""
    for index, word in enumerate(words):
        if re.fullmatch(re.escape(DURATIONS) + r"=\d+", word):
            return True
        if word == DURATIONS and index + 1 < len(words) and words[index + 1].isdigit():
            return True
    return False


def test_the_windows_job_reports_its_slowest_tests():
    """Whatever count it names: the count is the job's to choose."""
    runs = suite_runs(the_windows_job())
    assert runs, "the Windows job runs no suite"
    for command in runs:
        assert reports_slowest_tests(command_words.split(command)), command


def recorded_pass_script() -> str:
    """The script the configured pass command names, which looks up and records."""
    return command_words.split(conftest.repository_config()["suite_pass_command"])[0]


def test_the_windows_job_neither_looks_for_a_pass_nor_records_one():
    script = recorded_pass_script()
    assert not [line for line in the_windows_job() if script in line]
    # The control: the other job does both through that script, so the reader
    # would see a step naming it.
    assert any(script in line for lines in other_jobs() for line in lines)


def test_the_windows_job_lets_git_accept_long_paths_before_it_checks_out():
    lines = the_windows_job()
    checkout = next(index for index, line in enumerate(lines)
                    if "actions/checkout" in line)
    before = " ".join(lines[:checkout])
    assert re.search(r"git config\b.*\bcore\.longpaths\s+true", before), before
