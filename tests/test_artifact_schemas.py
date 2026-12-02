"""Independent validation for story-004: machine-readable artifact schemas.

Validates the acceptance criteria from the artifacts outward — the shipped
schema files, the workflow declaration, the validator's error strings, and
the coordinator's escalation path — using its own fake runner rather than
the ones in test_story_coordinator.py or test_changed_files_records.py.

Every fixture here is inline. Nothing reads the repository's .harness/runs/,
which is gitignored and absent in CI.
"""
import inspect
import json
from pathlib import Path

import context_assembler
import harness_config
import conftest
import schema_validator
import story_coordinator
import story_parser
from agent_runner import AgentResult

# story-013: the inventory is declared once, in schemas/manifest.json. The
# assertions below check the declaration against the directory; they no
# longer hold a second copy of it.
SHIPPED_SCHEMAS = set(schema_validator.shipped_schemas())

ORIGINAL_STORY_SECTIONS = (
    "story",
    "tasks",
    "acceptance_criteria",
    "scope",
    "verification_requirements",
    "constraints",
)

#: The section story-087 added to the enforced set, in the position the schema
#: declares it. Kept apart from the sections above rather than folded into
#: them: that tuple is what story-005 enforced, and stating the addition
#: separately is what lets this module go on making the "unchanged since
#: story-005" claim test_story_schema_types_its_nested_shape holds the schema's
#: required list to, in exact equality against the union.
MANDATE_SECTION = ("mandate",)

ENFORCED_STORY_SECTIONS = ORIGINAL_STORY_SECTIONS + MANDATE_SECTION

#: The loaded workflow build_context has taken as a required argument
#: since story-028, which injects the workflow's own facts — its stages,
#: its create restrictions, its retry routes — into every stage prompt.
#: Read on demand rather than at import: story-013 imports this module
#: into a harness copy holding only orchestration/, schemas/ and tests/,
#: where workflows/ does not exist.
def workflow_definition() -> dict:
    return conftest.shipped_workflow(
        Path(context_assembler.__file__).resolve().parents[1],
        "story-workflow")


def _write(path: Path, payload) -> None:
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _workflow(harness_root: Path) -> dict:
    text = (harness_root / "workflows" / "story-workflow.json").read_text(encoding="utf-8")
    return {stage["name"]: stage for stage in json.loads(text)["stages"]}


# --------------------------------------------------------------------------
# The workflow definition owns the artifact-to-schema mapping
# --------------------------------------------------------------------------


def test_writing_stages_declare_a_schema_for_every_json_artifact(harness_root):
    """Every stage of the loaded definition that declares a JSON output
    declares a schemas map covering its JSON outputs and naming shipped
    schemas."""
    writing = {name: stage for name, stage in _workflow(harness_root).items()
               if any(o.endswith(".json") for o in stage.get("outputs", []))}
    assert writing, "no stage of the loaded definition declares a JSON output"
    for name, stage in writing.items():
        declared = stage.get("schemas")
        assert declared, f"{name} declares no schemas map"
        for artifact, schema_name in declared.items():
            assert artifact.endswith(".json"), (name, artifact)
            assert schema_name in SHIPPED_SCHEMAS, (name, schema_name)
        json_outputs = [o for o in stage.get("outputs", []) if o.endswith(".json")]
        assert set(json_outputs) <= set(declared), name


def test_both_changed_files_records_share_one_schema_definition(harness_root):
    """Every stage declaring a changed-files record validates it against the
    same schema."""
    recording = [stage for stage in _workflow(harness_root).values()
                 if stage.get("changed_files")]
    assert len(recording) >= 2, "fewer than two stages declare a record"
    schemas = {stage["schemas"][stage["changed_files"]] for stage in recording}
    assert len(schemas) == 1, schemas


def test_verifier_declares_its_conditional_artifact(harness_root):
    verifier = _workflow(harness_root)[conftest.VERIFYING_STAGE]
    assert conftest.VERIFICATION_RESULT in verifier["schemas"]
    assert conftest.RETRY_GUIDANCE in verifier["schemas"]
    # The conditional artifact is declared for validation but never required.
    # The control: the same membership check finds the required verdict.
    assert conftest.RETRY_GUIDANCE not in verifier["outputs"]
    assert conftest.VERIFICATION_RESULT in verifier["outputs"]


def test_declared_schema_names_all_resolve_to_shipped_files(harness_root):
    for stage in _workflow(harness_root).values():
        for schema_name in stage.get("schemas", {}).values():
            path = harness_root / "schemas" / f"{schema_name}.schema.json"
            assert path.is_file(), schema_name
            assert json.loads(path.read_text(encoding="utf-8"))["title"] == schema_name


