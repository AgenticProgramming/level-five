"""Independent validation for story-229: the assist agent is sent to the
status listing to find the tree a story's run lives in.

Runs work in trees of their own, so the assist agent, told to read the run
folders of the tree it starts in, read folders that finished long ago. Its
prompt now names the status command by a path the agent can run from any
directory: under the variable `l5-assist` exports for the harness root. What
is held here is that contract — the variable is the one the launcher exports,
and the command at that path is the shipped status entry point — rather than
the prompt's wording, which stays the prompt's own.
"""
from pathlib import Path

import conftest

REPO_ROOT = Path(conftest.__file__).resolve().parents[1]
ASSIST_PROMPT = REPO_ROOT / "prompts" / "assist.md"
STATUS_SCRIPT = "l5-status"

LAUNCHER = conftest.load_script("l5-assist", name="l5_assist_for_the_status_pointer")


def status_command_as_the_agent_runs_it() -> str:
    """The status command's path written under the variable the launcher
    exports, which is how the agent reaches it from any directory."""
    return f"${LAUNCHER.HARNESS_ROOT_VARIABLE}/scripts/{STATUS_SCRIPT}"


def points_at_the_status_command(prompt: str) -> bool:
    """Whether a prompt sends the agent to the status command by a path it can
    run from wherever it started."""
    return status_command_as_the_agent_runs_it() in prompt


def test_the_assist_prompt_names_the_status_command_under_the_exported_harness_root():
    prompt = ASSIST_PROMPT.read_text(encoding="utf-8")

    assert points_at_the_status_command(prompt)
    assert (REPO_ROOT / "scripts" / STATUS_SCRIPT).is_file()


def test_the_same_check_reports_a_prompt_that_names_it_some_other_way():
    """The control: the prompt as it would read naming the command relative to
    wherever the agent started, which is the reach this story replaced, is
    reported by the same check."""
    prompt = ASSIST_PROMPT.read_text(encoding="utf-8")
    relative = prompt.replace(status_command_as_the_agent_runs_it(),
                              f"scripts/{STATUS_SCRIPT}")

    assert relative != prompt
    assert not points_at_the_status_command(relative)
