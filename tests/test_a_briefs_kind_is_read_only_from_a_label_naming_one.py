"""Validation for #692: a brief's kind is read only from a label naming one.

Where no column holds a brief's kind, its issue shows the kind in a label under
the configured prefix, which somebody may correct. A repository may have labels
of its own under that prefix, or under an empty one every label it has, and one
of those used to be taken for a second kind, so no plan could be made from the
brief and a filing tried again never gave the issue its kind's label. Only a
label whose words after the prefix are a kind the repository's own list
declares, or a name one of those kinds replaced, now counts.

Both adapters are driven against their fakes with no part of a brief in a
column, under the default prefix and an empty one, and what is held is:

  * **a fetch** answers the kind the one label naming a kind names, whatever
    other labels stand beside it, and the kind the brief was filed under where
    no label names one. Two labels each naming a kind are the control: they are
    refused, naming both.

  * **a filing tried again** gives an issue showing only an unrelated label its
    kind's label, and an issue showing a kind somebody corrected none, each
    the other's control; and a third try changes nothing.

  * **the list is the repository's own.** A name one of its kinds replaced
    counts as that kind's, for a fetch and for a filing tried again, and counts
    for nothing under the harness's list, which declares neither name. A label
    naming none of the repository's kinds is passed over under its own list
    too, for both, which is what tells that list read from one never read,
    under which every label would count.

  * **a list that cannot be read** leaves every label under the prefix
    counting, beside the same labels under a list that can be.
"""
from __future__ import annotations

import json

import pytest

import conftest
import tracker
from test_a_filed_brief_is_held_once_where_its_tracker_keeps_it import (
    DECLARING_OWN_KIND,
    KIND,
    ON_EACH_TRACKER,
    OWN_KIND,
    REPLACED_KIND,
    Held,
    a_brief,
    a_tracker,
    an_entry,
    as_fetched,
    corrected_value,
)
from test_a_target_declares_the_kinds_its_briefs_are_filed_under import SHIPPED_KINDS
from test_brief_fetch import harness  # noqa: F401 - the fixture harness root
from test_filed_query import CATEGORY_LABEL_PREFIX_SETTING, DEFAULTS

assert conftest.gitlab_setting(CATEGORY_LABEL_PREFIX_SETTING) == CATEGORY_LABEL_PREFIX_SETTING

#: The prefix a kind's label carries: the one both adapters declare, and none.
PREFIXES = {"the-default-prefix": DEFAULTS[CATEGORY_LABEL_PREFIX_SETTING], "an-empty-prefix": ""}
EACH_PREFIX = pytest.mark.parametrize("under", sorted(PREFIXES))

#: What an unrelated label of the repository's own says after the prefix.
UNRELATED = "xyzzy-a-label-about-something-else"


@pytest.fixture
def filed(request, tmp_path, harness) -> tuple[Held, str]:
    """The tracker and the prefix the test's parameters name, one brief filed
    through it, and the address of its issue."""
    prefix = PREFIXES[request.getfixturevalue("under")]
    one = a_tracker(request.getfixturevalue("name"), tmp_path, harness, False).under(
        {CATEGORY_LABEL_PREFIX_SETTING: prefix})
    assert one.kind_label(UNRELATED) == f"{prefix}{UNRELATED}"
    return one, one.file(a_brief())


def showing(one: Held, *kinds: str) -> list[str]:
    """The issue left carrying the adapter's own labels and one under the
    prefix for each of `kinds`, answered as it then carries them."""
    one.set_labels([*one.own_labels()[:1], *(one.kind_label(kind) for kind in kinds)])
    return one.labels()


# ===========================================================================
# A fetch
# ===========================================================================

@EACH_PREFIX
@ON_EACH_TRACKER
def test_a_label_naming_no_kind_changes_nothing_a_fetch_answers(name, under, filed):
    """Beside a corrected kind's label the corrected kind is answered, so the
    label is read and the other is no second one; alone, it leaves the kind the
    brief was filed under, from its marker."""
    one, address = filed
    brief = a_brief()

    showing(one, corrected_value(KIND), UNRELATED)
    corrected = one.fetch(address)
    showing(one, UNRELATED)
    unshown = one.fetch(address)

    assert corrected.fetched, corrected.reason
    assert corrected.brief == as_fetched({**brief, KIND: corrected_value(KIND)})
    assert unshown.fetched, unshown.reason
    assert unshown.brief == as_fetched(brief)

    # The control: a second label naming a kind is refused, naming both, and
    # the unrelated one is named by neither.
    showing(one, brief[KIND], UNRELATED, corrected_value(KIND))
    refused = one.fetch(address)
    assert not refused.fetched
    for kind in (brief[KIND], corrected_value(KIND)):
        assert one.kind_label(kind) in refused.reason, refused.reason
    assert UNRELATED not in refused.reason, refused.reason


# ===========================================================================
# A filing tried again
# ===========================================================================

