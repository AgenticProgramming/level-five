"""What reaches the planner is injected, never restated in the template.

Two stories share that subject and this module validates both, which is why
it declares two origins in `conftest.STORY_ORIGINS`:

- story-008: the planner's story *contract* is the schema file, not a copy
  of it.
- story-009: the *workflow's* stage rules — its stages, its create
  restrictions, the repository's blocked paths — reach the planner by
  injection too, and the target-root lookup the three entry points share has
  one implementation.

Written from the stories' acceptance criteria rather than from the
implementation. Both exist because prose restating a definition drifts from
it silently, so these tests prefer observable behavior over source
inspection wherever behavior is available: what `scripts/l5-plan` actually
hands to `claude --append-system-prompt-file` (captured by a fake `claude`
named as the command started in its place), what the three entry points
print and return when no
`.harness/config.yaml` exists, and what `build_context` and
`workflow_context` resolve for definitions the code has never seen.

Three properties need a control rather than an assertion:

- the required-field coverage of the rendered planner prompt must come from
  the injection. The control renders a copy of the template with both the
  story schema's and the brief schema's placeholders removed, each found from
  the schema context by its schema's title, and asserts every required name
  is missing. It renders it again with the story schema's placeholder alone
  removed and asserts the required names still found are exactly those the
  brief schema quotes, read off that schema, and that they are a proper
  subset of the required names.
- the stage, restriction and blocked-path coverage needs the same control,
  with the three workflow placeholders removed.
- the "no normative prose in planner.md" check must be able to fail. The
  control feeds the detector the prose story-008 removed and asserts it is
  flagged.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import story_diff
import conftest

import brief_filing
import context_assembler
import harness_config
import schema_validator
import story_coordinator

REPO_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = REPO_ROOT / "orchestration"
SCRIPTS = REPO_ROOT / "scripts"
SCHEMAS_DIR = REPO_ROOT / "schemas"
PLANNER = REPO_ROOT / "prompts" / "planner.md"
STORY_SCHEMA_PATH = SCHEMAS_DIR / "story.schema.json"

#: The workflow the sessions below are rendered against, stated rather than
#: left to a fallback: since story-072 l5-plan reads no configured workflow
#: key, and an invocation with no terminal and no --workflow is refused before
#: anything is invoked. It is the name this module's fixture configures, so the
#: facts these assertions read are the facts they always read.
PLANNED_WORKFLOW = "story-workflow"

#: The two stories this module validates, as `conftest.STORY_ORIGINS`
#: declares them. Every story-range call below names one of these, because a
#: module with two origins has two answers to "which commits are mine" and
#: being handed one of them silently is how a comparison ends up bounded at
#: the wrong story's commits.
STORY_008 = "tests/test_story_008_validation.py"
STORY_009 = "tests/test_story_009_validation.py"

PLACEHOLDER = re.compile(r"\{\{[a-z_]+\}\}")

# Vocabulary that states a section or field is part of the contract. "must"
# is deliberately absent: the template legitimately points at the schema
# ("the schema above says what must be present") without restating it, and
# the story asks for the statements to move, not for the pointer to go.
NORMATIVE = re.compile(r"\b(required|optional|mandatory)\b", re.IGNORECASE)

# The prose story-008 removed from planner.md, kept verbatim as the control
# for the detector below.
REMOVED_PROSE = """\
Write the approved story exactly in this shape. The shape is a
contract: the harness extracts acceptance_criteria by its top-level
key and injects it into the verifier prompt, and l5-run refuses to
execute a story artifact that is missing any required top-level
section.

