"""story-307 validation: a plan too long for its item is published as its
opening and a link to the committed plan, and one that fits is published whole.

A tracker holds only so much text in one issue's body, and a plan copied onto
its card can be longer than that; until this story such a copy was refused
whole, and since the planned status rode on the same request, the card did not
move either. Now a document question carries, beside the full projection, a
shortened copy — the same heading and statement, the description's opening
paragraphs, and a sentence naming the committed artifact's path and the
revision its push landed at — with that revision, the path and the address the
push went to. Each built-in adapter publishes the whole where it fits under
the limit its service states, and otherwise the shortened copy with a link to
the artifact at that revision on the repository the push address names, by
the one rule `tracker_jobs.fitted_body` holds; where even the shortened copy
would not fit it fails, saying so, and writes nothing.

What is validated here, at three altitudes:

  * **the rule** — `tracker_jobs.fitted_body`, driven with a job and a limit
    this module supplies, at the exact boundary where the whole stops
    fitting; when the link is asked for and what a link that cannot be read
    leaves; and a shortened region and a whole one replacing each other;
  * **the copies** — `item_update.shortened_projection`, composed from the
    opening `own_brief.opening_paragraphs` reads off a story, and what
    `item_update.publish` puts into a document question beside the document,
    against a command this module's sibling writes;
  * **the adapters** — the item job of GitHub's and GitLab's adapters, in this
    process against the suite's fake `gh` and fake `glab`, held to the limit
    each declares (`BODY_LIMIT`), read from the adapter rather than typed.

Every link asserted is one this module works out by hand from the push
address, revision and path it supplied, and every limit is read from where it
is declared or supplied here.

Every absence asserted here sits beside a presence the same reading reports:

  * "the whole was published, not the shortened copy" beside the limit one
    character lower, where the shortened copy is;
  * "the link was not asked for" beside the shortened case, where it was;
  * "the copy carries no link" beside the same copy published with a push
    address naming a repository, which carries one;
  * "nothing was written" for a copy that would not fit beside the fitting
    projection on the same item, which writes;
  * "the shortened copy carries none of the plan's later text" beside the
    full projection of the same plan, which carries it;
  * "a status question carries none of the shortened copy's fields" beside the
    document question given the same values, which carries them all;
  * "no ssh was started" for a push over HTTPS beside the push over SSH, whose
    ssh start the same ledger records.

Nothing here reaches a network: every `gh`, `glab` and `ssh` the adapters start
is the suite's fake, named in the environment they are handed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pytest

import conftest
import github_tracker
import gitlab_tracker
import item_update
import own_brief
import story_coordinator
import tracker
import tracker_jobs
from test_a_planned_story_is_published_onto_its_item import (
    one_question,
    recording,
)

ITEM_JOB = tracker.ITEM
KEY = "https://tracker.invalid/items/xyzzy"
STORY = "story-xyzzy"
REVISION = "0123456789abcdef0123456789abcdef01234567"
PATH = ".harness/stories/story-xyzzy.yaml"
OPENING = ["xyzzy: the plan's opening paragraph, in plain English.",
           "xyzzy: its second paragraph, saying what the work leaves alone."]
SHORTENED = item_update.shortened_projection(STORY, OPENING, PATH, REVISION)
A_BODY = "xyzzy: what the brief says, as it was filed."
A_LINK = "https://xyzzy.invalid/the-whole-plan"

BEGIN = tracker_jobs.marker_line(f"{tracker_jobs.STORY_BEGIN_PREFIX}{STORY}")
END = tracker_jobs.marker_line(f"{tracker_jobs.STORY_END_PREFIX}{STORY}")


def the_region(body: str) -> str:
    """What the story's one region on `body` holds, having required the body
    to carry exactly one region for the story."""
    lines = [line.rstrip() for line in body.split("\n")]
    assert lines.count(BEGIN) == 1 and lines.count(END) == 1, body
    return body.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n")


def linked(copy: str, link: str) -> str:
    """A shortened copy as it is published with `link`."""
    return f"{copy}\n\n{tracker_jobs.link_line(link)}"


# ==========================================================================
# 1. The rule, written once
# ==========================================================================


def a_question(document: str, **given) -> tracker_jobs.ItemQuestion:
    """A document question about `STORY`, carrying the shortened copy, the
    revision and the path unless `given` says otherwise."""
    carried = {"shortened": SHORTENED, "revision": REVISION, "path": PATH,
               "push_address": "", **given}
    return tracker_jobs.ItemQuestion(KEY, STORY, document, "", **carried)


def a_job() -> tracker_jobs.Job:
    return tracker_jobs.Job({}, 60.0, None, {})


class Links:
    """A link callable that counts how many times it was asked."""

    def __init__(self, answer: str = A_LINK, raising: str = ""):
        self.answer = answer
        self.raising = raising
        self.asked = 0

    def __call__(self) -> str:
        self.asked += 1
        if self.raising:
            raise tracker_jobs.Failure(1, self.raising)
        return self.answer


#: A document longer than the shortened copy, so a limit between the two is
#: one the shortened copy fits under and the whole does not.
DOCUMENT = item_update.projection(STORY, "xyzzy: the whole plan. " * 40)
WHOLE = tracker_jobs.with_projection(A_BODY, STORY, DOCUMENT)
assert len(tracker_jobs.with_projection(A_BODY, STORY, linked(SHORTENED, A_LINK))) < len(WHOLE)


def test_the_whole_is_published_where_the_body_then_fits_exactly_and_the_link_is_not_asked():
    """At a limit of exactly the whole body's length the whole is the answer,
    and no link is asked for. The control is one character lower, where the
    shortened copy is published with the link it was asked for."""
    links = Links()

    assert tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT), len(WHOLE),
                                    links) == WHOLE
    assert links.asked == 0

    shortened = tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT),
                                         len(WHOLE) - 1, links)
    assert shortened == tracker_jobs.with_projection(A_BODY, STORY, linked(SHORTENED, A_LINK))
    assert links.asked == 1


@pytest.mark.parametrize("missing", ["revision", "path"])
def test_a_question_naming_no_revision_or_no_path_publishes_the_shortened_copy_unlinked(
        missing):
    """The link names the artifact at a revision, so without either there is
    nothing to link to and the link is never asked for."""
    links = Links()

    answer = tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT, **{missing: ""}),
                                      len(WHOLE) - 1, links)

    assert answer == tracker_jobs.with_projection(A_BODY, STORY, SHORTENED)
    assert links.asked == 0


def test_a_link_naming_no_address_leaves_the_copy_unlinked():
    links = Links(answer="")

    answer = tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT),
                                      len(WHOLE) - 1, links)

    assert links.asked == 1
    assert answer == tracker_jobs.with_projection(A_BODY, STORY, SHORTENED)


def test_a_link_that_cannot_be_read_leaves_the_copy_unlinked_and_says_so():
    """The link is a convenience beside the path and revision the copy names,
    so a read it needed that failed is said and the copy is still published."""
    said = "xyzzy: the repository could not be read"
    job = a_job()

    answer = tracker_jobs.fitted_body(job, A_BODY, a_question(DOCUMENT), len(WHOLE) - 1,
                                      Links(raising=said))

    assert answer == tracker_jobs.with_projection(A_BODY, STORY, SHORTENED)
    assert any(said in line for line in job.err), job.err


def test_a_copy_too_long_even_shortened_fails_saying_so():
    """Under a limit the shortened copy does not fit either, the job fails
    naming the limit, and its words differ from those of a question that
    carried no shortened copy at all, so each says which way it was."""
    limit = len(tracker_jobs.with_projection(A_BODY, STORY, SHORTENED)) - 1

    with pytest.raises(tracker_jobs.Failure) as even_shortened:
        tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT), limit, Links(""))
    with pytest.raises(tracker_jobs.Failure) as none_carried:
        tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT, shortened=""), limit,
                                 Links(""))

    assert str(limit) in even_shortened.value.message
    assert str(limit) in none_carried.value.message
    assert even_shortened.value.message != none_carried.value.message
    # The control: one character more and the shortened copy is published.
    assert tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT), limit + 1,
                                    Links("")) == \
        tracker_jobs.with_projection(A_BODY, STORY, SHORTENED)


def test_a_shortened_region_and_a_whole_one_replace_each_other():
    """Published shortened, then whole, then shortened again: each leaves one
    region for the story, holding only the copy published last, over the
    body as it was filed."""
    shortened_limit = len(WHOLE) - 1

    first = tracker_jobs.fitted_body(a_job(), A_BODY, a_question(DOCUMENT), shortened_limit,
                                     Links(""))
    assert the_region(first) == SHORTENED

    second = tracker_jobs.fitted_body(a_job(), first, a_question(DOCUMENT), len(WHOLE),
                                      Links(""))
    assert the_region(second) == DOCUMENT
    assert second == WHOLE

    third = tracker_jobs.fitted_body(a_job(), second, a_question(DOCUMENT), shortened_limit,
                                     Links(""))
    assert the_region(third) == SHORTENED
    assert third == first


# ==========================================================================
# 2. The copies
# ==========================================================================


#: A paragraph past the opening, and a line only the whole plan carries.
PAST_THE_OPENING = "xyzzy: a paragraph past the opening, which only the whole plan carries."
A_LATER_LINE = "xyzzy-a-task-only-the-whole-plan-carries"


def a_story_text() -> str:
    """A plan whose description runs one paragraph past the opening the brief
    and the shortened copy take, and whose tasks carry a line of their own."""
    paragraphs = [f"xyzzy: opening paragraph {number}, wrapped across\n    two lines."
                  for number in range(own_brief.OPENING_PARAGRAPHS_MAX)]
    description = "\n\n    ".join([*paragraphs, PAST_THE_OPENING])
    return (f"story:\n  id: {STORY}\n  title: A plan too long for its card\n"
            f"  description: |\n    {description}\n\ntasks:\n  - {A_LATER_LINE}\n")


def test_the_shortened_copy_opens_as_the_whole_does_and_carries_the_opening_alone():
    """The same heading and statement the full projection opens with, then
    each opening paragraph, and none of what follows the opening — which the
    full projection of the same plan does carry."""
    text = a_story_text()
    parsed = story_coordinator.read_story(text).parsed
    opening = own_brief.opening_paragraphs(parsed)
    assert opening and PAST_THE_OPENING not in opening

    full = item_update.projection(STORY, text)
    shortened = item_update.shortened_projection(STORY, opening, PATH, REVISION)

    assert shortened.startswith(full[:full.index(text)])
    for paragraph in opening:
        assert paragraph in shortened
    assert PAST_THE_OPENING not in shortened and A_LATER_LINE not in shortened
    assert PAST_THE_OPENING in full and A_LATER_LINE in full


def test_the_shortened_copy_names_the_path_and_the_revision_and_the_path_alone_without_one():
    named = item_update.shortened_projection(STORY, OPENING, PATH, REVISION)
    unrevised = item_update.shortened_projection(STORY, OPENING, PATH, "")

    assert PATH in named.splitlines()[-1] and REVISION in named.splitlines()[-1]
    assert PATH in unrevised.splitlines()[-1]
    assert REVISION not in unrevised


def ask(tmp_path, name: str, document: str | None, **given) -> dict:
    """The one question a recording command was asked by one publish."""
    questions = tmp_path / f"questions-{name}"
    command = recording(tmp_path / f"command-{name}", questions)
    answer = item_update.publish(KEY, STORY, document,
                                 {item_update.COMMAND_KEY: conftest.fake_command(command)},
                                 tmp_path, **given)
    assert answer.published is True, answer.reason
    return one_question(questions)["document"]


#: What a document question carries beside the document for a plan too long
#: for its item, each given a value of this module's own.
EVERY_FIELD = {"shortened": SHORTENED, "revision": REVISION, "path": PATH,
               "push_address": "https://xyzzy.invalid/xyzzy-owner/xyzzy-repository.git"}


def test_a_document_question_carries_the_shortened_copys_fields_only_where_given(tmp_path):
    """Every field given is carried as it was given; a field given empty is
    left out rather than sent empty."""
    assert ask(tmp_path, "every", DOCUMENT, **EVERY_FIELD) == {
        "key": KEY, "story_id": STORY, "document": DOCUMENT, **EVERY_FIELD}

    some = {**EVERY_FIELD, "revision": "", "push_address": ""}
    assert ask(tmp_path, "some", DOCUMENT, **some) == {
        "key": KEY, "story_id": STORY, "document": DOCUMENT,
        "shortened": SHORTENED, "path": PATH}


def test_a_status_question_carries_none_of_the_shortened_copys_fields(tmp_path):
    """Given the same values the document question above carries, a status
    question sends the status alone."""
    assert ask(tmp_path, "status", None, status=item_update.PLANNED, **EVERY_FIELD) == {
        "key": KEY, "story_id": STORY, "status": item_update.PLANNED}


# ==========================================================================
# 3. The adapters, each held to the limit it declares
# ==========================================================================


@dataclass(frozen=True)
class Item:
    """One issue on one adapter's fake, and how to publish onto it and read it."""

    environment: dict
    ledger: object
    key: str
    publish: Callable[[dict, dict], conftest.TrackerRun]
    body: Callable[[], str]
    writes: Callable[[], int]


