"""Every git command the harness sends to a remote is bounded and cannot
prompt, and one that never answers is stopped at its bound and reported as
that, so planning and an approval carry on rather than hang.

A remote that never answers used to hang some of these commands for good:
reserving a story id, giving one back, asking whether the remote can be
reached, the approval's look at the remote story branch and the plan's push
were each started with no time limit. They now go through the one bounded,
prompt-free remote run, `story_coordinator._bounded_remote`, under the read
bound for a read and the push bound for a push. This module holds that as
follows.

  * **A standing scan over the shipped source.** Every module under
    `orchestration/`, `scripts/` and `hooks/` is parsed, and every git command
    in it that talks to another repository is found: an argument list that
    starts with `git`, a call to a module's own git helper handed the act, or
    a command written as one string and handed to something that starts it.
    Each must be handed to `_bounded_remote`, or to a wrapper whose whole body
    hands its arguments on to it, which the scan derives from the source
    rather than being told. A list of git's subcommands that is not an
    argument list -- `hooks/bash_guard.py`'s list of what an agent may not
    run -- is not a send, nor is a command printed for a person to run, nor
    the act named to the bounded run. Each kind of send is planted in a source
    and reported, beside the same source routed through the bounded run and
    reported for nothing; each kind of thing that is not a send is planted
    beside the one change that makes it a send.

  * **Driven cases.** The reachability check, the id claim, the release of a
    claim, the approval's look at the remote story branch and the plan push
    are each run against a git that sits far past every bound for the one act
    the case is about and is the real git for everything else -- the stalling
    git of `tests/test_branch_base.py`, not a copy. Each is reported in the
    words the bounded run gives an expiry, naming the bound that act is given,
    and was started with prompting off.

  * **The reservation.** A claim killed at its bound, or one the platform
    would not start, ends the reservation at that id and says what is known of
    the claim's ref, beside a claim the remote refused, which moves the
    reservation on to the next id as it always did. l5-plan's refusal of a
    reservation a claim killed at its bound ended says the claim's branch may
    stand on the remote and what that costs, and not that nothing was created,
    which its refusals of a reservation whose claim sent no push, or that ran
    out of ids, still say. Planning's claim on the id a plan carries, killed
    at its bound, keeps the reservation's claim, names that id as reserved and
    unused if its branch does stand on the remote, and blames no other
    planning session, beside the same claim refused by a remote already
    holding the branch, which does.

Whether a command was killed is decided without a clock: the stand-in sits far
longer than the bound it is given, so only a kill can produce an expiry naming
that bound. No model is invoked anywhere here.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from test_branch_base import (
    SPAWN_REFUSED,
    STALL_BOUND_SECONDS,
    add_remote,
    config_of,
    git_that,
    never_answers,
    on_path,
    prompting_disabled,
    will_not_spawn_the_fetch,
)
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    HOOKS,
    shipped_modules,
)
from conftest import load_script
from test_a_waiting_plan_is_found_by_the_id_it_carries import (
    CARRIED,
    a_planning_tree_reserved_on_a_remote,
    branch_ref,
    hold,
)
from test_foreign_work_refusal import DEFAULT_BRANCH, build_target, git
from test_plan_commit import remote_refs

sys.path.insert(0, str(HARNESS_ROOT / "orchestration"))

import plan_approval  # noqa: E402
import plan_commit  # noqa: E402
import story_coordinator  # noqa: E402
import story_ids  # noqa: E402

#: The one bounded, prompt-free remote run, by the name the source calls it.
#: Read off the function, so a rename breaks this module's import rather than
#: leaving the scan looking for a name nothing calls.
ROUTE = story_coordinator._bounded_remote.__name__


# --------------------------------------------------------------------------
# What a send is
# --------------------------------------------------------------------------

#: git's commands that talk to another repository through a transport: the
#: reads (`fetch`, `ls-remote`, `clone`, `fetch-pack`), the writes (`push`,
#: `send-pack`) and `pull`, which is both. Any of them can wait on a remote
#: that never answers or on a credential prompt.
SENDING = frozenset({"fetch", "ls-remote", "clone", "fetch-pack", "push",
                     "send-pack", "pull"})

#: git commands that read this clone's own configuration in one form and ask a
#: remote in another, by the act that follows them and the flags, if any, that
#: make that act ask. An empty tuple is an act that always asks. `git remote`
#: alone and `git remote get-url` read configuration only, which is how
#: `git_remote` names a remote, so they are not sends.
ASKING_FORMS = {
    "remote": {"update": (), "prune": (), "show": (),
               "set-head": ("-a", "--auto"), "add": ("-f", "--fetch")},
    "submodule": {"update": ()},
}

#: git's own options that take the next word as their value, so that word is
#: never the act: a directory named `push` handed to `-C` is not a push.
VALUED_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree",
                            "--namespace", "--config-env"})

#: The calls a command written as one string is started by. A string naming a
#: git act anywhere else -- a message, a command printed for a person -- is
#: words, not a send.
STARTERS = frozenset({"run", "Popen", "call", "check_call", "check_output",
                      "system", "getoutput", "getstatusoutput", "run_bounded",
                      "start", "command_words", "split"})

#: Sites that run a git act which, here, asks no remote anything, each by the
#: module, the function and the act, and why.
NOT_SENT_TO_A_REMOTE = {
    ("orchestration/story_coordinator.py", "_build_clone", "clone"): (
        "clones the run's own working repository, a path on this machine, "
        "into a scratch directory for the clean-clone and revert checks: git "
        "reads it from disk and no remote is asked anything"),
}

#: Stands for the part of a formatted string only the running code knows.
_HOLE = "\x00"


@dataclass(frozen=True)
class Send:
    """One git command found talking to another repository."""

    module: str
    function: str
    line: int
    act: str
    route: str
    code: str

    def __str__(self) -> str:
        return (f"{self.module}:{self.line} in {self.function}: git {self.act} "
                f"sent other than through {ROUTE}: {self.code}")


@dataclass
class Sends:
    """What a scan found: sends handed to the bounded run, sends that were
    not, and sends a declaration in `NOT_SENT_TO_A_REMOTE` says ask no remote."""

    routed: list[Send] = field(default_factory=list)
    unbounded: list[Send] = field(default_factory=list)
    declared: list[Send] = field(default_factory=list)


def _name(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _word(node: ast.expr) -> str | None:
    """A word of an argument list: its text where the source writes it, None
    where only the running code knows it."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _string_words(node: ast.expr) -> list[str | None] | None:
    """The words of a command written as one string, or None where `node` is
    not a string. A word carrying a formatted part is one the running code
    alone knows."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.split()
    if isinstance(node, ast.JoinedStr):
        text = "".join(part.value if isinstance(part, ast.Constant) else _HOLE
                       for part in node.values)
        return [None if _HOLE in word else word for word in text.split()]
    return None


def act_of(words: list[str | None]) -> str:
    """The act talking to another repository that the words after `git` name,
    or "" where they name none or one the source does not write down."""
    index = 0
    while index < len(words):
        word = words[index]
        if word is None:
            return ""
        if word in VALUED_OPTIONS:
            index += 2
            continue
        if word.startswith("-"):
            index += 1
            continue
        if word in SENDING:
            return word
        forms = ASKING_FORMS.get(word)
        if forms is None:
            return ""
        rest = words[index + 1:]
        for inner in rest:
            if inner is None:
                return ""
            if inner.startswith("-"):
                continue
            flags = forms.get(inner)
            if flags is None:
                return ""
            if not flags or any(flag in rest for flag in flags):
                return f"{word} {inner}"
            return ""
        return ""
    return ""


def _only_hands_on(function: ast.FunctionDef, through: set[str]) -> bool:
    """Whether `function`'s whole body, past its docstring, returns a call to
    one of `through`: a wrapper that adds nothing between its caller and the
    bounded run."""
    body = list(function.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    return (len(body) == 1 and isinstance(body[0], ast.Return)
            and isinstance(body[0].value, ast.Call)
            and _name(body[0].value.func) in through)


def routes(trees) -> set[str]:
    """`ROUTE`, and every function in `trees` that only hands its arguments on
    to a route, read again until it adds nothing."""
    trees = list(trees)
    through = {ROUTE}
    while True:
        more = {node.name for tree in trees for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name not in through and _only_hands_on(node, through)}
        if not more:
            return through
        through |= more


def _owners(tree: ast.Module) -> dict[int, str]:
    """The innermost function each node of `tree` stands in, by the node's id."""
    owners: dict[int, str] = {}
    # `ast.walk` reaches an outer function before the functions inside it, so
    # an inner function's name is the one each of its nodes keeps.
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                owners[id(inner)] = node.name
    return owners


