"""Validation for #673: a filed brief is held once, where its tracker keeps it.

When the harness files a brief on GitHub or GitLab, each part of it now lives
in one place the tracker already keeps. The title and the description are the
issue's own. Each part of the brief's classification is in the board column or
scoped label the repository configures for it, or in a hidden marker in the
issue's text where it configures none, and the kind's label is applied only
where no column holds the kind. What a machine matches on — the key, the
paths, the slug and the kind the brief was filed under — is in hidden markers.
No hidden encoded copy of the whole brief is written any longer, so a value
somebody corrects on the board is what the next plan reads. An issue filed
before this still carries its copy, and is read where it holds each part, the
copy only for the rest.

This module drives both adapters against their fakes (`conftest.fake_tracker`
for gh, `conftest.fake_glab` for glab), each with every part of the
classification held in a column — a GitHub board field per part, a GitLab
scope per part — and with none, and where a test says so with some, and
holds:

  * **the round trip.** A brief filed either way is fetched back through the
    harness's own fetch with every part it was filed with, satisfying the
    story-brief schema, its list of what to leave alone in its body under the
    heading, and the block its body left open closed; and the issue carries
    no encoded copy, beside a body carrying one, which the same readers find.
    A brief quoting another issue's markers in a closed code block comes back
    with them, beside its own, which are no part of it. A GitLab brief that
    waits on another issue, or on two, comes back without the line the
    adapter names each in, beside a line of the brief's own worded the same
    way, which comes back; and so does one that reads exactly as the
    adapter's and stands elsewhere in the text. So does a line worded the same
    way that the brief ends on, where the adapter's would stand, whether the
    brief waits on an issue or on nothing.

  * **where each part is held.** With a column, each part is in its column
    and in no marker, and the kind is shown by no label; with none, each part
    is in its marker and the kind is shown by its label. Each half is the
    other's control. Either way the kind it was filed under, the slug and
    each path are each in a marker of their own. Where every part but one has
    a column, that one is in its marker and the rest in their columns, and
    the brief comes back whole; and so it does where a GitHub block names
    every board field and no project, with every part in its marker.

  * **a correction reaches the next fetch.** A value changed in each part's
    column, and, with no category column, a changed kind label, is what the
    next fetch answers, beside the fetch before the change. A corrected kind
    label stays the only one when the entry is synced again, beside an issue
    carrying none, which is given the one filed; and where GitHub's labels
    cannot be read then, the entry waits with none added. A column cleared
    with no marker behind it leaves the brief without that part, and the
    plan is refused naming it. A column configured after filing finds
    nothing there and reads the brief's markers.

  * **the issue's item, found on a GitHub board** among the items the board
    holds, read page by page where the board's filter does not answer it, and
    matched by the issue it stands for: an item past the first page, behind a
    draft and, for one of two issues, behind the other's item, is the one
    read, and each issue is answered from its own; an issue the board
    holds no item for reads no other issue's item and is answered from its
    markers; and an archived item is read as an unarchived one is.

  * **the dedupe.** Each issue's kind is the kind it was filed under, though
    a fetch answers the corrected one, and its summary is the opening of the
    body a fetch answers, which for the short bodies here is the whole of it.

  * **an older issue** carrying an encoded copy is answered each part from
    where the issue holds it — its title, its body, its path markers, its
    columns or its kind label — and the rest from its copy, and satisfies the
    schema. Where a column holds the kind, it is answered ahead of the kind
    label such an issue was filed with and still carries.

  * **a value no marker line can hold** refuses the entry naming the part,
    with nothing written, beside the same entry holding a value a marker can
    hold, which files.

  * **no guess between labels.** Two kind labels, or two labels in one
    GitLab classification scope, fail the fetch naming both, beside one,
    which is answered. A label of the adapter's own that a repository names
    under the kind's prefix is no kind, for a fetch or for an entry synced
    again.

  * **a fetch writes nothing**, beside the filing's writes, which the same
    count sees; on GitHub it reads the board only where a part is held on
    it; and a story's copy published onto the issue is no part of the brief.

A filing that waits on a board field or option it lacks is held where the
board's fields are already driven: `test_filed_query.py`, and
`test_a_brief_names_its_area.py` for the area.

Every value a brief carries is read from its declaration — the story-brief
schema's enums, and the workflows the fixture harness root defines — and
every marker, prefix and setting from where the adapters declare it.
"""
from __future__ import annotations

import json

import pytest

import brief_fetch
import command_transport
import conftest
import gitlab_tracker
import harness_config
import schema_validator
import tracker
import tracker_jobs
from test_brief_fetch import (  # noqa: F401 - the fixture harness root and its idioms
    ALSO_DEFINED,
    PLANNED_UNDER,
    carrying_a_copy,
    encoded_copy_line,
    filed_back,
    harness,
)
from test_filed_query import (
    BRIEF_SHAPE,
    ITEM_ADD_CALL,
    ITEM_EDIT_CALL,
    PROJECT_VIEW_CALL,
    declared_enum,
    gh_column_key,
)
from test_filed_query import setting as github_setting
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    setting as gitlab_setting,
)

CLASSIFICATION = tracker_jobs.CLASSIFICATION
MARKED = tracker_jobs.CLASSIFICATION_MARKER_PREFIXES

#: The part of a brief its kind is, which a column or a kind label shows.
KIND = "category"
assert KIND in CLASSIFICATION, CLASSIFICATION

#: Two areas a brief may name; the schema holds an area to no list.
AREAS = ("xyzzy-area-one", "xyzzy-area-two")


def every_value(part: str) -> tuple:
    """Every value a brief may carry for `part`, as it is declared: the
    schema's enum, the workflows the fixture harness root defines, or the
    areas above."""
    if part == "workflow":
        return (PLANNED_UNDER, ALSO_DEFINED)
    if part == "area":
        return AREAS
    return tuple(declared_enum(part))


def filed_value(part: str):
    return every_value(part)[0]


def corrected_value(part: str):
    """Another value `part` may carry, for a person to correct it to."""
    corrected = every_value(part)[-1]
    assert corrected != filed_value(part), (part, every_value(part))
    return corrected


#: A part of the classification the schema requires that is not the kind: a
#: kind's marker is written on every filing, so only another part is left
#: with nothing behind its column.
A_REQUIRED_PART = next(part for part in CLASSIFICATION
                       if part != KIND and part in BRIEF_SHAPE["required"])

KEY = "xyzzy-a-brief-held-once"
PATHS = ["xyzzy-src/parser.py", "xyzzy-src/lexer.py"]
LEAVE_ALONE = ["xyzzy: the lexer's public names", "xyzzy: the parser's error messages"]

#: A body leaving a block open, and the line that closes it, worked out by
#: hand: the run that opened it.
OPEN_BODY = "What the brief says, with code it never closes:\n\n```\nunclosed()"
CLOSER = "```"


def a_brief(**overrides) -> dict:
    """A brief carrying every part a brief may, each classification part at
    its first declared value."""
    return {"title": "xyzzy: the parser drops the last token",
            "slug": "xyzzy-the-parser-drops-the-last-token",
            "body": OPEN_BODY,
            **{part: filed_value(part) for part in CLASSIFICATION},
            "paths": list(PATHS), "not_in_scope": list(LEAVE_ALONE), **overrides}


