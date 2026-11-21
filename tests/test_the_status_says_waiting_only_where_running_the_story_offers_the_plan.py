"""Independent validation for story-236: l5-status says a plan is waiting for
approval only where running its story would find it and offer it, whatever
kind of folder the plan sits in.

A plan nobody has approved yet sits uncommitted in a folder, and running its
story looks for it in the folders planning created, shows it and asks. The
listing used to ask that same question only of planning folders standing on no
branch; for a folder with the story's branch checked out it looked only for the
plan file, so it called a plan waiting in the developer's own checkout, where
running the story never looks, and beside a copy running the story refuses. The
cases below put plans in every kind of folder and hold the listing to the
answer the run-time lookup, `plan_approval.find_waiting_plan`, gives for the
same plan: a waiting row exactly where it offers the plan, in the folder it
offers it from, aged from when that plan file was last written, and a note
carrying its own refusal exactly where it refuses one.

The case for each kind of folder is built so the listing as it stood before
this story fails it: copies with one in a tree on the story's branch (a
waiting row and a note then), a plan in the developer's own checkout and in a
tree planning did not create (waiting then), a plan offered from another tree
(approved, in the wrong tree, then), a refused plan in a planning tree standing
on a branch (no note then), and a planning tree on a branch holding no plan
(approved then, where its branch carries none). Now that the planning pass
reads planning trees standing on a branch too, one case holds it to giving
such a tree neither a being-planned row nor a gone row under the id it holds,
where that id is not the story of the branch. The agreement case holds every
one of those beside every kind of planning tree at once, asked from the
primary checkout and from a worktree. The read-only case holds the listing to
what it already promised, over the folders the new decisions read.

Trees are built with `conftest.worktree_a_run_left`, which stands a tree on the
story's branch at the path planning derives — the tree a run-time approval
leaves, and one the lookup counts as a planning tree — and with the status
module's own `a_planning_tree` and `a_plan_in`; a tree planning did not create
is a worktree added anywhere else. No label, note wording or configured value
is written here: the labels and the note's wording are read off `run_status`,
the refusals off the lookup, and the branches off the target's configuration.

Every absence asserted below sits beside the presence the same reading reports:

  * no waiting row for a story is asserted in a listing that has a waiting row
    for another story, or for the same story once the plan is offered;
  * no note for a story is asserted in a listing that carries a note for
    another, or beside the same story's note once a copy is removed;
  * a row not naming the tree on the branch is asserted beside the same row
    naming the tree that offers the plan;
  * no row being planned for a planning tree standing on a branch is asserted
    beside a planning tree standing on no branch that is listed as being
    planned;
  * no row at all for the id a planning tree holds, once the tree stands on
    another story's branch, on disk or gone from it, is asserted beside the
    same tree listed as being planned under that id before it stood on the
    branch, and beside a planning tree standing on no branch that the same
    listing shows as gone under the id it holds;
  * nothing written, fetched or locked is asserted beside a planning lock the
    same snapshot and the same check report once it is taken.
"""
import shutil
from pathlib import Path

import pytest

import conftest

import plan_approval
import run_status
import story_coordinator
import worktrees

from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    NOW, a_plan_in, a_planning_tree, a_story_branch, base_of, branch_of,
    config_of, git, git_path, listing_from, names, names_in, notes_about,
    offenders, plan_of, repository, row, snapshot, spawned, table)
from test_the_status_says_how_long_each_story_has_been_where_it_is import (
    HOUR, MINUTE, rows_of)

#: The stories the cases below build, one per kind of folder a plan can sit in
#: and per answer the lookup can give for it.
OFFERED_FROM_ITS_PLANNING_TREE = "story-101"
STILL_BEING_PLANNED = "story-102"
RESERVED_FOR_ONE_ID = "story-103"
CARRYING_ANOTHER_ID = "story-104"
PLACED_ON_ITS_BRANCH = "story-105"
A_SECOND_PLAN_ON_THE_BRANCH = "story-106"
OFFERED_FROM_ANOTHER_TREE = "story-107"
CLAIMING_ANOTHER_ID = "story-108"
COPIED = "story-109"
HOLDING_A_COPY = "story-110"
IN_A_TREE_PLANNING_DID_NOT_CREATE = "story-111"
IN_THE_DEVELOPERS_CHECKOUT = "story-112"
STOPPED_WITH_A_TREE = "story-113"
FINISHED_WITH_NO_TREE = "story-114"

