"""A stage confined to several paths is told, refused and stopped in one
sentence naming all of them.

A workflow can confine a stage to a set of files or directories: outside that
set, the stage's edits are watched and undone. Being confined to two documents
means being governed only outside *both*, so no one of the two is the rule.
Before #581 the harness enforced that correctly but put it into words one path
at a time: a stage confined to two documents was shown two lines, each naming
one document as if it were the only one, and a plan assigning that stage a
third file was refused twice, each refusal naming a different document. Now a
confinement is one restriction carrying every path its declaration names, in
the order it names them, and every place the rule is shown names it whole —
the restriction lists rendered into the prompts, a refusal at plan time, a run
stopped for a file the stage created, a refused scope extension, and the
revert check's events and record. What each restriction governs does not
change, and a restriction that only forbids creating files under a path keeps
one sentence per path, because each of those paths is a rule of its own.

Driven from fixtures, not from what this repository ships. The restrictions,
their wording and the rendered lists are asked of a workflow built here, whose
stages are confined to paths invented here; the runs reuse the confined-stage
run of `tests/test_confined_stage_edits.py` and the repair-pass run of
`tests/test_a_repair_reaches_outside_the_storys_scope_within_bounds.py`, each
with its confined stage given a second invented path and nothing else
changed; the plan refusal reuses the story builders of
`tests/test_plan_assignment_refusal.py`. What the shipped templates are asked
is the one thing that is about them: that each template carrying the
restriction list carries it whole.

No expectation below types the words a restriction is composed of. The words a
sense uses are taken from a restriction that names one path — or, for the
sense one test plants for its own duration, are that test's own — and the
words the paths are joined with are never read at all: a wording is held to
naming each of its paths once, in order, after the words a one-path wording
opens with.

Every absence asserted here carries a demonstration that it can fail:

  * "no rendered line names one of the confinement's paths alone" sits beside
    the lines the same stage would have been shown one path at a time, built
    from one-path restrictions, which the same reading reports;
  * "a stage confined to no path carries no restriction and no line" sits
    beside the stage confined to several paths in the same workflow, which
    carries one of each, and beside the same configuration reference resolved
    to two paths, which gives one restriction naming both;
  * "a create restriction's line names no path but its own" sits beside the
    confinement's line, which the same reading finds naming every path;
  * "a sense declared later governs neither of its paths nor anything
    beneath them" sits beside the file only sharing each path's text and the
    file outside both, which the same restriction governs;
  * "a file inside one of the confinement's paths is not refused at plan
    time" sits beside the file outside all of them, refused once;
  * "a refused edit's record carries no routed key" sits beside the routed
    run, whose record carries the confinement's wording there.

Nothing here invokes a model: every run goes through the fake runners the
reused modules provide.
"""
from __future__ import annotations

import copy
import json
import re
import subprocess
from pathlib import Path

import pytest

import conftest
import context_assembler
import harness_config
import plan_validation
import story_coordinator
import test_a_necessary_edit_outside_the_confinement_is_routed as routed
import test_a_repair_reaches_outside_the_storys_scope_within_bounds as extended
import test_confined_stage_edits as confined
import test_repair_pass as repair
from test_a_repair_reaches_outside_the_storys_scope_within_bounds import (  # noqa: F401 - fixture used by name
    declared_target,
)
from test_confined_stage_edits import target  # noqa: F401 - fixture used by name
from test_documenter_is_governed import (
    CONFINED_STAGES as SHIPPED_CONFINED_STAGES,
    DOCS_KEY,
    DOCS_TOKEN,
    RESTRICTIONS_PLACEHOLDER,
)
from test_plan_assignment_refusal import PLANNER_PROMPT, entry, flowed, plan

REPO_ROOT = conftest.HARNESS_ROOT
CONFINEMENT = story_coordinator.CONFINEMENT
CREATE_RESTRICTION = story_coordinator.CREATE_RESTRICTION

# --------------------------------------------------------------------------
# The workflow these restrictions are asked of
# --------------------------------------------------------------------------

#: The paths one stage is confined to, invented here and stated once:
#: directories and a single file, enough of them that a confinement is shown
#: joining more than two paths, and none of them part of another or of
#: anything else the assertions search, so each can be counted in a sentence.
CONFINED_PATHS = ("ledgers/", "almanac.md", "charts/coastal/")

