"""The GitHub adapter keeps the promises its jobs make, on every system.

Each case drives the adapter in this process against the suite's one fake
`gh` (conftest's fake tracker), and the suite's one fake `ssh` beside it, so
nothing here needs bash, jq, a network or the machine's own SSH settings, and
each runs on Windows, macOS and Linux alike.

  * **No body travels on gh's command line.** A brief longer than the
    command line Windows accepts is filed by the sync job, and a story's copy
    as long is published onto an issue by the item job — an issue of its own,
    since the two together would put one body over the limit GitHub holds;
    the fake's record of every argv it was started with carries no sentence
    of either, while the issues it holds carry both whole.

  * **A read wait or attempt count the adapter cannot use is refused when the
    configuration is read**, naming the setting and the value, and every job
    is then carried out by nothing.

  * **An item's board fields are read whole, by paging.** With the fake
    answering a few values per page and the Status value on the last page, a
    filing leaves that Status where it is; a later page that cannot be read
    is a failure to know, answered as transient, never an empty item.

  * **Issues the deleted script filed are one body with the adapter's.** An
    issue whose body is laid out exactly as the script laid it out is found
    by its key, deduped against, found for its path, fetched whole and
    published onto with every marker kept; and the body the adapter writes
    opens exactly as the script's did, so a copy of the script would find it
    by its key and its paths, while holding no encoded copy of the brief.

  * **An entry lands only on an issue carrying its key's marker as a line of
    its own outside every fenced code block.** An issue the key search
    answers that carries the key in prose, in a longer key's marker, not
    written as a comment, with more on its line, or as the marker quoted in a
    code block closed or left open, is never landed on, under the entry's own
    key or under an alias. Where several issues carry the marker, the
    lowest-numbered is landed on, though the search answered a later-filed
    one first.

  * **A brief or a story's copy leaving a code block open keeps its markers
    read.** A brief whose body leaves a block open is found again by the next
    sync of its entry, which files no second issue, and a story's copy whose
    projection leaves one open is found and replaced on its next publish.

  * **An issue carrying the marker whose number cannot be read is never
    chosen.** Where one is among the issues carrying the marker, under the
    entry's own key or an alias, the entry is left pending and nothing is
    written, and the failure names the search and the number.

  * **A key search that cannot be read leaves the entry pending and writes
    nothing.** A page holding `search_limit` issues, an answer that is not a
    list of issues, an answer of nothing, and a chosen issue naming no URL
    each leave the entry pending, carrying what gh said or printed; a filled
    page, an answer of nothing and a chosen issue naming no URL each say
    something the others do not. A filled page, under the entry's own key or
    an alias, says that every later sync meets the same page, and names
    `search_limit` and its value with the most it can be raised to, or, at
    that most, that it cannot be raised further; a single path's dedupe page
    that fills names the same remedy.

  * **A sync that made its issue and then answered transiently names the
    issue** on the line a filing command marks an item already made with,
    and the outbox records it on the pending entry, keeps it through an
    attempt naming none, and lands the entry with the landing's reference.

  * **A malformed blockers list is refused before the tracker is asked
    anything**, with the refusal the outbox marks failed rather than the
    transient answer it leaves pending, whether the entry's key is new,
    already filed, or filed under an alias.

  * **The dedupe answer reports only issues whose body carries an asked
    path's marker outside every fenced code block**, though the search
    answers issues carrying the path elsewhere, a block quoting the marker
    among them.

  * **The adapter starts no process but gh**, for any of its jobs, and ssh
    once for a pass whose server comes from a push address git reaches over
    SSH, and once for a copy too long for its issue whose link names the
    repository such an address names; a pass pushed over HTTPS starts no ssh.

Every setting is named through `test_filed_query.setting`, which resolves it
against the adapter's own declaration, and every value a setting is given
here is this module's own. Every absence asserted here sits beside a control:

  * "no argv carries the body" sits beside the same scan finding the title,
    which does travel on gh's command line, and beside the issue the fake
    holds carrying the body whole;
  * "a refused setting leaves no carrier" sits beside a usable value of the
    same setting, which is refused by nothing and carried out by the adapter;
  * "the Status was not written" sits beside the same item with its Status
    cleared, which the same filing does write;
  * "no second issue was created for the script's key" sits beside a filing
    under a key the script never filed, which does create one;
  * "the adapter's body holds no encoded copy" sits beside the script's
    body, in which the same reader finds and decodes one;
  * "a decoy was not landed on and is unchanged" sits beside the fake's record
    that the search answered the decoy, and beside the same filing landing on
    an issue that carries the marker as a line of its own, alone or beside a
    copy quoted in a code block;
  * "nothing was written" where an issue's number cannot be read sits beside
    the same issues numbered, landed on the earliest and written to;
  * "nothing reached the fake" for a filled page sits beside a page one
    short of the limit, which files; and "does not say the limit cannot be
    raised" below the most sits beside the page filled at the most, which
    says it;
  * "a second issue was not filed" for a brief leaving a code block open
    sits beside the same issue with its marker written inside the block,
    which the next sync does file again;
  * "no marked line" where the create was refused sits beside the label
    refused after the create, whose answer names the issue;
  * "the later-filed issue is unchanged" sits beside the same filing, with
    the earlier issue's marker taken away, landing on the later issue and
    changing it;
  * "nothing but the search was asked" sits beside the same tracker with the
    cause lifted, which the same filing writes to;
  * "the tracker was asked nothing" for a malformed blockers list sits beside
    the same entry with a well-formed list, which asks it and is filed;
  * "no decoy is reported" sits beside the fake's record that the search
    answered every decoy, and beside the issue carrying the asked marker,
    which is reported with the path attributed;
  * "no start was anything but gh or ssh" sits beside a start of something
    else made under the same recorder, which the same filter reports;
  * "the HTTPS pass started no ssh" sits beside the pass pushed over SSH,
    whose ssh start the same recorder and filter see;
  * "a publish carrying no push address started no ssh" sits beside the
    shortened copy whose link reads an SSH push address, whose ssh start the
    same recorder and filter see.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

import command_transport
import conftest
import github_tracker
import item_update
import launching
import markdown_fences
import outbox
import outbox_sweep
import test_filed_query
import tracker
import tracker_jobs
from test_outbox import entry_of

setting = test_filed_query.setting
column_key = test_filed_query.gh_column_key

PROJECT = setting("project")
PROJECT_OWNER = setting("project_owner")
STATUS_FIELD = setting("status_field")
NEW_ITEM_COLUMN = setting("new_item_column")
PLANNED_COLUMN = setting("planned_column")
READ_ATTEMPTS = setting("read_attempts")
READ_WAIT = setting("read_retry_seconds")
SEARCH_LIMIT = setting("search_limit")

#: The board this module writes for the fake: its own project, owner, status
#: field and columns, and filler fields standing before the status field so
#: an item's status value arrives on a later page than its first.
A_PROJECT = "7"
AN_OWNER = "an-owner"
A_STATUS_FIELD = "Stage"
INCOMING = "Incoming"
ELSEWHERE = "Elsewhere"
FILLERS = ("First Filler", "Second Filler", "Third Filler", "Fourth Filler")
HELD = "held"
BOARD = f"{AN_OWNER}/{A_PROJECT}"
BOARD_BLOCK = {PROJECT: A_PROJECT, PROJECT_OWNER: AN_OWNER,
               STATUS_FIELD: A_STATUS_FIELD, NEW_ITEM_COLUMN: INCOMING}
NO_BOARD = {PROJECT: ""}

#: gh's own name for the board write; the fake records a project subcommand
#: under the subcommand's name.
ITEM_EDIT_CALL = "item-edit"

#: A page small enough that an item holding every filler and a status is read
#: over several pages.
PAGED = {conftest.TRACKER_PAGE_SIZE_VARIABLE: "2"}

REPOSITORY = f"{AN_OWNER}/a-repository"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
TREE = "89abcdef0123456789abcdef0123456789abcdef"
STORY_ID = "story-900"


def a_board() -> dict:
    fields = [{"id": "PVTF_title", "name": "Title", "type": "TITLE"}]
    fields += [{"id": f"PVTSSF_filler_{index}", "name": name, "type": "SINGLE_SELECT",
                "options": [{"id": f"opt-filler-{index}", "name": HELD}]}
               for index, name in enumerate(FILLERS)]
    fields.append({"id": "PVTSSF_stage", "name": A_STATUS_FIELD, "type": "SINGLE_SELECT",
                   "options": [{"id": "opt-incoming", "name": INCOMING},
                               {"id": "opt-elsewhere", "name": ELSEWHERE}]})
    return {BOARD: {"id": "PVT_a-board", "title": "a board this module wrote",
                    "fields": fields, "items": []}}


def an_entry(key: str, payload: dict, **rest) -> dict:
    """An entry as the outbox hands one to a sync, with `rest` (its aliases,
    its blockers) beside the payload."""
    return {"key": key, "identity": {"kind": "finding"}, "state": "pending",
            "payload": payload, **rest}


def run(job: str, question: dict, environment: dict, tmp_path, *,
        block: dict | None = None, extra: dict | None = None) -> conftest.TrackerRun:
    """One job of the adapter against the fake, under settings `block` reads as."""
    return conftest.run_tracker_job(job, question, conftest.tracker_settings(**(block or {})),
                                    {**environment, **(extra or {})}, cwd=tmp_path)


def reference(answer: conftest.TrackerRun) -> str:
    assert answer.returncode == 0, answer.stderr
    return answer.stdout.strip().splitlines()[-1]


def issues(ledger) -> list[dict]:
    return conftest.tracker_ledger(ledger)["issues"]


# ---------------------------------------------------------------------------
# No body travels on gh's command line
# ---------------------------------------------------------------------------

A_BODY_SENTENCE = "This sentence belongs to a brief whose body no command line could carry. "
A_DOCUMENT_SENTENCE = "This sentence belongs to a story published onto that brief's issue. "


def longer_than_any_windows_command_line(sentence: str) -> str:
    return sentence * (launching.WINDOWS_COMMAND_LINE_LIMIT // len(sentence) + 2)


LONG_BODY = longer_than_any_windows_command_line(A_BODY_SENTENCE)
LONG_DOCUMENT = longer_than_any_windows_command_line(A_DOCUMENT_SENTENCE)
A_LONG_BRIEFS_TITLE = "a brief too long for a command line"


def words_carrying(ledger, text: str) -> list[str]:
    """Every argv word the fake was started with that carries `text`."""
    return [word for argv in conftest.tracker_invocations(ledger) for word in argv
            if text in word]


def test_a_brief_longer_than_any_windows_command_line_is_filed_and_published_onto(
        tmp_path):
    """The long brief is filed, and a story's copy as long is published onto
    an issue of its own: since story-307 a copy that would put an issue's body
    over the limit GitHub holds is published shortened, and the long brief and
    the long copy together would, so the copy goes where it fits whole."""
    assert len(LONG_BODY) > launching.WINDOWS_COMMAND_LINE_LIMIT
    assert len(LONG_DOCUMENT) > launching.WINDOWS_COMMAND_LINE_LIMIT
    assert len(LONG_DOCUMENT) < github_tracker.BODY_LIMIT
    environment, ledger = conftest.fake_tracker(tmp_path)

    url = reference(run(tracker.SYNC, an_entry("a-long-brief", {
        "title": A_LONG_BRIEFS_TITLE, "body": LONG_BODY, "paths": ["src/long.py"]}),
        environment, tmp_path))
    onto = conftest.seed_tracker_issue(ledger, body="a short brief")
    published = run(tracker.ITEM, {"key": onto, "story_id": STORY_ID,
                                   "document": LONG_DOCUMENT}, environment, tmp_path)
    assert published.returncode == 0, published.stderr

    held = issues(ledger)
    assert [one["url"] for one in held] == [url, onto]
    # The control: the body and the document did reach the fake, whole.
    assert LONG_BODY in held[0]["body"]
    assert LONG_DOCUMENT in held[1]["body"]
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert conftest.tracker_attempts(ledger, conftest.LABEL_ADD_CALL)
    # The absence: neither travelled as an argument.
    assert words_carrying(ledger, A_BODY_SENTENCE) == []
    assert words_carrying(ledger, A_DOCUMENT_SENTENCE) == []
    # The control for that scan: the title does travel on gh's command line,
    # and the same scan finds it.
    assert words_carrying(ledger, A_LONG_BRIEFS_TITLE)


# ---------------------------------------------------------------------------
# A read wait or attempt count the adapter cannot use is refused when read
# ---------------------------------------------------------------------------

UNUSABLE = [(READ_ATTEMPTS, "0"), (READ_ATTEMPTS, "-1"), (READ_ATTEMPTS, "x"),
            (READ_WAIT, "-1"), (READ_WAIT, "x"), (READ_WAIT, "inf")]
USABLE = [(READ_ATTEMPTS, "2"), (READ_WAIT, "0.5")]


@pytest.mark.parametrize("name, value", UNUSABLE)
def test_a_read_wait_or_attempt_count_the_adapter_cannot_use_is_refused_when_read(
        name, value):
    config = conftest.tracker_block(**{name: value})
    problems = tracker.problems(config)
    assert any(name in problem and repr(value) in problem for problem in problems), problems
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is None
        assert name in problem


@pytest.mark.parametrize("name, value", USABLE)
def test_a_usable_read_wait_or_attempt_count_is_carried_out_by_the_adapter(name, value):
    # The control for the refusal above: the same setting at a value the
    # adapter can use is refused by nothing and leaves every job a carrier.
    config = conftest.tracker_block(**{name: value})
    assert tracker.problems(config) == []
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is not None and problem == ""


# ---------------------------------------------------------------------------
# An item's board fields are read whole, by paging
# ---------------------------------------------------------------------------

A_KEY = "a-brief-on-the-board"
A_PAYLOAD = {"title": "a brief on the board", "body": "It sits on the board.",
             "paths": ["src/board.py"]}


def an_item_holding(tmp_path, stage: str):
    """The fake holding one filed issue and an item for it on the board, every
    filler held and the status field at `stage` (cleared where empty)."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = reference(run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
                        block=NO_BOARD))

    def seed(state):
        item = {"id": "PVTI_seeded", "url": url,
                **{column_key(name): HELD for name in FILLERS}}
        if stage:
            item[column_key(A_STATUS_FIELD)] = stage
        state["projects"][BOARD]["items"].append(item)

    conftest.rewrite_tracker_ledger(ledger, seed)
    return environment, ledger