def test_the_validation_step_hard_codes_no_artifact_or_schema_name():
    """The mapping lives in the workflow, so the coordinator names nothing."""
    source = inspect.getsource(story_coordinator._schema_violation)
    # Prose is free to name examples; only executable lines are constrained.
    lines, in_docstring = [], False
    for line in source.splitlines():
        if line.lstrip().startswith('"""'):
            in_docstring = not in_docstring
            continue
        if not in_docstring and not line.lstrip().startswith("#"):
            lines.append(line)
    body = "\n".join(lines)
    assert 'stage.get("schemas"' in body    # the stripping left the real code
    assert ".json" not in body
    for schema_name in SHIPPED_SCHEMAS:
        assert schema_name not in body


# --------------------------------------------------------------------------
# The shipped schemas
# --------------------------------------------------------------------------


def test_schemas_directory_holds_exactly_the_named_schemas(harness_root):
    directory = harness_root / "schemas"
    schemas = {p.name for p in directory.glob("*.schema.json")}
    assert schemas == {f"{name}.schema.json" for name in SHIPPED_SCHEMAS}
    # And nothing else is in there but the vocabularies the manifest declares
    # beside the schemas: the narrowed glob must not let a stray file past
    # that the previous iterdir() comparison would have caught.
    vocabularies = {f"{name}{schema_validator.VOCABULARY_SUFFIX}"
                    for name in schema_validator.shipped_vocabularies(harness_root)}
    present = {p.name for p in directory.iterdir()}
    assert present == schemas | vocabularies | {schema_validator.MANIFEST_NAME}


def test_every_required_field_is_also_a_declared_property(harness_root):
    """A required name absent from properties would be an unenforceable typo."""

    def check(schema: dict, where: str) -> None:
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            assert name in properties, f"{where}: required {name!r} is not a property"
        for name, subschema in properties.items():
            check(subschema, f"{where}.{name}")
        if "items" in schema:
            check(schema["items"], f"{where}[]")

    for name in sorted(SHIPPED_SCHEMAS):
        check(schema_validator.load_schema(name, harness_root), name)


def test_no_schema_constrains_a_field_the_validator_cannot_check(harness_root):
    for name in sorted(SHIPPED_SCHEMAS):
        schema = schema_validator.load_schema(name, harness_root)
        assert schema_validator.unsupported_keywords(schema) == [], name


def test_story_schema_types_its_nested_shape(harness_root):
    schema = schema_validator.load_schema("story", harness_root)
    assert tuple(schema["required"]) == ENFORCED_STORY_SECTIONS
    assert "technical_plan" in schema["properties"]
    assert "technical_plan" not in schema["required"]


# --------------------------------------------------------------------------
# Error strings: path, expectation, and found value
# --------------------------------------------------------------------------


def test_deeply_nested_error_path_names_every_step():
    """A schema of the test's own, an object holding an array of objects
    that each require a field, and an instance missing that field at the
    second index: the one error names every step down to it."""
    schema = {
        "type": "object",
        "properties": {
            "plan": {
                "type": "object",
                "properties": {
                    "changes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["file", "reason"],
                            "properties": {"file": {"type": "string"},
                                           "reason": {"type": "string"}},
                        },
                    },
                },
            },
        },
    }
    instance = {"plan": {"changes": [{"file": "a.py", "reason": "ok"},
                                     {"file": "b.py"}]}}
    errors = schema_validator.validate(instance, schema)
    assert len(errors) == 1, errors
    assert "$.plan.changes[1].reason" in errors[0]


def test_an_error_names_the_expectation_and_the_found_value(harness_root):
    schema = schema_validator.load_schema("verification-result", harness_root)
    errors = schema_validator.validate(
        {"status": "inconclusive", "retry_recommended": "yes"}, schema
    )
    joined = "\n".join(errors)
    assert "$.status" in joined and '"passed"' in joined and "inconclusive" in joined
    assert "$.retry_recommended" in joined and "expected type boolean" in joined


def test_every_violation_is_reported_not_only_the_first(harness_root):
    """An empty record is reported once for each field the schema requires,
    each error naming its field."""
    schema = schema_validator.load_schema("changed-files", harness_root)
    required = schema["required"]
    assert len(required) >= 2, "one required field cannot show a second report"
    errors = schema_validator.validate({}, schema)
    assert len(errors) == len(required), errors
    for field in required:
        assert any(f"$.{field}" in error for error in errors), (field, errors)


