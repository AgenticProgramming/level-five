"""story-290 validation: `scripts/l5-tracker` answers as the tracker adapter's
`lookup` and `pass` jobs, and CI asks the tracker through it.

A repository's CI looks for a pass of the tree it is about to test, and records
its own, without any program but the harness's: `scripts/l5-tracker` is the one
entry point it runs, and it hands each question to the adapter the repository's
configuration names. This module runs it as a process, from inside a target
whose configuration it writes, against the suite's fake tracker, and reaches no
network.

What it holds:

  * `pass` records one success status naming the tree, on the commit and in the
    repository it is handed, and exits zero;
  * `lookup` prints the trusted pass it found as one JSON document and exits
    zero where a trusted pass names the tree, giving the answer the adapter's
    own lookup job gives the same question, and exits non-zero saying why on
    stderr where none does;
  * it refuses, asking the fake nothing and running no configured command,
    where the configuration names no adapter and where it names an adapter
    beside a command key, and the refusal names the key;
  * it refuses a job it has no such job for through its usage;
  * the shipped CI workflow looks a pass up and records one by running it, for
    the jobs it answers to and with flags it accepts, and runs no `jq`;
  * through the GitLab adapter, against the suite's fake `glab`, `pass`
    records a success status in the project `--repo` names, a nested group's
    included, on the host `--host` names, and `lookup` prints the trusted pass
    the adapter's own lookup answers, or exits non-zero saying why;
  * its refusal of a configuration naming no adapter names every adapter the
    tracker seam ships, and a GitLab block with a value outside a setting's
    choices is refused naming the setting, asking `glab` nothing; and
  * the GitLab CI job the README gives asks it only for jobs it answers to,
    with flags it accepts.

The jobs are named by the tracker seam and the keys by the seam's own table
rather than written here. Every absence asserted is shown able to fail: "the
fake was asked nothing" sits beside the same question under a configuration
naming the adapter, which asks it; "no configured command ran" sits beside the
same command run through the seam, which leaves its mark; and "the workflow
runs no `jq`" sits beside the same scan of a workflow with `jq` put back.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import github_tracker
import gitlab_tracker
import harness_config
import tracker
import tracker_jobs

REPO_ROOT = Path(github_tracker.__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "l5-tracker"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "tests.yml"
README = REPO_ROOT / "README.md"

#: A hang limit for one entry point started as a process, never a measure of
#: how long it takes.
HANG_LIMIT_SECONDS = 120

REPOSITORY = "acme/widgets"
OWNER = REPOSITORY.split("/")[0]
COMMIT = "c0ffee" * 6 + "c0ff"
ANOTHER_COMMIT = "decade" * 6 + "deca"
TREE = "7ee5" * 10
ANOTHER_TREE = "b0b5" * 10
RUNNER_VERSION = "xyzzy-runner 9.8.7"
VERSION_PREFIX = "xyzzy-runner 9.8."
ANOTHER_PREFIX = "xyzzy-runner 9.9."
NO_SUCH_JOB = "xyzzy-not-a-job"


# --------------------------------------------------------------------------
# A target, and the entry point run in it
# --------------------------------------------------------------------------


def a_target(tmp_path: Path, configuration: str) -> Path:
    """A directory whose `.harness/config.yaml` holds `configuration`."""
    root = tmp_path / "target"
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(configuration, encoding="utf-8")
    return root


def run_l5_tracker(root: Path, environment: dict,
                   *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        capture_output=True, text=True, encoding="utf-8",
        timeout=HANG_LIMIT_SECONDS, cwd=root, env=environment)


def pass_arguments(*, commit: str = COMMIT, tree: str = TREE,
                   version: str = RUNNER_VERSION,
                   repo: str = REPOSITORY) -> list[str]:
    return [tracker.PASS, "--commit", commit, "--tree", tree,
            "--runner-version", version, "--repo", repo]


def lookup_arguments(*, commits=(COMMIT,), tree: str = TREE,
                     prefix: str | None = VERSION_PREFIX,
                     repo: str = REPOSITORY) -> list[str]:
    asked = [tracker.LOOKUP, "--repo", repo, "--tree", tree]
    if prefix is not None:
        asked += ["--version-prefix", prefix]
    for commit in commits:
        asked += ["--commit", commit]
    return asked


def the_adapters_lookup(environment: dict, *, commits=(COMMIT,), tree: str = TREE,
                        prefix: str | None = VERSION_PREFIX) -> conftest.TrackerRun:
    """What the adapter's own lookup job answers the question the flags ask."""
    asked = {"repo": REPOSITORY, "tree": tree, "commits": list(commits)}
    if prefix is not None:
        asked["version_prefix"] = prefix
    return conftest.run_tracker_job(tracker.LOOKUP, asked,
                                    conftest.tracker_settings(), environment)