def stage_of(ledger) -> str:
    items = conftest.tracker_ledger(ledger)["projects"][BOARD]["items"]
    assert len(items) == 1, items
    return items[0].get(column_key(A_STATUS_FIELD), "")


def file_onto_the_board(environment, tmp_path) -> conftest.TrackerRun:
    return run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
               block=BOARD_BLOCK, extra=PAGED)


def test_a_status_the_board_reports_on_a_later_page_is_left_where_it_is(tmp_path):
    environment, ledger = an_item_holding(tmp_path, ELSEWHERE)
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    # The premise: the item's values arrived over more than one page.
    assert len(conftest.tracker_attempts(ledger, conftest.GRAPHQL_CALL)) > 1
    assert stage_of(ledger) == ELSEWHERE
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL) == []


def test_the_same_item_with_its_status_cleared_has_it_written(tmp_path):
    # The control for the case above: the filing that left the status alone
    # writes it where the board reports none.
    environment, ledger = an_item_holding(tmp_path, "")
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL)
    assert stage_of(ledger) == INCOMING


def test_a_later_page_that_cannot_be_read_is_a_failure_to_know_not_an_empty_item(
        tmp_path, monkeypatch):
    environment, ledger = an_item_holding(tmp_path, ELSEWHERE)
    answered = github_tracker.run_gh

    def refusing_every_later_page(args, **given):
        if (args[:2] == ["api", "graphql"]
                and any(word.startswith("item=") for word in args)
                and any(word.startswith("after=") for word in args)):
            return github_tracker.GhResult(1, "", "a later page could not be read")
        return answered(args, **given)

    monkeypatch.setattr(github_tracker, "run_gh", refusing_every_later_page)
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    # Read as empty, the item would have had its status overwritten; the
    # control above shows the same filing writing a status it does not see.
    assert stage_of(ledger) == ELSEWHERE
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL) == []