def _found_in(tree: ast.Module, through: set[str]):
    """Each send in `tree`: the node, its act, and the route it was handed to."""
    handed: dict[int, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _name(node.func) in through:
            for argument in node.args:
                if isinstance(argument, (ast.List, ast.Tuple)):
                    handed[id(argument)] = _name(node.func)
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            words = [_word(element) for element in node.elts]
            if words[:1] == ["git"]:
                act = act_of(words[1:])
                if act:
                    yield node, act, handed.get(id(node), "")
        elif isinstance(node, ast.Call):
            called = _name(node.func)
            if "git" in called.lower():
                words = [_word(argument) for argument in node.args]
                # The repository the helper is pointed at comes first, and
                # only the running code knows it.
                while words and words[0] is None:
                    words.pop(0)
                if words[:1] == ["git"]:
                    words.pop(0)
                act = act_of(words)
                if act:
                    yield node, act, called if called in through else ""
            if called in STARTERS:
                for argument in node.args:
                    words = _string_words(argument)
                    if words and words[0] == "git":
                        act = act_of(words[1:])
                        if act:
                            yield node, act, ""


def sends(sources: dict[str, str], not_sent=None) -> Sends:
    """Every send in `sources`, each source named as its module is.

    The routes are derived over every source together, so a wrapper one
    module defines is a route wherever it is called. `not_sent` is the
    declaration of sites that ask no remote, `NOT_SENT_TO_A_REMOTE` unless a
    caller hands another.
    """
    not_sent = NOT_SENT_TO_A_REMOTE if not_sent is None else not_sent
    trees = {name: ast.parse(text) for name, text in sources.items()}
    through = routes(trees.values())
    found = Sends()
    for name, tree in trees.items():
        owners = _owners(tree)
        for node, act, route in _found_in(tree, through):
            send = Send(name, owners.get(id(node), "<module>"), node.lineno,
                        act, route, ast.unparse(node))
            if route:
                found.routed.append(send)
            elif (name, send.function, act) in not_sent:
                found.declared.append(send)
            else:
                found.unbounded.append(send)
    return found


def shipped_sources() -> dict[str, str]:
    """Every shipped module's source, by its path in this repository."""
    return {path.relative_to(HARNESS_ROOT).as_posix():
            path.read_text(encoding="utf-8") for path in shipped_modules()}


@pytest.fixture(scope="module")
def shipped() -> dict[str, str]:
    return shipped_sources()


# --------------------------------------------------------------------------
# The standing scan
# --------------------------------------------------------------------------


def test_no_shipped_module_sends_git_to_a_remote_but_through_the_bounded_run(
        shipped):
    # The absence the story holds. Its controls are below: the planted sends
    # the same reader reports, the routed sends it finds in this same source,
    # and the declared site it reports once the declaration is taken away.
    assert [str(send) for send in sends(shipped).unbounded] == []


def test_the_scan_reads_the_shipped_modules_and_finds_the_sends_they_route(
        shipped):
    # What stops the absence above from being a reader that sees nothing:
    # the shipped source does send git to remotes, every one through the
    # bounded run, and the scan finds them -- reads and pushes alike, in more
    # than one module, and some through a wrapper it derived rather than
    # through the route by its own name.
    assert shipped
    found = sends(shipped)
    acts = {send.act for send in found.routed}
    assert {"fetch", "ls-remote", "push"} <= acts, acts
    assert len({send.module for send in found.routed}) > 1, found.routed
    assert any(send.route != ROUTE for send in found.routed), found.routed
    assert routes(ast.parse(text) for text in shipped.values()) - {ROUTE}


def test_each_site_declared_to_ask_no_remote_is_found_where_it_is_declared(
        shipped):
    # Both directions: every declared site is one the scan finds, so the
    # declaration names nothing stale, and read with the declaration taken
    # away those sites, and only those, are reported -- so it is the
    # declaration that keeps them out of the absence above.
    found = sends(shipped)
    assert {(send.module, send.function, send.act)
            for send in found.declared} == set(NOT_SENT_TO_A_REMOTE)
    undeclared = sends(shipped, not_sent={})
    assert {(send.module, send.function, send.act)
            for send in undeclared.unbounded} == set(NOT_SENT_TO_A_REMOTE)


@pytest.mark.parametrize("act", sorted(SENDING))
def test_each_act_that_talks_to_a_remote_is_reported_as_a_send(act):
    planted = f"import subprocess\nsubprocess.run(['git', {act!r}, 'origin'])\n"
    assert [send.act for send in sends({"planted.py": planted}).unbounded] \
        == [act]


#: Each kind of send, planted, and the same source with that send handed to
#: the bounded run, or None where there is no such form of it.
PLANTED_SENDS = {
    "an argument list handed to subprocess.run": (
        "import subprocess\n"
        "subprocess.run(['git', 'push', 'origin', 'HEAD'])\n",
        "import story_coordinator\n"
        "story_coordinator._bounded_remote(['git', 'push', 'origin', 'HEAD'],"
        " act='push', bound=1)\n",
    ),
    "an argument list bound to a name and started later": (
        "import subprocess\n"
        "argv = ['git', '-C', str(root), 'fetch', '--quiet', 'origin']\n"
        "subprocess.Popen(argv)\n",
        "from story_coordinator import _bounded_remote\n"
        "_bounded_remote(['git', '-C', str(root), 'fetch', '--quiet', 'origin'],"
        " act='fetch', bound=1)\n",
    ),
    "git's own options standing before the act": (
        "import process_tree\n"
        "process_tree.start(['git', '-c', 'credential.helper=', '--git-dir',"
        " there, 'ls-remote', 'origin'])\n",
        "import story_coordinator\n"
        "story_coordinator._bounded_remote(['git', '-c', 'credential.helper=',"
        " '--git-dir', there, 'ls-remote', 'origin'], act='ls-remote',"
        " bound=1)\n",
    ),
    "a module's own git helper handed the act": (
        "import subprocess\n"
        "def _git(root, *args):\n"
        "    return subprocess.run(['git', '-C', str(root), *args])\n"
        "_git(root, 'ls-remote', '--heads', 'origin')\n",
        "import story_coordinator\n"
        "def _remote_git(root, *args, bound):\n"
        "    return story_coordinator._bounded_remote(\n"
        "        ['git', '-C', str(root), *args], act=args[0], bound=bound)\n"
        "_remote_git(root, 'ls-remote', '--heads', 'origin', bound=1)\n",
    ),
    "a wrapper named for the bounded run that runs git itself": (
        "import subprocess\n"
        "def _remote_git(root, *args, bound):\n"
        "    return subprocess.run(['git', '-C', str(root), *args])\n"
        "_remote_git(root, 'push', 'origin', '--delete', branch, bound=1)\n",
        "import story_coordinator\n"
        "def _remote_git(root, *args, bound):\n"
        "    return story_coordinator._bounded_remote(\n"
        "        ['git', '-C', str(root), *args], act=args[0], bound=bound)\n"
        "_remote_git(root, 'push', 'origin', '--delete', branch, bound=1)\n",
    ),
    "a command written as one string for a shell": (
        "import subprocess\n"
        "subprocess.run(f'git push {remote} HEAD', shell=True)\n",
        None,
    ),
    "git remote asked to fetch": (
        "def _git(root, *args):\n    pass\n"
        "_git(root, 'remote', 'update', 'origin')\n",
        "import story_coordinator\n"
        "def _remote_git(root, *args, bound):\n"
        "    return story_coordinator._bounded_remote(\n"
        "        ['git', '-C', str(root), *args], act=args[0], bound=bound)\n"
        "_remote_git(root, 'remote', 'update', 'origin', bound=1)\n",
    ),
    "a send in a function inside a script": (
        "#!/usr/bin/env python3\n"
        "import subprocess\n"
        "def main():\n"
        "    subprocess.check_call(['git', 'pull', '--ff-only'])\n",
        "#!/usr/bin/env python3\n"
        "import story_coordinator\n"
        "def main():\n"
        "    story_coordinator._bounded_remote(['git', 'pull', '--ff-only'],"
        " act='pull', bound=1)\n",
    ),
}


@pytest.mark.parametrize("kind", list(PLANTED_SENDS))
def test_each_kind_of_send_is_reported_and_its_routed_form_is_not(kind):
    planted, routed = PLANTED_SENDS[kind]
    reported = sends({"planted.py": planted})
    assert reported.unbounded, planted
    assert reported.routed == []
    if routed is None:
        return
    # The routed form is reported for nothing, and is found -- so the empty
    # report is the route's doing rather than a reader that lost sight of it.
    through = sends({"planted.py": routed})
    assert through.unbounded == [], routed
    assert [send.act for send in through.routed] \
        == [send.act for send in reported.unbounded]


#: Each kind of thing that names a git act and sends nothing, planted, beside
#: the one change that makes it a send.
PLANTED_NOT_SENDS = {
    "a list of the subcommands an agent may not run": (
        "GIT_MUTATORS = frozenset({'clone', 'fetch', 'pull', 'push'})\n",
        "import subprocess\nsubprocess.run(['git', 'push'])\n",
    ),
    "the command a person is told to run": (
        "def push_command(remote, branch):\n"
        "    return f'git push {remote} {branch}'\n"
        "print(push_command('origin', 'main'))\n",
        "import subprocess\n"
        "subprocess.run(f'git push {remote} {branch}', shell=True)\n",
    ),
    "what a failed push is said to have done": (
        "import git_words\n"
        "git_words.said(result, f'git push exited {result.returncode}')\n",
        "import subprocess\n"
        "subprocess.check_output(f'git push exited {result.returncode}',"
        " shell=True)\n",
    ),
    "the act named to the bounded run": (
        "import story_coordinator\n"
        "story_coordinator._bounded_remote(argv, act='push', bound=1)\n",
        "import story_coordinator\n"
        "story_coordinator._run(['git', 'push'], act='push', bound=1)\n",
    ),
    "the remotes this clone configures": (
        "def _git(root, *args):\n    pass\n"
        "_git(root, 'remote')\n",
        "def _git(root, *args):\n    pass\n"
        "_git(root, 'remote', 'update')\n",
    ),
    "the address a remote is pushed to": (
        "def _git(root, *args):\n    pass\n"
        "_git(root, 'remote', 'get-url', '--push', 'origin')\n",
        "def _git(root, *args):\n    pass\n"
        "_git(root, 'remote', 'add', '-f', 'origin', url)\n",
    ),
    "an act's name as a word after another act": (
        "import subprocess\n"
        "subprocess.run(['git', 'log', '--grep', 'push'])\n",
        "import subprocess\n"
        "subprocess.run(['git', 'push', '--grep', 'log'])\n",
    ),
    "an act's name as the directory -C is given": (
        "import subprocess\n"
        "subprocess.run(['git', '-C', 'push', 'status'])\n",
        "import subprocess\n"
        "subprocess.run(['git', '-C', 'status', 'push'])\n",
    ),
    "an act's name as a path": (
        "import os\n"
        "clone = os.path.join(scratch, 'clone')\n",
        "def _git(root, *args):\n    pass\n"
        "_git(scratch, 'clone', url)\n",
    ),
    "an act the running code alone chooses": (
        "import subprocess\n"
        "subprocess.run(['git', '-C', str(root), *args])\n",
        "import subprocess\n"
        "subprocess.run(['git', '-C', str(root), 'fetch', *args])\n",
    ),
}


@pytest.mark.parametrize("kind", list(PLANTED_NOT_SENDS))
def test_what_names_a_git_act_and_sends_nothing_is_not_reported(kind):
    # Each absence beside its control: the one change that makes the same
    # source a send, which the same reader reports.
    words, send = PLANTED_NOT_SENDS[kind]
    quiet = sends({"planted.py": words})
    assert quiet.unbounded == [] and quiet.routed == [], words
    assert sends({"planted.py": send}).unbounded, send


def test_the_guards_lists_of_what_an_agent_may_not_run_are_not_sends(shipped):
    # The shipped hook, which is the subject here: it holds collections naming
    # the very acts the scan looks for, the scan reports nothing of it, and
    # each of those names put into an argument list is reported -- so the
    # silence is about lists rather than about a hook the reader never saw.
    guard = (HOOKS / "bash_guard.py").relative_to(HARNESS_ROOT).as_posix()
    assert guard in shipped
    tree = ast.parse(shipped[guard])
    listed = {element.value for node in ast.walk(tree)
              if isinstance(node, (ast.Set, ast.List, ast.Tuple))
              for element in node.elts
              if isinstance(element, ast.Constant) and element.value in SENDING}
    assert listed, "the guard names no act the scan looks for"
    found = sends({guard: shipped[guard]})
    assert found.unbounded == [] and found.routed == []
    for act in sorted(listed):
        planted = f"import subprocess\nsubprocess.run(['git', {act!r}])\n"
        assert sends({guard: planted}).unbounded, act


# --------------------------------------------------------------------------
# The driven cases: each remote command against a git that never answers
# --------------------------------------------------------------------------

#: The bounds the stalled commands are driven under, substituted for the
#: shipped ones. Distinct from each other, so an expiry naming one of them
#: says which bound the command was given: a read given the push bound, or a
#: push given the read bound, is reported naming the wrong one. Both are far
#: below how long the stalling git sits, so only a kill can produce an expiry.
READ_BOUND = STALL_BOUND_SECONDS
PUSH_BOUND = 2 * STALL_BOUND_SECONDS

PUSH = "push"
LS_REMOTE = "ls-remote"


@dataclass(frozen=True)
class Repository:
    root: Path
    remote: Path


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    """A target on its default branch, level with a bare `origin`."""
    root = build_target(tmp_path / "target")
    return Repository(root, add_remote(tmp_path, root))


def expiry(act: str, bound: float) -> str:
    """The words the bounded run gives `act` killed at `bound`, from the rule
    that words every remote command, never a copy of them."""
    return story_coordinator._remote_detail(story_coordinator._RemoteOutcome(
        timed_out=True, act=act, bound=bound))


def stalled(patch, tmp_path: Path, act: str) -> None:
    """git's `act` sitting there far past every bound while `patch` holds, and
    the read and push bounds substituted for the shipped ones."""
    on_path(patch, git_that(tmp_path / f"stalling-{act}", never_answers(),
                            act=act))
    patch.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS", READ_BOUND)
    patch.setattr(story_coordinator, "PUSH_TIMEOUT_SECONDS", PUSH_BOUND)


@dataclass
class Watch:
    """Every process started while a patch held, with its environment, and
    every command handed to the bounded remote run, with the act and bound it
    was given."""

    spawns: list[tuple[list[str], dict | None]] = field(default_factory=list)
    runs: list[tuple[list[str], str, float]] = field(default_factory=list)

    def spawned(self, act: str) -> list[dict | None]:
        return [env for argv, env in self.spawns if act in argv]

    def ran(self, act: str) -> list[float]:
        return [bound for argv, given, bound in self.runs if given == act]


def watching(patch) -> Watch:
    watch = Watch()
    started = subprocess.Popen

    class Recording(started):
        def __init__(self, args, *rest, **kwargs):
            if isinstance(args, (list, tuple)):
                watch.spawns.append(([str(word) for word in args],
                                     kwargs.get("env")))
            super().__init__(args, *rest, **kwargs)

    patch.setattr(subprocess, "Popen", Recording)
    real = story_coordinator._bounded_remote

    def recording(argv, *, act, bound):
        watch.runs.append(([str(word) for word in argv], act, bound))
        return real(argv, act=act, bound=bound)

    patch.setattr(story_coordinator, ROUTE, recording)
    return watch


def sent_through_the_bounded_run(watch: Watch, act: str, bound: float) -> None:
    """The case's act was started, every start of it was a command handed to
    the bounded run under `bound`, and every one was started with prompting
    off."""
    environments = watch.spawned(act)
    assert environments, f"git {act} was never started"
    assert watch.ran(act) == [bound] * len(environments), watch.runs
    assert all(prompting_disabled(env) for env in environments)


def next_story_id(root: Path, config: dict) -> str:
    return story_ids.format_story_id(story_ids.highest_known(root, config) + 1)


def test_a_reachability_check_that_never_answers_is_reported_as_an_expiry(
        repository, tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, LS_REMOTE)
        watch = watching(patch)
        said = story_ids.remote_unreachable(repository.root, "origin")

    assert said == expiry(LS_REMOTE, READ_BOUND)
    sent_through_the_bounded_run(watch, LS_REMOTE, READ_BOUND)
    # The control: the same check answered says the remote can be reached, so
    # the sentence above is the stall's doing.
    assert story_ids.remote_unreachable(repository.root, "origin") == ""


def test_a_claim_that_never_answers_is_reported_as_an_expiry_that_settles_nothing(
        repository, tmp_path, monkeypatch):
    config = config_of(repository.root)
    branch = story_coordinator.story_branch(
        config, next_story_id(repository.root, config))
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        watch = watching(patch)
        made, detail = story_ids.claim(
            repository.root, "origin", branch, DEFAULT_BRANCH)

    assert not made
    assert expiry(PUSH, PUSH_BOUND) in detail, detail
    # A push killed at its bound may have landed, so the refusal says the
    # claim's ref is not known to stand on the remote either way.
    assert branch in detail and "origin" in detail
    assert "not known" in detail, detail
    sent_through_the_bounded_run(watch, PUSH, PUSH_BOUND)
    # The control: the same claim answered is made.
    made, detail = story_ids.claim(
        repository.root, "origin", branch, DEFAULT_BRANCH)
    assert made, detail


def test_a_release_that_never_answers_is_reported_as_an_expiry(
        repository, tmp_path, monkeypatch):
    config = config_of(repository.root)
    branch = story_coordinator.story_branch(
        config, next_story_id(repository.root, config))
    made, detail = story_ids.claim(
        repository.root, "origin", branch, DEFAULT_BRANCH)
    assert made, detail
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        watch = watching(patch)
        released = story_ids.release(repository.root, "origin", branch)

    assert not released.released
    assert released.detail == expiry(PUSH, PUSH_BOUND)
    sent_through_the_bounded_run(watch, PUSH, PUSH_BOUND)
    # The control: the same release answered gives the claim back.
    assert story_ids.release(repository.root, "origin", branch).released
    assert f"refs/heads/{branch}" not in remote_refs(repository.remote)


def test_the_approvals_look_at_the_remote_branch_that_never_answers_is_an_expiry(
        repository, tmp_path, monkeypatch):
    config = config_of(repository.root)
    branch = story_coordinator.story_branch(
        config, next_story_id(repository.root, config))
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, LS_REMOTE)
        watch = watching(patch)
        problems = plan_approval._branch_problems(
            repository.root, "origin", branch, DEFAULT_BRANCH)

    assert len(problems) == 1, problems
    assert expiry(LS_REMOTE, READ_BOUND) in problems[0]
    assert branch in problems[0] and "origin" in problems[0]
    sent_through_the_bounded_run(watch, LS_REMOTE, READ_BOUND)
    # The control: the same look answered, at a remote without the branch,
    # finds nothing to refuse.
    assert plan_approval._branch_problems(
        repository.root, "origin", branch, DEFAULT_BRANCH) == []