#: The stories the case for a planning tree on another story's branch builds:
#: the id the tree holds, the story whose branch it is stood on, and the id a
#: second planning tree holds while standing on no branch throughout.
HELD = "story-115"
OTHER = "story-116"
ALSO_PLANNED = "story-117"

#: Where a tree planning did not create is added: beside the repository, and
#: not where planning derives a tree for any branch.
ELSEWHERE = "elsewhere"


# --------------------------------------------------------------------------
# Building the folders
# --------------------------------------------------------------------------


def a_tree_on_its_branch(root: Path, story_id: str) -> Path:
    """The story's branch checked out at the path planning derives for it —
    what a run-time approval that stood the planning tree on the branch
    leaves, and a tree planning created."""
    return conftest.worktree_a_run_left(root, story_id)


def a_tree_planning_did_not_create(root: Path, tmp_path: Path, story_id: str,
                                   name: str = "checkout") -> Path:
    """A worktree standing on the story's branch at a path planning never
    derives — a reviewer's checkout, say — cutting the branch from the base
    where it does not exist yet."""
    path = Path(tmp_path) / ELSEWHERE / name
    branch = branch_of(root, story_id)
    start = None if story_coordinator.branch_exists(root, branch) else base_of(root)
    made = worktrees.add(root, path, branch, start)
    assert not made.problems, made.problems
    return path


def claiming(tree: Path, story_id: str) -> None:
    """The tree's planning record rewritten to name `story_id` as the id the
    tree holds, as planning's claim on a carried id leaves it."""
    assert plan_approval.write_planning_record(
        tree, config_of(tree).get("workflow", ""), None, claimed_id=story_id) == ""


def planning_created(root: Path, tree: Path) -> bool:
    """Whether the lookup counts `tree` among the trees planning created."""
    return any(the_same_tree(planning.worktree, tree)
               for planning in plan_approval.planning_trees(root, config_of(root)))


def the_same_tree(left: Path, right: Path) -> bool:
    return Path(left).resolve() == Path(right).resolve()


def answer(root: Path, story_id: str) -> plan_approval.Waiting | None:
    """What running `story_id` from `root` finds: the lookup's own answer."""
    return plan_approval.find_waiting_plan(root, config_of(root), story_id)


def is_offered(found: plan_approval.Waiting | None) -> bool:
    return found is not None and not found.refused