def as_fetched(brief: dict) -> dict:
    """`brief` as a fetch answers it once filed, worked out by hand: the block
    its body leaves open closed, and its list of what to leave alone moved
    into its body (`filed_back`)."""
    return filed_back({**brief, "body": f"{brief['body']}\n{CLOSER}"})


def an_entry(payload: dict, key: str = KEY, **more) -> dict:
    """`payload` as a sync is handed it, with whatever else the entry carries,
    such as the issues it waits on, in `more`."""
    return {"key": key, "identity": {"kind": "finding"}, "state": "pending",
            "payload": payload, **more}


def marker(prefix: str, value) -> str:
    return tracker_jobs.marker_line(f"{prefix}{value}")


def marker_values(body: str, prefix: str) -> list[str]:
    return tracker_jobs.marker_values(body, prefix)


# ---------------------------------------------------------------------------
# The two trackers, each with every part in a column or with none
# ---------------------------------------------------------------------------

#: The GitHub board every column is configured on: a field per part of the
#: classification, offering every value that part may carry.
OWNER, NUMBER = "xyzzy-owner", "7"
FIELD_NAMES = {part: f"xyzzy {part}" for part in CLASSIFICATION}
GITHUB_COLUMNS = {github_setting("project"): NUMBER,
                  github_setting("project_owner"): OWNER,
                  **{github_setting(f"{part}_field"): FIELD_NAMES[part]
                     for part in CLASSIFICATION}}


def github_board() -> dict:
    return {f"{OWNER}/{NUMBER}": {
        "id": "PVT_xyzzy-held-once", "title": "the board this module wrote",
        "fields": [{"id": f"PVTSSF_{part}", "name": FIELD_NAMES[part],
                    "type": "SINGLE_SELECT",
                    "options": [{"id": f"opt-{part}-{index}", "name": str(value)}
                                for index, value in enumerate(every_value(part))]}
                   for part in CLASSIFICATION],
        "items": []}}


#: Every call the fake gh records that writes, and every one that reads the
#: board, by the names it records them under.
GITHUB_WRITES = {conftest.ISSUE_CREATE_CALL, conftest.LABEL_ADD_CALL,
                 conftest.LABEL_CREATE_CALL, ITEM_ADD_CALL, ITEM_EDIT_CALL,
                 conftest.DEPENDENCY_ADD_CALL, conftest.ISSUE_CLOSE_CALL,
                 conftest.STATUS_CREATE_CALL}
GITHUB_BOARD_READS = {PROJECT_VIEW_CALL, conftest.BOARD_FIELDS_CALL, conftest.GRAPHQL_CALL,
                      conftest.BOARD_FILTER_CALL, conftest.BOARD_ITEMS_CALL}

#: The scope each part is held under on GitLab where every part has one.
SEPARATOR = gitlab_tracker.SCOPE_SEPARATOR
SCOPES = {part: f"xyzzy-{part}" for part in CLASSIFICATION}
GITLAB_COLUMNS = {gitlab_setting(f"{part}_scope"): SCOPES[part] for part in CLASSIFICATION}


def scoped(part: str, value) -> str:
    return f"{SCOPES[part]}{SEPARATOR}{value}"


#: Where a repository here keeps a list of kinds of its own, and a kind only
#: such a list declares, recorded as replacing an older name.
OWN_KINDS_REL = ".harness/xyzzy-our-kinds.json"
OWN_KIND, REPLACED_KIND = "xyzzy-a-kind-of-our-own", "xyzzy-the-name-it-replaced"
DECLARING_OWN_KIND = {schema_validator.ENTRY_NAME: OWN_KIND,
                      schema_validator.ENTRY_DEFINITION: "a kind only this repository files.",
                      schema_validator.ENTRY_DEFECT: True,
                      schema_validator.ENTRY_REPLACES: [REPLACED_KIND]}


class Held:
    """One adapter against its fake, its settings holding every part of the
    classification in a column (`columns`) or none."""

    def __init__(self, tmp_path, columns: bool):
        self.tmp_path = tmp_path
        self.harness = None
        #: What the configuration holds beside the tracker block.
        self.more: dict = {}
        self.environment, self.ledger = self.fake(tmp_path)
        self.block = dict(self.COLUMNS) if columns else {}
        self.settings = self.read_settings(**self.block)

    def configured(self, columns: bool) -> "Held":
        """The same tracker, read under settings with every column or none."""
        return self.under(self.COLUMNS if columns else {})

    def without(self, setting: str) -> "Held":
        """The same tracker, read under every column's settings but `setting`,
        which is one of them."""
        assert setting in self.COLUMNS, (setting, sorted(self.COLUMNS))
        return self.under({one: value for one, value in self.COLUMNS.items()
                           if one != setting})

    def under(self, block: dict) -> "Held":
        """The same tracker, read under the settings `block` names."""
        other = object.__new__(type(self))
        other.__dict__.update(self.__dict__)
        other.block = dict(block)
        other.settings = self.read_settings(**other.block)
        return other

    def beside(self, more: dict) -> "Held":
        """The same tracker, read under a configuration holding `more` beside
        its tracker block."""
        other = self.under(self.block)
        other.more = dict(more)
        return other

    def naming_its_own_kinds(self, kinds: list[dict] | None) -> "Held":
        """The same tracker, read under a configuration naming the
        repository's own list of kinds, which declares `kinds`, or names a
        file that is not there where `kinds` is None."""
        path = self.tmp_path / OWN_KINDS_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if kinds is not None:
            path.write_text(json.dumps({schema_validator.VOCABULARY_ENTRIES: kinds}),
                            encoding="utf-8")
        return self.beside({harness_config.BRIEF_CATEGORIES_FILE_KEY: OWN_KINDS_REL})

    def config(self) -> dict:
        """The whole configuration the tracker is read under."""
        return {**self.tracker_block(**self.block), **self.more}

    def ask(self, job: str, question) -> conftest.TrackerRun:
        """One job carried out through the harness's own seam under the whole
        configuration, so the adapter is handed what that declares of the
        values a brief's parts may hold, answered as `job` answers one."""
        carrier, problem = tracker.carrier(self.config(), job)
        assert carrier is not None, problem
        outcome = carrier.run(json.dumps(question).encode("utf-8"), 60.0,
                              cwd=str(self.tmp_path), env=self.environment)
        return conftest.TrackerRun(
            outcome.returncode, outcome.stdout.decode("utf-8", "replace"),
            outcome.stderr.decode("utf-8", "replace"), outcome.timed_out)

    def sync(self, payload: dict, key: str = KEY, **more) -> conftest.TrackerRun:
        return self.job(tracker.SYNC, an_entry(payload, key, **more))

    def file(self, payload: dict, key: str = KEY, **more) -> str:
        """`payload` filed, and the address the filing named."""
        answer = self.sync(payload, key, **more)
        assert answer.returncode == 0, answer.stderr
        return answer.stdout.strip().splitlines()[-1]

    def fetch(self, key: str) -> brief_fetch.Fetched:
        """The brief filed under `key`, through the harness's own fetch,
        which holds it to the story-brief schema."""
        with self.environment_set():
            return brief_fetch.fetch(key, self.config(), self.tmp_path, self.harness)

    def resolve(self, key: str) -> brief_fetch.Resolved:
        """What `key` resolves to, through the harness's own resolution."""
        with self.environment_set():
            return brief_fetch.resolve(key, self.config(), self.tmp_path, self.harness)

    def environment_set(self):
        """This process's environment carrying the fake's names and whatever
        the test has told the fake in `environment`, for the harness's own
        fetch and resolution, which hand an adapter this process's."""
        return conftest.tracker_environment(
            self.environment,
            [*self.NAMES, *(one for one in self.CONTROLS if one in self.environment)])

    def dedupe(self) -> list[dict]:
        answer = self.job(tracker.QUERY, {"paths": list(PATHS)})
        assert answer.returncode == 0, answer.stderr
        return json.loads(answer.stdout)["items"]

    def kind_label(self, kind) -> str:
        return f"{self.settings['category_label_prefix']}{kind}"

    def body(self, index: int = 0) -> str:
        return self.issues()[index][self.BODY]

    def labels(self, index: int = 0) -> list[str]:
        return list(self.issues()[index]["labels"])


