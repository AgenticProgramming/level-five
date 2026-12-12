"""Assemble stage context and inject it into prompt templates.

The coordinator selects what each stage sees and delivers it by
injection: artifact content is substituted into {{placeholder}} fields in
a fixed template. Optional placeholders with nothing to inject render as
None so the prompt stays coherent. Source code is never injected; agents
read it by reference because the coordinator cannot enumerate it in
advance.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import harness_config
import schema_validator

PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")

#: The shared harness partial, injected under {{harness_layer}}: what every
#: stage that writes into the tree is told, its own placeholders resolved.
HARNESS_LAYER = "harness-layer.md"

#: The shared prose partial, injected under {{prose_layer}}. Its one home, so
#: build_context and l5-plan name it once between them rather than twice.
PROSE_LAYER = "prose-layer.md"

#: The shared section-status partial, injected under {{section_status_layer}}:
#: the one statement of how a configured architecture document marks a section
#: planned or built and what a run may do to a planned one. Named here once,
#: beside PROSE_LAYER, so every render that resolves it — build_context,
#: inspection._render and the planner render in scripts/l5-plan — names the
#: file through this constant rather than spelling it.
SECTION_STATUS_LAYER = "section-status-layer.md"

#: The shared verifier text, injected under {{verifier_layer}}: every sentence
#: the judging stage is told whichever workflow it judges under, its own
#: placeholders resolved. What each workflow's verifier template keeps for
#: itself is what is true under that workflow alone.
VERIFIER_LAYER = "verifier-layer.md"

#: Every shared text a stage's template may name, each placeholder against the
#: file it is injected from, in the order `build_context` resolves them. A run
#: reads from it which shared texts its stages' templates name, so a shared
#: text added here is held from a run's start without another list to extend.
SHARED_TEXTS = {
    "harness_layer": HARNESS_LAYER,
    "prose_layer": PROSE_LAYER,
    "section_status_layer": SECTION_STATUS_LAYER,
    "verifier_layer": VERIFIER_LAYER,
}


def render(template: str, context: dict[str, str | None]) -> str:
    def substitute(match: re.Match[str]) -> str:
        value = context.get(match.group(1))
        return value if value else "None"

    return PLACEHOLDER.sub(substitute, template)


def load_template(harness_root: Path, prompt_file: str) -> str:
    return (harness_root / "prompts" / prompt_file).read_text(encoding="utf-8")


def read_stage_prompts(
    harness_root: Path, stages: list[dict]
) -> tuple[dict[str, str], list[str]]:
    """Every stage's template and every shared text one of them names, read
    once, and what could not be read.

    Returns the texts keyed by file name, which is what `build_context` and
    the run's own render take in place of the files, and one problem per stage
    and file that could not be read, naming both and saying why. A run reads
    them here before it creates anything and renders every stage from what it
    read, so a prompt file changed while the run goes changes nothing its
    later stages are given; a resume is a new reading. A shared text several
    templates name is read once and, where it cannot be read, is named for
    each stage whose template names it.
    """
    texts: dict[str, str] = {}
    unread: dict[str, str] = {}

    def read(name: str) -> str | None:
        if name not in texts and name not in unread:
            try:
                texts[name] = load_template(harness_root, name)
            except (OSError, UnicodeDecodeError) as error:
                unread[name] = (
                    (error.strerror or str(error))
                    if isinstance(error, OSError) else str(error)
                )
        return texts.get(name)

    problems: list[str] = []
    for stage in stages:
        named = stage.get("prompt")
        if not (isinstance(named, str) and named):
            problems.append(f"{stage.get('name')}: it declares no prompt file")
            continue
        template = read(named)
        files = [named]
        if template is not None:
            placeholders = set(PLACEHOLDER.findall(template))
            files += [file for placeholder, file in SHARED_TEXTS.items()
                      if placeholder in placeholders]
        for file in files:
            if read(file) is None:
                problems.append(
                    f"{stage.get('name')}: {harness_root / 'prompts' / file} "
                    f"cannot be read: {unread[file]}"
                )
    return texts, problems


def resolved_partial(
    harness_root: Path, name: str, context: dict[str, str | None] | None = None,
    prompts: dict[str, str] | None = None,
) -> str | None:
    """Render a shared prompt partial against an assembled context, or None.

    render() is single-pass, so a partial injected into a template is not
    itself resolved afterwards; a partial carrying placeholders must therefore
    be rendered before it is injected. This is that render, in one place, so
    every render that needs a partial — build_context for the workflow stages,
    inspection._render for the Inspector, scripts/l5-assist for the assist
    session, and scripts/l5-plan for the planner template and the workflow
    selector's prompt, which no coordinator renders — resolves it the same way.

    `prompts` is the texts a run read at its start, by file name, and where it
    is given the partial comes from there and never from the file. Without it
    the file is read.

    An absent partial returns None, which render() maps to the literal None,
    the optional-placeholder convention. A partial carrying no placeholders of
    its own — which is what the planner render requires of one, since it
    assembles a narrower context than a stage render does — is returned
    unchanged whatever context it is given.
    """
    if prompts is not None:
        text = prompts.get(name)
    elif (harness_root / "prompts" / name).is_file():
        text = load_template(harness_root, name)
    else:
        text = None
    return None if text is None else render(text, context or {})


def schema_context(
    harness_root: Path, kinds_file: Path | None = None
) -> dict[str, str]:
    """Map every artifact schema to its injectable placeholder name, and
    render the kinds a brief may be filed under.

    Artifact schemas are injected rather than restated inline in prompts, so
    the definition an agent is asked to satisfy is the same file the
    coordinator enforces. schemas/verification-result.schema.json becomes
    {{verification_result_schema}}. A new schema file becomes an injectable
    placeholder with no code change.

    The kinds are read from `kinds_file`, the list a target names for itself,
    or from the harness's own vocabulary where none is supplied, through the
    reader the schemas' own fill uses, so a prompt is told exactly the kinds
    a brief it writes is held to. They are rendered twice: every kind with
    what it means and whether it is a defect, under {{brief_categories}}, and
    the kinds marked as defects alone, under {{defect_categories}}. Where
    schemas/ exists, a list that cannot be loaded raises naming its file, so
    no prompt is rendered with a partial or empty list and none is rendered
    from the harness's list in place of a target's. A harness copy with no
    schemas/ at all is assembled without either, exactly as it is assembled
    without any schema.

    This is the one place the glob lives and the one place the kinds are
    rendered: build_context takes the context for workflow stages,
    inspection._render for the Inspector, scripts/l5-assist for the assist
    session, and scripts/l5-plan for the planner template and again for the
    workflow selector's prompt, neither of which a coordinator renders.
    """
    context: dict[str, str] = {}
    schemas = harness_root / "schemas"
    for schema_path in sorted(schemas.glob("*.schema.json")):
        stem = schema_path.name[: -len(".schema.json")]
        context[stem.replace("-", "_") + "_schema"] = schema_path.read_text(
            encoding="utf-8"
        )
    if schemas.is_dir():
        context.update(brief_category_context(harness_root, kinds_file))
    return context


#: The vocabulary the kinds a brief may be filed under are declared in.
BRIEF_CATEGORIES_VOCABULARY = schema_validator.BRIEF_CATEGORIES_VOCABULARY

#: The placeholders the two renderings of those kinds are injected under:
#: every kind, and the kinds marked as defects alone.
BRIEF_CATEGORIES_KEY = "brief_categories"
DEFECT_CATEGORIES_KEY = "defect_categories"


def brief_category_context(
    harness_root: Path, kinds_file: Path | None = None
) -> dict[str, str]:
    """The two renderings of the brief kinds, one line per kind each: every
    kind with what it means and whether it is a defect, and the kinds marked
    as defects alone, in the form the Inspector's list has always taken.
    Read from `kinds_file`, a target's own list, or from the harness's own
    where none is supplied, and raises naming the file where the list cannot
    be loaded."""
    kinds = schema_validator.load_vocabulary_file(
        kinds_file
        or schema_validator.vocabulary_file(BRIEF_CATEGORIES_VOCABULARY, harness_root)
    )
    name = schema_validator.ENTRY_NAME
    definition = schema_validator.ENTRY_DEFINITION
    defect = schema_validator.ENTRY_DEFECT
    every = _dashed_lines([
        f"{kind[name]} ({'a defect' if kind[defect] else 'not a defect'})"
        f" — {kind[definition]}"
        for kind in kinds
    ])
    defects = _dashed_lines([
        f"{kind[name]} — {kind[definition]}" for kind in kinds if kind[defect]
    ])
    return {BRIEF_CATEGORIES_KEY: every, DEFECT_CATEGORIES_KEY: defects}


@dataclass(frozen=True)
class RetryRoute:
    """One entry of a stage's declared retry_routing table."""

    declared_by: str
    category: str
    stage: str
    when: str