A story may also carry an optional top-level stage_exceptions section,
and most do not.
"""


#: The workflow whose facts get injected, assembled by the builder in
#: `tests/conftest.py` rather than resolved out of what this repository
#: deploys. story-048 made the change, and it strengthens what the assertions
#: below can claim: their subject is *the planner template* — that it carries
#: the placeholders and that every stage name and create restriction the
#: workflow declares reaches the rendered prompt — and the workflow is the
#: input supplying those facts. Built names are ones the shipped template
#: cannot contain by accident, so "the stage name reached the render" now means
#: it was injected rather than that the word was already in the prose.
#:
#: The template itself, the schema directory and the story schema stay this
#: repository's: those are the artifacts under test, not inputs to the test.
WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        may_not_create=("tests/",)),
    conftest.workflow_stage(
        outputs=(conftest.TEST_RESULTS, conftest.TESTER_CHANGED_FILES),
        changed_files=conftest.TESTER_CHANGED_FILES,
        may_not_create=("src/",)),
    conftest.workflow_stage(
        outputs=(conftest.DOCUMENTATION_REPORT,
                 conftest.DOCUMENTER_CHANGED_FILES),
        changed_files=conftest.DOCUMENTER_CHANGED_FILES,
        # A confinement beside the two create restrictions above, so the
        # renders below inject both senses and an assertion that the rendered
        # list distinguishes them has something to distinguish. The prefix is
        # one no template of this repository names, which is what lets the
        # "states no prefix of its own" assertion above stay a real check.
        may_only_change=("packaged-modules/",)),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="planner-injection-workflow",
)


def planner_template() -> str:
    return PLANNER.read_text(encoding="utf-8")


def story_schema() -> dict:
    return json.loads(STORY_SCHEMA_PATH.read_text(encoding="utf-8"))


def schema_property_names(node: object, out: set[str] | None = None) -> set[str]:
    """Every property name the schema defines, at any depth."""
    names = set() if out is None else out
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict):
            names.update(properties)
        for value in node.values():
            schema_property_names(value, names)
    elif isinstance(node, list):
        for value in node:
            schema_property_names(value, names)
    return names


def required_property_names(node: object, out: set[str] | None = None) -> set[str]:
    """Every name appearing in a `required` list, at any depth."""
    names = set() if out is None else out
    if isinstance(node, dict):
        required = node.get("required")
        if isinstance(required, list):
            names.update(n for n in required if isinstance(n, str))
        for value in node.values():
            required_property_names(value, names)
    elif isinstance(node, list):
        for value in node:
            required_property_names(value, names)
    return names


def normative_sentences(text: str) -> list[str]:
    """Sentences that name a schema property AND state contract membership."""
    names = schema_property_names(story_schema())
    flagged = []
    for sentence in re.split(r"(?<=[.;])\s+", PLACEHOLDER.sub("", text)):
        if not NORMATIVE.search(sentence):
            continue
        words = set(re.findall(r"[a-z_]+", sentence.lower()))
        if words & names:
            flagged.append(" ".join(sentence.split()))
    return flagged


def missing_required_names(rendered: str) -> set[str]:
    """Required property names absent from the rendered prompt.

    Looked for in their quoted JSON form, which only the injected schema
    supplies — the skeleton writes the story dialect, unquoted.
    """
    return {
        name for name in required_property_names(story_schema())
        if f'"{name}"' not in rendered
    }


def rendered_planner_prompt() -> str:
    return context_assembler.render(
        planner_template(), context_assembler.schema_context(REPO_ROOT)
    )


# --------------------------------------------------------------------------
# planner.md states nothing normative of its own
# --------------------------------------------------------------------------


def test_the_planner_template_injects_the_story_schema():
    assert "{{story_schema}}" in planner_template()


def test_the_planner_template_states_no_required_section_or_field_itself():
    assert normative_sentences(planner_template()) == []


def test_the_detector_flags_the_prose_this_story_removed():
    """Control: an empty result above must mean the prose is gone, not that
    the detector cannot see it."""
    flagged = normative_sentences(REMOVED_PROSE)
    assert len(flagged) == 2
    assert any("required top-level" in s for s in flagged)
    assert any("optional top-level stage_exceptions" in s for s in flagged)


def test_the_skeleton_survives_as_an_illustration():
    text = planner_template()
    assert "story-NNN" in text and "acceptance_criteria:" in text
    assert "illustration" in text
    # The word "contract" now points at the schema, not at the skeleton.
    assert re.search(r"contract is schemas/story\.schema\.json", text)


def test_the_skeleton_names_no_field_the_schema_does_not_define():
    known = schema_property_names(story_schema())
    text = PLACEHOLDER.sub("", planner_template())
    keys = {
        match.group(1)
        for match in re.finditer(r"^\t\s*(?:- )?([a-z_]+):", text, re.MULTILINE)
    }
    assert keys, "no skeleton keys found — the skeleton is indented with tabs"
    assert keys <= known, keys - known


def test_the_stage_exceptions_ask_first_guidance_survives():
    text = planner_template()
    assert "stage_exceptions" in text
    assert "without asking the developer first" in text


# --------------------------------------------------------------------------
# The rendered prompt carries the schema
# --------------------------------------------------------------------------


def test_the_rendered_prompt_carries_the_schema_file_verbatim():
    assert STORY_SCHEMA_PATH.read_text(encoding="utf-8") in rendered_planner_prompt()


def test_the_rendered_prompt_has_no_leftover_placeholder():
    assert PLACEHOLDER.search(rendered_planner_prompt()) is None


def test_every_required_property_name_reaches_the_rendered_prompt():
    required = required_property_names(story_schema())
    assert required, "the story schema yielded no required property name"
    assert missing_required_names(rendered_planner_prompt()) == set()


def _is_a_schema_titled(text: str, title: str) -> bool:
    try:
        document = json.loads(text)
    except ValueError:
        return False
    return isinstance(document, dict) and document.get("title") == title


def context_key_of(context: dict, schema: dict) -> str:
    """The key a schema context injects `schema` under: the one entry whose
    document carries that schema's title, found rather than typed, so neither
    the key nor the placeholder built from it is spelled here."""
    found = [key for key, text in context.items()
             if _is_a_schema_titled(text, schema["title"])]
    assert len(found) == 1, sorted(context)
    return found[0]


def placeholder_of(key: str) -> str:
    return "{{" + key + "}}"


def test_the_coverage_comes_from_the_injection_and_not_from_leftover_prose():
    """Negative control: strip the placeholder and the coverage collapses.

    Since story-261 the template also injects the story-brief schema, for the
    own_brief block a session given request text writes, and that file quotes
    a few of the same property names. So the collapse is asserted twice. With
    both schema placeholders stripped, every required name goes missing, so no
    coverage comes from the template's own prose. With the story schema alone
    stripped, the names still found are exactly the ones the brief schema
    quotes, read off that schema rather than listed, and they are a proper
    subset of the required names, so the story schema's own collapse is real.
    Both placeholders are found from the schema context by the schemas' own
    titles, so this control spells neither.
    """
    required = required_property_names(story_schema())
    context = context_assembler.schema_context(REPO_ROOT)
    story_placeholder = placeholder_of(context_key_of(context, story_schema()))
    brief_schema_key = context_key_of(context, schema_validator.load_schema(
        brief_filing.BRIEF_SCHEMA, REPO_ROOT))
    brief_placeholder = placeholder_of(brief_schema_key)
    for placeholder in (story_placeholder, brief_placeholder):
        assert placeholder in planner_template(), placeholder
    neither = (planner_template().replace(story_placeholder, "")
               .replace(brief_placeholder, ""))
    assert missing_required_names(context_assembler.render(neither, context)) \
        == required
    quoted_by_the_brief_schema = {
        name for name in required if f'"{name}"' in context[brief_schema_key]
    }
    assert quoted_by_the_brief_schema < required
    stripped = planner_template().replace(story_placeholder, "")
    rendered = context_assembler.render(stripped, context)
    assert missing_required_names(rendered) == required - quoted_by_the_brief_schema


# --------------------------------------------------------------------------
# l5-plan renders the template and passes it through --append-system-prompt
# --------------------------------------------------------------------------


@pytest.fixture
def captured_plan_argv(tmp_path: Path) -> list[str]:
    """Run scripts/l5-plan with a fake `claude` and capture its argv.

    Since story-009, l5-plan locates the target repository the way l5-run
    does, so the fixture provides a minimal .harness/config.yaml; the
    refusal path is covered by story-009's half of this module."""
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "config.yaml").write_text(
        # tests_dir is what the implementer's create restriction
        # resolves to, so a target that declares none has no
        # restriction for the planner prompt to carry.
        "workflow: story-workflow\ntests_dir: tests/\n", encoding="utf-8"
    )
    # Since story-117 the whole of planning happens in a worktree cut from the
    # base, so the directory l5-plan is invoked in has to be a repository with
    # the configuration committed in it — the worktree reads its own copy.
    conftest.init_repository(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv_path = tmp_path / "argv.json"
    fake = bin_dir / "claude"
    fake.write_text(
        "import json, sys\n"
        f"open({str(argv_path)!r}, 'w').write(json.dumps(sys.argv))\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    # Named as the command started in place of `claude` and run through the
    # interpreter, the shared fake both systems start.
    env = conftest.fake_claude_environment(
        fake, dict(os.environ))
    # The session states the workflow it is rendered against. This module's
    # subject is what the planner prompt carries, not how a workflow is chosen,
    # and since story-072 an invocation with no terminal and no --workflow is
    # refused rather than falling back to the configured name.
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "l5-plan"),
         "--workflow", PLANNED_WORKFLOW, "a story request"],
        env=env, capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(argv_path.read_text(encoding="utf-8"))


