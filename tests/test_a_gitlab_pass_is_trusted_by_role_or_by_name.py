"""A recorded pass on GitLab is trusted by its author's role or by name.

The GitLab adapter's lookup trusts a pass only where it succeeded, its text
names exactly the tree asked about and, where asked, a runner beginning with
the prefix, and its author is named in `trusted_accounts` or is a member of
the project, directly or inherited, at `trusted_minimum_role` or above. A
project or group access token posts as a bot user who is a member at the
token's role, so its passes are trusted by that same rule, and naming its user
trusts it whatever its role.

Each case posts through the adapter's own pass job, or seeds a status in the
fake `glab` as some other poster would have, and asks the adapter's lookup.
The fake answers as GitLab does where a wrong design would differ: it answers
only the newest status of a name unless asked for all of them, and it answers
an inherited member only in the member list that includes inherited ones.

The minimum role is set by each case to one in the middle of GitLab's roles,
read from the adapter's own table of them, so a role above it and one below it
both exist; that the declared default governs the lookup is
`tests/test_each_gitlab_setting_governs_what_the_adapter_does.py`'s to hold.
Every untrusted case sits beside a trusted one differing from it in the one
respect it is about.
"""
from __future__ import annotations

import json

import pytest

import conftest
import gitlab_tracker
import tracker
import tracker_jobs

setting = conftest.gitlab_setting

MINIMUM_ROLE = setting("trusted_minimum_role")
TRUSTED_ACCOUNTS = setting("trusted_accounts")
PROJECT = setting("project")
HOST = setting("host")