#: The paths another stage may not create under. Distinct from the
#: confinement's, so a line naming one of these is never a line about the
#: confinement.
CREATE_PATHS = ("drafts/", "proofs/")

#: A path outside every path above, and so governed by the confinement and by
#: no create restriction.
ELSEWHERE = "elsewhere/entry.txt"

#: The stages: one confined to several paths, one forbidden to create under
#: several, one whose confinement names no path, and one declaring nothing.
#: Their names are the builder's, and are read off the definition below.
FIXTURE = conftest.build_workflow(
    conftest.workflow_stage(may_only_change=CONFINED_PATHS),
    conftest.workflow_stage(may_not_create=CREATE_PATHS),
    conftest.workflow_stage(may_only_change=()),
    conftest.workflow_stage(),
    name="confined-to-several-paths",
)
CONFINED_STAGE, CREATING_STAGE, UNCONFINED_STAGE, FREE_STAGE = FIXTURE["stages"]
CONFINED, CREATING, UNCONFINED, FREE = (stage["name"]
                                        for stage in FIXTURE["stages"])


def declared(stage: dict, sense: str, paths) -> dict:
    """`stage` with one declaration of `sense` naming `paths`, and no other."""
    return {"name": stage["name"], sense: list(paths)}


def inside(path: str) -> str:
    """A path a confinement to `path` leaves alone: the file itself, or a file
    beneath the directory."""
    return f"{path}entry.txt" if path.endswith("/") else path


def beside(path: str) -> str:
    """A path that only shares `path`'s text: a sibling directory, or the file
    with a longer name. A confinement to `path` governs it."""
    return (f"{path.rstrip('/')}-beside/entry.txt" if path.endswith("/")
            else f"{path}.bak")


def opening_of(stage: dict, sense: str, path: str) -> str:
    """The words a wording under `sense` opens with, before the paths: what a
    restriction naming `path` alone says, less `path`."""
    (single,) = story_coordinator.restrictions_on(declared(stage, sense, [path]))
    assert single.wording.endswith(path), single.wording
    return single.wording[:-len(path)]


def assert_names_each_once_in_order(wording: str, opening: str, paths) -> None:
    """A wording opening with `opening` and naming every one of `paths` once,
    in order, ending on the last — read without the words they are joined
    with."""
    assert wording.startswith(opening), wording
    for path in paths:
        assert wording.count(path) == 1, (path, wording)
    positions = [wording.index(path) for path in paths]
    assert positions == sorted(positions), wording
    assert wording.endswith(paths[-1]), wording


def paths_named(text: str, paths) -> list[str]:
    """Which of `paths` a text names, in the order given."""
    return [path for path in paths if path in text]


def lines_naming_one_path_alone(items: list[str], paths) -> list[str]:
    """The items naming some of `paths` but not all of them — a line that
    would read as one path standing for the whole of a confinement."""
    return [item for item in items
            if paths_named(item, paths)
            and paths_named(item, paths) != list(paths)]


def listed(rendered: str | None) -> list[str]:
    """The items of a rendered restriction list, one per line."""
    return [line.lstrip("- ") for line in (rendered or "").splitlines()]


def items_of(items: list[str], stage: str) -> list[str]:
    return [item for item in items if item.startswith(f"{stage} ")]


# --------------------------------------------------------------------------
# One restriction, worded from every path it carries
# --------------------------------------------------------------------------


def test_a_confinement_naming_several_paths_is_one_restriction_naming_each_once():
    """However many paths the declaration names, it is one restriction, and
    its wording opens as a one-path wording does and names each path once, in
    the order the declaration names them. A path the declaration names twice
    is named once. A confinement naming one path reads exactly as it did:
    the stage, the sense's words, the path."""
    opening = opening_of(CONFINED_STAGE, CONFINEMENT, CONFINED_PATHS[0])
    for count in range(2, len(CONFINED_PATHS) + 1):
        paths = CONFINED_PATHS[:count]
        (restriction,) = story_coordinator.restrictions_on(
            declared(CONFINED_STAGE, CONFINEMENT, paths))
        assert restriction.sense == CONFINEMENT
        assert restriction.paths == paths
        assert_names_each_once_in_order(restriction.wording, opening, paths)

    repeated = (*CONFINED_PATHS, CONFINED_PATHS[0])
    (restriction,) = story_coordinator.restrictions_on(
        declared(CONFINED_STAGE, CONFINEMENT, repeated))
    assert restriction.paths == CONFINED_PATHS
    assert_names_each_once_in_order(restriction.wording, opening, CONFINED_PATHS)

    (single,) = story_coordinator.restrictions_on(
        declared(CONFINED_STAGE, CONFINEMENT, CONFINED_PATHS[:1]))
    assert single.wording == " ".join(
        (CONFINED, story_coordinator._SENSES[CONFINEMENT], CONFINED_PATHS[0]))