def retry_routes(stages: list[dict]) -> list[RetryRoute]:
    """The workflow's declared retry routes, in declared order.

    One derivation of "what does this workflow route", read by the
    coordinator's pre-flight check on the table and by the rendering below
    that injects the categories into the verifier's prompt, in the same
    spirit as story_coordinator.stage_restrictions. It lives here rather
    than in the coordinator because the coordinator imports this module and
    not the reverse, and a second copy in either direction would be a
    second answer to the same question.

    No category name and no destination is written here; both come off the
    loaded workflow definition.
    """
    return [
        RetryRoute(stage["name"], category, route["stage"], route.get("when", ""))
        for stage in stages
        for category, route in stage.get("on_failure", {})
        .get("retry_routing", {})
        .items()
    ]


def workflow_context(workflow: dict, rules: dict) -> dict[str, str | None]:
    """Map the workflow's stage facts to injectable placeholder names.

    The stage list, each stage's declared path restrictions, the rules'
    repository-wide blocked_paths, and the declared retry routes are
    injected rather than restated in prose, so the facts an agent is told
    are the definitions the coordinator enforces. l5-plan calls this for
    the planner template, which no coordinator renders; build_context
    merges it for every workflow stage.

    The restrictions are read through story_coordinator.stage_restrictions and
    rendered in each restriction's own wording, so a create restriction and a
    confinement are distinguishable in a rendered prompt and neither sense is
    spelled here. One line per restriction, so a stage confined to several
    paths has one line naming all of them and no line naming one of them
    alone. The placeholder is named for what a restriction is rather
    than for one of its senses, because rendering a confinement under a
    creation label would state the rule wrongly to every agent that reads it.
    """
    # Imported in the body rather than at module scope: the coordinator imports
    # this module, so a module-scope import back would close a cycle. It is the
    # placement outbox_sweep already uses to reach the coordinator's own event
    # append, and it costs a caller that never renders a workflow nothing.
    from story_coordinator import stage_restrictions

    stages = workflow["stages"]
    restrictions = [
        restriction.wording for restriction in stage_restrictions(stages)
    ]
    routes = [
        f"{route.category} -> {route.stage}: {route.when}"
        for route in retry_routes(stages)
    ]
    return {
        "workflow_stages": _dashed_lines([stage["name"] for stage in stages]),
        "stage_path_restrictions": _dashed_lines(restrictions),
        "blocked_paths": _dashed_lines(rules.get("blocked_paths")),
        "retry_routes": _dashed_lines(routes),
    }


