"""story-231 validation: a brief's item moves to planning when planning starts.

A brief filed in a tracker is what a person watches to see where its work has
got to. Before this story a brief being planned showed nothing on the board
until its plan was approved, committed and pushed, so a long planning
conversation — or one that was abandoned — left the item looking untouched.

What is validated here is the moment this story adds, as its acceptance
criteria state it:

  * a session planned from a brief asks the item-update command one
    status-only question moving the brief's item to planning, carrying the id
    the session reserved, once the planning worktree exists and every check
    that can refuse has passed, and before the planning session begins;
  * a session planned from request text sends none, and a target configuring
    no item-update command invokes nothing and prints nothing about it;
  * a move that does not succeed prints one line naming the item, the story
    and the reason, and planning goes on exactly as it would have;
  * the move reaches the item-update seam through the same status move the
    run's start and completion use;
  * the status tokens are distinct, and both copies of the reference item
    command map the planning token to an option read from the environment,
    so a question carrying it moves the item to whatever option that names;
  * no schema this story touched counts the moments, and every one that lists
    them lists the planning move.

How it is driven. The end-to-end cases run the real `scripts/l5-plan` out of
the harness root `tests/test_workflow_proposal.py` builds, against the
publishing target `tests/test_a_planned_story_is_published_onto_its_item.py`
builds, with an item command this module writes through that module's
`recording`: beside each question it records whether the planning session had
begun — whether the stub session's log exists yet — and the directory it was
run in. The reference script is run as it ships against the stub tracker
`tests/test_filed_query.py` wrote. No status token, option name or bound is
written here: each is read off `item_update` or off the scripts.

Every absence asserted here sits beside a presence the same reading reports:
"the session had not begun" beside the publish question, recorded after it had;
"no planning move" beside the brief-driven session that sends one; "prints
nothing" beside the configured session's line; "nothing sent" before a refusal
beside the session that got past it; and each scan beside a planted text.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

import conftest
import harness_config
import item_update
import launching
import plan_approval
import story_coordinator
import worktrees

from test_a_brief_follows_its_story import (
    ENVIRONMENT_ASSIGNMENT,
    TOKEN_CASE,
    board_status_options,
)
from test_a_planned_story_is_published_onto_its_item import (
    INSTALLED_ITEM,
    NAMES_NONE,
    TEMPLATE_ITEM,
    a_publishing_target,
    an_item_already_filed,
    move_through_the_reference_script,
    one_publish,
    plan_session,
    questions_asked,
    recording,
    # The reading of the reserved id, which since story-269 reads it off a
    # line naming the story by its brief first; imported here by name, so
    # `tests/test_a_one_word_request_plans_the_brief_it_names.py` imports it
    # from this module as it always has.
    reserved_in,
)
from test_filed_query import (
    REPO_ROOT,
    THIS_TARGETS_STATUS_FIELD,
    board_items,
    gh_column_key,
    needs_jq,
    stub_tracker,
)
from test_plan_from_a_brief import KEY
from test_workflow_proposal import (  # noqa: F401 - the fixture, used by name
    ADDING,
    APPROVES,
    PLANNED_ID,
    planning_harness,
)

PLANNING = item_update.PLANNING

#: What the recording command writes beside a question it was asked before the
#: planning session began, and after.
NOT_YET = "not-yet"
BEGAN = "began"


def a_target_recording_when(tmp_path: Path, name: str, then: str = "",
                            **target):
    """A publishing target whose item command records each question, and,
    beside it, whether the planning session had begun and where it ran.

    The side records go to a directory of their own, so the questions
    directory holds only what `questions_asked` reads. `then` runs last, so a
    command that refuses a question has recorded it first. `target` is handed
    to `a_publishing_target` as it stands, for a caller that needs its
    filed-query command to answer or record something of its own.
    """
    recorder = tmp_path / f"recorder-{name}" / "records-and-notes.sh"
    side = tmp_path / f"side-{name}"
    side.mkdir()
    session = a_publishing_target(tmp_path, name,
                                  command=conftest.fake_command(recorder),
                                  **target)
    # The paths are written with forward slashes, as a POSIX shell reads them
    # on every system, and the working directory is recorded by the suite's
    # interpreter, which writes it as the system names it rather than as a
    # POSIX shell on Windows would.
    noting = (
        f'note="{launching.posix_path(side)}/$(basename "$out")"\n'
        f'if [ -e "$L5_STUB_LOG" ]; then echo {BEGAN} > "$note.session"; '
        f'else echo {NOT_YET} > "$note.session"; fi\n'
        f'"{launching.posix_path(sys.executable)}" -c '
        f'"import os; print(os.getcwd())" > "$note.cwd"\n'
    )
    assert recording(recorder.parent, session.questions, name=recorder.name,
                     refs_from=session.planning.remote,
                     then=noting + then) == recorder
    return session, side


def noted(session, side: Path) -> list[dict]:
    """Every question the command was asked, with what was noted beside it."""
    found = []
    for path in sorted(session.questions.iterdir()):
        if path.name.endswith((".key", ".refs")):
            continue
        found.append({
            "document": json.loads(path.read_text(encoding="utf-8")),
            "session": (side / f"{path.name}.session").read_text(encoding="utf-8").strip(),
            "cwd": Path((side / f"{path.name}.cwd").read_text(encoding="utf-8").strip()),
        })
    return found


def planning_worktree_of(session, story_id: str) -> Path:
    config = harness_config.load_config(session.planning.root)
    return worktrees.worktree_path(session.planning.root, config,
                                   story_coordinator.story_branch(config, story_id))


def move_lines(output: str) -> list[str]:
    """The printed lines about the move: those naming the brief's item beside
    the planning token as what the item is, or is moved, to. Read by that
    phrasing rather than by the token as any word, because since story-248 the
    run offer's lines name the story by its brief too, and the planning
    harness's own path carries the word."""
    return [line for line in output.replace("\r", "").splitlines()
            if KEY in line
            and re.search(rf"\b(is|to) {re.escape(PLANNING)}\b", line)]


