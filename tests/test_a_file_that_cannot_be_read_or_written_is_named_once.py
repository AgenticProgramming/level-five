"""A message reporting a file that could not be read or written names the
file once, with the system's own reason, on every system.

The text of an `OSError` carrying a file name repeats that name as a quoted
repr, which on Windows doubles every backslash, so a message that named the
file and then gave the error named it twice and once mangled. A vocabulary
file that cannot be read, and a plan whose brief's key could not be recorded
on it, are each reported with the file named once and the system's reason
after it. The second also says that the brief landed, and under which
reference, because by then it has: only its key could not be recorded.
"""
from __future__ import annotations

import errno
from pathlib import Path
from types import SimpleNamespace

import pytest

import own_brief
import plan_approval
import schema_validator
import story_coordinator

#: What Windows says when it refuses to open a file.
ACCESS_DENIED = "Access is denied"

#: Where the tracker says the brief landed.
REFERENCE = "https://tracker.example/issues/17"


def names_once(text: str, path: Path, reason: str) -> bool:
    """Whether `text` names `path` once, in no second form, and gives `reason`."""
    named = str(path)
    return (text.count(named) == 1 and repr(named) not in text
            and reason in text)


def refused(path: Path) -> PermissionError:
    """A refusal to open `path`, carrying its name as the system's would."""
    return PermissionError(errno.EACCES, ACCESS_DENIED, str(path))


def test_a_vocabulary_that_cannot_be_read_names_its_file_once(tmp_path, monkeypatch):
    path = tmp_path / "kinds.json"
    path.write_text("[]", encoding="utf-8")
    real = Path.read_text

    def read_text(self, *args, **kwargs):
        if self == path:
            raise refused(path)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    with pytest.raises(schema_validator.UnloadableVocabulary) as raised:
        schema_validator.load_vocabulary_file(path)

    assert names_once(str(raised.value), path, ACCESS_DENIED), str(raised.value)
    # The control for the absence just asserted: the message as it was
    # composed before story-287, the path followed by the error, which names
    # the path again, is not taken for one naming its file once.
    before = f"{path} could not be read: {refused(path)}"
    assert not names_once(before, path, ACCESS_DENIED), before


def test_a_plan_whose_key_cannot_be_recorded_says_the_brief_landed_and_names_the_plan_once(
        tmp_path, monkeypatch, capsys):
    plan = tmp_path / "story-900.yaml"
    plan.write_text("story:\n  id: story-900\n", encoding="utf-8")
    # Everything before the recording answers as a landed filing does.
    monkeypatch.setattr(story_coordinator, "read_story",
                        lambda text: SimpleNamespace(parsed={}))
    monkeypatch.setattr(own_brief, "block_of", lambda parsed: {})
    monkeypatch.setattr(own_brief, "compose",
                        lambda parsed, config: ({"title": "a brief"}, ""))
    monkeypatch.setattr(own_brief, "file_and_send",
                        lambda *args, **kwargs: own_brief.Sent(None, REFERENCE))
    monkeypatch.setattr(own_brief.brief_fetch, "resolve",
                        lambda *args, **kwargs: SimpleNamespace(
                            reason="", key="17", label="#17"))

    def record_keys(*args, **kwargs):
        raise refused(plan)

    monkeypatch.setattr(plan_approval, "record_keys", record_keys)

    recorded = own_brief._file_one("l5-plan", plan, {}, tmp_path, tmp_path,
                                   None, "the plan is offered without a key")

    said = capsys.readouterr().out
    assert recorded is False
    assert REFERENCE in said, said
    assert names_once(said, plan, ACCESS_DENIED), said
    # The control for the absence just asserted: the line as it was composed
    # before story-287, which gave the error and so named the plan only inside
    # its quoted repr, is not taken for one naming its file once.
    before = (f"l5-plan: the brief for story-900 could not be filed: "
              f"{refused(plan)}; the plan is offered without a key")
    assert not names_once(before, plan, ACCESS_DENIED), before