def every_kind_of_tree(root: Path, tmp_path: Path,
                       plans: dict[str, list[Path]] | None = None
                       ) -> dict[str, Path]:
    """A plan in every kind of folder the lookup and the listing read, and the
    stories with a tree on their branch and no run folder; each plan written at
    a moment of its own, which is its modification time alone, so no plan
    looks unused in the temporary folder it is written to. The trees are
    returned by what they are, and where `plans` is given it is filled with
    each plan file written, under the story the plan carries.

    The developer's own checkout is stood on its story's branch last, so every
    tree before it is cut from the base.
    """
    moments = iter(range(1, 1000))
    written_plans = {} if plans is None else plans

    def written(story: str, path: Path) -> Path:
        written_plans.setdefault(story, []).append(path)
        return conftest.set_modification_time(path, NOW - next(moments) * HOUR)

    trees: dict[str, Path] = {}
    trees["planning"] = a_planning_tree(root, OFFERED_FROM_ITS_PLANNING_TREE, plan=True)
    written(OFFERED_FROM_ITS_PLANNING_TREE,
            plan_of(trees["planning"], OFFERED_FROM_ITS_PLANNING_TREE))
    trees["being planned"] = a_planning_tree(root, STILL_BEING_PLANNED)
    trees["reserved"] = a_planning_tree(root, RESERVED_FOR_ONE_ID)
    written(CARRYING_ANOTHER_ID, a_plan_in(trees["reserved"], CARRYING_ANOTHER_ID))

    trees["placed"] = a_tree_on_its_branch(root, PLACED_ON_ITS_BRANCH)
    written(PLACED_ON_ITS_BRANCH, a_plan_in(trees["placed"], PLACED_ON_ITS_BRANCH))
    written(A_SECOND_PLAN_ON_THE_BRANCH,
            a_plan_in(trees["placed"], A_SECOND_PLAN_ON_THE_BRANCH))

    trees["on the branch, no plan"] = a_tree_on_its_branch(root, OFFERED_FROM_ANOTHER_TREE)
    trees["claiming"] = a_planning_tree(root, CLAIMING_ANOTHER_ID)
    claiming(trees["claiming"], OFFERED_FROM_ANOTHER_TREE)
    written(OFFERED_FROM_ANOTHER_TREE,
            a_plan_in(trees["claiming"], OFFERED_FROM_ANOTHER_TREE))

    trees["copied"] = a_tree_on_its_branch(root, COPIED)
    written(COPIED, a_plan_in(trees["copied"], COPIED))
    trees["holding a copy"] = a_planning_tree(root, HOLDING_A_COPY)
    written(COPIED, a_plan_in(trees["holding a copy"], COPIED))

    trees["not planning's"] = a_tree_planning_did_not_create(
        root, tmp_path, IN_A_TREE_PLANNING_DID_NOT_CREATE)
    written(IN_A_TREE_PLANNING_DID_NOT_CREATE,
            a_plan_in(trees["not planning's"], IN_A_TREE_PLANNING_DID_NOT_CREATE))

    a_story_branch(root, STOPPED_WITH_A_TREE, finished=False)
    trees["stopped"] = a_tree_on_its_branch(root, STOPPED_WITH_A_TREE)
    a_story_branch(root, FINISHED_WITH_NO_TREE, finished=True)

    git(root, "checkout", "-q", "-b", branch_of(root, IN_THE_DEVELOPERS_CHECKOUT))
    written(IN_THE_DEVELOPERS_CHECKOUT, a_plan_in(root, IN_THE_DEVELOPERS_CHECKOUT))
    trees["developer's"] = root
    return trees


#: Every story `every_kind_of_tree` builds a folder, a plan or a branch for.
EVERY_STORY = (
    OFFERED_FROM_ITS_PLANNING_TREE, STILL_BEING_PLANNED, RESERVED_FOR_ONE_ID,
    CARRYING_ANOTHER_ID, PLACED_ON_ITS_BRANCH, A_SECOND_PLAN_ON_THE_BRANCH,
    OFFERED_FROM_ANOTHER_TREE, CLAIMING_ANOTHER_ID, COPIED, HOLDING_A_COPY,
    IN_A_TREE_PLANNING_DID_NOT_CREATE, IN_THE_DEVELOPERS_CHECKOUT,
    STOPPED_WITH_A_TREE, FINISHED_WITH_NO_TREE,
)


def waiting_in(listing: str) -> set[str]:
    """The stories the listing has a row waiting for approval for."""
    return {story for story, rows in table(listing).items()
            if any(run_status.WAITING_FOR_APPROVAL in cells for cells in rows)}


#: The three answers the lookup can give for a story, in the words the
#: agreement case's failure output uses for each.
AN_OFFER, A_REFUSAL, NOTHING = "an offer", "a refusal", "nothing"


def kind_of(found: plan_approval.Waiting | None) -> str:
    """Which of the three answers `found` is."""
    if found is None:
        return NOTHING
    return A_REFUSAL if found.refused else AN_OFFER


