"""Which prompts carry a shared partial, and which do not.

story-003 extracted the shared [Harness Layer] block into a single injected
file (prompts/harness-layer.md) and injected it into the implementer, tester
and documenter stage templates via {{harness_layer}}, leaving the verifier's
distinct harness layer and the non-stage prompts intact.

story-055 added a *second* shared partial beside it, prompts/prose-layer.md,
with a different audience: the harness-layer partial addresses stages that
mutate a tree, and the prose partial addresses anything that writes prose a
human later reads — which includes the planner, a template no coordinator
renders. So the two partials have deliberately different reach, and this
module holds both: the second one reaching every workflow stage and the
planner, and the first one reaching exactly what it reached before.

story-278 added a third, prompts/section-status-layer.md, whose audience is
every reader of the configured architecture documents: the stages that read
them (each workflow's implementer), maintain them (its documenter) or judge
them (its verifier), the Inspector in each of its modes, and the planner. It
reaches those and no others, so this module holds its reach beside the other
two's; what it and each reader's own text say is held in
`tests/test_a_planned_section_is_kept_as_intent.py`.

story-309 added a fourth, prompts/verifier-layer.md: every sentence the stage
that judges a run is told whichever workflow it judges under. It reaches that
stage of each shipped workflow and no other stage, and carries placeholders of
its own, so its reach is read off each of the pieces between them. That
nothing in it is stated again in a template naming it is held in
`tests/test_the_verifier_prompts_state_shared_text_once.py`.

The prompt templates and the shared partials are live harness artifacts, and
what this module asserts is what this repository ships, so they are read as
its subject rather than stood in for by a fixture. The reach assertions are
read back out of prompts a *run* rendered, out of the prompts the context
assembly and the inspection module render, and out of the prompt
`scripts/l5-plan` hands to a session, rather than off the templates alone,
because a placeholder in a template that nothing resolves is not reach.

This module is the one home of how each partial resolves and where it
reaches. Where a fact about that was also asserted beside the layer's own
text in `tests/test_a_question_to_the_developer_is_about_consequences.py`, it
is asserted here and not there: the prose partial carrying no placeholder of
its own and the detector control beside it, the assist template carrying the
prose placeholder and no harness layer, and the one-file edit, which now
covers every prompt that carries the partial including the assist template.

Every absence asserted here carries a demonstration that it can fail:

  * "the prose partial carries no {{placeholder}} of its own" sits beside the
    same detector run over the harness-layer partial, which carries one;
  * "the planner receives none of the harness layer" sits beside the same
    search for the prose partial's text in the same rendered prompt, which
    finds it, and beside a stage prompt, which carries both;
  * "the assist template receives none of the harness layer" sits beside the
    same searches over a stage template and the planner's, which carry the
    placeholders it is silent about, and over the harness partial, which
    carries the text it is silent about;
  * "editing one file changes every stage" is the existing one-file-edit
    control, restated for the second partial, and the templates are read back
    unchanged so the change is the one file's;
  * "the section-status partial carries no {{placeholder}} of its own" sits
    beside the same detector run over the harness-layer partial, which
    carries one;
  * "no render leaves the section-status placeholder unresolved" sits beside
    the same placeholder found, in the same check, in the template that
    render was made from;
  * "an absent section-status partial leaves its key unset" sits beside the
    same assembly against the shipped harness root, which sets it to the
    partial's text;
  * "no other stage is given the verifiers' text" sits beside the same search
    over the judging stage's prompt, which finds it.
"""
import json
import re
from pathlib import Path

import pytest

import context_assembler
import filed_query
import harness_config
import conftest
import inspection
import schema_validator
import story_coordinator
import story_inspection
import story_parser
from agent_runner import AgentResult

# The module whose subject is the layer's own text, imported whole for the one
# fixture the two share, `planner_prompt`, which is bound by name below.
import test_a_question_to_the_developer_is_about_consequences \
    as consequences_module

REPO_ROOT = Path(context_assembler.__file__).resolve().parents[1]

#: The second shared partial, named through the assembler's own constant so
#: this module and the code under test have one spelling of it between them.
PROSE_LAYER = context_assembler.PROSE_LAYER


#: The loaded workflow build_context has taken as a required argument
#: since story-028, which injects the workflow's own facts — its stages,
#: its create restrictions, its retry routes — into every stage prompt.
WORKFLOW = conftest.shipped_workflow(
    Path(context_assembler.__file__).resolve().parents[1], "story-workflow")


