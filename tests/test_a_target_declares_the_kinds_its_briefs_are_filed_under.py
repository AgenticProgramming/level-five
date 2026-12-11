"""A repository names its own list of the kinds a brief may be filed under,
and everything that tells an agent the kinds or holds a brief to them reads
that list.

Before this, every brief was filed under one kind from the list the harness
ships, and a repository the harness works on had nowhere to say it sorts its
work differently. Now a target's configuration may name a file of its own in
the same form, `brief_categories_file`, and a target naming none keeps the
harness's list exactly as before. A named file that cannot be loaded stops the
work, naming the file, and the harness's list never stands in for it.

Every path is shown reading the repository's list by being driven against a
target whose list differs from the harness's in both directions: it declares a
kind the harness does not, and it leaves out a kind the harness declares. A
path still reading the harness's list fails either way — it refuses the added
kind or accepts the left-out one. Each such test is also run with the key
unset, against the same target still holding that file, which is the fallback
and at the same time the control for every absence the first run asserts: with
no list named, the left-out kind is accepted and told, and the added kind is
refused and untold. The harness's list there is established from its file as
read from disk, never from a copy typed here.

The paths are the ones a brief, a finding or a verdict passes through, and the
prompts that tell an agent the kinds:

  * brief filing and brief fetch;
  * the Inspector's check of each finding it writes;
  * the coordinator's check of a stage's artifacts, driven through a run;
  * the check a stage runs on itself, as `scripts/l5-check` and as the hook
    at the end of its turn;
  * the classification of a checking stage's own findings at completion, in
    the completion account and in the filing beside it;
  * every shipped prompt told the kinds, each rendered by the code that
    renders it, and the planner's and the workflow selector's prompts,
    rendered by `scripts/l5-plan`.

What else it holds:

  * the configuration schema declares the key and says what it means;
  * a repository's list is refused for exactly what the harness's would be,
    in the same words, and one function reads a vocabulary's entries;
  * an unloadable list is refused, naming it, by `l5-run` before anything
    exists, by `l5-plan` before it fetches or invokes, by `l5-inspect` and
    `l5-assist` before they invoke, and by filing and fetching as a refusal;
    a resumed run reads the list in the tree it returns to;
  * a list that cannot be loaded once a run is under way stops the run at
    the render or the artifact check that found it, recorded in its events;
    a stage whose artifacts carry no kind is told so by the check it runs on
    itself, as the coordinator's artifact check stops it;
  * `l5-init` installs a copy of the harness's list identical to the shipped
    file at the path its starter configuration names, moves it when that path
    moves, and a run against the repository it initialised reads that copy;
    the script parses its arguments and hands control to orchestration, and
    still installs what it installed before;
  * the list this repository's configuration names, the harness's own while
    it names none, loads and is the one read.

Every absence asserted here sits beside a control showing the same check
report what it is looking for: the left-out kind told and accepted with no list
named, the same run creating everything it was refused once its list loads,
the scan for a second reading of a vocabulary over modules planted with one,
and the thin-entry-point scan over the script this story replaced.

The shipped list, schemas, templates and starter configuration are read where
they are the subject — that a copy is identical to the shipped list, that the
schema declares the key, that the shipped prompts are told the repository's
kinds — and `tests/test_baseline_honesty.py` records why. Where a list is an
input, it is this module's. The pre-story `scripts/l5-init` is read out of this
repository's history through the shared reader, compared and never run.
Nothing here invokes a model.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest
from conftest import commit_setup

import agent_runner
import brief_filing
import context_assembler
import filed_query
import harness_config
import inspection
import outbox
import output_check
import schema_validator
import story_coordinator
import story_inspection
import target_init
from agent_runner import AgentResult

from test_brief_fetch import (
    a_brief,
    fetched,
    recording,
    refused,
    with_a_brief,
)
from test_config_keys_are_obeyed import sources_to_scan
from test_inspection import (
    MIRROR_WORKFLOW,
    TRACKED_FILES,
    UNDEFINED_WORKFLOW,
    brief as a_finding,
    configuration,
    harness_mirror,
    inspecting,
    target_repository,
    writes,
)
from test_plan_commit import bare_remote
from test_plan_from_a_brief import a_brief as a_brief_to_plan
from test_the_assist_agent_receives_the_brief_schema_and_the_workflows import (
    ASSIST_TEMPLATE,
    appended,
    launching,
)
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    FIELD,
    MALFORMED,
    MISSING,
    REFERRING,
    TOLD,
    UNREADABLE,
    VERDICT_SHAPES,
    a_verdict_classifying,
    harness_with_malformed,
    own_finding,
)
from test_workflow_proposal import (  # noqa: F401 - fixtures used by name
    ADDING,
    answer,
    build_planning,
    invocations,
    plan_on_a_terminal,
    plan_without_a_terminal,
    planning_harness,
)

REPO_ROOT = conftest.HARNESS_ROOT
THIS_MODULE = Path(__file__)

#: The key, read off the one module that reads it.
KEY = harness_config.BRIEF_CATEGORIES_FILE_KEY

#: What one entry of a list carries, and where the entries sit, read off the
#: loader rather than spelled here.
NAME = schema_validator.ENTRY_NAME
DEFINITION = schema_validator.ENTRY_DEFINITION
DEFECT = schema_validator.ENTRY_DEFECT
ENTRIES = schema_validator.VOCABULARY_ENTRIES

#: The placeholders the renderings of the kinds are injected under: every
#: kind, and the defects alone.
EVERY_KIND = "{{" + context_assembler.BRIEF_CATEGORIES_KEY + "}}"
DEFECT_KINDS = "{{" + context_assembler.DEFECT_CATEGORIES_KEY + "}}"


# --------------------------------------------------------------------------
# The harness's list, read from its file, and this module's list
# --------------------------------------------------------------------------

#: The harness's own list, located where the loader locates it and read off
#: the disk as JSON rather than through the loader under test, so the no-key
#: fallback is compared with the file and not with anything the code says.
SHIPPED_FILE = schema_validator.vocabulary_file(
    schema_validator.BRIEF_CATEGORIES_VOCABULARY, REPO_ROOT)
SHIPPED_DOCUMENT = json.loads(SHIPPED_FILE.read_text(encoding="utf-8"))
SHIPPED_KINDS = tuple(SHIPPED_DOCUMENT[ENTRIES])

#: The harness kind this module's list leaves out: the first one marked a
#: defect, so it is told by the Inspector's rendering as well as by the one
#: that tells every kind, and its absence can be asked of both.
LEFT_OUT = next(kind for kind in SHIPPED_KINDS if kind[DEFECT])

#: The kind this module's list adds. Coined, so a search for it is a search
#: for this kind and nothing else, and marked a defect for the reason above.
ADDED = {
    NAME: "zzz-a-kind-only-this-repository-files",
    DEFINITION: "a defect this fixture repository sorts its work by, which "
                "no list the harness ships declares.",
    DEFECT: True,
}

#: The repository's own list: the harness's, less one kind and plus another.
REPOSITORY_KINDS = tuple(
    [kind for kind in SHIPPED_KINDS if kind[NAME] != LEFT_OUT[NAME]] + [ADDED])
REPOSITORY_DOCUMENT = {**SHIPPED_DOCUMENT, ENTRIES: list(REPOSITORY_KINDS)}
REPOSITORY_NAMES = [kind[NAME] for kind in REPOSITORY_KINDS]

#: Where a target built here keeps that list. Not the path the starter
#: configuration names, so a path reading the template's default instead of
#: the configured value finds nothing there.
KINDS_REL = ".harness/zzz-the-kinds-we-file-under.json"


def kinds_text(document=REPOSITORY_DOCUMENT) -> str:
    return json.dumps(document, indent=2) + "\n"


def write_case(path: Path, case: str) -> None:
    """Write `path` broken the way story-223's case `case` names: missing, a
    directory where a file should be, bytes, text, or a document failing a
    check. The cases are that module's; only where they are written is this
    module's."""
    broken = MALFORMED[case]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        path.rmdir()
    elif path.exists():
        path.unlink()
    if broken is UNREADABLE:
        path.mkdir()
    elif isinstance(broken, bytes):
        path.write_bytes(broken)
    elif isinstance(broken, str):
        path.write_text(broken, encoding="utf-8")
    elif broken is not MISSING:
        path.write_text(json.dumps(broken), encoding="utf-8")


CASES = pytest.mark.parametrize("case", sorted(MALFORMED))

#: A missing file, one that is not JSON, and one failing a check the harness's
#: list is held to: the ways the criterion names, for the entry points
#: that take a whole process to drive. Every way is driven through the loader,
#: filing, fetching and l5-run below.
REPRESENTATIVE = pytest.mark.parametrize(
    "case", ["missing", "not JSON", "no kind marked as a defect"])