# --------------------------------------------------------------------------
# The move, end to end
# --------------------------------------------------------------------------


def test_a_brief_driven_session_moves_its_item_to_planning_before_the_session_begins(
        tmp_path: Path, planning_harness: Path):
    """One status-only question onto the brief's key, carrying the reserved
    id, asked from inside the planning worktree before the session had begun —
    and the publish, recorded the same way, was asked after it had."""
    session, side = a_target_recording_when(tmp_path, "moves")
    status, output = plan_session(session, planning_harness, "--brief", KEY)
    assert status == 0, output
    reserved = reserved_in(output)

    asked = noted(session, side)
    moves = [one for one in asked if one["document"].get("status") == PLANNING]
    assert len(moves) == 1, asked
    (move,) = moves
    assert move["document"] == {"key": KEY, "story_id": reserved, "status": PLANNING}
    assert move["session"] == NOT_YET
    assert move["cwd"].resolve() == planning_worktree_of(session, reserved).resolve()

    # The control for "not yet": the publish, noted by the same command, was
    # asked once the session had run.
    published = [one for one in asked if "document" in one["document"]]
    assert len(published) == 1, asked
    assert published[0]["session"] == BEGAN
    assert len(move_lines(output)) == 1, output


def test_a_session_planned_from_request_text_sends_no_planning_move(
        tmp_path: Path, planning_harness: Path):
    """There is no brief, so there is no item to move. The control is the
    brief-driven session above, on a target built the same way."""
    session, side = a_target_recording_when(tmp_path, "from-text")
    status, output = plan_session(
        session, planning_harness, "--workflow", ADDING["name"], "add a thing",
        reply=APPROVES)
    assert status == 0, output
    assert [one for one in noted(session, side)
            if one["document"].get("status") == PLANNING] == []
    assert move_lines(output) == []


def test_a_target_naming_no_item_command_invokes_nothing_and_prints_nothing_for_it(
        tmp_path: Path, planning_harness: Path):
    """The same brief-driven session on a target naming no item-update command
    says nothing about the move, where the target naming one says one line."""
    unnamed = a_publishing_target(tmp_path, "unnamed", command=NAMES_NONE)
    status, output = plan_session(unnamed, planning_harness, "--brief", KEY)
    assert status == 0, output
    assert move_lines(output) == [], output
    assert questions_asked(unnamed.questions) == []

    named = a_publishing_target(tmp_path, "named")
    status, control = plan_session(named, planning_harness, "--brief", KEY)
    assert status == 0, control
    assert len(move_lines(control)) == 1, control