def described(found: plan_approval.Waiting | None) -> list[str]:
    """What the lookup answered, as lines: nothing, the plan it offered and
    the tree it offered it from, or a refusal followed by each of its
    reasons."""
    kind = kind_of(found)
    if kind == NOTHING:
        return ["the lookup answered nothing"]
    if kind == AN_OFFER:
        return [f"the lookup offered the plan from {found.worktree}"]
    return ["the lookup refused, for these reasons:", *found.refused]


def the_answers_that_differ(answers: dict, offers: set[str], refusals: set[str],
                            plans: dict[str, list[Path]]) -> str:
    """The agreement case's failure output: each story whose answer is not the
    one the case expects — an offer for each of `offers`, a refusal for each
    of `refusals`, nothing for the rest — what the lookup answered for it, and
    whether each plan file the fixture wrote for it is still on disk.

    Composed as text because pytest prints a message that is text whole, and
    abbreviates a message that is any other object to a couple of hundred
    characters at the suite's `-q`, which is how the dictionary of answers
    this replaced reached its reader cut short. A plan file gone from disk is
    reported missing rather than read, so nothing here raises over what was
    deleted.
    """
    lines = ["The lookup's answers are not the ones expected for these stories:"]
    for story in EVERY_STORY:
        expected = (AN_OFFER if story in offers
                    else A_REFUSAL if story in refusals else NOTHING)
        found = answers[story]
        if kind_of(found) == expected:
            continue
        answered, *reasons = described(found)
        lines.append(f"{story}: expected {expected}, and {answered}")
        lines += [f"    {reason}" for reason in reasons]
        for path in plans.get(story, []):
            lines.append(f"  the plan written at {path} is "
                         + ("still on disk" if path.is_file()
                            else "missing from disk"))
        if not plans.get(story):
            lines.append("  the fixture wrote no plan carrying it")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# The listing and the lookup agree, for every kind of folder
# --------------------------------------------------------------------------


@pytest.mark.parametrize("invoked", ["the-primary-checkout", "a-tree-on-a-story-branch"])
def test_the_listing_says_waiting_exactly_where_running_the_story_offers_the_plan(
        repository, tmp_path, invoked):
    """Every story with a plan in any folder, and every story with a tree on
    its branch, is put to the lookup and to the listing, asked from the same
    tree. Where the lookup offers the plan the listing has one row for it,
    waiting for approval, naming the tree the lookup offers it from and aged
    from that plan file; where it refuses the plan the listing has no waiting
    row and one note carrying each of the lookup's refusals; elsewhere neither.
    And the stories the listing calls waiting are exactly the ones the lookup
    offers.

    The fixture produces each of the lookup's answers — offered, refused and
    none — and both outcomes for trees standing on a story branch, which is
    asserted first: each absence below is then asserted in a listing in which
    the same reading reports its presence for another story.
    """
    plans: dict[str, list[Path]] = {}
    trees = every_kind_of_tree(repository, tmp_path, plans)
    root = repository if invoked == "the-primary-checkout" else trees["placed"]
    listing = listing_from(root)
    rows = rows_of(root)

    answers = {story: answer(root, story) for story in EVERY_STORY}
    offers = {story for story, found in answers.items() if is_offered(found)}
    refusals = {story for story, found in answers.items()
                if found is not None and found.refused}
    expected_offers = {OFFERED_FROM_ITS_PLANNING_TREE, PLACED_ON_ITS_BRANCH,
                       OFFERED_FROM_ANOTHER_TREE}
    expected_refusals = {CARRYING_ANOTHER_ID, A_SECOND_PLAN_ON_THE_BRANCH, COPIED}
    assert offers == expected_offers, the_answers_that_differ(
        answers, expected_offers, expected_refusals, plans)
    assert refusals == expected_refusals, the_answers_that_differ(
        answers, expected_offers, expected_refusals, plans)

    for story in EVERY_STORY:
        found = answers[story]
        if story in offers:
            cells = row(listing, story)
            assert run_status.WAITING_FOR_APPROVAL in cells, (story, listing)
            assert names(cells, found.worktree), (story, cells, found.worktree)
            plan = plan_of(found.worktree, story)
            assert rows[story].age == NOW - plan.stat().st_mtime, story
            assert notes_about(listing, story) == [], (story, listing)
            continue
        assert all(run_status.WAITING_FOR_APPROVAL not in cells
                   for cells in table(listing).get(story, [])), (story, listing)
        if story in refusals:
            (note,) = notes_about(listing, story)
            assert all(refusal in note for refusal in found.refused), (note, found)
        else:
            assert notes_about(listing, story) == [], (story, listing)

    assert waiting_in(listing) == offers, listing