def test_numeric_types_are_distinguished():
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
    assert schema_validator.validate({"n": 1.5}, schema) != []
    assert schema_validator.validate({"n": 1}, schema) == []
    assert schema_validator.validate({"n": 1}, {"type": "object", "properties": {"n": {"type": "number"}}}) == []


def test_an_extra_key_anywhere_validates():
    """A two-level schema of the test's own, with required fields at each
    level, accepts an instance carrying keys it does not declare at both."""
    schema = {
        "type": "object",
        "required": ["status", "issues"],
        "properties": {
            "status": {"type": "string"},
            "issues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["issue"],
                    "properties": {"issue": {"type": "string"}},
                },
            },
        },
    }
    instance = {
        "status": "failed",
        "confidence": 0.9,
        "issues": [{"issue": "i", "evidence": ["extra"]}],
    }
    assert schema_validator.validate(instance, schema) == []
    # The control: the same instance without a required field at the inner
    # level is refused, so the acceptance is the schema being checked.
    missing = {**instance, "issues": [{"evidence": ["extra"]}]}
    assert schema_validator.validate(missing, schema) != []


# --------------------------------------------------------------------------
# Coordinator escalation
# --------------------------------------------------------------------------

VALID_CHANGED_FILES = {"modified": ["src/app.py"], "created": [], "deleted": []}
VALID_TESTER_RECORD = {"modified": [], "created": ["tests/test_app.py"], "deleted": []}
VALID_DOCUMENTER_RECORD = {"modified": [], "created": [], "deleted": []}
VALID_TEST_RESULTS = {"tests_written": 1}
VALID_VERDICT = {
    "status": "passed",
    "blocking_issues": [],
    "unverified": [],
    "retry_recommended": False,
}


#: The valid payload for each artifact a stage may declare, keyed by the names
#: the harness reads by a fixed name.
VALID_PAYLOADS = {
    conftest.CHANGED_FILES: VALID_CHANGED_FILES,
    conftest.IMPLEMENTATION_SUMMARY: "done\n",
    conftest.TEST_RESULTS: VALID_TEST_RESULTS,
    conftest.TESTER_CHANGED_FILES: VALID_TESTER_RECORD,
    conftest.VERIFICATION_RESULT: VALID_VERDICT,
    conftest.DOCUMENTATION_REPORT: "n/a\n",
    conftest.DOCUMENTER_CHANGED_FILES: VALID_DOCUMENTER_RECORD,
}


class ArtifactRunner:
    """Writes valid artifacts unless an override replaces one of them.

    What a stage writes comes off its declaration in the workflow the runs
    below load, so no stage name and no artifact name is spelled here."""

    def __init__(self, target_root: Path, story_id: str = "story-001", **overrides):
        self.run_dir = conftest.run_dir_for(target_root, story_id)
        self.overrides = overrides
        self.calls: list[str] = []
        self.stages = {stage["name"]: stage
                       for stage in workflow_definition()["stages"]}

    def _payload(self, artifact: str, stage: str):
        if artifact in self.overrides:
            return self.overrides[artifact]
        assert artifact in VALID_PAYLOADS, (
            f"no valid payload for {artifact!r}, which {stage} declares")
        return VALID_PAYLOADS[artifact]

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None, run_dir=None, effort=None):
        self.calls.append(stage)
        assert stage in self.stages, f"{stage} is not a stage the workflow declares"
        for artifact in story_coordinator.required_artifacts(self.stages[stage]):
            _write(self.run_dir / artifact, self._payload(artifact, stage))
        return AgentResult(ok=True, result_text=f"{stage} ok")


def shipped_stage_names() -> list[str]:
    """The stages of the workflow the runs below load, in order."""
    return [stage["name"] for stage in workflow_definition()["stages"]]


def stages_through_the_one_recording(record: str) -> list[str]:
    """The stages the runs below load, in order, up to and including the one
    whose changed-files record is `record`."""
    names = []
    for stage in workflow_definition()["stages"]:
        names.append(stage["name"])
        if stage.get("changed_files") == record:
            return names
    raise AssertionError(f"no stage of the loaded workflow records {record!r}")


def _escalation_texts(run_dir: Path) -> tuple[str, str]:
    return (
        (run_dir / "events.log").read_text(encoding="utf-8"),
        (run_dir / "escalation-summary.md").read_text(encoding="utf-8"),
    )


