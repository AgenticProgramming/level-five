"""Independent validation for story-038: a test module is named for what it
checks.

Written from the story's acceptance criteria rather than from the
implementation. Three subjects, each asserted at the altitude it lives at:

  * **the names.** This file's own reading of the convention, the standing
    scan in `tests/test_baseline_honesty.py` and the plan-time pattern are
    fed the same names and must decide each alike.
  * **the plan-time refusal.** A pure function over a parsed story, driven
    directly, then end to end through the real `scripts/l5-plan` against a
    throwaway repository with a stub `claude` on PATH, reusing the fixture
    story-023, story-025 and story-032 built.
  * **the prose.** The prompt of the stage confined to the tests directory and
    the configured architecture documents are read and searched, never
    eyeballed.

The absence asserted here carries a demonstration that it can fail: "every
tests path in the architecture document exists" sits beside the same search
over that text with a stale path planted in it. That search leaves out the
sections a configured document marks planned, which describe what is still to
be built, and what it leaves out sits beside a copy of a configured document
with a path that does not exist planted in a section marked planned and in an
unmarked one, of which only the second is reported.

Nothing here invokes a model: every planning run goes through the stub
session.
"""
import re
import sys
from pathlib import Path

import pytest

import conftest

from test_plan_commit import (  # noqa: F401 - fixtures used by name
    Planning,
    artifact,
    as_the_session_left_it,
    bare_remote,
    kept_worktree,
    make_planning,
    refs_carrying_a_new_commit,
    remote_refs,
    run_plan,
    stamped,
    writes,
)
from test_plan_time_validation import L5_RUN, install, run_script
# The module holding what the section-status partial states, imported whole
# for its reading of the marks off the partial, so the marks are read in one
# place and never typed here.
import test_a_planned_section_is_kept_as_intent as planned_module

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "orchestration"))

import harness_config  # noqa: E402
import plan_validation  # noqa: E402
import story_coordinator  # noqa: E402

WORKFLOW = conftest.shipped_workflow(REPO_ROOT, "story-workflow")
STAGES = WORKFLOW["stages"]

#: This repository's configuration, which says where its stories, its tests
#: and its architecture documents live. The workflow above is resolved against
#: it, so its restrictions name the same tests directory read here.
CONFIG = conftest.repository_config()
TESTS_DIR = CONFIG["tests_dir"]

#: The committed corpus. Reached with `joinpath` rather than the `/` operator
#: because story-004 holds the suite to naming no path under the repository's
#: own run directory that way.
STORIES_DIR = REPO_ROOT.joinpath(CONFIG["stories_dir"])

#: The architecture documents this repository configures.
ARCHITECTURE_DOCS = [REPO_ROOT.joinpath(document)
                     for document in CONFIG["architecture_docs"]]


def prompt_of_the_stage_writing_tests() -> Path:
    """The template of the stage the workflow's restrictions confine to the
    tests directory, which is the stage that writes validation modules."""
    confined = [restriction.stage for restriction
                in story_coordinator.stage_restrictions(STAGES)
                if restriction.sense == story_coordinator.CONFINEMENT
                and restriction.prefix == TESTS_DIR]
    assert confined, f"no stage of {WORKFLOW['name']} is confined to {TESTS_DIR}"
    template = next(stage["prompt"] for stage in STAGES
                    if stage["name"] == confined[0])
    return REPO_ROOT / "prompts" / template


def configured_documents() -> dict[Path, str]:
    """Every configured architecture document's whole text, by its path."""
    assert ARCHITECTURE_DOCS, "this repository configures no architecture document"
    return {document: document.read_text(encoding="utf-8")
            for document in ARCHITECTURE_DOCS}


def planned_mark() -> str:
    """The mark a section is marked planned with, read off the partial by the
    module that holds what the partial states."""
    return planned_module.mark_naming("planned")


def as_searched(text: str) -> str:
    """One document's text less the sections it marks planned.

    Under `prompts/section-status-layer.md` a planned section states what the
    harness is designed to do rather than what the code does, so a tests path
    it names is a module a story is still to write, and need not exist yet.
    The marks are the partial's own, and which sections a mark covers is the
    suite's one reading of a document's sections in `conftest`.
    """
    return conftest.text_outside_sections_marked(
        text, planned_mark(), planned_module.partial_marks())