# ---------------------------------------------------------------------------
# Issues the deleted script filed and issues the adapter files are one body
# ---------------------------------------------------------------------------

COMMENT_OPENS, COMMENT_CLOSES = "<!-- ", " -->"


def marker_line(prefix: str, value: str) -> str:
    return f"{COMMENT_OPENS}{prefix}{value}{COMMENT_CLOSES}"


def as_the_script_laid_it_out(body: str, key: str, paths, encoded: str) -> str:
    """An issue body as the deleted script's sync wrote one: the body, a blank
    line, the key's marker, one path marker per line, a blank line and the
    payload's marker."""
    text = f"{body}\n\n{marker_line(github_tracker.KEY_MARKER_PREFIX, key)}"
    for one in paths:
        text += f"\n{marker_line(github_tracker.PATH_MARKER_PREFIX, one)}"
    return text + f"\n\n{marker_line(github_tracker.PAYLOAD_MARKER_PREFIX, encoded)}"


def encoded_as_the_script_encoded(payload: dict) -> str:
    """The payload as jq's `tojson | @base64` wrote it: compact JSON, base64."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def payload_markers(body: str) -> list[str]:
    opens = f"{COMMENT_OPENS}{github_tracker.PAYLOAD_MARKER_PREFIX}"
    return [line[len(opens):-len(COMMENT_CLOSES)] for line in body.split("\n")
            if line.startswith(opens) and line.endswith(COMMENT_CLOSES)]


def payload_as_the_script_read_it(body: str):
    """The last payload marker's line, base64-decoded and parsed, as the
    script's shared jq definition read it."""
    found = payload_markers(body)
    return json.loads(base64.b64decode(found[-1]).decode("utf-8")) if found else None


SCRIPTS_KEY = "a-key-the-script-filed-under"
SCRIPTS_PAYLOAD = {"title": "a brief the script filed",
                   "body": "The script filed this brief before the adapter existed.",
                   "paths": ["src/old.py", "docs/old.md"], "slug": "an-old-brief"}
SCRIPTS_NUMBER = 41
SCRIPTS_URL = f"https://github.invalid/{REPOSITORY}/issues/{SCRIPTS_NUMBER}"
SCRIPTS_BODY = as_the_script_laid_it_out(
    SCRIPTS_PAYLOAD["body"], SCRIPTS_KEY, SCRIPTS_PAYLOAD["paths"],
    encoded_as_the_script_encoded(SCRIPTS_PAYLOAD))


