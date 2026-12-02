import json
from pathlib import Path

import pytest

import context_assembler
import harness_config
import conftest
import schema_validator
import story_coordinator
import story_parser


#: The loaded workflow build_context has taken as a required argument
#: since story-028, which injects the workflow's own facts — its stages,
#: its create restrictions, its retry routes — into every stage prompt.
WORKFLOW = conftest.shipped_workflow(
    Path(context_assembler.__file__).resolve().parents[1], "story-workflow")


def parsed_story(story_text: str) -> dict:
    return story_parser.parse(story_text, schema_validator.load_schema("story"))


def blocked_path_lines(rules: dict) -> list[str]:
    """The line each blocked path the loaded rules declare should render as.

    Read from the rules the test loaded rather than typed, so a deployment
    blocking other paths moves nothing here; at least one is required, or a
    check over them would pass by checking nothing.
    """
    lines = [f"- {path}" for path in rules["blocked_paths"]]
    assert lines, "the loaded execution rules declare no blocked_paths"
    return lines


def test_render_replaces_placeholders_and_defaults_to_none():
    template = "Story:\n{{story}}\n\nRetry state:\n{{retry_state}}\n"
    rendered = context_assembler.render(template, {"story": "the story", "retry_state": None})
    assert "the story" in rendered
    assert "Retry state:\nNone" in rendered
    assert "{{" not in rendered


def test_real_templates_render_without_leftover_placeholders(target_root, harness_root):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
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
    for prompt_file in ("story-implementer.md", "story-tester.md", "story-verifier.md", "documenter.md"):
        template = context_assembler.load_template(harness_root, prompt_file)
        rendered = context_assembler.render(template, context)
        assert "{{" not in rendered, prompt_file
        assert "Sample story for coordinator tests" in rendered

    implementer = context_assembler.render(
        context_assembler.load_template(harness_root, "story-implementer.md"), context
    )
    for line in blocked_path_lines(rules):    # every blocked path injected
        assert line in implementer.splitlines(), line
    assert "echo tests-ok" in implementer     # test command injected
    assert "Retry state:\nNone" in implementer


def test_both_changed_files_records_injected_separately(target_root, harness_root):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / conftest.CHANGED_FILES).write_text(
        json.dumps({"modified": ["src/app.py"], "created": [], "deleted": []})
    )
    (run_dir / conftest.TESTER_CHANGED_FILES).write_text(
        json.dumps({"modified": [], "created": ["tests/test_app.py"], "deleted": []})
    )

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
    assert "src/app.py" in context["changed_files"]
    assert "tests/test_app.py" not in context["changed_files"]
    assert "tests/test_app.py" in context["tester_changed_files"]


def test_tester_changed_files_renders_none_when_absent(target_root, harness_root):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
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
    assert context["tester_changed_files"] is None
    verifier = context_assembler.render(
        context_assembler.load_template(harness_root, "story-verifier.md"), context
    )
    assert "{{" not in verifier


def test_harness_layer_is_single_source_of_truth(target_root, harness_root, tmp_path):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Mirror the real prompts into a throwaway harness so we can edit the
    # shared partial without mutating the repository.
    stages = ("story-implementer.md", "story-tester.md", "documenter.md")
    fake_root = tmp_path / "harness"
    prompts = fake_root / "prompts"
    prompts.mkdir(parents=True)
    for name in (*stages, "harness-layer.md"):
        (prompts / name).write_text((harness_root / "prompts" / name).read_text(encoding="utf-8"), encoding="utf-8")

    def render_stages():
        context = context_assembler.build_context(
            story_text=story_text, story=parsed_story(story_text), run_dir=run_dir, target_root=target_root,
            harness_root=fake_root, config=config, rules=rules, workflow=WORKFLOW, retry_count=0,
        )
        return {
            name: context_assembler.render(context_assembler.load_template(fake_root, name), context)
            for name in stages
        }

    blocked = blocked_path_lines(rules)
    before = render_stages()
    for name, text in before.items():
        for line in blocked:                       # blocked paths resolved inside the injected block
            assert line in text.splitlines(), (name, line)
        assert "{{harness_layer}}" not in text, name
        assert "{{blocked_paths}}" not in text, name

    # A single-file edit to the shared partial changes every stage prompt.
    (prompts / "harness-layer.md").write_text(
        "[Harness Layer]\nSENTINEL shared rule change\nBlocked paths for every stage:\n{{blocked_paths}}",
        encoding="utf-8",
    )
    after = render_stages()
    for name in stages:
        assert "SENTINEL shared rule change" in after[name], name
        assert after[name] != before[name], name
        for line in blocked:                       # blocked paths still resolve after the edit
            assert line in after[name].splitlines(), (name, line)