# --------------------------------------------------------------------------
# Each kind of folder on its own
# --------------------------------------------------------------------------


def test_copies_of_a_plan_one_in_a_tree_on_its_branch_are_noted_once_and_not_listed_as_waiting(
        repository):
    """The story's plan uncommitted in the tree on its branch, and a copy in a
    planning tree standing on no branch: running the story refuses, so the
    story's row is its branch's, carrying no plan, and one note names both
    trees. The control is the same repository with the copy removed, where the
    same reading lists the plan as waiting in the tree on the branch and notes
    nothing."""
    placed = a_tree_on_its_branch(repository, COPIED)
    a_plan_in(placed, COPIED)
    holder = a_planning_tree(repository, HOLDING_A_COPY)
    copy = a_plan_in(holder, COPIED)
    refused = answer(repository, COPIED)
    assert refused is not None and refused.refused, refused

    listing = listing_from(repository)

    cells = row(listing, COPIED)
    assert run_status.WAITING_FOR_APPROVAL not in cells, listing
    assert run_status.NO_PLAN_ON_BRANCH in cells, cells
    assert names(cells, placed), cells
    (note,) = notes_about(listing, COPIED)
    assert names_in(note, placed) and names_in(note, holder), note
    assert all(refusal in note for refusal in refused.refused), note

    copy.unlink()
    alone = listing_from(repository)
    assert run_status.WAITING_FOR_APPROVAL in row(alone, COPIED)
    assert names(row(alone, COPIED), placed)
    assert notes_about(alone, COPIED) == []


def test_a_plan_uncommitted_in_the_developer_s_own_checkout_on_its_story_branch_is_not_waiting(
        repository):
    """The developer's own checkout stands on a story's branch with that
    story's plan written and not committed. Running the story never looks
    there, so the listing does not call it waiting: the row is the branch's,
    which carries no plan, in the developer's checkout. The control is a tree
    planning created, standing on another story's branch with that story's
    plan uncommitted, which the same listing calls waiting."""
    placed = a_tree_on_its_branch(repository, PLACED_ON_ITS_BRANCH)
    a_plan_in(placed, PLACED_ON_ITS_BRANCH)
    git(repository, "checkout", "-q", "-b",
        branch_of(repository, IN_THE_DEVELOPERS_CHECKOUT))
    a_plan_in(repository, IN_THE_DEVELOPERS_CHECKOUT)
    assert answer(repository, IN_THE_DEVELOPERS_CHECKOUT) is None
    assert is_offered(answer(repository, PLACED_ON_ITS_BRANCH))

    listing = listing_from(repository)

    cells = row(listing, IN_THE_DEVELOPERS_CHECKOUT)
    assert run_status.WAITING_FOR_APPROVAL not in cells, listing
    assert run_status.NO_PLAN_ON_BRANCH in cells, cells
    assert names(cells, repository), cells
    assert run_status.WAITING_FOR_APPROVAL in row(listing, PLACED_ON_ITS_BRANCH)
    assert names(row(listing, PLACED_ON_ITS_BRANCH), placed)


@pytest.mark.parametrize("name", ["checkout", IN_A_TREE_PLANNING_DID_NOT_CREATE],
                         ids=["named-for-no-story", "named-for-its-story"])