def test_a_create_declaration_naming_several_paths_stays_one_restriction_per_path():
    """The control the confinement above needs: the same number of paths
    declared under the create sense is one restriction for each, and each is
    worded from its own path alone — which the confinement's wording, read
    the same way, is not."""
    creating = story_coordinator.restrictions_on(CREATING_STAGE)
    assert [restriction.paths for restriction in creating] == [
        (path,) for path in CREATE_PATHS]
    for restriction, path in zip(creating, CREATE_PATHS):
        assert restriction.sense == CREATE_RESTRICTION
        assert restriction.wording.endswith(path)
        assert paths_named(restriction.wording, CREATE_PATHS) == [path]

    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)
    assert paths_named(confinement.wording, CONFINED_PATHS) == list(CONFINED_PATHS)


def test_a_confinement_naming_no_path_is_no_restriction(tmp_path):
    """A confinement naming no path would govern every path in the repository
    if it were a restriction, so it is none, and the stage is unconfined —
    whether the declaration was written empty or its configuration reference
    resolved to nothing. The controls: the stage confined to several paths
    beside it carries one, and the same reference resolved to two paths gives
    one restriction naming both."""
    assert story_coordinator.restrictions_on(UNCONFINED_STAGE) == []
    assert story_coordinator.restrictions_on(FREE_STAGE) == []
    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)
    assert confinement.paths == CONFINED_PATHS

    referencing = conftest.build_workflow(
        conftest.workflow_stage(may_only_change=[DOCS_TOKEN]),
        name="confined-by-a-configuration-reference")
    harness = conftest.materialize_workflow(referencing, tmp_path / "harness")

    unset = harness_config.load_workflow(harness, referencing["name"], {})
    assert story_coordinator.stage_restrictions(unset["stages"]) == []
    assert context_assembler.workflow_context(
        unset, {})["stage_path_restrictions"] is None

    two = CONFINED_PATHS[:2]
    resolved = harness_config.load_workflow(
        harness, referencing["name"], {DOCS_KEY: list(two)})
    (restriction,) = story_coordinator.stage_restrictions(resolved["stages"])
    assert restriction.paths == two
    assert listed(context_assembler.workflow_context(
        resolved, {})["stage_path_restrictions"]) == [restriction.wording]


# --------------------------------------------------------------------------
# What each restriction governs is unchanged
# --------------------------------------------------------------------------


def test_the_confinement_governs_every_path_outside_all_of_its_paths_and_none_inside():
    """Decided by hand for paths on both sides of each of the confinement's
    paths, as it was decided before #581: nothing inside any of them is
    governed, and everything outside all of them is, including a path that
    only shares one's text. Each create restriction beside it governs beneath
    its own path and nowhere else."""
    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)
    for path in CONFINED_PATHS:
        assert not confinement.governs(path), path
        assert not confinement.governs(inside(path)), path
        assert confinement.governs(beside(path)), path
    assert confinement.governs(ELSEWHERE)

    creating = story_coordinator.restrictions_on(CREATING_STAGE)
    for restriction, own in zip(creating, CREATE_PATHS):
        assert restriction.governs(own)
        assert restriction.governs(inside(own))
        for other in CREATE_PATHS:
            if other != own:
                assert not restriction.governs(inside(other)), (own, other)
        assert not restriction.governs(ELSEWHERE)


def pathspec_probe(root: Path, paths) -> list[str]:
    """A repository at `root` holding ELSEWHERE and, for each of `paths`, a
    file inside it and a file only sharing its text, all committed; returns
    the files it holds, sorted."""
    files = sorted({ELSEWHERE, *(inside(path) for path in paths),
                    *(beside(path) for path in paths)})
    for path in files:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(f"{path}\n", encoding="utf-8")
    conftest.init_repository(root)
    return files


