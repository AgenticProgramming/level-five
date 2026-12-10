"""Which lines of a markdown text lie inside fenced code blocks.

The harness writes hidden marker lines into the issues it files and reads
them back, and a marker someone has quoted inside a code block is shown by
GitHub and GitLab as code rather than taken as the comment it looks like. So
every reader of those markers asks this module which lines are fenced and
reads only the others, and every writer asks it what closes a fence the text
before its markers leaves open.

Which lines are fenced is decided as CommonMark decides it, which is how
GitHub and GitLab display a text. The text's blocks are read line by line in
the order CommonMark's own parsing strategy reads them, so a fence is found
wherever CommonMark finds one:

- at the top level, and inside list items — bullet and ordered, nested or
  not — and block quotes, a block opened on a list item's own line or on a
  later one;
- a fence opens on a line indented by at most three columns within its
  container, with a run of three or more backticks or three or more tildes;
  a backtick fence's remainder, its info string, holds no backtick, or the
  line is not a fence;
- it closes on a line indented by at most three columns with a run of the
  same character at least as long as the one that opened it, followed by
  nothing but spaces and tabs;
- where nothing closes it, it runs to the end of its container — a list
  item ends at a line not indented as far as its content, a block quote at
  a line not opening with its marker — and at the top level to the end of
  the text;
- inside an HTML block, and inside an indented code block, a line that looks
  like a fence is not one.

A tab in indentation counts as CommonMark counts it, advancing to the next
column that is a multiple of four, so a line indented by a tab is indented by
four columns. The opening and closing lines belong to the block. Lines are the
text split at each line feed, a carriage return before one dropped, so a text
read on any system is read the same way.

What closes a fence a text leaves open (`closing_fence`) is answered only for
a fence at the top level. A fence left open inside a list item or a block
quote needs no closer: a writer puts its markers after a blank line, at the
start of their lines, and such a line ends the container and every block
inside it, while an appended closer would instead open a new block around
the markers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

#: How many columns of indentation make a line indented code.
_CODE_INDENT = 4
#: A tab advances to the next column that is a multiple of this.
_TAB_STOP = 4
#: The most columns of spaces after a list marker that still belong to it;
#: from this many on, the item's content is indented code.
_MARKER_SPACES = 5

#: A run that opens a fence, at the start of the rest of a line.
_FENCE_OPENING = re.compile(r"`{3,}(?!.*`)|~{3,}")
#: A run that can close a fence, followed by nothing but spaces and tabs.
_FENCE_CLOSING = re.compile(r"(`{3,}|~{3,})[ \t]*$")
_ATX_HEADING = re.compile(r"#{1,6}(?:[ \t]+|$)")
_THEMATIC_BREAK = re.compile(r"(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})$")
_SETEXT_UNDERLINE = re.compile(r"(?:=+|-+)[ \t]*$")
_BULLET_MARKER = re.compile(r"[*+-]")
_ORDERED_MARKER = re.compile(r"([0-9]{1,9})[.)]")

# The seven kinds of HTML block, by the start each opens with, and the end
# each of the first five closes at: CommonMark's "HTML blocks" section.
_TAG_NAME = r"[A-Za-z][A-Za-z0-9-]*"
_ATTRIBUTE = (r"(?:[ \t]+[a-zA-Z_:][a-zA-Z0-9:._-]*"
              r"(?:[ \t]*=[ \t]*(?:[^\"'=<>`\x00-\x20]+|'[^']*'|\"[^\"]*\"))?)")
_OPEN_TAG = rf"<{_TAG_NAME}{_ATTRIBUTE}*[ \t]*/?>"
_CLOSE_TAG = rf"</{_TAG_NAME}[ \t]*>"
_BLOCK_TAGS = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|"
    "colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|"
    "form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|"
    "menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|"
    "table|tbody|td|tfoot|th|thead|title|tr|track|ul")
_RAW_TAGS = "pre|script|style|textarea"
_HTML_STARTS = (
    re.compile(rf"<(?:{_RAW_TAGS})(?:[ \t]|>|$)", re.IGNORECASE),
    re.compile(r"<!--"),
    re.compile(r"<\?"),
    re.compile(r"<![A-Za-z]"),
    re.compile(r"<!\[CDATA\["),
    re.compile(rf"</?(?:{_BLOCK_TAGS})(?:[ \t]|/?>|$)", re.IGNORECASE),
    re.compile(rf"(?:{_OPEN_TAG}|{_CLOSE_TAG})[ \t]*$"),
)
_HTML_ENDS = (
    re.compile(rf"</(?:{_RAW_TAGS})>", re.IGNORECASE),
    re.compile(r"-->"),
    re.compile(r"\?>"),
    re.compile(r">"),
    re.compile(r"\]\]>"),
)
#: The kinds of HTML block that may not interrupt a paragraph, and that a
#: blank line ends, numbered as CommonMark numbers them.
_INTERRUPTS_NO_PARAGRAPH = 7
_ENDED_BY_A_BLANK_LINE = (6, 7)

# The kinds of block the reading tells apart.
_DOCUMENT, _QUOTE, _ITEM = "document", "block quote", "list item"
_FENCE, _INDENTED, _HTML, _PARAGRAPH, _HEADING, _BREAK = (
    "fenced code", "indented code", "html", "paragraph", "heading", "thematic break")
_CONTAINERS = (_DOCUMENT, _QUOTE, _ITEM)
_TAKES_LINES = (_FENCE, _INDENTED, _HTML, _PARAGRAPH)

# What a block's reading of a line answers.
_CONTINUES, _ENDS, _CLOSED_BY_THIS_LINE = 0, 1, 2
# What a block start answers.
_NO_START, _CONTAINER_START, _LEAF_START = 0, 1, 2


@dataclass
class _Block:
    """One open block: its kind, whether anything was put in it yet, and
    what its kind needs to read the next line."""

    kind: str
    has_child: bool = False
    #: A list item: how far past its container's content its own content
    #: starts, its marker's indentation, the marker and the spaces after it.
    content_offset: int = 0
    #: A fence: the run of characters that opened it.
    run: str = ""
    #: An HTML block: which of the seven kinds it is.
    html: int = 0


class _Reader:
    """A text read block by block, as CommonMark's parsing strategy reads it,
    keeping for each line whether it lies inside a fenced code block."""

    def __init__(self) -> None:
        self.open: list[_Block] = [_Block(_DOCUMENT)]
        self.fenced: list[bool] = []

    # --- where on the line the reading is ---

    def _begin(self, line: str) -> None:
        self.line = line
        self.offset = 0
        self.column = 0

    def _find_next_nonspace(self) -> None:
        index, column = self.offset, self.column
        while index < len(self.line) and self.line[index] in " \t":
            column += 1 if self.line[index] == " " else _TAB_STOP - column % _TAB_STOP
            index += 1
        self.blank = index >= len(self.line)
        self.next_nonspace = index
        self.next_nonspace_column = column
        self.indent = column - self.column
        self.indented = self.indent >= _CODE_INDENT

    def _advance_to_next_nonspace(self) -> None:
        self.offset = self.next_nonspace
        self.column = self.next_nonspace_column

    def _advance(self, count: int, columns: bool) -> None:
        """Move past `count` characters, or `count` columns where `columns`,
        a tab counting to the next tab stop and only partly moved past where
        fewer columns remain to move than it spans."""
        while count > 0 and self.offset < len(self.line):
            if self.line[self.offset] == "\t":
                to_tab = _TAB_STOP - self.column % _TAB_STOP
                if columns:
                    step = min(to_tab, count)
                    self.column += step
                    self.offset += 1 if to_tab <= count else 0
                    count -= step
                else:
                    self.column += to_tab
                    self.offset += 1
                    count -= 1
            else:
                self.offset += 1
                self.column += 1
                count -= 1

    def _at_space_or_tab(self) -> bool:
        return self.offset < len(self.line) and self.line[self.offset] in " \t"

    def _rest(self) -> str:
        return self.line[self.next_nonspace:]

    def _past_quote_marker(self) -> None:
        """Move past a block quote's marker and the one space or tab after it."""
        self._advance_to_next_nonspace()
        self._advance(1, False)
        if self._at_space_or_tab():
            self._advance(1, True)

    # --- the open blocks ---

    @property
    def tip(self) -> _Block:
        return self.open[-1]

    def _close_unmatched(self) -> None:
        if not self.all_closed:
            del self.open[self.last_matched + 1:]
            self.all_closed = True

    def _add(self, block: _Block) -> _Block:
        while self.tip.kind not in _CONTAINERS:
            self.open.pop()
        self.tip.has_child = True
        self.open.append(block)
        return block

    def _lazy(self) -> bool:
        """Whether this line would continue an unmatched paragraph lazily."""
        return not self.all_closed and not self.blank and self.tip.kind == _PARAGRAPH

    def _continues(self, block: _Block) -> int:
        """Whether `block` continues on this line, moving past what it takes
        of the line's start where it does."""
        self._find_next_nonspace()
        if block.kind == _QUOTE:
            if self.indented or self._rest()[:1] != ">":
                return _ENDS
            self._past_quote_marker()
            return _CONTINUES
        if block.kind == _ITEM:
            if self.blank:
                if not block.has_child:
                    return _ENDS
                self._advance_to_next_nonspace()
                return _CONTINUES
            if self.indent >= block.content_offset:
                self._advance(block.content_offset, True)
                return _CONTINUES
            return _ENDS
        if block.kind == _FENCE:
            closing = _FENCE_CLOSING.match(self._rest()) if self.indent <= 3 else None
            if (closing and closing.group(1)[0] == block.run[0]
                    and len(closing.group(1)) >= len(block.run)):
                return _CLOSED_BY_THIS_LINE
            return _CONTINUES
        if block.kind == _INDENTED:
            if self.indented:
                self._advance(_CODE_INDENT, True)
                return _CONTINUES
            if self.blank:
                self._advance_to_next_nonspace()
                return _CONTINUES
            return _ENDS
        if block.kind == _HTML:
            ended = self.blank and block.html in _ENDED_BY_A_BLANK_LINE
            return _ENDS if ended else _CONTINUES
        if block.kind == _PARAGRAPH:
            return _ENDS if self.blank else _CONTINUES
        return _ENDS  # a heading or a thematic break holds one line

    # --- what can start on a line ---

    def _list_item(self, container: _Block) -> _Block | None:
        """The list item the line opens at the reading position, the reading
        moved past its marker and the spaces after it; None where it opens
        none."""
        if self.indented:
            return None
        rest = self._rest()
        ordered = None
        found = _BULLET_MARKER.match(rest)
        if not found:
            ordered = _ORDERED_MARKER.match(rest)
            found = ordered
        if not found:
            return None
        interrupting = container.kind == _PARAGRAPH
        if ordered and interrupting and int(ordered.group(1)) != 1:
            return None
        after = rest[found.end():]
        if after[:1] not in ("", " ", "\t"):
            return None
        if interrupting and not after.strip(" \t"):
            return None
        marker_indent = self.indent
        width = found.end()
        self._advance_to_next_nonspace()
        self._advance(width, True)
        spaces_column, spaces_offset = self.column, self.offset
        while True:
            self._advance(1, True)
            if not (self.column - spaces_column < _MARKER_SPACES and self._at_space_or_tab()):
                break
        spaces = self.column - spaces_column
        if spaces >= _MARKER_SPACES or spaces < 1 or self.offset >= len(self.line):
            self.column, self.offset = spaces_column, spaces_offset
            if self._at_space_or_tab():
                self._advance(1, True)
            padding = width + 1
        else:
            padding = width + spaces
        return _Block(_ITEM, content_offset=marker_indent + padding)

    def _start(self, container: _Block) -> tuple[int, _Block]:
        """Try each block start CommonMark tries, in its order, adding what
        starts to `container`'s branch of the open blocks."""
        self._find_next_nonspace()
        rest = self._rest()
        if not self.indented:
            if rest[:1] == ">":
                self._past_quote_marker()
                self._close_unmatched()
                return _CONTAINER_START, self._add(_Block(_QUOTE))
            if _ATX_HEADING.match(rest):
                self._close_unmatched()
                return _LEAF_START, self._add(_Block(_HEADING))
            opening = _FENCE_OPENING.match(rest)
            if opening:
                self._close_unmatched()
                return _LEAF_START, self._add(_Block(_FENCE, run=opening.group(0)))
            for kind, start in enumerate(_HTML_STARTS, start=1):
                if not start.match(rest):
                    continue
                if kind == _INTERRUPTS_NO_PARAGRAPH and (
                        container.kind == _PARAGRAPH or self._lazy()):
                    continue
                self._close_unmatched()
                return _LEAF_START, self._add(_Block(_HTML, html=kind))
            if container.kind == _PARAGRAPH and _SETEXT_UNDERLINE.match(rest):
                self._close_unmatched()
                container.kind = _HEADING
                return _LEAF_START, container
            if _THEMATIC_BREAK.match(rest):
                self._close_unmatched()
                return _LEAF_START, self._add(_Block(_BREAK))
        item = self._list_item(container)
        if item is not None:
            self._close_unmatched()
            return _CONTAINER_START, self._add(item)
        if self.indented and self.tip.kind != _PARAGRAPH and not self.blank:
            self._advance(_CODE_INDENT, True)
            self._close_unmatched()
            return _LEAF_START, self._add(_Block(_INDENTED))
        return _NO_START, container

    # --- one line ---

    def read(self, line: str) -> None:
        """Read one line, recording whether it lies inside a fenced code block."""
        self._begin(line)
        matched = 0
        for at in range(1, len(self.open)):
            answer = self._continues(self.open[at])
            if answer == _CLOSED_BY_THIS_LINE:
                # A closing fence belongs to the fence it closes.
                self.fenced.append(True)
                del self.open[at:]
                return
            if answer == _ENDS:
                break
            matched = at
        self.last_matched = matched
        self.all_closed = matched == len(self.open) - 1
        container = self.open[matched]

        leaf = container.kind != _PARAGRAPH and container.kind in _TAKES_LINES
        while not leaf:
            started, container = self._start(container)
            if started == _NO_START:
                self._advance_to_next_nonspace()
                break
            leaf = started == _LEAF_START

        if self._lazy():
            self.fenced.append(False)
            return
        self._close_unmatched()
        tip = self.tip
        if tip.kind in _TAKES_LINES:
            self.fenced.append(tip.kind == _FENCE)
            if (tip.kind == _HTML and tip.html <= len(_HTML_ENDS)
                    and _HTML_ENDS[tip.html - 1].search(self.line[self.offset:])):
                self.open.pop()
            return
        self.fenced.append(False)
        if not self.blank and tip.kind in _CONTAINERS:
            self._add(_Block(_PARAGRAPH))

    def open_top_level_fence(self) -> str:
        """The run of the fence the text leaves open at the top level, or ""."""
        if len(self.open) == 2 and self.open[1].kind == _FENCE:
            return self.open[1].run
        return ""


def lines(text: str) -> list[str]:
    """`text` split at each line feed, a carriage return before one dropped:
    the lines every answer here is given for."""
    return [line[:-1] if line.endswith("\r") else line
            for line in (text or "").split("\n")]


def _read(text: str) -> _Reader:
    reader = _Reader()
    for line in lines(text):
        reader.read(line)
    return reader


def fenced_lines(text: str) -> list[bool]:
    """For each line of `text`, whether it lies inside a fenced code block.

    One answer per line, in order, the lines being `text` split at each line
    feed (`lines`); a fence's opening and closing lines are inside it,
    wherever the fence stands: at the top level, in a list item or in a
    block quote.
    """
    return _read(text).fenced


def unfenced_lines(text: str) -> list[str]:
    """The lines of `text` outside every fenced code block, in order, each
    without the carriage return a line feed followed."""
    return [line for line, inside in zip(lines(text), fenced_lines(text))
            if not inside]


def closing_fence(text: str) -> str:
    """The line that closes the fence `text` leaves open at the top level, or
    "" where it leaves none there: the character that opened it, as many
    times as it was written there. A fence left open inside a list item or a
    block quote is answered "", since the container's end closes it."""
    return _read(text).open_top_level_fence()