def architecture_text() -> str:
    """Every configured architecture document's text, joined, each less the
    sections it marks planned."""
    return "\n".join(as_searched(text)
                     for text in configured_documents().values())


# --------------------------------------------------------------------------
# 1. The standing scan in the suite, and the plan-time pattern, agree with the
#    story's words
# --------------------------------------------------------------------------


#: This module's own copy of the pattern, written from the story's words —
#: `test_story_` followed by digits — rather than imported from either
#: mechanism it holds to account. Importing it would make this file agree with
#: whatever the pattern happens to be rather than with what the story asked
#: for, and the two mechanisms are then compared against *this* below.
STORY_NUMBERED = re.compile(r"^test_story_\d+")


#: One corpus of names, fed to both mechanisms and to this file's own pattern.
#: Three independent statements of one convention are worth having only if they
#: decide the same names the same way.
NAME_CORPUS = (
    ("test_story_017_validation.py", True),
    ("test_story_006_single_reader.py", True),
    ("test_story_38.py", True),
    ("test_story_parser.py", False),
    ("test_story_coordinator.py", False),
    ("test_revert_check.py", False),
    ("test_stories_of_a_kind.py", False),
    ("conftest.py", False),
)


@pytest.mark.parametrize("name,is_story_numbered", NAME_CORPUS)
def test_all_three_statements_of_the_convention_decide_a_name_alike(
        name: str, is_story_numbered: bool):
    """This file's reading of the story, the standing scan, and the plan-time
    refusal, over the same names."""
    import test_baseline_honesty as scan

    assert bool(STORY_NUMBERED.match(name)) is is_story_numbered
    assert bool(scan.STORY_NUMBERED_MODULE.match(name)) is is_story_numbered
    assert bool(
        plan_validation.STORY_NUMBERED_MODULE.match(name)) is is_story_numbered


# --------------------------------------------------------------------------
# 2. The plan-time refusal
# --------------------------------------------------------------------------


#: The stage a plan may assign a file under the tests directory to. Read off
#: the loaded workflow rather than written as a literal: a stage some
#: restriction governs there would have the entry refused by the assignment
#: check instead of by the one these tests are about.
#:
#: Whether a stage is barred is the restriction's own decision rather than a
#: prefix comparison written here, because the two senses answer it opposite
#: ways over the same prefix: the stage forbidden to *create* under the tests
#: directory is governed there, and the stage *confined* to it is governed
#: everywhere else and so is exactly the stage this may be assigned to.
UNDER_TESTS = TESTS_DIR
BARRED_FROM_TESTS = {
    stage["name"] for stage in STAGES
    if any(restriction.governs(UNDER_TESTS)
           for restriction in story_coordinator.restrictions_on(stage))
}
TESTS_STAGE = next(stage["name"] for stage in STAGES
                   if stage["name"] not in BARRED_FROM_TESTS)


def plan_block(*files: str) -> str:
    lines = ["\ntechnical_plan:", "  likely_file_changes:"]
    for path in files:
        lines += [f"    - file: {path}", f"      stage: {TESTS_STAGE}",
                  "      reason: the plan expects this"]
    return "\n".join(lines) + "\n"


OFFENDING = f"{TESTS_DIR}test_story_900_validation.py"
WELL_NAMED = f"{TESTS_DIR}test_validation_module_naming.py"

OFFENDING_ARTIFACT = artifact("story-900") + plan_block(OFFENDING, WELL_NAMED)
WELL_NAMED_ARTIFACT = artifact("story-900") + plan_block(WELL_NAMED)


def test_the_check_reports_the_offending_entry_and_only_it():
    problems = plan_validation.naming_problems(
        story_coordinator.read_story(OFFENDING_ARTIFACT).parsed)
    assert len(problems) == 1, problems
    assert OFFENDING in problems[0]
    assert WELL_NAMED not in problems[0]

    assert plan_validation.naming_problems(
        story_coordinator.read_story(WELL_NAMED_ARTIFACT).parsed) == []


def test_the_message_says_what_to_name_the_module_instead():
    problem = plan_validation.naming_problems(
        story_coordinator.read_story(OFFENDING_ARTIFACT).parsed)[0]
    assert re.search(r"(?i)name a validation module for the behaviour it "
                     r"validates", problem), problem
    assert re.search(r"(?i)not for the story number", problem), problem