def with_a_recorded_pass(tmp_path: Path) -> tuple[Path, dict, Path]:
    """A target naming the adapter, a fake tracker, and one pass recorded
    through `l5-tracker pass` as the repository's owner."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())
    posted = run_l5_tracker(
        root, {**environment, conftest.TRACKER_POSTS_AS_VARIABLE: OWNER},
        *pass_arguments())
    assert posted.returncode == 0, posted.stderr
    return root, environment, ledger


def statuses(ledger: Path) -> list[dict]:
    return conftest.tracker_ledger(ledger)["statuses"].get(
        REPOSITORY, {}).get(COMMIT, [])


# --------------------------------------------------------------------------
# pass
# --------------------------------------------------------------------------


def test_pass_records_one_success_status_naming_the_tree_and_exits_zero(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())

    posted = run_l5_tracker(
        root, {**environment, conftest.TRACKER_POSTS_AS_VARIABLE: OWNER},
        *pass_arguments())

    assert posted.returncode == 0, posted.stderr
    [status] = statuses(ledger)
    assert status["state"] == "success"
    assert status["context"] == github_tracker.PASS_CONTEXT
    assert TREE in status["description"]
    assert RUNNER_VERSION in status["description"]
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]


def test_pass_on_a_status_the_tracker_refuses_exits_non_zero_saying_why(tmp_path):
    """The control for a pass that exits zero is the test above, which records
    one."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())

    refused = run_l5_tracker(
        root, {**environment,
               conftest.TRACKER_FAIL_VARIABLE: conftest.STATUS_CREATE_CALL},
        *pass_arguments())

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert statuses(ledger) == []


def test_pass_posts_on_the_host_it_is_given(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())
    host = "git.example.invalid"

    posted = run_l5_tracker(root, environment, *pass_arguments(), "--host", host)

    assert posted.returncode == 0, posted.stderr
    [call] = conftest.tracker_ledger(ledger)["status_calls"]
    assert call["host"] == host


# --------------------------------------------------------------------------
# lookup
# --------------------------------------------------------------------------


def test_lookup_prints_the_trusted_pass_as_one_document_and_exits_zero(tmp_path):
    root, environment, _ledger = with_a_recorded_pass(tmp_path)

    found = run_l5_tracker(root, environment, *lookup_arguments())

    assert found.returncode == 0, found.stderr
    assert len(found.stdout.strip().splitlines()) == 1, found.stdout
    named = json.loads(found.stdout)
    assert named["commit"] == COMMIT
    assert named["creator"] == OWNER
    assert TREE in named["description"]
    adapters_answer = the_adapters_lookup(environment)
    assert adapters_answer.returncode == 0
    assert json.loads(adapters_answer.stdout) == named


def test_lookup_asks_every_commit_it_is_given(tmp_path):
    root, environment, _ledger = with_a_recorded_pass(tmp_path)
    commits = (ANOTHER_COMMIT, COMMIT)

    found = run_l5_tracker(root, environment, *lookup_arguments(commits=commits))

    assert found.returncode == 0, found.stderr
    assert json.loads(found.stdout)["commit"] == COMMIT
    assert json.loads(found.stdout) == json.loads(
        the_adapters_lookup(environment, commits=commits).stdout)