class OnGitHub(Held):
    COLUMNS = GITHUB_COLUMNS
    BODY = "body"
    NAMES = conftest.FAKE_TRACKER_ENVIRONMENT
    CONTROLS = (conftest.TRACKER_PAGE_SIZE_VARIABLE, conftest.TRACKER_FAIL_VARIABLE)

    @staticmethod
    def column_setting(part: str) -> str:
        """The setting naming the board field `part` is held in."""
        return github_setting(f"{part}_field")

    @staticmethod
    def fake(tmp_path):
        return conftest.fake_tracker(tmp_path, projects=github_board())

    @staticmethod
    def read_settings(**block):
        return conftest.tracker_settings(**block)

    def job(self, job: str, question) -> conftest.TrackerRun:
        return conftest.run_tracker_job(job, question, self.settings, self.environment,
                                        cwd=self.tmp_path)

    @staticmethod
    def tracker_block(**block) -> dict:
        return conftest.tracker_block(**block)

    def calls(self) -> list[str]:
        """Every call the fake was made, by name and in order."""
        return conftest.tracker_attempts(self.ledger)

    def issues(self) -> list[dict]:
        return conftest.tracker_ledger(self.ledger)["issues"]

    @staticmethod
    def _item(state: dict, index: int) -> dict | None:
        url = state["issues"][index]["url"]
        found = [one for one in state["projects"][f"{OWNER}/{NUMBER}"]["items"]
                 if one["url"] == url]
        return found[0] if found else None

    def column(self, part: str, index: int = 0) -> str:
        item = self._item(conftest.tracker_ledger(self.ledger), index) or {}
        return item.get(gh_column_key(FIELD_NAMES[part]), "")

    def set_column(self, part: str, value, index: int = 0) -> None:
        """The issue's item given `value` in `part`'s field, or none there."""
        def change(state):
            item = self._item(state, index)
            item.pop(gh_column_key(FIELD_NAMES[part]), None)
            if value is not None:
                item[gh_column_key(FIELD_NAMES[part])] = str(value)
        conftest.rewrite_tracker_ledger(self.ledger, change)

    def archive(self, index: int = 0) -> None:
        """The issue's item marked archived, as a person or the board's
        auto-archive workflow leaves it."""
        def change(state):
            self._item(state, index)[conftest.BOARD_ITEM_ARCHIVED_KEY] = True
        conftest.rewrite_tracker_ledger(self.ledger, change)

    def hide_from_the_filter(self, index: int = 0) -> None:
        """The issue's item left out of what the board's filter answers, as
        one added moments ago is, while the read of every item still names
        it."""
        def change(state):
            self._item(state, index)[conftest.TRACKER_UNSEEN_BY_THE_FILTER] = True
        conftest.rewrite_tracker_ledger(self.ledger, change)

    def archived(self, index: int = 0) -> bool:
        item = self._item(conftest.tracker_ledger(self.ledger), index) or {}
        return item.get(conftest.BOARD_ITEM_ARCHIVED_KEY) is True

    def set_labels(self, labels: list[str], index: int = 0) -> None:
        def change(state):
            state["issues"][index]["labels"] = list(labels)
        conftest.rewrite_tracker_ledger(self.ledger, change)

    def set_body(self, body: str, index: int = 0) -> None:
        def change(state):
            state["issues"][index]["body"] = body
        conftest.rewrite_tracker_ledger(self.ledger, change)

    def own_labels(self) -> list[str]:
        return [self.settings["label"]]

    def seed_older(self, *, title: str, body: str, labels: list[str],
                   columns: dict) -> str:
        """An issue filed before this story, as somebody has since kept it:
        its title, body and labels, and its item on the board holding
        `columns`; answers its address."""
        seeded = []

        def give(state):
            number = len(state["issues"]) + 1
            url = f"{state['repository']}/issues/{number}"
            state["issues"].append({"number": number, "title": title, "body": body,
                                    "labels": list(labels), "url": url, "state": "OPEN",
                                    "stateReason": None})
            if columns:
                state["projects"][f"{OWNER}/{NUMBER}"]["items"].append(
                    {"id": f"PVTI_older_{number}", "url": url,
                     **{gh_column_key(FIELD_NAMES[part]): str(value)
                        for part, value in columns.items()}})
            seeded.append(url)
        conftest.rewrite_tracker_ledger(self.ledger, give)
        return seeded[0]

    def writes(self) -> list[str]:
        return [one for one in conftest.tracker_attempts(self.ledger) if one in GITHUB_WRITES]

    def board_reads(self) -> list[str]:
        return [one for one in conftest.tracker_attempts(self.ledger)
                if one in GITHUB_BOARD_READS]


