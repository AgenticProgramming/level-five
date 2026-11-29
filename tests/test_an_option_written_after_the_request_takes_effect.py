"""Independent validation for story-273: an `l5-plan` option written after the
brief's key or the request takes effect exactly as it does written ahead of it.

`l5-run` reads its options wherever they stand, so `l5-run 498 --base X` works.
`l5-plan` read its options only at the front of the line, so `l5-plan 498 --base
X` was planned as the literal text "498 --base X": the brief was never fetched,
its item never moved to planning, and the base was lost with it. Since this
story, where the request is one argument -- a brief's key, or a request quoted
as one argument, or after `--resume` the key or `--story` and its number -- and
the argument after it begins with a dash, every argument after the request is
read as `l5-plan`'s options, and one that is none of them stops with the usage.
A request typed as several words whose second word does not begin with a dash
is still planned whole as text.

Written from the story's acceptance criteria rather than from the
implementation, and driven through the real `scripts/l5-plan` against
throwaway targets, a stub `claude`, and the fake filed-query and item-update
commands the sibling planning modules already build -- so what the tracker was
asked, what the session was handed and rendered against, what the planning
record holds and what the item command was asked are observations of the
script rather than of its source:

  * **the same outcome either side of the key.** Like-built targets plan the
    brief with the option ahead of the key, after it, and after `--brief`'s
    key, which read options after it before this story; what each did is
    compared whole, with and without a terminal, and each comparison is
    followed by what the outcome is, so forms agreeing on nothing cannot pass
    it: the key the command was asked about, the brief the session was handed,
    the workflow it was rendered against, the move to planning and whether the
    session had begun by then, the canonical key and the base the planning
    record holds, and the commit the planning worktree was cut at.
  * **a quoted request** takes options after it the same way and is never
    asked of the command; **a request of several words** whose second word
    does not begin with a dash is planned whole as text, the options among its
    words included, and with no terminal is refused as it always was.
  * **`--resume`** takes `--base` after the key or after `--story` and its
    number, and may itself follow the key; `--brief` or `--workflow` written
    after the story's name is refused beside it exactly as ahead of it.
  * **refusals.** An argument after the request that is none of the options,
    and an option there given no value, stop with the usage, read from the
    script's own docstring; a brief written after the key or a quoted request
    is refused as a brief beside request text; and a key followed by options
    whose fetch yields no brief is refused naming the word, the fetch's own
    reason and how to have the whole line planned as text, worded apart from
    the word given alone and from `--brief`.

The option names are read off the script that declares them and `--story` off
`brief_key`; the workflows are the built harness root's, the key, the
canonical key and the usage are the sibling modules' and the script's. Nothing
here is a typed copy of a declared value.

Every absence asserted here sits beside a presence the same reading reports:

  * "the command was not asked and no move was sent" of a quoted request
    beside the key followed by the same options on a like-built target, which
    asks it once and sends one move;
  * "the command was not asked, no move was sent, the record names no key and
    no base, and the worktree was cut from the default branch" of a request of
    several words naming `--base` among them beside the same line without its
    second word, which asks, moves, records the key and the base, and is cut
    from that base;
  * "a request of several words with no terminal invoked nothing and asked
    nothing" beside the key followed by an option on the same target, which
    asks it and reaches a session;
  * "a refusal reserved no id, created no worktree, invoked no session and
    asked nothing" beside a key followed by an option on the same target, or on
    a like-built one whose command answers, which does each of those;
  * "a refusal beside `--resume` left the kept session as it was" beside the
    same kept session gone back to with nothing wrong, which starts a session.

Nothing here invokes a model, reaches a network or touches a tracker.
"""
from __future__ import annotations

import dataclasses
import re
import subprocess
import uuid
from pathlib import Path

import pytest

import brief_fetch
import brief_key as brief_key_field
import item_update
import launching
import plan_approval
import plan_run_offer
import story_ids