# --------------------------------------------------------------------------
# A target holding the repository's list, naming it or not
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Listing:
    """Whether a target names its list, and what follows for the kinds.

    The target holds the repository's file either way. Naming it, the added
    kind is the one accepted and told and the left-out kind the one refused
    and untold; naming none, it is the other way about, because the list is
    then the harness's — and a reader that went looking for the file anyway
    would be caught there.
    """

    label: str
    named: bool

    @property
    def kinds(self) -> tuple:
        return REPOSITORY_KINDS if self.named else SHIPPED_KINDS

    @property
    def accepted(self) -> dict:
        return ADDED if self.named else LEFT_OUT

    @property
    def refused(self) -> dict:
        return LEFT_OUT if self.named else ADDED

    def settings(self) -> dict:
        return {KEY: KINDS_REL} if self.named else {}


LISTINGS = (Listing("the repository's own list", True),
            Listing("no list named", False))


@pytest.fixture(params=LISTINGS, ids=[one.label for one in LISTINGS])
def listing(request) -> Listing:
    return request.param


def config_lines(**settings: str) -> str:
    lines = ["workflow: story-workflow", "test_command: echo tests-ok"]
    lines += [f"{key}: {value}" for key, value in settings.items()]
    return "\n".join(lines) + "\n"


def kinds_target(tmp_path: Path, listing: Listing, *,
                 name: str = "kinds-target") -> tuple[Path, dict]:
    """A target directory holding the repository's list and a configuration
    naming it or not, and that configuration as the harness loads it."""
    root = Path(tmp_path) / name
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / KINDS_REL).write_text(kinds_text(), encoding="utf-8")
    (root / ".harness" / "config.yaml").write_text(
        config_lines(**listing.settings()), encoding="utf-8")
    return root, harness_config.load_config(root)


# ==========================================================================
# The declaration and its one resolver
# ==========================================================================


def test_the_configuration_schema_declares_the_key_and_its_contract():
    """Declared and described: resolved against the target root, in the form
    of the harness's own file and the fields of each entry, the harness's list
    when unset, and refused when it cannot be loaded. That a configured value
    is a path the resolver reads is what the resolver tests below drive."""
    assert KEY in harness_config.declared_config_keys()
    declared = schema_validator.load_schema(
        harness_config.CONFIG_SCHEMA_NAME)["properties"][KEY]
    description = declared["description"]
    # The schema names the file as a repository-relative path, which text
    # writes with forward slashes on every system.
    assert SHIPPED_FILE.relative_to(REPO_ROOT).as_posix() in description
    for field in (NAME, DEFINITION, DEFECT):
        assert field in description, field
    assert "target root" in description
    assert "Unset" in description or "unset" in description
    assert "refused" in description


def test_unset_the_list_is_the_harnesss_own_file(tmp_path):
    """The resolver answers the harness's file at the harness root it is
    given, and what that file declares is what the shipped file says read
    from disk. Its control is the next test, where the same resolver answers
    a target's own path."""
    target, config = kinds_target(tmp_path, LISTINGS[1])
    assert KEY not in config
    assert harness_config.brief_categories_file(target, config) == SHIPPED_FILE
    loaded = schema_validator.load_vocabulary_file(
        harness_config.brief_categories_file(target, config))
    assert list(loaded) == list(SHIPPED_KINDS)

    elsewhere = tmp_path / "another-harness"
    assert harness_config.brief_categories_file(target, config, elsewhere) == \
        schema_validator.vocabulary_file(
            schema_validator.BRIEF_CATEGORIES_VOCABULARY, elsewhere)
    assert harness_config.brief_categories_problems(target, config) == []


def test_set_the_list_is_the_named_path_against_the_target_root(
        tmp_path, monkeypatch):
    """Resolved against the target root and not the working directory: the
    process stands somewhere else entirely and the path still lands in the
    target."""
    target, config = kinds_target(tmp_path, LISTINGS[0])
    somewhere_else = tmp_path / "somewhere-else"
    somewhere_else.mkdir()
    monkeypatch.chdir(somewhere_else)

    resolved = harness_config.brief_categories_file(target, config)
    assert resolved == target / KINDS_REL
    assert resolved != SHIPPED_FILE
    assert [kind[NAME] for kind in schema_validator.load_vocabulary_file(
        resolved)] == REPOSITORY_NAMES
    assert harness_config.brief_categories_problems(target, config) == []


# ==========================================================================
# One reading, the same checks
# ==========================================================================


@CASES
def test_a_repositorys_list_is_refused_exactly_as_the_harnesss_would_be(
        case, tmp_path):
    """The same document, broken the same way, written once as a target's
    list and once as a harness root's own: each is refused naming its own
    file, carrying that file, and in the same words but for the path — the
    checks are one set, run by the same code, whoever's list it is."""
    target_file = tmp_path / "target" / KINDS_REL
    write_case(target_file, case)
    harness = tmp_path / "harness"
    harness_file = schema_validator.vocabulary_file(
        schema_validator.BRIEF_CATEGORIES_VOCABULARY, harness)
    write_case(harness_file, case)

    with pytest.raises(schema_validator.UnloadableVocabulary) as as_target:
        schema_validator.load_vocabulary_file(target_file)
    with pytest.raises(schema_validator.UnloadableVocabulary) as as_harness:
        schema_validator.load_vocabulary(
            schema_validator.BRIEF_CATEGORIES_VOCABULARY, harness)

    assert as_target.value.path == target_file
    assert as_harness.value.path == harness_file
    assert str(target_file) in str(as_target.value)
    assert str(as_target.value).replace(str(target_file), "<the file>") == \
        str(as_harness.value).replace(str(harness_file), "<the file>")


def _module_strings(tree: ast.Module) -> dict[str, str]:
    """Module-level names bound to a string, so a read through a constant is
    read as the key it names."""
    bound = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bound[target.id] = node.value.value
    return bound


def readers_of_the_entries(paths) -> set[tuple[str, str]]:
    """Every function, by file and name, that reads a vocabulary's list of
    entries off a document: `.get(<entries>)` or `[<entries>]`, the key
    written as the literal, as a module-level name bound to it, or as the
    loader's own constant reached through its module.

    Any second copy of the checks has to begin by reading that list, so this
    is where one would show up whatever it then went on to check.
    """
    found: set[tuple[str, str]] = set()
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        constants = _module_strings(tree)

        def names_the_entries(node) -> bool:
            if isinstance(node, ast.Constant):
                return node.value == ENTRIES
            if isinstance(node, ast.Name):
                return constants.get(node.id) == ENTRIES
            return isinstance(node, ast.Attribute) and \
                node.attr == "VOCABULARY_ENTRIES"

        def visit(node, function: str) -> None:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function = node.name
            reads = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get" and node.args
                and names_the_entries(node.args[0])
            ) or (isinstance(node, ast.Subscript)
                  and names_the_entries(node.slice))
            if reads:
                found.add((Path(path).name, function))
            for child in ast.iter_child_nodes(node):
                visit(child, function)

        visit(tree, "<module>")
    return found


#: Every harness source a second copy could live in.
HARNESS_SOURCES = sources_to_scan() + sorted((REPO_ROOT / "hooks").glob("*.py"))

#: The one reading, named off the function itself.
THE_ONE_READER = (Path(schema_validator.__file__).name,
                  schema_validator.load_vocabulary_file.__name__)


def test_one_function_reads_a_vocabularys_entries():
    """No second copy of the checks exists: across the orchestration modules,
    the scripts and the hooks, the list of entries is read by one function,
    the loader every reader goes through."""
    assert len(HARNESS_SOURCES) > 10
    assert readers_of_the_entries(HARNESS_SOURCES) == {THE_ONE_READER}


@pytest.mark.parametrize("planted", [
    f"def second_copy(document):\n    return document.get({ENTRIES!r})\n",
    "import schema_validator\n\n\ndef second_copy(document):\n"
    "    return document[schema_validator.VOCABULARY_ENTRIES]\n",
    f"LISTED = {ENTRIES!r}\n\n\ndef second_copy(document):\n"
    "    return document.get(LISTED, [])\n",
], ids=["a literal", "the loader's constant", "a constant of its own"])
def test_the_scan_reports_a_second_reading_planted_beside_the_sources(
        planted, tmp_path):
    """The control for the absence above: a module reading the entries each
    way a second copy could, scanned with the harness's sources, is reported
    beside the one reader."""
    module = tmp_path / "a_second_copy.py"
    module.write_text(planted, encoding="utf-8")
    assert readers_of_the_entries([*HARNESS_SOURCES, module]) == {
        THE_ONE_READER, (module.name, "second_copy")}


# ==========================================================================
# Every path takes the kinds from the target's list
# ==========================================================================