def test_a_plan_push_that_never_answers_is_reported_as_an_expiry(
        repository, tmp_path, monkeypatch):
    config = config_of(repository.root)
    branch = story_coordinator.story_branch(
        config, next_story_id(repository.root, config))
    # A branch the remote does not hold, so the read-back after the push
    # cannot find the tip there whatever the push did.
    git(repository.root, "checkout", "-q", "-b", branch)
    git(repository.root, "commit", "-q", "--allow-empty", "-m", "the plan")
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        watch = watching(patch)
        pushed = plan_commit.push_commit(repository.root, "origin")

    assert not pushed.pushed
    assert not pushed.unconfirmed
    assert (pushed.remote, pushed.branch) == ("origin", branch)
    assert pushed.detail == expiry(PUSH, PUSH_BOUND)
    sent_through_the_bounded_run(watch, PUSH, PUSH_BOUND)
    # The read-back was made too, under the read bound.
    sent_through_the_bounded_run(watch, LS_REMOTE, READ_BOUND)
    # The control: the same push answered lands, and the remote holds the tip.
    assert plan_commit.push_commit(repository.root, "origin").pushed
    assert remote_refs(repository.remote)[f"refs/heads/{branch}"] == git(
        repository.root, "rev-parse", "HEAD").stdout.strip()