import conftest
from test_a_brief_moves_to_planning_when_planning_starts import (
    NOT_YET,
    reserved_in,
)
from test_a_fetched_brief_names_its_canonical_key_and_label import (
    CANONICAL,
    LABEL,
)
from test_a_one_word_request_plans_the_brief_it_names import (
    MORE_THAN_ONE_WORD,
    a_one_word_request_that_gets_past_the_fetch,
    a_session,
    asked_about,
    options_the_usage_does_not_mention,
    reason_the_fetch_gives,
    usage_of,
    what_it_could_touch,
)
from test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to import (
    KEEPS,
    a_brief_target,
    assert_kept,
    kept_state,
    plan,
    resumed_arguments,
    the_draft,
    the_way_back,
    the_worktree,
    times_asked,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    next_reserved_id,
)
from test_plan_commit import PLANNED_WORKFLOW, Planning, kept_worktree_in, writes
from test_plan_from_a_brief import (
    KEY,
    a_brief,
    answering_command,
    asking,
    questions_put_to,
    refusal_output,
    refusing_targets,
    request_given,
)
from test_planning_declares_how_hard_it_thinks import arguments_of
from test_workflow_proposal import (  # noqa: F401 - the fixture, used by name
    ADDING,
    CONFIRMS,
    DEFAULT_BRANCH,
    PRESERVING,
    REJECTS,
    invocations,
    plan_without_a_terminal,
    planned,
    planning_harness,
    relative_artifact,
    rendered_against,
)

#: The script whose options these are, as a module, so each option's name is
#: read where the script declares it. Each value-taking option is found by the
#: field of the script's options it sets; --resume takes no value and is
#: declared beside them; --story is the one `brief_key` declares.
L5_PLAN = conftest.load_script("l5-plan", name="l5_plan_options_for_story_273")
OPTION_SETTING = {field: option for option, field in L5_PLAN.VALUE_OPTIONS.items()}
BASE_OPTION = OPTION_SETTING["base"]
WORKFLOW_OPTION = OPTION_SETTING["workflow"]
BRIEF_OPTION = OPTION_SETTING["brief"]
RESUME_OPTION = L5_PLAN.RESUME_OPTION
STORY_OPTION = brief_key_field.STORY_OPTION

PLANNING = item_update.PLANNING

#: A request quoted as one argument: whitespace in it and no dash anywhere, so
#: what makes it text is that it is one argument holding whitespace.
TEXT = "add a reader for the new format"

#: A brief's key other than `KEY`, and not holding it, for a brief written
#: after a request.
ANOTHER_KEY = "https://tracker.invalid/issues/18"

#: A branch beside the default one to plan from, and a file only it carries.
ELSEWHERE = "elsewhere"
ONLY_ELSEWHERE = "only-on-the-other-branch.txt"

#: A story number --resume --story is given where nothing is kept, so only the
#: usage refusal can answer it.
A_STORY_NUMBER = "239"


# --------------------------------------------------------------------------
# A branch to plan from, and what a rejected session leaves to read
# --------------------------------------------------------------------------


def a_branch_to_plan_from(planning: Planning) -> None:
    """Give the target a branch beside its default one, a commit ahead of it
    carrying a file nothing else has, and push it -- so a worktree cut from
    that branch is told from one cut from the default by the commit it stands
    on. The default branch is checked out again afterwards, level with its
    remote, as every planning target here stands."""
    (remote,) = planning.git("remote").stdout.split()
    assert planning.git("checkout", "-q", "-b", ELSEWHERE).returncode == 0
    (planning.root / ONLY_ELSEWHERE).write_text("planned from here\n",
                                                encoding="utf-8")
    conftest.commit_setup(planning.root, "a commit only the other branch has")
    pushed = planning.git("push", "-q", remote, ELSEWHERE)
    assert pushed.returncode == 0, pushed.stderr
    assert planning.git("checkout", "-q", DEFAULT_BRANCH).returncode == 0
    assert planning.status() == ""
    assert tip_of(planning, ELSEWHERE) != tip_of(planning, DEFAULT_BRANCH)


def tip_of(planning: Planning, branch: str) -> str:
    return planning.git("rev-parse", branch).stdout.strip()