def test_verdict_missing_a_routed_field_escalates_instead_of_routing(
    target_root, harness_root
):
    """The coordinator routes on retry_recommended; without it the run stops."""
    runner = ArtifactRunner(
        target_root,
        **{conftest.VERIFICATION_RESULT: {"status": "passed", "blocking_issues": []}},
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == shipped_stage_names()

    state = json.loads((runner.run_dir / "state.json").read_text(encoding="utf-8"))
    assert state["status"] == "escalated"
    assert state["retry_count"] == 0
    assert not (runner.run_dir / "completion-report.md").exists()

    for text in _escalation_texts(runner.run_dir):
        assert conftest.VERIFICATION_RESULT in text
        assert "$.retry_recommended" in text


def test_out_of_enum_status_escalates_naming_the_allowed_values(
    target_root, harness_root
):
    runner = ArtifactRunner(
        target_root,
        **{conftest.VERIFICATION_RESULT: {"status": "flaky", "retry_recommended": False}},
    )
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 2
    _, summary = _escalation_texts(runner.run_dir)
    assert "$.status" in summary
    assert '"passed"' in summary and '"failed"' in summary
    assert "flaky" in summary


def test_unparseable_changed_files_escalates_before_the_blocked_paths_check(
    target_root, harness_root
):
    """_blocked_violation json.loads the same file; validation must run first."""
    runner = ArtifactRunner(target_root, **{conftest.CHANGED_FILES: "not json at all"})
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == stages_through_the_one_recording(conftest.CHANGED_FILES)
    _, summary = _escalation_texts(runner.run_dir)
    assert conftest.CHANGED_FILES in summary
    assert "not parseable as JSON" in summary
    assert "Traceback" not in summary


def test_a_tester_record_of_the_wrong_shape_escalates_with_its_path(
    target_root, harness_root
):
    runner = ArtifactRunner(
        target_root,
        **{conftest.TESTER_CHANGED_FILES: {"modified": [], "created": [2], "deleted": []}},
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == stages_through_the_one_recording(
        conftest.TESTER_CHANGED_FILES)
    assert json.loads((runner.run_dir / "state.json").read_text(encoding="utf-8"))["retry_count"] == 0
    for text in _escalation_texts(runner.run_dir):
        assert conftest.TESTER_CHANGED_FILES in text
        assert "$.created[0]" in text
        assert "expected type string" in text


def test_extra_keys_on_every_artifact_do_not_stop_a_run(target_root, harness_root):
    runner = ArtifactRunner(
        target_root,
        **{
            conftest.CHANGED_FILES: {**VALID_CHANGED_FILES, "notes": "extra"},
            conftest.TEST_RESULTS: {**VALID_TEST_RESULTS, "duration_s": 2.9},
            conftest.TESTER_CHANGED_FILES: {**VALID_TESTER_RECORD, "notes": ["extra"]},
            conftest.VERIFICATION_RESULT: {**VALID_VERDICT, "confidence": "high"},
        },
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 0
    assert runner.calls == shipped_stage_names()
    assert not (runner.run_dir / "escalation-summary.md").exists()


def test_valid_artifacts_route_exactly_as_before(target_root, harness_root):
    runner = ArtifactRunner(target_root)
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 0
    assert (runner.run_dir / "completion-report.md").is_file()
    # No guidance on a passing verdict. The control: the same check, made of
    # the verdict the run did write, finds it.
    assert not (runner.run_dir / conftest.RETRY_GUIDANCE).exists()
    assert (runner.run_dir / conftest.VERIFICATION_RESULT).exists()


# --------------------------------------------------------------------------
# Story sections derived from the schema
# --------------------------------------------------------------------------


def test_enforced_story_sections_are_unchanged_and_schema_derived(harness_root):
    """story-005 replaced the line-prefix check with parse-then-validate; the
    set of top-level sections enforced is still the schema's required list."""
    required = tuple(
        json.loads((harness_root / "schemas" / "story.schema.json").read_text(encoding="utf-8"))["required"]
    )
    assert set(required) - {"story"}, "the schema requires nothing to report"
    problems = story_coordinator.read_story("story:\n  id: x\n").problems
    missing = {
        problem.split(":")[0].removeprefix("$.")
        for problem in problems
        if "found it missing" in problem
    }
    missing = {section for section in missing if "." not in section}
    assert missing == set(required) - {"story"}


def test_the_section_list_tracks_the_schema_file_rather_than_a_constant(tmp_path):
    """Editing the schema changes what is enforced — proof it is not hard-coded."""
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    _write(schemas / "story.schema.json",
           {"type": "object", "required": ["story", "sentinel_section"],
            "properties": {"story": {"type": "object"}}})
    assert story_coordinator.read_story("story:\n  id: x\n", tmp_path).problems == [
        "$.sentinel_section: expected a required property, found it missing"
    ]


# --------------------------------------------------------------------------
# Prompts carry the schema, not a copy of it
# --------------------------------------------------------------------------


def stages_declaring_schemas(harness_root: Path) -> dict:
    """Every stage of the loaded definition that declares a schemas map."""
    found = {name: stage for name, stage in _workflow(harness_root).items()
             if stage.get("schemas")}
    assert found, "no stage of the loaded definition declares a schemas map"
    return found


def test_each_prompt_injects_the_schema_for_every_artifact_it_must_write(harness_root):
    for stage_name, stage in stages_declaring_schemas(harness_root).items():
        text = (harness_root / "prompts" / stage["prompt"]).read_text(encoding="utf-8")
        for artifact, schema_name in stage["schemas"].items():
            placeholder = "{{" + schema_name.replace("-", "_") + "_schema}}"
            assert placeholder in text, (stage_name, artifact)
            assert artifact in text, (stage_name, artifact)


def test_prompts_this_story_leaves_alone_carry_no_schema_placeholders(harness_root):
    # planner.md left this list in story-008, which injects {{story_schema}}
    # there deliberately; tests/test_story_008_validation.py holds that
    # property now. The assertion is unchanged for the prompts still without
    # schema injection. documenter.md left the list in story-044, which gave
    # the documenter a changed-files record and so injects
    # {{changed_files_schema}} there deliberately; the stage/schema sweep above
    # holds that property, because the documenter now declares a schemas map.
    # assist.md left the list in story-189, which injects {{story_brief_schema}}
    # there deliberately so the assist agent is handed the brief's shape as the
    # schema file itself; tests/test_the_assist_agent_files_a_brief.py and the
    # module story-189's tester wrote hold that property.
    for name in ("harness-layer.md",):
        text = (harness_root / "prompts" / name).read_text(encoding="utf-8")
        assert "_schema}}" not in text, name


def test_rendered_prompts_carry_the_schema_file_verbatim(
    target_root, harness_root
):
    import harness_config

    run_dir = conftest.run_dir_for(target_root, "story-001")
    run_dir.mkdir(parents=True, exist_ok=True)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
    context = context_assembler.build_context(
        story_text=story_text,
        story=story_parser.parse(story_text, schema_validator.load_schema("story")),
        run_dir=run_dir,
        target_root=target_root,
        harness_root=harness_root,
        config=harness_config.load_config(target_root),
        rules=harness_config.load_rules(harness_root),
        workflow=workflow_definition(),
        retry_count=0,
    )
    for stage_name, stage in stages_declaring_schemas(harness_root).items():
        rendered = context_assembler.render(
            context_assembler.load_template(harness_root, stage["prompt"]), context
        )
        assert "{{" not in rendered, stage_name
        for schema_name in set(stage["schemas"].values()):
            body = (harness_root / "schemas" / f"{schema_name}.schema.json").read_text(encoding="utf-8")
            assert body in rendered, (stage_name, schema_name)
        # The injected text is a usable schema, not a truncated fragment.
        assert '"$schema"' in rendered, stage_name


def test_a_missing_schemas_directory_does_not_break_context_assembly(
    target_root, tmp_path
):
    """build_context tolerates an absent schemas/ exactly as it tolerates an
    absent harness-layer.md, so a partial harness copy still assembles."""
    import harness_config

    fake_root = tmp_path / "harness"
    (fake_root / "prompts").mkdir(parents=True)
    (fake_root / "prompts" / "stage.md").write_text("Story:\n{{story}}\n")
    context = context_assembler.build_context(
        story_text="story:\n  id: story-001\n",
        story={"story": {"id": "story-001"}},
        run_dir=conftest.run_dir_for(target_root, "story-001"),
        target_root=target_root,
        harness_root=fake_root,
        config=harness_config.load_config(target_root),
        rules={"blocked_paths": [], "max_retries": 2},
        workflow=workflow_definition(),
        retry_count=0,
    )
    assert not any(key.endswith("_schema") for key in context)


# --------------------------------------------------------------------------
# Test-suite hygiene
# --------------------------------------------------------------------------


def test_no_test_reads_the_repository_run_directory(harness_root):
    """.harness/runs/ is gitignored and absent in CI; the only way a test could
    reach it is through the harness root, so no test may join the two."""
    this_file = Path(__file__).name
    for path in sorted((harness_root / "tests").glob("*.py")):
        if path.name == this_file:      # this guard quotes the patterns it forbids
            continue
        text = path.read_text(encoding="utf-8")
        for forbidden in ('harness_root / ".harness"', 'HARNESS_ROOT / ".harness"'):
            assert forbidden not in text, f"{path.name} reads {forbidden}"