def test_l5_plan_starts_an_interactive_session_with_the_request(captured_plan_argv):
    assert Path(captured_plan_argv[0]).name == "claude"
    # Since story-279 the session is handed its prompt in a file.
    assert "--append-system-prompt-file" in captured_plan_argv
    assert captured_plan_argv[-1] == "Story request: a story request"
    assert "--permission-mode" in captured_plan_argv


def test_l5_plan_passes_the_rendered_prompt_not_the_raw_template(captured_plan_argv):
    prompt = Path(captured_plan_argv[
        captured_plan_argv.index("--append-system-prompt-file") + 1]).read_text(
            encoding="utf-8")
    assert prompt != planner_template()
    assert PLACEHOLDER.search(prompt) is None
    assert STORY_SCHEMA_PATH.read_text(encoding="utf-8") in prompt
    assert missing_required_names(prompt) == set()


def test_l5_plan_requires_a_target_repository(tmp_path):
    """Superseded by story-009, which inverted this test: l5-plan now reads
    the target's config to learn which workflow to inject, so with no
    .harness/config.yaml here or above it refuses instead of planning."""
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "l5-plan"),
         "--workflow", PLANNED_WORKFLOW, "a story request"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode != 0
    assert "config.yaml" in result.stderr


def test_l5_plan_adds_no_second_substitution_implementation():
    source = (REPO_ROOT / "scripts" / "l5-plan").read_text(encoding="utf-8")
    assert "context_assembler.render" in source
    assert "context_assembler.schema_context" in source
    assert "re.sub" not in source and ".replace(" not in source


# --------------------------------------------------------------------------
# One schema-context implementation, and build_context unchanged
# --------------------------------------------------------------------------


def test_the_schemas_glob_appears_once_in_context_assembler():
    source = (ORCHESTRATION / "context_assembler.py").read_text(encoding="utf-8")
    assert source.count('glob("*.schema.json")') == 1
    assert source.count("schemas") >= 1


def test_build_context_uses_the_same_schema_context_function():
    source = (ORCHESTRATION / "context_assembler.py").read_text(encoding="utf-8")
    body = source.split("def build_context")[1]
    # Handed the harness root and, beside it, the target's list of brief kinds.
    assert re.search(r"schema_context\(\s*harness_root,", body)


def test_schema_context_maps_every_schema_file_to_its_placeholder_name():
    context = context_assembler.schema_context(REPO_ROOT)
    expected = {
        path.name[: -len(".schema.json")].replace("-", "_") + "_schema":
            path.read_text(encoding="utf-8")
        for path in SCHEMAS_DIR.glob("*.schema.json")
    }
    # Beside the schema files, exactly the renderings of the kinds a brief may
    # be filed under, which the same call makes from the vocabulary.
    assert context == {**expected,
                       **context_assembler.brief_category_context(REPO_ROOT)}
    assert all(isinstance(value, str) for value in context.values())