@pytest.mark.parametrize("asked", [
    pytest.param({"tree": ANOTHER_TREE}, id="another-tree"),
    pytest.param({"prefix": ANOTHER_PREFIX}, id="another-version-line"),
    pytest.param({"commits": (ANOTHER_COMMIT,)}, id="another-commit"),
])
def test_lookup_exits_non_zero_saying_why_where_no_trusted_pass_names_the_question(
        asked, tmp_path):
    """The control for each case is the question with nothing changed, which
    the test above shows found."""
    root, environment, _ledger = with_a_recorded_pass(tmp_path)
    flags = {"tree": TREE, "prefix": VERSION_PREFIX, "commits": (COMMIT,)}
    flags.update(asked)

    none = run_l5_tracker(
        root, environment,
        *lookup_arguments(commits=flags["commits"], tree=flags["tree"],
                          prefix=flags["prefix"]))

    assert none.returncode != 0
    assert none.stdout.strip() == ""
    assert none.stderr.strip()
    adapters_answer = the_adapters_lookup(
        environment, commits=flags["commits"], tree=flags["tree"],
        prefix=flags["prefix"])
    assert adapters_answer.returncode != 0
    assert adapters_answer.stdout.strip() == ""
    assert adapters_answer.stderr.strip() in none.stderr


def test_lookup_needs_no_version_prefix_to_find_a_pass(tmp_path):
    root, environment, _ledger = with_a_recorded_pass(tmp_path)

    found = run_l5_tracker(root, environment, *lookup_arguments(prefix=None))

    assert found.returncode == 0, found.stderr
    assert json.loads(found.stdout)["commit"] == COMMIT


# --------------------------------------------------------------------------
# What it refuses, and asks nothing for
# --------------------------------------------------------------------------


def a_command_that_leaves_its_mark(tmp_path: Path) -> tuple[str, Path]:
    """A configured command that writes a file when it is run, and the file."""
    marker = tmp_path / "the-command-ran"
    program = tmp_path / "leaves_a_mark.py"
    program.write_text(
        "import pathlib\nimport sys\n"
        "pathlib.Path(sys.argv[1]).write_text('ran', encoding='utf-8')\n",
        encoding="utf-8")
    return conftest.interpreter_command(program, str(marker)), marker


def the_command_ran_when_the_seam_runs_it(command: str, marker: Path) -> bool:
    """The control for a command that never ran: the seam's own run of it
    leaves the mark, which is then taken away."""
    outcome = tracker.run_command(command, b"", HANG_LIMIT_SECONDS)
    assert outcome.returncode == 0, outcome
    left = marker.is_file()
    if left:
        marker.unlink()
    return left


def test_it_refuses_where_the_configuration_names_no_adapter(tmp_path):
    """No adapter named — nothing at all, or command keys alone, as a
    repository without the block has them — leaves nothing to ask: it refuses,
    asks the fake nothing and runs no command. The control is the same question
    under a configuration naming the adapter, which asks the fake."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    command, marker = a_command_that_leaves_its_mark(tmp_path)
    assert the_command_ran_when_the_seam_runs_it(command, marker)
    keyed = (f"{tracker.COMMAND_KEYS[tracker.PASS]}: "
             f"{harness_config.written_value(command)}\n")

    for configuration in ("test_command: echo tests-ok\n", keyed):
        root = a_target(tmp_path, configuration)
        refused = run_l5_tracker(root, environment, *pass_arguments())

        assert refused.returncode != 0, configuration
        assert refused.stderr.strip()
        assert conftest.tracker_attempts(ledger) == []
        assert not marker.exists()

    root = a_target(tmp_path, conftest.tracker_block_text())
    asked = run_l5_tracker(root, environment, *pass_arguments())
    assert asked.returncode == 0, asked.stderr
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]


@pytest.mark.parametrize("job", [tracker.PASS, tracker.LOOKUP])
@pytest.mark.parametrize("key", sorted(tracker.COMMAND_KEYS.values()))
def test_it_refuses_an_adapter_named_beside_a_command_key_and_names_the_key(
        key, job, tmp_path):
    """The control is the same configuration without the key, which asks the
    fake."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    command, marker = a_command_that_leaves_its_mark(tmp_path)
    assert the_command_ran_when_the_seam_runs_it(command, marker)
    arguments = (pass_arguments() if job == tracker.PASS else lookup_arguments())
    both = (conftest.tracker_block_text()
            + f"{key}: {harness_config.written_value(command)}\n")

    refused = run_l5_tracker(a_target(tmp_path, both), environment, *arguments)

    assert refused.returncode != 0
    assert key in refused.stderr
    assert conftest.tracker_attempts(ledger) == []
    assert not marker.exists()

    alone = run_l5_tracker(a_target(tmp_path, conftest.tracker_block_text()),
                           environment, *arguments)
    assert conftest.tracker_attempts(ledger) != []
    assert key not in alone.stderr