def test_a_move_that_fails_prints_one_line_and_planning_goes_on(
        tmp_path: Path, planning_harness: Path):
    """The command refuses the first question it is asked — the move — and
    answers every other. One line names the item, the story and the reason,
    and the session ends exactly as the one whose move succeeded: the same
    exit status, the plan committed and pushed, and published."""
    said = "the board refused the move"
    refused_once = launching.posix_path(tmp_path / "refused-once")
    session, _ = a_target_recording_when(
        tmp_path, "refused",
        then=(f'if [ ! -e "{refused_once}" ]; then : > "{refused_once}"; '
              f'echo "{said}" >&2; exit 3; fi\n'))
    status, output = plan_session(session, planning_harness, "--brief", KEY)
    reserved = reserved_in(output)

    lines = [line for line in output.replace("\r", "").splitlines() if said in line]
    assert len(lines) == 1, output
    assert KEY in lines[0] and reserved in lines[0], lines[0]

    control, _ = a_target_recording_when(tmp_path, "accepted")
    control_status, control_output = plan_session(control, planning_harness,
                                                  "--brief", KEY)
    assert status == control_status == 0, output + control_output
    assert session.planning.planned_paths() == control.planning.planned_paths()
    assert one_publish(session.questions)["document"]["story_id"] == PLANNED_ID
    assert said not in control_output


def test_a_session_refused_before_its_worktree_sends_no_move(
        tmp_path: Path, planning_harness: Path):
    """An unreachable remote refuses before the reservation and the worktree,
    so no check that can refuse has passed and nothing is sent. The control is
    the brief-driven session above, which got past every check and sent it."""
    session = a_publishing_target(tmp_path, "unreachable")
    (remote,) = session.planning.git("remote").stdout.split()
    gone = tmp_path / "a-remote-that-is-not-there.git"
    assert session.planning.git("remote", "set-url", remote, str(gone)).returncode == 0

    status, output = plan_session(session, planning_harness, "--brief", KEY)

    assert status != 0, output
    assert gone.name in output, output
    assert questions_asked(session.questions) == []
    assert move_lines(output) == []


# --------------------------------------------------------------------------
# One status move for every moment
# --------------------------------------------------------------------------


def test_the_planning_move_and_the_run_s_moves_go_through_one_status_move(
        tmp_path: Path, monkeypatch):
    """The coordinator's status move is replaced by a recorder and the seam by
    something that fails if reached: the planning move and the run's moment
    both arrive at the recorder, with the key and story id each was given,
    and neither reaches the seam another way."""
    seen = []

    def status_move(key, story_id, config, target_root, status):
        seen.append((key, story_id, status))
        return item_update.Published(True, "")

    def reached_the_seam(*args, **kwargs):
        raise AssertionError("the seam was reached around the status move")

    monkeypatch.setattr(story_coordinator, "announce_status_of", status_move)
    monkeypatch.setattr(item_update, "publish", reached_the_seam)
    config = {item_update.COMMAND_KEY: "a-command-nothing-runs"}

    plan_approval.move_to_planning("l5-plan", KEY, "story-001", config, tmp_path)
    story = {"story": {"id": "story-002"}, "brief_key": KEY}
    story_coordinator.announce_item_status(story, config, tmp_path,
                                           item_update.IN_PROGRESS)

    assert seen == [(KEY, "story-001", PLANNING),
                    (KEY, story_coordinator.state_story_id(story),
                     item_update.IN_PROGRESS)]