@dataclass(frozen=True)
class Adapter:
    """One built-in adapter: its name, the body limit it declares, and how an
    issue on its fake is made (`on_github`, `on_gitlab`)."""

    name: str
    limit: int
    start: Callable


def on_github(tmp_path, root: str = "") -> Item:
    environment, ledger = conftest.fake_tracker(tmp_path)
    url = conftest.seed_tracker_issue(ledger, body=A_BODY)

    def publish(question: dict, extra: dict) -> conftest.TrackerRun:
        return conftest.run_tracker_job(ITEM_JOB, question, conftest.tracker_settings(),
                                        {**environment, **extra})

    def body() -> str:
        (issue,) = [one for one in conftest.tracker_ledger(ledger)["issues"]
                    if one["url"] == url]
        return issue["body"]

    def writes() -> int:
        return len(conftest.tracker_attempts(ledger, conftest.LABEL_ADD_CALL))

    return Item(environment, ledger, url, publish, body, writes)


def on_gitlab(tmp_path, root: str = "") -> Item:
    environment, ledger = conftest.fake_glab(tmp_path, root=root)
    iid = conftest.seed_glab_issue(ledger, description=A_BODY)
    settings = conftest.gitlab_settings(**{conftest.gitlab_setting("project"):
                                           conftest.GLAB_REMOTE_PROJECT})

    def publish(question: dict, extra: dict) -> conftest.TrackerRun:
        return conftest.run_gitlab_job(ITEM_JOB, question, settings, {**environment, **extra})

    def body() -> str:
        return conftest.glab_issue(ledger, iid)["description"]

    def writes() -> int:
        return len([one for one in conftest.glab_requests(ledger) if one["method"] != "GET"])

    return Item(environment, ledger, str(iid), publish, body, writes)