def config_context(config: dict) -> dict[str, str | None]:
    """Map the target config's own facts to their injectable placeholder names.

    The granted Bash commands are rendered from the target's own configuration
    rather than restated in prose, so what a stage is told it may run cannot
    drift from what is actually permitted. The same reasoning puts the test
    location here: the stage that writes tests is told where they go by the
    configuration the restriction is resolved from, so changing the config
    changes the rendered prompt with no prompt edit. The source directories
    are here for the planner: its consequence sweep searches every text that
    states or consumes the rule a story changes, and the target already
    declares where its source is in source_dirs, the key the inspection
    reads for the same purpose — so the planner is told that list rather
    than a harness layout it must go and resolve. A config declaring none of
    the three renders each as None, the optional-placeholder convention.
    """
    return {
        "allowed_tools": _dashed_lines(config.get("allowed_tools")),
        "tests_dir": config.get("tests_dir"),
        "source_dirs": _dashed_lines(config.get("source_dirs")),
    }


def standards_context(target_root: Path, config: dict) -> dict[str, str | None]:
    """Map the target's standards directory to its two injectable placeholders.

    {{repository_standards}} is every *.md file the directory holds, whole and
    in name order, each under a "--- name ---" heading; {{testing_standards}}
    is the one file the testing stage is pointed at by name. This is the one
    place the standards directory is globbed: build_context calls it for every
    judged stage, the Inspector calls it for its own prompt, and l5-plan calls
    it for the planner, so the planner decides the shape of a change with the
    same standards in front of it that every stage judged for building that
    shape is held to. A target that declares no standards directory yields
    None for both, the optional-placeholder convention, in the shape
    config_context returns its pair.
    """
    standards_dir = target_root / config.get("standards_dir", ".harness/standards")
    if not standards_dir.is_dir():
        return {"repository_standards": None, "testing_standards": None}
    return {
        "repository_standards": _read_files(
            standards_dir, sorted(p.name for p in standards_dir.glob("*.md"))
        ),
        "testing_standards": _read(standards_dir / "testing.md"),
    }