@EACH_PREFIX
@ON_EACH_TRACKER
def test_a_label_naming_no_kind_does_not_keep_the_kinds_label_off_a_filing_tried_again(
        name, under, filed):
    one, address = filed
    brief = a_brief()
    before = showing(one, UNRELATED)

    assert one.file(brief) == address

    assert sorted(one.labels()) == sorted([*before, one.kind_label(brief[KIND])])
    # A third try finds the kind shown and adds nothing.
    after = one.labels()
    assert one.file(brief) == address
    assert one.labels() == after

    # The control: an issue showing a kind somebody corrected is given none,
    # the unrelated label beside it or not.
    corrected = showing(one, corrected_value(KIND), UNRELATED)
    assert one.file(brief) == address
    assert one.labels() == corrected


# ===========================================================================
# The repository's own list
# ===========================================================================

def under_a_list_declaring_a_kind_of_its_own(one: Held) -> Held:
    """The tracker read under a list of the repository's own: every kind the
    harness ships, and one more, recorded as replacing an older name."""
    return one.naming_its_own_kinds([*SHIPPED_KINDS, DECLARING_OWN_KIND])


@EACH_PREFIX
@ON_EACH_TRACKER
def test_a_name_one_of_the_repositorys_kinds_replaced_counts_as_naming_a_kind(
        name, under, filed):
    """The label naming the replaced name is read, and the brief answered as
    of the kind that replaced it. Under the harness's own list the same label
    names nothing, so the kind the brief was filed under is answered.

    An unrelated label stands beside it throughout. Were the repository's
    list never read, every label under the prefix would count, and that label
    would be a second kind the fetch is refused for."""
    one, address = filed
    own = under_a_list_declaring_a_kind_of_its_own(one)
    showing(one, REPLACED_KIND, UNRELATED)

    read, passed_over = own.fetch(address), one.fetch(address)

    assert read.fetched, read.reason
    assert read.brief[KIND] == OWN_KIND
    assert passed_over.fetched, passed_over.reason
    assert passed_over.brief[KIND] == a_brief()[KIND]

    # Beside the kind's current name it is a second label naming a kind. The
    # unrelated label is not among those the refusal names; that a refusal
    # names it where it does count is shown below, under a list that cannot
    # be read.
    showing(one, OWN_KIND, UNRELATED, REPLACED_KIND)
    refused = own.fetch(address)
    assert not refused.fetched
    for kind in (OWN_KIND, REPLACED_KIND):
        assert one.kind_label(kind) in refused.reason, refused.reason
    assert UNRELATED not in refused.reason, refused.reason


def filed_again_by(one: Held) -> list[str]:
    """The issue's labels once its filing is tried again through `one`, asked
    through the harness's seam, which hands the adapter the configured list."""
    answer = one.ask(tracker.SYNC, an_entry(a_brief()))
    assert answer.returncode == 0, answer.stderr
    return one.labels()


@pytest.mark.parametrize("under", ["the-default-prefix"])
@ON_EACH_TRACKER
def test_a_filing_tried_again_asks_the_repositorys_own_list_whether_a_kind_is_shown(
        name, under, filed):
    """Under the repository's list an issue showing only an unrelated label
    shows no kind: it is given its own kind's label and keeps the other. Were
    that list never read, the unrelated label would count as a kind and
    nothing would be added.

    An issue showing a name one of the repository's kinds replaced already
    shows a kind under that list and is left as it is; under the harness's,
    which declares no such name, it shows none and is given its own."""
    one, _ = filed
    own = under_a_list_declaring_a_kind_of_its_own(one)
    kinds_label = one.kind_label(a_brief()[KIND])

    unrelated = showing(one, UNRELATED)
    assert sorted(filed_again_by(own)) == sorted([*unrelated, kinds_label])

    before = showing(one, REPLACED_KIND)
    assert filed_again_by(own) == before
    assert sorted(filed_again_by(one)) == sorted([*before, kinds_label])


# ===========================================================================
# A list that cannot be read
# ===========================================================================

@EACH_PREFIX
@ON_EACH_TRACKER
def test_where_the_list_of_kinds_cannot_be_read_every_label_under_the_prefix_counts(
        name, under, filed):
    """The configuration names a list that is not there, so which labels name
    a kind is not known: the unrelated label is a second kind for a fetch, and
    for a filing tried again a kind the issue already shows. Each control is
    the same question under the harness's list, which can be read."""
    one, address = filed
    brief = a_brief()
    unreadable = one.naming_its_own_kinds(None)
    showing(one, brief[KIND], UNRELATED)

    refused = unreadable.ask(tracker.QUERY, {"key": address})
    answered = one.ask(tracker.QUERY, {"key": address})

    assert refused.returncode not in (0, None), refused
    for kind in (brief[KIND], UNRELATED):
        assert one.kind_label(kind) in refused.stderr, refused.stderr
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["brief"][KIND] == brief[KIND]

    before = showing(one, UNRELATED)
    assert filed_again_by(unreadable) == before
    assert one.kind_label(brief[KIND]) in filed_again_by(one)
