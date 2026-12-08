"""Validation for #656: a marker quoted in a code block is never read as one.

The harness writes hidden marker lines into the issues it files and reads
them back. GitHub and GitLab show a marker someone quoted inside a fenced code
block as code rather than as the comment it looks like, so every reader of
the markers reads only the lines outside fenced blocks, and every writer
closes a block the text before its markers leaves open, so the markers it
writes are read back. This module holds both halves without a tracker:

  * **the shared reading of a fence** (`markdown_fences`), as CommonMark
    defines one: which lines lie inside a fenced block, closed or left open
    to the end of the text, and what closes a block a text leaves open. Each
    case is a text written here and the answer worked out by hand for it.

  * **every reader skips a fenced marker.** The key marker, the payload
    marker a fetch and the dedupe kind read, a path marker the dedupe answer
    attributes, and a story's region markers: each fenced copy, in a block
    closed or left open, is not read, beside the same marker outside a block,
    which is. A reader takes a marker only as a line of its own, so a path or
    region marker quoted in a code span or in a block indented four spaces,
    which the fence reading does not see, is not read either, beside the same
    marker on a line of its own, which is.

  * **every writer leaves its markers outside a block.** A brief's body that
    leaves a block open is filed with every marker outside it, and a story's
    copy whose body or projection leaves one open is found and replaced on
    its next publish; a body or projection leaving none open is written
    exactly as before. GitLab's Blocked-by lines appended to a description
    leaving a block open are read as written by the next filing.

  * **an issue whose number cannot be read is never chosen** among the
    issues carrying a key's marker: where one is among them, which issue is
    the earliest is not known and the lookup raises rather than answering,
    beside the same issue numbered, which is chosen.

Every marker is built from the prefix `tracker_jobs` declares, never typed.
Each absence asserted here sits beside the control named where it stands.
"""
from __future__ import annotations

import base64
import json

import pytest

import conftest
import gitlab_tracker
import markdown_fences
import tracker_jobs

KEY = "xyzzy-a-key-quoted-in-a-block"
STORY = "story-xyzzy-quoted"
A_PATH = "xyzzy-src/quoted.py"


def key_marker(key: str = KEY) -> str:
    return tracker_jobs.marker_line(f"{tracker_jobs.KEY_MARKER_PREFIX}{key}")


def path_marker(path: str = A_PATH) -> str:
    return tracker_jobs.marker_line(f"{tracker_jobs.PATH_MARKER_PREFIX}{path}")


def payload_marker(payload: dict) -> str:
    encoded = base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    return tracker_jobs.marker_line(f"{tracker_jobs.PAYLOAD_MARKER_PREFIX}{encoded}")


def region(story: str = STORY) -> tuple[str, str]:
    return (tracker_jobs.marker_line(f"{tracker_jobs.STORY_BEGIN_PREFIX}{story}"),
            tracker_jobs.marker_line(f"{tracker_jobs.STORY_END_PREFIX}{story}"))


def in_a_closed_block(line: str) -> str:
    return f"A brief quoting another's body:\n\n```\n{line}\n```\n\nIts own words."


def in_an_open_block(line: str) -> str:
    return f"A brief quoting another's body:\n\n~~~~ text\n{line}\nand nothing closes it"


QUOTED = {"in-a-closed-block": in_a_closed_block, "in-an-open-block": in_an_open_block}


def outside_a_block(line: str) -> str:
    return f"A brief carrying the marker itself:\n\n{line}"


def unfenced(text: str) -> list[str]:
    return markdown_fences.unfenced_lines(text)


# ===========================================================================
# The shared reading of a fence
# ===========================================================================