# --------------------------------------------------------------------------
# The reservation: a claim not answered ends it, a claim refused moves it on
# --------------------------------------------------------------------------


def test_a_claim_killed_at_its_bound_ends_the_reservation_at_that_id(
        repository, tmp_path, monkeypatch):
    config = config_of(repository.root)
    first = next_story_id(repository.root, config)
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        watch = watching(patch)
        reservation = story_ids.reserve(
            repository.root, config, DEFAULT_BRANCH, "origin")

    assert not reservation.reserved
    assert reservation.story_id == first
    # No further id was tried: one claim, handed to the bounded run once. The
    # control is the refused claim below, where the same watch sees two.
    assert reservation.attempts == 1
    assert watch.ran(PUSH) == [PUSH_BOUND]
    said = " ".join(reservation.problems)
    assert expiry(PUSH, PUSH_BOUND) in said, reservation.problems
    assert "not known" in said, reservation.problems


def test_a_claim_the_platform_would_not_start_ends_the_reservation_at_that_id(
        repository, monkeypatch):
    config = config_of(repository.root)
    first = next_story_id(repository.root, config)
    with monkeypatch.context() as patch:
        watch = watching(patch)
        will_not_spawn_the_fetch(patch)
        reservation = story_ids.reserve(
            repository.root, config, DEFAULT_BRANCH, "origin")

    assert not reservation.reserved
    assert reservation.story_id == first
    # As above, with the same control below.
    assert reservation.attempts == 1
    assert len(watch.ran(PUSH)) == 1
    said = " ".join(reservation.problems)
    refused = story_coordinator._remote_detail(story_coordinator._RemoteOutcome(
        spawn_problem=SPAWN_REFUSED, act=PUSH, bound=PUSH_BOUND))
    assert refused in said, reservation.problems
    # Nothing was sent, so the refusal can say the claim put nothing on the
    # remote, which a claim killed at its bound cannot.
    assert "no push was sent" in said, reservation.problems
    assert "not known" not in said, reservation.problems
    branch = story_coordinator.story_branch(config, first)
    assert f"refs/heads/{branch}" not in remote_refs(repository.remote)