def test_build_context_still_resolves_every_stage_schema_placeholder(
    target_root, harness_root
):
    import harness_config
    import schema_validator
    import story_parser

    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text()
    context = context_assembler.build_context(
        story_text=story_text,
        story=story_parser.parse(story_text, schema_validator.load_schema("story")),
        run_dir=run_dir,
        target_root=target_root,
        harness_root=harness_root,
        config=harness_config.load_config(target_root),
        rules={"blocked_paths": [".git/"], "max_retries": 3},
        workflow=WORKFLOW,
        retry_count=0,
    )
    for path in SCHEMAS_DIR.glob("*.schema.json"):
        key = path.name[: -len(".schema.json")].replace("-", "_") + "_schema"
        assert context[key] == path.read_text(encoding="utf-8"), key

    for name in ("story-implementer.md", "story-tester.md", "story-verifier.md"):
        rendered = context_assembler.render(
            context_assembler.load_template(harness_root, name), context
        )
        assert PLACEHOLDER.search(rendered) is None, name


# --------------------------------------------------------------------------
# What story-008 leaves alone
# --------------------------------------------------------------------------


def test_every_committed_story_artifact_still_parses():
    import schema_validator
    import story_parser

    stories = sorted((REPO_ROOT / ".harness" / "stories").glob("*.yaml"))
    assert stories
    schema = schema_validator.load_schema("story")
    for path in stories:
        parsed = story_parser.parse(path.read_text(encoding="utf-8"), schema)
        assert parsed["story"]["id"], path.name


# ==========================================================================
# story-009: the workflow's own facts reach the planner the same way
# ==========================================================================


#: The placeholder carrying the restrictions is named for what a restriction
#: *is* rather than for one of its senses: the workflow declares two, and
#: rendering a confinement under a creation label would state the rule wrongly
#: to every agent that reads the prompt. Derived nowhere — this is the name the
#: template and the assembler have to agree on, and the two assertions below
#: are what holds them to it.
RESTRICTIONS_PLACEHOLDER = "{{stage_path_restrictions}}"

NEW_PLACEHOLDERS = (
    "{{workflow_stages}}",
    RESTRICTIONS_PLACEHOLDER,
    "{{blocked_paths}}",
)

NO_CONFIG_MESSAGE = (f"No {harness_config.CONFIG_PATH} found here or above. "
                     "Run l5-init first.")

#: Every entry point that resolves a target repository, with the arguments an
#: ordinary invocation gives it. Two assertions below read this — that each one
#: calls the shared lookup, and that each one refuses identically without a
#: config — so a script added here is a script both of them cover.
ENTRY_POINTS = (
    ("l5-run", ("--story", "story-001")),
    ("l5-status", ()),
    ("l5-plan", ("a story request",)),
    ("l5-sync", ()),
    ("l5-watch", ()),
)


def workflow() -> dict:
    """The workflow whose facts the injection carries — the one built above."""
    return WORKFLOW


def rules() -> dict:
    """The shipped execution rules, refused if they block no path: every
    assertion that the rendered prompt lists the blocked paths passes on an
    empty list."""
    loaded = harness_config.load_rules(REPO_ROOT)
    assert loaded["blocked_paths"], "the shipped rules declare no blocked path"
    return loaded


def stage_names() -> list[str]:
    """The built workflow's stage names, refused if there are none: every
    assertion that a name reached the render, or stayed out of the template,
    passes on an empty list."""
    names = [stage["name"] for stage in workflow()["stages"]]
    assert names, "the built workflow defines no stage"
    return names


def declared_restrictions() -> list:
    """Every path restriction the built workflow declares, of either sense.

    Read through `story_coordinator.stage_restrictions` — the one derivation
    the injection itself reads — rather than by matching a declaration key
    here, so a module asserting that a restriction reached the prompt is asking
    the same question the assembler answered. A restriction carries its own
    wording, which is what the assertions below look for in a rendered line.

    Refused unless it holds restrictions of both senses: every assertion that
    a restriction reached the render passes on an empty list, and one telling
    the senses apart has nothing to tell apart without both.
    """
    restrictions = story_coordinator.stage_restrictions(workflow()["stages"])
    assert {restriction.sense for restriction in restrictions} >= {
        story_coordinator.CREATE_RESTRICTION, story_coordinator.CONFINEMENT}, (
        "the built workflow does not declare a restriction of each sense")
    return restrictions


def full_context() -> dict:
    context = context_assembler.schema_context(REPO_ROOT)
    context.update(context_assembler.workflow_context(workflow(), rules()))
    return context


def rendered_prompt_with_workflow_facts() -> str:
    """The planner prompt rendered with the workflow facts injected too.

    Distinct from `rendered_planner_prompt` above, which renders the schema
    context alone: story-008's coverage assertions are about what the schema
    injection supplies, and story-009's about what the workflow injection
    does. Two contexts, so two renderings.
    """
    return context_assembler.render(planner_template(), full_context())


def missing_stage_names(rendered: str, names: list[str] | None = None) -> set[str]:
    """Stage names the rendered prompt does not carry.

    `names` defaults to the built workflow's, which is what every assertion
    rendering the template here injects. The one end-to-end case below drives
    `l5-plan`, which resolves its own harness root and so injects the facts
    *this repository deploys*; it passes those names in rather than being
    handed a set the run never saw.
    """
    return {
        name for name in (stage_names() if names is None else names)
        if not re.search(rf"\b{name}\b", rendered)
    }