#: Each text, and for each of its lines whether it lies inside a fenced code
#: block, worked out by hand from CommonMark's definition.
FENCED = {
    "a-closed-backtick-block": (
        "before\n```\ninside\n```\nafter", [False, True, True, True, False]),
    "a-tilde-block-with-an-info-string": (
        "~~~ yaml\ninside\n~~~\nafter", [True, True, True, False]),
    "a-block-left-open-runs-to-the-end": (
        "before\n```\ninside\nstill inside", [False, True, True, True]),
    "a-shorter-run-does-not-close": (
        "````\ninside\n```\nstill inside\n````\nafter",
        [True, True, True, True, True, False]),
    "a-longer-run-closes": (
        "```\ninside\n`````\nafter", [True, True, True, False]),
    "the-other-character-does-not-close": (
        "```\ninside\n~~~\nstill inside", [True, True, True, True]),
    "a-run-with-words-after-it-does-not-close": (
        "```\ninside\n``` not a close\nstill inside", [True, True, True, True]),
    "a-run-with-spaces-after-it-closes": (
        "```\ninside\n```   \nafter", [True, True, True, False]),
    "three-spaces-of-indent-open-and-close": (
        "   ```\ninside\n   ```\nafter", [True, True, True, False]),
    "four-spaces-of-indent-open-nothing": (
        "    ```\nnot inside", [False, False]),
    "a-backtick-in-a-backtick-fences-info-string-opens-nothing": (
        "``` a`b\nnot inside", [False, False]),
    "a-backtick-in-a-tilde-fences-info-string-opens-one": (
        "~~~ a`b\ninside", [True, True]),
    "two-backticks-open-nothing": (
        "``\nnot inside", [False, False]),
    "carriage-returns-are-read-as-line-feeds-are": (
        "```\r\ninside\r\n```\r\nafter", [True, True, True, False]),
}


@pytest.mark.parametrize("case", sorted(FENCED))
def test_which_lines_lie_inside_a_fenced_block_is_commonmarks_answer(case):
    text, expected = FENCED[case]
    assert markdown_fences.fenced_lines(text) == expected


def test_the_lines_outside_every_block_are_answered_without_their_carriage_returns():
    text = "first\r\n```\r\ninside\r\n```\r\nlast\r\n"
    assert markdown_fences.unfenced_lines(text) == ["first", "last", ""]


#: Each text, and what closes the block it leaves open, worked out by hand:
#: the opening run repeated, or nothing where no block is left open.
CLOSING = {
    "a-backtick-block-left-open": ("before\n```\ninside", "```"),
    "a-longer-tilde-block-left-open": ("~~~~~ text\ninside", "~~~~~"),
    "a-block-left-open-after-a-closed-one": ("```\none\n```\n~~~\ntwo", "~~~"),
    "a-closed-block": ("```\ninside\n```", ""),
    "no-block-at-all": ("only prose", ""),
    "nothing": ("", ""),
}


@pytest.mark.parametrize("case", sorted(CLOSING))
def test_what_closes_a_block_a_text_leaves_open(case):
    text, closing = CLOSING[case]
    assert markdown_fences.closing_fence(text) == closing
    # What it answers does close the block: the text and that line leave no
    # block open, and the line is inside the block it closes.
    if closing:
        closed = f"{text}\n{closing}"
        assert markdown_fences.closing_fence(closed) == ""
        assert markdown_fences.fenced_lines(closed)[-1] is True


# ===========================================================================
# Every reader skips a fenced marker
# ===========================================================================

@pytest.mark.parametrize("quoted", sorted(QUOTED))
def test_a_fenced_key_marker_is_not_one_the_body_carries(quoted):
    assert tracker_jobs.carries_key_marker(QUOTED[quoted](key_marker()), KEY) is False
    # The control: the same marker outside a block is carried, and so is one
    # standing beside a fenced copy of itself.
    assert tracker_jobs.carries_key_marker(outside_a_block(key_marker()), KEY) is True
    assert tracker_jobs.carries_key_marker(
        f"{in_a_closed_block(key_marker())}\n\n{key_marker()}", KEY) is True


RECORDED = {"title": "xyzzy: the brief recorded on the issue", "category": "xyzzy-kind"}
QUOTED_PAYLOAD = {"title": "xyzzy: another brief's payload, quoted", "category": "xyzzy-other"}


@pytest.mark.parametrize("quoted", sorted(QUOTED))
def test_a_fetch_reads_the_payload_recorded_outside_every_block(quoted):
    """A quoted payload after the recorded one would be the last on the body,
    and the last is the one read."""
    body = f"{outside_a_block(payload_marker(RECORDED))}\n\n" \
           f"{QUOTED[quoted](payload_marker(QUOTED_PAYLOAD))}"
    assert tracker_jobs.recorded_payload(body, tracker_jobs.PAYLOAD_MARKER_PREFIX) == RECORDED


@pytest.mark.parametrize("quoted", sorted(QUOTED))
def test_a_body_whose_only_payload_is_fenced_records_none(quoted):
    body = QUOTED[quoted](payload_marker(QUOTED_PAYLOAD))
    assert tracker_jobs.recorded_payload(body, tracker_jobs.PAYLOAD_MARKER_PREFIX) is None
    assert "category" not in tracker_jobs.filed_item(KEY, "a title", body, [A_PATH])
    # The control: the same payload outside a block is read, and gives the
    # dedupe answer its kind.
    outside = outside_a_block(payload_marker(QUOTED_PAYLOAD))
    assert tracker_jobs.recorded_payload(
        outside, tracker_jobs.PAYLOAD_MARKER_PREFIX) == QUOTED_PAYLOAD
    assert tracker_jobs.filed_item(KEY, "a title", outside,
                                   [A_PATH])["category"] == QUOTED_PAYLOAD["category"]