@pytest.mark.parametrize("story", [
    pytest.param({}, id="no-technical-plan"),
    pytest.param({"technical_plan": {}}, id="no-likely-file-changes"),
    pytest.param({"technical_plan": {"likely_file_changes": [{"stage": "x"}]}},
                 id="an-entry-with-no-file"),
    pytest.param({"technical_plan": {"likely_file_changes": ["a string"]}},
                 id="an-entry-that-is-not-a-mapping"),
])
def test_a_half_it_cannot_see_yields_no_problem_and_raises_nothing(story: dict):
    assert plan_validation.naming_problems(story) == []
    # The premise of that empty answer: the same check reports the complete
    # story, a file entry naming a story-numbered module, so it is not a check
    # that answers nothing whatever it is handed.
    complete = {"technical_plan": {"likely_file_changes": [
        {"file": OFFENDING, "stage": TESTS_STAGE}]}}
    assert plan_validation.naming_problems(complete), complete


def test_artifact_problems_reports_the_new_class(tmp_path: Path):
    path = tmp_path / "story-900.yaml"
    path.write_text(stamped(OFFENDING_ARTIFACT), encoding="utf-8")
    found = plan_validation.artifact_problems([path], STAGES, REPO_ROOT,
        REPO_ROOT, WORKFLOW['name'])
    assert list(found) == [path]
    assert any(OFFENDING in problem for problem in found[path])


def test_artifact_problems_holds_the_well_named_artifact_back(tmp_path: Path):
    path = tmp_path / "story-901.yaml"
    path.write_text(stamped(WELL_NAMED_ARTIFACT), encoding="utf-8")
    assert plan_validation.artifact_problems([path], STAGES, REPO_ROOT,
        REPO_ROOT, WORKFLOW['name']) == {}


def test_a_story_that_fails_the_gate_yields_that_and_nothing_further(
        tmp_path: Path):
    """The existing order is kept: a story `read_story` objects to stops there.

    Non-vacuous because the same artifact made parseable does reach the new
    check, which is the second half.
    """
    unparseable = tmp_path / "story-902.yaml"
    unparseable.write_text("this: is: not: a story\n\t- ?\n", encoding="utf-8")
    found = plan_validation.artifact_problems([unparseable], STAGES, REPO_ROOT,
        REPO_ROOT, WORKFLOW['name'])
    assert found[unparseable]
    assert not any(OFFENDING in problem for problem in found[unparseable])

    reached = tmp_path / "story-903.yaml"
    reached.write_text(stamped(OFFENDING_ARTIFACT), encoding="utf-8")
    assert any(OFFENDING in problem
               for problem in plan_validation.artifact_problems(
                   [reached], STAGES, REPO_ROOT,
                   REPO_ROOT, WORKFLOW["name"])[reached])


def corpus() -> dict[str, dict]:
    parsed = {}
    for path in sorted(STORIES_DIR.glob("story-*.yaml")):
        reading = story_coordinator.read_story(path.read_text(encoding="utf-8"))
        if reading.parsed is not None:
            parsed[path.stem] = reading.parsed
    return parsed


def test_the_committed_corpus_is_reported_and_stays_runnable():
    """Intended, and stated as intended: every story that named its own
    validation file after its number is reported, and none becomes unrunnable
    — the check is plan-time only, and pre-flight's story checks are
    `read_story` and `stage_exception_problems`.
    """
    stories = corpus()
    assert stories
    reported = {name for name, story in stories.items()
                if plan_validation.naming_problems(story)}
    assert "story-037" in reported
    # Not everything is reported, so "reported" is a property of the artifact
    # rather than of a check that says yes to whatever it is handed.
    assert "story-038" not in reported
    assert reported != set(stories)

    for name in reported:
        assert story_coordinator.stage_exception_problems(
            stories[name], STAGES) == [], name


# --------------------------------------------------------------------------
# 3. End to end, through the real scripts/l5-plan
# --------------------------------------------------------------------------


@pytest.fixture
def planning(tmp_path: Path) -> Planning:
    """A target repository with a stub `claude` on PATH and a bare origin."""
    made = make_planning(tmp_path)
    made.remote = bare_remote(tmp_path, made, upstream=True)
    return made