class OnGitLab(Held):
    COLUMNS = GITLAB_COLUMNS
    BODY = "description"
    NAMES = conftest.FAKE_GLAB_ENVIRONMENT
    CONTROLS = (conftest.GLAB_FAIL_VARIABLE,)

    @staticmethod
    def column_setting(part: str) -> str:
        """The setting naming the scope `part`'s label is held in."""
        return gitlab_setting(f"{part}_scope")

    @staticmethod
    def fake(tmp_path):
        return conftest.fake_glab(tmp_path)

    @staticmethod
    def read_settings(**block):
        return conftest.gitlab_settings(**block)

    def job(self, job: str, question) -> conftest.TrackerRun:
        return conftest.run_gitlab_job(job, question, self.settings, self.environment,
                                       cwd=self.tmp_path)

    @staticmethod
    def tracker_block(**block) -> dict:
        return conftest.gitlab_block(**block)

    def calls(self) -> list[str]:
        """Every request the fake was made, by name and in order."""
        return [one["call"] for one in conftest.glab_requests(self.ledger)]

    def issues(self) -> list[dict]:
        return conftest.glab_issues(self.ledger)

    def column(self, part: str, index: int = 0) -> str:
        opening = f"{SCOPES[part]}{SEPARATOR}"
        held = [one[len(opening):] for one in self.labels(index) if one.startswith(opening)]
        return held[0] if held else ""

    def _rewrite(self, index: int, **changes) -> None:
        def change(state):
            state["issues"][index].update(changes)
        conftest.rewrite_glab_ledger(self.ledger, change)

    def set_column(self, part: str, value, index: int = 0) -> None:
        """The issue given `value` as `part`'s scoped label, or none in its scope."""
        opening = f"{SCOPES[part]}{SEPARATOR}"
        kept = [one for one in self.labels(index) if not one.startswith(opening)]
        self._rewrite(index, labels=kept + ([scoped(part, value)] if value is not None else []))

    def set_labels(self, labels: list[str], index: int = 0) -> None:
        self._rewrite(index, labels=list(labels))

    def set_body(self, body: str, index: int = 0) -> None:
        self._rewrite(index, description=body)

    def own_labels(self) -> list[str]:
        return [self.settings["label"], self.settings["rejected_label"]]

    def seed_older(self, *, title: str, body: str, labels: list[str],
                   columns: dict) -> str:
        """An issue filed before this story, as somebody has since kept it:
        its title, description and labels, `columns` among them as scoped
        labels; answers its address."""
        number = conftest.seed_glab_issue(
            self.ledger, description=body,
            labels=[*labels, *(scoped(part, value) for part, value in columns.items())])
        index = [one["iid"] for one in self.issues()].index(number)
        self._rewrite(index, title=title)
        return conftest.glab_issue_address(number)

    def writes(self) -> list[str]:
        return [one["call"] for one in conftest.glab_requests(self.ledger)
                if one["method"] != "GET"]

    def board_reads(self) -> list[str]:
        """GitLab holds a brief's columns as labels on the issue itself, so a
        fetch reads no board."""
        return []


TRACKERS = {"github": OnGitHub, "gitlab": OnGitLab}

ON_EACH_TRACKER = pytest.mark.parametrize("name", sorted(TRACKERS))
EITHER_WAY = pytest.mark.parametrize("columns", [True, False],
                                     ids=["every-column", "no-column"])


@pytest.fixture
def held(request, tmp_path, harness):
    """The tracker the test's parameters name, fetching under the fixture
    harness root."""
    made = TRACKERS[request.getfixturevalue("name")](
        tmp_path, request.getfixturevalue("columns"))
    made.harness = harness
    return made


def a_tracker(name: str, tmp_path, harness, columns: bool) -> Held:
    made = TRACKERS[name](tmp_path, columns)
    made.harness = harness
    return made


# ===========================================================================
# The round trip
# ===========================================================================

@EITHER_WAY
@ON_EACH_TRACKER
def test_a_filed_brief_comes_back_as_it_was_filed_and_leaves_no_encoded_copy(
        name, columns, held):
    brief = a_brief()

    address = held.file(brief)
    fetched = held.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)
    body = held.body()
    assert carrying_a_copy(body) == []
    assert tracker_jobs.recorded_payload(body, tracker_jobs.PAYLOAD_MARKER_PREFIX) is None
    # The control: the same readers find and decode a copy on a body that
    # carries one.
    older = f"{body}\n\n{encoded_copy_line(brief)}"
    assert carrying_a_copy(older)
    assert tracker_jobs.recorded_payload(older, tracker_jobs.PAYLOAD_MARKER_PREFIX) == brief


#: Another issue's marker lines, as a brief about the tracker may quote them:
#: its key, a path and its slug, a marker for each part of the classification
#: holding a value other than the one `a_brief` is filed with, and a story's
#: copy between the markers that open and close it.
ANOTHER_ISSUES_LINES = (
    marker(tracker_jobs.KEY_MARKER_PREFIX, "xyzzy-the-key-of-the-issue-quoted"),
    marker(tracker_jobs.PATH_MARKER_PREFIX, "xyzzy-src/the-path-quoted.py"),
    marker(tracker_jobs.SLUG_MARKER_PREFIX, "xyzzy-the-slug-quoted"),
    *(marker(MARKED[part], corrected_value(part)) for part in CLASSIFICATION),
    marker(tracker_jobs.STORY_BEGIN_PREFIX, "story-quoted"),
    "xyzzy: a line of the story's copy quoted",
    marker(tracker_jobs.STORY_END_PREFIX, "story-quoted"))


@EITHER_WAY
@ON_EACH_TRACKER
def test_a_brief_quoting_another_issues_markers_in_a_code_block_comes_back_with_them(
        name, columns, held):
    """A marker counts only outside every fenced code block, so one a brief
    quotes inside a block is the brief's own text: the body a fetch answers
    and the dedupe's summary both carry every quoted line, the story's copy
    among them, and no part of the brief is read from one.

    The control is in the same issue. The filing writes the brief's own
    markers outside every block, and the same body carries none of those, so
    the quoted lines stay for being quoted and not because no marker line is
    taken out."""
    quoted = "\n".join(ANOTHER_ISSUES_LINES)
    brief = a_brief(body="What the brief says of another issue's markers:\n\n"
                         f"{CLOSER}\n{quoted}\n{CLOSER}\n\n"
                         "xyzzy: words of the brief's own after the block")

    address = held.file(brief)
    fetched = held.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == filed_back(brief)
    (item,) = held.dedupe()
    assert item["category"] == brief[KIND]
    assert item["summary"] == fetched.brief["body"]
    own = [marker(tracker_jobs.KEY_MARKER_PREFIX, KEY),
           *(marker(tracker_jobs.PATH_MARKER_PREFIX, one) for one in PATHS),
           marker(tracker_jobs.SLUG_MARKER_PREFIX, brief["slug"]),
           marker(tracker_jobs.CATEGORY_MARKER_PREFIX, brief[KIND])]
    written, answered = held.body().split("\n"), fetched.brief["body"].split("\n")
    assert [line for line in own if line not in written] == []
    assert [line for line in own if line in answered] == []


#: A line of a brief's own, worded as the GitLab adapter words the line it
#: names an issue the brief waits on in.
A_LINE_WORDED_THE_SAME = f"{gitlab_tracker.BLOCKED_BY} xyzzy: the release the parser ships in"

#: The address of an issue no brief here waits on.
AN_ISSUE_NOT_WAITED_ON = conftest.glab_issue_address(9)

#: The text of a brief that waits on another issue, by what a line of its own,
#: ahead of the rest of the text, has in common with the adapter's: no such
#: line, one opening with the same words, and one that reads exactly as the
#: adapter's does, naming an issue the brief does not wait on. Only where that
#: last one stands, away from the key marker, tells it from the adapter's.
WAITING_TEXTS = {"no-line-worded-the-same": OPEN_BODY,
                 "a-line-of-its-own-worded-the-same": f"{A_LINE_WORDED_THE_SAME}\n\n{OPEN_BODY}",
                 "a-line-of-its-own-reading-exactly-as-the-adapters":
                     f"{gitlab_tracker.BLOCKED_BY} {AN_ISSUE_NOT_WAITED_ON}\n\n{OPEN_BODY}"}