def test_brief_filing_holds_a_brief_to_the_targets_list(listing, tmp_path):
    """Every kind of the list passes the shape and goes on to the next check
    — the workflow, which the brief names undefined so nothing is queued —
    and the other list's distinguishing kind is refused as malformed, naming
    the field."""
    target, config = kinds_target(tmp_path, listing)
    harness = harness_mirror(tmp_path)
    for kind in listing.kinds:
        accepted = brief_filing.file_brief(
            a_brief(**{FIELD: kind[NAME]}, workflow=UNDEFINED_WORKFLOW),
            config, target, harness)
        assert accepted.outcome == brief_filing.UNKNOWN_WORKFLOW, \
            (kind[NAME], accepted)

    refused_here = brief_filing.file_brief(
        a_brief(**{FIELD: listing.refused[NAME]}, workflow=UNDEFINED_WORKFLOW),
        config, target, harness)
    assert refused_here.outcome == brief_filing.MALFORMED, refused_here
    assert f"$.{FIELD}" in refused_here.detail, refused_here.detail


def test_brief_fetch_holds_a_brief_to_the_targets_list(listing, tmp_path):
    """The fetch a plan is made from: a brief of the listed kind comes back
    whole, and one of the other list's kind is refused, naming the field."""
    target, config = kinds_target(tmp_path, listing)
    harness = harness_mirror(tmp_path)
    accepted = fetched(with_a_brief(tmp_path / "listed", a_brief(
        **{FIELD: listing.accepted[NAME]}, workflow=MIRROR_WORKFLOW)),
        target, harness, **listing.settings())
    assert accepted.fetched is True, accepted.reason

    other = fetched(with_a_brief(tmp_path / "unlisted", a_brief(
        **{FIELD: listing.refused[NAME]}, workflow=MIRROR_WORKFLOW)),
        target, harness, **listing.settings())
    assert refused(other), other
    assert FIELD in other.reason, other.reason


def test_the_inspectors_check_of_each_finding_holds_it_to_the_targets_list(
        listing, tmp_path):
    """A whole inspection of a target holding its list: the finding of the
    listed kind is filed, and the one of the other list's kind is dropped as
    malformed, named by its slug and the field it failed."""
    target = target_repository(tmp_path, files={
        **TRACKED_FILES, KINDS_REL: kinds_text()})
    listed = a_finding(slug="zzz-of-the-listed-kind",
                       **{FIELD: listing.accepted[NAME]})
    unlisted = a_finding(slug="zzz-of-the-unlisted-kind",
                         **{FIELD: listing.refused[NAME]})

    found = inspecting(tmp_path, act=writes(listed, unlisted),
                       harness=harness_mirror(tmp_path), target=target,
                       config=configuration(**listing.settings()))

    assert found.filed_slugs == [listed["slug"]], found.report.dropped
    (drop,) = found.dropped(inspection.MALFORMED)
    assert drop.detail.startswith(f"{unlisted['slug']}:"), drop.detail
    assert f"$.{FIELD}" in drop.detail, drop.detail


# --------------------------------------------------------------------------
# A run, under a workflow this module builds
# --------------------------------------------------------------------------

#: A stage that writes a record in the verdict's shape — the shape whose
#: classification refers to the kinds — under a name of its own, and the
#: verifying stage after it. The first stage is not the verifier, so what it
#: wrote is checked against its shape and routes nothing.
CLASSIFIED_RECORD = "zzz-a-record-classified-by-kind.json"
assert len(VERDICT_SHAPES) == 1, VERDICT_SHAPES
KINDS_WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(outputs=(CLASSIFIED_RECORD,),
                            schemas={CLASSIFIED_RECORD: VERDICT_SHAPES[0]}),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: VERDICT_SHAPES[0]}),
    name="zzz-kinds-workflow",
)
CLASSIFYING_STAGE = KINDS_WORKFLOW["stages"][0]["name"]
PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}
STORY_ID = conftest.SAMPLE_STORY_ID


@pytest.fixture
def configured_workflow() -> str:
    """Point the shared target fixture at the workflow built above."""
    return KINDS_WORKFLOW["name"]


@pytest.fixture
def kinds_harness(tmp_path) -> Path:
    """A harness root holding the built workflow, with the programs a stage
    runs on itself copied in, because each resolves its harness root from its
    own location."""
    return conftest.materialize_workflow(
        KINDS_WORKFLOW, tmp_path / "kinds-harness",
        copy=("scripts", "orchestration", "hooks"))


class ClassifyingRunner:
    """Stands in for the agent runner: the classifying stage writes its record
    under the kind it was given, the verifying stage passes, and every prompt
    and stage is recorded. `breaks_the_list` makes the classifying stage
    overwrite the target's list in the tree it works in, as a story's own work
    could."""

    #: The stage that writes a record, and the name it writes it under.
    writing_stage = CLASSIFYING_STAGE
    record = CLASSIFIED_RECORD

    def __init__(self, run_dir: Path, kind: str, *,
                 breaks_the_list: bool = False):
        self.run_dir = run_dir
        self.kind = kind
        self.breaks_the_list = breaks_the_list
        self.calls: list[str] = []
        self.prompts: dict[str, str] = {}

    def document(self) -> dict:
        """What the writing stage writes: a verdict classified under the kind
        this runner was given."""
        return a_verdict_classifying(self.kind)

    def __call__(self, prompt, *, stage, cwd, log_path, **_):
        self.calls.append(stage)
        self.prompts[stage] = prompt
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"===== stage: {stage} =====\n")
        if stage == self.writing_stage:
            (self.run_dir / self.record).write_text(
                json.dumps(self.document()), encoding="utf-8")
            if self.breaks_the_list:
                (Path(cwd) / KINDS_REL).write_text("{ not a list",
                                                   encoding="utf-8")
        elif stage == conftest.VERIFYING_STAGE:
            (self.run_dir / conftest.VERIFICATION_RESULT).write_text(
                json.dumps(PASS), encoding="utf-8")
        return AgentResult(ok=True, result_text=f"{stage} done")


def name_the_list(target: Path, *, named: bool = True,
                  text: str | None = None) -> None:
    """Write the repository's list into the target, name it in the
    configuration where asked, and commit — a run starts from a clean tree."""
    (target / KINDS_REL).parent.mkdir(parents=True, exist_ok=True)
    (target / KINDS_REL).write_text(text or kinds_text(), encoding="utf-8")
    if named:
        config = target / ".harness" / "config.yaml"
        config.write_text(config.read_text(encoding="utf-8")
                          + f"{KEY}: {KINDS_REL}\n", encoding="utf-8")
    commit_setup(target, "name this repository's list of brief kinds")


def run_classifying(target: Path, harness: Path, kind: str, *,
                    runner_type: type = ClassifyingRunner, **runner_options):
    run_dir = conftest.run_dir_for(target)
    runner = runner_type(run_dir, kind, **runner_options)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    return code, runner, run_dir


def events_of(run_dir: Path) -> str:
    path = run_dir / "events.log"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


@pytest.mark.parametrize("role", ["accepted", "refused"])
def test_the_coordinators_check_holds_a_record_to_the_targets_list(
        role, listing, target_root, kinds_harness):
    """Driven through a run: a record classified under the listed kind passes
    the check after its stage and the run completes through the verifier; one
    classified under the other list's kind stops the run there, as an invalid
    artifact naming the field, and the verifier is never reached."""
    name_the_list(target_root, named=listing.named)
    kind = getattr(listing, role)[NAME]

    code, runner, run_dir = run_classifying(target_root, kinds_harness, kind)

    if role == "accepted":
        assert code == 0, (runner.calls, events_of(run_dir))
        assert runner.calls == [CLASSIFYING_STAGE, conftest.VERIFYING_STAGE]
    else:
        assert code != 0, runner.calls
        assert runner.calls == [CLASSIFYING_STAGE]
        assert story_coordinator.load_state(run_dir).status == "escalated"
        said = events_of(run_dir)
        assert CLASSIFIED_RECORD in said and f".{FIELD}" in said, said


# --------------------------------------------------------------------------
# The check a stage runs on itself
# --------------------------------------------------------------------------


def a_turn_of(target: Path, workflow: dict, name: str, document: dict) -> Path:
    """A run directory inside the target at the moment the first stage of
    `workflow` ends its turn, its record `name` written after the baseline and
    holding `document`."""
    config = harness_config.load_config(target)
    run_dir = target / config.get("runs_dir", ".harness/runs") / STORY_ID
    run_dir.mkdir(parents=True, exist_ok=True)
    stage = workflow["stages"][0]
    story_coordinator.save_state(run_dir, story_coordinator.RunState(
        story_id=STORY_ID, branch=f"story/{STORY_ID}",
        current_stage=stage["name"], workflow=workflow["name"]))
    watched = (story_coordinator.required_artifacts(stage)
               + story_coordinator.conditional_artifacts(stage))
    story_coordinator.write_output_baseline(
        run_dir, stage["name"],
        story_coordinator.artifact_signatures(run_dir, watched))
    record = run_dir / name
    record.write_text(json.dumps(document), encoding="utf-8")
    conftest.set_modification_time(
        record, ns=record.stat().st_mtime_ns + 1_000_000_000)
    return run_dir


