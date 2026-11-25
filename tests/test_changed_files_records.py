"""Independent validation for story-002: per-stage changed-files records.

Validates the acceptance criteria from the artifacts outward — the workflow
definition, the prompt templates, and the coordinator's declaration-driven
blocked-path enforcement — using its own fake runner rather than the one in
test_story_coordinator.py.
"""
import json
import posixpath
import shutil
from pathlib import Path

import conftest
import harness_config
import story_coordinator
from agent_runner import AgentResult


def _write(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def shipped_stages() -> list[dict]:
    """The stages of the workflow every run in this module executes.

    Each run is `target_root`'s default configured workflow under the
    `harness_root` fixture, which is this repository's own definition, so the
    stage names, their order and the records each declares are read off it
    rather than written here. Where a test needs one stage it picks it by the
    record it declares, by the names `context_assembler` reads those records
    by, rather than by a stage name.
    """
    stages = conftest.shipped_workflow()["stages"]
    assert stages, "the workflow this module runs declares no stage"
    return stages


def stage_names(stages: list[dict]) -> list[str]:
    return [stage["name"] for stage in stages]


def stage_recording(stages: list[dict], record: str) -> dict:
    """The first stage, in workflow order, whose changed-files record is
    `record`."""
    found = [stage for stage in stages if stage.get("changed_files") == record]
    assert found, f"no stage declares {record} as its changed_files"
    return found[0]


def names_through(stages: list[dict], stage: dict) -> list[str]:
    """The stage names in order, up to and including `stage`."""
    names = stage_names(stages)
    return names[:names.index(stage["name"]) + 1]


#: What every stage that is not the verifying one writes beside its
#: changed-files record, keyed by the names the harness reads them by.
OTHER_OUTPUTS = {
    conftest.IMPLEMENTATION_SUMMARY: lambda path: path.write_text("done\n"),
    conftest.TEST_RESULTS: lambda path: _write(path, {
        "status": "passed", "tests_written": 1, "tests_run": 1,
        "tests_passed": 1, "tests_failed": 0, "failures": [],
    }),
    conftest.DOCUMENTATION_REPORT: lambda path: path.write_text("n/a\n"),
}


class StageRunner:
    """Minimal fake runner: every stage succeeds and writes its artifacts.

    What a stage writes is what its declaration in the workflow the run
    executes asks for: its changed-files record and its other outputs, and the
    verdict for the verifying stage. The tester's and the documenter's records
    are the ones a case varies, and they are told apart by the record a stage
    declares rather than by its name.
    """

    def __init__(self, target_root: Path, story_id: str = "story-001",
                 tester_record: dict | None = None,
                 write_tester_record: bool = True,
                 documenter_record: dict | None = None,
                 write_documenter_record: bool = True):
        self.run_dir = conftest.run_dir_for(target_root, story_id)
        self.declarations = {stage["name"]: stage for stage in shipped_stages()}
        self.tester_record = tester_record or {
            "modified": [], "created": ["tests/test_app.py"], "deleted": []
        }
        self.write_tester_record = write_tester_record
        self.documenter_record = documenter_record if documenter_record is not None \
            else {"modified": [], "created": [], "deleted": []}
        self.write_documenter_record = write_documenter_record
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode,
                 model, allowed_tools=None, max_budget_usd=None,
                 suite_command=None, run_dir=None, effort=None):
        self.calls.append(stage)
        declaration = self.declarations[stage]
        record = declaration.get("changed_files")
        for output in declaration.get("outputs", []):
            if output in OTHER_OUTPUTS:
                OTHER_OUTPUTS[output](self.run_dir / output)
        if stage == conftest.VERIFYING_STAGE:
            _write(self.run_dir / conftest.VERIFICATION_RESULT, {
                "status": "passed", "blocking_issues": [],
                "unverified": [], "retry_recommended": False,
            })
        if record == conftest.TESTER_CHANGED_FILES:
            if self.write_tester_record:
                _write(self.run_dir / record, self.tester_record)
        elif record == conftest.DOCUMENTER_CHANGED_FILES:
            if self.write_documenter_record:
                _write(self.run_dir / record, self.documenter_record)
        elif record is not None:
            _write(self.run_dir / record,
                   {"modified": ["src/app.py"], "created": [], "deleted": []})
        return AgentResult(ok=True, result_text=f"{stage} ok")