@pytest.mark.parametrize("waited_on", [1, 2], ids=["on-one-issue", "on-two-issues"])
@pytest.mark.parametrize("text", sorted(WAITING_TEXTS))
@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@pytest.mark.parametrize("name", ["gitlab"])
def test_a_brief_waiting_on_an_issue_comes_back_without_the_line_the_adapter_wrote(
        name, columns, text, waited_on, held):
    """The GitLab adapter, its dependency link at its default, names each
    issue a brief waits on in a line of the description, above the key
    marker. That line is the adapter's and not the brief's, so neither the
    body a fetch answers nor the dedupe's summary carries it. Where the brief
    waits on two issues the adapter writes a line for each, and only one of
    them stands next to the marker, so a reading that left out that one alone
    would answer the other as the brief's.

    Each brief lists nothing to leave alone, so its own words stand directly
    above the adapter's lines. The briefs whose text holds a line worded the
    same way are the control for what is left out: that line is the brief's
    own and comes back with the rest of it. Where it names an issue's address
    and nothing more, as the adapter's does, only its standing elsewhere than
    directly above the key marker says whose it is, so a reading that went by
    the words alone would drop it."""
    blockers = [conftest.glab_issue_address(conftest.seed_glab_issue(
        held.ledger, description="xyzzy: an issue the brief waits on"))
        for _ in range(waited_on)]
    brief = a_brief(body=WAITING_TEXTS[text], not_in_scope=[])

    address = held.file(brief, blockers=blockers)

    # The premise: the filing wrote a line for each issue waited on into its
    # own description, which the tracker holds after theirs.
    description = held.body(waited_on)
    assert len(set(blockers)) == waited_on, blockers
    assert AN_ISSUE_NOT_WAITED_ON not in blockers, blockers
    for blocker in blockers:
        assert f"{gitlab_tracker.BLOCKED_BY} {blocker}" in description.split("\n"), description
    fetched = held.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)
    (item,) = held.dedupe()
    assert item["summary"] == fetched.brief["body"]


#: Last lines of a brief's own that open as the line the adapter writes does
#: and do not name an issue's address alone, as that line does: words naming
#: no issue; an issue's address with words after it; and an issue named by its
#: number, with nothing after it. The address names a comment on the issue,
#: and what follows a `#` may read as more of the address, so a reading that
#: asks only whether an address stands there would take that line for the
#: adapter's. The number is one word, as the address the adapter writes is, so
#: a reading that asks only whether one word stands there would take that one.
LAST_LINES_WORDED_THE_SAME = {
    "words-naming-no-issue": A_LINE_WORDED_THE_SAME,
    "an-issues-address-and-then-words": (f"{gitlab_tracker.BLOCKED_BY} "
                                         f"{conftest.glab_issue_address(9)}#note_4, "
                                         "which settles the format"),
    "an-issue-by-its-number-alone": f"{gitlab_tracker.BLOCKED_BY} #9"}


@pytest.mark.parametrize("waits", [True, False],
                         ids=["waiting-on-an-issue", "waiting-on-nothing"])
@pytest.mark.parametrize("last", sorted(LAST_LINES_WORDED_THE_SAME))
@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@pytest.mark.parametrize("name", ["gitlab"])
def test_a_briefs_own_last_line_worded_as_the_adapters_comes_back(
        name, columns, last, waits, held):
    """A brief may end on a line of its own that opens with the words the
    GitLab adapter names a blocker with. That line stands where the adapter's
    do, directly above them or, where the brief waits on nothing, above the
    key marker, so only what it says tells it from theirs. It is the brief's
    own: the body a fetch answers and the dedupe's summary both end on it,
    whether or not the brief waits on an issue.

    Each brief lists nothing to leave alone, which would stand between its
    last line and the marker, and leaves no block open, so its body comes
    back exactly as it was filed."""
    blocker = conftest.glab_issue_address(
        conftest.seed_glab_issue(held.ledger, description="xyzzy: an issue a brief may wait on"))
    brief = a_brief(body=f"{OPEN_BODY}\n{CLOSER}\n\n{LAST_LINES_WORDED_THE_SAME[last]}",
                    not_in_scope=[])

    address = held.file(brief, **({"blockers": [blocker]} if waits else {}))

    # The premise: the adapter's own line is in the description exactly where
    # the brief waits on the issue.
    written = f"{gitlab_tracker.BLOCKED_BY} {blocker}" in held.body(1).split("\n")
    assert written is waits, held.body(1)
    fetched = held.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief == filed_back(brief)
    (item,) = held.dedupe()
    assert item["summary"] == fetched.brief["body"]


# ===========================================================================
# Where each part is held
# ===========================================================================

@ON_EACH_TRACKER
def test_each_part_of_a_brief_is_held_in_one_place(name, tmp_path, harness):
    brief = a_brief()
    with_columns = a_tracker(name, tmp_path / "every-column", harness, True)
    with_none = a_tracker(name, tmp_path / "no-column", harness, False)
    with_columns.file(brief)
    with_none.file(brief)

    # Either way, the kind it was filed under, the slug and each path are
    # each held in a marker of their own.
    for one in (with_columns, with_none):
        body = one.body()
        assert marker_values(body, tracker_jobs.CATEGORY_MARKER_PREFIX) == [brief[KIND]]
        assert marker_values(body, tracker_jobs.SLUG_MARKER_PREFIX) == [brief["slug"]]
        assert marker_values(body, tracker_jobs.PATH_MARKER_PREFIX) == PATHS

    # With a column, each part is in its column and in no marker of its own,
    # and no label shows the kind.
    for part in CLASSIFICATION:
        assert with_columns.column(part) == str(brief[part]), part
        if part != KIND:
            assert marker_values(with_columns.body(), MARKED[part]) == [], part
    assert with_columns.kind_label(brief[KIND]) not in with_columns.labels()

    # With none — the control for each absence above — each part is in its
    # marker and in no column, and the kind is shown by its label.
    for part in CLASSIFICATION:
        assert with_none.column(part) == "", part
        if part != KIND:
            assert marker_values(with_none.body(), MARKED[part]) == [str(brief[part])], part
    assert with_none.kind_label(brief[KIND]) in with_none.labels()


@pytest.mark.parametrize("left_out", CLASSIFICATION)
@ON_EACH_TRACKER
def test_a_part_with_no_column_is_held_in_its_marker_while_the_rest_are_in_theirs(
        name, left_out, tmp_path, harness):
    """A repository may name a column for some parts of the classification and
    not for others, as one whose board has no field for the area does. The
    part left out is in its marker and, where it is the kind, shown by its
    label; every other part is in its column; and the brief comes back whole.

    The part left out and the others are read the same way, so each is the
    control for the other: the reading that finds no marker for a part with a
    column finds the one for the part without, and the reading that finds
    that part in no column finds the rest in theirs. The kind's marker is in
    every issue, since it records the kind the brief was filed under, so what
    tells the kind's two places apart is its label."""
    with_every_column = a_tracker(name, tmp_path, harness, True)
    one = with_every_column.without(with_every_column.column_setting(left_out))
    brief = a_brief()

    address = one.file(brief)

    for part in CLASSIFICATION:
        in_a_column = part != left_out
        assert one.column(part) == (str(brief[part]) if in_a_column else ""), part
        in_a_marker = part == KIND or not in_a_column
        assert marker_values(one.body(), MARKED[part]) == \
            ([str(brief[part])] if in_a_marker else []), part
    assert (one.kind_label(brief[KIND]) in one.labels()) is (left_out == KIND), one.labels()
    fetched = one.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)