def a_turn_ending(target: Path, kind: str) -> Path:
    """A run directory inside the target at the moment the classifying
    stage's turn ends, its record written after the baseline and classified
    under `kind`."""
    return a_turn_of(target, KINDS_WORKFLOW, CLASSIFIED_RECORD,
                     a_verdict_classifying(kind))


def stop_hook(harness: Path, run_dir: Path) -> dict | None:
    """What the end-of-turn hook decided, or None when it decided nothing.

    Started through the suite's interpreter, as the harness starts its own
    scripts, never by its first line, which Windows does not read.
    """
    result = subprocess.run(
        [sys.executable, str(harness / "hooks" / agent_runner.STOP_NAME),
         str(run_dir), CLASSIFYING_STAGE],
        input=json.dumps({"hook_event_name": agent_runner.STOP_EVENT}),
        capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else None


def test_the_check_a_stage_runs_on_itself_holds_it_to_the_targets_list(
        listing, tmp_path, kinds_harness):
    """Mid-turn, as `l5-check`, and at the end of the turn, as the hook: a
    record of the listed kind is complete and the hook says nothing; a record
    of the other list's kind is invalid, named at the field, the command
    exits non-zero and the hook blocks the turn."""
    for role, complete in (("accepted", True), ("refused", False)):
        target, _ = kinds_target(tmp_path, listing, name=f"self-check-{role}")
        run_dir = a_turn_ending(target, getattr(listing, role)[NAME])

        verdict = output_check.check(run_dir, CLASSIFYING_STAGE,
                                     harness_root=kinds_harness)
        command = subprocess.run(
            [sys.executable,
             str(kinds_harness / "scripts" / output_check.SCRIPT_NAME),
             str(run_dir), CLASSIFYING_STAGE], capture_output=True, text=True)
        decision = stop_hook(kinds_harness, run_dir)

        assert verdict.problem is None, verdict.problem
        if complete:
            assert verdict.complete, verdict
            assert command.returncode == 0, command.stdout + command.stderr
            assert decision is None, decision
        else:
            assert verdict.invalid and f".{FIELD}" in verdict.invalid, verdict
            assert command.returncode != 0
            assert f".{FIELD}" in command.stderr, command.stderr
            assert decision and decision["decision"] == "block", decision


def test_a_self_check_against_an_unloadable_list_is_a_problem_not_a_pass(
        tmp_path, kinds_harness):
    """A list that cannot be loaded is a check that could not run: the check
    names the file and is not complete rather than passing, and the hook,
    whose bias is to let a turn end, says nothing. The record is one the hook
    blocks while the list loads, which is the control for its silence."""
    target, _ = kinds_target(tmp_path, LISTINGS[0])
    run_dir = a_turn_ending(target, LEFT_OUT[NAME])
    assert stop_hook(kinds_harness, run_dir)["decision"] == "block"

    write_case(target / KINDS_REL, "not JSON")

    verdict = output_check.check(run_dir, CLASSIFYING_STAGE,
                                 harness_root=kinds_harness)
    assert verdict.problem and str(target / KINDS_REL) in verdict.problem
    assert not verdict.complete
    assert stop_hook(kinds_harness, run_dir) is None


# --------------------------------------------------------------------------
# A stage whose artifacts carry no kind, against a broken list
# --------------------------------------------------------------------------

#: A record of the files a stage touched, in the groups the coordinator reads
#: such a record by, carrying no kind; and the shape it is checked against: of
#: the shipped shapes referring to no vocabulary, the one that accepts this
#: record and refuses it once a group is not a list. Found rather than named,
#: as the verdict's shape is, and found by a refusal as well as an acceptance,
#: so the stage's artifact is one its shape really checks rather than one a
#: permissive shape lets through unread.
UNCLASSIFIED_DOCUMENT = {group: []
                         for group in story_coordinator.CHANGED_FILE_GROUPS}
UNCLASSIFIED_SHAPES = [
    name for name in schema_validator.shipped_schemas(REPO_ROOT)
    if name not in REFERRING
    and not schema_validator.validate(
        UNCLASSIFIED_DOCUMENT, schema_validator.load_schema(name, REPO_ROOT))
    and schema_validator.validate(
        {**UNCLASSIFIED_DOCUMENT,
         story_coordinator.CHANGED_FILE_GROUPS[0]: "not a list"},
        schema_validator.load_schema(name, REPO_ROOT))]
assert len(UNCLASSIFIED_SHAPES) == 1, UNCLASSIFIED_SHAPES
UNCLASSIFIED_RECORD = "zzz-a-record-carrying-no-kind.json"

#: The workflow above with its first stage writing that record instead of a
#: classified one, so nothing the stage writes refers to the kinds, as nothing
#: a stage writes in recording what it changed does.
UNCLASSIFIED_WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(UNCLASSIFIED_RECORD,),
        schemas={UNCLASSIFIED_RECORD: UNCLASSIFIED_SHAPES[0]}),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: VERDICT_SHAPES[0]}),
    name="zzz-unclassified-workflow",
)
UNCLASSIFIED_STAGE = UNCLASSIFIED_WORKFLOW["stages"][0]["name"]


class UnclassifiedRunner(ClassifyingRunner):
    """The same stand-in under the workflow just above: its first stage
    writes its record of the files it touched, and breaks the list where
    asked exactly as the classifying stage does. It classifies nothing, so
    the kind it is handed is never written."""

    writing_stage = UNCLASSIFIED_STAGE
    record = UNCLASSIFIED_RECORD

    def document(self) -> dict:
        return UNCLASSIFIED_DOCUMENT


@pytest.fixture
def unclassified_harness(tmp_path) -> Path:
    """A harness root holding that workflow, with the programs a stage runs on
    itself copied in, as `kinds_harness` holds the classifying one."""
    return conftest.materialize_workflow(
        UNCLASSIFIED_WORKFLOW, tmp_path / "unclassified-harness",
        copy=("scripts", "orchestration", "hooks"))


def test_a_stage_whose_artifacts_carry_no_kind_is_told_its_list_is_unloadable(
        tmp_path, unclassified_harness):
    """The check a stage runs on itself gives the coordinator's answer even
    when nothing the stage wrote refers to the kinds: with the target's list
    broken, the check names the file and is not complete, and `l5-check`
    exits non-zero naming it. The control is the same turn, the same record
    and the same stage asked first with the list loading, where the check is
    complete and the command exits zero — so the problem is the list, and not
    a record or a stage the check could not answer for."""
    assert UNCLASSIFIED_SHAPES[0] not in REFERRING
    target, _ = kinds_target(tmp_path, LISTINGS[0])
    run_dir = a_turn_of(target, UNCLASSIFIED_WORKFLOW, UNCLASSIFIED_RECORD,
                        UNCLASSIFIED_DOCUMENT)
    command_line = [sys.executable,
                    str(unclassified_harness / "scripts"
                        / output_check.SCRIPT_NAME),
                    str(run_dir), UNCLASSIFIED_STAGE]

    loading = output_check.check(run_dir, UNCLASSIFIED_STAGE,
                                 harness_root=unclassified_harness)
    assert loading.complete, loading
    command = subprocess.run(command_line, capture_output=True, text=True)
    assert command.returncode == 0, command.stdout + command.stderr

    write_case(target / KINDS_REL, "not JSON")

    broken = output_check.check(run_dir, UNCLASSIFIED_STAGE,
                                harness_root=unclassified_harness)
    assert broken.problem and str(target / KINDS_REL) in broken.problem, broken
    assert not broken.complete
    command = subprocess.run(command_line, capture_output=True, text=True)
    assert command.returncode != 0
    assert str(target / KINDS_REL) in command.stderr, command.stderr


@pytest.mark.parametrize("configured_workflow", [UNCLASSIFIED_WORKFLOW["name"]])
@pytest.mark.parametrize("breaks_the_list", [False, True],
                         ids=["the list loads", "the stage breaks the list"])
def test_a_stage_whose_artifacts_carry_no_kind_stops_at_its_artifact_check(
        breaks_the_list, configured_workflow, target_root,
        unclassified_harness):
    """Driven through a run, the coordinator answers as the self-check above
    does: the stage that writes nothing classified breaks the list in the tree
    it works in, and the check of its artifacts stops the run there, recorded
    as an escalation naming the file, and the verifier is never reached. The
    control is the same run with the list left alone, which completes through
    the verifier."""
    name_the_list(target_root)

    code, runner, run_dir = run_classifying(
        target_root, unclassified_harness, ADDED[NAME],
        runner_type=UnclassifiedRunner, breaks_the_list=breaks_the_list)

    if not breaks_the_list:
        assert code == 0, (runner.calls, events_of(run_dir))
        assert runner.calls == [UNCLASSIFIED_STAGE, conftest.VERIFYING_STAGE]
        return
    assert code not in (0, 1), code
    assert runner.calls == [UNCLASSIFIED_STAGE]
    state = story_coordinator.load_state(run_dir)
    assert state.status == "escalated"
    # A stop at the next stage's render would leave that stage current; the
    # runner is called only after a render, so the calls cannot tell them apart.
    assert state.current_stage == UNCLASSIFIED_STAGE, state.current_stage
    said = events_of(run_dir)
    assert str(conftest.run_root_for(target_root) / KINDS_REL) in said, said