def test_the_move_prints_one_line_either_way_and_nothing_where_nothing_was_sent(
        tmp_path: Path, monkeypatch, capsys):
    """Driven at the function, with the status move's answer supplied: nothing
    is said where nothing was invoked, and one line each where it succeeded and
    where it did not, the second naming the item, the story and the reason."""
    answers = iter([None, item_update.Published(True, ""),
                    item_update.Published(False, "the reason it gave")])
    monkeypatch.setattr(story_coordinator, "announce_status_of",
                        lambda *args: next(answers))

    plan_approval.move_to_planning("l5-plan", KEY, "story-001", {}, tmp_path)
    assert capsys.readouterr().out == ""

    plan_approval.move_to_planning("l5-plan", KEY, "story-001", {}, tmp_path)
    succeeded = capsys.readouterr().out.splitlines()
    assert len(succeeded) == 1 and KEY in succeeded[0], succeeded

    plan_approval.move_to_planning("l5-plan", KEY, "story-001", {}, tmp_path)
    failed = capsys.readouterr().out.splitlines()
    assert len(failed) == 1, failed
    assert KEY in failed[0] and "story-001" in failed[0]
    assert "the reason it gave" in failed[0]


def test_with_no_key_or_no_command_the_status_move_invokes_nothing(tmp_path: Path):
    """Through the real status move, with a command that records what it is
    asked: no key, and no command, each invoke nothing; a key and a command
    invoke it once."""
    questions = tmp_path / "questions"
    command = recording(tmp_path / "fake", questions)
    configured = {item_update.COMMAND_KEY: conftest.fake_command(command)}

    assert story_coordinator.announce_status_of(
        None, "story-001", configured, tmp_path, PLANNING) is None
    assert story_coordinator.announce_status_of(
        KEY, "story-001", {}, tmp_path, PLANNING) is None
    assert questions_asked(questions) == []

    moved = story_coordinator.announce_status_of(
        KEY, "story-001", configured, tmp_path, PLANNING)
    assert moved is not None and moved.published, moved
    assert [one["document"] for one in questions_asked(questions)] == [
        {"key": KEY, "story_id": "story-001", "status": PLANNING}]


# --------------------------------------------------------------------------
# The token, and the reference script
# --------------------------------------------------------------------------


def test_the_planning_token_is_the_first_of_the_status_tokens():
    assert len(set(item_update.STATUSES)) == len(item_update.STATUSES)


def option_variables(text: str) -> dict[str, tuple[str, str]]:
    """Each token the script maps, with the environment variable its option is
    read from and the option the script falls back to."""
    constants = {match.group("constant"): (match.group("variable"),
                                           match.group("default"))
                 for match in ENVIRONMENT_ASSIGNMENT.finditer(text)}
    return {match.group("token"): constants[match.group("constant")]
            for match in TOKEN_CASE.finditer(text)
            if match.group("constant") in constants}


COPIES = {"the template": TEMPLATE_ITEM, "the installed copy": INSTALLED_ITEM}


@pytest.mark.parametrize("copy", sorted(COPIES))
def test_each_copy_maps_the_planning_token_to_an_option_read_from_the_environment(
        copy: str):
    """Named the way the other tokens' variables are named, with a fallback of
    its own; and both copies read the same variable."""
    mapped = option_variables(COPIES[copy].read_text(encoding="utf-8"))
    assert PLANNING in mapped, mapped
    variable, default = mapped[PLANNING]
    assert default.strip(), mapped[PLANNING]
    for token, (other, _) in mapped.items():
        assert other.replace(token.upper(), PLANNING.upper()) == variable, \
            (token, other, variable)
    template = option_variables(TEMPLATE_ITEM.read_text(encoding="utf-8"))
    assert template[PLANNING][0] == variable


def test_the_mapping_reader_reports_a_copy_that_does_not_map_the_token():
    """The control for the mapping found above: the template with its planning
    case taken out maps every other token and not this one."""
    text = TEMPLATE_ITEM.read_text(encoding="utf-8")
    without = "\n".join(line for line in text.splitlines()
                        if not re.match(rf"^\s*{re.escape(PLANNING)}\)", line))
    assert without != text
    mapped = option_variables(without)
    assert PLANNING not in mapped
    assert set(mapped) == set(option_variables(text)) - {PLANNING}