def test_a_claim_the_remote_refused_moves_the_reservation_on_to_the_next_id(
        repository, monkeypatch):
    config = config_of(repository.root)
    number = story_ids.highest_known(repository.root, config) + 1
    first = story_ids.format_story_id(number)
    taken = story_coordinator.story_branch(config, first)
    # Somebody else holds the first candidate on the remote, and this clone
    # has not learned of it, so the reservation asks for it and is refused.
    git(repository.root, "push", "-q", "origin",
        f"{DEFAULT_BRANCH}:refs/heads/{taken}")
    git(repository.root, "update-ref", "-d", f"refs/remotes/origin/{taken}",
        check=False)
    assert next_story_id(repository.root, config) == first
    assert f"refs/heads/{taken}" in remote_refs(repository.remote)

    with monkeypatch.context() as patch:
        watch = watching(patch)
        reservation = story_ids.reserve(
            repository.root, config, DEFAULT_BRANCH, "origin")

    assert reservation.reserved, reservation.problems
    assert reservation.story_id == story_ids.format_story_id(number + 1)
    assert reservation.attempts == 2
    # Two claims, each handed to the bounded run: the watch that sees one
    # claim in each case above sees every claim a reservation makes.
    assert len(watch.ran(PUSH)) == 2


# --------------------------------------------------------------------------
# What l5-plan says refusing a reservation that ended
# --------------------------------------------------------------------------