def output_check_command(
    harness_root: Path, run_dir: Path, stage: str | None
) -> str | None:
    """The fully resolved command a stage may run to check its own outputs.

    Composed rather than described: the entry point's absolute path, the run
    directory and the stage name, so the stage has nothing to assemble. An
    absent stage name renders the placeholder as None, the optional-placeholder
    convention, so a caller that omits it renders exactly what it rendered
    before this existed.

    The module is imported here rather than at module scope: it imports the
    coordinator, and the coordinator imports this module.
    """
    if not stage:
        return None
    import output_check

    return output_check.command_line(harness_root, run_dir, stage)


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _read_files(root: Path, paths: list[str]) -> str | None:
    sections = []
    for rel in paths:
        text = _read(root / rel)
        if text:
            sections.append(f"--- {rel} ---\n{text}")
    return "\n".join(sections) if sections else None


def _dashed_lines(items: object) -> str | None:
    """Render a parsed list of criteria as one dash-prefixed line each.

    The list comes from the parse, so each item is already one whole
    criterion: no YAML indentation, no quoting, no hand-wrapping. An absent
    or empty list renders as None, the optional-placeholder convention.
    """
    if not items:
        return None
    return "\n".join(f"- {item}" for item in items)


def _exception_lines(exceptions: object) -> str | None:
    """Render the story's stage exceptions, one dash-prefixed line each.

    The reason travels with the grant: a stage told a rule is lifted should
    also be told why, so it can tell whether its own work is the case the
    story had in mind. Absent or empty renders as None.
    """
    if not exceptions:
        return None
    return "\n".join(
        f"- {item['stage']} may create {item['create']}: {item['reason']}"
        for item in exceptions
    )


def _iteration_number(path: Path) -> int:
    """The number an iteration file is named for, or -1 for one named otherwise."""
    _, _, number = path.stem.rpartition("-")
    return int(number) if number.isdigit() else -1


def _latest_iteration(directory: Path) -> Path | None:
    """The highest-numbered verification iteration under one directory.

    Chosen by the number in the name rather than by the name itself, because
    one entry can pass ten verifications and a name sort puts iteration-10
    before iteration-2.
    """
    iterations = [
        path for path in (directory / "verification").glob("iteration-*.json")
        if _iteration_number(path) >= 0
    ]
    if not iterations:
        return None
    return max(iterations, key=_iteration_number)


def latest_verifier_finding(run_dir: Path) -> str | None:
    """The most recent verdict a stage of this run is shown.

    The highest-numbered iteration of the entry now running. Before that
    entry's first verdict, the latest verdict of the most recent earlier
    entry, read through the existing entry layout, so a resumed entry's stages
    see what the earlier stretch last judged rather than nothing.
    """
    latest = _latest_iteration(run_dir)
    if latest is not None:
        return _read(latest)
    # Imported here rather than at module scope, because the inspection module
    # reaches the coordinator, which imports this module.
    from story_inspection import entry_directories

    for directory in entry_directories(run_dir):
        earlier = _latest_iteration(directory)
        if earlier is not None:
            return _read(earlier)
    return None