def test_a_plan_uncommitted_in_a_tree_planning_did_not_create_on_its_story_branch_is_not_waiting(
        repository, tmp_path, name):
    """A worktree added on a story's branch somewhere planning never makes
    one, holding that story's plan uncommitted — named for no story, and named
    for its story but not where planning derives a tree. Running the story
    never looks there, so the row is the branch's, carrying no plan, in that
    tree. The control is a tree planning created on another story's branch,
    holding that story's plan, which the same listing calls waiting."""
    placed = a_tree_on_its_branch(repository, PLACED_ON_ITS_BRANCH)
    a_plan_in(placed, PLACED_ON_ITS_BRANCH)
    elsewhere = a_tree_planning_did_not_create(
        repository, tmp_path, IN_A_TREE_PLANNING_DID_NOT_CREATE, name)
    a_plan_in(elsewhere, IN_A_TREE_PLANNING_DID_NOT_CREATE)
    assert planning_created(repository, placed)
    assert not planning_created(repository, elsewhere)
    assert answer(repository, IN_A_TREE_PLANNING_DID_NOT_CREATE) is None

    listing = listing_from(repository)

    cells = row(listing, IN_A_TREE_PLANNING_DID_NOT_CREATE)
    assert run_status.WAITING_FOR_APPROVAL not in cells, listing
    assert run_status.NO_PLAN_ON_BRANCH in cells, cells
    assert names(cells, elsewhere), cells
    assert run_status.WAITING_FOR_APPROVAL in row(listing, PLACED_ON_ITS_BRANCH)


def the_tree_on_the_branch_is_one_planning_did_not_create(
        root: Path, tmp_path: Path, story_id: str) -> tuple[Path, Path, Path]:
    """A reviewer's checkout on the story's branch, and the story's plan in
    the planning tree its session made, standing on no branch."""
    offering = a_planning_tree(root, story_id)
    on_branch = a_tree_planning_did_not_create(root, tmp_path, story_id)
    return on_branch, offering, a_plan_in(offering, story_id)


def the_tree_on_the_branch_is_one_planning_created(
        root: Path, tmp_path: Path, story_id: str) -> tuple[Path, Path, Path]:
    """A tree planning created standing on the story's branch with no plan in
    it, and the story's plan in another planning tree, whose record claims the
    story's id."""
    on_branch = a_tree_on_its_branch(root, story_id)
    offering = a_planning_tree(root, CLAIMING_ANOTHER_ID)
    claiming(offering, story_id)
    return on_branch, offering, a_plan_in(offering, story_id)


@pytest.mark.parametrize("arrange", [
    the_tree_on_the_branch_is_one_planning_did_not_create,
    the_tree_on_the_branch_is_one_planning_created,
], ids=["a-tree-planning-did-not-create-on-the-branch",
        "a-tree-planning-created-on-the-branch"])
def test_a_story_whose_plan_is_offered_from_another_tree_is_waiting_in_that_tree(
        repository, tmp_path, arrange):
    """A tree stands on the story's branch with no run folder and no plan, and
    the lookup offers the story's plan from another planning tree. The story
    has one row, waiting for approval, naming the tree the plan is offered
    from rather than the tree on the branch, and aged from when the offered
    plan file was last written."""
    on_branch, offering, plan = arrange(repository, tmp_path, OFFERED_FROM_ANOTHER_TREE)
    conftest.set_modification_time(plan, NOW - 2 * HOUR - 5 * MINUTE)
    found = answer(repository, OFFERED_FROM_ANOTHER_TREE)
    assert is_offered(found) and the_same_tree(found.worktree, offering), found

    listing = listing_from(repository)

    cells = row(listing, OFFERED_FROM_ANOTHER_TREE)
    assert run_status.WAITING_FOR_APPROVAL in cells, listing
    assert names(cells, offering), cells
    assert not names(cells, on_branch), cells
    assert rows_of(repository)[OFFERED_FROM_ANOTHER_TREE].age == 2 * HOUR + 5 * MINUTE