@pytest.mark.parametrize("quoted", sorted(QUOTED))
def test_the_dedupe_answer_attributes_no_path_whose_only_marker_is_fenced(quoted):
    item = tracker_jobs.filed_item(KEY, "a title", QUOTED[quoted](path_marker()), [A_PATH])
    assert item["paths"] == []
    # The control: the same marker outside a block is attributed.
    assert tracker_jobs.filed_item(KEY, "a title", outside_a_block(path_marker()),
                                   [A_PATH])["paths"] == [A_PATH]


@pytest.mark.parametrize("quoted", sorted(QUOTED))
def test_a_storys_region_markers_inside_a_block_are_not_its_region(quoted):
    begin, end = region()
    quoted_region = QUOTED[quoted](f"{begin}\nxyzzy: a quoted projection\n{end}")

    published = tracker_jobs.with_projection(quoted_region, STORY, "xyzzy: the projection")

    # The quoted lines are kept as they were, and the story gains a region of
    # its own outside every block.
    assert published.startswith(quoted_region.rstrip("\n"))
    assert unfenced(published).count(begin) == 1
    assert "xyzzy: the projection" in published
    # The control: the same region outside a block is the story's, and is
    # replaced.
    replaced = tracker_jobs.with_projection(
        outside_a_block(f"{begin}\nxyzzy: a quoted projection\n{end}"), STORY,
        "xyzzy: the projection")
    assert "xyzzy: a quoted projection" not in replaced
    assert replaced.count(begin) == 1


def in_a_code_span(line: str) -> str:
    return f"A brief quoting another's marker as `{line}` in a sentence of its own."


def in_an_indented_block(line: str) -> str:
    return f"A brief showing another's marker as code:\n\n    {line}\n\nIts own words."


#: The quotations a fence reading does not see but GitHub and GitLab show as
#: code: a code span, and a code block indented four spaces after a blank
#: line. Each reader takes a marker only as a line of its own, so neither is
#: read.
QUOTED_INLINE = {"in-a-code-span": in_a_code_span,
                 "in-an-indented-block": in_an_indented_block}


@pytest.mark.parametrize("quoted", sorted(QUOTED_INLINE))
def test_the_dedupe_answer_attributes_no_path_whose_only_marker_is_quoted_in_a_line(quoted):
    body = QUOTED_INLINE[quoted](path_marker())
    assert markdown_fences.closing_fence(body) == ""
    assert tracker_jobs.filed_item(KEY, "a title", body, [A_PATH])["paths"] == []
    # The control: the same marker on a line of its own beside the quotation
    # is attributed, and so is one carrying trailing whitespace.
    for own_line in (path_marker(), f"{path_marker()}  "):
        beside = f"{body}\n\n{own_line}"
        assert tracker_jobs.filed_item(KEY, "a title", beside, [A_PATH])["paths"] == [A_PATH]


def quoted_begin_in_a_code_span() -> str:
    begin, _ = region()
    return f"What the brief says. Its copy of the story starts at `{begin}` on the issue."


def quoted_region_in_an_indented_block() -> str:
    begin, end = region()
    return (f"What the brief says. Its copy of the story looks like this:\n\n"
            f"    {begin}\n    xyzzy: an indented example of a copy\n    {end}")


def a_region_on_lines_of_its_own() -> str:
    begin, end = region()
    return f"What the brief says.\n\n{begin}\nxyzzy: a copy on lines of its own\n{end}"


QUOTED_REGION = {"a-begin-marker-in-a-code-span": quoted_begin_in_a_code_span,
                 "region-markers-in-an-indented-block": quoted_region_in_an_indented_block}


def with_own_markers(text: str) -> str:
    """`text` followed by the body's own key, path and payload markers, each
    on a line of its own."""
    return f"{text}\n\n{key_marker()}\n{path_marker()}\n{payload_marker(RECORDED)}"


def still_carries_its_own_markers(body: str) -> bool:
    return (tracker_jobs.carries_key_marker(body, KEY)
            and tracker_jobs.recorded_payload(body, tracker_jobs.PAYLOAD_MARKER_PREFIX)
            == RECORDED
            and tracker_jobs.filed_item(KEY, "a title", body, [A_PATH])["paths"] == [A_PATH])