def a_tracker_holding_what_the_script_filed(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    conftest.rewrite_tracker_ledger(ledger, lambda state: state["issues"].append({
        "number": SCRIPTS_NUMBER, "title": SCRIPTS_PAYLOAD["title"], "body": SCRIPTS_BODY,
        "labels": [], "url": SCRIPTS_URL, "state": "OPEN", "stateReason": None}))
    return environment, ledger


def found_for(path: str, environment, tmp_path) -> list[dict]:
    answer = run(tracker.QUERY, {"paths": [path]}, environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    return [item for item in json.loads(answer.stdout)["items"] if item["key"] == SCRIPTS_URL]


def fetched(environment, tmp_path):
    answer = run(tracker.QUERY, {"key": str(SCRIPTS_NUMBER)}, environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    return json.loads(answer.stdout).get("brief")


def test_an_issue_the_script_filed_is_found_deduped_fetched_and_published_onto(tmp_path):
    environment, ledger = a_tracker_holding_what_the_script_filed(tmp_path)
    path = SCRIPTS_PAYLOAD["paths"][0]

    landed = reference(run(tracker.SYNC, an_entry(SCRIPTS_KEY, SCRIPTS_PAYLOAD),
                           environment, tmp_path))
    assert landed == SCRIPTS_URL
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL) == []
    assert len(issues(ledger)) == 1

    assert [item["paths"] for item in found_for(path, environment, tmp_path)] == [[path]]
    assert fetched(environment, tmp_path) == SCRIPTS_PAYLOAD

    a_document = "A story planned against the brief the script filed."
    published = run(tracker.ITEM, {"key": SCRIPTS_URL, "story_id": STORY_ID,
                                   "document": a_document}, environment, tmp_path)
    assert published.returncode == 0, published.stderr
    body = issues(ledger)[0]["body"]
    assert a_document in body
    lines = body.split("\n")
    assert [line for line in SCRIPTS_BODY.split("\n") if line not in lines] == []
    # Published onto, it is still found and fetched by the markers it kept.
    assert fetched(environment, tmp_path) == SCRIPTS_PAYLOAD
    assert found_for(path, environment, tmp_path)


def test_a_key_the_script_never_filed_under_files_an_issue_of_its_own(tmp_path):
    # The control for the dedupe above: no create there is the script's key
    # found, not a fake that never creates.
    environment, ledger = a_tracker_holding_what_the_script_filed(tmp_path)
    landed = reference(run(tracker.SYNC, an_entry("a-key-nobody-filed", SCRIPTS_PAYLOAD),
                           environment, tmp_path))
    assert landed != SCRIPTS_URL
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert len(issues(ledger)) == 2


def test_the_body_the_adapter_writes_opens_as_the_script_wrote_one_and_holds_no_encoded_copy(
        tmp_path):
    """story-304: the body opens as the script's did — the brief's body, a
    blank line, the key's marker and a marker per path — so a copy of the
    script finds it by its key and its paths. After those come the slug's
    marker and a marker for each part of the classification the brief
    carries, since these settings name no board and so no column holds any
    part; and no encoded copy of the brief is written. The layout is worked
    out by hand from that order, each marker built from the prefix
    `tracker_jobs` declares."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    key, payload = "a-key-the-adapter-files-under", {
        "title": "a brief the adapter filed", "body": "The adapter filed this brief.",
        "paths": ["src/new.py", "docs/new.md"], "slug": "a-new-brief",
        "category": "xyzzy-kind", "area": "xyzzy-area"}
    reference(run(tracker.SYNC, an_entry(key, payload), environment, tmp_path))
    body = issues(ledger)[0]["body"]

    held = [(tracker_jobs.KEY_MARKER_PREFIX, key)]
    held += [(tracker_jobs.PATH_MARKER_PREFIX, one) for one in payload["paths"]]
    held += [(tracker_jobs.SLUG_MARKER_PREFIX, payload["slug"])]
    held += [(tracker_jobs.CLASSIFICATION_MARKER_PREFIXES[part], payload[part])
             for part in tracker_jobs.CLASSIFICATION if part in payload]
    assert body == f"{payload['body']}\n\n" + "\n".join(
        marker_line(prefix, value) for prefix, value in held)
    # The script searched for each of its markers as a quoted phrase.
    for phrase in [f"{github_tracker.KEY_MARKER_PREFIX}{key}",
                   *(f"{github_tracker.PATH_MARKER_PREFIX}{one}" for one in payload["paths"])]:
        assert phrase in body
    assert payload_markers(body) == []
    assert payload_as_the_script_read_it(body) is None
    # The control: the same readers find and decode the copy in a body laid
    # out as the script laid it out.
    assert len(payload_markers(SCRIPTS_BODY)) == 1
    assert payload_as_the_script_read_it(SCRIPTS_BODY) == SCRIPTS_PAYLOAD


# ---------------------------------------------------------------------------
# An entry lands only on an issue carrying its key's marker as a line of its own
# ---------------------------------------------------------------------------

#: The keys this part files under. Neither carries the other, so a search for
#: one never answers an issue planted for the other.
KEY = "xyzzy-key-filed-now"
ALIAS = "xyzzy-key-filed-before"

#: A brief carrying a category, so a filing that lands on an issue writes a
#: label to it, and an issue landed on is changed by the landing.
A_BRIEF = {"title": "xyzzy: a brief filed under its key", "body": "What the brief says.",
           "category": "xyzzy-kind"}

#: The numbers of the issues this part plants, far above the numbers the
#: fake gives the issues it creates, which count up from one.
LOWEST, EARLIER, LATER, BLOCKER, NO_URL = 201, 205, 212, 230, 4917

#: What gh prints on stderr beside an answer, for a failure to carry.
GH_WORDS = "xyzzy: gh said this beside its answer"


def key_phrase(key: str) -> str:
    """The key's marker as the key search asks GitHub for it."""
    return f"{tracker_jobs.KEY_MARKER_PREFIX}{key}"


def key_marker(key: str) -> str:
    return tracker_jobs.marker_line(key_phrase(key))


def filed_under(key: str) -> str:
    """A body as a filing writes one: the key's marker on a line of its own."""
    return f"filed under {key}\n\n{key_marker(key)}"


def decoys(key: str) -> dict[str, str]:
    """Bodies the search for `key` answers, each carrying the key's phrase
    somewhere other than as its marker on a line of its own outside every
    fenced code block: two of them carry that very line, quoted in a block
    closed and in one left open to the end of the body."""
    phrase = key_phrase(key)
    return {
        "in-prose": f"This issue quotes {phrase} in passing.",
        "in-a-longer-key": key_marker(f"{key}-and-more"),
        "not-written-as-a-comment": phrase,
        "with-more-on-its-line": f"{key_marker(key)} and a sentence after it",
        "in-a-closed-code-block": f"Another brief's body, quoted:\n\n```\n{key_marker(key)}\n```",
        "in-a-code-block-left-open": f"Another brief's body, quoted:\n\n~~~\n{key_marker(key)}",
    }


DECOY_KINDS = sorted(decoys(KEY))


def issue_url(number: int) -> str:
    return f"https://github.invalid/{REPOSITORY}/issues/{number}"


def plant(ledger, *planted: tuple[int, str]) -> None:
    """Give the fake one open issue per number and body, held in the order
    given, which is the order the fake's search answers them in."""
    def give(state: dict) -> None:
        state["issues"].extend(
            {"number": number, "title": f"xyzzy issue {number}", "body": body,
             "labels": [], "url": issue_url(number), "state": "OPEN", "stateReason": None}
            for number, body in planted)
    conftest.rewrite_tracker_ledger(ledger, give)


def change_issue(ledger, number: int, **changes) -> None:
    def change(state: dict) -> None:
        for one in state["issues"]:
            if one["number"] == number:
                one.update(changes)
    conftest.rewrite_tracker_ledger(ledger, change)


def issue_numbered(ledger, number: int) -> dict:
    (found,) = [one for one in issues(ledger) if one["number"] == number]
    return found


def answered_to(ledger, phrase: str) -> list[int]:
    """The numbers of the issues every search for `phrase` answered, in the
    order the fake answered them."""
    return [number for one in conftest.tracker_ledger(ledger)["search_answers"]
            if phrase in one["search"] for number in one["answered"]]


def besides_the_search(ledger) -> list[str]:
    """Every call the fake was made that was not an issue search: what a
    filing wrote, or read on its way to writing."""
    return [one for one in conftest.tracker_attempts(ledger)
            if one != conftest.ISSUE_LIST_CALL]


def the_key_search_also_says(monkeypatch, words: str) -> None:
    """gh answers every issue search as the fake does and says `words` on
    stderr beside the answer, as gh says a warning beside one."""
    answered = github_tracker.run_gh

    def saying(args, **given):
        result = answered(args, **given)
        if args[:2] != ["issue", "list"]:
            return result
        return github_tracker.GhResult(result.returncode, result.stdout,
                                       f"{result.stderr}{words}\n", result.timed_out)

    monkeypatch.setattr(github_tracker, "run_gh", saying)


def the_key_search_answers(monkeypatch, printed: str) -> list[list[str]]:
    """gh answers every issue search by printing `printed` and saying nothing
    on stderr; every other call reaches the fake. Answers the list of the
    searches it was asked, which fills as they are asked."""
    asked: list[list[str]] = []
    answered = github_tracker.run_gh

    def answering(args, **given):
        if args[:2] != ["issue", "list"]:
            return answered(args, **given)
        asked.append(list(args))
        return github_tracker.GhResult(0, printed, "")

    monkeypatch.setattr(github_tracker, "run_gh", answering)
    return asked


@pytest.mark.parametrize("decoy", DECOY_KINDS)
def test_an_issue_carrying_the_key_anywhere_but_as_its_marker_on_a_line_of_its_own_is_never_landed_on(
        decoy, tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (LOWEST, decoys(KEY)[decoy]))
    before = issue_numbered(ledger, LOWEST)

    filed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path))

    # The control: the fake's search for the key answered the decoy, so the
    # adapter was offered it and had to tell it from an issue filed under the key.
    assert LOWEST in answered_to(ledger, key_phrase(KEY))
    # The absence: it was not landed on and nothing on it changed; the entry
    # has an issue of its own.
    assert filed != issue_url(LOWEST)
    assert len(issues(ledger)) == 2
    assert issue_numbered(ledger, LOWEST) == before


@pytest.mark.parametrize("decoy", DECOY_KINDS)
def test_an_issue_carrying_an_alias_anywhere_but_as_its_marker_on_a_line_of_its_own_is_never_landed_on(
        decoy, tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (LOWEST, decoys(ALIAS)[decoy]))
    before = issue_numbered(ledger, LOWEST)

    filed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]),
                          environment, tmp_path))

    # The control: the fake's search for the alias answered the decoy.
    assert LOWEST in answered_to(ledger, key_phrase(ALIAS))
    # The absence: it was not landed on and nothing on it changed.
    assert filed != issue_url(LOWEST)
    assert len(issues(ledger)) == 2
    assert issue_numbered(ledger, LOWEST) == before