# --------------------------------------------------------------------------
# A checking stage's own findings, at completion
# --------------------------------------------------------------------------

#: Where the built stages declare an inspection's result, which is what the
#: completion account and the filing beside it read the run directory by.
INSPECTED_RESULT = "zzz-inspection-findings.json"
INSPECTING_STAGES = [{"name": conftest.VERIFYING_STAGE,
                      "inspection": {"result": INSPECTED_RESULT}}]


def own_left(slug: str, kind: str) -> dict:
    """One finding of the checking stage's own the run left, classified under
    `kind`, carrying a slug of its own so no two are the same brief."""
    finding = own_finding(kind)
    classification = {**finding[story_inspection.CLASSIFICATION], "slug": slug}
    return {"slug": slug,
            "finding": {**finding, story_inspection.CLASSIFICATION: classification}}


def a_run_that_left(target: Path, *entries: dict) -> Path:
    run_dir = target / ".harness" / "runs" / STORY_ID
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / story_inspection.accounting_artifact_file(
        INSPECTED_RESULT, 1)).write_text(
        json.dumps({"own_left": list(entries)}), encoding="utf-8")
    return run_dir


def test_a_checking_stages_own_findings_are_classified_against_the_targets_list(
        listing, tmp_path):
    """The completion account sends the finding of the listed kind on and
    names the other as unclassified; the filing beside it, reading the same
    run directory, files exactly the first."""
    target, config = kinds_target(tmp_path, listing)
    conftest.init_repository(target)
    listed = own_left("zzz-own-of-the-listed-kind", listing.accepted[NAME])
    unlisted = own_left("zzz-own-of-the-unlisted-kind", listing.refused[NAME])
    run_dir = a_run_that_left(target, listed, unlisted)

    account = story_inspection.account_for_the_report(
        run_dir, INSPECTING_STAGES, target_root=target, config=config)
    assert account.problem == "", account.problem
    assert [one.slug for one in account.to_the_backlog] == [listed["slug"]]
    assert account.discarded == ()
    (unclassified,) = account.unclassified
    assert unclassified.slug == unlisted["slug"]
    assert FIELD in unclassified.ground, unclassified.ground

    story_inspection.file_at_completion(run_dir, target, config, REPO_ROOT,
                                        STORY_ID, INSPECTING_STAGES)
    queued = [json.loads(path.read_text(encoding="utf-8"))
              for path in outbox.entry_files(outbox.queue_dir(target))]
    assert len(queued) == 1, queued
    assert listing.accepted[NAME] in json.dumps(queued[0])
    assert listing.refused[NAME] not in json.dumps(queued[0])


def test_an_unloadable_list_at_completion_is_recorded_naming_the_file(tmp_path):
    """The account and the filing raise on nothing: an unloadable list is the
    account's problem, naming the file, and the filing's recorded failure,
    naming it too — and nothing is filed against the harness's list instead.
    The finding is of a harness kind, which the test above files when no list
    is named, so an empty queue here is the list refused rather than a finding
    nothing would have filed."""
    target, config = kinds_target(tmp_path, LISTINGS[0])
    conftest.init_repository(target)
    run_dir = a_run_that_left(
        target, own_left("zzz-own-of-a-harness-kind", LEFT_OUT[NAME]))
    write_case(target / KINDS_REL, "not JSON")

    account = story_inspection.account_for_the_report(
        run_dir, INSPECTING_STAGES, target_root=target, config=config)
    assert str(target / KINDS_REL) in account.problem, account.problem

    story_inspection.file_at_completion(run_dir, target, config, REPO_ROOT,
                                        STORY_ID, INSPECTING_STAGES)
    assert str(target / KINDS_REL) in events_of(run_dir)
    assert outbox.entry_files(outbox.queue_dir(target)) == []


# --------------------------------------------------------------------------
# Every prompt told the kinds
# --------------------------------------------------------------------------


def told_by_its_reader(template: str, target: Path, tmp_path: Path,
                       monkeypatch) -> str:
    """`template` rendered by the code that renders it, for `target`: the
    inspection's render for the Inspector's, the launcher started inside the
    target for the assist agent's, and the coordinator's stage render for
    every other."""
    config = harness_config.load_config(target)
    if template == inspection.INSPECTOR_PROMPT:
        return inspection._render(
            REPO_ROOT, target, config,
            inspection.Scope(path="", kind=inspection.SOURCE), (),
            filed_query.Answer(answered=False, reason="no query ran here"),
            tmp_path / "findings.json")
    if template == ASSIST_TEMPLATE:
        with monkeypatch.context() as inside:
            inside.chdir(target)
            return appended(launching(inside, harness_root=REPO_ROOT))
    workflow = conftest.build_workflow(conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE, prompt=template))
    context = context_assembler.build_context(
        story_text="", story={}, run_dir=tmp_path / "run", target_root=target,
        harness_root=REPO_ROOT, config=config, rules={"blocked_paths": []},
        workflow=workflow, retry_count=0)
    return context_assembler.render(
        context_assembler.load_template(REPO_ROOT, template), context)


def kinds_told(template: str, kinds) -> list[dict]:
    """The kinds a template is told of a list, in its own words or in those of
    a shared text it names: every one, or the defects."""
    if EVERY_KIND in conftest.prompt_as_given(template):
        return list(kinds)
    return [kind for kind in kinds if kind[DEFECT]]


@pytest.mark.parametrize("template", TOLD)
def test_each_prompt_told_the_kinds_is_told_the_targets(
        template, tmp_path, monkeypatch):
    """Rendered for a target naming its list, the prompt carries every kind of
    that list it is told, each with its definition, and not the left-out one.
    Rendered for the same target naming none, it carries the harness's —
    the left-out kind among them — and not the added one, which is the
    control for both absences."""
    renders = {}
    for one in LISTINGS:
        target, _ = kinds_target(tmp_path, one, name=f"told-{one.named}")
        renders[one.named] = told_by_its_reader(template, target, tmp_path,
                                                monkeypatch)

    for kind in kinds_told(template, REPOSITORY_KINDS):
        assert kind[DEFINITION] in renders[True], kind[NAME]
    for kind in kinds_told(template, SHIPPED_KINDS):
        assert kind[DEFINITION] in renders[False], kind[NAME]
    assert LEFT_OUT[DEFINITION] not in renders[True]
    assert ADDED[DEFINITION] not in renders[False]


# --------------------------------------------------------------------------
# l5-plan's renders, and its refusal
# --------------------------------------------------------------------------

#: The key a brief is fetched under in the planning cases.
BRIEF_KEY = "https://tracker.invalid/issues/224"


def planning_target(tmp_path: Path, name: str, *, case: str | None = None,
                    named: bool = True, command: Path | None = None):
    """A throwaway target `l5-plan` can plan in, holding the repository's
    list — or that list broken the way `case` names — naming it or not, and
    configured with a brief-fetch command where one is given. Committed before
    its origin is made, so it stands level with its remote."""
    planning = build_planning(tmp_path, name=name, remote=False)
    path = planning.root / KINDS_REL
    if case is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(kinds_text(), encoding="utf-8")
    else:
        write_case(path, case)
    settings = {KEY: KINDS_REL} if named else {}
    if command is not None:
        # Started by naming its shell, which Windows needs, and written as
        # the YAML command rule writes it, so a quoted command reads back whole.
        settings[filed_query.COMMAND_KEY] = conftest.yaml_command(
            conftest.fake_command(command))
    config = planning.root / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + "".join(
        f"{key}: {value}\n" for key, value in settings.items()),
        encoding="utf-8")
    planning.git("add", "-A")
    planning.git("commit", "-q", "-m", "name this repository's list")
    planning.remote = bare_remote(tmp_path, planning, name=f"origin-{name}",
                                  upstream=True)
    return planning


@pytest.fixture
def telling_harness(planning_harness) -> Path:
    """The planning harness with the planner's and the selector's templates
    each also told every kind, so what `l5-plan` renders them from is
    observable in the prompt each session is handed."""
    import workflow_selection

    for template in ("planner.md", workflow_selection.SELECTOR_PROMPT):
        path = planning_harness / "prompts" / template
        path.write_text(path.read_text(encoding="utf-8") + "\n" + EVERY_KIND
                        + "\n", encoding="utf-8")
    return planning_harness