def test_it_refuses_a_job_it_has_no_such_job_for_through_its_usage(tmp_path):
    """The control is a job it has, which asks the fake."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())

    refused = run_l5_tracker(root, environment, NO_SUCH_JOB, "--commit", COMMIT)

    assert refused.returncode != 0
    assert "usage" in refused.stderr.lower()
    assert NO_SUCH_JOB in refused.stderr
    assert conftest.tracker_attempts(ledger) == []

    asked = run_l5_tracker(root, environment, *pass_arguments())
    assert asked.returncode == 0, asked.stderr
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]


# --------------------------------------------------------------------------
# The shipped CI workflow
# --------------------------------------------------------------------------

#: What a step of the workflow runs when it asks `l5-tracker` for a job, the
#: script as the workflow writes its path and the job after it.
CI_ASKS = re.compile(
    rf"(?P<script>\S*{re.escape(SCRIPT.name)})\s+(?P<job>[a-z][\w-]*)(?P<rest>[^\n]*)")

#: The `jq` program as a word of its own. Neither a flag (`--jq`, which is
#: `gh`'s own filter and no program), nor part of a longer word or a path,
#: counts.
JQ_PROGRAM = re.compile(r"(?<![\w.-])jq(?![\w.-])")


def run_blocks(workflow: str) -> list[str]:
    """What each step of the workflow runs, comments left out.

    A `run:` key holds its command on its own line or as an indented block
    beneath it, which ends at the first line indented no deeper than the key.
    """
    lines = workflow.splitlines()
    blocks = []
    for position, line in enumerate(lines):
        found = re.match(r"^(\s*)(- )?run:\s*(.*)$", line)
        if not found:
            continue
        indent = len(found.group(1)) + (2 if found.group(2) else 0)
        body = [found.group(3)] if found.group(3) not in ("", "|", ">") else []
        for following in lines[position + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following)
        blocks.append("\n".join(one for one in body
                                if not one.lstrip().startswith("#")))
    return blocks


def asks_of_l5_tracker(workflow: str) -> list[tuple[str, str]]:
    """Each place a step asks `l5-tracker` for a job: the job and the rest of
    that line, flags included."""
    return [(found.group("job"), found.group("rest"))
            for block in run_blocks(workflow)
            for found in CI_ASKS.finditer(block)]


def blocks_invoking_jq(workflow: str) -> list[str]:
    return [block for block in run_blocks(workflow) if JQ_PROGRAM.search(block)]


def test_ci_looks_a_pass_up_and_records_one_by_running_l5_tracker():
    asked = asks_of_l5_tracker(WORKFLOW.read_text(encoding="utf-8"))

    assert {job for job, _rest in asked} == {tracker.LOOKUP, tracker.PASS}


def test_every_job_and_flag_ci_gives_l5_tracker_is_one_it_answers_to(tmp_path):
    """The usage `l5-tracker <job> --help` prints names every flag the
    workflow gives that job, so a flag renamed in one place and not the other
    shows here as itself."""
    environment, _ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())
    asked = asks_of_l5_tracker(WORKFLOW.read_text(encoding="utf-8"))
    assert asked

    for job, rest in asked:
        usage = run_l5_tracker(root, environment, job, "--help")
        assert usage.returncode == 0, (job, usage.stderr)
        flags = re.findall(r"(?<![\w-])--[a-z][a-z-]*", rest)
        assert flags, (job, rest)
        for flag in flags:
            assert flag in usage.stdout, (job, flag)


def test_the_scan_of_the_workflow_reports_a_job_l5_tracker_does_not_answer_to(tmp_path):
    """The control for the tests above: a workflow asking for another job
    is reported as asking for it, and the usage refuses that job."""
    workflow = ("jobs:\n  tests:\n    steps:\n      - run: |\n"
                f"          python scripts/{SCRIPT.name} {NO_SUCH_JOB} --commit x\n")
    environment, _ledger = conftest.fake_tracker(tmp_path)
    root = a_target(tmp_path, conftest.tracker_block_text())

    assert asks_of_l5_tracker(workflow) == [(NO_SUCH_JOB, " --commit x")]
    assert run_l5_tracker(root, environment, NO_SUCH_JOB, "--help").returncode != 0


def test_no_step_of_the_workflow_invokes_jq():
    assert blocks_invoking_jq(WORKFLOW.read_text(encoding="utf-8")) == []


def test_the_scan_for_jq_reports_a_step_with_jq_put_back():
    """The control for the test above: the shipped workflow with `jq` put back
    into the step that records a pass is reported, and the `--jq` the shipped
    workflow does carry, which is `gh`'s own filter, is not."""
    shipped = WORKFLOW.read_text(encoding="utf-8")
    recording = f"python scripts/{SCRIPT.name} {tracker.PASS}"
    assert recording in shipped
    assert "--jq" in shipped
    assert blocks_invoking_jq(shipped) == []

    put_back = shipped.replace(recording, f"jq -n . | {recording}", 1)

    assert len(blocks_invoking_jq(put_back)) == 1


