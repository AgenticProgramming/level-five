"""story-088 validation: the approval is observed, not inferred.

The subject is the approval `l5-plan` asks for between the end of a planning
session and the first thing it stamps — since story-262 a numbered menu. Before this story the mandate was
stamped on one condition — a terminal was attached and the session created a
file — so a present developer who said no was indistinguishable from one who
said yes. What is validated here is that the block is now the record of an
answer the process read.

What is asserted, and at what altitude:

* **The decision** — `plan_mandate.menu_choice` — is driven directly
  against streams this module constructs, because it is a function over a
  stream, its prompt and the answers on offer and needs no repository, no
  session and no clock. The approving numbers are read off
  `plan_approval.APPROVING` rather than spelled, so a change to what approves
  moves these cases with it. An empty answer, or one naming no choice on
  offer, asks again, so every stream here
  answers with a finite list of replies ending in one that settles it, and a
  read past the last fails rather than waiting.

* **The strip** — `plan_mandate.strip_mandate` — is driven directly against
  each block extent the story names, with the artifact around the block
  compared byte for byte in every case. This is the assertion the story stands
  on, so the cases are a table rather than prose: a block at end of file, one
  followed by another top-level key, one carrying a blank line, one carrying a
  comment line, the nested `source` mapping, and the block `plan_mandate`
  itself composes.

* **The script** is driven end to end as a subprocess, through the throwaway
  planning repository and stub `claude` that `tests/test_plan_commit.py`
  builds and `tests/test_story_mandate.py` already reuses. Those fixtures are
  imported rather than rebuilt: what this module adds is the answer given to
  the question and what is asked of the repository afterwards.

* **The shipped prompt** is read off the file this repository ships, through
  the template loader `tests/test_planner_injection.py` already owns, rather
  than resolved a second time here.

Every absence asserted here but one carries a demonstration that it can fail:

* "a rejection stamped, committed and pushed nothing" is a byte comparison of
  the artifact and an unmoved HEAD and unmoved remote refs, and sits beside
  the same fixture answered yes, where all three move;
* "a rejection removed nothing, including a session-written block" sits beside
  the same fixture approved, where that block is what gets discarded;
* "a stream that is not a terminal is never read" sits beside the same stream
  claiming to be one, where the read happens and raises;
* "`confer` reads no stream" is driven with `sys.stdin` replaced by an object
  that raises on any use, and sits beside `menu_choice` under the same
  replacement, where it raises;
* "the strip removed the block and nothing else" is an equality against the
  artifact the case was built from, so a strip that removed too much or too
  little fails as itself;
* "the strip never reconstructs the artifact from a parse" is driven against
  an artifact no parser accepts, which a reconstructing implementation could
  not return at all.

The exception is that a rejection's message no longer mentions the clean-tree
pre-flight: that check guards only a sentence story-225 removed from the
message, and carries no control of its own.

Two guarantees this story restates are held by scans that already exist and
are not duplicated here: that `report` writes nothing and removes nothing
(`tests/test_plan_time_validation.py`), and that approve and run and approve
and exit each do what they say (`tests/test_plan_run_offer.py`).

No model is invoked anywhere in this file, and nothing here resolves a
baseline out of this repository's commit graph.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import harness_config
import launching
import plan_mandate
import plan_approval
import plan_run_offer
import schema_validator
import story_coordinator

import conftest
from test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to import (
    AnsweredAsItGoes,
)
from test_a_run_says_which_story_it_is import run_command_as_the_script_types_it
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    next_reserved_id,
)
from test_plan_commit import (
    PLANNED_WORKFLOW,
    Planning,
    artifact,
    bare_remote,
    conferring_paths,
    drain,
    kept_worktree,
    make_planning,
    refs_carrying_a_new_commit,
    remote_refs,
    run_plan,
    run_plan_on_a_pty,
    wait_for_the_planning_session_to_write,
    writes,
)
#: The shipped template and the schema it injects, read through the module
#: whose subject they are rather than resolved a second time here.
from test_planner_injection import (
    PLACEHOLDER,
    planner_template,
    rendered_planner_prompt,
    story_schema,
)
from test_story_mandate import (
    CONFERRED_LOG,
    conferred_log_relative,
    PLANNED_ID,
    PLANNED_REL,
    conferring_records,
    plan_without_a_terminal,
    planned_conferring_records,
    session_writing,
)

L5_PLAN = Path(story_coordinator.__file__).resolve().parents[1] / "scripts" / "l5-plan"


@pytest.fixture
def planning(tmp_path: Path) -> Planning:
    """The planning repository with a bare origin to push to.

    The same fixture `tests/test_story_mandate.py` uses, for the same reason:
    a session that is refused, approved or rejected has to be able to get as
    far as the push before the difference between those three is observable.
    """
    made = make_planning(tmp_path)
    made.remote = bare_remote(tmp_path, made, upstream=True)
    return made


# --------------------------------------------------------------------------
# The decision: what answers yes, what answers no, and what is never read
# --------------------------------------------------------------------------


class Answering:
    """A stream that claims to be a terminal and answers with `replies` in turn.

    Constructed rather than driven through a pty because "never read" needs a
    read that is observable when it happens, which is a property of the
    reading's own first lines, and a stream is all it takes.

    The replies are finite, and a read past the last one fails the test. Since
    story-225 an empty answer asks the approval question again, so a stream
    that went on answering with one empty line would hold the reading forever;
    this one ends every sequence where the caller ended it.
    """

    def __init__(self, *replies: str, terminal: bool = True):
        self.replies = list(replies)
        self.terminal = terminal
        self.reads = 0

    def isatty(self) -> bool:
        return self.terminal

    def readline(self) -> str:
        self.reads += 1
        if self.reads > len(self.replies):
            raise AssertionError(
                f"read {self.reads} times, past the replies {self.replies!r}")
        return self.replies[self.reads - 1]


#: The prompt the reading is handed. A fixture's own wording: what is decided
#: here is the choice, and the prompt is printed as the caller composed it.
QUESTION = "choose for this fixture's plan: "

#: The menu at the end of planning, as the reader is handed it.
ANSWERS = {choice.number: choice for choice in plan_approval.PLANNING_MENU}


@pytest.mark.parametrize("choice", plan_approval.APPROVING,
                         ids=[choice.words for choice in plan_approval.APPROVING])
def test_every_number_the_menu_calls_an_approval_approves(choice):
    """Read off the menu's declaration rather than spelled, in the spellings a
    developer types: the number as it stands, and as a terminal delivers it,
    with a newline and whatever whitespace surrounded it."""
    assert plan_mandate.menu_choice(Answering(choice.number), QUESTION, ANSWERS) == choice
    assert plan_mandate.menu_choice(
        Answering(choice.number + "\n"), QUESTION, ANSWERS) == choice
    assert plan_mandate.menu_choice(
        Answering("  " + choice.number + "  \n"), QUESTION, ANSWERS) == choice


@pytest.mark.parametrize("reply", ["n\n", "no\n", "y\n", "yes\n", "later\n"])
def test_every_answer_naming_no_choice_is_asked_again(reply: str):
    """An answer that carries something and names no choice on offer settles
    nothing: it is asked again, and the reject after it decides."""
    stream = Answering(reply, plan_approval.REJECT.number + "\n")
    assert plan_mandate.menu_choice(stream, QUESTION, ANSWERS) == plan_approval.REJECT
    assert stream.reads == 2


@pytest.mark.parametrize("settling", [plan_approval.REJECT, plan_approval.APPROVE_AND_EXIT],
                         ids=["reject", "approve and exit"])
def test_the_empty_line_is_no_answer_and_the_menu_is_asked_again(settling):
    """Enter alone neither approves nor rejects.

    Not an approval, because no mandate is conferred by default; and since
    story-225 not a rejection either, because an Enter pressed out of habit
    lost an approval the developer meant to give. The answer after it is the
    one that decides.
    """
    stream = Answering("\n", settling.number + "\n")
    assert plan_mandate.menu_choice(stream, QUESTION, ANSWERS) == settling
    assert stream.reads == 2


def test_the_empty_line_runs_nothing_either():
    """The same empty line that once ran the story at the run offer is asked
    again here, so no default can come back as an answer unnoticed."""
    asked_again = Answering("\n", "\n", plan_approval.REJECT.number + "\n")
    assert plan_mandate.menu_choice(asked_again, QUESTION, ANSWERS) == plan_approval.REJECT
    assert asked_again.reads == 3


def test_end_of_input_at_the_menu_chooses_nothing():
    """The same one-directional bias `can_prompt` already takes.

    An input that ended is an input with nobody behind it, and approving on
    that is exactly the inference this story removes; the approval reads the
    nothing chosen as a rejection.
    """
    ended = Answering("")
    assert plan_mandate.menu_choice(ended, QUESTION, ANSWERS) is None
    assert ended.reads == 1, "end of input must be read once, not re-asked"


def test_a_stream_that_is_not_a_terminal_is_never_read():
    """Nothing is read, rather than read and found wanting.

    The control is immediately below: the same stream carrying the same reply,
    claiming to be a terminal, is read — so the silence here is the terminal
    test's and not the stream's.
    """
    piped = Answering(conftest.APPROVES, terminal=False)
    assert plan_mandate.menu_choice(piped, QUESTION, ANSWERS) is None
    assert piped.reads == 0

    terminal = Answering(conftest.APPROVES, terminal=True)
    assert plan_mandate.menu_choice(terminal, QUESTION, ANSWERS) \
        == plan_approval.APPROVE_AND_EXIT
    assert terminal.reads == 1


def test_the_terminal_test_is_the_offer_s_own_rather_than_a_second_spelling():
    """One question, one answer. A second `isatty` reading here could disagree
    with the one `plan_run_offer` holds, and the two would then differ on
    whether a developer is present."""
    source = conftest.function_source(
        (Path(plan_mandate.__file__)).read_text(encoding="utf-8"),
        "menu_choice")
    assert "plan_run_offer.can_prompt" in source
    assert "isatty" not in source


# --------------------------------------------------------------------------
# The strip: the block removed, and every other byte where it was
# --------------------------------------------------------------------------


#: What a session writes: the artifact with no block at all.
BODY = artifact(PLANNED_ID)

#: The title `artifact` gives that story. Since story-097 the run offer names it
#: after the id, so the question these assertions look for is no longer the id
#: followed immediately by the word `now`.
PLANNED_TITLE = "Stub planned story"

#: The line approve and exit hands over the command that runs the story by,
#: as the script now writes it — the last step of an approval at planning.
RUN_OFFER = f"run {PLANNED_ID}: {PLANNED_TITLE} with: "

#: The prompt beneath the approval menu at the end of planning.
PROMPT = plan_approval.question(plan_mandate.RECORDED_BY)

#: The blank line separating the artifact from whatever was appended after it.
#: It is not part of the block — the block's extent starts at its key line — so
#: it is one of the bytes the strip has to leave behind, and putting it on this
#: side of the seam is what states that.
SEPARATOR = "\n"

#: What every case below carries before the block: the artifact and that
#: separator. So what each case asks the strip to give back is something this
#: module already holds.
PRECEDING = BODY + SEPARATOR

#: A top-level key after the block, with its own blank line ahead of it. That
#: blank line is the case the extent rule turns on: it is met while the block
#: is still open, and must come back out, because it belongs to what follows
#: rather than to what was removed.
FOLLOWING_KEY = "\nnotes:\n  - a top-level key the session wrote after it\n"


def key_line_onwards(block: str) -> str:
    """A composed block from its key line, with the separator ahead of it cut.

    `plan_mandate.block` and `conftest.MANDATE_BLOCK` both open with the blank
    line that separates the block from the artifact, because both are written
    to be appended. A case that is about the extent puts that separator in
    `PRECEDING` instead, where the assertion can say it survives.
    """
    assert block.startswith(SEPARATOR)
    return block[len(SEPARATOR):]


#: Each extent the story names, as (the block, what follows it). What precedes
#: the block is `PRECEDING` in every row, so a row states only what it varies.
EXTENTS = {
    "at end of file": (key_line_onwards(conftest.MANDATE_BLOCK), ""),
    "followed by another top-level key": (
        key_line_onwards(conftest.MANDATE_BLOCK), FOLLOWING_KEY),
    "carrying a blank line": (
        "mandate:\n"
        "  source:\n"
        "    kind: human\n"
        "\n"
        "  conferred_at: 2026-08-29 07:00:00\n"
        "  conferred_by: A Developer <developer@example.com>\n"
        "  recorded_by: l5-plan\n",
        FOLLOWING_KEY,
    ),
    "carrying a comment line": (
        "mandate:\n"
        "  source:\n"
        "    kind: human\n"
        "  # the session even explained itself here\n"
        "  conferred_at: 2026-08-29 07:00:00\n"
        "  conferred_by: A Developer <developer@example.com>\n"
        "  recorded_by: l5-plan\n",
        FOLLOWING_KEY,
    ),
    "with a nested source mapping": (
        "mandate:\n"
        "  source:\n"
        "    kind: xyzzy-record\n"
        "    id: xyzzy-source-1\n"
        "    origin:\n"
        "      recorded_by: something further down\n"
        "  conferred_at: 2026-08-29 07:00:00\n"
        "  conferred_by: ''\n"
        "  recorded_by: l5-plan\n",
        FOLLOWING_KEY,
    ),
    "as this process composes it": (
        key_line_onwards(plan_mandate.block(
            "A Developer <developer@example.com>", "2026-08-29 07:00:00")),
        "",
    ),
}


@pytest.mark.parametrize("extent", sorted(EXTENTS))
def test_the_strip_removes_the_block_and_leaves_every_other_byte(extent: str):
    """The assertion this story stands on, for each extent it names.

    The comparison is an equality against the text the case was assembled
    from, so a strip that swallowed a blank line either side of the block,
    stopped short at a comment inside it, or ran on past a following top-level
    key fails as itself rather than as a difference somebody has to spot.
    """
    block, tail = EXTENTS[extent]
    carrying = PRECEDING + block + tail
    assert plan_mandate.carries_a_mandate(carrying), extent

    stripped = plan_mandate.strip_mandate(carrying)
    assert stripped == PRECEDING + tail, extent
    assert not plan_mandate.carries_a_mandate(stripped), extent


#: An artifact whose formatting nothing that parses and re-serialises could
#: give back: a comment, a run of blank lines, trailing whitespace, a tab, and
#: a quoted scalar that needs no quoting. It is not the story dialect and is
#: not meant to be — the strip is a line scan, and what it is being shown here
#: is that it neither needs nor consults a parse.
UNPARSEABLE = (
    "# what the session wrote, formatted its own way\n"
    "story:\n"
    "  id: 'story-900'   \n"
    "\n"
    "\n"
    "\tan indented line no parser accepts: ][\n"
    "  title: \"Stub planned story\"\n"
)


def test_the_strip_never_reconstructs_the_artifact_from_a_parse():
    """An artifact no parser accepts comes back whole, block removed.

    An implementation that loaded the artifact to remove one key could not
    return this text at all, and one that dumped what it loaded would return
    it reformatted — the comment gone, the blank run collapsed, the quoting
    normalised. Byte equality is what says neither happened.
    """
    preceding = UNPARSEABLE + SEPARATOR
    carrying = preceding + key_line_onwards(conftest.MANDATE_BLOCK) \
        + FOLLOWING_KEY
    assert plan_mandate.carries_a_mandate(carrying)
    assert plan_mandate.strip_mandate(carrying) == preceding + FOLLOWING_KEY


def test_a_text_carrying_no_block_comes_back_unchanged():
    """The other half of "removes the block and nothing else": with no block
    to remove, nothing is."""
    assert plan_mandate.strip_mandate(BODY) == BODY
    assert plan_mandate.strip_mandate(UNPARSEABLE) == UNPARSEABLE


def test_an_indented_mandate_key_is_not_the_block():
    """`mandate:` nested under something else is a key of that thing.

    The block the declaration puts at the top level is what the strip is
    about, and a line that is indented is not it.
    """
    nested = BODY + "\nnotes:\n  mandate:\n    kind: something else\n"
    assert not plan_mandate.carries_a_mandate(nested)
    assert plan_mandate.strip_mandate(nested) == nested


# --------------------------------------------------------------------------
# `confer` observes nothing itself: it is handed a decision already taken
# --------------------------------------------------------------------------


class Unusable:
    """A stand-in for `sys.stdin` that fails on any use at all."""

    def __getattr__(self, name):
        raise AssertionError(f"a stream was consulted for {name!r}")


def a_repository_with_an_identity(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    root.mkdir(parents=True)
    for command in (
        ["git", "init", "-q"],
        ["git", "config", "user.name", "Xyzzy Approver"],
        ["git", "config", "user.email", "xyzzy@example.com"],
    ):
        subprocess.run(command, cwd=root, check=True)
    return root


def test_confer_neither_prompts_nor_reads_any_stream(tmp_path, monkeypatch):
    """The seam a process holding an approval of some other kind confers on.

    `sys.stdin` is replaced by something that raises on any use, and the
    conferral happens anyway. The control is immediately below: under the same
    replacement, the function that *does* ask raises.
    """
    monkeypatch.setattr(sys, "stdin", Unusable())
    root = a_repository_with_an_identity(tmp_path, "conferring")
    path = root / f"{PLANNED_ID}.yaml"
    path.write_text(BODY, encoding="utf-8")

    conferred = plan_mandate.confer(path, root, now=0)
    assert conferred.stamped
    assert conferred.conferred_by == "Xyzzy Approver <xyzzy@example.com>"
    assert not conferred.discarded_block

    with pytest.raises(AssertionError):
        plan_mandate.menu_choice(sys.stdin, QUESTION, ANSWERS)


def test_confer_told_to_discard_strips_the_block_before_appending_its_own(
        tmp_path):
    """The developer authorized the discard, so the refusal is not triggered.

    What is left is the session's own bytes with exactly one block after them,
    and that block is the one this process composed.
    """
    root = a_repository_with_an_identity(tmp_path, "discarding")
    path = root / f"{PLANNED_ID}.yaml"
    path.write_text(BODY + conftest.MANDATE_BLOCK, encoding="utf-8")

    conferred = plan_mandate.confer(path, root, now=0, discarding=True)
    assert conferred.stamped
    assert conferred.discarded_block
    # The session's own bytes, the separator that was always between them and
    # what followed, and one block — this process's.
    assert path.read_text(encoding="utf-8") == BODY + SEPARATOR + \
        plan_mandate.block(conferred.conferred_by, conferred.conferred_at)


def test_confer_not_told_to_discard_still_refuses_and_touches_nothing(tmp_path):
    """The control for the discard above, and story-087's refusal unchanged.

    `discarding` is the whole of the difference: the same artifact, the same
    repository, the same call without it, and nothing is written.
    """
    root = a_repository_with_an_identity(tmp_path, "refusing")
    path = root / f"{PLANNED_ID}.yaml"
    carrying = BODY + conftest.MANDATE_BLOCK
    path.write_text(carrying, encoding="utf-8")

    conferred = plan_mandate.confer(path, root, now=0)
    assert not conferred.stamped
    assert not conferred.discarded_block
    assert "already carries a mandate block" in conferred.detail
    assert path.read_text(encoding="utf-8") == carrying


# --------------------------------------------------------------------------
# The script: what an approval does, and what a rejection leaves
# --------------------------------------------------------------------------


#: A reply that rejects, composed from the menu's declaration: a number that
#: quietly came to approve would otherwise turn every rejection test below into
#: an approval test that still passed.
REJECTS = conftest.REJECTS
assert plan_approval.REJECT not in plan_approval.APPROVING


def reject_plan(planning: Planning, **stub) -> subprocess.CompletedProcess:
    """The real script on a terminal, answered with a rejection.

    The shared fixture's reply approves, because almost every module driving
    the script needs to get past this question to reach its own subject. This
    module's subject *is* the question, so the reply is stated here.
    """
    return conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", "story-workflow",
         "a story request"],
        reply=REJECTS,
        cwd=planning.root, env=planning.env(**stub),
        capture_output=True, text=True, encoding="utf-8")


def history_log(planning: Planning, tree: Path | None = None) -> Path:
    """The conferring log, in the tree the session ran in.

    Since story-117 that is the planning worktree rather than the developer's
    checkout, so a caller with a rejection in hand passes the worktree the
    refusal kept and named. The default stays the checkout, which is where an
    absence is asserted of the tree the invocation was meant to leave alone.
    """
    return (tree or planning.root) / conferred_log_relative(
        harness_config.DEFAULT_HISTORY_DIR)


def test_a_rejection_stamps_commits_and_pushes_nothing(planning: Planning):
    """Compared by the bytes rather than read off the message.

    A message saying nothing happened is not evidence that nothing happened,
    so what is asserted is the artifact's own bytes, an unmoved HEAD, unmoved
    remote refs and an absent conferring log. The control is the test below,
    which is this fixture answered yes.
    """
    head, refs = planning.head(), remote_refs(planning.remote)
    result = reject_plan(planning, L5_STUB_WRITE=session_writing(BODY))

    assert result.returncode == 1
    assert planning.head() == head
    # Since story-117 the id is claimed before the session runs, so what the
    # remote must not have gained is a commit; the reservation itself is not
    # one. The artifacts are in the worktree the rejection kept and named.
    assert refs_carrying_a_new_commit(planning, refs) == {}
    tree = kept_worktree(result)
    assert (tree / PLANNED_REL).read_bytes() == BODY.encode("utf-8")
    # `-uall`: in a worktree cut from the base the whole stories directory is
    # untracked, and porcelain's default collapses an untracked directory to
    # its own name, so the artifact would never be named.
    assert PLANNED_REL in planning.git(
        "-C", str(tree), "status", "--porcelain", "-uall").stdout
    assert not history_log(planning, tree).exists()


def test_the_same_fixture_approved_stamps_commits_and_pushes(planning: Planning):
    """The control for the rejection above.

    Nothing about the invocation changes but the answer, so the answer is what
    decided it.
    """
    head, refs = planning.head(), remote_refs(planning.remote)
    assert run_plan(planning, L5_STUB_WRITE=session_writing(BODY)).returncode == 0

    # The plan is on the story branch and on the remote; the developer's own
    # checkout is where it was.
    assert planning.planned_head() != head
    assert planning.head() == head
    assert refs_carrying_a_new_commit(planning, refs) != {}
    assert plan_mandate.carries_a_mandate(
        planning.planned_file(PLANNED_REL))
    # The conferring record goes in beneath the artifact commit, so the branch
    # tip still says what it always said and the log is one commit down. Asked
    # of the branch rather than of the tip's own path list, which is what
    # `planned_paths` reads.
    relative = conferred_log_relative(harness_config.DEFAULT_HISTORY_DIR)
    repo, revision = planning.planned_in()
    assert subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{revision}:{relative}"],
        capture_output=True).returncode == 0


def mentions_the_clean_tree_pre_flight(text: str) -> bool:
    return re.search(r"(?i)clean-tree|pre-flight", text) is not None


def test_a_rejection_says_where_the_artifacts_are_and_what_removes_them(
        planning: Planning):
    """What a developer is owed by a refusal that leaves work behind.

    Each path, that they are unstamped and uncommitted, the command that
    offers the plan for approval again — running the story, spelled the way
    the run offer spells it — and the command that removes them, handed over
    rather than run, which the byte comparison above is what proves. It no
    longer says the artifacts are what a run's clean-tree pre-flight refuses
    on, because they are in the planning worktree.

    The session writes the id the invocation reserved, so the command handed
    over is one that finds this plan.
    """
    story_id = next_reserved_id(planning)
    result = reject_plan(planning, L5_STUB_WRITE=session_writing(
        artifact(story_id), story_id))
    printed = result.stdout

    # The artifact is printed for a person, natively, so its path is compared
    # in the system's own separators.
    assert str(Path(".harness", "stories", f"{story_id}.yaml")) in printed
    assert "unstamped and uncommitted" in printed
    assert run_command_as_the_script_types_it(story_id, planning.root) in printed
    assert not mentions_the_clean_tree_pre_flight(printed), printed
    # The command that removes it is the running system's, naming the path the
    # line above names: `rm` (plan_mandate.REMOVE_COMMAND) on macOS and Linux,
    # PowerShell's on Windows.
    left = re.search(r"^l5-plan: (.+) is in the working tree, unstamped and "
                     r"uncommitted$", printed, re.MULTILINE)
    assert left, printed
    assert launching.removal_hint([left.group(1)]) in printed, printed


def test_a_rejection_removes_nothing_including_a_block_the_session_wrote(
        planning: Planning):
    """Leave-and-warn leaves everything.

    The block is the one thing on this path a developer might expect to be
    tidied away, and it is exactly the thing that must not be: a rejection is
    not an authorization to change the artifact in any direction.
    """
    forged = BODY + conftest.MANDATE_BLOCK
    result = reject_plan(planning, L5_STUB_WRITE=session_writing(forged))

    assert result.returncode == 1
    # In the worktree the rejection kept, which is where the session wrote it.
    tree = kept_worktree(result)
    assert (tree / PLANNED_REL).read_bytes() == forged.encode("utf-8")
    assert plan_mandate.carries_a_mandate(
        (tree / PLANNED_REL).read_text(encoding="utf-8"))
    assert not history_log(planning, tree).exists()


def test_the_approval_is_all_or_nothing_across_the_session_s_artifacts(
        planning: Planning):
    """One answer for the session, because there is one plan to approve.

    A partial commit would invent a split the session did not have, which is
    the rule the artifact commit already follows.
    """
    second = artifact("story-901", title="A second planned story")
    head = planning.head()
    result = reject_plan(planning, L5_STUB_WRITE=writes(
        (PLANNED_REL, BODY),
        (".harness/stories/story-901.yaml", second)))

    assert result.returncode == 1
    assert planning.head() == head
    tree = kept_worktree(result)
    assert (tree / PLANNED_REL).read_bytes() == BODY.encode("utf-8")
    assert (tree / ".harness" / "stories" / "story-901.yaml"
            ).read_bytes() == second.encode("utf-8")
    assert not history_log(planning, tree).exists()


def expected_steps(planning: Planning) -> list[str]:
    """What an approved session prints, in the order the script does it.

    Derived where the wording is composed elsewhere — the story id, the log a
    conferring record reaches, the artifact commit subject — so a change to any
    of those moves this with it rather than being restated here.
    """
    return [
        f"{PLANNED_ID} runs on a mandate conferred by",
        f"committed {', '.join(conferring_paths(planning))} as ",
        f"committed {PLANNED_REL} as Plan {PLANNED_ID}:",
        # Since story-117 the push is of the story branch the plan was
        # committed to, not of the branch the checkout stands on.
        f"pushed {planning.planned_branch()} to",
        RUN_OFFER,
    ]


def test_an_approval_produces_the_same_steps_in_the_same_order(
        planning: Planning):
    """The common path is not a new path.

    Stamp, conferring-record commit, artifact commit, push and run offer, each
    said once and in that order, with the approval question the only thing
    between the session's end and the first of them. The base check and the
    validation sit in that sequence too and print nothing when they pass;
    their own refusals are the subject of `tests/test_branch_base.py` and
    `tests/test_plan_time_validation.py`.
    """
    result = run_plan(planning, L5_STUB_WRITE=session_writing(BODY))
    assert result.returncode == 0, result.stdout + result.stderr
    printed = result.stdout

    positions = []
    for step in expected_steps(planning):
        assert printed.count(step) == 1, step
        positions.append(printed.index(step))
    assert positions == sorted(positions), printed

    question = PROMPT
    assert printed.count(question) == 1
    assert printed.index(question) < positions[0]


@conftest.skipped_on_windows(
    "tests/test_the_approval_is_observed.py"
    "::test_the_conferred_time_is_when_the_approval_was_read_at_a_stand_in_terminal")
def test_the_conferred_time_is_when_the_approval_was_read(planning: Planning):
    """Not when the session ended, which is the whole difference.

    The reply is held back after the session has already written its artifact
    and exited, so the two moments are separated by a measurable gap. The hold
    begins when the session's end is observed rather than when the process was
    spawned — the artifact appearing on disk is what the script itself takes
    for the end of the session, and waiting for it keeps the gap the length of
    the hold instead of the hold minus however long the interpreter took to
    start.

    The slack allowed against the hold is what the measurement loses on its
    own: a conferring timestamp carries whole seconds, so up to one is lost to
    truncation, and the moment the end was observed is at or after the moment
    the artifact was written.
    """
    held = 4
    process, master = run_plan_on_a_pty(planning,
                                        L5_STUB_WRITE=session_writing(BODY))
    # A precondition asserted with a clock rather than the claim this test
    # exists for: what is measured below is the gap between the session's end
    # and the conferring timestamp, and a session that never wrote leaves that
    # gap unmeasured rather than wrong. The arithmetic that follows is
    # untouched.
    wait_for_the_planning_session_to_write(planning, PLANNED_REL)
    session_ended = time.time()
    time.sleep(held)
    os.write(master, (conftest.APPROVES).encode())
    status, output = drain(process, master)
    assert status == 0, output

    (record,) = planned_conferring_records(planning)
    conferred_at = time.mktime(
        time.strptime(record["timestamp"], plan_mandate.TIMESTAMP_FORMAT))
    assert conferred_at - session_ended >= held - 2, (record, session_ended)
    # The block and the record are one act, so the block moved with it. Read
    # out of the commit, because the declined offer removed the worktree.
    assert f"conferred_at: {record['timestamp']}" in planning.planned_file(
        PLANNED_REL)


def test_the_conferred_time_is_when_the_approval_was_read_at_a_stand_in_terminal(
        planning: Planning):
    """The case above on every system: the session at the stand-in terminal a
    case answers as it goes, which Windows has in place of a pty, with the
    approval written into it after the same hold and the same arithmetic."""
    held = 4
    with AnsweredAsItGoes(
            [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
             "add a thing"],
            cwd=planning.root,
            env=planning.env(L5_STUB_WRITE=session_writing(BODY))) as session:
        # The same precondition, waited on the same way.
        wait_for_the_planning_session_to_write(planning, PLANNED_REL)
        session_ended = time.time()
        time.sleep(held)
        session.answer(conftest.APPROVES)
        status, output = session.ended()
    assert status == 0, output

    (record,) = planned_conferring_records(planning)
    conferred_at = time.mktime(
        time.strptime(record["timestamp"], plan_mandate.TIMESTAMP_FORMAT))
    assert conferred_at - session_ended >= held - 2, (record, session_ended)
    assert f"conferred_at: {record['timestamp']}" in planning.planned_file(
        PLANNED_REL)


# --------------------------------------------------------------------------
# A block the session wrote: found before the question, folded into it
# --------------------------------------------------------------------------


def test_a_session_written_block_is_put_to_the_developer_as_a_decision(
        planning: Planning):
    """Neither repaired quietly nor refused outright where there is somebody
    to ask.

    The developer is told the block is there and that approving discards it,
    and both are said before the question — an agent that ignored the one
    instruction about the one field it must not write is an agent whose
    remaining output deserves a closer read.
    """
    result = run_plan(planning,
                      L5_STUB_WRITE=session_writing(BODY + conftest.MANDATE_BLOCK))
    assert result.returncode == 0, result.stdout + result.stderr
    printed = result.stdout

    told = printed.index(f"carries a {plan_mandate.MANDATE_KEY} block")
    discards = printed.index("approving discards", told)
    assert told < discards < printed.index(PROMPT)


def test_approving_a_carried_block_discards_it_and_stamps_exactly_one(
        planning: Planning):
    """One block, this process's, over the session's own bytes.

    What is compared is the whole artifact: the session's text with its block
    removed, followed by the block `plan_mandate` composed. So neither the
    session's block surviving nor a second block being appended can pass.
    """
    assert run_plan(planning, L5_STUB_WRITE=session_writing(
        BODY + conftest.MANDATE_BLOCK)).returncode == 0

    committed = planning.planned_file(PLANNED_REL)
    (record,) = planned_conferring_records(planning)
    assert committed == BODY + SEPARATOR + plan_mandate.block(
        record["conferred_by"], record["timestamp"])
    assert PLANNED_REL in planning.planned_paths()


def test_the_conferring_record_says_the_conferral_discarded_a_block(
        planning: Planning):
    """True where one was discarded, false where none was.

    Both halves, because a field written only on the true case would leave a
    reader unable to tell a false from a record written before the field
    existed — which is what the declaration says and what is asserted below it.
    """
    assert run_plan(planning, L5_STUB_WRITE=session_writing(
        BODY + conftest.MANDATE_BLOCK)).returncode == 0
    (discarding,) = planned_conferring_records(planning)
    assert discarding["discarded_session_block"] is True
    assert discarding["story_id"] == PLANNED_ID


def test_a_conferral_onto_a_clean_artifact_says_it_discarded_nothing(
        planning: Planning):
    """The control for the record above, from the other side."""
    assert run_plan(planning, L5_STUB_WRITE=session_writing(BODY)).returncode == 0
    (clean,) = planned_conferring_records(planning)
    assert clean["discarded_session_block"] is False


def conferring_declaration() -> dict:
    """The declaration of the log a conferring record reaches.

    Read off the schema through the same routing the append uses, so the field
    is asserted where it is declared rather than where a test remembers it
    being.
    """
    return story_coordinator.history_log_declarations()[CONFERRED_LOG]


@pytest.mark.parametrize("written", [BODY + conftest.MANDATE_BLOCK, BODY],
                         ids=["a block discarded", "nothing discarded"])
def test_the_field_the_record_carries_is_declared_by_the_schema(
        planning: Planning, written: str):
    """A record carrying a field no declaration names would be a record whose
    reader has nowhere to learn what it means. The records the two runs above
    write, the one discarding a block and the one discarding none, are each
    one the declaration admits, whatever it declares the field to be.

    The control is the same record with a field the declaration requires
    taken out, which the same validation reports."""
    declaration = conferring_declaration()
    assert "discarded_session_block" in declaration["properties"]

    assert run_plan(planning, L5_STUB_WRITE=session_writing(written)).returncode == 0
    (record,) = planned_conferring_records(planning)
    assert "discarded_session_block" in record
    assert schema_validator.validate(record, declaration) == []

    required = declaration["required"]
    assert required, "the conferring declaration requires no field"
    lacking = {key: value for key, value in record.items() if key != required[0]}
    assert schema_validator.validate(lacking, declaration)


def test_the_declaration_says_a_rejection_writes_no_record_at_all():
    """So the absence of a line is read as the mechanism working.

    A log holding conferrals has nothing to say about a plan nobody conferred,
    and a reader who did not know that would read a gap.
    """
    description = conferring_declaration()["properties"][
        "discarded_session_block"]["description"].lower()
    assert "rejection writes no record" in description


# --------------------------------------------------------------------------
# The headless paths: what this story closes, and what it leaves as it was
# --------------------------------------------------------------------------


def test_a_headless_session_written_block_commits_nothing(planning: Planning):
    """The path this story closes.

    With no terminal there is no developer to put the block to, so it is
    refused above the stamp rather than resolved beneath it — which is what a
    headless l5-plan committing a block no process observed would have been.
    The detection sits above the terminal branch, which is what makes this
    reachable at all.
    """
    forged = BODY + conftest.MANDATE_BLOCK
    head = planning.head()
    result = plan_without_a_terminal(planning,
                                     L5_STUB_WRITE=session_writing(forged))

    assert result.returncode == 1
    assert planning.head() == head
    # In the worktree the refusal kept and named, which is where the session
    # wrote it since story-117.
    tree = kept_worktree(result)
    assert (tree / PLANNED_REL).read_bytes() == forged.encode("utf-8")
    assert not history_log(planning, tree).exists()
    assert "stamped nothing and committed nothing" in result.stdout


def test_a_headless_session_with_no_block_behaves_as_story_087_left_it(
        planning: Planning):
    """Nothing stamped, the artifact refused at validation, the human named.

    Unchanged by this story, and asserted here because the detection moved
    above the terminal branch: an invocation carrying no block must fall
    through that detection to exactly where it fell through before.
    """
    head = planning.head()
    result = plan_without_a_terminal(planning,
                                     L5_STUB_WRITE=session_writing(BODY))

    assert result.returncode == 1
    assert planning.head() == head
    assert (kept_worktree(result) / PLANNED_REL).read_bytes() \
        == BODY.encode("utf-8")
    assert plan_mandate.MANDATE_KEY in result.stderr
    assert "no human present" in result.stdout
    assert "no terminal" in result.stdout
    # The refusal it gets is the schema's, which is the outcome story-087
    # chose: the block it does not carry is what refuses it.
    assert PROMPT not in result.stdout


def test_the_headless_invocation_reads_nothing_at_all(planning: Planning,
                                                      tmp_path: Path):
    """Neither question is asked where there is no terminal.

    The control is the same session in a second repository with a terminal,
    where both are asked. It is a second repository rather than a second run in
    this one because what a session produced is decided by what *appeared*
    under the stories directory: an artifact the first invocation left behind
    is not new to the second, which would then have no session output to
    approve and would ask nothing for that reason instead.
    """
    result = plan_without_a_terminal(planning,
                                     L5_STUB_WRITE=session_writing(BODY))
    assert PROMPT not in result.stdout
    assert RUN_OFFER not in result.stdout

    second = make_planning(tmp_path / "with-a-terminal")
    second.remote = bare_remote(tmp_path / "with-a-terminal", second,
                                upstream=True)
    approving = run_plan(second, L5_STUB_WRITE=session_writing(BODY))
    assert approving.returncode == 0, approving.stdout + approving.stderr
    assert PROMPT in approving.stdout
    assert RUN_OFFER in approving.stdout


# --------------------------------------------------------------------------
# The shipped prompt: the one part of the contract the planner does not write
#
# The schema is injected whole, and it declares the mandate block like every
# other part of the contract. A planner that dutifully writes the field it is
# shown has its whole session's output refused for a reason nothing it was
# given could tell it, so the prompt says why the block is not its to write.
#
# That prose is added *beside* the injection rather than by editing what is
# injected, which is what the assertions here are about in both directions:
# the instruction is in the shipped template, and the schema reaching the
# planner is still the schema file itself, still declaring the field.
#
# The template and the schema are read through
# `tests/test_planner_injection.py`, whose subject they are, rather than
# resolved a second time here.
# --------------------------------------------------------------------------


#: The block's key, from the module that writes it, so the prose is searched
#: for under the name the process actually stamps.
MANDATE_KEY = plan_mandate.MANDATE_KEY


def mandate_paragraphs(text: str | None = None) -> list[str]:
    """The template's own paragraphs about the block, injection excluded.

    Split on blank lines and taken from the prose, so what is read is what the
    template says rather than what the schema says inside it: the injected
    schema is one long line and mentions the field repeatedly, and a search
    over the whole rendered prompt would find those instead.
    """
    prose = PLACEHOLDER.sub("", planner_template() if text is None else text)
    return [" ".join(paragraph.split())
            for paragraph in prose.split("\n\n")
            if MANDATE_KEY in paragraph.lower()]


def test_the_template_tells_the_planner_the_block_is_not_its_to_write():
    """Read off the shipped file, so the fix cannot have been made elsewhere.

    Three things a planner needs and cannot derive: who writes the block, what
    happens to an artifact that arrives carrying one, and that its absence from
    what the session writes is the correct outcome rather than an omission.
    """
    (paragraph,) = mandate_paragraphs()
    lowered = paragraph.lower()
    assert "written by the harness process that observed" in lowered
    assert "refused" in lowered
    assert "correct rather than an omission" in lowered


def test_the_instruction_sits_beside_the_injection_rather_than_inside_it():
    """Added after the schema, and nothing removed from what is injected.

    The schema is injected so the prompt cannot hold a copy that drifts, so a
    paragraph explaining one of its fields has to sit outside it — and the
    field it explains must still be declared in the schema the planner is
    handed.
    """
    head, marker, tail = planner_template().partition("{{story_schema}}")
    assert marker
    assert mandate_paragraphs(head) == []
    assert mandate_paragraphs(tail) == mandate_paragraphs()

    schema = story_schema()
    assert MANDATE_KEY in schema["properties"]
    assert MANDATE_KEY in schema["required"]
    assert MANDATE_KEY in rendered_planner_prompt()