@pytest.mark.parametrize("name", ["github"])
def test_a_block_naming_every_field_and_no_project_holds_every_part_in_its_marker(
        name, tmp_path, harness):
    """A GitHub board field is a column only on a board, so a block naming a
    field for every part and no project names no column: every part is in its
    marker, the kind is shown by its label, and the brief comes back whole.

    The control for the parts being in no field is the same brief filed with
    the project named as well, the one setting the two blocks differ by,
    which has every part in its field and shows the kind by no label."""
    with_a_project = a_tracker(name, tmp_path / "with-a-project", harness, True)
    with_a_project.file(a_brief())
    one = a_tracker(name, tmp_path / "with-none", harness, True).without(
        github_setting("project"))
    brief = a_brief()

    address = one.file(brief)

    for part in CLASSIFICATION:
        assert one.settings[one.column_setting(part)] == FIELD_NAMES[part], part
        assert marker_values(one.body(), MARKED[part]) == [str(brief[part])], part
        assert one.column(part) == "", part
        assert with_a_project.column(part) == str(brief[part]), part
    assert one.kind_label(brief[KIND]) in one.labels()
    assert with_a_project.kind_label(brief[KIND]) not in with_a_project.labels()
    fetched = one.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)


# ===========================================================================
# A correction reaches the next fetch
# ===========================================================================

@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@ON_EACH_TRACKER
def test_a_value_corrected_in_its_column_is_what_the_next_fetch_answers(name, columns, held):
    brief = a_brief()
    address = held.file(brief)
    # The control: before any correction, the fetch answers what was filed.
    before = held.fetch(address)
    assert before.fetched, before.reason
    assert {part: before.brief[part] for part in CLASSIFICATION} == \
        {part: brief[part] for part in CLASSIFICATION}

    for part in CLASSIFICATION:
        held.set_column(part, corrected_value(part))
    after = held.fetch(address)

    assert after.fetched, after.reason
    assert {part: after.brief[part] for part in CLASSIFICATION} == \
        {part: corrected_value(part) for part in CLASSIFICATION}


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_kind_label_corrected_where_no_column_holds_the_kind_is_what_the_next_fetch_answers(
        name, columns, held):
    brief = a_brief()
    address = held.file(brief)
    filed_label = held.kind_label(brief[KIND])
    assert held.fetch(address).brief[KIND] == brief[KIND]

    held.set_labels([one for one in held.labels() if one != filed_label]
                    + [held.kind_label(corrected_value(KIND))])

    assert held.fetch(address).brief[KIND] == corrected_value(KIND)


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_kind_label_corrected_after_filing_stays_when_the_entry_is_synced_again(
        name, columns, held):
    """An entry is synced again where its filing was left waiting, and its
    issue's kind label may have been corrected meanwhile. The sync leaves
    that label as it is: the label of the kind the brief was filed under put
    back beside it would be a second kind label, which no fetch can read a
    kind from.

    The control is the same sync of the same issue carrying no kind label,
    which applies the label of the kind the brief was filed under, so the
    label is left alone for being corrected and not because a later sync
    applies none."""
    brief = a_brief()
    address = held.file(brief)
    filed_label = held.kind_label(brief[KIND])
    assert filed_label in held.labels()
    others = [one for one in held.labels() if one != filed_label]
    corrected = [*others, held.kind_label(corrected_value(KIND))]
    held.set_labels(corrected)

    assert held.file(brief) == address

    assert held.labels() == corrected
    fetched = held.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief[KIND] == corrected_value(KIND)

    held.set_labels(others)
    assert held.file(brief) == address
    assert sorted(held.labels()) == sorted([*others, filed_label])


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@pytest.mark.parametrize("name", ["github"])
def test_an_entry_synced_again_waits_where_its_issues_labels_cannot_be_read(
        name, columns, held):
    """GitHub's labels are read with a call of their own when an entry is
    synced again. Where that read is refused, whether the kind label was
    corrected is not known, so none is added and the entry waits, naming the
    issue and saying what gh said. The control is the same sync with the read
    answered, which lands."""
    brief = a_brief()
    address = held.file(brief)
    corrected = [one for one in held.labels() if one != held.kind_label(brief[KIND])]
    corrected.append(held.kind_label(corrected_value(KIND)))
    held.set_labels(corrected)

    held.environment[conftest.TRACKER_FAIL_VARIABLE] = conftest.ISSUE_VIEW_CALL
    waiting = held.sync(brief)

    assert waiting.returncode == command_transport.TRANSIENT_EXIT_CODE, waiting
    assert address in waiting.stderr, waiting.stderr
    assert "the stub was told to fail at issue view" in waiting.stderr, waiting.stderr
    assert held.labels() == corrected

    del held.environment[conftest.TRACKER_FAIL_VARIABLE]
    assert held.file(brief) == address
    assert held.labels() == corrected


@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@ON_EACH_TRACKER
def test_a_column_cleared_with_no_marker_behind_it_refuses_the_plan_naming_the_part(
        name, columns, held):
    address = held.file(a_brief())
    assert held.fetch(address).fetched

    held.set_column(A_REQUIRED_PART, None)
    refused = held.fetch(address)

    assert not refused.fetched
    assert A_REQUIRED_PART in refused.reason, refused.reason


@ON_EACH_TRACKER
def test_a_column_configured_after_filing_falls_back_to_the_briefs_markers(
        name, tmp_path, harness):
    filed_on = a_tracker(name, tmp_path, harness, False)
    brief = a_brief()
    address = filed_on.file(brief)

    read_under_columns = filed_on.configured(True)
    # The premise: no column holds any part of the brief.
    assert all(read_under_columns.column(part) == "" for part in CLASSIFICATION)
    fetched = read_under_columns.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)


# ===========================================================================
# The issue's item, found among the items the GitHub board holds
# ===========================================================================

#: The fake's pages, a node each: every connection it answers then arrives
#: over as many pages as it has nodes, so an item standing behind any other
#: on the board is past the first page of the board's items.
A_NODE_A_PAGE = {conftest.TRACKER_PAGE_SIZE_VARIABLE: "1"}

#: The key of a second brief filed onto the same board.
ANOTHER_KEY = "xyzzy-another-brief-on-the-same-board"


def a_draft_at_each_end_of_the_board(held: OnGitHub) -> None:
    """An item put first on the board and one put last, each standing for no
    issue, as a draft does."""
    def give(state):
        items = state["projects"][f"{OWNER}/{NUMBER}"]["items"]
        items.insert(0, {"id": "PVTI_xyzzy-a-draft-first", "url": ""})
        items.append({"id": "PVTI_xyzzy-a-draft-last", "url": ""})
    conftest.rewrite_tracker_ledger(held.ledger, give)