def listed_by(root: Path, specs: list[str]) -> set[str]:
    """The files git lists in the repository at `root` for `specs`."""
    listing = subprocess.run(["git", "ls-files", "--", *specs], cwd=root,
                             capture_output=True, text=True, check=True)
    return set(listing.stdout.split())


def test_the_baseline_covers_what_each_restriction_governs_and_nothing_else(tmp_path):
    """The capture's pathspecs, listed in a repository holding a file on each
    side of every path above, list exactly the files the stage's restrictions
    govern: for the confined stage everything outside all of its paths, and
    for the create-restricted stage what lies beneath each of its own."""
    root = tmp_path / "pathspec-probe"
    files = pathspec_probe(root, (*CONFINED_PATHS, *CREATE_PATHS))

    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)
    for stage in (CONFINED_STAGE, CREATING_STAGE):
        restrictions = story_coordinator.restrictions_on(stage)
        specs = story_coordinator.baseline_pathspecs(restrictions)
        governed = {path for path in files
                    if any(one.governs(path) for one in restrictions)}
        assert governed, stage["name"]
        assert listed_by(root, specs) == governed, stage["name"]
    assert ELSEWHERE in {path for path in files if confinement.governs(path)}


# --------------------------------------------------------------------------
# A sense declared later is grouped as it is governed
# --------------------------------------------------------------------------

#: A sense planted for one test's duration, with words of its own. Neither is
#: a sense this harness declares: the test asks how a sense added beside the
#: confinement is grouped, not how a shipped one reads.
PLANTED_SENSE = "may_only_annotate"
PLANTED_WORDS = "may only annotate files under"

#: The two paths the planted sense is declared with, in an order that is not
#: sorted, so a restriction keeping declared order is told apart from one
#: sorting its paths: a directory and a single file.
PLANTED_PATHS = CONFINED_PATHS[:2]


def test_a_sense_declared_later_is_grouped_as_it_is_governed(tmp_path, monkeypatch):
    """A sense that is not the create restriction is governed outside all of
    its paths at once, by `governs` and by the baseline capture alike, so its
    declaration must be one restriction carrying them all — or a later sense
    would be split into one restriction per path, each governing everything
    outside its own, so between them they would govern every path there is.

    The test adds a sense of its own to the senses and to the table of
    whether each confines the work, for its own duration only — `monkeypatch`
    puts both back as it found them — and declares it on a stage with two
    paths. One restriction comes back, carrying both in declared order. Its
    wording opens as a one-path wording of that sense does, which is the
    planted words, and names each path once. It governs neither path nor
    anything beneath either; the control for that absence is the file only
    sharing each path's text and the file outside both, which it does govern.
    And the capture's pathspecs, listed in a probe repository, list exactly
    the files it governs."""
    monkeypatch.setitem(story_coordinator._SENSES, PLANTED_SENSE, PLANTED_WORDS)
    monkeypatch.setitem(story_coordinator._CONFINES_THE_WORK, PLANTED_SENSE, True)

    (restriction,) = story_coordinator.restrictions_on(
        declared(FREE_STAGE, PLANTED_SENSE, PLANTED_PATHS))
    assert restriction.sense == PLANTED_SENSE
    assert restriction.paths == PLANTED_PATHS
    assert list(PLANTED_PATHS) != sorted(PLANTED_PATHS)

    opening = opening_of(FREE_STAGE, PLANTED_SENSE, PLANTED_PATHS[0])
    assert PLANTED_WORDS in opening
    assert_names_each_once_in_order(restriction.wording, opening, PLANTED_PATHS)

    for path in PLANTED_PATHS:
        assert not restriction.governs(path), path
        assert not restriction.governs(inside(path)), path
        assert restriction.governs(beside(path)), path
    assert restriction.governs(ELSEWHERE)

    root = tmp_path / "planted-pathspec-probe"
    files = pathspec_probe(root, PLANTED_PATHS)
    governed = {path for path in files if restriction.governs(path)}
    assert governed and governed != set(files), governed
    assert listed_by(root, story_coordinator.baseline_pathspecs(
        [restriction])) == governed


# --------------------------------------------------------------------------
# The rendered lists: one line per restriction
# --------------------------------------------------------------------------