def _context(target_root, harness_root):
    config = harness_config.load_config(target_root)
    rules = harness_config.load_rules(harness_root)
    story_text = (target_root / ".harness" / "stories" / "story-001.yaml").read_text(encoding="utf-8")
    run_dir = target_root / ".harness" / "runs" / "story-001"
    run_dir.mkdir(parents=True, exist_ok=True)
    return context_assembler.build_context(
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


def test_every_schema_is_exposed_under_its_placeholder_name(target_root, harness_root):
    context = _context(target_root, harness_root)
    for path in sorted((harness_root / "schemas").glob("*.schema.json")):
        stem = path.name[: -len(".schema.json")]
        key = stem.replace("-", "_") + "_schema"
        assert context[key] == path.read_text(encoding="utf-8"), key
        assert json.loads(context[key])["title"] == stem
    assert "verification_result_schema" in context


def test_prompts_carry_schema_placeholders_not_inline_json(harness_root):
    implementer = (harness_root / "prompts" / "story-implementer.md").read_text(encoding="utf-8")
    tester = (harness_root / "prompts" / "story-tester.md").read_text(encoding="utf-8")
    verifier = (harness_root / "prompts" / "story-verifier.md").read_text(encoding="utf-8")

    assert "{{changed_files_schema}}" in implementer
    assert "{{test_results_schema}}" in tester
    assert "{{changed_files_schema}}" in tester
    assert "{{verification_result_schema}}" in verifier
    assert "{{retry_guidance_schema}}" in verifier

    # No inline JSON artifact body survives in any of the three.
    for name, text in (("implementer", implementer), ("tester", tester),
                       ("verifier", verifier)):
        assert '["<path>", "..."]' not in text, name
        assert '"passed" | "failed"' not in text, name
        assert "<int>" not in text, name


def test_rendered_prompts_contain_the_resolved_schema_text(target_root, harness_root):
    context = _context(target_root, harness_root)
    expected = {
        "story-implementer.md": ["changed-files"],
        "story-tester.md": ["test-results", "changed-files"],
        "story-verifier.md": ["verification-result", "retry-guidance"],
    }
    for prompt_file, schema_names in expected.items():
        rendered = context_assembler.render(
            context_assembler.load_template(harness_root, prompt_file), context
        )
        assert "{{" not in rendered, prompt_file
        for schema_name in schema_names:
            body = (harness_root / "schemas" / f"{schema_name}.schema.json").read_text(encoding="utf-8")
            assert body in rendered, (prompt_file, schema_name)


def test_latest_verifier_finding_reads_newest_iteration(tmp_path: Path):
    run_dir = tmp_path
    (run_dir / "verification").mkdir()
    (run_dir / "verification" / "iteration-1.json").write_text(json.dumps({"status": "failed"}))
    (run_dir / "verification" / "iteration-2.json").write_text(json.dumps({"status": "passed"}))
    finding = context_assembler.latest_verifier_finding(run_dir)
    assert "passed" in finding


def _verdicts(directory: Path, numbers) -> None:
    """One verdict file per iteration number under `directory`, each naming
    its own number and its directory, so a reading says which file it read."""
    (directory / "verification").mkdir(parents=True, exist_ok=True)
    for number in numbers:
        (directory / "verification" / f"iteration-{number}.json").write_text(
            json.dumps({"status": "failed", "iteration": number,
                        "written_under": directory.name}))


def _read_back(run_dir: Path) -> dict | None:
    finding = context_assembler.latest_verifier_finding(run_dir)
    return None if finding is None else json.loads(finding)


@pytest.mark.parametrize("highest", [2, 9, 10, 11])
def test_the_most_recent_verdict_is_the_highest_numbered_iteration(tmp_path, highest):
    """One entry can pass more than nine verifications — the workflows allow
    five correction and five repair passes — and from the tenth on a sort by
    name puts iteration-10 before iteration-2. The reading takes the highest
    number. Up to nine the two sorts agree, which is the control that the
    reading reads the files at all; from ten on only the numeric choice
    returns the highest."""
    _verdicts(tmp_path, range(1, highest + 1))
    by_name = sorted((tmp_path / "verification").glob("iteration-*.json"))[-1]
    assert _read_back(tmp_path)["iteration"] == highest
    assert (json.loads(by_name.read_text(encoding="utf-8"))["iteration"] == highest) is (highest < 10)


def test_before_an_entrys_first_verdict_the_most_recent_earlier_entrys_latest_is_read(
        tmp_path):
    """A resumed entry that has not been verified yet reads the latest verdict
    of the most recent earlier entry, through the entry layout the resume
    writes: entry 2's highest iteration, not entry 1's, and not entry 2's first.
    The entries are numbered past nine too, so the most recent is chosen by
    number rather than by name."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "verification").mkdir()
    _verdicts(story_coordinator.entry_dir(run_dir, 2), [1, 2])
    _verdicts(story_coordinator.entry_dir(run_dir, 10), [1, 2, 3])
    _verdicts(story_coordinator.entry_dir(run_dir, 1), [1, 2, 3, 4])

    read = _read_back(run_dir)
    assert read["written_under"] == story_coordinator.entry_dir(run_dir, 10).name
    assert read["iteration"] == 3


def test_an_entry_holding_a_verdict_of_its_own_reads_its_own(tmp_path):
    """The control for the fallback: the same earlier entries, and one verdict
    of the entry now running. That one is the most recent finding, so the
    fallback is taken only before the entry's first verdict."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    _verdicts(story_coordinator.entry_dir(run_dir, 1), [1, 2, 3])
    _verdicts(run_dir, [1])

    read = _read_back(run_dir)
    assert read["written_under"] == run_dir.name
    assert read["iteration"] == 1


def test_a_run_with_no_verdict_anywhere_has_no_most_recent_finding(tmp_path):
    """No verdict at the run root and none under an earlier entry reads as
    nothing. The control is the same layout with one earlier verdict written,
    which the same reading returns."""
    run_dir = tmp_path / "run"
    (run_dir / "verification").mkdir(parents=True)
    earlier = story_coordinator.entry_dir(run_dir, 1)
    (earlier / "verification").mkdir(parents=True)
    assert context_assembler.latest_verifier_finding(run_dir) is None

    _verdicts(earlier, [1])
    assert _read_back(run_dir)["written_under"] == earlier.name     # control