def test_l5_plan_renders_the_selector_and_the_planner_from_the_targets_list(
        listing, tmp_path, telling_harness):
    """Both sessions a request starts — the workflow selector and the
    planner — are told the target's kinds, or the harness's where it names
    none, and not the other list's distinguishing kind."""
    planning = planning_target(tmp_path, "telling", named=listing.named)

    plan_on_a_terminal(planning, telling_harness, "a story request",
                       reply=b"\n", L5_STUB_SELECTION=answer(ADDING["name"]))

    selecting, planning_turn = invocations(planning)
    for session in (selecting, planning_turn):
        assert listing.accepted[DEFINITION] in session["prompt"]
        assert listing.refused[DEFINITION] not in session["prompt"]


@REPRESENTATIVE
def test_l5_plan_refuses_an_unloadable_list_before_it_fetches_or_invokes(
        case, tmp_path, planning_harness):
    """Named, and before anything: the fetch command never ran, no session
    was invoked, no artifact was written, and the tree, its status and its
    head are what they were. Its control is the next test."""
    transcript = tmp_path / "the-fetch-ran.json"
    command = recording(tmp_path / "command", transcript,
                        a_brief_to_plan(**{FIELD: ADDED[NAME]}))
    planning = planning_target(tmp_path, "refusing", case=case,
                               command=command)
    head, before = planning.head(), planning.tree()

    result = plan_without_a_terminal(planning, planning_harness,
                                     "--brief", BRIEF_KEY)

    assert result.returncode != 0, result.stdout
    assert str(planning.root / KINDS_REL) in result.stdout + result.stderr
    assert not transcript.exists(), "the brief was fetched"
    assert invocations(planning) == []
    assert list(planning.stories_dir.iterdir()) == []
    assert planning.tree() == before
    assert planning.status() == ""
    assert planning.head() == head


def test_the_same_planning_with_a_list_that_loads_fetches_and_invokes(
        tmp_path, planning_harness):
    """The control for every absence above: the same target with its list
    loading fetches the brief — of the kind only that list declares — and
    reaches a session."""
    transcript = tmp_path / "the-fetch-ran.json"
    command = recording(tmp_path / "command", transcript,
                        a_brief_to_plan(**{FIELD: ADDED[NAME]}))
    planning = planning_target(tmp_path, "loading", command=command)

    plan_without_a_terminal(planning, planning_harness, "--brief", BRIEF_KEY)

    assert transcript.exists()
    assert len(invocations(planning)) == 1


# ==========================================================================
# An unloadable list is refused before any work starts
# ==========================================================================


def git_branches(root: Path) -> set[str]:
    listing = subprocess.run(
        ["git", "-C", str(root), "branch", "--format=%(refname:short)"],
        capture_output=True, text=True, check=True).stdout
    return set(listing.split())


@CASES
def test_l5_run_refuses_an_unloadable_list_before_anything_exists(
        case, target_root, kinds_harness, capsys):
    """Named, and before a run directory, a state, a log, a branch or a
    worktree exists or any agent runs. Its control is the next test, the same
    target whose list loads, where every one of those exists."""
    name_the_list(target_root)
    write_case(target_root / KINDS_REL, case)
    commit_setup(target_root, "break the list")
    before = git_branches(target_root)
    tree = conftest.run_root_for(target_root)

    code, runner, run_dir = run_classifying(target_root, kinds_harness,
                                            ADDED[NAME])

    assert code == 1
    assert str(target_root / KINDS_REL) in capsys.readouterr().err
    assert runner.calls == []
    assert not run_dir.exists()
    assert not conftest.log_path_for(target_root).exists()
    assert not tree.exists()
    assert git_branches(target_root) == before


def test_the_same_run_with_a_list_that_loads_creates_what_the_refusal_did_not(
        target_root, kinds_harness):
    name_the_list(target_root)
    before = git_branches(target_root)

    code, runner, run_dir = run_classifying(target_root, kinds_harness,
                                            ADDED[NAME])

    assert code == 0, (runner.calls, events_of(run_dir))
    assert runner.calls
    assert (run_dir / "state.json").is_file()
    assert conftest.log_path_for(target_root).is_file()
    assert conftest.run_root_for(target_root).is_dir()
    assert git_branches(target_root) - before


def test_a_resumed_run_reads_the_list_in_the_tree_it_returns_to(
        target_root, kinds_harness, capsys):
    """The tree a run returns to already exists, so its list is the one
    read: broken there and sound in the invoked tree, the run is refused
    naming the worktree's file; sound there and broken in the invoked tree,
    it is not refused and its first stage runs."""
    name_the_list(target_root)
    worktree = conftest.worktree_a_run_left(target_root)
    write_case(worktree / KINDS_REL, "not JSON")

    code, runner, _ = run_classifying(target_root, kinds_harness, ADDED[NAME])

    assert code == 1
    said = capsys.readouterr().err
    assert str(worktree / KINDS_REL) in said, said
    assert str(target_root / KINDS_REL) not in said
    assert runner.calls == []

    (worktree / KINDS_REL).write_text(kinds_text(), encoding="utf-8")
    write_case(target_root / KINDS_REL, "not JSON")

    code, runner, _ = run_classifying(target_root, kinds_harness, ADDED[NAME])

    assert runner.calls, capsys.readouterr().err
    assert str(target_root / KINDS_REL) not in capsys.readouterr().err


def inspect_target(tmp_path: Path, *, case: str | None = None) -> Path:
    """A committed target naming its list — sound, or broken as `case` says
    — and nothing else, for l5-inspect to start in."""
    target = target_repository(tmp_path, name=f"inspect-{case or 'sound'}")
    path = target / KINDS_REL
    if case is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(kinds_text(), encoding="utf-8")
    else:
        write_case(path, case)
    (target / ".harness" / "config.yaml").write_text(
        config_lines(**{KEY: KINDS_REL}), encoding="utf-8")
    return target


class Reached(Exception):
    """Raised by the stand-in for the inspection, once it has been reached."""


def l5_inspect_in(target: Path, monkeypatch):
    """`l5-inspect` started in `target`, with the inspection it would run
    replaced by one recording that it was reached."""
    reached: list = []

    def stand_in(*args, **kwargs):
        reached.append(args)
        raise Reached

    module = conftest.load_script("l5-inspect", name="l5_inspect_under_test")
    monkeypatch.chdir(target)
    monkeypatch.setattr(module.sys, "argv", ["l5-inspect"])
    monkeypatch.setattr(inspection, "inspect", stand_in)
    return module, reached


@REPRESENTATIVE
def test_l5_inspect_refuses_an_unloadable_list_before_it_invokes(
        case, tmp_path, monkeypatch, capsys):
    target = inspect_target(tmp_path, case=case)
    module, reached = l5_inspect_in(target, monkeypatch)

    assert module.main() == 1
    assert str(target / KINDS_REL) in capsys.readouterr().err
    assert reached == []


def test_l5_inspect_with_a_list_that_loads_reaches_the_inspection(
        tmp_path, monkeypatch):
    """The control: the same target, its list loading, reaches the
    inspection it would invoke."""
    module, reached = l5_inspect_in(inspect_target(tmp_path), monkeypatch)
    with pytest.raises(Reached):
        module.main()
    assert len(reached) == 1


@REPRESENTATIVE
def test_l5_assist_refuses_an_unloadable_list_before_it_starts_a_session(
        case, tmp_path, monkeypatch):
    """The launcher exits naming the file rather than reaching its exec, the
    last thing it does. Its control is the next test, where the same target
    with its list loading reaches the exec."""
    target, _ = kinds_target(tmp_path, LISTINGS[0])
    write_case(target / KINDS_REL, case)
    monkeypatch.chdir(target)
    with pytest.raises(SystemExit) as exited:
        launching(monkeypatch, harness_root=REPO_ROOT)
    assert str(target / KINDS_REL) in str(exited.value.code)


def test_l5_assist_with_a_list_that_loads_starts_a_session(tmp_path,
                                                           monkeypatch):
    target, _ = kinds_target(tmp_path, LISTINGS[0])
    monkeypatch.chdir(target)
    assert ADDED[DEFINITION] in appended(
        launching(monkeypatch, harness_root=REPO_ROOT))


def test_l5_assist_outside_any_target_is_told_the_harnesss_list(
        tmp_path, monkeypatch):
    """A session started where no target is still starts, told the
    harness's kinds."""
    nowhere = tmp_path / "no-target-here"
    nowhere.mkdir()
    assert harness_config.target_root(nowhere) is None
    monkeypatch.chdir(nowhere)
    prompt = appended(launching(monkeypatch, harness_root=REPO_ROOT))
    assert LEFT_OUT[DEFINITION] in prompt
    assert ADDED[DEFINITION] not in prompt