#: GitLab's roles from the least to the most, as the adapter's table orders
#: them, and one in the middle as the minimum every case sets.
BY_LEVEL = sorted(gitlab_tracker.ROLES, key=gitlab_tracker.ROLES.get)
MINIMUM = BY_LEVEL[len(BY_LEVEL) // 2]
ABOVE = BY_LEVEL[BY_LEVEL.index(MINIMUM) + 1]
BELOW = BY_LEVEL[BY_LEVEL.index(MINIMUM) - 1]
LEAST = BY_LEVEL[0]
BLOCK = {MINIMUM_ROLE: MINIMUM}

COMMIT = "c0ffee" * 6 + "c0ff"
ANOTHER_COMMIT = "decade" * 6 + "deca"
TREE = "7ee5" * 10
ANOTHER_TREE = "b0b5" * 10
RUNNER = "xyzzy-runner 9.8.7"
PREFIX = "xyzzy-runner 9.8."
ANOTHER_PREFIX = "xyzzy-runner 9.9."

MEMBER = "xyzzy-member"
STRANGER = "xyzzy-stranger"
#: An access token's bot user, named as GitLab names one: by the project and
#: a token of its own.
BOT = f"project_{conftest.GLAB_FIRST_PROJECT_ID}_bot_xyzzy"
NESTED = "xyzzy-group/xyzzy-subgroup/xyzzy-project"
A_HOST = "gitlab.xyzzy.invalid"


def a_fake(tmp_path, *, members=(), projects=()):
    """The fake `glab`, with each of `members` — a name, a role and whether it
    is inherited — a member of the project the remote names."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=projects)
    for name, role, inherited in members:
        conftest.seed_glab_member(ledger, name, role, inherited=inherited)
    return environment, ledger


def post(environment, tmp_path, poster: str, *, block=None, question=None):
    posted = conftest.run_gitlab_job(
        tracker.PASS, {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER,
                       **(question or {})},
        conftest.gitlab_settings(**{**BLOCK, **(block or {})}),
        {**environment, conftest.GLAB_POSTS_AS_VARIABLE: poster}, cwd=tmp_path)
    assert posted.returncode == 0, posted.stderr


def look(environment, tmp_path, *, block=None, extra=None, commits=(COMMIT,),
         tree: str = TREE, prefix: str | None = PREFIX, question=None):
    asked = {"tree": tree, "commits": list(commits), **(question or {})}
    if prefix is not None:
        asked["version_prefix"] = prefix
    return conftest.run_gitlab_job(tracker.LOOKUP, asked,
                                   conftest.gitlab_settings(**{**BLOCK, **(block or {})}),
                                   {**environment, **(extra or {})}, cwd=tmp_path)


def trusted_creator(answer: conftest.TrackerRun):
    """Who posted the pass the lookup trusted, or None where it trusted none."""
    if answer.returncode != 0:
        assert answer.stdout.strip() == "", answer.stdout
        return None
    return json.loads(answer.stdout)["creator"]


AUTHORS = [
    pytest.param(MEMBER, (MINIMUM, False), {}, True, id="a-member-at-the-minimum-role"),
    pytest.param(MEMBER, (ABOVE, False), {}, True, id="a-member-above-it"),
    pytest.param(MEMBER, (BELOW, False), {}, False, id="a-member-below-it"),
    pytest.param(MEMBER, (MINIMUM, True), {}, True, id="an-inherited-member-at-it"),
    pytest.param(MEMBER, (BELOW, True), {}, False, id="an-inherited-member-below-it"),
    pytest.param(STRANGER, None, {}, False, id="no-member"),
    pytest.param(STRANGER, None, {TRUSTED_ACCOUNTS: [STRANGER]}, True,
                 id="no-member-named-as-trusted"),
    pytest.param(MEMBER, (LEAST, False), {TRUSTED_ACCOUNTS: [MEMBER]}, True,
                 id="the-least-role-named-as-trusted"),
    pytest.param(BOT, (MINIMUM, False), {}, True, id="an-access-tokens-bot-at-its-role"),
    pytest.param(BOT, (BELOW, False), {}, False, id="an-access-tokens-bot-below-it"),
    pytest.param(BOT, (BELOW, False), {TRUSTED_ACCOUNTS: [BOT]}, True,
                 id="an-access-tokens-bot-named-as-trusted"),
    # GitLab ignores letter case in an account's name, so a name is the
    # account's whichever of the two writes it in other capitals, and one a
    # letter away is another account's.
    pytest.param(STRANGER, None, {TRUSTED_ACCOUNTS: [STRANGER.swapcase()]}, True,
                 id="named-in-other-capitals"),
    pytest.param(STRANGER.title(), None, {TRUSTED_ACCOUNTS: [STRANGER]}, True,
                 id="posting-in-other-capitals"),
    pytest.param(STRANGER, None, {TRUSTED_ACCOUNTS: [f"{STRANGER[:-1]}s"]}, False,
                 id="named-a-letter-away"),
]
assert STRANGER.title() != STRANGER != f"{STRANGER[:-1]}s" and STRANGER.swapcase() != STRANGER


@pytest.mark.parametrize("poster, membership, block, trusted", AUTHORS)
def test_a_pass_is_trusted_by_its_authors_role_or_by_name(
        poster, membership, block, trusted, tmp_path):
    members = [(poster, *membership)] if membership else []
    environment, _ledger = a_fake(tmp_path, members=members)
    post(environment, tmp_path, poster, block=block)

    found = look(environment, tmp_path, block=block)

    assert trusted_creator(found) == (poster if trusted else None), found
    if not trusted:
        assert found.stderr.strip(), found


#: A status a trusted member posted, and each way of it not being a pass of
#: the tree asked about: (what is seeded, what is asked).
NOT_A_PASS = [
    pytest.param({"state": "failed"}, {}, id="it-failed"),
    pytest.param({"description": tracker_jobs.pass_text(ANOTHER_TREE, RUNNER)}, {},
                 id="another-tree"),
    pytest.param({}, {"prefix": ANOTHER_PREFIX}, id="a-runner-outside-the-prefix"),
    pytest.param({"name": "xyzzy/another-status"}, {}, id="another-name"),
]


@pytest.mark.parametrize("seeded, asked", NOT_A_PASS)
def test_a_status_that_is_not_a_pass_of_the_tree_asked_about_is_not_trusted(
        seeded, asked, tmp_path):
    """The control for each is a pass of the tree, posted by the same member
    and asked about with the runner's own prefix, which the same lookup
    trusts."""
    environment, ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    status = {"name": tracker_jobs.PASS_CONTEXT, "state": "success",
              "description": tracker_jobs.pass_text(TREE, RUNNER)}
    conftest.seed_glab_status(ledger, COMMIT, author=MEMBER, **{**status, **seeded})

    assert trusted_creator(look(environment, tmp_path, **asked)) is None

    conftest.seed_glab_status(ledger, COMMIT, author=MEMBER, **status)
    assert trusted_creator(look(environment, tmp_path)) == MEMBER


def test_no_prefix_asked_trusts_a_pass_of_any_runner(tmp_path):
    environment, _ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    post(environment, tmp_path, MEMBER)

    assert trusted_creator(look(environment, tmp_path, prefix=None)) == MEMBER


def test_an_earlier_trusted_pass_is_found_beneath_a_later_untrusted_one(tmp_path):
    """GitLab answers only the newest status of a name unless asked for every
    one, and the newest here is a stranger's; the member's earlier pass is
    still the one found. The control is the same lookup with only the
    stranger's pass, which trusts none."""
    environment, ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    post(environment, tmp_path, MEMBER)
    post(environment, tmp_path, STRANGER)

    assert trusted_creator(look(environment, tmp_path)) == MEMBER

    conftest.rewrite_glab_ledger(ledger, lambda state: state.__setitem__(
        "statuses", [one for one in state["statuses"] if one["author"] != MEMBER]))
    assert trusted_creator(look(environment, tmp_path)) is None


def test_a_pass_on_any_commit_asked_about_is_found(tmp_path):
    environment, _ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    post(environment, tmp_path, MEMBER)

    found = look(environment, tmp_path, commits=(ANOTHER_COMMIT, COMMIT))

    assert trusted_creator(found) == MEMBER
    assert json.loads(found.stdout)["commit"] == COMMIT


def test_the_lookup_reads_the_project_and_the_host_the_question_names(tmp_path):
    environment, ledger = a_fake(tmp_path, projects=[NESTED])
    conftest.seed_glab_member(ledger, MEMBER, MINIMUM, project=NESTED)
    named = {"repo": NESTED, "host": A_HOST}
    post(environment, tmp_path, MEMBER, question=named)

    found = look(environment, tmp_path, question=named)

    assert trusted_creator(found) == MEMBER
    reads = conftest.glab_requests(ledger, conftest.GLAB_STATUS_LIST)
    assert reads and {one["host"] for one in reads} == {A_HOST}
    # The control: the project the remote names holds no member and no pass.
    assert trusted_creator(look(environment, tmp_path)) is None


def test_a_status_read_that_fails_is_no_pass_said_in_glabs_words(tmp_path):
    environment, _ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    post(environment, tmp_path, MEMBER)

    refused = look(environment, tmp_path,
                   extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_LIST})

    assert trusted_creator(refused) is None
    assert conftest.GLAB_TOLD_TO_REFUSE in refused.stderr, refused.stderr
    assert COMMIT in refused.stderr, refused.stderr
    # The control: the same lookup, its read answered, finds the pass.
    assert trusted_creator(look(environment, tmp_path)) == MEMBER


def test_a_member_list_that_cannot_be_read_leaves_the_pass_untrusted_and_says_so(tmp_path):
    environment, _ledger = a_fake(tmp_path, members=[(MEMBER, MINIMUM, False)])
    post(environment, tmp_path, MEMBER)

    refused = look(environment, tmp_path,
                   extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_MEMBER_LIST})

    assert trusted_creator(refused) is None
    assert conftest.GLAB_TOLD_TO_REFUSE in refused.stderr, refused.stderr
    assert MEMBER in refused.stderr, refused.stderr
    # The control: the same lookup, its member list answered, finds the pass.
    assert trusted_creator(look(environment, tmp_path)) == MEMBER