def l5_plans_refusal(reservation: story_ids.Reservation, capsys) -> str:
    """What l5-plan prints refusing `reservation`, as the developer reads it.

    Through l5-plan's own refusal of a reservation, handed the reservation
    `story_ids.reserve` returned, so what is read is what the developer is
    shown rather than a sentence composed here.
    """
    capsys.readouterr()
    assert load_script("l5-plan").refuse_reservation(reservation) != 0
    return capsys.readouterr().err


def closing(refusal: str) -> str:
    """The sentence a refusal ends on, below the problems it lists."""
    lines = refusal.rstrip("\n").splitlines()
    assert lines, "the refusal printed nothing"
    return lines[-1]


def unstarted_reservation(repository: Repository, config: dict,
                          patch) -> story_ids.Reservation:
    """A reservation ended by a claim the platform would not start: no push
    was sent, so nothing the claim did can stand on the remote."""
    will_not_spawn_the_fetch(patch)
    return story_ids.reserve(repository.root, config, DEFAULT_BRANCH, "origin")


def test_l5_plans_refusal_of_a_claim_killed_at_its_bound_says_its_branch_may_stand(
        repository, tmp_path, monkeypatch, capsys):
    config = config_of(repository.root)
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        killed = story_ids.reserve(
            repository.root, config, DEFAULT_BRANCH, "origin")
    with monkeypatch.context() as patch:
        unstarted = unstarted_reservation(repository, config, patch)
    assert not killed.reserved and not unstarted.reserved
    assert killed.claim_may_stand and not unstarted.claim_may_stand

    said = l5_plans_refusal(killed, capsys)
    ends_on = closing(said)
    # It says which claim was not answered, that its branch may stand on the
    # remote it was sent to, and what that costs: the id reserved and unused,
    # as the approval says of a claim it could not give back.
    for named in (killed.story_id, killed.branch, killed.remote):
        assert named in ends_on, ends_on
    assert "may" in ends_on.split(), ends_on
    assert "reserved and unused until the ref is deleted" in ends_on, ends_on

    # And it does not close as a refusal that put nothing on the remote
    # closes: neither that closing whole, nor either of the two things that
    # closing says which a claim killed at its bound cannot.
    sent_nothing = closing(l5_plans_refusal(unstarted, capsys))
    assert sent_nothing not in said, said
    for cannot_be_said in ("Nothing was created",
                           "a refused claim takes the next id"):
        assert cannot_be_said not in said, said
        # The control: the refusal of a claim that sent no push says it, so
        # the check above sees it wherever it is said.
        assert cannot_be_said in sent_nothing, sent_nothing