def beside_the_tree_s_own_plan(tree: Path, story_id: str) -> str:
    """The tree also holds its own story's plan, which running that story
    offers; the label that story's row then carries."""
    a_plan_in(tree, story_id)
    return run_status.WAITING_FOR_APPROVAL


def with_no_plan_of_the_tree_s_own(tree: Path, story_id: str) -> str:
    """The tree holds no plan for its own story; the label that story's row
    then carries, its branch carrying no plan either."""
    return run_status.NO_PLAN_ON_BRANCH


@pytest.mark.parametrize("own", [beside_the_tree_s_own_plan, with_no_plan_of_the_tree_s_own],
                         ids=["beside-the-tree-s-own-plan", "with-no-plan-of-the-tree-s-own"])
def test_a_plan_refused_in_a_planning_tree_on_a_branch_gets_its_note_and_no_row(
        repository, own):
    """A planning tree standing on a story's branch holds a second plan,
    carrying an id other than the one the tree holds — beside the tree's own
    story's plan, and with none. Running that id refuses it, so the listing
    has no row for it and one note naming the plan and the tree and carrying
    each of the lookup's refusals. The tree's own story keeps its row and gets
    no note, which is the control for both absences."""
    placed = a_tree_on_its_branch(repository, PLACED_ON_ITS_BRANCH)
    label = own(placed, PLACED_ON_ITS_BRANCH)
    second = a_plan_in(placed, A_SECOND_PLAN_ON_THE_BRANCH)
    refused = answer(repository, A_SECOND_PLAN_ON_THE_BRANCH)
    assert refused is not None and refused.refused, refused

    listing = listing_from(repository)

    assert A_SECOND_PLAN_ON_THE_BRANCH not in table(listing), listing
    (note,) = notes_about(listing, A_SECOND_PLAN_ON_THE_BRANCH)
    assert names_in(note, second) and names_in(note, placed), note
    assert all(refusal in note for refusal in refused.refused), note
    cells = row(listing, PLACED_ON_ITS_BRANCH)
    assert label in cells, cells
    assert names(cells, placed), cells
    assert notes_about(listing, PLACED_ON_ITS_BRANCH) == []


def test_a_planning_tree_on_a_story_branch_is_never_listed_as_being_planned(repository):
    """A tree planning created, standing on a story's branch with its planning
    record and no plan, has its story's row from the branch, never being
    planned. Beside it the planning trees standing on no branch keep their
    rows and their note: one being planned, which is the control for the
    absence, one waiting, and one refused with its note while its tree's own
    id is being planned."""
    placed = a_tree_on_its_branch(repository, PLACED_ON_ITS_BRANCH)
    assert plan_approval.write_planning_record(
        placed, config_of(placed).get("workflow", ""), None) == ""
    planning = a_planning_tree(repository, STILL_BEING_PLANNED)
    waiting = a_planning_tree(repository, OFFERED_FROM_ITS_PLANNING_TREE, plan=True)
    reserved = a_planning_tree(repository, RESERVED_FOR_ONE_ID)
    a_plan_in(reserved, CARRYING_ANOTHER_ID)
    assert planning_created(repository, placed)

    listing = listing_from(repository)

    cells = row(listing, PLACED_ON_ITS_BRANCH)
    assert run_status.BEING_PLANNED not in cells, cells
    assert run_status.NO_PLAN_ON_BRANCH in cells, cells
    assert names(cells, placed), cells
    assert run_status.BEING_PLANNED in row(listing, STILL_BEING_PLANNED)
    assert names(row(listing, STILL_BEING_PLANNED), planning)
    assert run_status.WAITING_FOR_APPROVAL in row(listing, OFFERED_FROM_ITS_PLANNING_TREE)
    assert names(row(listing, OFFERED_FROM_ITS_PLANNING_TREE), waiting)
    assert run_status.BEING_PLANNED in row(listing, RESERVED_FOR_ONE_ID)
    assert CARRYING_ANOTHER_ID not in table(listing), listing
    (note,) = notes_about(listing, CARRYING_ANOTHER_ID)
    assert names_in(note, reserved), note


