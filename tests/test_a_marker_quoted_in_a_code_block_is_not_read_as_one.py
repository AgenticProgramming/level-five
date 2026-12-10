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

  * **a fence wherever CommonMark finds one (#673).** Texts from the
    CommonMark specification's sections on list items, block quotes, fenced
    code blocks and HTML blocks, or built on them: a block opened on a list
    item's own line and on a later one, in ordered and nested items, a block
    an item's or a quote's end closes, a closer followed by a tab or
    indented by one, and a fence-like line inside an HTML block, which is no
    fence. Each sits beside the same lines at the top level, answered as
    there. A block left open inside a container is answered no closer,
    beside the closer it would have been answered, which opens a new block
    around the markers after it. A brief whose body ends in each of those
    shapes is filed with every marker read back, and an issue whose brief
    opens a block on a list item's line is found under its key, counted for
    its paths and fetched on GitHub and on GitLab, beside the same issue
    carrying a closer after its body, which is none of those.

  * **the rules that decide where a block stands (#673).** Each is held by a
    text the rule governs beside one it does not, every line's answer worked
    out by hand: a blank line ends the HTML block a tag such as `<details>`
    opens; a lone tag does not interrupt a paragraph; a paragraph's next
    line, left unindented, does not end the list item the paragraph is in;
    an ordered item interrupts a paragraph only where it starts with 1, and
    an empty item never does; five or more spaces after a list marker make
    what follows indented code; an item that begins with a blank line ends
    at a second one; one space after a block quote's marker belongs to the
    marker; and indented code is a block of its own, which a list item may
    follow.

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
    exactly as before. An entry of a brief's list of what to leave alone that
    runs over several lines stays inside its bullet, which ends a block it
    opens, and a list that itself leaves a block open at the top level is
    closed before the markers. Copies whose fences close alone but not after a body
    leaving a raw HTML block open keep their markers outside every block
    through each further publish of either story, beside the same copies
    after a body that closes it. GitLab's Blocked-by lines appended to a
    description leaving a block open are read as written by the next filing.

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
import tracker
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
    # A closing fence may be followed by spaces and tabs alike.
    "a-run-with-a-tab-after-it-closes": (
        "```\ninside\n```\t\nafter", [True, True, True, False]),
    # A tab of indentation counts four columns, so it makes indented code.
    "a-tab-of-indent-opens-nothing": (
        "\t```\nnot inside", [False, False]),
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
    "a-block-closed-by-a-run-with-a-tab-after-it": ("```\ninside\n```\t", ""),
    # A block left open inside a container is closed by the container's end,
    # so none is answered (see LEFT_OPEN_IN_A_CONTAINER below).
    "a-block-left-open-in-a-list-item": ("- ```\n  inside", ""),
    "a-block-left-open-in-a-block-quote": ("> ```\n> inside", ""),
}


F, T = False, True

#: Texts from the CommonMark specification's sections on list items, block
#: quotes, fenced code blocks and HTML blocks, or built on one, each with,
#: for every line, whether it lies inside a fenced code block, worked out by
#: hand from the specification; and beside each, the same lines at the top
#: level — the containers' markers and indentation taken away — with the
#: answer worked out the same way. A pair answering differently is the
#: container deciding where the block ends; a pair answering alike is the
#: block found inside the container as at the top level.
CONTAINED = {
    # The list items section's example of a fenced block among items: opened
    # on the item's own line, its blank lines inside it.
    "a-block-opened-on-a-list-items-line": (
        "- a\n- ```\n  b\n\n\n  ```\n- c", [F, T, T, T, T, T, F],
        "a\n```\nb\n\n\n```\nc", [F, T, T, T, T, T, F]),
    "a-block-opened-on-a-later-line-of-an-item": (
        "- a\n\n  ```\n  b\n  ```\n- c", [F, F, T, T, T, F],
        "a\n\n```\nb\n```\nc", [F, F, T, T, T, F]),
    "a-block-in-an-ordered-item": (
        "1. ```\n   aaa\n   ```\n2. after", [T, T, T, F],
        "```\naaa\n```\nafter", [T, T, T, F]),
    "a-block-in-a-nested-item": (
        "- outer\n  - ```\n    inner\n    ```\n- after", [F, T, T, T, F],
        "outer\n```\ninner\n```\nafter", [F, T, T, T, F]),
    # An unclosed block is closed by the end of the item holding it, where at
    # the top level it runs to the end of the text.
    "a-block-an-items-end-closes": (
        "- ```\n  aaa\n\nbbb", [T, T, T, F],
        "```\naaa\n\nbbb", [T, T, T, T]),
    # The fenced code blocks section's example of the same in a block quote.
    "a-block-a-quotes-end-closes": (
        "> ```\n> aaa\n\nbbb", [T, T, F, F],
        "```\naaa\n\nbbb", [T, T, T, T]),
    "a-block-closed-in-a-quote": (
        "> ```\n> code\n> ```\nafter", [T, T, T, F],
        "```\ncode\n```\nafter", [T, T, T, F]),
    "a-block-in-a-quote-in-an-item": (
        "- > ```\n  > aaa\n- b", [T, T, F],
        "```\naaa\nb", [T, T, T]),
    "a-closer-followed-by-a-tab-in-an-item": (
        "- ```\n  aaa\n  ```\t\n- after", [T, T, T, F],
        "```\naaa\n```\t\nafter", [T, T, T, F]),
    # The item's content starts two columns in, so a tab there leaves a
    # closer indented two columns within the item, which closes; at the top
    # level the same tab is four columns, and the line is no closer.
    "a-closer-indented-by-a-tab-in-an-item": (
        "- ```\n  aaa\n\t```\n- after", [T, T, T, F],
        "```\naaa\n\t```\nafter", [T, T, T, T]),
    # The HTML blocks section: inside an HTML block a fence line is no fence.
    "a-fence-line-in-an-html-block": (
        "<div>\n```\nnot code\n```\n</div>", [F, F, F, F, F],
        "```\nnot code\n```\n</div>", [T, T, T, F]),
    # A raw HTML block runs across a blank line to its end tag, and a fence
    # after that is one.
    "a-fence-line-in-a-raw-html-block": (
        "<pre>\n\n```\nnot code\n</pre>\n```\ncode", [F, F, F, F, F, T, T],
        "\n```\nnot code\n</pre>\n```\ncode", [F, T, T, T, T, F]),
}


@pytest.mark.parametrize("case", sorted(CONTAINED))
def test_a_fence_inside_a_container_is_read_as_commonmark_reads_it(case):
    contained, inside, at_the_top, inside_at_the_top = CONTAINED[case]
    assert markdown_fences.fenced_lines(contained) == inside
    assert markdown_fences.fenced_lines(at_the_top) == inside_at_the_top


#: Rules of CommonMark's that decide whether a fence line opens a block and
#: where that block ends, each with a text the rule governs and, beside it,
#: one it does not, and for each line of both whether it lies inside a fenced
#: code block, worked out by hand. A reading that drops the rule gets one of
#: the two wrong.
RULES = {
    # A blank line ends the HTML block a tag such as <details> opens, so a
    # fence after it is one. Code folded away in an issue is written this way.
    "a-blank-line-ends-an-html-block": (
        "<details>\n\n```\ncode\n```\n\n</details>", [F, F, T, T, T, F, F],
        "<details>\n```\nnot code\n```\n</details>", [F, F, F, F, F]),
    # A line holding one tag alone opens an HTML block after a blank line, and
    # within a paragraph is the paragraph's own.
    "a-lone-tag-does-not-interrupt-a-paragraph": (
        "text\n<b>\n```\ncode\n```", [F, F, T, T, T],
        "text\n\n<b>\n```\nnot code\n```", [F, F, F, F, F, F]),
    # The item is still open after its paragraph's unindented line, so it
    # holds the block and its end closes it.
    "a-paragraphs-unindented-next-line-does-not-end-its-item": (
        "- item\nlazy\n  ```\n  code\nafter", [F, F, T, T, F],
        "item\nlazy\n```\ncode\nafter", [F, F, T, T, T]),
    "an-ordered-item-interrupts-a-paragraph-only-starting-with-1": (
        "text\n1. ```\n   code\nafter", [F, T, T, F],
        "text\n14. ```\n    code\nafter", [F, F, F, F]),
    "an-empty-item-does-not-interrupt-a-paragraph": (
        "\n*\n  ```\n  code\nafter", [F, F, T, T, F],
        "text\n*\n  ```\n  code\nafter", [F, F, T, T, T]),
    # Four spaces after the marker all belong to it; with five, one does and
    # the rest indent the line as code.
    "five-spaces-after-a-list-marker-make-indented-code": (
        "-    ```\n     code\n- after", [T, T, F],
        "-     ```\n  not code\n- after", [F, F, F]),
    "an-item-beginning-blank-ends-at-a-second-blank-line": (
        "-\n  ```\n  code\nafter", [F, T, T, F],
        "-\n\n  ```\n  code\nafter", [F, F, T, T, T]),
    # Four spaces after the quote's marker leave the fence line indented by
    # three; five leave it indented by four, which is code.
    "one-space-after-a-quotes-marker-belongs-to-it": (
        ">    ```\n>    code\n>    ```\nafter", [T, T, T, F],
        ">     ```\n> not code\nafter", [F, F, F]),
    # An item starting with 2 cannot interrupt a paragraph, and indented code
    # is none.
    "indented-code-is-a-block-a-list-item-may-follow": (
        "    shown\n2. ```\n   code\nafter", [F, T, T, F],
        "shown\n2. ```\n   code\nafter", [F, F, F, F]),
}


@pytest.mark.parametrize("case", sorted(RULES))
def test_each_rule_of_commonmarks_is_followed_where_it_governs_and_not_elsewhere(case):
    governed, inside, beside, inside_beside = RULES[case]
    assert markdown_fences.fenced_lines(governed) == inside
    assert markdown_fences.fenced_lines(beside) == inside_beside


#: Texts leaving a block open inside a container, each with the run that
#: opened it.
LEFT_OPEN_IN_A_CONTAINER = {
    "a-list-item": ("Steps:\n\n- ```\n  unclosed()", "```"),
    "a-nested-list-item": ("- outer\n  - ~~~\n    unclosed()", "~~~"),
    "a-block-quote": ("> ```\n> unclosed()", "```"),
}


@pytest.mark.parametrize("case", sorted(LEFT_OPEN_IN_A_CONTAINER))
def test_a_block_left_open_in_a_container_is_answered_no_closer(case):
    """A marker written after a blank line, at the start of its line, ends
    the container and the block inside it, so it is read; a closer appended
    after the text would instead open a new block at the top level, around
    the marker."""
    text, run = LEFT_OPEN_IN_A_CONTAINER[case]
    # The premise: the block is open at the text's end.
    assert markdown_fences.fenced_lines(text)[-1] is True

    assert markdown_fences.closing_fence(text) == ""
    assert tracker_jobs.carries_key_marker(f"{text}\n\n{key_marker()}", KEY)
    # The control: the closer a reading blind to the container would have
    # appended opens a block the marker then stands inside.
    with_a_closer = f"{text}\n{run}\n\n{key_marker()}"
    assert markdown_fences.closing_fence(with_a_closer) == run
    assert not tracker_jobs.carries_key_marker(with_a_closer, KEY)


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


A_KIND = "xyzzy-kind"


def an_entry(body: str, *, not_in_scope: list[str] | None = None) -> bytes:
    payload = {"title": "xyzzy: a brief with code", "body": body, "paths": [A_PATH],
               "category": A_KIND}
    if not_in_scope is not None:
        payload["not_in_scope"] = not_in_scope
    return json.dumps({"key": KEY, "identity": {"kind": "finding"}, "state": "pending",
                       "payload": payload}).encode("utf-8")


def read(question: bytes) -> tracker_jobs.Entry:
    job = tracker_jobs.Job(conftest.tracker_settings(), 60.0, None, {})
    return tracker_jobs.read_entry(job, question)


def category_marker(kind: str = A_KIND) -> str:
    return tracker_jobs.marker_line(f"{tracker_jobs.CATEGORY_MARKER_PREFIX}{kind}")


def assert_every_marker_read_back(body: str) -> None:
    """The key, path and category markers a filing of `an_entry` writes are
    each a line of `body` outside every fenced code block, and each reader
    reads them: the key's, the dedupe's paths and the kind it reports."""
    outside = unfenced(body)
    for marker in (key_marker(), path_marker(), category_marker()):
        assert marker in outside, (marker, body)
    assert tracker_jobs.carries_key_marker(body, KEY)
    item = tracker_jobs.filed_item(KEY, "a title", body, [A_PATH])
    assert item["paths"] == [A_PATH]
    assert item["category"] == A_KIND


def test_a_body_leaving_a_block_open_is_filed_with_every_marker_outside_it():
    entry = read(an_entry(AN_OPEN_BODY))

    assert markdown_fences.closing_fence(entry.body) == ""
    assert_every_marker_read_back(entry.body)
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
    assert entry.body.startswith(f"{body}\n\n{key_marker()}\n{path_marker()}\n")
    assert tracker_jobs.carries_key_marker(entry.body, KEY)


#: Bodies ending in each shape the reading of a fence tells apart, as a
#: brief's body could end, each with the line the filing closes its block
#: with, worked out by hand: a run only for a block left open at the top
#: level, since a container's end closes one left open inside it.
BODY_ENDINGS = {
    "a-block-opened-on-a-list-items-line-left-open": ("Steps:\n\n- ```\n  unclosed()", ""),
    "a-block-opened-on-a-list-items-line-closed": ("Steps:\n\n- ```\n  closed()\n  ```", ""),
    "a-block-on-a-later-line-of-an-item-left-open": ("- a step\n\n  ```\n  unclosed()", ""),
    "a-block-left-open-in-a-nested-item": ("- outer\n  - ~~~\n    unclosed()", ""),
    "a-block-left-open-in-a-block-quote": ("> ```\n> unclosed()", ""),
    "a-closer-followed-by-a-tab": ("```\nclosed()\n```\t", ""),
    "a-closer-indented-by-a-tab-in-an-item": ("- ```\n  closed()\n\t```", ""),
    "a-fence-line-in-an-html-block": ("<div>\n```\n</div>", ""),
    "a-block-left-open-at-the-top-level": ("```\nunclosed()", "```"),
}

#: What a story should leave alone, carried by the filings that list it.
LEAVE_ALONE = ["xyzzy: the parser's public names"]


@pytest.mark.parametrize("listing", [False, True], ids=["alone", "with-what-to-leave-alone"])
@pytest.mark.parametrize("ending", sorted(BODY_ENDINGS))
def test_a_body_ending_in_each_shape_is_filed_with_every_marker_read_back(ending, listing):
    """The brief's words are filed whole and first, a closer added only after
    a block left open at the top level; where the brief lists what a story
    should leave alone, that list follows under its heading; and every
    marker after them is read back, with no block left open at the end."""
    body, closer = BODY_ENDINGS[ending]
    entry = read(an_entry(body, not_in_scope=LEAVE_ALONE if listing else None))

    closed = f"{body}\n{closer}" if closer else body
    assert entry.body.startswith(f"{closed}\n\n")
    assert markdown_fences.closing_fence(entry.body) == ""
    assert_every_marker_read_back(entry.body)
    if listing:
        heading = f"## {tracker_jobs.NOT_IN_SCOPE_HEADING}"
        assert heading in unfenced(entry.body)
        assert any(LEAVE_ALONE[0] in line for line in unfenced(entry.body))
    # The body a fetch reads back is the brief's words as filed, closed.
    assert tracker_jobs.brief_body(entry.body).startswith(closed)


#: A brief's body leaving a raw HTML block open, which runs across blank lines
#: to the tag that closes it.
A_PRE_LEFT_OPEN = "The brief shows a page:\n\n<pre>\nits text"

#: A brief's body and an entry of its list of what to leave alone, each with
#: the bullet the entry is filed as and the line the filing closes the list
#: with, worked out by hand: none where the block the entry opens ends with
#: its bullet, and a run where the list leaves a block open at the top level.
#: The body's `<pre>` is still open at the list, so the bullet's lines up to
#: the tag it quotes are raw HTML, and the fence line after that tag opens a
#: block instead of closing one.
LISTED = {
    "an-entry-opening-a-block-on-a-later-line": (
        "What the brief says.", "xyzzy: the code it shows\n```\nkept()",
        "- xyzzy: the code it shows\n  ```\n  kept()", ""),
    "an-entry-quoting-the-tag-the-body-leaves-open": (
        A_PRE_LEFT_OPEN, "```\n</pre>\n```", "- ```\n  </pre>\n  ```", "```"),
}


@pytest.mark.parametrize("case", sorted(LISTED))
def test_an_entry_to_leave_alone_stays_in_its_bullet_and_the_markers_outside_every_block(case):
    """An entry running over several lines keeps its later lines inside its
    bullet, so a block it opens ends with the bullet and the filing adds
    nothing after it; and where the list itself leaves a block open, the
    filing closes it before the markers. Each case is the other's control for
    the closer: the same composition carries one only where the list needs
    it."""
    body, entry, bullet, closer = LISTED[case]

    filed = read(an_entry(body, not_in_scope=[entry])).body

    listed = f"{body}\n\n## {tracker_jobs.NOT_IN_SCOPE_HEADING}\n\n{bullet}"
    closed = f"{listed}\n{closer}" if closer else listed
    assert filed.startswith(f"{closed}\n\n{key_marker()}\n"), filed
    assert_every_marker_read_back(filed)
    assert tracker_jobs.brief_body(filed) == closed


@pytest.mark.parametrize("ending", sorted(BODY_ENDINGS))
def test_a_storys_copy_beside_text_ending_in_each_shape_is_found_and_replaced(ending):
    """The other writers of markers read a text the same way: a story's copy
    published after a body ending in each shape, and a copy itself ending in
    it, each keeps its region markers outside every block, so the next
    publish finds the region and replaces it."""
    shape, _ = BODY_ENDINGS[ending]
    for body, first in ((shape, FIRST), ("What the brief says.", shape)):
        once = tracker_jobs.with_projection(body, STORY, first)
        assert regions_outside_blocks(once) == (1, 1), once
        assert markdown_fences.closing_fence(once) == ""

        twice = tracker_jobs.with_projection(once, STORY, SECOND)

        assert regions_outside_blocks(twice) == (1, 1), twice
        assert SECOND in twice
        assert tracker_jobs.with_projection(twice, STORY, SECOND) == twice


@pytest.mark.parametrize("ending", sorted(BODY_ENDINGS))
def test_blocked_by_lines_after_a_description_ending_in_each_shape_are_read_as_written(ending):
    """GitLab's Blocked-by lines appended to a description carrying no key
    marker stand outside every block, so the next filing counts them written
    rather than appending them again."""
    shape, _ = BODY_ENDINGS[ending]
    line = f"{gitlab_tracker.BLOCKED_BY} https://gitlab.invalid/a-group/a-project/-/issues/9"

    updated = gitlab_tracker._with_blocked_by(shape, [line])

    assert updated is not None
    assert line in unfenced(updated)
    assert gitlab_tracker._with_blocked_by(updated, [line]) is None


# ---------------------------------------------------------------------------
# An issue whose brief opens a block on a list item's line, on each tracker
# ---------------------------------------------------------------------------

#: A brief's body opening a block on a list item's line and closing it there,
#: which a reading blind to list items took for a block left open.
A_LIST_ITEMS_BODY = "To see it:\n\n- ```\n  run_it()\n  ```\n- then read the last line"

A_LIST_ITEMS_BRIEF = {"title": "xyzzy: a brief whose code sits in a list item",
                      "body": A_LIST_ITEMS_BODY, "paths": [A_PATH], "category": A_KIND}


def a_sync_entry() -> dict:
    return {"key": KEY, "identity": {"kind": "finding"}, "state": "pending",
            "payload": A_LIST_ITEMS_BRIEF}


class GitHub:
    """The GitHub adapter at its defaults, against the fake `gh`."""

    def __init__(self, tmp_path):
        self.tmp_path = tmp_path
        self.environment, self.ledger = conftest.fake_tracker(tmp_path)

    def job(self, job: str, question) -> conftest.TrackerRun:
        return conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                        self.environment, cwd=self.tmp_path)

    def bodies(self) -> list[str]:
        return [one["body"] for one in conftest.tracker_ledger(self.ledger)["issues"]]

    def rewrite_body(self, index: int, body: str) -> None:
        def change(state):
            state["issues"][index]["body"] = body
        conftest.rewrite_tracker_ledger(self.ledger, change)