@CASES
def test_filing_and_fetching_report_an_unloadable_list_as_a_refusal(
        case, tmp_path):
    """Both raise on nothing, so the list they could not load comes back as a
    refusal naming the target's file — and not as the harness's own shape
    failing to load, which is what a broken harness list is reported as, the
    control below — and a brief of a harness kind, which the harness's list
    would accept, is not accepted in its place."""
    target, config = kinds_target(tmp_path, LISTINGS[0])
    write_case(target / KINDS_REL, case)
    harness = harness_mirror(tmp_path)

    def shape_of(root: Path) -> str:
        return str(schema_validator.schemas_dir(root)
                   / f"{brief_filing.BRIEF_SCHEMA}.schema.json")

    outcome = brief_filing.file_brief(
        a_brief(**{FIELD: LEFT_OUT[NAME]}, workflow=MIRROR_WORKFLOW),
        config, target, harness)
    assert outcome.outcome == brief_filing.SHAPE_UNREADABLE, outcome
    assert not outcome.filed
    assert str(target / KINDS_REL) in outcome.detail
    assert shape_of(harness) not in outcome.detail

    broken_harness, _ = harness_with_malformed(tmp_path, case)
    harness_own = brief_filing.file_brief(
        a_brief(**{FIELD: LEFT_OUT[NAME]}, workflow=MIRROR_WORKFLOW),
        {}, target, broken_harness)
    assert harness_own.outcome == brief_filing.SHAPE_UNREADABLE, harness_own
    assert shape_of(broken_harness) in harness_own.detail

    answer_here = fetched(with_a_brief(tmp_path / "answers", a_brief(
        **{FIELD: LEFT_OUT[NAME]}, workflow=MIRROR_WORKFLOW)),
        target, harness, **{KEY: KINDS_REL})
    assert refused(answer_here), answer_here
    assert str(target / KINDS_REL) in answer_here.reason


# ==========================================================================
# A list that stops loading once a run is under way stops the run
# ==========================================================================


def test_a_list_missing_from_the_runs_own_tree_stops_it_at_the_first_render(
        target_root, kinds_harness):
    """The list sits in the developer's tree but was never committed, so
    pre-flight finds it and the tree the run cuts does not hold it: the run
    stops at its first stage's render, recorded as an escalation naming the
    file in that tree, before any agent is told anything. Its control is the
    completed run above, whose list was committed."""
    name_the_list(target_root)
    subprocess.run(["git", "-C", str(target_root), "rm", "-q", "--cached",
                    KINDS_REL], check=True)
    exclude = target_root / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with open(exclude, "a", encoding="utf-8") as handle:
        handle.write(f"/{KINDS_REL}\n")
    commit_setup(target_root, "stop tracking the list")
    assert (target_root / KINDS_REL).is_file()

    code, runner, run_dir = run_classifying(target_root, kinds_harness,
                                            ADDED[NAME])

    # Neither a completion nor the pre-flight refusal: the run got under way.
    assert code not in (0, 1), code
    assert runner.calls == []
    assert story_coordinator.load_state(run_dir).status == "escalated"
    said = events_of(run_dir)
    assert str(conftest.run_root_for(target_root) / KINDS_REL) in said, said


def test_a_list_a_stage_breaks_stops_the_run_at_its_artifact_check(
        target_root, kinds_harness):
    """The classifying stage overwrites the list in the tree it works in, as
    a story's own work could: the check of its artifacts finds the list
    unloadable and stops the run, recorded as an escalation naming the file,
    and no later stage runs."""
    name_the_list(target_root)

    code, runner, run_dir = run_classifying(target_root, kinds_harness,
                                            ADDED[NAME], breaks_the_list=True)

    assert code not in (0, 1), code
    assert runner.calls == [CLASSIFYING_STAGE]
    state = story_coordinator.load_state(run_dir)
    assert state.status == "escalated"
    # A stop at the next stage's render would leave that stage current; the
    # runner is called only after a render, so the calls cannot tell them apart.
    assert state.current_stage == CLASSIFYING_STAGE, state.current_stage
    said = events_of(run_dir)
    assert str(conftest.run_root_for(target_root) / KINDS_REL) in said, said


# ==========================================================================
# l5-init installs the list, and is a thin entry point
# ==========================================================================

L5_INIT = conftest.L5_INIT
initialise = conftest.initialise


def installed_list(target: Path) -> Path:
    """Where the configuration l5-init wrote says the target's list is."""
    return harness_config.brief_categories_file(
        target, harness_config.load_config(target))


def test_l5_init_installs_a_copy_of_the_shipped_list_where_its_config_names(
        tmp_path):
    """Byte for byte the shipped file, inside the new repository at the path
    the configuration it wrote names, and loading as a list of its own."""
    target = tmp_path / "fresh"
    result = initialise(target, "--test-command", "echo tests-ok")
    assert result.returncode == 0, result.stderr

    copy = installed_list(target)
    assert copy != SHIPPED_FILE
    assert target in copy.parents
    assert copy.read_bytes() == SHIPPED_FILE.read_bytes()
    assert harness_config.brief_categories_problems(
        target, harness_config.load_config(target)) == []


#: The starter configuration's own statement of where the copy goes, and the
#: path a harness copy below moves it to instead.
TEMPLATE = REPO_ROOT / "templates" / "config.yaml"
MOVED_TO = ".harness/zzz-moved/our-kinds.json"


def harness_with_the_path_moved(root: Path) -> Path:
    """A harness copy whose starter configuration names a different path for
    the list, and nothing else changed: the copy of l5-init, the programs it
    imports, the schemas and the templates as they ship, with that one line
    of the template rewritten."""
    conftest.harness_for_l5_init(root)
    lines = TEMPLATE.read_text(encoding="utf-8").splitlines(keepends=True)
    naming = [index for index, line in enumerate(lines)
              if line.startswith(f"{KEY}:")]
    assert len(naming) == 1, naming
    assert MOVED_TO not in lines[naming[0]]
    lines[naming[0]] = f"{KEY}: {MOVED_TO}\n"
    (root / "templates" / TEMPLATE.name).write_text("".join(lines),
                                                    encoding="utf-8")
    return root


def test_moving_the_path_in_the_starter_config_moves_where_the_copy_lands(
        tmp_path):
    """With that one edit and no other, the copy lands at the moved path and
    not at the one the shipped template names."""
    shipped = tmp_path / "shipped-template"
    assert initialise(shipped).returncode == 0
    harness = harness_with_the_path_moved(tmp_path / "moved-harness")
    moved = tmp_path / "moved-template"
    result = initialise(moved, script=harness / "scripts" / L5_INIT.name)
    assert result.returncode == 0, result.stderr

    assert installed_list(moved) == moved / MOVED_TO
    assert (moved / MOVED_TO).read_bytes() == SHIPPED_FILE.read_bytes()
    where_it_was = installed_list(shipped).relative_to(shipped)
    assert (shipped / where_it_was).is_file()
    assert not (moved / where_it_was).exists()


class RecordingRunner:
    """The fresh-initialisation run's runner: the shared one that writes the
    shipped workflow's artifacts, keeping the prompt each stage was given."""

    def __init__(self, target: Path, run_dir: Path):
        from test_undeclared_config_keys import Runner

        self.writes = Runner(target, run_dir)
        self.prompts: dict[str, str] = {}

    def __call__(self, prompt, *, stage, **kwargs):
        self.prompts[stage] = prompt
        return self.writes(prompt, stage=stage, **kwargs)


def test_a_run_against_a_freshly_initialised_repository_reads_the_installed_copy(
        tmp_path, target_root):
    """l5-init's configuration and the copy it installed, carried into a
    target a run can execute, the copy then edited the way the repository
    may: the run reaches its stages, and the verifier is told the edited
    kinds — the added one, and not the one taken out.

    l5-init's configuration sets no file cap, so its run would inspect; this
    test is about the list rather than the inspection, so the inspection is
    switched off with the value that says so."""
    from test_undeclared_config_keys import configure

    fresh = tmp_path / "fresh-init"
    assert initialise(fresh, "--test-command", "echo tests-ok").returncode == 0
    shutil.copyfile(fresh / ".harness" / "config.yaml",
                    target_root / ".harness" / "config.yaml")
    copy = target_root / installed_list(fresh).relative_to(fresh)
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(kinds_text(), encoding="utf-8")
    # The suite's fake verification runner, which prints what it was handed
    # and succeeds, as /bin/echo did where only macOS and Linux have one.
    runner_path = conftest.echoing_runner(tmp_path / "runner")
    configure(target_root,
              verification_runner=conftest.yaml_command(runner_path),
              **{story_inspection.MAX_FILES_KEY:
                 str(story_inspection.SWITCHED_OFF)})

    run_dir = conftest.run_dir_for(target_root)
    runner = RecordingRunner(target_root, run_dir)
    code = story_coordinator.run_story(STORY_ID, REPO_ROOT, target_root, runner)

    assert code == 0, (list(runner.prompts), events_of(run_dir))
    told = runner.prompts[conftest.VERIFYING_STAGE]
    assert ADDED[DEFINITION] in told
    assert LEFT_OUT[DEFINITION] not in told