def build_context(
    *,
    story_text: str,
    story: dict,
    run_dir: Path,
    target_root: Path,
    harness_root: Path,
    config: dict,
    rules: dict,
    workflow: dict,
    retry_count: int,
    retry_category: str | None = None,
    retry_stage: str | None = None,
    allowed_tools: list[str] | None = None,
    self_route_result: str | None = None,
    correction_pass_result: str | None = None,
    repair_pass_result: str | None = None,
    clean_clone_result: str | None = None,
    revert_check_result: str | None = None,
    inspection_findings: str | None = None,
    findings_the_run_holds: str | None = None,
    resume_record: str | None = None,
    stage: str | None = None,
    prompts: dict[str, str] | None = None,
) -> dict[str, str | None]:
    doc_paths = config.get("architecture_docs", [])

    # A stage receiving a retry is told it is on one, and since story-028 why:
    # the category the verifier reported and the stage the coordinator routed
    # to. The ceiling still comes from the rules, which hold the only copy of
    # it. A field with nothing behind it is omitted rather than sent as null,
    # the optional-by-absence convention the history schema already uses.
    retry_state = None
    if retry_count > 0:
        recorded = {
            "retry_iteration": retry_count,
            "max_retries": rules["max_retries"],
            "retry_category": retry_category,
            "retry_stage": retry_stage,
        }
        retry_state = json.dumps(
            {key: value for key, value in recorded.items() if value is not None},
            indent=2,
        )

    # {{story}} stays the raw artifact, byte-identical to the file on disk, so
    # agents read the story as authored. Every *structural* value is taken from
    # the parse instead, so nothing reads the artifact a second way.
    context: dict[str, str | None] = {
        "story": story_text,
        "acceptance_criteria": _dashed_lines(story.get("acceptance_criteria")),
        "stage_exceptions": _exception_lines(story.get("stage_exceptions")),
        "blocked_paths": _dashed_lines(rules.get("blocked_paths")),
        "test_command": config.get("test_command"),
        "architecture_docs": _read_files(target_root, doc_paths),
        "architecture_doc_paths": "\n".join(f"- {p}" for p in doc_paths) or None,
        "run_dir": str(run_dir),
        "changed_files": _read(run_dir / "changed-files.json"),
        "tester_changed_files": _read(run_dir / "tester-changed-files.json"),
        "documenter_changed_files": _read(
            run_dir / "documenter-changed-files.json"
        ),
        "documentation_report": _read(run_dir / "documentation-report.md"),
        "implementation_summary": _read(run_dir / "implementation-summary.md"),
        "test_results": _read(run_dir / "test-results.json"),
        "verification_result": _read(run_dir / "verification-result.json"),
        "latest_verifier_finding": latest_verifier_finding(run_dir),
        "retry_guidance": _read(run_dir / "retry-guidance.json"),
        # The coordinator's own record of the latest fresh-clone run — the one
        # whole-suite run a pass makes, before the verifier's turn: the exit
        # status of a subprocess it owns, or the earlier passing run it reused,
        # rather than an agent's assertion about a run it made itself. Passed
        # in for the reason the records below are — the artifact's name is
        # declared on the verifier's clean_clone, which is the coordinator's to
        # read, and this module names no workflow-declared artifact — and
        # defaulted to None so a call that omits it renders no run.
        "clean_clone_result": clean_clone_result,
        # What the coordinator computed about the claims a document gained in
        # this run: an added claim about another story that nothing reachable
        # from the run's base could support or refute. Read here because it is
        # the same kind of thing as the fresh-clone record above — a fact the
        # coordinator computed rather than an agent's judgement — and because
        # the stage that decides what to do about it is the one that judges the
        # documenter's work. Absent renders as None, which is what a stage
        # running before the check does.
        "claim_support_result": _read(run_dir / "claim-support-result.json"),
        # What the revert check decided about each stage's edits outside its
        # lane, including the ones it refused and therefore undid. Passed in
        # rather than read here, because the artifact each declaring stage
        # writes is named by the workflow rather than by the harness, and this
        # module names no workflow-declared artifact. Optional and keyword-only
        # for the reason the self-route record beside it is: a call that omits
        # it renders exactly what it rendered before the argument existed.
        "revert_check_result": revert_check_result,
        # The findings record of the inspection of this story's own diff, made
        # before this stage was entered, as the coordinator hands it: the
        # Inspector's findings about the change, with the coordinator's own
        # statement beside them where the reading left entries out of the
        # record, or in place of the record where it could not be read — each
        # in a field the Inspector never writes. Passed in for the reason the
        # records beside it are: the artifact's name is declared on a workflow
        # stage and keyed by the attempt that wrote it, which is the
        # coordinator's to compose, and
        # this module names no workflow-declared artifact. Optional and
        # keyword-only, so a call that omits it renders exactly what it rendered
        # before the argument existed, which is every stage of every workflow
        # that declares no inspection. It is evidence rather than a verdict:
        # nothing in the coordinator reads it back to decide anything, and the
        # stage it is rendered into triages it on the terms it already triages
        # findings on.
        "inspection_findings": inspection_findings,
        # Beside the attempt's findings record, every other finding the run
        # would send on if it completed now, each with who found it, whether
        # the story changed a file it is about, why it was left and what of
        # its fix is still to be made — and, where the attempt's own
        # inspection found again something the run had already decided, what
        # was decided. The coordinator composes it through
        # `story_inspection.findings_the_run_holds`, the one reading of where
        # every finding stands, and passes it in for the reason the findings
        # record beside it is passed in. Optional and keyword-only, so a call
        # that omits it renders exactly what it rendered before; where it
        # could not be composed the stage is handed a statement saying so in
        # its place. Nothing reads it back to decide anything.
        "findings_the_run_holds": findings_the_run_holds,
        # The record a resume wrote for the stage it re-entered: that this is
        # a resume, why the earlier entry stopped, where its artifacts are,
        # where the run re-entered, and what carries on. The coordinator
        # composes and writes it, keyed by the entry, and reads it back off the
        # file to pass in here — the write-then-read-back the pass records use
        # — only while the run is still in the stage the resume entered.
        # Optional and keyword-only, so a call that omits it renders exactly
        # what it rendered before.
        "resume_record": resume_record,
        # A self-routed stage has no agent-authored guidance behind it — the
        # stage failed mechanically and no verifier saw the work — so the
        # coordinator's own statement of why it is running again is passed in
        # rather than read here: the artifact's name is keyed by stage, attempt
        # and try, which is the coordinator's to compose. Defaulted to None so
        # a call that omits it renders exactly what it rendered before.
        "self_route_result": self_route_result,
        # A stage the workflow re-entered because a passing verdict carried a
        # correctable finding is told so by the coordinator's own record of
        # that pass, passed in for the reason the self-route evidence beside it
        # is: the artifact's name is keyed by the pass number, which is the
        # coordinator's to compose. The coordinator hands it to the stage that
        # makes the corrections and the stages after it, so on a pass carrying
        # repairs as well a stage that runs before that one is handed None.
        # Defaulted to None so a call that omits it renders exactly what it
        # rendered before.
        "correction_pass_result": correction_pass_result,
        # A stage the workflow re-entered because a passing verdict, whose
        # verification was given a passing fresh-clone run, carried repairable
        # findings is told so by the coordinator's own record of that pass —
        # the findings each with the stage its category resolved to. Every
        # stage of the pass is handed it, beside the correction record where
        # one pass carries both kinds. Passed in for the reason the
        # correction-pass record is, and defaulted to None so a call that
        # omits it renders exactly what it rendered before.
        "repair_pass_result": repair_pass_result,
        "retry_state": retry_state,
        # The command this stage may run to ask about its own required
        # outputs, resolved here so the harness-layer partial can carry it.
        # Absent stage name renders None, which is what a caller that omits
        # the argument gets — exactly what it rendered before.
        "output_check_command": output_check_command(harness_root, run_dir, stage),
    }

    # The kinds a brief may be filed under are the target's own list where it
    # names one, read from the run's own tree each time a stage is rendered,
    # as the standards below are, so a story whose work edits the list holds
    # its later stages to the edited one.
    context.update(schema_context(
        harness_root,
        harness_config.brief_categories_file(target_root, config, harness_root),
    ))
    # The workflow's own facts — its stages, its create restrictions, its
    # retry routes — come off the loaded definition rather than being restated
    # in any template. blocked_paths is rendered identically by both, through
    # the same helper, so the merge changes nothing about it.
    context.update(workflow_context(workflow, rules))
    # The target config's grants, injected the same way. This argument is
    # optional where `workflow` is required, and the asymmetry is deliberate:
    # a stage rendered with no categories in it would be a defect, while a
    # stage rendered with no granted list is exactly what every call site
    # rendered before this existed, so omitting it must change nothing.
    # `allowed_tools` still arrives as its own argument rather than off the
    # config, so a call that omits it renders exactly what it rendered before
    # the argument existed; every other configured fact this renders comes off
    # the config the caller already passed.
    context.update(config_context({**config, "allowed_tools": allowed_tools}))
    # The target's standards, read by the one function that globs the
    # directory, so a judged stage, the Inspector and the planner are all
    # handed the same body.
    context.update(standards_context(target_root, config))

    # Two-pass render: each shared text, with the placeholders of its own, is
    # resolved against the assembled context before it is injected, because
    # render() is single-pass and does not re-scan substituted text. All of
    # them go through the one helper the planner's, the selector's, the assist
    # session's and the Inspector's renders use, so a text two of them name is
    # the same text. `prompts` is what a run read at its start; a caller
    # giving none has them read from their files. An absent one leaves its
    # placeholder unset, so it renders as None.
    #
    # They are separate texts because they address different readers: the
    # harness layer the stages that write into the tree, the prose layer
    # anything that writes prose a person later reads, the planner included,
    # the section-status layer whoever reads, maintains or judges a configured
    # architecture document, and the verifier layer the stage that judges a
    # run, under whichever workflow.
    for placeholder, name in SHARED_TEXTS.items():
        resolved = resolved_partial(harness_root, name, context, prompts)
        if resolved is not None:
            context[placeholder] = resolved

    return context