# --------------------------------------------------------------------------
# Through the GitLab adapter
# --------------------------------------------------------------------------

#: A project in a nested group, on a host of its own, which `--repo` and
#: `--host` name; and the role a member who posts a pass is given: the least
#: the adapter's declared default trusts, read from its declaration.
NESTED = "xyzzy-group/xyzzy-subgroup/xyzzy-project"
A_HOST = "gitlab.xyzzy.invalid"
A_MEMBER = "xyzzy-maintainer"
TRUSTED_ROLE = gitlab_tracker.ADAPTER.defaults()[conftest.gitlab_setting(
    "trusted_minimum_role")]


def a_gitlab_target(tmp_path: Path) -> tuple[Path, dict, Path]:
    """A target naming the GitLab adapter, and the fake `glab` holding the
    nested group's project with `A_MEMBER` a member of it."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    conftest.seed_glab_member(ledger, A_MEMBER, TRUSTED_ROLE, project=NESTED)
    return a_target(tmp_path, conftest.gitlab_block_text()), environment, ledger


def gitlab_pass(root: Path, environment: dict) -> subprocess.CompletedProcess:
    return run_l5_tracker(root, {**environment, conftest.GLAB_POSTS_AS_VARIABLE: A_MEMBER},
                          *pass_arguments(repo=NESTED), "--host", A_HOST)


def gitlab_lookup(root: Path, environment: dict, **flags) -> subprocess.CompletedProcess:
    return run_l5_tracker(root, environment, *lookup_arguments(repo=NESTED, **flags),
                          "--host", A_HOST)


def the_gitlab_adapters_lookup(environment: dict, *, commits=(COMMIT,), tree: str = TREE,
                               prefix: str | None = VERSION_PREFIX) -> conftest.TrackerRun:
    """What the GitLab adapter's own lookup job answers the question the flags ask."""
    asked = {"repo": NESTED, "host": A_HOST, "tree": tree, "commits": list(commits)}
    if prefix is not None:
        asked["version_prefix"] = prefix
    return conftest.run_gitlab_job(tracker.LOOKUP, asked, conftest.gitlab_settings(),
                                   environment)


def test_through_gitlab_pass_records_a_success_status_in_a_nested_group_on_the_host(
        tmp_path):
    root, environment, ledger = a_gitlab_target(tmp_path)

    posted = gitlab_pass(root, environment)

    assert posted.returncode == 0, posted.stderr
    (status,) = conftest.glab_ledger(ledger)["statuses"]
    assert (status["project"], status["sha"]) == (NESTED, COMMIT)
    assert status["status"] == "success"
    assert status["name"] == tracker_jobs.PASS_CONTEXT
    assert status["description"] == tracker_jobs.pass_text(TREE, RUNNER_VERSION)
    (request,) = conftest.glab_requests(ledger)
    assert request["call"] == conftest.GLAB_STATUS_CREATE
    assert request["host"] == A_HOST


def test_through_gitlab_lookup_prints_the_trusted_pass_the_adapter_answers(tmp_path):
    root, environment, _ledger = a_gitlab_target(tmp_path)
    assert gitlab_pass(root, environment).returncode == 0

    found = gitlab_lookup(root, environment)

    assert found.returncode == 0, found.stderr
    assert len(found.stdout.strip().splitlines()) == 1, found.stdout
    named = json.loads(found.stdout)
    assert (named["commit"], named["creator"]) == (COMMIT, A_MEMBER)
    adapters_answer = the_gitlab_adapters_lookup(environment)
    assert adapters_answer.returncode == 0, adapters_answer.stderr
    assert json.loads(adapters_answer.stdout) == named