class GitLab:
    """The GitLab adapter at its defaults, against the fake `glab`."""

    def __init__(self, tmp_path):
        self.tmp_path = tmp_path
        self.environment, self.ledger = conftest.fake_glab(tmp_path)

    def job(self, job: str, question) -> conftest.TrackerRun:
        return conftest.run_gitlab_job(job, question, conftest.gitlab_settings(),
                                       self.environment, cwd=self.tmp_path)

    def bodies(self) -> list[str]:
        return [one["description"] for one in conftest.glab_issues(self.ledger)]

    def rewrite_body(self, index: int, body: str) -> None:
        def change(state):
            state["issues"][index]["description"] = body
        conftest.rewrite_glab_ledger(self.ledger, change)


TRACKERS = {"github": GitHub, "gitlab": GitLab}


def filed_address(answer: conftest.TrackerRun) -> str:
    assert answer.returncode == 0, answer.stderr
    return answer.stdout.strip().splitlines()[-1]


def counted_keys(tracker_: GitHub | GitLab) -> list[str]:
    answer = tracker_.job(tracker.QUERY, {"paths": [A_PATH]})
    assert answer.returncode == 0, answer.stderr
    return [one["key"] for one in json.loads(answer.stdout)["items"]]


@pytest.mark.parametrize("name", sorted(TRACKERS))
def test_an_issue_whose_brief_opens_a_block_on_a_list_item_is_found_counted_and_fetched(
        name, tmp_path):
    held = TRACKERS[name](tmp_path)

    address = filed_address(held.job(tracker.SYNC, a_sync_entry()))
    (filed,) = held.bodies()
    # Filed as CommonMark reads it: the brief's words, a blank line and the
    # markers, with no closer between them to open a block around them.
    assert filed.startswith(f"{A_LIST_ITEMS_BODY}\n\n{key_marker()}\n")

    assert filed_address(held.job(tracker.SYNC, a_sync_entry())) == address
    assert len(held.bodies()) == 1
    assert counted_keys(held) == [address]
    fetched = held.job(tracker.QUERY, {"key": address})
    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout)["brief"]["body"] == A_LIST_ITEMS_BODY

    # The control: the same issue carrying a closer after the brief's words,
    # as a reading blind to list items filed one, holds its markers inside the
    # block that closer opens. It is not counted for its path, and the next
    # sync finds no issue under the key and files a second.
    held.rewrite_body(0, f"{A_LIST_ITEMS_BODY}\n```\n\n{key_marker()}\n{path_marker()}")
    assert counted_keys(held) == []
    assert filed_address(held.job(tracker.SYNC, a_sync_entry())) != address
    assert len(held.bodies()) == 2