def standing_at(worktree: Path) -> str:
    """The commit a planning worktree stands at. A rejected session commits
    nothing there, so it is the commit the worktree was cut at."""
    return subprocess.run(["git", "-C", str(worktree), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()


def planned_and_rejected(tmp_path: Path, harness: Path, name: str,
                         *request: str, reply: bytes,
                         planned_under: dict = ADDING) -> dict:
    """One session on a terminal in a target carrying the other branch, its
    plan rejected so the planning worktree and the record in it are kept, and
    what it was observed to do.

    What `a_session` observes, with the planning record -- its session id,
    generated fresh for every session, checked and set aside so like-built
    targets' records can be compared -- the id reserved, and which branch's tip
    the worktree was cut at. The stub writes a plan naming `planned_under`, the
    workflow the session is expected to be rendered against, so the plan
    reaches the approval and is rejected there.
    """
    seen, session, output = a_session(
        tmp_path, harness, name, *request, reply=reply,
        artifacts=((relative_artifact(), planned(planned_under["name"])),),
        arrange=a_branch_to_plan_from)
    worktree = kept_worktree_in(output)
    record = plan_approval.read_planning_record(worktree)
    uuid.UUID(record.session_id)
    seen["record"] = dataclasses.replace(record, session_id="")
    seen["reserved"] = reserved_in(output)
    seen["cut at"] = [branch for branch in (DEFAULT_BRANCH, ELSEWHERE)
                      if standing_at(worktree) == tip_of(session.planning, branch)]
    return seen


def moved_to_planning(seen: dict) -> list:
    """The moves to planning a session sent, each as what it carried and
    whether the session had begun when it was sent."""
    return [(set(document.values()), began) for document, began in seen["moved"]]


# ==========================================================================
# 1. An option after a brief's key reaches what it reaches ahead of it
# ==========================================================================


#: Each option compared: the arguments it is written as, what the terminal is
#: told, and the workflow the session is planned under. --base keeps the
#: brief's workflow, which Enter confirms; --workflow names the other one,
#: which nothing is asked to confirm.
OPTIONS_COMPARED = {
    "base": ((BASE_OPTION, ELSEWHERE), CONFIRMS + REJECTS, ADDING),
    "workflow": ((WORKFLOW_OPTION, PRESERVING["name"]), REJECTS, PRESERVING),
}


@pytest.mark.parametrize("option", sorted(OPTIONS_COMPARED))
def test_an_option_after_a_brief_s_key_reaches_what_it_reaches_ahead_of_it(
        option, tmp_path, planning_harness):
    """Like-built targets, one per form: the option ahead of the key, after
    it, and after --brief's key. Two targets rather than one because a target
    planned twice reserves two ids; nothing compared carries a target's name
    or place."""
    written, reply, planned_under = OPTIONS_COMPARED[option]
    forms = {
        "ahead": (*written, KEY),
        "after": (KEY, *written),
        "after-brief": (BRIEF_OPTION, KEY, *written),
    }
    done = {form: planned_and_rejected(tmp_path, planning_harness,
                                       f"{option}-{form}", *request,
                                       reply=reply, planned_under=planned_under)
            for form, request in forms.items()}

    assert done["after"] == done["ahead"]
    assert done["after"] == done["after-brief"]

    after = done["after"]
    assert after["status"] != 0
    # Asked about the key as typed, and once.
    assert asked_about(after["asked"]) == [[KEY]]
    # One invocation, the session, handed the brief as the fetch renders it
    # and rendered against the workflow the option left it under.
    assert after["invoked"] == 1
    assert after["rendered"] == [planned_under["name"]]
    assert brief_fetch.render(a_brief(), CANONICAL) in after["handed"][0]
    # Moved to planning under the canonical key with the reserved id, before
    # the session had begun.
    assert moved_to_planning(after) \
        == [({CANONICAL, after["reserved"], PLANNING}, NOT_YET)]
    record = after["record"]
    assert record.present and record.problems == (), record
    assert (record.brief_key, record.brief_label) == (CANONICAL, LABEL)
    assert record.workflow == planned_under["name"]
    # Cut from the base named, which the record holds; with no base named,
    # from the default branch, and the record names none.
    stated = ELSEWHERE if BASE_OPTION in written else None
    assert record.base == (stated or "")
    assert after["cut at"] == [stated or DEFAULT_BRANCH]


def test_with_no_terminal_a_key_followed_by_workflow_is_planned_under_it_as_with_workflow_ahead(
        tmp_path, planning_harness):
    """Not refused for want of --workflow, which was given: the session is
    planned under the workflow named, and both it and the brief's own are
    named -- after the key exactly as ahead of it and after --brief's key."""
    named = (WORKFLOW_OPTION, PRESERVING["name"])
    forms = {
        "ahead": (*named, KEY),
        "after": (KEY, *named),
        "after-brief": (BRIEF_OPTION, KEY, *named),
    }
    done = {}
    for form, request in forms.items():
        planning = asking(tmp_path, f"headless-{form}", answering_command(
            tmp_path / f"headless-{form}-command", {"brief": a_brief()}))
        result = plan_without_a_terminal(planning, planning_harness, *request)
        made = invocations(planning)
        done[form] = {
            "invoked": len(made),
            "rendered": [workflow["name"] for workflow in (ADDING, PRESERVING)
                         if made and rendered_against(made[0], workflow)],
            "handed": [request_given(one) for one in made],
            "named": [workflow["name"] for workflow in (ADDING, PRESERVING)
                      if workflow["name"] in result.stdout],
        }

    assert done["after"] == done["ahead"]
    assert done["after"] == done["after-brief"]

    after = done["after"]
    assert after["invoked"] == 1
    assert after["rendered"] == [PRESERVING["name"]]
    assert brief_fetch.render(a_brief(), KEY) in after["handed"][0]
    assert after["named"] == [ADDING["name"], PRESERVING["name"]]


# ==========================================================================
# 2. A quoted request takes options after it; several words stay text
# ==========================================================================


def test_a_request_quoted_as_one_argument_takes_options_after_it_and_is_planned_as_that_text(
        tmp_path, planning_harness):
    """The options ahead of the request, after it, and on either side of it:
    each plans the text with the base and the workflow in effect, and never
    asks the command.

    Its control is the last part: the key followed by the same options on a
    like-built target asks the command once, sends one move and records the
    key -- so the unasked command, the move not sent and the record naming no
    key are the request being text rather than readings that find nothing
    anywhere.
    """
    options = (WORKFLOW_OPTION, PRESERVING["name"], BASE_OPTION, ELSEWHERE)
    forms = {
        "ahead": (*options, TEXT),
        "after": (TEXT, *options),
        "either-side": (*options[:2], TEXT, *options[2:]),
    }
    done = {form: planned_and_rejected(tmp_path, planning_harness,
                                       f"quoted-{form}", *request,
                                       reply=REJECTS, planned_under=PRESERVING)
            for form, request in forms.items()}

    assert done["after"] == done["ahead"]
    assert done["after"] == done["either-side"]

    after = done["after"]
    assert after["asked"] == []
    assert after["invoked"] == 1
    assert after["handed"][0].endswith(TEXT), after["handed"]
    assert after["rendered"] == [PRESERVING["name"]]
    assert after["moved"] == []
    record = after["record"]
    assert record.present and record.problems == (), record
    assert record.brief_key is None
    assert record.workflow == PRESERVING["name"]
    assert record.base == ELSEWHERE
    assert after["cut at"] == [ELSEWHERE]

    key = planned_and_rejected(tmp_path, planning_harness, "quoted-control",
                               KEY, *options, reply=REJECTS,
                               planned_under=PRESERVING)
    assert asked_about(key["asked"]) == [[KEY]]
    assert len(key["moved"]) == 1, key["moved"]
    assert key["record"].brief_key == CANONICAL


#: A request of several words naming --base among them: its second word does
#: not begin with a dash, so nothing about the line says which of its words
#: were meant as options.
SEVERAL_WORDS = (KEY, "on", BASE_OPTION, ELSEWHERE)


def test_a_request_of_several_words_whose_second_does_not_begin_with_a_dash_is_planned_whole_as_text(
        tmp_path, planning_harness):
    """Given --workflow ahead of it, so it plans: the session is handed every
    word, the command is not asked, no move is sent, the record holds no key
    and no base, and the worktree is cut from the default branch.

    Its control is the last part: the same line without its second word, on a
    like-built target, asks the command once, sends one move, records the
    canonical key and the base, and is cut from that base -- so each absence
    above is the line's second word rather than a reading that could not have
    found anything.
    """
    leading = (WORKFLOW_OPTION, ADDING["name"])
    text = planned_and_rejected(tmp_path, planning_harness, "several-words",
                                *leading, *SEVERAL_WORDS, reply=REJECTS)
    assert text["asked"] == []
    assert text["invoked"] == 1
    assert text["handed"][0].endswith(" ".join(SEVERAL_WORDS)), text["handed"]
    assert text["rendered"] == [ADDING["name"]]
    assert text["moved"] == []
    record = text["record"]
    assert record.present and record.problems == (), record
    assert record.brief_key is None
    assert record.base == ""
    assert text["cut at"] == [DEFAULT_BRANCH]

    without_its_second_word = (SEVERAL_WORDS[0], *SEVERAL_WORDS[2:])
    key = planned_and_rejected(tmp_path, planning_harness, "several-control",
                               *leading, *without_its_second_word,
                               reply=REJECTS)
    assert asked_about(key["asked"]) == [[KEY]]
    assert len(key["moved"]) == 1, key["moved"]
    assert key["record"].brief_key == CANONICAL
    assert key["record"].base == ELSEWHERE
    assert key["cut at"] == [ELSEWHERE]


def test_with_no_terminal_and_no_workflow_ahead_a_request_of_several_words_is_refused_as_before(
        tmp_path, planning_harness):
    """Refused by the refusal a request of several words with no option among
    them meets, word for word, naming the workflows the harness defines, with
    nothing invoked and the command never asked.

    Its control is the last part: the same line without its second word, on
    the same target, is asked of the command and reaches a session, the
    brief's workflow taken without asking.
    """
    asked = tmp_path / "asked"
    planning = asking(tmp_path, "headless-words", answering_command(
        tmp_path / "headless-words-command", {"brief": a_brief()},
        recording_to=asked))
    a_branch_to_plan_from(planning)

    refused = plan_without_a_terminal(planning, planning_harness, *SEVERAL_WORDS)
    plain = plan_without_a_terminal(planning, planning_harness,
                                    *MORE_THAN_ONE_WORD["several-arguments"])
    assert refused.returncode != 0, refused.stdout
    assert plain.returncode != 0, plain.stdout
    assert refused.stderr == plain.stderr
    for workflow in (ADDING, PRESERVING):
        assert workflow["name"] in refused.stderr, refused.stderr
    assert invocations(planning) == []
    assert questions_put_to(asked) == []

    result = plan_without_a_terminal(planning, planning_harness,
                                     SEVERAL_WORDS[0], *SEVERAL_WORDS[2:])
    assert asked_about(questions_put_to(asked)) == [[KEY]]
    assert len(invocations(planning)) == 1, result.stdout + result.stderr


# ==========================================================================
# 3. --resume takes its options after the story's name
# ==========================================================================


def a_kept_session(tmp_path: Path) -> tuple[Planning, str, dict]:
    """A session planned from the brief on no base and kept with its draft,
    with the id it holds and its first launch, which every resume of it
    resumes."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, KEY, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))
    assert kept.returncode != 0, kept.stdout + kept.stderr
    assert_kept(planning, story_id, kept.stdout, key=CANONICAL)
    (first,) = invocations(planning)
    return planning, story_id, first


def number_of(story_id: str) -> str:
    """The story's number as a developer types it after --story."""
    number = str(int(re.search(r"\d+", story_id).group(0)))
    assert story_ids.story_id_of(number) == story_id, number
    return number


def gone_back(planning: Planning, story_id: str, first: dict,
              *arguments: str) -> dict:
    """One l5-plan going back to the kept session, kept again, and what it
    did: whether it was kept, how many sessions it started, whether it resumed
    the first launch's conversation, how many times the draft question was
    put, and which way back the kept lines print -- on the base stated, or on
    none."""
    worktree = the_worktree(planning, story_id)
    started = len(invocations(planning))
    result = plan(planning, *arguments, reply=KEEPS,
                  L5_STUB_WRITE=writes(the_draft(worktree)))
    made = invocations(planning)
    ways = {
        "on the base stated": the_way_back(planning, story_id, key=CANONICAL,
                                           base=DEFAULT_BRANCH),
        "on no base": the_way_back(planning, story_id, key=CANONICAL),
    }
    assert ways["on the base stated"] != ways["on no base"]
    return {
        "kept again": result.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE),
        "sessions started": len(made) - started,
        "resumed the first": len(made) > started
                             and arguments_of(made[-1]) == resumed_arguments(first),
        "times asked": times_asked(result.stdout),
        "ways back printed": sorted(name for name, sentence in ways.items()
                                    if sentence in result.stdout),
    }


def test_resume_takes_base_after_the_story_s_name_and_may_follow_the_key_as_ahead(
        tmp_path):
    """One kept session, gone back to by each pair of lines in turn, kept
    again every time. Each pair goes back alike, and goes back: one session
    started, resuming the first launch's conversation, the question put once,
    and the way back printed on the base stated where one was, after the
    story's name as ahead of --resume, and on none where none was."""
    planning, story_id, first = a_kept_session(tmp_path)
    number = number_of(story_id)
    stated = (BASE_OPTION, DEFAULT_BRANCH)
    pairs = {
        "--resume after the key": ((RESUME_OPTION, CANONICAL),
                                   (CANONICAL, RESUME_OPTION)),
        "--base after the key": ((*stated, RESUME_OPTION, CANONICAL),
                                 (RESUME_OPTION, CANONICAL, *stated)),
        "--base after --story and its number": (
            (*stated, RESUME_OPTION, STORY_OPTION, number),
            (RESUME_OPTION, STORY_OPTION, number, *stated)),
    }
    for pair, (ahead, after) in pairs.items():
        seen_ahead = gone_back(planning, story_id, first, *ahead)
        seen_after = gone_back(planning, story_id, first, *after)
        assert seen_after == seen_ahead, pair
        assert seen_after["kept again"], (pair, seen_after)
        assert seen_after["sessions started"] == 1, (pair, seen_after)
        assert seen_after["resumed the first"], (pair, seen_after)
        assert seen_after["times asked"] == 1, (pair, seen_after)
        expected = ["on the base stated"] if BASE_OPTION in after else ["on no base"]
        assert seen_after["ways back printed"] == expected, (pair, seen_after)


def test_brief_or_workflow_after_the_story_s_name_is_refused_beside_resume_as_ahead_of_it(
        tmp_path):
    """After the key and after --story and its number, --brief and --workflow
    each meet the refusal they meet ahead of --resume, word for word, naming
    what was given, and leave the kept session as it was.

    Its control is the last part: the same kept session gone back to by its
    key with nothing beside it starts a session resuming the first -- so the
    kept state left alike above is the refusal's doing.
    """
    planning, story_id, first = a_kept_session(tmp_path)
    names = {"its key": (CANONICAL,),
             "its number": (STORY_OPTION, number_of(story_id))}
    beside = {BRIEF_OPTION: (BRIEF_OPTION, KEY),
              WORKFLOW_OPTION: (WORKFLOW_OPTION, PLANNED_WORKFLOW)}
    before = kept_state(planning, story_id)

    for named, story in names.items():
        for option, given in beside.items():
            ahead = plan(planning, *given, RESUME_OPTION, *story, reply="")
            after = plan(planning, RESUME_OPTION, *story, *given, reply="")
            assert kept_state(planning, story_id) == before, \
                (named, option, after.stderr)
            assert ahead.returncode != 0, (named, option, ahead.stdout)
            assert after.returncode != 0, (named, option, after.stdout)
            assert after.stderr == ahead.stderr, (named, option)
            assert given[-1] in after.stderr, (named, option, after.stderr)

    control = gone_back(planning, story_id, first, RESUME_OPTION, *names["its key"])
    assert control["sessions started"] == 1, control
    assert control["resumed the first"], control


# ==========================================================================
# 4. After the request, anything that is not an option stops with the usage
# ==========================================================================


def refused_with_the_usage_after_the_request(usage: str) -> dict[str, tuple[str, ...]]:
    """Each invocation whose request is followed by an argument beginning
    with a dash and that the usage refusal answers, as the arguments it is run
    with.

    The requests are a brief's key, a request quoted as one argument, and,
    after --resume, a key and --story with its number. After each: a word that
    looks like an option the usage does not mention, directly and after an
    option the script has; a plain word after an option the script has; and
    each option that takes a value, given none. Every such word is tried after
    the key, and the first of them after the others.
    """
    unknown = options_the_usage_does_not_mention(usage)
    requests = {
        "a brief's key": (KEY,),
        "a request quoted as one argument": (TEXT,),
        "a brief's key after --resume": (RESUME_OPTION, KEY),
        "--story and its number after --resume": (RESUME_OPTION, STORY_OPTION,
                                                  A_STORY_NUMBER),
    }
    known = (WORKFLOW_OPTION, ADDING["name"])
    cases = {}
    for name, request in requests.items():
        for word in (unknown if request == (KEY,) else unknown[:1]):
            cases[f"{word} after {name}"] = (*request, word)
            cases[f"{word} after {name} and an option"] = (*request, *known, word)
        cases[f"a plain word after {name} and an option"] = (*request, *known,
                                                             "again")
        for option in L5_PLAN.VALUE_OPTIONS:
            cases[f"{option} with no value after {name}"] = (*request, option)
    return cases


def test_after_a_request_an_argument_that_is_no_option_or_an_option_with_no_value_stops_with_the_usage(
        tmp_path, planning_harness):
    """Each stops with the usage, read from the script's own docstring, and
    asks the command nothing, reserves no id, creates no worktree, invokes no
    session and writes nothing.

    Its control is the last part: the key followed by an option the script
    has, on the same target afterwards, is not answered with the usage, asks
    the command, reserves an id, keeps a worktree and invokes a session -- so
    the unasked command and the untouched remote, worktree list and session
    log above are the refusals' doing.
    """
    usage = usage_of(planning_harness)
    asked = tmp_path / "asked"
    planning = asking(tmp_path, "usage-after", answering_command(
        tmp_path / "usage-after-command", {"brief": a_brief()},
        recording_to=asked))
    before = what_it_could_touch(planning, asked)

    cases = refused_with_the_usage_after_the_request(usage)
    assert cases
    for case, args in cases.items():
        result = plan_without_a_terminal(planning, planning_harness, *args)
        assert result.returncode != 0, (case, result.stdout)
        assert usage in result.stderr, (case, result.stderr)
        assert what_it_could_touch(planning, asked) == before, case

    _, output = a_one_word_request_that_gets_past_the_fetch(
        planning, planning_harness, WORKFLOW_OPTION, ADDING["name"],
        reply=REJECTS)
    after = what_it_could_touch(planning, asked)
    assert usage not in output.replace("\r", "")
    assert asked_about(after["asked"]) == [[KEY]], output
    for seen in ("reserved", "worktrees", "invoked"):
        assert after[seen] != before[seen], (seen, output)


# ==========================================================================
# 5. A brief written after the request, and a key whose fetch fails
# ==========================================================================


def test_a_brief_written_after_the_request_is_refused_as_a_brief_beside_request_text(
        tmp_path, planning_harness):
    """After a brief's key and after a request quoted as one argument,
    --brief and another key meet the refusal they meet ahead of the request,
    word for word, naming both, with nothing asked, reserved, created, invoked
    or written.

    Its control is the last part: the key followed by an option the script
    has, on the same target afterwards, asks the command, reserves an id,
    keeps a worktree and invokes a session.
    """
    asked = tmp_path / "asked"
    planning = asking(tmp_path, "beside", answering_command(
        tmp_path / "beside-command", {"brief": a_brief()}, recording_to=asked))
    before = what_it_could_touch(planning, asked)

    for request in (KEY, TEXT):
        after = refusal_output(planning, planning_harness,
                               request, BRIEF_OPTION, ANOTHER_KEY)
        ahead = refusal_output(planning, planning_harness,
                               BRIEF_OPTION, ANOTHER_KEY, request)
        assert what_it_could_touch(planning, asked) == before, request
        assert after == ahead, request
        assert ANOTHER_KEY in after and request in after, (request, after)

    _, output = a_one_word_request_that_gets_past_the_fetch(
        planning, planning_harness, WORKFLOW_OPTION, ADDING["name"],
        reply=REJECTS)
    reached = what_it_could_touch(planning, asked)
    assert asked_about(reached["asked"]) == [[KEY]], output
    for seen in ("reserved", "worktrees", "invoked"):
        assert reached[seen] != before[seen], (seen, output)


def test_a_key_followed_by_options_whose_fetch_yields_no_brief_is_refused_saying_how_to_plan_the_line_as_text(
        tmp_path, planning_harness):
    """Every way of failing the --brief refusals are driven through, for the
    key followed by --workflow, so a refusal that fell back to planning the
    line as text would reach a session here rather than stop at a missing
    terminal.

    Each refusal names the word and carries the fetch's own reason; its
    guidance says the arguments after the word were read as options, gives
    the whole line as it would be planned as text, and says so. Driven with
    an option on both sides of the word, the line it gives keeps the one
    ahead of the word ahead of the quoted text, as typed. It is worded
    apart from the refusal of the same word with the option ahead of it and
    from the --brief refusal, and the ways are worded apart from one another.

    Its control is the last part: the key followed by the same option on a
    target whose command answers reserves an id, keeps a worktree and invokes
    a session -- so the untouched remote, worktree list and session log above
    are the refusal's doing rather than readings that could not have changed.
    """
    after = (WORKFLOW_OPTION, ADDING["name"])
    said = {}
    for way, (planning, key) in refusing_targets(tmp_path).items():
        if not key.strip():
            # A blank key cannot be typed as a one-word request: as the whole
            # request it is a blank one, which the usage refusal answers.
            continue
        before = what_it_could_touch(planning)
        followed = refusal_output(planning, planning_harness, key, *after)
        alone = refusal_output(planning, planning_harness, *after, key)
        by_brief = refusal_output(planning, planning_harness,
                                  *after, BRIEF_OPTION, key)
        # Options on both sides of the word: the fetch is refused before the
        # base is resolved, so the branch need not exist in this target.
        ahead = (BASE_OPTION, ELSEWHERE)
        both_sides = refusal_output(planning, planning_harness,
                                    *ahead, key, *after)
        assert what_it_could_touch(planning) == before, way

        assert key in followed, (way, followed)
        assert reason_the_fetch_gives(planning, planning_harness, key) in followed, \
            (way, followed)
        assert re.search(r"(?i)\boptions?\b", followed), (way, followed)
        assert " ".join((key, *after)) in followed, (way, followed)
        assert re.search(r"(?i)as text", followed), (way, followed)
        assert followed != alone, (way, followed)
        assert followed != by_brief, (way, followed)
        # The command offered for planning the line as text keeps the option
        # written ahead of the word ahead of it, exactly as typed, followed by
        # the word and the arguments after it as one quoted argument. Printed
        # for a person, so composed by the harness's printed form, naming the
        # l5-plan of the harness that printed it, which on Windows is started
        # by its path.
        script = plan_run_offer.plan_script(planning_harness)
        assert launching.printed_by_name(
            script.name, script, [*ahead, " ".join((key, *after))]) in both_sides, \
            (way, both_sides)
        said[way] = followed

    assert said
    assert len(set(said.values())) == len(said), sorted(said)

    control = asking(tmp_path, "answers-after", answering_command(
        tmp_path / "answers-after-command", {"brief": a_brief()}))
    before = what_it_could_touch(control)
    _, output = a_one_word_request_that_gets_past_the_fetch(
        control, planning_harness, *after, reply=REJECTS)
    reached = what_it_could_touch(control)
    for seen in ("reserved", "worktrees", "invoked"):
        assert reached[seen] != before[seen], (seen, output)