ARTIFACT_PATH = ".harness/stories/story-900.yaml"


def test_l5_plan_leaves_the_offending_artifact_uncommitted_and_prints_it(
        planning: Planning):
    """HEAD unmoved, nothing pushed, the artifact still exactly as written and
    still in the working tree for the developer to repair."""
    before, refs_before = planning.head(), remote_refs(planning.remote)

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (ARTIFACT_PATH, OFFENDING_ARTIFACT)))

    assert result.returncode != 0
    assert planning.head() == before
    # Since story-117 the id is claimed before the session runs, so what the
    # remote must not have gained is a commit; the reservation is not one.
    assert refs_carrying_a_new_commit(planning, refs_before) == {}

    # In the worktree the refusal kept and named, which is where the session
    # wrote it and where the developer repairs it.
    tree = kept_worktree(result)
    written = tree / ARTIFACT_PATH
    # story-087: the mandate is conferred between the snapshot and the
    # validation, so a refused artifact is the session's bytes plus that block.
    assert as_the_session_left_it(written) == OFFENDING_ARTIFACT
    # `-uall`, because the worktree is fresh and the whole stories directory
    # is untracked in it: without it git names the directory alone and the
    # path this asserts on never appears.
    assert ARTIFACT_PATH in planning.git(
        "-C", str(tree), "status", "--porcelain", "-uall").stdout

    printed = result.stdout + result.stderr
    assert OFFENDING in printed
    assert re.search(r"(?i)name a validation module for the behaviour", printed), \
        printed


def test_the_well_named_artifact_is_committed_by_the_same_run(
        planning: Planning):
    """The control for the refusal above: same fixture, same stub, committed
    and pushed."""
    before, refs_before = planning.head(), remote_refs(planning.remote)

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (ARTIFACT_PATH, WELL_NAMED_ARTIFACT)))

    assert result.returncode == 0, result.stdout + result.stderr
    assert planning.planned_head() != before
    assert refs_carrying_a_new_commit(planning, refs_before) != {}
    assert planning.status() == ""


def test_pre_flight_does_not_start_refusing_the_naming_class(planning: Planning):
    """The check is plan-time only, driven through the real `scripts/l5-run`.

    Asserted by pre-flight getting past the story checks: it reaches the
    clean-tree refusal, which names the dirty path rather than the artifact.
    """
    # Stamped: a committed artifact is one l5-plan has already conferred a
    # mandate on, and pre-flight refuses one without a mandate above the
    # clean-tree refusal this test is about reaching.
    install(planning, "story-900", stamped(OFFENDING_ARTIFACT))
    # Since story-117 the clean-tree check reads the tree the run *works* in,
    # and a dirty developer checkout is expressly not what refuses a run. So
    # the checkout is put on the story branch, where it is its own run root,
    # and dirtied there — which is the tree that check is about.
    planning.git("checkout", "-q", "-b",
                 story_coordinator.story_branch(
                     harness_config.load_config(planning.root), "story-900"))
    (planning.root / "dirty.txt").write_text("developer's own\n", encoding="utf-8")

    result = run_script(L5_RUN, planning, "--story", "story-900")

    assert result.returncode == 1
    assert "dirty.txt" in result.stderr
    assert "story-900.yaml" not in result.stderr


# --------------------------------------------------------------------------
# 4. The prose: the prompt and the architecture document
# --------------------------------------------------------------------------


def test_the_tester_prompt_states_the_convention_positively():
    """One sentence, in its own words, telling the tester what to do rather
    than reciting the mechanical rule two other layers enforce."""
    prompt = prompt_of_the_stage_writing_tests().read_text(encoding="utf-8")
    sentence = next((line for line in prompt.splitlines()
                     if re.search(r"(?i)name a validation module", line)), None)
    assert sentence is not None, prompt

    paragraph = prompt[prompt.index(sentence):]
    paragraph = paragraph[:paragraph.index("\n\n")]
    assert re.search(r"(?i)for the behaviour it validates", paragraph), paragraph

    # Positive: it says what to do. It does not restate the pattern the
    # plan-time check and the standing scan match on, which is what "in its own
    # words, without restating a rule the workflow enforces" rules out.
    assert "test_story_" not in paragraph, paragraph
    assert not re.search(r"(?i)\b(must not|never|do not)\b", paragraph), paragraph