#: Template filename -> the stage that declares it, read off the definition
#: rather than derived by stripping `.md`. The two coincided until story-071
#: renamed the prompts a single workflow owns, and the declaration is what the
#: coordinator loads.
STAGE_OF_TEMPLATE = {stage["prompt"]: stage["name"]
                     for stage in WORKFLOW["stages"]}

#: The templates of the stages that carry the harness layer: every stage's
#: prompt but the verifying stage's, which carries its own inline block. Read
#: off the definition, so the templates and rendered prompts held to carry the
#: layer below follow the workflow rather than a list written here.
STAGE_TEMPLATES = tuple(stage["prompt"] for stage in WORKFLOW["stages"]
                        if stage["name"] != conftest.VERIFYING_STAGE)
assert STAGE_TEMPLATES, "the shipped workflow has no stage but the verifier"


def parsed_story(story_text: str) -> dict:
    return story_parser.parse(story_text, schema_validator.load_schema("story"))

# The shared block whose duplication story-003 removes. Matched exactly,
# including the {{blocked_paths}} placeholder line.
SHARED_BLOCK = (
    "[Harness Layer]\n"
    "\n"
    "All work must:\n"
    "- stay within the scope defined by the injected workflow state,\n"
    "- produce the required output artifacts in the run directory, and\n"
    "- avoid modifying blocked paths under any circumstances.\n"
    "\n"
    "Blocked paths for every stage:\n"
    "{{blocked_paths}}"
)


def _build(target_root, harness_root):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text()
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    context = context_assembler.build_context(
        story_text=story_text,
        story=parsed_story(story_text),
        run_dir=run_dir,
        target_root=target_root,
        harness_root=harness_root,
        config=config,
        rules=rules,
        workflow=WORKFLOW,
        retry_count=0,
    )
    return context, rules


def test_shared_partial_file_holds_the_block_once(harness_root):
    """AC1: prompts/harness-layer.md exists and holds the shared block including
    the {{blocked_paths}} placeholder line."""
    partial = (harness_root / "prompts" / "harness-layer.md").read_text()
    # The block opens the file and is held to its text exactly. It was the
    # whole file until story-035 appended the granted-list placeholder and the
    # single-command sentence to it; equality is repointed to a prefix rather
    # than relaxed, and the block still has to appear once and only once.
    assert partial.startswith(SHARED_BLOCK)
    assert partial.count("[Harness Layer]") == 1
    assert partial.count("Blocked paths for every stage:") == 1
    assert "{{blocked_paths}}" in partial


def test_stage_templates_use_placeholder_not_the_literal_block(harness_root):
    """AC2: each stage template contains {{harness_layer}} and no longer holds
    the literal duplicated harness-layer block."""
    for name in STAGE_TEMPLATES:
        template = context_assembler.load_template(harness_root, name)
        assert "{{harness_layer}}" in template, name
        # The distinctive lines of the shared block must not survive inline.
        assert "All work must:" not in template, name
        assert "Blocked paths for every stage:" not in template, name


def test_verifier_and_non_stage_prompts_are_intact(harness_root):
    """AC3: verifier keeps its distinct evidence-discipline harness layer,
    which the text both verifiers are given states, and is not switched to the
    shared placeholder; planner and assist have no harness layer at all."""
    verifier = conftest.prompt_as_given("story-verifier.md", harness_root)
    assert "{{harness_layer}}" not in verifier
    assert "All verification claims must:" in verifier      # its own, distinct block
    assert "All work must:" not in verifier
    for name in ("planner.md", "assist.md"):
        template = context_assembler.load_template(harness_root, name)
        assert "{{harness_layer}}" not in template, name
        assert "[Harness Layer]" not in template, name


def test_rendered_stage_prompts_have_no_leftover_placeholders(target_root, harness_root):
    """AC4: the two-pass render resolves both {{harness_layer}} and the nested
    {{blocked_paths}} in every stage prompt."""
    context, _ = _build(target_root, harness_root)
    for name in STAGE_TEMPLATES:
        rendered = context_assembler.render(
            context_assembler.load_template(harness_root, name), context
        )
        assert "{{harness_layer}}" not in rendered, name
        assert "{{blocked_paths}}" not in rendered, name
        assert "{{" not in rendered, name