def test_workflow_declares_per_stage_changed_files_records():
    stages = shipped_stages()
    for record in (conftest.CHANGED_FILES, conftest.TESTER_CHANGED_FILES,
                   conftest.DOCUMENTER_CHANGED_FILES):
        declaring = stage_recording(stages, record)
        assert record in declaring["outputs"], (declaring["name"], record)


def test_tester_prompt_requires_tester_changed_files_record(harness_root):
    prompt = (harness_root / "prompts" / "story-tester.md").read_text()
    assert conftest.TESTER_CHANGED_FILES in prompt
    assert f"same schema as {conftest.CHANGED_FILES}" in prompt
    required = _changed_files_required_fields(harness_root)
    assert required, "the changed-files schema requires no field"
    for group in required:
        assert f'"{group}"' in prompt


def test_verifier_prompt_injects_both_records_with_distinct_guidance(harness_root):
    prompt = (harness_root / "prompts" / "story-verifier.md").read_text()
    assert "{{changed_files}}" in prompt
    assert "{{tester_changed_files}}" in prompt
    implementer_pos = prompt.index("{{changed_files}}")
    tester_pos = prompt.index("{{tester_changed_files}}")
    implementer_guidance = prompt[:implementer_pos].rsplit("\n\n", 1)[-1]
    tester_guidance = prompt[implementer_pos:tester_pos]
    assert "scope" in implementer_guidance
    assert "expected additions" in tester_guidance
    assert "not" in tester_guidance and "violations" in tester_guidance


def test_blocked_violation_checks_only_the_named_record(tmp_path):
    _write(tmp_path / "changed-files.json",
           {"modified": ["src/app.py"], "created": [], "deleted": []})
    _write(tmp_path / "tester-changed-files.json",
           {"modified": [], "created": [], "deleted": ["rules/execution-rules.json"]})
    blocked = [".git/", ".harness/runs/", "rules/"]
    assert story_coordinator._blocked_violation(
        tmp_path, "changed-files.json", blocked) is None
    assert story_coordinator._blocked_violation(
        tmp_path, "tester-changed-files.json", blocked) == "rules/execution-rules.json"


def a_blocked_path(harness_root: Path) -> str:
    """A path under a prefix the harness's rules block, read off those rules."""
    blocked = harness_config.load_rules(harness_root)["blocked_paths"]
    assert blocked, "the rules block no path, so no record can name one"
    return posixpath.join(blocked[0], "a-path-the-rules-block")


def blocked_record(harness_root: Path) -> dict:
    """A record naming a path the rules block, used for both the tester's and
    the documenter's blocked-path case so the two messages are comparable."""
    return {"modified": [a_blocked_path(harness_root)],
            "created": [], "deleted": []}