GITHUB = Adapter("github", github_tracker.BODY_LIMIT, on_github)
GITLAB = Adapter("gitlab", gitlab_tracker.BODY_LIMIT, on_gitlab)
ADAPTERS = [pytest.param(GITHUB, id=GITHUB.name), pytest.param(GITLAB, id=GITLAB.name)]


def fitting(adapter: Adapter) -> str:
    """A projection whose copy leaves the body well within the limit."""
    return item_update.projection(STORY, "xyzzy: a plan short enough to copy whole.")


def over(adapter: Adapter) -> str:
    """A projection whose copy alone is longer than the adapter's limit."""
    return item_update.projection(STORY, "x" * adapter.limit)


def question_for(item: Item, document: str, *, shortened: str = SHORTENED,
                 push_address: str = "") -> dict:
    asked = {"key": item.key, "story_id": STORY, "document": document,
             "revision": REVISION, "path": PATH}
    if shortened:
        asked["shortened"] = shortened
    if push_address:
        asked["push_address"] = push_address
    return asked


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_projection_that_fits_is_published_whole(adapter, tmp_path):
    item = adapter.start(tmp_path)

    answer = item.publish(question_for(item, fitting(adapter)), {})

    assert answer.returncode == 0, answer.stderr
    body = item.body()
    assert the_region(body) == fitting(adapter)
    assert SHORTENED not in body
    assert body.startswith(A_BODY)
    assert item.writes() == 1