def test_rendered_harness_layer_matches_pre_change_text(target_root, harness_root):
    """AC5: the injected, resolved harness layer is equivalent to the pre-change
    inline block — same rule text with the actual blocked paths resolved."""
    context, rules = _build(target_root, harness_root)
    resolved_blocked = "\n".join(f"- {p}" for p in rules.get("blocked_paths", []))
    expected = SHARED_BLOCK.replace("{{blocked_paths}}", resolved_blocked)
    assert resolved_blocked  # guard: blocked paths are actually present
    for name in STAGE_TEMPLATES:
        rendered = context_assembler.render(
            context_assembler.load_template(harness_root, name), context
        )
        assert expected in rendered, name


def test_one_file_edit_changes_every_stage(target_root, harness_root, tmp_path):
    """AC6: editing only prompts/harness-layer.md changes the harness layer of
    every rendered stage prompt that carries it."""
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text()
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)

    fake_root = tmp_path / "harness"
    prompts = fake_root / "prompts"
    prompts.mkdir(parents=True)
    for name in (*STAGE_TEMPLATES, "harness-layer.md"):
        (prompts / name).write_text(
            (harness_root / "prompts" / name).read_text(), encoding="utf-8"
        )

    def render_all():
        context = context_assembler.build_context(
            story_text=story_text, story=parsed_story(story_text), run_dir=run_dir, target_root=target_root,
            harness_root=fake_root, config=config, rules=rules, workflow=WORKFLOW, retry_count=0,
        )
        return {
            name: context_assembler.render(
                context_assembler.load_template(fake_root, name), context
            )
            for name in STAGE_TEMPLATES
        }

    before = render_all()

    (prompts / "harness-layer.md").write_text(
        "[Harness Layer]\nONE-FILE-EDIT-MARKER\nBlocked paths for every stage:\n{{blocked_paths}}",
        encoding="utf-8",
    )
    after = render_all()

    blocked = rules["blocked_paths"]
    assert blocked, "the rules block no path for the edited block to resolve"
    for name in STAGE_TEMPLATES:
        assert "ONE-FILE-EDIT-MARKER" in after[name], name
        assert after[name] != before[name], name
        # blocked paths still resolve inside the edited block
        for path in blocked:
            assert f"- {path}" in after[name], (name, path)


def test_harness_layer_renders_none_when_partial_absent(target_root, harness_root, tmp_path):
    """The graceful-absence path: with no shared partial, harness_layer is unset
    and renders as None rather than raising."""
    fake_root = tmp_path / "harness"
    (fake_root / "prompts").mkdir(parents=True)
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text()
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)

    context = context_assembler.build_context(
        story_text=story_text, story=parsed_story(story_text), run_dir=run_dir, target_root=target_root,
        harness_root=fake_root, config=config, rules=rules, workflow=WORKFLOW, retry_count=0,
    )
    assert context.get("harness_layer") is None
    rendered = context_assembler.render("x {{harness_layer}} y", context)
    assert rendered == "x None y"


# --------------------------------------------------------------------------
# story-055: the second shared partial, and the first one's unchanged reach
# --------------------------------------------------------------------------


def prose_partial() -> str:
    return (REPO_ROOT / "prompts" / PROSE_LAYER).read_text(encoding="utf-8")


def test_the_prose_partial_exists_and_carries_no_placeholder_of_its_own():
    """It has to render against the planner's context, which is narrower than a
    stage's: a placeholder here would resolve to the literal None in the one
    prompt that most needs the rule."""
    assert (REPO_ROOT / "prompts" / PROSE_LAYER).is_file()
    assert context_assembler.PLACEHOLDER.search(prose_partial()) is None


def test_the_same_detector_reports_the_placeholder_the_other_partial_carries():
    """Control: an empty result above means there is no placeholder, not that
    the detector has stopped seeing them."""
    other = (REPO_ROOT / "prompts" / "harness-layer.md").read_text(encoding="utf-8")
    found = context_assembler.PLACEHOLDER.search(other)
    assert found is not None


def test_the_prose_partial_states_the_rule_its_exception_and_the_habit():
    text = prose_partial()
    rule = text.index("Do not write the count")
    exception = text.index("exception")
    habit = text.index("habit")
    assert rule < exception < habit
    # The exception is a count the adjacent content does not already carry.
    assert "adjacent" in text[exception:habit]
    # The habit is holding a count that matters with a test rather than prose.
    assert "test" in text[habit:]


# --------------------------------------------------------------------------
# The reach of each partial, read off prompts something actually rendered
# --------------------------------------------------------------------------


PASS_VERDICT = {"status": "passed", "blocking_issues": [], "unverified": [],
                "retry_recommended": False}