def missing_restrictions(
    rendered: str, restrictions: list | None = None,
) -> set[str]:
    """The wordings of restrictions no single line of the prompt states.

    A restriction is looked for as the sentence it states — its stage, its
    prefix and the words of its sense together on one line — rather than as a
    (stage, prefix) coincidence, because the two senses differ in nothing else:
    a stage confined to a directory and a stage forbidden to create in it name
    the same pair and mean opposite things. Answering in wordings is what makes
    the assertions below able to tell them apart.

    Lines belonging verbatim to an injected schema file are not counted: a
    schema description that happens to mention a stage beside a prefix (the
    story schema's stage_exceptions prose does) is not the workflow stating
    its restriction.

    `restrictions` defaults to the built workflow's, for the reason
    `missing_stage_names` records.
    """
    schema_lines = {
        line
        for path in (REPO_ROOT / "schemas").glob("*.schema.json")
        for line in path.read_text(encoding="utf-8").splitlines()
    }
    lines = [line for line in rendered.splitlines() if line not in schema_lines]
    declared = declared_restrictions() if restrictions is None else restrictions
    return {
        restriction.wording
        for restriction in declared
        if not any(restriction.wording in line for line in lines)
    }


def missing_blocked_paths(rendered: str) -> set[str]:
    return {path for path in rules()["blocked_paths"] if path not in rendered}


def run_script(name: str, *args: str, cwd: Path, env: dict | None = None
               ) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=60,
    )


# --------------------------------------------------------------------------
# planner.md states no workflow fact of its own
# --------------------------------------------------------------------------


def test_the_template_names_no_workflow_stage_of_its_own():
    text = PLACEHOLDER.sub("", planner_template())
    for name in stage_names():
        assert not re.search(rf"\b{name}\b", text), name


def test_the_template_names_no_restricted_prefix_of_its_own():
    text = PLACEHOLDER.sub("", planner_template())
    for restriction in declared_restrictions():
        for path in restriction.paths:
            assert path not in text, path


def test_the_template_carries_the_three_workflow_placeholders():
    text = planner_template()
    for placeholder in NEW_PLACEHOLDERS:
        assert placeholder in text, placeholder


#: The placeholder `config_context` resolves to the target's tests directory.
#: Since story-174 the planner template carries it beside the three above, so
#: the backstop is told the directory rather than left to recognise it from a
#: restriction's prefix. Derived nowhere, for the same reason as the others.
TESTS_DIR_PLACEHOLDER = "{{tests_dir}}"

#: A tests directory no template of this repository could name by accident,
#: for the renders below: "the directory reached the prompt" then means it was
#: injected rather than already in the prose.
PROBE_TESTS_DIR = "zzz-spec/"


def names_on_its_own_line(rendered: str, value: str) -> bool:
    """Whether the rendered prompt carries `value` as a line of its own — the
    form the standalone placeholder renders in, and one a restriction line
    (which names the directory after its stage and its sense) never takes.
    Reading it this way is what lets a prompt whose restrictions also resolve
    to the directory show whether the fact line is there."""
    return re.search(rf"^{re.escape(value)}$", rendered, re.MULTILINE) is not None


def test_the_template_carries_the_tests_dir_placeholder_and_no_literal_directory():
    """The template names the directory by placeholder only: rendered against
    a configuration declaring a probe directory, the prompt carries it on a
    line of its own; with the placeholder stripped, the same render carries
    it nowhere — so the line is the injection's and not the prose's. The
    stripped template also names neither the probe nor this repository's own
    configured directory anywhere."""
    text = planner_template()
    assert text.count(TESTS_DIR_PLACEHOLDER) == 1
    context = full_context()
    context.update(context_assembler.config_context(
        {"tests_dir": PROBE_TESTS_DIR}))
    rendered = context_assembler.render(text, context)
    assert names_on_its_own_line(rendered, PROBE_TESTS_DIR)

    stripped = text.replace(TESTS_DIR_PLACEHOLDER, "")
    assert stripped != text
    rendered = context_assembler.render(stripped, context)
    assert PROBE_TESTS_DIR not in rendered
    prose = PLACEHOLDER.sub("", text)
    assert PROBE_TESTS_DIR not in prose
    assert conftest.repository_config()["tests_dir"] not in prose


def test_config_context_renders_an_absent_tests_directory_as_none():
    """The optional-placeholder convention the template's fact line says it
    follows: a target declaring no tests directory renders the line as None,
    and leaves no placeholder behind."""
    context = full_context()
    context.update(context_assembler.config_context({}))
    assert context["tests_dir"] is None
    rendered = context_assembler.render(planner_template(), context)
    assert PLACEHOLDER.search(rendered) is None
    assert names_on_its_own_line(rendered, "None")


def test_the_skeleton_stage_field_description_stays():
    assert "stage: <the workflow stage expected to change it>" in planner_template()


def test_the_stage_exceptions_guidance_stays_in_the_template():
    """Injection replaces the statement of which stage is restricted on which
    path, not the planner's judgement about exceptions."""
    text = planner_template()
    assert "without asking the developer first" in text
    assert "stage_exceptions" in text
    assert "lifts one of those restrictions" in text


