[Section Status Layer]

This applies to the documents the target's configuration names under
`architecture_docs`, and to no other file. Those documents are kept in step
with the code, so most of what they say describes what the code does. Some
of them also hold a design written down before it is built. The marks below
are how such a document tells the two apart, and this layer is the one place
they are defined.

A section is a heading and everything beneath it up to the next heading of
the same or a higher level, so a section holds the subsections beneath it.

A section states its status on the first line beneath its heading that is
not blank. That line opens with one of these marks, written exactly as here:
`*Planned.*` or `*Built.*` — the word in italics, its full stop inside the
italics. The mark may stand alone on that line or open the paragraph that
follows it. These are the marks already in use beneath the section headings
of the documents written to this rule, so a section marked planned before
this layer was written down reads as planned under it.

A section that carries no mark is built. Every section written before this
rule carries none, so every one of them is maintained exactly as it was: kept
in step with the code. A mark covers the subsections beneath it that carry no
mark of their own; a subsection carrying its own mark is governed by its own.

Planned means the section states what the harness is designed to do, not what
the code does: it is intent, and nothing in the code is expected to match it
yet. Built means the section is a description of the code, held to the code
as every unmarked section is.

A planned section is kept as written. A run adds, changes or deletes a planned
section only where its story builds what that section describes, or its plan
asks for that section to be written or changed.

The story that builds what a planned section describes marks that section
built and makes it describe the code as built. Where the story builds only
part of what the section describes, it gives the part it built a section of
its own marked built, and leaves the rest planned, as it was written.

A run breaks this rule when it does any of these:

- adds, changes or deletes a planned section other than where its story
  builds what that section describes or its plan asks for that section to be
  written or changed;
- marks a section built, or strips a section of its mark, where the code does
  not carry out what that section describes;
- leaves a section planned although its story built what the section
  describes.

A line beneath a heading that seems meant as a mark but is not one of the
marks above — a misspelling, another word, a mark not written as shown — is
not a mark. The section is left as it is, and the line is reported wherever
its reader reports.