#: What a stage's declared artifact is filled with, keyed by the schema the
#: stage declares for it rather than by the artifact's name, so the runner
#: below writes whatever the shipped definition declares without this module
#: naming a stage or an artifact of its own.
BY_SCHEMA = {
    "changed-files": {"modified": [], "created": [], "deleted": []},
    "test-results": {"status": "passed", "tests_written": 1, "tests_run": 1,
                     "tests_passed": 1, "tests_failed": 0, "failures": []},
    "verification-result": PASS_VERDICT,
}


class DeclaredArtifactRunner:
    """A fake runner that writes whatever the loaded workflow says a stage owns.

    Each invocation looks its own stage up in the definition the run loaded and
    writes the outputs that stage declares, filling each from the schema the
    stage declares for it and falling back to prose for the outputs that
    declare none.
    """

    def __init__(self, run_dir: Path, workflow: dict):
        self.run_dir = run_dir
        self.stages = {stage["name"]: stage for stage in workflow["stages"]}
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None,
                 run_dir=None, effort=None):
        self.calls.append(stage)
        declaration = self.stages[stage]
        schemas = declaration.get("schemas", {})
        for artifact in declaration.get("outputs", []):
            path = self.run_dir / artifact
            payload = BY_SCHEMA.get(schemas.get(artifact))
            if payload is None:
                path.write_text(f"{stage} had nothing to report.\n",
                                encoding="utf-8")
            else:
                path.write_text(json.dumps(payload, indent=2) + "\n",
                                encoding="utf-8")
        return AgentResult(ok=True, result_text=f"{stage} done")


@pytest.fixture
def rendered_run(target_root, harness_root):
    """A real run of the shipped workflow, for the prompts it leaves behind.

    The subject is which of this repository's prompts carry the partial once
    rendered, so this run is driven against what this repository ships rather
    than against a built workflow. Nothing here invokes a model.
    """
    # Not created here: the run creates it, inside the worktree it cuts, and a
    # directory standing at that path beforehand is one `git worktree add`
    # refuses to write into.
    run_dir = conftest.run_dir_for(target_root, "story-001")
    runner = DeclaredArtifactRunner(run_dir, WORKFLOW)
    code = story_coordinator.run_story("story-001", harness_root, target_root,
                                       runner)
    assert code == 0, (code, runner.calls)
    return runner, run_dir


def rendered_stage_prompts(run_dir: Path) -> dict[str, str]:
    """Each stage's rendered prompt, read back off the run directory."""
    return {
        stage["name"]: (run_dir / story_coordinator.prompt_file(
            stage["name"], 1)).read_text(encoding="utf-8")
        for stage in WORKFLOW["stages"]
    }


def test_every_workflow_stages_rendered_prompt_carries_the_prose_partial(
    rendered_run,
):
    runner, run_dir = rendered_run
    assert runner.calls == [stage["name"] for stage in WORKFLOW["stages"]]
    for name, prompt in rendered_stage_prompts(run_dir).items():
        assert prose_partial() in prompt, name


def test_no_rendered_stage_prompt_leaves_a_placeholder_unresolved(rendered_run):
    _, run_dir = rendered_run
    for name, prompt in rendered_stage_prompts(run_dir).items():
        assert context_assembler.PLACEHOLDER.search(prompt) is None, name


def test_the_harness_layer_partial_still_reaches_the_stages_it_reached(
    rendered_run,
):
    """Its reach is unchanged by the second partial: every stage that mutates
    a tree carries it, and the verifier carries its own inline block instead."""
    _, run_dir = rendered_run
    prompts = rendered_stage_prompts(run_dir)
    for name in STAGE_TEMPLATES:
        stage = STAGE_OF_TEMPLATE[name]
        assert "[Harness Layer]" in prompts[stage], stage
        assert "All work must:" in prompts[stage], stage

    verifier = next(p for p in prompts.values()
                    if "All verification claims must:" in p)
    assert "All work must:" not in verifier
    assert prose_partial() in verifier


# --------------------------------------------------------------------------
# The planner, which no coordinator renders
# --------------------------------------------------------------------------


#: The render of a planning session, defined once for the two modules that
#: assert about it. It stood in both under this name until story-203, and the
#: two copies had drifted: the surviving one renders against the workflow this
#: repository configures rather than against a name written down here, so a
#: deployment configuring another workflow is not planned under a name it does
#: not configure. The fixture is taken from the module it lives in rather than
#: moved to a third file, which keeps it beside the launcher seam that is that
#: module's own.
planner_prompt = consequences_module.planner_prompt