def shipped_templates_carrying_the_list() -> list[str]:
    """Every shipped prompt template the restriction list is rendered into."""
    return sorted(path.name for path in (REPO_ROOT / "prompts").glob("*.md")
                  if RESTRICTIONS_PLACEHOLDER in path.read_text(encoding="utf-8"))


def test_the_rendered_list_gives_a_confined_stage_one_line_naming_every_path():
    """One line per restriction: the stage confined to several paths has one
    line, its restriction's wording, and no line names one of its paths
    alone; the create-restricted stage has a line per path, each naming its
    own; the stage confined to no path and the stage declaring nothing have
    none. The same list is what every shipped template carrying it is
    rendered with — among them the documenter's, the tester's and the
    planner's.

    The control for "no line names one of the confinement's paths alone" is
    the lines the same stage would be shown if each path were a restriction
    of its own, worded by one-path restrictions: the same reading reports
    every one of them."""
    rendered = context_assembler.workflow_context(FIXTURE, {})[
        "stage_path_restrictions"]
    items = listed(rendered)
    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)

    assert items_of(items, CONFINED) == [confinement.wording]
    assert [item for item in items if paths_named(item, CONFINED_PATHS)] \
        == [confinement.wording]
    assert lines_naming_one_path_alone(items, CONFINED_PATHS) == []
    one_at_a_time = [
        story_coordinator.restrictions_on(
            declared(CONFINED_STAGE, CONFINEMENT, [path]))[0].wording
        for path in CONFINED_PATHS]
    assert lines_naming_one_path_alone(one_at_a_time, CONFINED_PATHS) \
        == one_at_a_time
    assert [paths_named(item, CREATE_PATHS)
            for item in items_of(items, CREATING)] == [[path]
                                                      for path in CREATE_PATHS]
    assert items_of(items, UNCONFINED) == []
    assert items_of(items, FREE) == []

    templates = shipped_templates_carrying_the_list()
    assert {stage["prompt"] for stage in SHIPPED_CONFINED_STAGES} \
        | {PLANNER_PROMPT.name} <= set(templates), templates
    for name in templates:
        prompt = context_assembler.render(
            context_assembler.load_template(REPO_ROOT, name),
            context_assembler.workflow_context(FIXTURE, {}))
        assert rendered in prompt, name
        assert [line for line in prompt.splitlines()
                if paths_named(line, CONFINED_PATHS)] == [
            line for line in rendered.splitlines()
            if confinement.wording in line], name


def test_the_planner_prompts_opening_check_counts_a_confinement_among_other_paths():
    """The opening check asks whether a restriction confines a stage to the
    tests directory, and since #581 a confinement naming the tests directory
    beside other paths is one line naming all of them; the prompt says that
    line answers the question as a line naming the directory alone would."""
    prompt = flowed(PLANNER_PROMPT.read_text(encoding="utf-8"))
    assert re.search(r"(?i)confines a stage to the tests directory whether it "
                     r"names that directory alone or among other paths", prompt)


# --------------------------------------------------------------------------
# A plan refused once, in words naming every path
# --------------------------------------------------------------------------


def test_a_plan_assigning_the_stage_a_file_outside_all_its_paths_is_refused_once(
        tmp_path):
    """One problem for the entry, carrying the confinement's wording once,
    whether or not the target holds the file. A file inside any one of the
    confinement's paths, assigned to the same stage, is not refused, which is
    what makes the one problem the confinement's boundary rather than a rule
    against assigning the stage anything."""
    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)
    holding, lacking = tmp_path / "holds", tmp_path / "lacks"
    (holding / ELSEWHERE).parent.mkdir(parents=True)
    (holding / ELSEWHERE).write_text("already here\n", encoding="utf-8")
    lacking.mkdir()

    for root in (holding, lacking):
        (problem,) = plan_validation.assignment_problems(
            plan(entry(ELSEWHERE, CONFINED)), FIXTURE["stages"], root)
        assert ELSEWHERE in problem
        assert problem.count(confinement.wording) == 1, problem
        for path in CONFINED_PATHS:
            assert plan_validation.assignment_problems(
                plan(entry(inside(path), CONFINED)), FIXTURE["stages"],
                root) == [], path