def test_l5_plans_refusal_of_a_reservation_that_ran_out_of_ids_closes_as_one_that_sent_no_push(
        repository, monkeypatch, capsys):
    config = config_of(repository.root)
    with monkeypatch.context() as patch:
        unstarted = unstarted_reservation(repository, config, patch)
    # Somebody else holds the first candidate on the remote and this clone has
    # not learned of it, and the reservation may try one id, so the remote's
    # one refusal runs the reservation out of ids.
    taken = story_coordinator.story_branch(config, unstarted.story_id)
    git(repository.root, "push", "-q", "origin",
        f"{DEFAULT_BRANCH}:refs/heads/{taken}")
    git(repository.root, "update-ref", "-d", f"refs/remotes/origin/{taken}",
        check=False)
    ran_out = story_ids.reserve(
        repository.root, config, DEFAULT_BRANCH, "origin", maximum=1)
    assert not unstarted.reserved and not ran_out.reserved, ran_out.problems
    assert ran_out.story_id == unstarted.story_id
    assert ran_out.attempts == 1
    assert not ran_out.claim_may_stand

    # The remote refused every claim, so nothing the reservation sent can
    # stand on it, and its refusal closes on the closing of a refusal whose
    # claim sent no push, which says nothing was created.
    sent_nothing = closing(l5_plans_refusal(unstarted, capsys))
    assert closing(l5_plans_refusal(ran_out, capsys)) == sent_nothing
    assert "Nothing was created" in sent_nothing, sent_nothing