FIRST = "xyzzy: the story as first published"
SECOND = "xyzzy: the story as published again"
AN_OPEN_PROJECTION = "xyzzy: a projection whose code is never closed\n\n~~~~\nunclosed()"


def regions_outside_blocks(body: str, story: str = STORY) -> tuple[int, int]:
    begin, end = region(story)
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


#: A second story planned from the same brief, its copy published beside the
#: first's.
ANOTHER_STORY = "story-xyzzy-another"


def a_copy_quoting_both_tags(words: str) -> str:
    """A story's copy quoting `<pre>` and `</pre>`, each in a closed fence."""
    return f"{words}\n\n```\n<pre>\n```\n\nand, where the page ends:\n\n```\n</pre>\n```"


#: A brief's body holding a line `<pre>`, left open or closed by `</pre>`,
#: each with the line the writer closes a copy quoting both tags with, worked
#: out by hand. After an open `<pre>` the copy's lines up to its quoted
#: `</pre>` are raw HTML, so the fence line after that tag opens a block;
#: after a closed one each of the copy's fences closes as it does alone.
BODIES_HOLDING_A_PRE = {
    "a-pre-left-open": (A_PRE_LEFT_OPEN, "```"),
    "a-pre-closed": (f"{A_PRE_LEFT_OPEN}\n</pre>", ""),
}