# --------------------------------------------------------------------------
# A run of the confined stage, confined to a second path as well
# --------------------------------------------------------------------------

#: The second path the confined-run fixture's stage is confined to, beside the
#: directory it is confined to already. Invented here; the target holds
#: nothing under it, so it changes nothing the runs do but the words the
#: confinement is stated in.
SECOND_PATH = "ledgers/"


def confined_to_a_second_path(workflow: dict) -> dict:
    """`workflow` with its confined stage's declaration naming SECOND_PATH
    after what it named, and nothing else changed."""
    variant = copy.deepcopy(workflow)
    variant["name"] = f"{workflow['name']}-and-a-second-path"
    stage = next(stage for stage in variant["stages"] if CONFINEMENT in stage)
    stage[CONFINEMENT] = [*stage[CONFINEMENT], SECOND_PATH]
    return variant


SEVERAL_WORKFLOW = confined_to_a_second_path(confined.WORKFLOW)


def several_confinement():
    """The run's confinement: one restriction, naming both of its paths."""
    stage = next(stage for stage in SEVERAL_WORKFLOW["stages"]
                 if CONFINEMENT in stage)
    (restriction,) = story_coordinator.restrictions_on(stage)
    assert restriction.paths == (confined.CONFINED_TO, SECOND_PATH)
    return restriction


@pytest.fixture
def several_harness(tmp_path: Path) -> Path:
    return conftest.materialize_workflow(SEVERAL_WORKFLOW,
                                         tmp_path / "several-harness")


@pytest.fixture
def several_target(target: Path) -> Path:
    routed.select_workflow(target, SEVERAL_WORKFLOW)
    return target


def stage_events(target_root: Path, kind: str) -> list[dict]:
    return [event for event
            in routed.events_of_kind(confined.run_dir_of(target_root), kind)
            if event.get("stage") == confined.CONFINED]


def test_a_run_stopped_for_a_creation_outside_names_every_path_in_its_words(
        several_target, several_harness):
    """The stage created a file outside both of its paths, so the run stops,
    and what a developer reads — events.log and the escalation summary —
    states the confinement in its own wording, naming both paths."""
    code, runner = confined.run(several_target, several_harness,
                                confined.creation_outside)

    assert code == 2
    assert runner.calls == [confined.WRITING, confined.CONFINED]
    confinement = several_confinement()
    for text in confined.evidence(several_target):
        assert f"{confined.SOURCE_DIR}helper.py" in text
        assert confinement.wording in text
        for path in confinement.paths:
            assert path in text


def test_a_routed_edit_outside_carries_the_wording_once_in_its_record_and_event(
        several_target, several_harness):
    """The suite needs the edit, so it is permitted, undone and routed, and
    the record's routed key and the routed event each carry the confinement's
    wording once."""
    code, _ = confined.run(several_target, several_harness,
                           confined.forced_edit_outside)

    assert code == 0
    confinement = several_confinement()
    record = confined.record_of(several_target)
    assert record["permitted"] is True
    assert record["routed"] == confinement.wording
    (event,) = stage_events(several_target, routed.ROUTED_EVENT)
    assert event["message"].count(confinement.wording) == 1
    assert event["message"] in routed.events_log(
        confined.run_dir_of(several_target))


def test_a_refused_edit_outside_carries_the_wording_once_in_its_event(
        several_target, several_harness):
    """Nothing needs the edit, so it is refused and undone: the record says
    so and carries no routed key — the routed run above is the control — and
    the refusal's event carries the confinement's wording once."""
    code, _ = confined.run(several_target, several_harness,
                           confined.unforced_edit_outside)

    assert code == 0
    confinement = several_confinement()
    record = confined.record_of(several_target)
    assert record["permitted"] is False
    assert "routed" not in record
    (event,) = stage_events(several_target, routed.REVERTED_EVENT)
    assert event["message"].count(confinement.wording) == 1