@pytest.mark.parametrize("asked", [
    pytest.param({"tree": ANOTHER_TREE}, id="another-tree"),
    pytest.param({"prefix": ANOTHER_PREFIX}, id="another-version-line"),
    pytest.param({"commits": (ANOTHER_COMMIT,)}, id="another-commit"),
])
def test_through_gitlab_lookup_exits_non_zero_saying_why_where_no_trusted_pass_names_it(
        asked, tmp_path):
    """The control for each case is the question with nothing changed, which
    the test above shows found."""
    root, environment, _ledger = a_gitlab_target(tmp_path)
    assert gitlab_pass(root, environment).returncode == 0
    flags = {"tree": TREE, "prefix": VERSION_PREFIX, "commits": (COMMIT,)}
    flags.update(asked)

    none = gitlab_lookup(root, environment, **flags)

    assert none.returncode != 0
    assert none.stdout.strip() == ""
    adapters_answer = the_gitlab_adapters_lookup(environment, **flags)
    assert adapters_answer.returncode != 0
    assert adapters_answer.stderr.strip()
    assert adapters_answer.stderr.strip() in none.stderr


def test_its_refusal_of_a_configuration_naming_no_adapter_names_each_one_it_ships(tmp_path):
    root = a_target(tmp_path, "test_command: echo tests-ok\n")
    environment, _ledger = conftest.fake_tracker(tmp_path)

    refused = run_l5_tracker(root, environment, *pass_arguments())

    assert refused.returncode != 0
    shipped = sorted(tracker.shipped())
    assert len(shipped) > 1, shipped
    for name in shipped:
        assert name in refused.stderr, (name, refused.stderr)


def test_through_gitlab_a_value_outside_a_settings_choices_is_refused_asking_glab_nothing(
        tmp_path):
    """The control is the same pass under the block without that value, which
    asks the fake."""
    (declared, *_rest) = [one for one in gitlab_tracker.SETTINGS if one.choices]
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    value = "zzz-no-such-choice"
    root = a_target(tmp_path, conftest.gitlab_block_text(**{declared.name: value}))

    refused = run_l5_tracker(root, environment, *pass_arguments(repo=NESTED))

    assert refused.returncode != 0
    assert declared.name in refused.stderr and value in refused.stderr, refused.stderr
    assert conftest.glab_requests(ledger) == []

    root = a_target(tmp_path, conftest.gitlab_block_text())
    asked = run_l5_tracker(root, environment, *pass_arguments(repo=NESTED))
    assert asked.returncode == 0, asked.stderr
    assert conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)


#: Where a shell line in a CI job the README gives asks `l5-tracker` for a
#: job: the script's path, perhaps closed by a quote, the job and the rest of
#: the line.
README_ASKS = re.compile(
    rf"{re.escape(SCRIPT.name)}[\"']?\s+(?P<job>[a-z][\w-]*)(?P<rest>[^\n]*)")


def readme_ci_jobs() -> list[str]:
    """Each YAML block the README fences that runs `l5-tracker`, its comment
    lines left out and its lines continued with a backslash joined."""
    blocks = re.findall(r"^```yaml\n(.*?)^```", README.read_text(encoding="utf-8"),
                        flags=re.MULTILINE | re.DOTALL)
    kept = ["\n".join(line for line in block.splitlines()
                      if not line.lstrip().startswith("#"))
            for block in blocks if SCRIPT.name in block]
    return [re.sub(r"\\\n\s*", " ", block) for block in kept]


def test_every_job_and_flag_the_readmes_gitlab_ci_job_gives_l5_tracker_is_one_it_answers_to(
        tmp_path):
    """A reference that resolves: each job the README's CI job asks for and
    each flag it gives is one `l5-tracker <job> --help` names."""
    environment, _ledger = conftest.fake_glab(tmp_path)
    root = a_target(tmp_path, conftest.gitlab_block_text())
    asked = [(found.group("job"), found.group("rest"))
             for block in readme_ci_jobs() for found in README_ASKS.finditer(block)]
    assert asked, "the README gives no CI job running l5-tracker"

    for job, rest in asked:
        usage = run_l5_tracker(root, environment, job, "--help")
        assert usage.returncode == 0, (job, usage.stderr)
        flags = re.findall(r"(?<![\w-])--[a-z][a-z-]*", rest)
        assert flags, (job, rest)
        for flag in flags:
            assert flag in usage.stdout, (job, flag)