@pytest.mark.parametrize("beside", ["alone", "beside-a-quoted-copy"])
@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_an_issue_carrying_the_marker_as_a_line_of_its_own_is_landed_on(under, beside,
                                                                        tmp_path):
    """The control for the two cases above: the same filing, offered an issue
    whose body carries the marker as a line of its own outside every block,
    alone or beside a copy quoted in a block, lands on it rather than filing
    another."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    quoted = decoys(under)["in-a-closed-code-block"] if beside != "alone" else ""
    plant(ledger, (LOWEST, f"{quoted}\n\n{filed_under(under)}".lstrip("\n")))

    landed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]),
                           environment, tmp_path))

    assert landed == issue_url(LOWEST)
    assert len(issues(ledger)) == 1


def test_where_several_issues_carry_the_marker_the_lowest_numbered_is_landed_on(tmp_path):
    """The fake answers a search in the order it holds the issues, so the
    later-filed issue is planted ahead of the earlier one and is answered
    first. A decoy numbered below both is answered too, so neither the first
    issue answered nor the lowest-numbered issue answered is the one filed
    under the key."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (LATER, filed_under(KEY)), (EARLIER, filed_under(KEY)),
          (LOWEST, decoys(KEY)["in-prose"]))
    later = issue_numbered(ledger, LATER)

    landed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path))

    # The premise: the search answered all three, the later-filed issue
    # before the earlier one.
    answered = answered_to(ledger, key_phrase(KEY))
    assert {LATER, EARLIER, LOWEST} <= set(answered), answered
    assert answered.index(LATER) < answered.index(EARLIER), answered
    assert landed == issue_url(EARLIER)
    assert len(issues(ledger)) == 3
    # The absence: the later-filed issue is unchanged. The control: with the
    # earlier issue's marker taken away, the same filing lands on the later
    # one and changes it.
    assert issue_numbered(ledger, LATER) == later
    change_issue(ledger, EARLIER, body="filed under the key once, its marker since taken away")
    assert reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment,
                         tmp_path)) == issue_url(LATER)
    assert issue_numbered(ledger, LATER) != later


def test_a_key_search_whose_page_fills_leaves_the_entry_pending_and_writes_nothing(
        tmp_path, monkeypatch):
    """A page holding `search_limit` issues may have been cut short and may
    lack the earliest issue carrying the marker, so it is a failure to know,
    though the page holds issues that carry it."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    carriers = [(LATER, filed_under(KEY)), (EARLIER, filed_under(KEY))]
    plant(ledger, *carriers)
    held = issues(ledger)
    the_key_search_also_says(monkeypatch, GH_WORDS)

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path,
                 block={SEARCH_LIMIT: str(len(carriers))})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert KEY in answer.stderr and GH_WORDS in answer.stderr, answer.stderr
    # The premise: the search was made, and its page filled.
    assert len(answered_to(ledger, key_phrase(KEY))) == len(carriers)
    # The absence: nothing but the search was asked, and nothing the fake
    # holds changed.
    assert besides_the_search(ledger) == []
    assert issues(ledger) == held
    # The control: the same tracker, searched under a page one larger, has
    # the entry landed on the earliest issue carrying the marker, and written to.
    landed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path,
                           block={SEARCH_LIMIT: str(len(carriers) + 1)}))
    assert landed == issue_url(EARLIER)
    assert besides_the_search(ledger)
    assert issues(ledger) != held


#: Answers to the key search that are not a list of issues, each as gh
#: printed it.
NOT_A_LIST_OF_ISSUES = {
    "an-object": '{"xyzzy": "an object where a list was asked for"}',
    "not-json": "xyzzy: something that is not JSON at all",
    "a-list-holding-a-text": '["xyzzy: a text where an issue was asked for"]',
}


@pytest.mark.parametrize("printed", sorted(NOT_A_LIST_OF_ISSUES))
def test_a_key_search_answer_that_is_not_a_list_of_issues_leaves_the_entry_pending_and_writes_nothing(
        printed, tmp_path, monkeypatch):
    environment, ledger = conftest.fake_tracker(tmp_path)
    asked = the_key_search_answers(monkeypatch, NOT_A_LIST_OF_ISSUES[printed])

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path)

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert asked
    # Where gh said nothing on stderr, the failure carries what it printed.
    assert NOT_A_LIST_OF_ISSUES[printed] in answer.stderr, answer.stderr
    # The absence: nothing reached the fake, so nothing was written to it;
    # the control is the test below.
    assert conftest.tracker_attempts(ledger) == []
    assert issues(ledger) == []


def test_a_key_search_answering_a_list_of_no_issues_files_the_entry(tmp_path, monkeypatch):
    """The control for the case above: the same stand-in, answering a list
    that holds no issue, lets the filing reach the fake and file."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    asked = the_key_search_answers(monkeypatch, "[]")

    filed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path))

    assert asked
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert [one["url"] for one in issues(ledger)] == [filed]


def test_a_key_search_that_answers_nothing_leaves_the_entry_pending_and_writes_nothing(
        tmp_path):
    """gh reached GitHub and printed nothing, which is no list of issues, so
    whether an issue is filed under the key is not known."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    nothing = {conftest.TRACKER_EMPTY_VARIABLE: conftest.ISSUE_LIST_CALL}

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path, extra=nothing)

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    # The premise: the search was made.
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_LIST_CALL)
    # The absence: nothing but the search was asked, and nothing was filed.
    assert besides_the_search(ledger) == []
    assert issues(ledger) == []
    # The control: the same filing, its search answered, writes to the fake.
    filed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path))
    assert besides_the_search(ledger)
    assert [one["url"] for one in issues(ledger)] == [filed]


def test_an_issue_chosen_under_the_key_that_names_no_url_leaves_the_entry_pending_and_writes_nothing(
        tmp_path, monkeypatch):
    """Read as nothing filed, it would have the entry filed a second time."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (NO_URL, filed_under(KEY)))
    change_issue(ledger, NO_URL, url="")
    held = issues(ledger)
    the_key_search_also_says(monkeypatch, GH_WORDS)

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path)

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    # It names the issue it chose, and carries what gh said.
    assert str(NO_URL) in answer.stderr and GH_WORDS in answer.stderr, answer.stderr
    # The premise: the search answered the issue.
    assert NO_URL in answered_to(ledger, key_phrase(KEY))
    # The absence: nothing but the search was asked, and nothing changed.
    assert besides_the_search(ledger) == []
    assert issues(ledger) == held
    # The control: the same issue naming its URL is landed on and written to.
    change_issue(ledger, NO_URL, url=issue_url(NO_URL))
    assert reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment,
                         tmp_path)) == issue_url(NO_URL)
    assert besides_the_search(ledger)


def test_each_way_the_key_search_cannot_be_read_says_which_it_was(tmp_path):
    """A filled page, an answer of nothing and a chosen issue naming no URL
    each leave the entry pending, and what each says is not what either of
    the others says, so whoever reads the failure can tell which it was."""
    said = {}
    for case in ("a-filled-page", "an-answer-of-nothing", "an-issue-naming-no-url"):
        place = tmp_path / case
        environment, ledger = conftest.fake_tracker(place)
        block, extra = {}, {}
        if case == "a-filled-page":
            plant(ledger, (EARLIER, filed_under(KEY)))
            block = {SEARCH_LIMIT: "1"}
        elif case == "an-answer-of-nothing":
            extra = {conftest.TRACKER_EMPTY_VARIABLE: conftest.ISSUE_LIST_CALL}
        else:
            plant(ledger, (NO_URL, filed_under(KEY)))
            change_issue(ledger, NO_URL, url="")
        answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, place,
                     block=block, extra=extra)
        assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, (case, answer)
        said[case] = answer.stderr.strip()
    assert len(set(said.values())) == len(said), said