def test_the_governed_edits_and_the_permitted_event_carry_the_wording_once(
        tmp_path, monkeypatch):
    """What every revert-check event and the record's routed key are joined
    from is the set of governed edits, and it carries the confinement's
    wording once, among the wordings and among the routed ones. The permitted
    event, which no confined stage's run reaches because a confinement routes
    every edit it finds necessary, is written from the same set and quotes it
    once. Written into a run directory of this test's own, with no cross-run
    history to project into."""
    monkeypatch.setattr(story_coordinator, "_history_dir", None)
    record_name = conftest.CHANGED_FILES
    (tmp_path / record_name).write_text(json.dumps(
        {"modified": [ELSEWHERE, inside(CONFINED_PATHS[0])], "created": [],
         "deleted": []}), encoding="utf-8")
    (confinement,) = story_coordinator.restrictions_on(CONFINED_STAGE)

    edits = story_coordinator.governed_edits(
        tmp_path, record_name, story_coordinator.restrictions_on(CONFINED_STAGE),
        [])
    assert edits.paths == (ELSEWHERE,)
    assert edits.wordings == (confinement.wording,)
    assert edits.routed == (confinement.wording,)

    story_coordinator._revert_check_permitted(tmp_path, CONFINED,
                                              confined.ARTIFACT, edits)
    (event,) = routed.events_of_kind(tmp_path, routed.PERMITTED_EVENT)
    assert event["message"].count(confinement.wording) == 1


# --------------------------------------------------------------------------
# A scope extension refused for reaching outside the confinement
# --------------------------------------------------------------------------

#: The second path the repair-pass fixture's writing stage is confined to,
#: beside the directory it is confined to already. Invented here; the files
#: the extensions below name lie inside the first or outside both.
EXTENSION_SECOND_PATH = "lib/"


def writing_confined_to_a_second_path(workflow: dict) -> dict:
    variant = copy.deepcopy(workflow)
    variant["name"] = f"{workflow['name']}-and-a-second-path"
    stage = next(stage for stage in variant["stages"]
                 if stage["name"] == repair.WRITING)
    stage[CONFINEMENT] = [*stage[CONFINEMENT], EXTENSION_SECOND_PATH]
    return variant


EXTENSION_WORKFLOW = writing_confined_to_a_second_path(repair.WORKFLOW)


def writing_confinement():
    stage = next(stage for stage in EXTENSION_WORKFLOW["stages"]
                 if stage["name"] == repair.WRITING)
    (restriction,) = story_coordinator.restrictions_on(stage)
    assert len(restriction.paths) > 1, restriction.paths
    return restriction


def extension_check(*findings: dict):
    """The bounds asked over the variant's stages and the fixture's own table,
    story and rules, with every path read as existing, as the fixture does."""
    return story_coordinator.scope_extension_check(
        list(findings), repair.ROUTES, repair.STAGE_NAMES,
        EXTENSION_WORKFLOW["stages"], extended.DECLARED, extended.RULES,
        exists=lambda path: True)


def test_a_scope_extension_reaching_outside_the_confinement_is_refused_naming_it_whole():
    """The refusal's bound, and the reason the event is written from, carry
    the confinement's wording once. The extension reaching a file inside one
    of its paths is the control, accepted by the same check."""
    confinement = writing_confinement()
    decided = extension_check(extended.NOTES_EXTENSION,
                              extended.HELPERS_EXTENSION)

    assert decided.accepted == [extended.HELPERS_EXTENSION]
    (decision,) = decided.refused
    assert decision.finding is extended.NOTES_EXTENSION
    assert decision.bound.count(confinement.wording) == 1
    assert story_coordinator.refusal_reason(decision).count(
        confinement.wording) == 1


@pytest.fixture
def extension_harness(tmp_path: Path) -> Path:
    return conftest.materialize_workflow(
        EXTENSION_WORKFLOW, tmp_path / EXTENSION_WORKFLOW["name"],
        prompts=repair.PROMPTS, rules=extended.RULES)


@pytest.fixture
def extension_target(declared_target: Path) -> Path:
    repair.configure(declared_target, workflow=EXTENSION_WORKFLOW["name"])
    return declared_target


def test_a_run_refusing_that_extension_says_so_naming_every_path(
        extension_target, extension_harness):
    """The same refusal in a run: the verdict asks to reach outside the
    writing stage's confinement, the run refuses it and goes on, and the
    refusal event carries the confinement's wording once."""
    run = repair.drive(extension_target, extension_harness,
                       [repair.repairing(extended.NOTES_EXTENSION)])
    refused = extended.assert_refused_and_the_run_went_on(
        run, extended.NOTES_EXTENSION, repair.WRITING)
    assert refused["message"].count(writing_confinement().wording) == 1
