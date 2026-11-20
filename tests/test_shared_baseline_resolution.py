"""story-015: a test that cannot fail must not count as validation.

The story ships three things: one shared baseline resolution in
`tests/conftest.py`, four repaired assertions, and
`tests/test_baseline_honesty.py`, the mechanical check. This file validates
the third independently of how it was implemented, together with the guidance
the shipped prompts carry about absences:

1. The mechanical check. Every spelling of a HEAD-derived revision against the
   repository root is flagged, and the same commands against a repository the
   test built for itself are not, which is the distinction the check is built
   on.
2. The guidance. The tester prompt's instruction that an absence needs a
   negative control, and the verifier prompt's corresponding requirement, are
   read off the rendered prompts rather than off the templates.

Every absence asserted below carries a control that constructs the violation
and shows the same check reporting it. The five instances this story exists
because of were absences that could not fail.
"""
from pathlib import Path

import pytest

import conftest
import test_baseline_honesty as check

import context_assembler
import harness_config
import schema_validator
import story_parser


#: The loaded workflow build_context has taken as a required argument
#: since story-028, which injects the workflow's own facts — its stages,
#: its create restrictions, its retry routes — into every stage prompt.
#:
#: story-048 built it here rather than resolving what this repository deploys.
#: The assertions below are about the *guidance text* the shipped tester and
#: verifier templates carry, and the workflow is an input the assembler
#: requires in order to render one of them at all — any workflow declaring a
#: writing stage and a judging one renders the same guidance, so deriving it
#: from the deployed definition made the number of stages this repository
#: happens to ship into something these assertions would move on.
WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES,),
        changed_files=conftest.CHANGED_FILES),
    conftest.workflow_stage(
        outputs=(conftest.TEST_RESULTS, conftest.TESTER_CHANGED_FILES),
        changed_files=conftest.TESTER_CHANGED_FILES),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="shared-baseline-resolution-workflow",
)


# --------------------------------------------------------------------------
# The mechanical check
# --------------------------------------------------------------------------


@pytest.mark.parametrize("revision", ["HEAD", "HEAD~1", "HEAD^", "HEAD:prompts/x"])
def test_every_head_derived_revision_against_the_repository_root_is_flagged(
    revision,
):
    for form in (
        f"subprocess.run(['git', '-C', str(REPO_ROOT), 'diff', '{revision}'])",
        f"subprocess.run(['git', 'diff', '{revision}'], cwd=REPO_ROOT)",
        f"subprocess.check_output(['git', '-C', str(HARNESS_ROOT), 'show', "
        f"'{revision}'])",
    ):
        assert check.flagged_calls(f"import subprocess\n{form}\n", "probe.py"), form


def test_a_working_tree_status_query_against_the_repository_root_is_flagged():
    source = ("import subprocess\n"
              "subprocess.run(['git', 'status', '--porcelain'], cwd=REPO_ROOT)\n")
    assert check.flagged_calls(source, "probe.py")


def test_an_interpolated_head_revision_is_flagged_and_a_resolved_one_is_not():
    """`f\"HEAD~{n}\"` is the idiom spelled with an offset; `f\"{revision}:{path}\"`
    is a revision the test resolved, which is the honest form."""
    dishonest = ("import subprocess\n"
                 "subprocess.run(['git', '-C', str(REPO_ROOT), 'diff', "
                 "f'HEAD~{n}'])\n")
    honest = ("import subprocess\n"
              "subprocess.run(['git', '-C', str(REPO_ROOT), 'show', "
              "f'{revision}:{path}'])\n")
    assert check.flagged_calls(dishonest, "probe.py")
    assert check.flagged_calls(honest, "probe.py") == []