def test_the_planner_prompt_the_script_renders_carries_the_prose_partial(
    planner_prompt,
):
    assert prose_partial() in planner_prompt


def test_that_render_still_resolves_every_placeholder_it_did_before(
    planner_prompt,
):
    """The partial is injected into a context narrower than a stage's, so this
    is where an unresolved placeholder would show up first."""
    assert context_assembler.PLACEHOLDER.search(planner_prompt) is None
    assert "{{" not in planner_prompt
    # And the render is still the one it was: the story schema it has always
    # carried is still injected whole.
    assert (REPO_ROOT / "schemas" / "story.schema.json").read_text(
        encoding="utf-8") in planner_prompt


def test_the_planner_receives_none_of_the_harness_layer(planner_prompt):
    """The first partial's reach is unchanged: the planner mutates no tree and
    is given no blocked-path block, before this story or after it."""
    assert "{{harness_layer}}" not in planner_prompt
    assert "[Harness Layer]" not in planner_prompt
    assert "All work must:" not in planner_prompt


def test_that_absence_is_about_the_planner_and_not_about_the_search(
    planner_prompt, rendered_run,
):
    """Control: the same searches over a stage's rendered prompt find the
    harness layer, and the same search for the prose partial finds it in the
    planner's. An empty result above is the planner's reach rather than a
    search looking in the wrong place."""
    _, run_dir = rendered_run
    stage = next(p for p in rendered_stage_prompts(run_dir).values()
                 if "All work must:" in p)
    assert "[Harness Layer]" in stage
    assert prose_partial() in stage
    assert prose_partial() in planner_prompt


def test_assist_receives_the_prose_partial_and_not_the_harness_one(
        harness_root):
    """The two partials still have different reach, and since story-104 the
    assist template is on the prose side of it.

    It mutates no tree, so it is given no blocked-path block; it writes prose a
    human reads, so it carries the prose layer like every other prompt that
    does.
    """
    assist = context_assembler.load_template(harness_root, "assist.md")
    assert "{{harness_layer}}" not in assist
    assert "[Harness Layer]" not in assist
    # The block's own opening line, which a template carrying the layer
    # inline rather than through the placeholder would still have.
    assert "All work must:" not in assist
    assert "{{prose_layer}}" in assist
    # Control: a template that does carry the harness partial says so in the
    # same spelling, so the absence above is the assist template's reach rather
    # than a search looking for something nothing spells.
    assert "{{harness_layer}}" in context_assembler.load_template(
        harness_root, STAGE_TEMPLATES[0])
    # And the partial that placeholder resolves to carries both strings searched
    # for above, so their absence from the assist template is a fact about its
    # reach rather than about a partial that stopped spelling them.
    harness_partial = context_assembler.load_template(
        harness_root, "harness-layer.md")
    assert "[Harness Layer]" in harness_partial
    assert "All work must:" in harness_partial
    assert "{{prose_layer}}" in context_assembler.load_template(
        harness_root, "planner.md")


def test_one_file_edit_changes_the_prose_layer_of_every_prompt_carrying_it(
    target_root, harness_root, tmp_path,
):
    """The partial is one file with one home: editing it changes every prompt
    that carries it, which is what makes it a partial rather than a paragraph
    repeated five times.

    Every carrier, the assist prompt included, and the templates themselves
    are read back afterwards unchanged — so what moved the renders is the one
    file that was edited and not an edit that reached them all.
    """
    fake_root = tmp_path / "harness"
    prompts_dir = fake_root / "prompts"
    prompts_dir.mkdir(parents=True)
    carriers = (*STAGE_TEMPLATES, "story-verifier.md", "planner.md",
                "assist.md")
    for name in (*carriers, "harness-layer.md", PROSE_LAYER):
        (prompts_dir / name).write_text(
            (harness_root / "prompts" / name).read_text(encoding="utf-8"),
            encoding="utf-8")

    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories"
                  / "story-001.yaml").read_text(encoding="utf-8")
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)

    def render_all():
        context = context_assembler.build_context(
            story_text=story_text, story=parsed_story(story_text),
            run_dir=run_dir, target_root=target_root, harness_root=fake_root,
            config=config, rules=rules, workflow=WORKFLOW, retry_count=0)
        rendered = {name: context_assembler.render(
            context_assembler.load_template(fake_root, name), context)
            for name in carriers if name != "planner.md"}
        # The planner's render is the narrower one l5-plan assembles, resolved
        # through the same helper, which is the whole point of the helper.
        planner_context = context_assembler.schema_context(REPO_ROOT)
        planner_context["prose_layer"] = context_assembler.resolved_partial(
            fake_root, PROSE_LAYER, planner_context)
        rendered["planner.md"] = context_assembler.render(
            context_assembler.load_template(fake_root, "planner.md"),
            planner_context)
        return rendered

    before = render_all()
    templates_before = {
        name: (prompts_dir / name).read_text(encoding="utf-8")
        for name in carriers}
    (prompts_dir / PROSE_LAYER).write_text(
        "[Prose Layer]\nONE-FILE-PROSE-EDIT-MARKER\n", encoding="utf-8")
    after = render_all()

    for name in carriers:
        assert "ONE-FILE-PROSE-EDIT-MARKER" in after[name], name
        assert after[name] != before[name], name
        # The templates themselves were not touched, so the change came from
        # the one file that was.
        assert (prompts_dir / name).read_text(
            encoding="utf-8") == templates_before[name], name