#: A path under the tests directory written in the architecture document.
#: Bounded at a non-word character so
#: `.harness/runs-archive/story-013-vacuous-tests/pre-reset-...` is not read as
#: such a path — the directory there ends in the directory's name, and the file
#: beneath it is not under the tests directory at all.
DOCUMENT_PATH = re.compile(rf"(?<![\w./-]){re.escape(TESTS_DIR)}[\w./-]*\.\w+")

#: A module the corpus once carried and no longer does.
STALE = f"{TESTS_DIR}test_story_017_validation.py"


def paths_under_tests_named_in(text: str) -> list[str]:
    return sorted({match.group(0) for match in DOCUMENT_PATH.finditer(text)})


def test_every_tests_path_the_architecture_document_names_exists():
    """Established by a search over the document rather than by reading it.

    The sections a document marks planned are left out of the search, and the
    control below shows what that leaves out and what it keeps."""
    named = paths_under_tests_named_in(architecture_text())
    assert len(named) >= 15, named
    missing = [rel for rel in named if not (REPO_ROOT / rel).is_file()]
    assert missing == [], missing

    # A document marking no section planned is searched whole, so leaving the
    # planned sections out has taken nothing else with it.
    marks = planned_module.partial_marks()
    for document, text in configured_documents().items():
        governing = conftest.governing_marks(conftest.document_sections(text),
                                             marks)
        if planned_mark() not in governing:
            assert set(paths_under_tests_named_in(text)) <= set(named), document


def test_a_stale_path_in_a_planned_section_is_left_out_and_one_elsewhere_is_reported():
    """The control for what the search leaves out.

    A copy of a configured document gains a section marked planned, a
    subsection beneath it carrying no mark of its own with a fenced line
    opening with a hash, a subsection beneath it marked built, and a section
    carrying no mark, each naming a tests path that does not exist. Only the
    paths in the subsection marked built and in the unmarked section are
    reported: the planned section and what its mark covers are left out, a
    fenced line opening with a hash is not a heading that would end it, and a
    subsection carrying a mark of its own is governed by its own. Searched
    whole, the copy names every planted path, so each one left out was there
    to be found.
    """
    built = planned_module.mark_naming("built")
    planted = {
        "planned": f"{TESTS_DIR}test_a_module_a_planned_section_names.py",
        "covered": f"{TESTS_DIR}test_a_module_its_unmarked_subsection_names.py",
        "fenced": f"{TESTS_DIR}test_a_module_a_fenced_line_names.py",
        "built": f"{TESTS_DIR}test_a_module_a_built_subsection_names.py",
        "unmarked": f"{TESTS_DIR}test_a_module_an_unmarked_section_names.py",
    }
    assert not [path for path in planted.values()
                if (REPO_ROOT / path).exists()], planted
    fence = "`" * 3
    copy = next(iter(configured_documents().values())) + "\n".join((
        "",
        "# A section planted as planned",
        "",
        f"{planned_mark()} It names `{planted['planned']}`.",
        "",
        "## A subsection carrying no mark of its own",
        "",
        f"It names `{planted['covered']}`.",
        "",
        fence,
        f"# a comment naming {planted['fenced']}",
        fence,
        "",
        "## A subsection marked built",
        "",
        f"{built} It names `{planted['built']}`.",
        "",
        "# A section planted with no mark",
        "",
        f"It names `{planted['unmarked']}`.",
        "",
    ))

    named = paths_under_tests_named_in(as_searched(copy))
    missing = [rel for rel in named if not (REPO_ROOT / rel).is_file()]
    assert missing == sorted([planted["built"], planted["unmarked"]]), missing

    assert set(planted.values()) <= set(paths_under_tests_named_in(copy))


def test_the_same_search_reports_a_stale_path_planted_in_the_document():
    """The negative control the absence needs: the search is shown finding a
    path that does not exist, in the document's own text."""
    planted = architecture_text() + f"\nA sentence naming `{STALE}`.\n"
    named = paths_under_tests_named_in(planted)
    assert STALE in named
    assert [rel for rel in named if not (REPO_ROOT / rel).is_file()] == [STALE]