def test_a_throwaway_repository_is_not_the_checks_business():
    """The distinction the check is built on, stated as a control: the same
    two commands, flagged against the repository root and ignored against a
    repository the test built for itself."""
    def probe(target: str) -> str:
        return ("import subprocess\n"
                "def probe(tmp_path):\n"
                "    root = tmp_path / 'repo'\n"
                f"    subprocess.run(['git', '-C', str({target}), 'diff', 'HEAD'])\n"
                f"    subprocess.run(['git', 'status', '--porcelain'], "
                f"cwd={target})\n")

    assert check.flagged_calls(probe("root"), "probe.py") == []
    assert len(check.flagged_calls(probe("REPO_ROOT"), "probe.py")) == 2


def test_a_well_written_absence_assertion_survives_the_check():
    """The mechanism distinguishes the two rather than flagging every absence
    assertion: an absence resolved against a repository the test built, with
    its negative control beside it, is clean — while the same file with one
    root-targeted HEAD call is not."""
    honest = (
        "import subprocess\n"
        "def test_the_story_left_schemas_alone(tmp_path):\n"
        "    root = build_repo(tmp_path)\n"
        "    diff = subprocess.run(['git', '-C', str(root), 'diff',\n"
        "                           base, tip, '--', 'schemas/'])\n"
        "    assert diff.stdout == ''\n"
        "def test_the_same_check_reports_a_violation(tmp_path):\n"
        "    root = build_repo(tmp_path, violate=True)\n"
        "    diff = subprocess.run(['git', '-C', str(root), 'diff',\n"
        "                           base, tip, '--', 'schemas/'])\n"
        "    assert diff.stdout != ''\n"
    )
    assert check.flagged_calls(honest, "probe.py") == []
    assert check.flagged_calls(honest + (
        "subprocess.run(['git', '-C', str(REPO_ROOT), 'diff', 'HEAD'])\n"),
        "probe.py")


# --------------------------------------------------------------------------
# The guidance, in the rendered prompts
# --------------------------------------------------------------------------


#: The third phrase used to be the path this repository keeps the shared
#: resolution at. The prompt ships to any target, so it now names the thing
#: rather than the file, and this reads the sentence that survived: the
#: instruction is still to use the shared resolution rather than to write a
#: second one, which is the whole of what the guidance was for.
TESTER_GUIDANCE = [
    "An assertion that claims an absence needs a negative control",
    "demonstrate that it can fail",
    "shared baseline resolution",
]
VERIFIER_GUIDANCE = [
    "absence",
    "is a finding",
]


def rendered(prompt_file: str, target_root: Path, harness_root: Path) -> str:
    story_text = (target_root / ".harness" / "stories"
                  / "story-001.yaml").read_text(encoding="utf-8")
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    context = context_assembler.build_context(
        story_text=story_text,
        story=story_parser.parse(story_text,
                                 schema_validator.load_schema("story")),
        run_dir=run_dir,
        target_root=target_root,
        harness_root=harness_root,
        config=harness_config.load_config(target_root),
        rules=harness_config.load_rules(harness_root),
        workflow=WORKFLOW,
        retry_count=0,
    )
    return context_assembler.render(
        context_assembler.load_template(harness_root, prompt_file), context)


def test_the_negative_control_guidance_reaches_the_rendered_tester_prompt(
    target_root, harness_root,
):
    prompt = rendered("story-tester.md", target_root, harness_root)
    for phrase in TESTER_GUIDANCE:
        assert phrase in prompt, phrase
    assert "positive" in prompt.lower()
    assert "{{" not in prompt


def test_the_corresponding_requirement_reaches_the_rendered_verifier_prompt(
    target_root, harness_root,
):
    prompt = rendered("story-verifier.md", target_root, harness_root)
    for phrase in VERIFIER_GUIDANCE:
        assert phrase in prompt, phrase
    assert "{{" not in prompt


def test_the_guidance_is_read_from_the_render_and_not_from_the_template(
    target_root, harness_root, monkeypatch,
):
    """The control for the two assertions above: they pass because the
    renderer produced the text, so a template that stopped being loaded shows
    up as a failure rather than as a silent pass."""
    monkeypatch.setattr(context_assembler, "load_template",
                        lambda root, name: "a template with no guidance\n")
    prompt = rendered("story-tester.md", target_root, harness_root)
    assert TESTER_GUIDANCE[0] not in prompt