@dataclass(frozen=True)
class Pushed:
    """A push address, what the fake ssh is told for it, the link worked out
    by hand for it at `REVISION` and `PATH`, and the hosts ssh is asked about."""

    adapter: Adapter
    address: str
    link: str
    extra: dict
    ssh_asked: list
    root: str = ""


GH_OWNER_REPOSITORY = "xyzzy-owner/xyzzy-repository"
GH_NICKNAME = "xyzzy-nickname"
GH_REAL_SERVER = "github.real.xyzzy.invalid"
GL_SUB_PATH = "/xyzzy-gitlab"

PUSHED = [
    pytest.param(Pushed(GITHUB, f"https://github.xyzzy.invalid/{GH_OWNER_REPOSITORY}.git",
                        f"https://github.xyzzy.invalid/{GH_OWNER_REPOSITORY}/blob/"
                        f"{REVISION}/{PATH}", {}, []),
                 id="github-over-https"),
    pytest.param(Pushed(GITHUB, f"git@{GH_NICKNAME}:{GH_OWNER_REPOSITORY}.git",
                        f"https://{GH_REAL_SERVER}/{GH_OWNER_REPOSITORY}/blob/"
                        f"{REVISION}/{PATH}",
                        conftest.ssh_connects({GH_NICKNAME: GH_REAL_SERVER}), [GH_NICKNAME]),
                 id="github-over-ssh"),
    pytest.param(Pushed(GITLAB, f"https://{conftest.GLAB_HOST}/{conftest.GLAB_REMOTE_PROJECT}.git",
                        f"https://{conftest.GLAB_HOST}/{conftest.GLAB_REMOTE_PROJECT}/-/blob/"
                        f"{REVISION}/{PATH}", {}, []),
                 id="gitlab-at-the-root-of-its-server"),
    pytest.param(Pushed(GITLAB, f"https://{conftest.GLAB_HOST}{GL_SUB_PATH}/"
                                f"{conftest.GLAB_REMOTE_PROJECT}.git",
                        f"https://{conftest.GLAB_HOST}{GL_SUB_PATH}/"
                        f"{conftest.GLAB_REMOTE_PROJECT}/-/blob/{REVISION}/{PATH}", {}, [],
                        root=GL_SUB_PATH),
                 id="gitlab-under-a-sub-path"),
]