def item_positions(held: OnGitHub) -> dict:
    """Where on the board each issue's item stands, by the issue's index;
    an issue the board holds no item for is not among them."""
    state = conftest.tracker_ledger(held.ledger)
    standing = [one["url"] for one in state["projects"][f"{OWNER}/{NUMBER}"]["items"]]
    return {index: standing.index(issue["url"])
            for index, issue in enumerate(state["issues"]) if issue["url"] in standing}


def classification_of(brief: dict) -> dict:
    return {part: brief.get(part) for part in CLASSIFICATION}


@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@pytest.mark.parametrize("name", ["github"])
def test_an_issues_item_is_found_by_the_issue_it_stands_for_on_whichever_page_holds_it(
        name, columns, held):
    """GitHub's fetch finds the issue's item among the items the board holds,
    read page by page, and reads that item's values and no other's.

    The board holds a draft at each end and, between them, another issue's
    item holding the values its brief was filed with and this issue's item
    holding a value corrected in every column. A page holds one node and the
    drafts are at both ends, so neither issue's item is on the first page
    whichever end the board is read from. A lookup reading only that page
    would find no item, and with every part held in a column nothing else
    holds those parts. A lookup taking the first item it met that stands for
    an issue would answer both issues from one item, so one of the two would
    be answered the other's values, whichever end it began at. The board's
    filter answers neither item, as GitHub's answers none for one added
    moments ago, so a lookup asking the filter alone would find neither."""
    held.environment.update(A_NODE_A_PAGE)
    theirs = held.file(a_brief(), ANOTHER_KEY)
    ours = held.file(a_brief())
    a_draft_at_each_end_of_the_board(held)
    for part in CLASSIFICATION:
        held.set_column(part, corrected_value(part), index=1)
    held.hide_from_the_filter(0)
    held.hide_from_the_filter(1)
    # The premise: the two items stand between the drafts, this issue's behind
    # the other's, which holds the values the brief was filed with.
    positions = item_positions(held)
    assert positions == {0: 1, 1: 2}, positions
    assert {part: held.column(part, index=0) for part in CLASSIFICATION} == \
        {part: str(filed_value(part)) for part in CLASSIFICATION}

    fetched = held.fetch(ours)
    # The board's items arrived over more than one page.
    assert len(conftest.tracker_attempts(held.ledger, conftest.BOARD_ITEMS_CALL)) > 1
    other = held.fetch(theirs)

    assert fetched.fetched, fetched.reason
    assert classification_of(fetched.brief) == \
        {part: corrected_value(part) for part in CLASSIFICATION}
    assert other.fetched, other.reason
    assert classification_of(other.brief) == \
        {part: filed_value(part) for part in CLASSIFICATION}


@pytest.mark.parametrize("name", ["github"])
def test_an_issue_the_board_holds_no_item_for_reads_no_other_issues_item(
        name, tmp_path, harness):
    """An issue the board holds no item for, on a board holding another
    issue's item, is answered nothing from the board: its parts come from its
    own markers and its kind label. That other item holds a value corrected
    in every column, so a fetch answering from it would differ from the brief
    as it was filed."""
    on_the_board = a_tracker(name, tmp_path, harness, True)
    on_the_board.environment.update(A_NODE_A_PAGE)
    on_the_board.file(a_brief(), ANOTHER_KEY)
    for part in CLASSIFICATION:
        on_the_board.set_column(part, corrected_value(part))
    brief = a_brief()
    address = on_the_board.configured(False).file(brief)
    # The premise: the board holds the other issue's item, carrying values
    # the brief was not filed with, and none for this issue. Each half is the
    # other's control: the same reading finds the item the board does hold.
    assert list(item_positions(on_the_board)) == [0]
    assert {part: on_the_board.column(part) for part in CLASSIFICATION} == \
        {part: str(corrected_value(part)) for part in CLASSIFICATION}

    fetched = on_the_board.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)


@pytest.mark.parametrize("archived", [True, False], ids=["archived", "unarchived"])
@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@pytest.mark.parametrize("name", ["github"])
def test_an_archived_item_is_read_as_any_item_the_board_holds(name, columns, archived, held):
    """An issue whose item on the board is archived is answered the values
    its item holds, as an item left unarchived is.

    GitHub leaves an archived item out of the items a board holds unless the
    read asks for archived ones, and the fake does the same. Every part is
    held in a column and corrected there after filing, so a lookup that
    leaves the archived item out finds no item: the fetch then holds only the
    kind it was filed under, from its marker, and nothing for the other
    parts, so it is refused or answers values other than the corrected ones.
    The unarchived case is the control: the same
    brief and corrections, read from an item the default read returns, answer
    the same values."""
    brief = a_brief()
    address = held.file(brief)
    for part in CLASSIFICATION:
        held.set_column(part, corrected_value(part))
    if archived:
        held.archive()
    # The premise: the issue's item is archived in this case and not in its
    # control, and it holds the corrected values either way.
    assert held.archived() is archived
    assert {part: held.column(part) for part in CLASSIFICATION} == \
        {part: str(corrected_value(part)) for part in CLASSIFICATION}

    fetched = held.fetch(address)

    assert fetched.fetched, fetched.reason
    assert classification_of(fetched.brief) == \
        {part: corrected_value(part) for part in CLASSIFICATION}


# ===========================================================================
# The dedupe
# ===========================================================================

@EITHER_WAY
@ON_EACH_TRACKER
def test_the_dedupe_reports_the_kind_filed_under_and_the_body_a_fetch_answers(
        name, columns, held):
    brief = a_brief()
    address = held.file(brief)
    corrected = corrected_value(KIND)
    if columns:
        held.set_column(KIND, corrected)
    else:
        held.set_labels([one for one in held.labels() if one != held.kind_label(brief[KIND])]
                        + [held.kind_label(corrected)])
    fetched = held.fetch(address)
    # The control: the correction is what a fetch answers, so the kind below
    # is not merely whatever the issue shows now.
    assert fetched.brief[KIND] == corrected

    (item,) = held.dedupe()

    assert item["key"] == address
    assert item["category"] == brief[KIND]
    assert item["summary"] == fetched.brief["body"]


# ===========================================================================
# An older issue
# ===========================================================================

@EITHER_WAY
@ON_EACH_TRACKER
def test_an_older_issue_is_read_where_it_holds_each_part_and_from_its_copy_for_the_rest(
        name, columns, held):
    """An issue filed before this story carries its whole brief encoded, and
    holds some parts elsewhere too, where somebody may since have corrected
    them. Each such part differs here from what the copy recorded, so the
    brief answered says which of the two places it was read from.

    The paths are in the issue's path markers, so the copy records another
    path and the markers' are the ones answered. With a column for the kind,
    the issue also carries the kind label those filings applied beside the
    column, naming the kind the copy recorded, while the column holds the
    kind as it was corrected, so a fetch reading the label ahead of the
    column answers the kind nobody means any longer. With no column, the kind
    label is the one corrected."""
    copy = {**a_brief(), "body": "xyzzy: the body as the copy recorded it",
            "paths": ["xyzzy-src/the-path-as-the-copy-recorded-it.py"],
            "blocked_by": [{"key": "xyzzy-a-blocker", "slug": "xyzzy-the-blocker"}]}
    title = "xyzzy: the title as somebody corrected it on the issue"
    text = "xyzzy: the body as somebody corrected it on the issue"
    body = "\n".join([text, "", marker(tracker_jobs.KEY_MARKER_PREFIX, KEY),
                      *(marker(tracker_jobs.PATH_MARKER_PREFIX, one) for one in PATHS),
                      "", encoded_copy_line(copy)])
    corrected = {part: corrected_value(part) for part in CLASSIFICATION}
    if columns:
        address = held.seed_older(title=title, body=body,
                                  labels=[*held.own_labels()[:1], held.kind_label(copy[KIND])],
                                  columns=corrected)
        held_elsewhere = corrected
    else:
        address = held.seed_older(title=title, body=body,
                                  labels=[*held.own_labels()[:1],
                                          held.kind_label(corrected[KIND])],
                                  columns={})
        held_elsewhere = {KIND: corrected[KIND]}
    # The premise: the issue carries a copy of the brief as it was filed.
    assert tracker_jobs.recorded_payload(held.body(), tracker_jobs.PAYLOAD_MARKER_PREFIX) == copy

    fetched = held.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == {**copy, "title": title, "body": text, "paths": PATHS,
                             **held_elsewhere}