# --------------------------------------------------------------------------
# The rendered prompt carries every workflow fact
# --------------------------------------------------------------------------


def test_the_rendered_prompt_names_every_stage_the_workflow_defines():
    assert missing_stage_names(rendered_prompt_with_workflow_facts()) == set()


def test_the_rendered_prompt_states_every_declared_create_restriction():
    assert missing_restrictions(rendered_prompt_with_workflow_facts()) == set()


def test_the_rendered_prompt_lists_every_blocked_path_as_repository_wide():
    rendered = rendered_prompt_with_workflow_facts()
    assert missing_blocked_paths(rendered) == set()
    assert "repository-wide" in rendered
    assert "not per story" in rendered


def test_the_rendered_prompt_with_workflow_facts_has_no_leftover_placeholder():
    assert PLACEHOLDER.search(rendered_prompt_with_workflow_facts()) is None


def blocked_paths_the_template_names_itself() -> set[str]:
    """The blocked paths `planner.md` spells in its own prose.

    The same aliasing the stage names already have: two injections into one
    template, and a stripped render still carries whatever the *other* one
    supplied, and whatever the template's own prose names. The stories
    directory the planner writes its artifact into is not such a path: since
    the story planned from the brief filed under 668 the template names it by
    a placeholder filled from the target's configuration, so the strip takes
    it with the rest, and the template may name no blocked path at all.
    Derived from the template rather than listed, so a path its prose starts
    or stops naming changes the exception rather than needing this test
    edited.
    """
    prose = PLACEHOLDER.sub("", planner_template())
    return {path for path in rules()["blocked_paths"] if path in prose}


def test_the_workflow_fact_coverage_comes_from_the_injection_not_leftover_prose():
    """Negative control: strip the three placeholders and every coverage
    check above must lose ground. A coverage assertion that passes against a
    stripped template proves nothing."""
    stripped = planner_template()
    for placeholder in NEW_PLACEHOLDERS:
        stripped = stripped.replace(placeholder, "")
    rendered = context_assembler.render(stripped, full_context())
    assert missing_stage_names(rendered) != set()
    assert missing_restrictions(rendered) == {
        restriction.wording for restriction in declared_restrictions()}

    aliased = blocked_paths_the_template_names_itself()
    # The collapse has to be real: some blocked path must go missing, or the
    # equality below would hold against a template that names all of them.
    assert aliased < set(rules()["blocked_paths"])
    assert missing_blocked_paths(rendered) == set(rules()["blocked_paths"]) - aliased


# --------------------------------------------------------------------------
# workflow_context is a function over the definitions, not over this workflow
# --------------------------------------------------------------------------


def test_workflow_context_renders_a_workflow_the_code_has_never_seen():
    unseen_workflow = {"stages": [
        {"name": "alpha"},
        {"name": "beta", "may_not_create": ["docs/", "src/"]},
    ]}
    context = context_assembler.workflow_context(
        unseen_workflow, {"blocked_paths": ["vendored/"]}
    )
    assert context["workflow_stages"] == "- alpha\n- beta"
    lines = context["stage_path_restrictions"].splitlines()
    assert all("beta" in line for line in lines)
    assert "docs/" in lines[0] and "src/" in lines[1]
    assert "alpha" not in context["stage_path_restrictions"]
    assert context["blocked_paths"] == "- vendored/"


def test_workflow_context_renders_each_sense_in_its_own_wording():
    """One line per declared restriction, and the two senses are distinguishable.

    The same stage and the same prefix under each key, so nothing but the sense
    differs between the two lines: if the rendering read a prefix rather than
    the restriction, the two would come out identical and this could not tell
    them apart. Neither wording is spelled here — both are the restriction's
    own, read through the derivation the assembler reads.
    """
    unseen_workflow = {"stages": [
        {"name": "alpha", "may_not_create": ["shared/"]},
        {"name": "beta", "may_only_change": ["shared/"]},
    ]}
    lines = context_assembler.workflow_context(
        unseen_workflow, {}
    )["stage_path_restrictions"].splitlines()
    wordings = [restriction.wording for restriction
                in story_coordinator.stage_restrictions(
                    unseen_workflow["stages"])]
    assert len(lines) == len(wordings)
    assert [line.removeprefix("- ") for line in lines] == wordings
    assert wordings[0] != wordings[1]


def test_workflow_context_renders_absent_declarations_as_none():
    context = context_assembler.workflow_context(
        {"stages": [{"name": "solo"}]}, {}
    )
    assert context["stage_path_restrictions"] is None
    assert context["blocked_paths"] is None
    rendered = context_assembler.render(RESTRICTIONS_PLACEHOLDER, context)
    assert rendered == "None"


def test_workflow_context_and_build_context_render_blocked_paths_identically(
    target_root, harness_root
):
    import schema_validator
    import story_parser

    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text()
    the_rules = rules()
    built = context_assembler.build_context(
        story_text=story_text,
        story=story_parser.parse(story_text, schema_validator.load_schema("story")),
        run_dir=run_dir,
        target_root=target_root,
        harness_root=harness_root,
        config=harness_config.load_config(target_root),
        rules=the_rules,
        workflow=WORKFLOW,
        retry_count=0,
    )
    injected = context_assembler.workflow_context(workflow(), the_rules)
    assert built["blocked_paths"] == injected["blocked_paths"]

    # Derived from the rules this assertion loaded and both renders consumed,
    # not restated: the claim here is that the two renders agree, and a
    # literal listing of the blocked paths would be a typed copy of a declared
    # value rather than part of that claim.
    expected = "\n".join(f"- {path}" for path in the_rules["blocked_paths"])
    assert the_rules["blocked_paths"], "an emptied rule set renders nothing"
    assert built["blocked_paths"] == expected


