"""Independent validation for story-258: `l5-plan <key>` plans the brief the key
names, exactly as `l5-plan --brief <key>` does.

Planning a filed brief used to need `--brief`. A key typed bare -- the way
`l5-run 498` runs a story -- was planned as the literal text "498": the brief
was never fetched, its item never moved to planning and the plan carried no key
back to it. This story makes a request of one argument with no whitespace in it
a brief's key and sends it down the `--brief` path itself. A request of more
than one word is still planned as text and never sent to the tracker; a
one-word request that leads to no brief stops before anything is claimed; and a
first argument that looks like an option `l5-plan` does not have, or a request
holding nothing but whitespace, stops with the usage.

Written from the story's acceptance criteria rather than from the
implementation, and driven through the real `scripts/l5-plan` out of the
harness root `tests/test_workflow_proposal.py` builds, against throwaway
targets, a stub `claude`, and fake filed-query and item-update commands the
sibling modules already write -- so what the tracker was asked, what the
session was handed, what the record and the artifact hold and what the item
command was asked are observations of the script rather than of its source:

  * **the same outcome as `--brief`.** Each form is planned on a target of its
    own, built by one function from the same inputs, and what each did is
    compared whole: the question the filed-query command read, the request the
    session was handed, the workflow it was rendered against, the move to
    planning the item command was asked and whether the session had begun by
    then, the planning record a rejected session leaves, and the key and label
    an approved session's committed artifact carries and its publish names.
    Two targets rather than one because a target planned twice reserves two
    ids; nothing compared carries a target's name or place. Each comparison is
    followed by what the outcome is, so two forms agreeing on nothing cannot
    pass it.

  * **text stays text.** A request of more than one word, as one quoted
    argument and as several, the key among them, is planned as text: the
    command is not asked, the record holds no key and no move is sent.

  * **refusals.** Every way the fetch can fail, driven through the
    `refusal_output` the `--brief` refusals are driven through, for the word
    alone; and the usage refusals, with the usage read from the script's own
    docstring rather than typed here.

Every absence asserted here sits beside a presence the same reading reports:

  * "the command was not asked, no move was sent and the record holds no key"
    for a request of more than one word sits beside the one-word request on a
    target built the same way, which asks it once, sends one move and records
    the canonical key;
  * "a request of more than one word with no terminal and no `--workflow`
    invoked nothing and asked nothing" sits beside the one-word request on the
    same target, which asks the command and reaches a session;
  * "a refused one-word request reserved no id, created no worktree and
    invoked no session" sits beside a one-word request on a target whose
    command answers, which reserves an id, keeps a worktree and invokes a
    session;
  * "a usage refusal asked the command nothing, reserved no id, created no
    worktree and invoked no session" sits beside a one-word request on the same
    target afterwards, which asks it, reserves, keeps a worktree and invokes.

The invoking checkout's own stories directory, tree, status and head are
compared as well, as `refusal_output` compares them, but no control here shows
them changing, since the session runs in a worktree outside that checkout; what
a session writes or commits shows in the worktree list or on the remote.

The key is `tests/test_plan_from_a_brief.py`'s, a web address and one word; the
canonical key and label are `tests/test_a_fetched_brief_names_its_canonical_key_and_label.py`'s;
the planning token is read off `item_update`. Nothing here invokes a model,
reaches a network or touches a tracker.
"""
from __future__ import annotations

import ast
import dataclasses
import re
import uuid
from pathlib import Path

import pytest

import brief_fetch
import harness_config
import item_update
import plan_approval