# ===========================================================================
# A value no marker line can hold
# ===========================================================================

#: Each value no marker line can hold — one carrying a line break, or the
#: `-->` that would end the comment first — with the part a refusal names
#: and the same value written so a marker can hold it.
UNHOLDABLE = {
    "a-slug-carrying-a-line-break": (
        "slug", {"slug": "xyzzy-one\nxyzzy-two"}, {"slug": "xyzzy-one-xyzzy-two"}),
    "a-path-ending-the-comment": (
        "path", {"paths": ["xyzzy-src/a-->b.py"]}, {"paths": ["xyzzy-src/a-b.py"]}),
    "an-area-carrying-a-carriage-return": (
        "area", {"area": "xyzzy-area\r"}, {"area": "xyzzy-area"}),
    "a-kind-ending-the-comment": (
        KIND, {KIND: "xyzzy-->kind"}, {KIND: "xyzzy-kind"}),
}


@pytest.mark.parametrize("case", sorted(UNHOLDABLE))
@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_value_no_marker_line_can_hold_is_refused_before_anything_is_written(
        name, columns, case, held):
    part, unholdable, holdable = UNHOLDABLE[case]

    refused = held.sync(a_brief(**unholdable))

    assert refused.returncode not in (0, command_transport.TRANSIENT_EXIT_CODE), refused
    assert part in refused.stderr, refused.stderr
    assert held.writes() == []
    assert held.issues() == []
    # The control: the same entry holding a value a marker can hold files,
    # and the same count sees what it writes.
    held.file(a_brief(**holdable))
    assert held.writes()
    assert len(held.issues()) == 1


# ===========================================================================
# No guess between labels
# ===========================================================================

@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_two_kind_labels_fail_the_fetch_naming_both(name, columns, held):
    brief = a_brief()
    address = held.file(brief)
    first, second = held.kind_label(brief[KIND]), held.kind_label(corrected_value(KIND))
    # The control: the adapter's own labels beside one kind label are no
    # second kind, and the fetch answers that one.
    held.set_labels([*held.own_labels(), second])
    assert held.fetch(address).brief[KIND] == corrected_value(KIND)

    held.set_labels([*held.own_labels(), first, second])
    refused = held.fetch(address)

    assert not refused.fetched
    assert first in refused.reason and second in refused.reason, refused.reason


def own_labels_under(prefix: str) -> dict:
    """By tracker, settings naming labels of the adapter's own under `prefix`,
    and the labels of its own a filing under them then carries, worked out by
    hand: the filing label, and on GitLab the status label too, since a new
    item's column is named for the filing to give it one."""
    filing, status, column = f"{prefix}xyzzy-filed", f"{prefix}xyzzy-status", "xyzzy-inbox"
    return {"github": ({github_setting("label"): filing}, [filing]),
            "gitlab": ({gitlab_setting("label"): filing,
                        gitlab_setting("status_scope"): status,
                        gitlab_setting("new_item_column"): column},
                       [filing, f"{status}{SEPARATOR}{column}"])}


@ON_EACH_TRACKER
def test_a_label_of_the_adapters_own_under_the_kinds_prefix_is_no_kind(name, tmp_path, harness):
    """A repository may name the adapter's own labels under the prefix a
    brief's kind label carries. No column holds the kind here, so the label
    is where a fetch reads it, and one of the adapter's own counted as a kind
    would make every fetch fail for two. An entry synced again asks the same
    question of the issue: with the kind's label taken off, the adapter's own
    are no kind the issue already shows, so the kind's is applied again.

    The control is `test_two_kind_labels_fail_the_fetch_naming_both`, where a
    label under the prefix that is not the adapter's own does count."""
    at_its_defaults = a_tracker(name, tmp_path, harness, False)
    settings, own = own_labels_under(at_its_defaults.settings["category_label_prefix"])[name]
    one = at_its_defaults.under(settings)
    brief = a_brief()
    kind = one.kind_label(brief[KIND])

    address = one.file(brief)

    # The premise: the issue carries the adapter's own labels, each under the
    # kind's prefix, beside the kind's, and no other.
    assert sorted(one.labels()) == sorted([*own, kind])
    fetched = one.fetch(address)
    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)

    one.set_labels(own)
    assert one.file(brief) == address
    assert kind in one.labels()


@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@pytest.mark.parametrize("name", ["gitlab"])
def test_two_labels_in_one_classification_scope_fail_the_fetch_naming_both(
        name, columns, held):
    address = held.file(a_brief())
    first = scoped(A_REQUIRED_PART, filed_value(A_REQUIRED_PART))
    second = scoped(A_REQUIRED_PART, corrected_value(A_REQUIRED_PART))
    # The control: one label in the scope is answered.
    assert first in held.labels()
    assert held.fetch(address).fetched

    held.set_labels([*held.labels(), second])
    refused = held.fetch(address)

    assert not refused.fetched
    assert first in refused.reason and second in refused.reason, refused.reason


# ===========================================================================
# A fetch writes nothing
# ===========================================================================

@EITHER_WAY
@ON_EACH_TRACKER
def test_a_fetch_writes_nothing_and_reads_a_board_only_where_a_part_is_held_on_it(
        name, columns, held):
    address = held.file(a_brief())
    # The control for the absence below: the filing's writes are counted.
    assert held.writes()
    writes, reads = len(held.writes()), len(held.board_reads())

    assert held.fetch(address).fetched

    assert held.writes()[writes:] == []
    if isinstance(held, OnGitHub):
        # Each setting is the other's control: the board is read under every
        # column, and not at all under none.
        assert bool(held.board_reads()[reads:]) is columns


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_storys_copy_published_onto_the_issue_is_no_part_of_the_brief(name, columns, held):
    brief = a_brief()
    address = held.file(brief)
    projection = "xyzzy: the story planned from this brief"
    held.set_body(tracker_jobs.with_projection(held.body(), "story-xyzzy", projection))
    assert projection in held.body()

    fetched = held.fetch(address)

    assert fetched.fetched, fetched.reason
    assert fetched.brief == as_fetched(brief)