def test_a_planning_tree_on_another_story_s_branch_gives_the_id_it_holds_no_row_present_or_gone(
        repository):
    """A planning tree whose held id is not the story of the branch it stands
    on. The being-planned row and the gone row are kept to planning trees
    standing on no branch, so the id the tree holds gets no row at all, while
    the branch's story has the branch's row in that tree: no plan on its
    branch while the tree is on disk, and gone once it is not.

    In the case above the branch's story is the tree's own id, so the
    branch's row would hide a being-planned row under that id whatever the
    planning pass decided. Here the two ids differ, and only those two guards
    stand between the held id and a row. The first control is the same tree,
    before it stands on the branch, listed as being planned under the id it
    holds. The second is a planning tree standing on no branch, gone from disk
    in the same listing, which keeps its gone row under the id it holds."""
    held = a_planning_tree(repository, HELD)
    also_planned = a_planning_tree(repository, ALSO_PLANNED)

    before = listing_from(repository)
    assert run_status.BEING_PLANNED in row(before, HELD), before
    assert names(row(before, HELD), held)

    git(held, "checkout", "-q", "-b", branch_of(repository, OTHER))
    (planning,) = [found for found in plan_approval.planning_trees(
                       repository, config_of(repository))
                   if the_same_tree(found.worktree, held)]
    assert planning.branch == branch_of(repository, OTHER), planning
    assert planning.held_id == HELD, planning

    on_the_branch = listing_from(repository)

    assert HELD not in table(on_the_branch), on_the_branch
    cells = row(on_the_branch, OTHER)
    assert run_status.NO_PLAN_ON_BRANCH in cells, cells
    assert names(cells, held), cells

    shutil.rmtree(held)
    shutil.rmtree(also_planned)
    gone = listing_from(repository)

    assert HELD not in table(gone), gone
    assert run_status.TREE_MISSING in row(gone, OTHER), gone
    assert names(row(gone, OTHER), held)
    assert run_status.TREE_MISSING in row(gone, ALSO_PLANNED), gone
    assert names(row(gone, ALSO_PLANNED), also_planned)


# --------------------------------------------------------------------------
# Still read-only and offline
# --------------------------------------------------------------------------


def test_the_listing_over_every_kind_of_folder_writes_nothing_fetches_nothing_and_takes_no_lock(
        repository, tmp_path, spawned):
    """The listing and the listing with details, asked from the primary
    checkout and from a tree on a story branch, over a plan in every kind of
    folder. Afterwards every file in every tree and git directory is as it
    was, every command spawned was a local git command, and no planning tree
    has a lock file. The control is the lock `take_planning_lock` takes, which
    leaves a file the same check finds and a difference the same snapshot
    reports; and while it is held the listing reads exactly as it did, so a
    held lock decides nothing."""
    trees = every_kind_of_tree(repository, tmp_path)
    config = config_of(repository)
    places = (repository, worktrees.worktree_root(repository, config),
              Path(tmp_path) / ELSEWHERE)
    locks = [git_path(planning.worktree, plan_approval.PLANNING_LOCK)
             for planning in plan_approval.planning_trees(repository, config)]
    before = snapshot(*places)
    spawned.clear()

    unheld = listing_from(repository)
    listing_from(repository, details=True)
    listing_from(trees["placed"], details=True)

    assert spawned, "the recorder saw nothing, so it proves nothing"
    assert offenders(spawned) == []
    assert snapshot(*places) == before
    assert locks, "no planning tree was found, so the lock check proves nothing"
    assert not any(lock.exists() for lock in locks), locks

    taken = plan_approval.take_planning_lock(trees["placed"])
    try:
        assert taken.handle is not None, taken.problem
        while_held = listing_from(repository)
    finally:
        taken.release()

    assert git_path(trees["placed"], plan_approval.PLANNING_LOCK).exists()
    assert snapshot(*places) != before
    assert while_held == unheld