# --------------------------------------------------------------------------
# story-278: the third shared partial, which reaches every reader of the
# configured architecture documents
# --------------------------------------------------------------------------


#: The section-status partial, named through the assembler's constant as the
#: prose partial is, so the code under test and this module spell it once
#: between them.
SECTION_STATUS_LAYER = context_assembler.SECTION_STATUS_LAYER

#: The context key a partial is injected under: its file name without the
#: extension, hyphens as underscores — the convention a partial is recognised
#: by — and the placeholder a template carries it with.
SECTION_STATUS_KEY = SECTION_STATUS_LAYER[: -len(".md")].replace("-", "_")
SECTION_STATUS_PLACEHOLDER = "{{" + SECTION_STATUS_KEY + "}}"


def section_status_partial() -> str:
    return (REPO_ROOT / "prompts" / SECTION_STATUS_LAYER).read_text(
        encoding="utf-8")


def stage_writing(workflow: dict, artifact: str) -> dict:
    """The one stage of a workflow that declares `artifact` among its outputs.

    The stages the partial reaches are found by the artifact the harness reads
    from each — a name the harness itself fixes, held once in `conftest` —
    rather than by a stage name written here.
    """
    stages = [stage for stage in workflow["stages"]
              if artifact in stage.get("outputs", [])]
    assert len(stages) == 1, (workflow["name"], artifact,
                              [stage["name"] for stage in stages])
    return stages[0]


def reading_stages(workflow: dict) -> tuple[dict, ...]:
    """The stages of one workflow that read, maintain or judge the configured
    documents: the stage writing the implementer's changed-files record, the
    stage writing the documenter's, and the stage that judges the run."""
    verifying = [stage for stage in workflow["stages"]
                 if stage["name"] == conftest.VERIFYING_STAGE]
    assert len(verifying) == 1, workflow["name"]
    return (stage_writing(workflow, conftest.CHANGED_FILES),
            stage_writing(workflow, conftest.DOCUMENTER_CHANGED_FILES),
            verifying[0])


#: Every workflow definition this repository ships, read off the directory
#: rather than listed, so a third would join these assertions with no edit.
SHIPPED_WORKFLOWS = {
    name: conftest.shipped_workflow(REPO_ROOT, name)
    for name in harness_config.workflow_names(REPO_ROOT)
}
assert WORKFLOW["name"] in SHIPPED_WORKFLOWS, WORKFLOW["name"]

#: Each mode the Inspector is rendered in, as the scope that mode's caller
#: builds: broad mode over the source half and over the tests half, asking its
#: own question, and the two story modes over a change, each asking the
#: question its caller supplies. All go through the one render.
INSPECTOR_MODES = {
    "broad mode, source half": inspection.Scope(path="", kind=inspection.SOURCE),
    "broad mode, tests half": inspection.Scope(path="", kind=inspection.TESTS),
    "after a completed story": inspection.Scope(
        path="", kind=inspection.CHANGE,
        framing=story_inspection.POST_STORY_FRAMING),
    "before the judging stage": inspection.Scope(
        path="", kind=inspection.CHANGE,
        framing=story_inspection.PRE_STAGE_FRAMING),
}