# ---------------------------------------------------------------------------
# A brief or a story's copy leaving a code block open keeps its markers read
# ---------------------------------------------------------------------------

#: A brief whose body leaves a code block open, so a marker written straight
#: after it would stand inside the block.
OPEN_BRIEF = {"title": "xyzzy: a brief whose code is never closed",
              "body": "What the brief says, with code:\n\n```\nunclosed()",
              "category": "xyzzy-kind"}

#: Two copies of a story, the first leaving a code block open.
AN_OPEN_DOCUMENT = "xyzzy: the story as first planned, its code never closed\n\n~~~\nunclosed()"
A_LATER_DOCUMENT = "xyzzy: the story as planned again"


def test_a_brief_leaving_a_code_block_open_is_found_again_by_the_next_sync(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)

    first = reference(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment, tmp_path))
    (filed,) = issues(ledger)
    again = reference(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment, tmp_path))

    assert again == first
    assert len(issues(ledger)) == 1
    assert len(conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)) == 1
    assert filed["body"].startswith(OPEN_BRIEF["body"])
    # The control: the same issue with its key marker written straight after
    # the brief's open block is not found, and the next sync files a second.
    change_issue(ledger, filed["number"], body=f"{OPEN_BRIEF['body']}\n\n{key_marker(KEY)}")
    assert reference(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment,
                         tmp_path)) != first
    assert len(issues(ledger)) == 2


def test_a_storys_copy_leaving_a_code_block_open_is_replaced_on_its_next_publish(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    url = reference(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment, tmp_path))

    for document in (AN_OPEN_DOCUMENT, A_LATER_DOCUMENT):
        published = run(tracker.ITEM, {"key": url, "story_id": STORY_ID, "document": document},
                        environment, tmp_path)
        assert published.returncode == 0, published.stderr

    (issue,) = issues(ledger)
    begin = tracker_jobs.marker_line(f"{tracker_jobs.STORY_BEGIN_PREFIX}{STORY_ID}")
    assert markdown_fences.unfenced_lines(issue["body"]).count(begin) == 1
    assert A_LATER_DOCUMENT in issue["body"]
    assert AN_OPEN_DOCUMENT not in issue["body"]
    # The markers the sync job reads are still read.
    assert tracker_jobs.carries_key_marker(issue["body"], KEY)


# ---------------------------------------------------------------------------
# An issue carrying the marker whose number cannot be read is never chosen
# ---------------------------------------------------------------------------

#: Numbers gh could answer that are not whole numbers: a word, and a
#: superscript digit, which `str.isdigit` accepts and `int` refuses.
UNREADABLE_NUMBERS = {"a-word": "xyzzy-not-a-number", "a-superscript": "²"}


def the_key_search_renumbers(monkeypatch, number: int, to) -> None:
    """gh answers every issue search as the fake does, with the issue
    numbered `number` answered as numbered `to`."""
    answered = github_tracker.run_gh

    def renumbering(args, **given):
        result = answered(args, **given)
        if args[:2] != ["issue", "list"] or result.returncode != 0:
            return result
        page = json.loads(result.stdout)
        for one in page:
            if one.get("number") == number:
                one["number"] = to
        return github_tracker.GhResult(result.returncode, json.dumps(page), result.stderr,
                                       result.timed_out)

    monkeypatch.setattr(github_tracker, "run_gh", renumbering)


@pytest.mark.parametrize("unreadable", sorted(UNREADABLE_NUMBERS))
@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_an_issue_carrying_the_marker_whose_number_cannot_be_read_leaves_the_entry_pending(
        under, unreadable, tmp_path, monkeypatch):
    """Two issues carry the marker. The one filed later is answered with a
    number that cannot be read, so it may be the earliest: dropping it would
    land the entry on the other, and where it is the only one would file a
    second issue. The entry waits, and nothing is written."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (EARLIER, filed_under(under)), (LATER, filed_under(under)))
    held = issues(ledger)
    value = UNREADABLE_NUMBERS[unreadable]
    the_key_search_renumbers(monkeypatch, LATER, value)

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]), environment, tmp_path)

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    # It names the search and the number it could not read.
    assert under in answer.stderr and repr(value) in answer.stderr, answer.stderr
    # The premise: the search answered both issues.
    assert {EARLIER, LATER} <= set(answered_to(ledger, key_phrase(under)))
    # The absence: nothing but the searches was asked, and nothing changed.
    assert besides_the_search(ledger) == []
    assert issues(ledger) == held


@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_the_same_issues_numbered_land_the_entry_on_the_earliest(under, tmp_path):
    """The control for the case above: the same two issues, both numbered,
    land the entry on the earlier one; under its own key the landing writes
    the brief's label to it, which the same reading sees."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, (EARLIER, filed_under(under)), (LATER, filed_under(under)))

    landed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]),
                           environment, tmp_path))

    assert landed == issue_url(EARLIER)
    assert len(issues(ledger)) == 2
    if under == KEY:
        assert besides_the_search(ledger)


# ---------------------------------------------------------------------------
# A page that fills says what holds the entry and what changes it
# ---------------------------------------------------------------------------

#: The declaration of `search_limit`, which bounds a search's page, and the
#: most it may be: what GitHub's search answers at most.
SEARCH_LIMIT_DECLARED = next(one for one in github_tracker.SETTINGS
                             if one.name == SEARCH_LIMIT)
THE_MOST = int(SEARCH_LIMIT_DECLARED.maximum)

#: A limit below the most, this module's own.
BELOW_THE_MOST = 2

#: What a page that fills at the most says, as the criterion states it.
CANNOT_BE_RAISED = "cannot be raised further"


def a_page(count: int, about: str) -> str:
    """A page of `count` issues as gh prints one, each mentioning `about` in
    prose and none carrying a marker."""
    return json.dumps([{"number": 5000 + index, "url": issue_url(5000 + index),
                        "title": f"xyzzy issue {index}", "state": "OPEN",
                        "stateReason": None,
                        "body": f"xyzzy: issue {index} mentions {about} in prose"}
                       for index in range(count)])


def the_searches_answer(monkeypatch, pages: dict[str, str]) -> None:
    """gh answers an issue search carrying a phrase `pages` names by printing
    what it names, and any other issue search with no issues; every other
    call reaches the fake."""
    answered = github_tracker.run_gh

    def answering(args, **given):
        if args[:2] != ["issue", "list"]:
            return answered(args, **given)
        search = args[args.index("--search") + 1]
        printed = next((page for phrase, page in pages.items() if phrase in search), "[]")
        return github_tracker.GhResult(0, printed, "")

    monkeypatch.setattr(github_tracker, "run_gh", answering)


@pytest.mark.parametrize("limit", [BELOW_THE_MOST, THE_MOST], ids=["below-the-most",
                                                                   "at-the-most"])