@pytest.mark.parametrize("pushed", PUSHED)
def test_a_projection_over_the_limit_is_published_shortened_and_linked_to_the_pushed_revision(
        pushed, tmp_path):
    """The shortened copy, then a link to the artifact at the revision on the
    repository the push address names, and the body within the limit. An
    address git reaches over SSH has its server read through ssh; one reached
    over HTTPS starts none."""
    adapter = pushed.adapter
    item = adapter.start(tmp_path, root=pushed.root)
    document = over(adapter)

    answer = item.publish(question_for(item, document, push_address=pushed.address),
                          pushed.extra)

    assert answer.returncode == 0, answer.stderr
    body = item.body()
    assert the_region(body) == linked(SHORTENED, pushed.link)
    assert len(body) <= adapter.limit
    assert document not in body
    assert conftest.ssh_hosts_asked(item.environment) == pushed.ssh_asked


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_with_no_push_address_the_shortened_copy_is_published_unlinked(adapter, tmp_path):
    """The copy still names where the whole plan is committed — its path and
    its revision — and carries no link. The linked cases above are the
    control."""
    item = adapter.start(tmp_path)

    answer = item.publish(question_for(item, over(adapter)), {})

    assert answer.returncode == 0, answer.stderr
    region = the_region(item.body())
    assert region == SHORTENED
    assert PATH in region and REVISION in region
    assert len(item.body()) <= adapter.limit