from test_a_brief_moves_to_planning_when_planning_starts import (
    NOT_YET,
    a_target_recording_when,
    noted,
    reserved_in,
)
from test_a_fetched_brief_names_its_canonical_key_and_label import (
    CANONICAL,
    LABEL,
    answer_naming,
    recorded_on,
)
from test_a_planned_story_is_published_onto_its_item import (
    committed_artifact,
    plan_session,
    publishes_asked,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import REJECTS
from test_plan_commit import Planning, kept_worktree_in, remote_refs, writes
from test_plan_from_a_brief import (
    KEY,
    a_brief,
    answering_command,
    asking,
    questions_put_to,
    refusal_output,
    refusing_targets,
    request_given,
    stories,
)
from test_workflow_proposal import (  # noqa: F401 - the fixture, used by name
    ADDING,
    APPROVES,
    CONFIRMS,
    PLANNED_ID,
    PRESERVING,
    invocations,
    plan_on_a_terminal,
    plan_without_a_terminal,
    planned,
    planning_harness,
    relative_artifact,
    rendered_against,
)

PLANNING = item_update.PLANNING

#: The two ways of naming one brief, each as the arguments `l5-plan` is given.
FORMS = {"by-brief": ("--brief", KEY), "bare": (KEY,)}

#: Requests of more than one word, the key among their words, so what keeps
#: them from the tracker is how many words they are rather than what the words
#: are. Each is keyed by a name that is also a target's name.
MORE_THAN_ONE_WORD = {
    "one-quoted-argument": (f"{KEY} is broken",),
    "several-arguments": (KEY, "is", "broken"),
}

#: Words a developer types meaning an option `l5-plan` does not have: asking
#: for help, a mistyped option, and an option written with its value joined to
#: it. Each is used only where the script's usage mentions no such word, so a
#: later option of that name changes what is checked rather than reddening it.
LOOKS_LIKE_AN_OPTION = ("--help", "-h", "--worklfow", "--brief=17")


# --------------------------------------------------------------------------
# What a session did, and what a refused one could have touched
# --------------------------------------------------------------------------


def a_session(tmp_path: Path, harness: Path, name: str, *request: str,
              reply: bytes, artifacts=None, arrange=None):
    """One planning session on a terminal, and what it was observed to do.

    The target's filed-query command answers a canonical key, a label and the
    brief, and records each question it is asked; its item command records
    each question and whether the planning session had begun when it was
    asked. Returned with the target and what was printed, so a caller can read
    what only its own outcome leaves behind.

    `artifacts` is what the stub session writes, as `plan_session` takes it,
    for a caller planning under a workflow other than the brief's. `arrange`
    is called with the target before it plans, for a caller whose target needs
    something this one does not build -- a branch to plan from, say.
    """
    asked = tmp_path / f"asked-{name}"
    session, side = a_target_recording_when(
        tmp_path, name, answer=answer_naming(brief=a_brief()), asked=asked)
    if arrange is not None:
        arrange(session.planning)
    status, output = plan_session(session, harness, *request, reply=reply,
                                  artifacts=artifacts)
    made = invocations(session.planning)
    seen = {
        "status": status,
        "asked": questions_put_to(asked),
        "invoked": len(made),
        "rendered": [workflow["name"] for workflow in (ADDING, PRESERVING)
                     if made and rendered_against(made[-1], workflow)],
        "handed": [request_given(one) for one in made],
        "moved": [(one["document"], one["session"])
                  for one in noted(session, side)
                  if PLANNING in one["document"].values()],
    }
    return seen, session, output


def asked_about(questions: list[dict]) -> list[list]:
    """What each question carried, without naming the field it carried it in."""
    return [list(question.values()) for question in questions]


def what_it_could_touch(planning: Planning, asked: Path | None = None) -> dict:
    """Everything an invocation refused before the fetch could have changed.

    The remote's refs are where a reservation lands and the worktree list is
    where a planning worktree appears, which the working tree and the head of
    the target's own checkout never show: planning happens in a worktree
    outside it.
    """
    touched = {
        "reserved": remote_refs(planning.remote),
        "worktrees": planning.git("worktree", "list", "--porcelain").stdout,
        "invoked": invocations(planning),
        "stories": stories(planning),
        "tree": planning.tree(),
        "status": planning.status(),
        "head": planning.head(),
    }
    if asked is not None:
        touched["asked"] = questions_put_to(asked)
    return touched


def a_one_word_request_that_gets_past_the_fetch(
        planning: Planning, harness: Path, *after: str,
        reply: bytes = CONFIRMS + REJECTS.encode()) -> tuple[int, str]:
    """The control the refusals here need: a one-word request whose fetch
    answers, rejected at the approval so its worktree and its claim are kept
    and can be seen.

    `after` is written after the word, and `reply` answers what that line is
    asked: by default Enter at the brief's workflow, then the rejection.
    """
    return plan_on_a_terminal(
        planning, harness, KEY, *after, reply=reply,
        L5_STUB_WRITE=writes((relative_artifact(), planned(ADDING["name"]))))


def reason_the_fetch_gives(planning: Planning, harness: Path, key: str) -> str:
    """Why the fetch refuses `key` on that target, asked of the fetch itself
    exactly as `l5-plan` asks it, so the reason is not typed here."""
    fetched = brief_fetch.fetch(key, harness_config.load_config(planning.root),
                                planning.root, harness)
    assert not fetched.fetched and fetched.reason, fetched
    return fetched.reason


# ==========================================================================
# 1. A one-word request reaches what --brief reaches
# ==========================================================================


def test_a_one_word_request_is_fetched_moved_recorded_and_handed_as_brief_s_is(
        tmp_path, planning_harness):
    """Both forms planned on a terminal, the brief's workflow confirmed with
    Enter and the plan rejected, so the planning worktree and the record in it
    are kept and can be read."""
    done = {}
    for form, request in FORMS.items():
        seen, _, output = a_session(tmp_path, planning_harness, form, *request,
                                    reply=CONFIRMS + REJECTS.encode())
        record = plan_approval.read_planning_record(kept_worktree_in(output))
        # Since story-268 each session records an id of its own, generated
        # fresh, so the two forms' records agree in everything but that.
        uuid.UUID(record.session_id)
        seen["record"] = dataclasses.replace(record, session_id="")
        seen["reserved"] = reserved_in(output)
        done[form] = seen

    assert done["bare"] == done["by-brief"]

    bare = done["bare"]
    assert bare["status"] != 0
    # Asked about the key as typed, and once.
    assert asked_about(bare["asked"]) == [[KEY]]
    # One invocation, the session, rendered against the brief's workflow: the
    # confirmation took Enter and no selector was invoked before it.
    assert bare["invoked"] == 1
    assert bare["rendered"] == [ADDING["name"]]
    assert brief_fetch.render(a_brief(), CANONICAL) in bare["handed"][0]
    # Moved to planning under the canonical key with the reserved id, before
    # the session had begun.
    assert [(set(document.values()), began) for document, began in bare["moved"]] \
        == [({CANONICAL, bare["reserved"], PLANNING}, NOT_YET)]
    record = bare["record"]
    assert record.present and record.problems == (), record
    assert record.workflow == ADDING["name"]
    assert (record.brief_key, record.brief_label) == (CANONICAL, LABEL)


def test_a_one_word_request_s_approved_plan_carries_and_publishes_what_brief_s_does(
        tmp_path, planning_harness):
    """Both forms planned on a terminal and approved: the committed artifact
    carries the canonical key and label the command answered, and the publish
    goes onto the item under that key."""
    done = {}
    for form, request in FORMS.items():
        seen, session, output = a_session(
            tmp_path, planning_harness, form, *request,
            reply=CONFIRMS + APPROVES)
        seen["artifact"] = recorded_on(
            committed_artifact(session.planning, PLANNED_ID))
        seen["published to"] = [one["environment_key"]
                                for one in publishes_asked(session.questions)]
        seen["reserved"] = reserved_in(output)
        done[form] = seen

    assert done["bare"] == done["by-brief"]

    bare = done["bare"]
    assert bare["status"] == 0
    assert asked_about(bare["asked"]) == [[KEY]]
    assert bare["artifact"] == (CANONICAL, LABEL)
    assert bare["published to"] == [CANONICAL]
    assert [(set(document.values()), began) for document, began in bare["moved"]] \
        == [({CANONICAL, bare["reserved"], PLANNING}, NOT_YET)]


@pytest.mark.parametrize("explicit", [None, PRESERVING],
                         ids=["the brief's workflow", "an explicit --workflow"])
def test_without_a_terminal_a_one_word_request_is_planned_under_the_workflow_brief_s_is(
        explicit, tmp_path, planning_harness):
    """With no terminal to confirm at, the brief's workflow is taken without
    asking; with --workflow, that one is planned under and both are named --
    for the one-word request exactly as for --brief."""
    leading = () if explicit is None else ("--workflow", explicit["name"])
    done = {}
    for form, request in FORMS.items():
        planning = asking(tmp_path, form, answering_command(
            tmp_path / f"command-{form}", {"brief": a_brief()}))
        result = plan_without_a_terminal(planning, planning_harness,
                                         *leading, *request)
        made = invocations(planning)
        done[form] = {
            "invoked": len(made),
            "rendered": [workflow["name"] for workflow in (ADDING, PRESERVING)
                         if made and rendered_against(made[0], workflow)],
            "handed": [request_given(one) for one in made],
            "named": [workflow["name"] for workflow in (ADDING, PRESERVING)
                      if workflow["name"] in result.stdout],
        }

    assert done["bare"] == done["by-brief"]

    bare = done["bare"]
    planned_under = ADDING if explicit is None else explicit
    assert bare["invoked"] == 1
    assert bare["rendered"] == [planned_under["name"]]
    assert brief_fetch.render(a_brief(), KEY) in bare["handed"][0]
    assert planned_under["name"] in bare["named"]
    # The brief's own workflow is named whether or not it is the one planned
    # under: as the reason, or as the one --workflow overrode.
    assert ADDING["name"] in bare["named"]


# ==========================================================================
# 2. A request of more than one word is planned as text
# ==========================================================================


def test_a_request_of_more_than_one_word_is_planned_as_text_and_never_asked(
        tmp_path, planning_harness):
    """As one quoted argument and as several, each carrying the key among its
    words: the session is handed the text, the command is not asked, no move
    is sent and the record holds no key. Rejected at the approval, so the
    record can be read.

    Its control is the last half: the key alone, on a target built the same
    way and given the same --workflow, asks the command once, sends one move
    and records the canonical key -- so each absence above is the request's
    length rather than a reading that finds nothing anywhere.
    """
    for name, words in MORE_THAN_ONE_WORD.items():
        seen, _, output = a_session(tmp_path, planning_harness, name,
                                    "--workflow", ADDING["name"], *words,
                                    reply=REJECTS.encode())
        record = plan_approval.read_planning_record(kept_worktree_in(output))
        assert seen["asked"] == [], name
        assert seen["invoked"] == 1, (name, output)
        assert " ".join(words) in seen["handed"][0], name
        assert seen["moved"] == [], name
        assert record.present and record.problems == (), (name, record)
        assert record.brief_key is None, (name, record)

    seen, _, output = a_session(tmp_path, planning_harness, "one-word",
                                "--workflow", ADDING["name"], KEY,
                                reply=REJECTS.encode())
    record = plan_approval.read_planning_record(kept_worktree_in(output))
    assert asked_about(seen["asked"]) == [[KEY]], output
    assert len(seen["moved"]) == 1, output
    assert record.brief_key == CANONICAL, record


def test_with_no_terminal_and_no_workflow_more_than_one_word_is_refused_as_before(
        tmp_path, planning_harness):
    """Refused by the refusal that names the workflows the harness defines and
    asks for one, the same however the words were given, with nothing invoked
    and the command never asked.

    Its control is the last half: the key alone on the same target is asked of
    the command and reaches a session, the brief's workflow taken without
    asking.
    """
    asked = tmp_path / "asked"
    planning = asking(tmp_path, "headless", answering_command(
        tmp_path / "headless-command", {"brief": a_brief()},
        recording_to=asked))

    said = []
    for name, words in MORE_THAN_ONE_WORD.items():
        refused = plan_without_a_terminal(planning, planning_harness, *words)
        assert refused.returncode != 0, (name, refused.stdout)
        assert invocations(planning) == [], name
        assert questions_put_to(asked) == [], name
        said.append(refused.stderr)
    assert len(set(said)) == 1, said
    for workflow in (ADDING, PRESERVING):
        assert workflow["name"] in said[0], said[0]

    result = plan_without_a_terminal(planning, planning_harness, KEY)
    assert asked_about(questions_put_to(asked)) == [[KEY]]
    assert len(invocations(planning)) == 1, result.stdout + result.stderr


# ==========================================================================
# 3. A one-word request that leads to no brief is refused
# ==========================================================================


def test_a_one_word_request_whose_fetch_yields_no_brief_is_refused_before_anything_is_claimed(
        tmp_path, planning_harness):
    """Every way of failing the --brief refusals are driven through, for the
    word alone and with --workflow given, so a refusal that fell back to
    planning the word as text would reach a session here rather than stop at a
    missing terminal.

    Each refusal names the word, carries the fetch's own reason, says how to
    give the request as text, and is worded as the bare form's own rather than
    as the --brief refusal of the same way, whose guidance is about a --brief
    the developer did not type. The ways are worded apart from one another.

    Its control is the last part: a one-word request on a target whose command
    answers reserves an id, keeps a worktree and invokes a session -- so the
    untouched remote, worktree list and session log above are the refusal's
    doing rather than readings that could not have changed.
    """
    said = {}
    for way, (planning, key) in refusing_targets(tmp_path).items():
        if not key.strip():
            # A blank key cannot be typed as a one-word request: as the whole
            # request it is a blank one, which the usage refusal below answers
            # before anything is fetched.
            continue
        before = what_it_could_touch(planning)
        bare = refusal_output(planning, planning_harness,
                              "--workflow", ADDING["name"], key)
        by_brief = refusal_output(planning, planning_harness,
                                  "--workflow", ADDING["name"], "--brief", key)
        assert what_it_could_touch(planning) == before, way

        assert key in bare, (way, bare)
        assert reason_the_fetch_gives(planning, planning_harness, key) in bare, \
            (way, bare)
        assert re.search(r"(?i)as text", bare), (way, bare)
        assert bare != by_brief, (way, bare)
        said[way] = bare

    assert said
    assert len(set(said.values())) == len(said), sorted(said)

    control = asking(tmp_path, "fetches", answering_command(
        tmp_path / "fetches-command", {"brief": a_brief()}))
    before = what_it_could_touch(control)
    _, output = a_one_word_request_that_gets_past_the_fetch(control,
                                                            planning_harness)
    after = what_it_could_touch(control)
    for seen in ("reserved", "worktrees", "invoked"):
        assert after[seen] != before[seen], (seen, output)


# ==========================================================================
# 4. An unknown option and a blank request stop with the usage
# ==========================================================================


def usage_of(harness: Path) -> str:
    """What `l5-plan` prints as its usage: the docstring of the script the
    test runs, read as Python reads it."""
    source = (harness / "scripts" / "l5-plan").read_text(encoding="utf-8")
    return ast.get_docstring(ast.parse(source), clean=False).strip()


def options_the_usage_does_not_mention(usage: str) -> list[str]:
    """The words of `LOOKS_LIKE_AN_OPTION` the usage mentions nowhere, so a
    later option of one of those names changes what is checked rather than
    reddening it."""
    mentioned = set(re.findall(r"(?<![\w-])-{1,2}[A-Za-z][\w=-]*", usage))
    unknown = [word for word in LOOKS_LIKE_AN_OPTION if word not in mentioned]
    assert unknown, mentioned
    return unknown


def refused_with_the_usage(usage: str) -> dict[str, tuple[str, ...]]:
    """Each invocation the usage refusal answers, as the arguments it is run
    with: a word that looks like an option the usage does not mention -- as
    the whole request, ahead of a value and a key the way a mistyped option is
    typed, and after an option the script has -- and a request holding nothing
    but whitespace."""
    unknown = options_the_usage_does_not_mention(usage)
    cases = {}
    for word in unknown:
        cases[f"{word} as the whole request"] = (word,)
        cases[f"{word} ahead of a value and a key"] = (word, ADDING["name"], KEY)
        cases[f"{word} after --workflow"] = ("--workflow", ADDING["name"],
                                             word, KEY)
    cases.update({
        "an empty request": ("",),
        "a request of whitespace": (" \t ",),
        "several words of nothing": ("", " "),
        "nothing but whitespace after --workflow": ("--workflow",
                                                    ADDING["name"], "  "),
    })
    return cases


def test_an_unknown_option_and_a_blank_request_are_refused_with_the_usage_before_anything_is_fetched(
        tmp_path, planning_harness):
    """Each stops with the usage, and asks the command nothing, reserves no
    id, creates no worktree and invokes no session.

    Its control is the last part: a one-word request on the same target
    afterwards asks the command, reserves an id, keeps a worktree and invokes a
    session, and is not answered with the usage -- so the unasked command and
    the untouched remote, worktree list and session log above are the
    refusals' doing.
    """
    usage = usage_of(planning_harness)
    asked = tmp_path / "asked"
    planning = asking(tmp_path, "usage", answering_command(
        tmp_path / "usage-command", {"brief": a_brief()}, recording_to=asked))
    before = what_it_could_touch(planning, asked)

    for case, args in refused_with_the_usage(usage).items():
        result = plan_without_a_terminal(planning, planning_harness, *args)
        assert result.returncode != 0, (case, result.stdout)
        assert usage in result.stderr, (case, result.stderr)
        assert what_it_could_touch(planning, asked) == before, case

    _, output = a_one_word_request_that_gets_past_the_fetch(planning,
                                                            planning_harness)
    after = what_it_could_touch(planning, asked)
    assert usage not in output.replace("\r", "")
    assert asked_about(after["asked"]) == [[KEY]], output
    for seen in ("reserved", "worktrees", "invoked"):
        assert after[seen] != before[seen], (seen, output)