# --------------------------------------------------------------------------
# l5-plan reads the target repository and refuses to start without one
# --------------------------------------------------------------------------


@pytest.fixture
def plan_capture(tmp_path: Path):
    """A fake `claude` plus a minimal target repository, returning a
    callable that runs l5-plan from a chosen directory and reports (result,
    captured argv or None)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv_path = tmp_path / "argv.json"
    fake = bin_dir / "claude"
    fake.write_text(
        "import json, sys\n"
        f"open({str(argv_path)!r}, 'w').write(json.dumps(sys.argv))\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    env = conftest.fake_claude_environment(
        fake, dict(os.environ))

    def run_plan(cwd: Path):
        # States the workflow it renders against, for the reason every other
        # invocation in this module does: the subject is what the prompt
        # carries, and since story-072 a session with no terminal and no
        # --workflow is refused rather than taking the configured name.
        result = run_script("l5-plan", "--workflow", PLANNED_WORKFLOW,
                            "a story request", cwd=cwd, env=env)
        argv = (json.loads(argv_path.read_text(encoding="utf-8"))
                if argv_path.is_file() else None)
        return result, argv

    return run_plan


def test_l5_plan_injects_the_workflow_facts_into_the_session_prompt(
    plan_capture, tmp_path
):
    """End to end: the prompt handed to `claude --append-system-prompt` from a
    real target repository carries every stage, restriction, and blocked path,
    with the story schema still injected beside them."""
    project = tmp_path / "project"
    (project / ".harness").mkdir(parents=True)
    (project / ".harness" / "config.yaml").write_text(
        # tests_dir is what the implementer's create restriction
        # resolves to, so a target that declares none has no
        # restriction for the planner prompt to carry.
        "workflow: story-workflow\ntests_dir: tests/\n", encoding="utf-8"
    )
    nested = project / "src" / "deep"
    nested.mkdir(parents=True)
    # A repository, because since story-117 the whole of planning happens in a
    # worktree cut from the base — so a target that is not one is a target no
    # plan can be written in, and the invocation is refused above everything
    # this test is about.
    conftest.init_repository(project)

    result, argv = plan_capture(nested)
    assert result.returncode == 0, result.stderr
    assert argv is not None
    # Since story-279 the session is handed its prompt in a file.
    prompt = Path(argv[argv.index("--append-system-prompt-file") + 1]).read_text(
        encoding="utf-8")
    # `l5-plan` resolves its own harness root, so the facts it injects are the
    # ones this repository deploys rather than the ones built above, resolved
    # against the *project's* configuration — a restriction written as a token
    # resolves to what that target configures, and one whose key the target
    # leaves unset resolves out. The expectation is read off that same load,
    # so the assertion compares the render against what the run actually had
    # to inject.
    deployed = harness_config.load_workflow(
        REPO_ROOT, "story-workflow", harness_config.load_config(project))
    deployed_names = [stage["name"] for stage in deployed["stages"]]
    deployed_restrictions = story_coordinator.stage_restrictions(
        deployed["stages"])
    assert deployed_names and deployed_restrictions      # the control
    assert missing_stage_names(prompt, deployed_names) == set()
    assert missing_restrictions(prompt, deployed_restrictions) == set()
    assert missing_blocked_paths(prompt) == set()
    # Since story-174 the prompt also names the tests directory the project
    # configures, on a line of its own — the restriction lines above resolve
    # to the same directory, which is why it is read as a line rather than as
    # a substring. The value is the project's configured one, read back off
    # its configuration rather than restated.
    assert names_on_its_own_line(
        prompt, harness_config.load_config(project)["tests_dir"])
    assert PLACEHOLDER.search(prompt) is None
    schema_text = (REPO_ROOT / "schemas" / "story.schema.json").read_text(
        encoding="utf-8"
    )
    assert schema_text in prompt
    assert argv[-1] == "Story request: a story request"


def test_l5_plan_names_the_tests_directory_the_target_configures(
    plan_capture, tmp_path
):
    """End to end against a target whose tests directory this repository's
    template and configuration could not have supplied: the session prompt
    names it on a line of its own, and the deployed restrictions resolve to
    the same directory — so the planner's backstop is told the directory the
    restrictions are about, rather than left to guess it. The control is the
    assertion above on the template: with the placeholder stripped the
    directory reaches no line of its own."""
    project = tmp_path / "project"
    (project / ".harness").mkdir(parents=True)
    (project / ".harness" / "config.yaml").write_text(
        f"workflow: story-workflow\ntests_dir: {PROBE_TESTS_DIR}\n",
        encoding="utf-8")
    conftest.init_repository(project)

    result, argv = plan_capture(project)
    assert result.returncode == 0, result.stderr
    assert argv is not None
    # Since story-279 the session is handed its prompt in a file.
    prompt = Path(argv[argv.index("--append-system-prompt-file") + 1]).read_text(
        encoding="utf-8")
    assert names_on_its_own_line(prompt, PROBE_TESTS_DIR)
    deployed = harness_config.load_workflow(
        REPO_ROOT, "story-workflow", harness_config.load_config(project))
    deployed_restrictions = story_coordinator.stage_restrictions(deployed["stages"])
    assert PROBE_TESTS_DIR in {path for r in deployed_restrictions
                               for path in r.paths}
    assert missing_restrictions(prompt, deployed_restrictions) == set()
    assert PLACEHOLDER.search(prompt) is None


#: A stories directory no template or configuration of this repository names,
#: for the sessions below: a prompt telling the planner to write into it was
#: told what the target configures, and not anything already in the prose.
PROBE_STORIES_DIR = "zzz-plans/held-here"


def artifact_paths_under(prompt: str, stories_dir: str) -> list[str]:
    """Every path to a story artifact directly under `stories_dir` that the
    prompt names."""
    return re.findall(rf"(?<![\w./-]){re.escape(stories_dir)}/[^\s/]+\.yaml\b", prompt)


def test_a_planning_session_is_told_to_write_its_artifact_into_the_stories_directory_the_target_configures(
    plan_capture, tmp_path
):
    """End to end, in two targets. One configuring a stories directory this
    repository's template and configuration could not have supplied is told
    to write its artifact there, and into no other directory; one configuring
    none is told the default directory, as before, which is also the control
    showing the same reading finds the default where a prompt names it."""
    told = {}
    for name, line in (("configured", f"stories_dir: {PROBE_STORIES_DIR}\n"),
                       ("configuring-none", "")):
        project = tmp_path / name
        config = project.joinpath(*harness_config.CONFIG_PATH.parts)
        config.parent.mkdir(parents=True)
        config.write_text(f"workflow: story-workflow\n{line}", encoding="utf-8")
        conftest.init_repository(project)

        result, argv = plan_capture(project)
        assert result.returncode == 0, result.stderr
        assert argv is not None
        told[name] = Path(argv[argv.index("--append-system-prompt-file") + 1]
                          ).read_text(encoding="utf-8")

    default = harness_config.DEFAULT_STORIES_DIR
    assert artifact_paths_under(told["configured"], PROBE_STORIES_DIR)
    assert artifact_paths_under(told["configured"], default) == []
    assert artifact_paths_under(told["configuring-none"], default)
    assert artifact_paths_under(told["configuring-none"], PROBE_STORIES_DIR) == []


def test_l5_plan_without_a_target_repository_exits_nonzero_and_starts_no_session(
    plan_capture, tmp_path
):
    bare = tmp_path / "nowhere"
    bare.mkdir()
    result, argv = plan_capture(bare)
    assert result.returncode != 0
    assert NO_CONFIG_MESSAGE in result.stderr
    assert argv is None, "l5-plan started a session with no target repository"


# --------------------------------------------------------------------------
# One walk-up loop, and the entry points behave as before the extraction
# --------------------------------------------------------------------------


def test_find_target_root_lives_in_harness_config():
    nested_probe = REPO_ROOT / "orchestration"
    assert harness_config.find_target_root(nested_probe) == REPO_ROOT


def test_find_target_root_exits_with_the_no_config_message(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        harness_config.find_target_root(tmp_path)
    assert str(excinfo.value) == NO_CONFIG_MESSAGE


def test_every_entry_point_resolving_a_target_calls_the_shared_lookup():
    """Named for what it checks rather than for how many scripts it iterates.

    Its name counted them when it was written, and every script added since
    made the count wrong, which is the drift a count in a name always has: the
    name and the list said the same thing, and only one of them moved.
    """
    for name, _ in ENTRY_POINTS:
        source = (SCRIPTS / name).read_text(encoding="utf-8")
        assert "harness_config.find_target_root(Path.cwd())" in source, name


def test_the_walk_up_loop_appears_exactly_once_in_the_repository():
    hits = []
    for path in sorted(list(ORCHESTRATION.glob("*.py")) + list(SCRIPTS.iterdir())):
        if path.is_file() and "start.parents" in path.read_text(encoding="utf-8"):
            hits.append(path.name)
    assert hits == ["harness_config.py"]


@pytest.mark.parametrize("script,args", ENTRY_POINTS)
def test_each_entry_point_fails_identically_with_no_config(tmp_path, script, args):
    """The message and exit status are byte-for-byte what l5-run produced
    before the extraction, for every caller."""
    result = run_script(script, *args, cwd=tmp_path)
    assert result.returncode == 1
    assert result.stderr.strip() == NO_CONFIG_MESSAGE
    assert result.stdout == ""


def test_l5_run_still_finds_the_target_root_from_a_subdirectory(target_root):
    """Behavior-level proof the extracted lookup still walks up: a pre-flight
    refusal (an exception naming an unknown stage) reaches l5-run run from a
    nested directory, which requires the config lookup to have succeeded."""
    story = target_root / ".harness" / "stories" / "story-001.yaml"
    story.write_text(
        story.read_text()
        + "\nstage_exceptions:\n  - stage: reviewer\n    create: tests/\n"
          "    reason: why\n",
        encoding="utf-8",
    )
    nested = target_root / "src" / "deep"
    nested.mkdir(parents=True)
    result = run_script("l5-run", "--story", "story-001", cwd=nested)
    assert result.returncode == 1
    assert "reviewer" in result.stderr
    assert NO_CONFIG_MESSAGE not in result.stderr