def inspector_prompt(scope: inspection.Scope, tmp_path: Path) -> str:
    """What the inspection module renders for one invocation, against a bare
    target: the partial resolves from the harness root and needs nothing of
    the target."""
    target = tmp_path / "inspected"
    target.mkdir(exist_ok=True)
    return inspection._render(
        REPO_ROOT, target, {}, scope, (),
        filed_query.Answer(answered=False, reason="no query ran for this test"),
        target / "findings.json",
    )


def test_the_section_status_partial_has_text_and_no_placeholder_of_its_own():
    """It is rendered into the planner's context and the Inspector's as well
    as a stage's, each narrower than the last, so a placeholder of its own
    would resolve to the literal None in some of them."""
    text = section_status_partial()
    assert text.strip()
    assert context_assembler.PLACEHOLDER.search(text) is None
    # Control: the same detector over the partial that does carry one finds
    # it, so the empty result above is the partial's and not a blind detector.
    harness = (REPO_ROOT / "prompts" / "harness-layer.md").read_text(
        encoding="utf-8")
    assert context_assembler.PLACEHOLDER.search(harness) is not None


def carried_and_resolved(template_name: str, rendered: str) -> None:
    """The partial reached one render: its template carries the placeholder
    named for the partial's file, and the render carries the partial's text
    whole in its place.

    The template's placeholder is the control for the render's lacking it: it
    shows the render had a placeholder to resolve, so its absence from the
    render is the resolution and not a template that never asked.
    """
    partial = section_status_partial()
    assert partial.strip()
    assert SECTION_STATUS_PLACEHOLDER in context_assembler.load_template(
        REPO_ROOT, template_name), template_name
    assert partial in rendered, template_name
    assert SECTION_STATUS_PLACEHOLDER not in rendered, template_name


def test_every_story_workflow_reader_a_run_renders_carries_the_partial(
    rendered_run,
):
    """Read back off the prompts a run of the shipped story workflow wrote:
    its implementer, documenter and verifier each received the partial's
    text whole."""
    _, run_dir = rendered_run
    prompts = rendered_stage_prompts(run_dir)
    for stage in reading_stages(WORKFLOW):
        carried_and_resolved(stage["prompt"], prompts[stage["name"]])


def assembled_prompts(workflow: dict, target_root: Path,
                      harness_root: Path) -> dict[str, str]:
    """Each stage's prompt, by stage name, rendered as the coordinator renders
    every stage prompt: the context `build_context` assembles for the
    workflow, put through `render`."""
    config = harness_config.load_config(target_root)
    story_text = (target_root / ".harness" / "stories"
                  / "story-001.yaml").read_text(encoding="utf-8")
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    context = context_assembler.build_context(
        story_text=story_text, story=parsed_story(story_text), run_dir=run_dir,
        target_root=target_root, harness_root=harness_root, config=config,
        rules=harness_config.load_rules(harness_root), workflow=workflow,
        retry_count=0)
    return {stage["name"]: context_assembler.render(
        context_assembler.load_template(harness_root, stage["prompt"]), context)
        for stage in workflow["stages"]}


@pytest.mark.parametrize(
    "workflow_name",
    [name for name in SHIPPED_WORKFLOWS if name != WORKFLOW["name"]])
def test_every_other_workflows_readers_carry_the_partial_as_assembled(
    workflow_name, target_root, harness_root,
):
    """The other shipped workflows' reading stages, rendered as the
    coordinator renders every stage prompt."""
    workflow = SHIPPED_WORKFLOWS[workflow_name]
    prompts = assembled_prompts(workflow, target_root, harness_root)
    for stage in reading_stages(workflow):
        carried_and_resolved(stage["prompt"], prompts[stage["name"]])


@pytest.mark.parametrize("mode", list(INSPECTOR_MODES))
def test_the_inspector_carries_the_partial_in_each_of_its_modes(
    mode, tmp_path,
):
    carried_and_resolved(inspection.INSPECTOR_PROMPT,
                         inspector_prompt(INSPECTOR_MODES[mode], tmp_path))


def test_the_planner_prompt_the_script_renders_carries_the_section_status_partial(
    planner_prompt,
):
    carried_and_resolved(consequences_module.PLANNER_TEMPLATE, planner_prompt)