def test_tester_deleting_blocked_path_escalates(target_root, harness_root):
    stages = shipped_stages()
    tester = stage_recording(stages, conftest.TESTER_CHANGED_FILES)
    blocked = a_blocked_path(harness_root)
    runner = StageRunner(
        target_root,
        tester_record={"modified": [], "created": [], "deleted": [blocked]},
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == names_through(stages, tester)
    summary = (runner.run_dir / "escalation-summary.md").read_text()
    assert f"{tester['name']} modified blocked path: {blocked}" in summary


def _invocations_before_escalating(declaration: dict, failure: str) -> int:
    """How many times a stage runs before a failure of `failure` escalates it.

    Its first invocation plus the budget that failure actually spends, read off
    the stage's own declaration. Written out as a literal, this was a call
    list that assumed the tester never runs again in place, and that went red
    the moment story-047 granted it a budget. What the assertions below claim
    is unchanged; only how they resolve the number of calls is.

    Which budget is spent is decided as the coordinator decides it, by the
    cause as well as by the declaration: a stage that declares a bookkeeping
    budget spends it on the causes the coordinator classifies as bookkeeping,
    and spends `max_self_routes` on every other cause and wherever it declares
    no split. Assuming the cause was bookkeeping held only while the call
    sites happened to drive one. The keys and the classification come off the
    coordinator's own constants, so none of them is spelled here.
    """
    split = declaration.get(story_coordinator.BOOKKEEPING_SELF_ROUTE_BUDGET_KEY)
    if split is not None and \
            failure in story_coordinator.BOOKKEEPING_SELF_ROUTE_FAILURES:
        return 1 + split
    return 1 + declaration.get(story_coordinator.SELF_ROUTE_BUDGET_KEY, 0)


def test_tester_without_record_escalates_before_verifier(target_root, harness_root):
    stages = shipped_stages()
    tester = stage_recording(stages, conftest.TESTER_CHANGED_FILES)
    before = names_through(stages, tester)[:-1]
    runner = StageRunner(target_root, write_tester_record=False)
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    tries = _invocations_before_escalating(
        tester, story_coordinator.MISSING_REQUIRED_ARTIFACTS)
    assert runner.calls == before + [tester["name"]] * tries
    # The escalation is still before the verifier however many tries it took.
    assert conftest.VERIFYING_STAGE not in runner.calls
    summary = (runner.run_dir / "escalation-summary.md").read_text()
    assert f"{tester['name']} did not produce required artifacts" in summary
    assert conftest.TESTER_CHANGED_FILES in summary


def test_enforcement_follows_declaration_not_stage_name(target_root, harness_root, tmp_path):
    """Removing the tester's changed_files declaration disables its check,
    proving enforcement is driven by the workflow definition."""
    harness_copy = tmp_path / "harness-copy"
    for sub in ("prompts", "workflows", "rules", "schemas"):
        shutil.copytree(harness_root / sub, harness_copy / sub,
                        copy_function=story_coordinator.copy_with_current_access_time)
    workflow_path = harness_copy / "workflows" / "story-workflow.json"
    workflow = json.loads(workflow_path.read_text())
    del stage_recording(workflow["stages"],
                        conftest.TESTER_CHANGED_FILES)["changed_files"]
    _write(workflow_path, workflow)

    runner = StageRunner(target_root,
                         tester_record=blocked_record(harness_root))
    code = story_coordinator.run_story("story-001", harness_copy, target_root, runner)
    assert code == 0
    assert runner.calls == stage_names(workflow["stages"])


# --------------------------------------------------------------------------
# story-044: the documenter records what it changed
#
# The documenter is the one stage that writes to the repository after the
# verdict, and until this story it was the only writing stage whose edits
# nothing checked. Enabling the check is one declaration on the stage, so
# these cases are written against a real coordinator run rather than against
# the workflow file: the workflow file says what was declared, and only a run
# says whether the declaration is what the coordinator acts on.
# --------------------------------------------------------------------------


def documenter_stage() -> dict:
    """The stage whose record is the documenter's, picked by that record."""
    return stage_recording(shipped_stages(), conftest.DOCUMENTER_CHANGED_FILES)


def through_documenter() -> list[str]:
    """Where a run ends when the documenter's own record is what escalates it.

    Since story-045 the documenter runs before the verifier, so an escalation
    at that stage leaves the stage after it uninvoked. Cut from the stage
    names in order rather than written out, so the two cannot disagree.
    """
    return names_through(shipped_stages(), documenter_stage())


def _changed_files_fields(harness_root: Path) -> list[str]:
    schema = json.loads(
        (harness_root / "schemas" / "changed-files.schema.json").read_text()
    )
    return sorted(schema["properties"])


def _changed_files_required_fields(harness_root: Path) -> list[str]:
    """The fields of that schema a record must carry.

    Read off the schema rather than listed, for the reason every other name in
    this module is derived: a field added to one list or the other is meant to
    move what this reports.
    """
    schema = json.loads(
        (harness_root / "schemas" / "changed-files.schema.json").read_text()
    )
    return sorted(schema["required"])


def _fields_stated_in_prose(template: str, fields: list[str]) -> list[str]:
    """Which schema field names the template states itself.

    The placeholder is removed first: the rendered prompt names every field,
    because the schema is injected into it. The question is whether the
    template restates them beside the injection.
    """
    body = template.replace("{{changed_files_schema}}", "")
    return [field for field in fields if field in body]


def _harness_without_documenter_declaration(harness_root: Path,
                                            tmp_path: Path) -> Path:
    """A copy of the harness in which the documenter declares no record.

    The pre-story harness, for the purpose of these cases: everything else —
    the required-artifact check, the schema check, the blocked-path check —
    is untouched, so a case that behaves differently here behaves differently
    because of the declaration and nothing else.
    """
    harness_copy = tmp_path / "harness-before-story-044"
    for sub in ("prompts", "workflows", "rules", "schemas"):
        shutil.copytree(harness_root / sub, harness_copy / sub,
                        copy_function=story_coordinator.copy_with_current_access_time)
    workflow_path = harness_copy / "workflows" / "story-workflow.json"
    workflow = json.loads(workflow_path.read_text())
    stage = stage_recording(workflow["stages"], conftest.DOCUMENTER_CHANGED_FILES)
    record = stage.pop("changed_files")
    stage["outputs"] = [o for o in stage["outputs"] if o != record]
    stage.pop("schemas", None)
    _write(workflow_path, workflow)
    return harness_copy


def test_documenter_prompt_requires_the_record_with_the_schema_injected(harness_root):
    prompt = (harness_root / "prompts" / "documenter.md").read_text()
    assert conftest.DOCUMENTER_CHANGED_FILES in prompt
    assert "{{changed_files_schema}}" in prompt

    fields = _changed_files_fields(harness_root)
    required = _changed_files_required_fields(harness_root)
    assert required
    # The absence: the template restates no field of the record's own shape
    # beside the schema it injects. Scoped to the fields a record must carry,
    # because since story-201 both confined stages' templates name the optional
    # nomination field on purpose — a stage cannot be told it may nominate a
    # test without the field it names one in being named — while the shape of
    # the record itself is still stated once, in the injection.
    assert _fields_stated_in_prose(prompt, required) == []
    # Two controls for that absence. The first is a template that does state
    # the fields — the tester's, which lists them rather than injecting them —
    # and the second is this same template with the schema pasted in where the
    # placeholder stands. Both must be reported, or the check above is passing
    # because it has stopped seeing field names at all. The first is held to
    # the same required set the absence is, so the two are the same question
    # asked of two templates; the second stays an equality against every
    # declared property, so the scan is shown still seeing the optional field
    # the absence above no longer asks about.
    tester_prompt = (harness_root / "prompts" / "story-tester.md").read_text()
    assert _fields_stated_in_prose(tester_prompt, required) == required
    pasted = prompt.replace(
        "{{changed_files_schema}}",
        (harness_root / "schemas" / "changed-files.schema.json").read_text(),
    )
    assert _fields_stated_in_prose(pasted, fields) == fields


def test_documenter_prompt_separates_the_record_it_writes_from_the_one_injected(harness_root):
    """{{changed_files}} still carries the implementer's record inward, and the
    template says so where it stands, so the two cannot be confused."""
    prompt = (harness_root / "prompts" / "documenter.md").read_text()
    assert "{{changed_files}}" in prompt

    request = prompt[prompt.index(conftest.DOCUMENTER_CHANGED_FILES):
                     prompt.index("{{changed_files_schema}}")]
    assert "outward" in request
    assert "not the injected" in request

    injection = prompt[:prompt.index("{{changed_files}}")].rsplit("\n\n", 1)[-1]
    assert "implementer" in injection
    assert "inward" in injection


def test_documenter_record_reuses_the_one_changed_files_schema(harness_root):
    """One definition of the record's shape, validated the same way for every
    stage that writes one."""
    recording = [stage for stage in shipped_stages()
                 if stage.get("changed_files")]
    assert len(recording) >= 2, "fewer than two stages write a record to compare"
    validated_by = {stage["name"]: stage["schemas"][stage["changed_files"]]
                    for stage in recording}
    assert len(set(validated_by.values())) == 1, validated_by

    # The absence: no schema file was added for the documenter's record. The
    # control is a copy of schemas/ with exactly such a file planted, which
    # the same scan must report.
    assert _schema_files_naming(harness_root / "schemas",
                                documenter_stage()["name"]) == []


def _schema_files_naming(directory: Path, name: str) -> list[str]:
    return sorted(p.name for p in directory.glob("*.schema.json")
                  if name in p.name)


def test_documenter_schema_scan_reports_a_planted_schema_file(harness_root, tmp_path):
    """The control for the absence asserted above, kept beside it."""
    copy = tmp_path / "schemas"
    shutil.copytree(harness_root / "schemas", copy,
                    copy_function=story_coordinator.copy_with_current_access_time)
    documenter = documenter_stage()["name"]
    planted_name = f"{documenter}-record.schema.json"
    (copy / planted_name).write_text("{}\n")
    assert _schema_files_naming(copy, documenter) == [planted_name]


def _sources_naming(directory: Path, name: str) -> list[str]:
    return sorted(p.name for p in directory.rglob("*.py")
                  if name in p.read_text(encoding="utf-8"))


#: The one module allowed to spell the documenter's record, and it is the
#: injection side rather than the enforcement side: since story-045 the
#: verifier is handed the documenter's record through a placeholder, and
#: context_assembler already spells the implementer's and the tester's records
#: the same way. The exemption is held shut from both directions below — the
#: exempt module must actually contain the name, or it is stale — and the
#: subject is unchanged: what the *coordinator* enforces still reaches it only
#: off the loaded workflow.
NAMES_THE_RECORD_FOR_INJECTION = "context_assembler.py"


def test_no_orchestration_source_names_the_documenters_record(harness_root, tmp_path):
    """The record name reaches the coordinator only off the loaded workflow.

    The absence is that no module under orchestration/ spells it, save the one
    exempt module named above; the control is a copy of orchestration/ with the
    name planted in one module, which the same scan reports.
    """
    record = conftest.DOCUMENTER_CHANGED_FILES
    orchestration = harness_root / "orchestration"
    naming = _sources_naming(orchestration, record)
    assert naming == [NAMES_THE_RECORD_FOR_INJECTION]
    # Held shut from the other side: the coordinator, which is what enforces
    # the record, still spells neither the record nor the stage's own name for
    # it, so the exemption cannot quietly widen into the routing code.
    assert record not in (
        orchestration / "story_coordinator.py").read_text(encoding="utf-8")

    planted = tmp_path / "orchestration-with-the-name"
    shutil.copytree(orchestration, planted,
                    copy_function=story_coordinator.copy_with_current_access_time)
    (planted / "planted.py").write_text(
        f'RECORD = "{record}"\n', encoding="utf-8")
    assert _sources_naming(planted, record) == [
        NAMES_THE_RECORD_FOR_INJECTION, "planted.py"]


def test_documenter_writing_a_clean_record_completes_the_run(target_root, harness_root):
    runner = StageRunner(
        target_root,
        documenter_record={"modified": [".harness/docs/ARCHITECTURE.md"],
                           "created": [], "deleted": []},
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 0
    assert runner.calls == stage_names(shipped_stages())
    assert (runner.run_dir / "completion-report.md").is_file()
    assert json.loads((runner.run_dir / "state.json").read_text())["status"] == "completed"


def test_documenter_without_a_record_escalates_as_a_missing_artifact(
        target_root, harness_root):
    """Reported by the path that reports any other missing stage output: the
    control is the tester's own missing-record escalation above, which reads
    the same sentence with its own stage and artifact named.

    A missing required output is a mechanical failure, so the documenter runs
    again in place while it has budget. The call list is resolved off its
    declaration and the cause for the reason the tester's is: written out as
    the stages through the documenter, it assumed the documenter never runs
    again in place, and it went red the moment story-060 granted it a budget.
    The claim is
    unchanged — the escalation is still at the documenter, however many tries
    it took.

    The recorded reason gained the second half a budgeted stage's escalation
    has carried since story-036: the mechanical failure, then that the stage
    has spent its budget. Both halves are still asserted exactly, so a reason
    that stopped naming the missing artifact still goes red.
    """
    documenter = documenter_stage()
    name = documenter["name"]
    runner = StageRunner(target_root, write_documenter_record=False)
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    budget = _invocations_before_escalating(
        documenter, story_coordinator.MISSING_REQUIRED_ARTIFACTS) - 1
    assert runner.calls == through_documenter()[:-1] + [name] * (budget + 1)
    assert conftest.VERIFYING_STAGE not in runner.calls
    reason = story_coordinator.escalation_reason(runner.run_dir)
    assert reason == (f"{name} did not produce required artifacts: "
                      f"{conftest.DOCUMENTER_CHANGED_FILES}"
                      f"; {name} has exhausted its self-route budget of "
                      f"{budget}")
    assert not (runner.run_dir / "completion-report.md").is_file()


def test_documenter_naming_a_blocked_path_escalates(target_root, harness_root):
    runner = StageRunner(target_root,
                         documenter_record=blocked_record(harness_root))
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == through_documenter()
    reason = story_coordinator.escalation_reason(runner.run_dir)
    assert reason == (f"{documenter_stage()['name']} modified blocked path: "
                      f"{a_blocked_path(harness_root)}")


def test_documenter_blocked_path_message_has_the_shape_the_tester_produces(
        target_root, harness_root, tmp_path):
    """The same sentence, differing only in the stage that produced it — the
    two are rendered by one line of the coordinator, and this is what says so
    from the outside."""
    # Copied before either run, so the second run starts from a target no run
    # has touched rather than from one already carrying a story branch.
    second_target = tmp_path / "second-target"
    shutil.copytree(target_root, second_target,
                    copy_function=story_coordinator.copy_with_current_access_time)

    record = blocked_record(harness_root)
    documenter_runner = StageRunner(target_root, documenter_record=record)
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, documenter_runner) == 2
    documenter_reason = story_coordinator.escalation_reason(documenter_runner.run_dir)

    tester_runner = StageRunner(second_target, tester_record=record)
    assert story_coordinator.run_story(
        "story-001", harness_root, second_target, tester_runner) == 2
    tester_reason = story_coordinator.escalation_reason(tester_runner.run_dir)

    tester = stage_recording(shipped_stages(), conftest.TESTER_CHANGED_FILES)
    assert documenter_reason == tester_reason.replace(
        tester["name"], documenter_stage()["name"], 1)


def test_documenter_record_failing_the_schema_escalates_as_invalid(
        target_root, harness_root):
    runner = StageRunner(
        target_root,
        documenter_record={"modified": ".harness/docs/ARCHITECTURE.md"},
    )
    code = story_coordinator.run_story("story-001", harness_root, target_root, runner)
    assert code == 2
    assert runner.calls == through_documenter()
    reason = story_coordinator.escalation_reason(runner.run_dir)
    documenter = documenter_stage()
    record = documenter["changed_files"]
    assert reason.startswith(
        f"{documenter['name']} wrote an invalid artifact: {record} "
        f"does not match the {documenter['schemas'][record]} schema"
    )


def test_documenter_enforcement_comes_from_the_declaration(
        target_root, harness_root, tmp_path):
    """The control for all three escalations above.

    Against a harness whose documenter declares no record — the shape this
    stage had before this story — the same runs behave as they did then: a
    documenter naming a blocked path completes, and a documenter writing no
    record completes, because nothing required one. Neither escalation above
    is therefore something the coordinator would have produced anyway.
    """
    harness_copy = _harness_without_documenter_declaration(harness_root, tmp_path)
    second_target = tmp_path / "target-without-record"
    shutil.copytree(target_root, second_target,
                    copy_function=story_coordinator.copy_with_current_access_time)

    all_stages = stage_names(shipped_stages())
    blocked_runner = StageRunner(target_root,
                                 documenter_record=blocked_record(harness_root))
    assert story_coordinator.run_story(
        "story-001", harness_copy, target_root, blocked_runner) == 0
    assert blocked_runner.calls == all_stages

    silent_runner = StageRunner(second_target, write_documenter_record=False)
    assert story_coordinator.run_story(
        "story-001", harness_copy, second_target, silent_runner) == 0
    assert silent_runner.calls == all_stages