# --------------------------------------------------------------------------
# Planning's claim on the id a plan carries
# --------------------------------------------------------------------------

#: What planning's line about a carried claim says of a claim the remote
#: refused, and what it says of a claim whose branch may stand on the remote.
ANOTHER_SESSION = "Another planning session may hold it"
USED_UP = "reserved and unused until the ref is deleted"


def carried_claims_line(printed: str, branch: str) -> str:
    """The one line planning printed about its claim on `branch`."""
    lines = [line for line in printed.splitlines() if branch in line]
    assert len(lines) == 1, printed
    return lines[0]


def test_a_carried_claim_killed_at_its_bound_names_the_id_it_may_use_up_and_blames_no_session(
        tmp_path, monkeypatch, capsys):
    planning, config, reserved, tree = a_planning_tree_reserved_on_a_remote(
        tmp_path / "killed")
    carried_branch = planning.planned_branch(CARRIED)
    capsys.readouterr()
    with monkeypatch.context() as patch:
        stalled(patch, tmp_path, PUSH)
        watch = watching(patch)
        held = hold(planning, config, reserved, tree)
    said = carried_claims_line(capsys.readouterr().out, carried_branch)

    assert held is False
    # The reservation's own claim is kept: nothing is given back for a carried
    # claim whose outcome is not known.
    assert branch_ref(planning, reserved) in remote_refs(planning.remote)
    assert "origin" in said, said
    assert expiry(PUSH, PUSH_BOUND) in said, said
    sent_through_the_bounded_run(watch, PUSH, PUSH_BOUND)
    # Its push may have landed, so the line says what that costs, as the
    # approval says of a claim it could not give back, and it does not blame
    # another planning session for what, if anything, is this session's claim.
    assert USED_UP in said, said
    assert ANOTHER_SESSION not in said, said

    # The control: the same claim refused, by a remote that already holds the
    # carried branch, does say another session may hold it, so the absence
    # above is the bound's doing rather than a line that never says it. And it
    # says nothing of an id used up, so the sentence above is the bound's too.
    refusing, refusing_config, refusing_reserved, refusing_tree = \
        a_planning_tree_reserved_on_a_remote(tmp_path / "refused")
    refused_branch = refusing.planned_branch(CARRIED)
    pushed = refusing.git(
        "push", "-q", "origin", f"{refusing.head()}:refs/heads/{refused_branch}")
    assert pushed.returncode == 0, pushed.stderr
    capsys.readouterr()
    assert hold(refusing, refusing_config, refusing_reserved,
                refusing_tree) is False
    refused = carried_claims_line(capsys.readouterr().out, refused_branch)
    assert "origin" in refused, refused
    assert ANOTHER_SESSION in refused, refused
    assert USED_UP not in refused, refused