@needs_jq
@pytest.mark.parametrize("copy", sorted(COPIES))
def test_a_question_carrying_the_planning_token_moves_the_item_to_the_option_configured(
        tmp_path: Path, copy: str):
    """The variable pointed at a column the filed item is not already in, so
    the item landing there is the move rather than where it started."""
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    field = gh_column_key(THIS_TARGETS_STATUS_FIELD)
    before = board_items(ledger)
    started = before[0].get(field) if before else None
    elsewhere = next(option for option in board_status_options(ledger)
                     if option != started)
    variable, _ = option_variables(COPIES[copy].read_text(encoding="utf-8"))[PLANNING]

    result = move_through_the_reference_script(
        tmp_path, environment, key=item, story_id="story-231", status=PLANNING,
        script=COPIES[copy], extra={variable: elsewhere})

    assert result.returncode == 0, result.stderr
    assert board_items(ledger)[0][field] == elsewhere


# --------------------------------------------------------------------------
# No contract text counts the moments
# --------------------------------------------------------------------------


#: The schemas this story touched that describe the moments or the tokens, as
#: paths relative to this repository: the contract an agent and a target are
#: handed.
CONTRACT_TEXTS = (
    "schemas/harness-config.schema.json",
    "schemas/story.schema.json",
    "schemas/planning-record.schema.json",
)

#: A count of the moments or the tokens, in the forms such a count has taken.
COUNTED = re.compile(
    r"(?i)\b(?:two|three|four|five|six|\d+)\s+(?:run-time\s+|status\s+)?"
    r"(?:moments?|statuses|status tokens|tokens)\b"
    r"|\b(?:first|second|third|fourth|fifth)\s+of\s+the\s+(?:two|three|four|five)"
    r"\s+(?:moments?|statuses|tokens)\b"
    r"|\bwhich of the (?:two|three|four|five)\s+(?:moments?|statuses|tokens|was sent)\b")


def the_later_tokens() -> tuple[str, ...]:
    return tuple(token for token in item_update.STATUSES if token != PLANNING)


def paragraphs(text: str) -> list[str]:
    """Blank-line separated paragraphs, a commented blank line counting as
    one, so a script's comment block splits where its prose does."""
    return [part for part in re.split(r"\n\s*#?\s*\n", text) if part.strip()]


def counts_and_omissions(texts: dict[str, str]) -> list[str]:
    """Each text that counts the moments, and each paragraph that lists every
    later moment's token and not the planning move's."""
    found = []
    listed = re.compile(
        rf"\b{re.escape(PLANNING)}\b(?=\s*[,;:)]|\s+(?:when|just|immediately|before|as)\b)")
    for name, text in texts.items():
        for match in COUNTED.finditer(text):
            found.append(f"{name}: counts them: {match.group(0)!r}")
        for paragraph in paragraphs(text):
            if all(re.search(rf"\b{re.escape(token)}\b", paragraph)
                   for token in the_later_tokens()) and not listed.search(paragraph):
                found.append(f"{name}: lists them without {PLANNING}: "
                             f"{paragraph.strip()[:80]!r}")
    return found


def contract_texts() -> dict[str, str]:
    return {name: (REPO_ROOT / name).read_text(encoding="utf-8")
            for name in CONTRACT_TEXTS}


def test_no_contract_text_counts_the_moments_and_each_list_names_the_planning_move():
    assert counts_and_omissions(contract_texts()) == []


def test_the_contract_scan_reports_a_count_and_a_list_without_the_planning_move():
    """The control, over texts composed here rather than recovered from the
    history: a count of the moments, and a list of every later moment that
    leaves the planning move out, are each reported."""
    later = ", ".join(the_later_tokens())
    planted = {
        "counted.txt": "The harness reports at three moments in a story's life.",
        "asked.txt": "Nothing decides anything from which of the three was sent.",
        "omitted.txt": f"The moments are {later}, each sent once.",
        "kept.txt": f"The moments are {PLANNING}, {later}, each sent once.",
    }
    found = counts_and_omissions(planted)
    assert any(entry.startswith("counted.txt: counts them") for entry in found), found
    assert any(entry.startswith("asked.txt: counts them") for entry in found), found
    assert any(entry.startswith("omitted.txt: lists them") for entry in found), found
    assert not any(entry.startswith("kept.txt") for entry in found), found