@pytest.mark.parametrize("quoted", sorted(QUOTED_REGION))
def test_a_storys_region_markers_quoted_in_a_line_are_not_its_region(quoted):
    """Taken for the region, the quoted begin marker would drop every line
    after it, the body's own markers among them, and the next sync would
    find no key marker on the issue."""
    body = with_own_markers(QUOTED_REGION[quoted]())
    assert markdown_fences.closing_fence(body) == ""

    once = tracker_jobs.with_projection(body, STORY, FIRST)

    # The body is kept whole, its own markers still read, and the story gains
    # one region of its own outside every block.
    assert once.startswith(body)
    assert still_carries_its_own_markers(once)
    assert regions_outside_blocks(once) == (1, 1)
    # The next publish finds that region and replaces it, and the quotation
    # still is not read.
    twice = tracker_jobs.with_projection(once, STORY, SECOND)
    assert twice.startswith(body)
    assert SECOND in twice and FIRST not in twice
    assert still_carries_its_own_markers(twice)
    assert regions_outside_blocks(twice) == (1, 1)
    # The control: the same region markers on lines of their own are the
    # story's region, and what they hold is replaced while the body's own
    # markers are kept.
    replaced = tracker_jobs.with_projection(
        with_own_markers(a_region_on_lines_of_its_own()), STORY, FIRST)
    assert "xyzzy: a copy on lines of its own" not in replaced
    assert still_carries_its_own_markers(replaced)
    assert regions_outside_blocks(replaced) == (1, 1)


# ===========================================================================
# Every writer leaves its markers outside a block
# ===========================================================================

AN_OPEN_BODY = "What the brief says, with code it never closes:\n\n```\nunclosed()"
A_CLOSED_BODY = "What the brief says, with code it closes:\n\n```\nclosed()\n```"


def an_entry(body: str) -> bytes:
    payload = {"title": "xyzzy: a brief with code", "body": body, "paths": [A_PATH],
               "category": "xyzzy-kind"}
    return json.dumps({"key": KEY, "identity": {"kind": "finding"}, "state": "pending",
                       "payload": payload}).encode("utf-8")


def read(question: bytes) -> tracker_jobs.Entry:
    job = tracker_jobs.Job(conftest.tracker_settings(), 60.0, None, {})
    return tracker_jobs.read_entry(job, question)


def test_a_body_leaving_a_block_open_is_filed_with_every_marker_outside_it():
    entry = read(an_entry(AN_OPEN_BODY))
    payload = json.loads(an_entry(AN_OPEN_BODY))["payload"]

    assert markdown_fences.closing_fence(entry.body) == ""
    assert tracker_jobs.carries_key_marker(entry.body, KEY)
    assert tracker_jobs.recorded_payload(entry.body,
                                         tracker_jobs.PAYLOAD_MARKER_PREFIX) == payload
    assert tracker_jobs.filed_item(KEY, entry.title, entry.body, [A_PATH])["paths"] == [A_PATH]
    # The brief's own words are filed whole, ahead of the markers.
    assert entry.body.startswith(AN_OPEN_BODY)
    # The control: the same body with the key marker written straight after
    # it, its block left open, is a body the reading finds no marker on.
    assert not tracker_jobs.carries_key_marker(f"{AN_OPEN_BODY}\n\n{key_marker()}", KEY)


@pytest.mark.parametrize("body", [A_CLOSED_BODY, "Only prose."], ids=["closed", "prose"])
def test_a_body_leaving_no_block_open_is_filed_exactly_as_before(body):
    """The body as a filing composed it before: the brief's words, a blank
    line, and the key marker, with nothing inserted between them."""
    entry = read(an_entry(body))
    assert entry.body.startswith(f"{body}\n\n{key_marker()}\n{path_marker()}\n\n")
    assert tracker_jobs.carries_key_marker(entry.body, KEY)


FIRST = "xyzzy: the story as first published"
SECOND = "xyzzy: the story as published again"
AN_OPEN_PROJECTION = "xyzzy: a projection whose code is never closed\n\n~~~~\nunclosed()"


def regions_outside_blocks(body: str) -> tuple[int, int]:
    begin, end = region()
    lines = unfenced(body)
    return lines.count(begin), lines.count(end)