@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_a_key_search_whose_page_fills_says_what_holds_the_entry_and_what_changes_it(
        under, limit, tmp_path, monkeypatch):
    environment, ledger = conftest.fake_tracker(tmp_path)
    the_searches_answer(monkeypatch, {key_phrase(under): a_page(limit, under)})

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]), environment, tmp_path,
                 block={SEARCH_LIMIT: str(limit)})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    said = answer.stderr
    # It names the search, the setting and its value, and says every later
    # sync meets the same page.
    assert under in said and SEARCH_LIMIT in said and str(limit) in said, said
    assert "every later sync" in said, said
    if limit < THE_MOST:
        # While the limit can be raised, it names the most it can be.
        assert str(THE_MOST) in said and CANNOT_BE_RAISED not in said, said
    else:
        assert CANNOT_BE_RAISED in said, said
    # The absence: nothing reached the fake, so nothing was written.
    assert conftest.tracker_attempts(ledger) == []
    assert issues(ledger) == []


@pytest.mark.parametrize("limit", [BELOW_THE_MOST, THE_MOST], ids=["below-the-most",
                                                                   "at-the-most"])
def test_a_key_search_whose_page_falls_short_of_the_limit_files_the_entry(
        limit, tmp_path, monkeypatch):
    """The control for the case above: the same search answering one issue
    fewer than the limit lets the filing reach the fake and file."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    the_searches_answer(monkeypatch, {key_phrase(KEY): a_page(limit - 1, KEY)})

    filed = reference(run(tracker.SYNC, an_entry(KEY, A_BRIEF, aliases=[ALIAS]), environment,
                          tmp_path, block={SEARCH_LIMIT: str(limit)}))

    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert [one["url"] for one in issues(ledger)] == [filed]


#: Blockers lists that are not a list of issue references.
MALFORMED_BLOCKERS = {
    "a-text-not-a-list": "xyzzy: one reference written as a text",
    "an-object-in-the-list": [{"reference": "xyzzy: an object, not a reference"}],
    "true-in-the-list": [True],
}

#: Where the entry's key stands when it is filed: no issue carries it or its
#: alias, an issue carries the key's own marker, or an issue carries the
#: alias's.
STANDING = ("new", "filed", "under-an-alias")

#: Whether a well-formed list has its dependency recorded: a landing under an
#: alias writes nothing on the issue it lands on.
RECORDS_ITS_DEPENDENCY = {"new": True, "filed": True, "under-an-alias": False}


def a_tracker_where_the_key_is(standing: str, tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    planted = [(BLOCKER, "xyzzy: an issue the entry waits on")]
    if standing == "filed":
        planted.append((EARLIER, filed_under(KEY)))
    elif standing == "under-an-alias":
        planted.append((EARLIER, filed_under(ALIAS)))
    plant(ledger, *planted)
    return environment, ledger


def waiting(blockers) -> dict:
    return an_entry(KEY, A_BRIEF, aliases=[ALIAS], blockers=blockers)


@pytest.mark.parametrize("standing", STANDING)
@pytest.mark.parametrize("malformed", sorted(MALFORMED_BLOCKERS))
def test_a_malformed_blockers_list_is_refused_before_the_tracker_is_asked_anything(
        malformed, standing, tmp_path):
    environment, ledger = a_tracker_where_the_key_is(standing, tmp_path)

    answer = run(tracker.SYNC, waiting(MALFORMED_BLOCKERS[malformed]), environment, tmp_path)

    # Refused with the answer the outbox marks failed, not the transient one
    # it leaves pending, and saying why.
    assert answer.returncode not in (0, None, command_transport.TRANSIENT_EXIT_CODE), answer
    assert answer.stderr.strip()
    # The absence: the tracker was asked nothing at all; the control is the
    # test below, in which the same entry with a well-formed list asks it.
    assert conftest.tracker_attempts(ledger) == []


@pytest.mark.parametrize("standing", STANDING)
def test_the_same_entry_with_a_well_formed_blockers_list_is_filed(standing, tmp_path):
    environment, ledger = a_tracker_where_the_key_is(standing, tmp_path)

    url = reference(run(tracker.SYNC, waiting([issue_url(BLOCKER)]), environment, tmp_path))

    assert conftest.tracker_attempts(ledger)
    recorded = conftest.tracker_ledger(ledger)["dependencies"].get(url, [])
    assert recorded == ([issue_url(BLOCKER)] if RECORDS_ITS_DEPENDENCY[standing] else [])


# ---------------------------------------------------------------------------
# The dedupe answer reports only issues carrying an asked path's marker
# ---------------------------------------------------------------------------

AN_ASKED_PATH = "xyzzy-src/asked.py"


def path_phrase(path: str) -> str:
    """A path's marker as the dedupe search asks GitHub for it."""
    return f"{tracker_jobs.PATH_MARKER_PREFIX}{path}"


#: The numbers the decoys quoting the asked path's marker in a code block are
#: planted under, beside the numbers above.
QUOTED_CLOSED, QUOTED_OPEN = 214, 216

#: Bodies the search for the asked path answers, by the number each is
#: planted under, each carrying the path's phrase somewhere other than as its
#: marker outside every fenced code block: inside a longer path's marker, in
#: prose, and as the marker itself quoted in a block closed and in one left
#: open to the end of the body.
PATH_DECOYS = {
    LATER: tracker_jobs.marker_line(path_phrase(f"{AN_ASKED_PATH}.orig")),
    LOWEST: f"This issue quotes {path_phrase(AN_ASKED_PATH)} in passing.",
    QUOTED_CLOSED: ("A brief quoting another's markers:\n\n```\n"
                    f"{tracker_jobs.marker_line(path_phrase(AN_ASKED_PATH))}\n```"),
    QUOTED_OPEN: ("A brief quoting another's markers:\n\n~~~~\n"
                  f"{tracker_jobs.marker_line(path_phrase(AN_ASKED_PATH))}"),
}


def test_the_dedupe_answer_reports_only_issues_whose_body_carries_an_asked_marker(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    plant(ledger, *PATH_DECOYS.items(),
          (EARLIER, f"a brief about the path\n\n"
                    f"{tracker_jobs.marker_line(path_phrase(AN_ASKED_PATH))}"))

    answer = run(tracker.QUERY, {"paths": [AN_ASKED_PATH]}, environment, tmp_path)

    assert answer.returncode == 0, answer.stderr
    items = {item["key"]: item for item in json.loads(answer.stdout)["items"]}
    # The control: the search answered every decoy, and the issue carrying
    # the asked marker is reported with the path attributed.
    assert set(PATH_DECOYS) <= set(answered_to(ledger, path_phrase(AN_ASKED_PATH)))
    assert items[issue_url(EARLIER)]["paths"] == [AN_ASKED_PATH]
    # The absence: no decoy is reported.
    assert [number for number in PATH_DECOYS if issue_url(number) in items] == []


@pytest.mark.parametrize("limit", [BELOW_THE_MOST, THE_MOST], ids=["below-the-most",
                                                                   "at-the-most"])
def test_a_single_path_dedupe_page_that_fills_names_the_remedy(limit, tmp_path, monkeypatch):
    """There is no narrower search than one for a single path, so a page of it
    that fills leaves what is filed for the path not known in full. Since
    story-311 the job answers, naming the path as unchecked, and why says
    what changes it as the key search's failure does."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    phrase = path_phrase(AN_ASKED_PATH)
    the_searches_answer(monkeypatch, {phrase: a_page(limit, phrase)})

    answer = run(tracker.QUERY, {"paths": [AN_ASKED_PATH]}, environment, tmp_path,
                 block={SEARCH_LIMIT: str(limit)})

    assert answer.returncode == 0, answer.stderr
    document = json.loads(answer.stdout)
    # No issue of the page carries the path's marker, so none is reported.
    assert document["items"] == []
    (left,) = document["unchecked"]
    assert left["path"] == AN_ASKED_PATH
    said = left["reason"]
    assert SEARCH_LIMIT in said and str(limit) in said, said
    if limit < THE_MOST:
        assert str(THE_MOST) in said and CANNOT_BE_RAISED not in said, said
    else:
        assert CANNOT_BE_RAISED in said, said
    # The control: a page one short of the limit is answered for in full, and
    # its answer names nothing as unchecked.
    the_searches_answer(monkeypatch, {phrase: a_page(limit - 1, phrase)})
    answered = run(tracker.QUERY, {"paths": [AN_ASKED_PATH]}, environment, tmp_path,
                   block={SEARCH_LIMIT: str(limit)})
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout) == {"items": []}


# ---------------------------------------------------------------------------
# A sync that made its issue and then answered transiently names the issue
# ---------------------------------------------------------------------------

REPO_ROOT = Path(github_tracker.__file__).resolve().parents[1]


def test_a_sync_that_created_its_issue_and_then_failed_names_the_issue(tmp_path):
    """The issue is created and the brief's label cannot be added to it, so
    the entry waits; the answer names the issue it already has, on the line a
    filing command marks an item already made with."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path,
                 extra={conftest.TRACKER_FAIL_VARIABLE: conftest.LABEL_ADD_CALL})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    (created,) = issues(ledger)
    assert command_transport.item_made(answer.stdout) == created["url"]