def test_an_absent_section_status_partial_renders_as_none(
    target_root, harness_root, tmp_path,
):
    """As every partial does, so a test's partial copy of the harness still
    assembles: with no partial file, the key is unset and renders as None
    rather than raising."""
    fake_root = tmp_path / "harness"
    (fake_root / "prompts").mkdir(parents=True)
    story_text = (target_root / ".harness" / "stories"
                  / "story-001.yaml").read_text(encoding="utf-8")
    # A run directory built by this test rather than by a run: nothing here
    # drives one, so it goes in the target tree, where it is an input to the
    # context assembly under test rather than a place a run wrote.
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    absent = context_assembler.build_context(
        story_text=story_text, story=parsed_story(story_text), run_dir=run_dir,
        target_root=target_root, harness_root=fake_root,
        config=harness_config.load_config(target_root),
        rules=harness_config.load_rules(harness_root), workflow=WORKFLOW,
        retry_count=0)
    assert absent.get(SECTION_STATUS_KEY) is None
    rendered = context_assembler.render(
        f"x {SECTION_STATUS_PLACEHOLDER} y", absent)
    assert rendered == "x None y"
    # Control: the same assembly against the shipped harness root sets the key
    # to the partial's text, so the absence above is the missing file's doing
    # and not a key the assembly never sets.
    present, _ = _build(target_root, harness_root)
    assert present.get(SECTION_STATUS_KEY) == section_status_partial()


# --------------------------------------------------------------------------
# story-309: the text every stage that judges a run is given
# --------------------------------------------------------------------------

VERIFIER_LAYER = context_assembler.VERIFIER_LAYER
(VERIFIER_KEY,) = [key for key, file in context_assembler.SHARED_TEXTS.items()
                   if file == VERIFIER_LAYER]
VERIFIER_PLACEHOLDER = "{{" + VERIFIER_KEY + "}}"


def verifier_text_pieces() -> list[str]:
    """The verifiers' shared text in the pieces its own placeholders part it
    into, in order: what a render carries of it word for word."""
    text = context_assembler.load_template(REPO_ROOT, VERIFIER_LAYER)
    pieces = [one for one in context_assembler.PLACEHOLDER.split(text)[::2]
              if one.strip()]
    assert len(pieces) > 1, pieces
    return pieces


def pieces_missing(rendered: str) -> list[str]:
    """The pieces of the shared text `rendered` does not carry after the ones
    before them, empty where it carries the whole text in order."""
    missing, at = [], 0
    for piece in verifier_text_pieces():
        found = rendered.find(piece, at)
        if found < 0:
            missing.append(piece)
        else:
            at = found + len(piece)
    return missing


@pytest.mark.parametrize("workflow_name", sorted(SHIPPED_WORKFLOWS))
def test_the_verifiers_text_reaches_the_stage_that_judges_and_no_other(
    workflow_name, target_root, harness_root,
):
    """Under each shipped workflow the judging stage's template names the text
    once and its prompt carries every piece of it in order, the one it opens
    on once; and no other stage's template names it, and no other stage's
    prompt carries the piece it opens on. The same search over the judging
    stage's prompt reports every piece cut out of a copy of it."""
    workflow = SHIPPED_WORKFLOWS[workflow_name]
    prompts = assembled_prompts(workflow, target_root, harness_root)
    pieces = verifier_text_pieces()
    for stage in workflow["stages"]:
        template = context_assembler.load_template(harness_root, stage["prompt"])
        judges = stage["name"] == conftest.VERIFYING_STAGE
        assert template.count(VERIFIER_PLACEHOLDER) == judges, stage["name"]
        assert prompts[stage["name"]].count(pieces[0]) == judges, stage["name"]

    judging = prompts[conftest.VERIFYING_STAGE]
    assert pieces_missing(judging) == []
    for piece in pieces:
        assert piece in pieces_missing(judging.replace(piece, "", 1)), piece


@pytest.mark.parametrize(
    "workflow_name",
    [name for name in SHIPPED_WORKFLOWS if name != WORKFLOW["name"]])
def test_no_stage_of_any_other_workflow_is_given_a_placeholder_nothing_filled(
    workflow_name, target_root, harness_root,
):
    """What the run above shows of the story workflow's prompts, of every
    stage of each other one, the shared texts' own placeholders among them.
    Each template carries some, so the empty result is the render's doing."""
    workflow = SHIPPED_WORKFLOWS[workflow_name]
    prompts = assembled_prompts(workflow, target_root, harness_root)
    for stage in workflow["stages"]:
        assert context_assembler.PLACEHOLDER.search(
            context_assembler.load_template(harness_root, stage["prompt"]))
        left = context_assembler.PLACEHOLDER.findall(prompts[stage["name"]])
        assert left == [], (stage["name"], left)