@pytest.mark.parametrize("left_open", ["the-body", "the-projection"])
def test_a_storys_copy_is_found_and_replaced_where_a_block_was_left_open(left_open):
    body = AN_OPEN_BODY if left_open == "the-body" else "What the brief says."
    first = AN_OPEN_PROJECTION if left_open == "the-projection" else FIRST

    once = tracker_jobs.with_projection(body, STORY, first)
    assert regions_outside_blocks(once) == (1, 1)
    assert markdown_fences.closing_fence(once) == ""

    twice = tracker_jobs.with_projection(once, STORY, SECOND)

    # The next publish found the region and replaced it: one region, holding
    # the second projection and not the first.
    assert regions_outside_blocks(twice) == (1, 1)
    assert SECOND in twice
    assert first not in twice
    assert body in twice
    # Publishing the same projection again changes nothing.
    assert tracker_jobs.with_projection(twice, STORY, SECOND) == twice


@pytest.mark.parametrize("body, projection", [
    ("What the brief says.", FIRST),
    (A_CLOSED_BODY, f"{FIRST}\n\n```\nclosed()\n```"),
], ids=["prose", "closed-blocks"])
def test_a_storys_copy_leaving_no_block_open_is_written_exactly_as_before(body, projection):
    """The composition worked out by hand: the body, a blank line, the begin
    marker, a blank line, the projection, a blank line and the end marker."""
    begin, end = region()
    assert tracker_jobs.with_projection(body, STORY, projection) == (
        f"{body}\n\n{begin}\n\n{projection}\n\n{end}\n")


def test_blocked_by_lines_appended_after_an_open_block_are_read_as_written_next_time():
    """A description carrying no key marker has its Blocked-by lines appended.
    Where it leaves a block open, the block is closed first, so the next
    filing counts them as written rather than appending them again."""
    line = f"{gitlab_tracker.BLOCKED_BY} https://gitlab.invalid/a-group/a-project/-/issues/9"
    description = "A description someone wrote, with code:\n\n```\nunclosed()"

    updated = gitlab_tracker._with_blocked_by(description, [line])

    assert updated is not None
    assert line in unfenced(updated)
    assert gitlab_tracker._with_blocked_by(updated, [line]) is None
    # The control: the line quoted inside the block is not written, so the
    # same description carrying it there still has it added.
    quoted = f"{description}\n{line}"
    assert line not in unfenced(quoted)
    assert gitlab_tracker._with_blocked_by(quoted, [line]) is not None


# ===========================================================================
# An issue whose number cannot be read is never chosen
# ===========================================================================

#: Numbers a service could answer that are not whole numbers, among them a
#: superscript digit, which `str.isdigit` accepts and `int` refuses.
UNREADABLE = {"a-word": "xyzzy", "a-sign": "-3", "a-fraction": "1.5", "digits-and-more": "12a",
              "a-superscript": "²", "empty": "", "null": None, "true": True}


def carrier(number) -> dict:
    return {"number": number, "body": outside_a_block(key_marker())}


def filed_under(issues: list[dict]):
    return tracker_jobs.issue_filed_under(issues, KEY, body="body", number="number")


@pytest.mark.parametrize("unreadable", sorted(UNREADABLE))
def test_an_issue_carrying_the_marker_whose_number_cannot_be_read_makes_the_lookup_fail(
        unreadable):
    """A numbered carrier stands beside it, so dropping the unreadable one
    would have answered the numbered one."""
    value = UNREADABLE[unreadable]
    with pytest.raises(tracker_jobs.UnreadableNumber) as raised:
        filed_under([carrier(7), carrier(value)])
    assert raised.value.value == value
    # The failure a sync reports names the search and the number it could
    # not read.
    words = raised.value.words("xyzzy: the search for the key")
    assert "xyzzy: the search for the key" in words and repr(value) in words


@pytest.mark.parametrize("number", [9, "9"], ids=["a-number", "digits"])
def test_the_same_issue_numbered_is_read_and_the_earliest_carrier_chosen(number):
    """The control for the case above: the same pair, the second numbered
    above the first, answers the first."""
    assert filed_under([carrier(number), carrier(7)])["number"] == 7
    assert filed_under([carrier(number)])["number"] == number


def test_an_issue_not_carrying_the_marker_is_passed_over_whatever_its_number():
    """Only the issues carrying the marker are ordered, so an unreadable
    number on one that does not carry it, or carries it only in a block,
    changes nothing."""
    passed_over = [{"number": "xyzzy", "body": "This issue mentions the key in prose."},
                   {"number": "xyzzy", "body": in_a_closed_block(key_marker())}]
    assert filed_under([*passed_over, carrier(7)])["number"] == 7
    assert filed_under(passed_over) is None