def test_a_sync_that_failed_before_its_issue_existed_names_none(tmp_path):
    """The control for the case above: the create itself refused, the same
    transient answer prints no marked line."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    answer = run(tracker.SYNC, an_entry(KEY, A_BRIEF), environment, tmp_path,
                 extra={conftest.TRACKER_FAIL_VARIABLE: conftest.ISSUE_CREATE_CALL})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert issues(ledger) == []
    assert command_transport.ITEM_MADE_PREFIX not in answer.stdout
    assert command_transport.item_made(answer.stdout) == ""


def test_the_queue_records_the_issue_keeps_it_and_lands_with_the_landings_reference(
        tmp_path, monkeypatch):
    """Through the outbox, as a sweep files: the first attempt creates the
    issue and fails to label it, the second cannot search at all and names
    nothing, and the third lands."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    target = tmp_path / "a-target"
    queue = outbox.queue_dir(target)
    key = outbox.enqueue(queue, A_BRIEF, {"kind": "finding", "subject": "xyzzy-a-subject"})
    transport, problem = outbox_sweep.build_transport(conftest.tracker_block(), target)
    assert problem == ""

    def attempt(failing: str | None) -> dict:
        if failing is None:
            monkeypatch.delenv(conftest.TRACKER_FAIL_VARIABLE, raising=False)
        else:
            monkeypatch.setenv(conftest.TRACKER_FAIL_VARIABLE, failing)
        with conftest.tracker_environment(environment):
            outbox.sync(queue, transport, harness_root=REPO_ROOT)
        return entry_of(queue, key)

    first = attempt(conftest.LABEL_ADD_CALL)
    (created,) = issues(ledger)
    assert (first["state"], first["reference"]) == (outbox.PENDING, created["url"])

    second = attempt(conftest.ISSUE_LIST_CALL)
    assert (second["state"], second["reference"]) == (outbox.PENDING, created["url"])
    assert second["last_error"] != first["last_error"]

    third = attempt(None)
    assert (third["state"], third["reference"]) == (outbox.LANDED, created["url"])
    assert len(issues(ledger)) == 1


# ---------------------------------------------------------------------------
# The adapter starts no process but gh, and ssh for a pass pushed over SSH
# ---------------------------------------------------------------------------

def test_the_adapter_starts_no_process_but_gh_for_any_job_and_ssh_for_an_ssh_push(
        tmp_path, monkeypatch):
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    started: list[list[str]] = []
    starting = subprocess.Popen

    class Recording(starting):
        def __init__(self, args, *rest, **given):
            started.append([str(word) for word in
                            ([args] if isinstance(args, (str, bytes)) else args)])
            super().__init__(args, *rest, **given)

    monkeypatch.setattr(subprocess, "Popen", Recording)
    gh_words = launching.gh_command(environ=environment)
    ssh_words = launching.ssh_command(environ=environment)

    def ssh_starts(starts):
        return [argv for argv in starts if argv[:len(ssh_words)] == ssh_words]

    def neither(starts):
        return [argv for argv in starts if argv[:len(gh_words)] != gh_words
                and argv[:len(ssh_words)] != ssh_words]

    board = {**BOARD_BLOCK, PLANNED_COLUMN: ELSEWHERE}
    url = reference(run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
                        block=board))
    assert ssh_starts(started) == []
    trusted = {conftest.TRACKER_POSTS_AS_VARIABLE: AN_OWNER}
    server = "github.com"
    ssh_started_by: list[tuple[str, int]] = []
    # Since story-307 a document and a status are questions of their own, a
    # copy too long for the issue is published shortened and linked to the
    # artifact on the repository its push address names — read through ssh
    # for an SSH address — and the status job reads an item's column.
    for name, job, question, extra in [
            ("dedupe", tracker.QUERY, {"paths": A_PAYLOAD["paths"]}, None),
            ("fetch", tracker.QUERY, {"key": url}, None),
            ("item-document", tracker.ITEM, {"key": url, "story_id": STORY_ID,
                                             "document": "a document"}, None),
            ("item-status", tracker.ITEM, {"key": url, "story_id": STORY_ID,
                                           "status": item_update.PLANNED}, None),
            ("item-shortened-pushed-over-ssh", tracker.ITEM,
             {"key": url, "story_id": STORY_ID,
              "document": "x" * github_tracker.BODY_LIMIT,
              "shortened": "a shortened copy", "revision": COMMIT,
              "path": "a/committed/plan.yaml",
              "push_address": f"git@{server}:{REPOSITORY}.git"}, None),
            ("status", tracker.STATUS, {"key": url}, None),
            ("pass", tracker.PASS, {"commit": COMMIT, "tree": TREE, "repo": REPOSITORY},
             trusted),
            ("pass-pushed-over-ssh", tracker.PASS,
             {"commit": COMMIT, "tree": TREE,
              "remote_url": f"git@{server}:{REPOSITORY}.git"}, trusted),
            ("pass-pushed-over-https", tracker.PASS,
             {"commit": COMMIT, "tree": TREE,
              "remote_url": f"https://{server}/{REPOSITORY}.git"}, trusted),
            ("lookup", tracker.LOOKUP, {"tree": TREE, "repo": REPOSITORY,
                                        "commits": [COMMIT]}, None)]:
        before = len(started)
        answer = run(job, question, environment, tmp_path, block=board, extra=extra)
        assert answer.returncode == 0, (name, answer.stderr)
        ssh_started_by.append((name, len(ssh_starts(started[before:]))))

    over_ssh = ("pass-pushed-over-ssh", "item-shortened-pushed-over-ssh")
    assert ssh_started_by == [(name, 1 if name in over_ssh else 0)
                              for name, _ in ssh_started_by]
    assert started
    assert neither(started) == []
    assert len(started) - len(ssh_starts(started)) == len(conftest.tracker_invocations(ledger))
    assert conftest.ssh_hosts_asked(environment) == [server] * len(over_ssh)
    # The control: a start of something else, made under the same recorder,
    # is reported by the same filter.
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert neither(started) == [[sys.executable, "-c", "pass"]]