def test_a_link_whose_gitlab_cannot_say_where_it_serves_pages_leaves_the_copy_unlinked(
        tmp_path):
    """The web root the link is read beneath could not be read: the shortened
    copy is published unlinked, the job exits zero, and it says so. The
    control is the same question once the read is answered, which links."""
    item = GITLAB.start(tmp_path)
    address = f"https://{conftest.GLAB_HOST}/{conftest.GLAB_REMOTE_PROJECT}.git"
    asked = question_for(item, over(GITLAB), push_address=address)

    refused = item.publish(asked, {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_USER_READ})

    assert refused.returncode == 0, refused.stderr
    assert the_region(item.body()) == SHORTENED
    assert STORY in refused.stderr

    answered = item.publish(asked, {})
    assert answered.returncode == 0, answered.stderr
    assert the_region(item.body()) == linked(
        SHORTENED, f"https://{conftest.GLAB_HOST}/{conftest.GLAB_REMOTE_PROJECT}/-/blob/"
                   f"{REVISION}/{PATH}")


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_second_publish_of_the_other_form_replaces_the_storys_region(adapter, tmp_path):
    """Whole, then shortened, then whole again: one region each time, holding
    the copy published last, and the brief's own text kept above it."""
    item = adapter.start(tmp_path)

    for document, held in ((fitting(adapter), fitting(adapter)), (over(adapter), SHORTENED),
                           (fitting(adapter), fitting(adapter))):
        answer = item.publish(question_for(item, document), {})
        assert answer.returncode == 0, answer.stderr
        assert the_region(item.body()) == held
        assert item.body().startswith(A_BODY)


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_projection_too_long_even_shortened_fails_saying_so_and_writes_nothing(
        adapter, tmp_path):
    """A shortened copy over the limit too: the job exits non-zero naming the
    limit, nothing is written and the item's body is as it was. The control
    is the fitting projection on the same item, which writes."""
    item = adapter.start(tmp_path)
    before = item.body()
    too_long = item_update.shortened_projection(STORY, ["y" * adapter.limit], PATH, REVISION)

    refused = item.publish(question_for(item, over(adapter), shortened=too_long), {})

    assert refused.returncode not in (0, None), refused
    assert str(adapter.limit) in refused.stderr
    assert item.writes() == 0
    assert item.body() == before

    published = item.publish(question_for(item, fitting(adapter)), {})
    assert published.returncode == 0, published.stderr
    assert item.writes() == 1


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_projection_over_the_limit_carrying_no_shortened_copy_fails_and_writes_nothing(
        adapter, tmp_path):
    """The control is the fitting projection on the same item, which writes."""
    item = adapter.start(tmp_path)
    before = item.body()

    refused = item.publish(question_for(item, over(adapter), shortened=""), {})

    assert refused.returncode not in (0, None), refused
    assert refused.stderr.strip()
    assert item.writes() == 0
    assert item.body() == before

    published = item.publish(question_for(item, fitting(adapter)), {})
    assert published.returncode == 0, published.stderr
    assert item.writes() == 1