#: The calls by which a script would install something itself rather than
#: hand control over: writing, creating, copying, listing a template
#: directory, or setting a mode.
INSTALLING_CALLS = ("write_text", "write_bytes", "mkdir", "chmod", "glob",
                    "copy", "copy2", "copyfile", "copytree")


def installing_calls_in(source: str) -> list[str]:
    return sorted({node.func.attr for node in ast.walk(ast.parse(source))
                   if isinstance(node, ast.Call)
                   and isinstance(node.func, ast.Attribute)
                   and node.func.attr in INSTALLING_CALLS})


def calls_into(source: str, module: str) -> set[str]:
    return {node.func.attr for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == module}


#: The script this story replaced, read at the story's own baseline through
#: the shared reader. Compared, never run.
def l5_init_before_this_story() -> str:
    return conftest.repository_file_at(
        "scripts/l5-init", validation_file=THIS_MODULE, bound=conftest.BASELINE)


def test_l5_init_parses_its_arguments_and_hands_control_to_orchestration():
    """The script installs nothing itself and calls into the module under
    orchestration/ that does. The control is the script as it stood before
    this story, in which the same scan finds the install."""
    module_name = Path(target_init.__file__).stem
    assert Path(target_init.__file__).parent == REPO_ROOT / "orchestration"
    script = L5_INIT.read_text(encoding="utf-8")
    assert installing_calls_in(script) == []
    assert target_init.initialize.__name__ in calls_into(script, module_name)

    before = l5_init_before_this_story()
    assert installing_calls_in(before)
    assert calls_into(before, module_name) == set()


def stated_installs(source: str) -> tuple[tuple[str, ...], list, str]:
    """What the pre-story script states it installs, read off its source: the
    directories its loop creates, each template directory it globs with the
    pattern and whether what it copies is made executable, and the test
    command it writes when it is given none."""
    tree = ast.parse(source)
    directories: tuple[str, ...] = ()
    copied = []
    default = None
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Tuple) and \
                all(isinstance(item, ast.Constant) for item in node.iter.elts):
            directories = tuple(item.value for item in node.iter.elts)
        if isinstance(node, ast.For):
            globs = [inner for inner in ast.walk(node.iter)
                     if isinstance(inner, ast.Call)
                     and isinstance(inner.func, ast.Attribute)
                     and inner.func.attr == "glob"]
            if globs:
                where = [inner.value for inner in ast.walk(globs[0].func.value)
                         if isinstance(inner, ast.Constant)]
                executable = any(
                    isinstance(inner, ast.Attribute) and inner.attr == "chmod"
                    for inner in ast.walk(node))
                copied.append((where[-1], globs[0].args[0].value, executable))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and any(isinstance(t, ast.Name) and t.id == "test_command"
                        for t in node.targets):
            default = node.value.value
    return directories, copied, default


#: The directory the pre-story script installed the tracker script into, and
#: the template directory it copied it from. The GitHub adapter runs inside
#: the harness now, so `l5-init` installs nothing there: this is the one thing
#: the pre-story script installed that it no longer does, by intent.
RETIRED_INSTALL = "scripts"


def test_l5_init_installs_everything_it_installed_before(tmp_path):
    """Every directory the pre-story script created, every template it copied
    byte for byte with executables still executable, the configuration setting
    what the template sets, with the same default test command — and beside
    them exactly one file more,
    the list — except the tracker script and the directory made for it, which
    the adapter running inside the harness retired.

    The parse of the pre-story script is shown to have seen the retired
    install: that directory among those it created, and a copy made executable
    out of the template directory of the same name. So what is left out below
    is what the parse found, and its absence from the target is asserted
    beside the rest.
    """
    all_directories, all_copied, default = stated_installs(
        l5_init_before_this_story())
    assert RETIRED_INSTALL in all_directories, all_directories
    assert (RETIRED_INSTALL, True) in [
        (directory, executable) for directory, _, executable in all_copied], \
        all_copied
    directories = tuple(one for one in all_directories if one != RETIRED_INSTALL)
    copied = [one for one in all_copied if one[0] != RETIRED_INSTALL]
    # What the parse has to have found for the comparison to be one: the
    # directories that remain, a default, and the templates copied as they are.
    assert directories and default, (directories, default)
    assert copied and not any(executable for *_, executable in copied), copied

    target = tmp_path / "fresh"
    assert initialise(target).returncode == 0
    harness_dir = target / ".harness"
    assert not (harness_dir / RETIRED_INSTALL).exists()
    for directory in directories:
        assert (harness_dir / directory).is_dir(), directory

    expected = {harness_dir / "config.yaml"}
    # The settings written are the template's, the test command the same
    # default. The settings rather than the text, because l5-init fills in the
    # figures the template's comments carry as it writes the file.
    written = harness_config.config_from_text(
        (harness_dir / "config.yaml").read_text(encoding="utf-8"))
    assert written, "the written configuration sets nothing to compare"
    assert written == harness_config.config_from_text(
        TEMPLATE.read_text(encoding="utf-8").replace(
            target_init.TEST_COMMAND_SLOT, default))
    for directory, pattern, executable in copied:
        for template in sorted((REPO_ROOT / "templates" / directory).glob(
                pattern)):
            installed = harness_dir / directory / template.name
            expected.add(installed)
            assert installed.read_bytes() == template.read_bytes(), installed
            # Windows keeps no execute bit, so every file there answers that
            # it may be run; the bit is held where the system keeps one.
            if not conftest.ON_WINDOWS:
                assert os.access(installed, os.X_OK) == executable, installed
    expected.add(installed_list(target))

    written = {path for path in harness_dir.rglob("*") if path.is_file()}
    assert written == expected, sorted(map(str, written ^ expected))


def test_l5_init_keeps_its_arguments_its_refusal_and_its_exit_codes(tmp_path):
    """A named test command is written; an argument it does not take is
    refused with nothing created; run again where it has run, it brings the
    repository up to date and exits zero, and refuses a test command there,
    exiting one with nothing changed and the configuration's test command
    still the one first written; an unwritable repository exits non-zero.

    What a second run installs and leaves byte for byte as it was is
    `tests/test_l5_init_says_what_is_left_and_installs_what_is_missing.py`'s
    subject; this one holds the arguments and the exit codes."""
    named = tmp_path / "named"
    assert initialise(named, "--test-command", "zzz-run-our-tests").returncode \
        == 0
    assert harness_config.load_config(named)["test_command"] == \
        "zzz-run-our-tests"

    unknown = tmp_path / "unknown-argument"
    assert initialise(unknown, "--not-an-argument").returncode == 1
    assert not (unknown / ".harness").exists()

    again = initialise(named)
    assert again.returncode == 0, again.stderr

    before = {path: path.read_bytes()
              for path in (named / ".harness").rglob("*") if path.is_file()}
    refused = initialise(named, "--test-command", "zzz-another-command")
    assert refused.returncode == 1
    assert str(target_init.CONFIG_PATH.name) in refused.stderr, refused.stderr
    assert {path: path.read_bytes()
            for path in (named / ".harness").rglob("*")
            if path.is_file()} == before
    assert harness_config.load_config(named)["test_command"] == \
        "zzz-run-our-tests"

    unwritable = tmp_path / "unwritable"
    unwritable.mkdir()
    (unwritable / ".harness").write_text("a file where a directory goes",
                                         encoding="utf-8")
    assert initialise(unwritable).returncode != 0


# ==========================================================================
# This repository
# ==========================================================================


def test_this_repositorys_configured_list_loads_and_is_the_one_read(tmp_path):
    """Whichever list this repository's own configuration names, the resolver
    answers it — the harness's own file while the key is unset — it loads, and
    no entry point would refuse it, so this repository's runs read the list
    its configuration chooses. Whether it names one is a decision about this
    deployment and is held by nothing here. The control is the same
    configuration with the key set, which the same loader reads and the
    resolver follows."""
    config = harness_config.load_config(REPO_ROOT)
    answered = harness_config.brief_categories_file(REPO_ROOT, config)
    if KEY in config:
        assert answered == REPO_ROOT / config[KEY]
    else:
        assert answered == SHIPPED_FILE
    assert schema_validator.load_vocabulary_file(answered)
    assert harness_config.brief_categories_problems(
        REPO_ROOT, config, REPO_ROOT) == []

    naming = tmp_path / "naming"
    (naming / ".harness").mkdir(parents=True)
    (naming / ".harness" / "config.yaml").write_text(
        (REPO_ROOT / ".harness" / "config.yaml").read_text(encoding="utf-8")
        + f"{KEY}: {KINDS_REL}\n", encoding="utf-8")
    named = harness_config.load_config(naming)
    assert named[KEY] == KINDS_REL
    assert harness_config.brief_categories_file(naming, named) == \
        naming / KINDS_REL