@pytest.mark.parametrize("case", sorted(BODIES_HOLDING_A_PRE))
def test_storys_copies_published_after_raw_html_keep_their_markers_outside_every_block(case):
    """A story's copy can read differently in place than alone: after a body
    leaving a raw HTML block open, a copy whose every fence is closed leaves
    one open, and an end marker written straight after it stands inside that
    block, where the next publish cannot find it.

    Both stories' copies quote the tags, so taking the first story's earlier
    copy out, as publishing it again does, changes how the second's copy
    reads in the same way. The control is the body that closes its `<pre>`,
    after which the same copies read as they do alone and are written with
    nothing added."""
    body, closer = BODIES_HOLDING_A_PRE[case]
    first = a_copy_quoting_both_tags(FIRST)
    second = a_copy_quoting_both_tags("xyzzy: another story planned from the same brief")
    # The premise: the copy alone leaves no block open, and after the body it
    # leaves open what the case says.
    assert markdown_fences.closing_fence(first) == ""
    assert markdown_fences.closing_fence(f"{body}\n\n{first}") == closer

    once = tracker_jobs.with_projection(body, STORY, first)

    begin, end = region()
    closed = f"{first}\n{closer}" if closer else first
    assert once == f"{body}\n\n{begin}\n\n{closed}\n\n{end}\n"
    assert regions_outside_blocks(once) == (1, 1), once
    assert tracker_jobs.with_projection(once, STORY, first) == once

    both = tracker_jobs.with_projection(once, ANOTHER_STORY, second)
    first_again = tracker_jobs.with_projection(both, STORY, first)
    second_again = tracker_jobs.with_projection(first_again, ANOTHER_STORY, second)

    # Each publish leaves both stories' copies on the issue, each between
    # markers the next publish finds.
    for published in (both, first_again, second_again):
        assert regions_outside_blocks(published) == (1, 1), published
        assert regions_outside_blocks(published, ANOTHER_STORY) == (1, 1), published
        assert first in published and second in published, published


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
