"""How the harness reports what git said about a command that did not succeed.

This is the one statement of that rule; every place under `orchestration/`,
`scripts/` and `hooks/` that reports git's words reads them through it, so no
two places can come to word one failure two ways.

What a report carries, in order:

- **git's reason first**: what git, or a hook it ran, wrote that git does not
  mark as a warning (a line starting `warning:`) or as advice (a line starting
  `hint:`). The reason is read from the command's error output, or from its
  ordinary output where the error output holds no reason -- a commit with
  nothing to commit, for one, says why on its ordinary output alone;
- **the lines git marks as warnings next**, from either output, so a warning
  is never dropped and never read ahead of the reason. Git for Windows prints
  line-ending warnings before a refusal, and a report that kept git's own
  order would lead with the warning and leave the reason on a line of its own
  in a run's log;
- **advice left out**: a refused push or commit is followed by `hint:` lines
  suggesting commands to run, and a report carrying them would be offering
  commands the harness did not choose.

The report is one line (`said`), or the same lines in the same order for a
caller that lists problems one per line (`said_lines`). Where git said nothing,
the report is the caller's own fallback naming what failed.

The rule takes the finished command whole -- anything carrying `stderr`,
`stdout` and `returncode`, as text or as bytes. A caller reads git's error
output in one of two ways only: through this rule, or in a read that only
builds that finished command and hands it back whole to a caller or to the
rule -- the bounded run's read of the files a command's output was kept in
(`process_tree.run_bounded`), and `_bounded_remote` carrying git's output
into the outcome `_remote_detail` hands here. Neither decides anything from
what git said. It asks no question about which system it is on.
"""

from __future__ import annotations

#: The prefix git puts on a line it marks as a warning.
WARNING = "warning:"

#: The prefix git puts on a line it marks as advice.
ADVICE = "hint:"


def _text(value) -> str:
    """A command's output as text, whether it was captured as text or bytes."""
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", errors="replace")
    return str(value)


def _lines(value) -> list[str]:
    """The non-blank lines of one output, each stripped."""
    return [line.strip() for line in _text(value).splitlines() if line.strip()]


def _marked(line: str, prefix: str) -> bool:
    """Whether git marked the line with this prefix, spelled as git spells it.

    Exact rather than case-folded, so a hook's own `WARNING: refused` is read
    as the hook's reason and not as a warning git added.
    """
    return line.startswith(prefix)


def _reason(lines: list[str]) -> list[str]:
    return [line for line in lines
            if not _marked(line, WARNING) and not _marked(line, ADVICE)]


def _warnings(lines: list[str]) -> list[str]:
    return [line for line in lines if _marked(line, WARNING)]


def said_lines(finished) -> list[str]:
    """What git said, reason first and then warnings, with advice left out.

    Empty where git said nothing but advice, or nothing at all.
    """
    errors = _lines(getattr(finished, "stderr", None))
    output = _lines(getattr(finished, "stdout", None))
    reason = _reason(errors) or _reason(output)
    return reason + _warnings(errors) + _warnings(output)


def said(finished, fallback: str) -> str:
    """What git said, on one line, or the caller's fallback where it said nothing."""
    lines = said_lines(finished)
    return " ".join(lines) if lines else fallback
