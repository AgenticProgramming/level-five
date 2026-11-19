"""story-235 validation: no test reads this repository's own copy of a harness
record directory the repository tracks.

A completed run's pass is published for exactly the files the pushed commit
holds outside the harness's record directories — the history, run and log
directories, which the harness writes after its suite has run. That is only
safe while the suite's outcome cannot depend on what those directories hold. A
test that read this repository's own history directory could pass on the tree
the clean-clone check tested and fail on the tree the run pushed, which differs
from it exactly there, and the published pass would then vouch for a run that
was never made. Only a directory git tracks can differ between two trees — an
ignored one is in neither — so which of the three are tracked is read from git
rather than written here; today it is the history directory alone.

This module is the standing check that keeps it so. It scans every module under
tests/ for two routes to such a directory under this repository's root:

  * a path joined onto one of the names standing for this repository —
    `REPOSITORY_ROOT_NAMES`, read through the sixth rule's own reading of a
    path join in tests/test_baseline_honesty.py rather than a second one —
    whose segments reach a tracked record directory, spelled as literal
    segments or through a name holding the directory: a constant of
    harness_config's, or a module-level name the module assigned the
    directory or such a constant to;
  * the harness's own resolver of that directory handed one of those names.

A path under a target a test builds is not this rule's business, and neither is
copying the whole repository: neither names a record directory under this
repository's root.

**It reports rather than forbids, and the declared list is why** — the sixth
rule's shape, for the sixth rule's reason. A module the scan reports either
reads what the directory holds, which is the defect, or names a path there for
an answer that cannot move between the tested tree and the pushed one, and the
scan cannot tell which. The list records each module reported with the human
answer to that question, and is asserted equal to what the scan reports in both
directions, so a module that starts reading one fails here until someone has
written down why its answer cannot move.

What it does not cover, as the sixth rule says of its own scan: a root it does
not recognise — `Path(__file__).parents[1]`, a fixture parameter, an
environment lookup — a directory assembled by concatenation or held anywhere
but a module-level name, and a read reached through a helper in another module.
It reads what a module's own source states.

Every absence asserted here carries its demonstration: each route is planted in
a constructed module and reported, and each benign shape — a target's own
record directory, the resolver handed a target, the whole repository copied, a
sibling whose name begins like the directory's, a mention in prose — is left
alone, so a clean report is a scan that found nothing rather than one that has
stopped seeing.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

import harness_config
import suite_pass
import test_baseline_honesty as rules

REPO_ROOT = rules.REPO_ROOT
TESTS_DIR = rules.TESTS_DIR

#: This repository's configuration: the subject here, since what is asked is
#: which of *its* record directories a test may not read.
CONFIG = harness_config.load_config(REPO_ROOT)


def tracked(directory: str) -> bool:
    """Whether git tracks any file under `directory` in this repository."""
    listed = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", directory],
        capture_output=True, check=True).stdout
    return bool(listed.strip(b"\0"))


#: The record directories the fingerprint leaves out of this repository's
#: trees that git tracks files under, read through the one function that
#: decides which directories the fingerprint leaves out.
TRACKED_RECORD_DIRECTORIES = tuple(
    directory for directory in suite_pass.record_directories(REPO_ROOT, CONFIG)
    if tracked(directory))

#: A root standing for any target, so the harness's resolvers can be asked
#: which directory each resolves without this module handing one of them this
#: repository's root — which is the very read the scan below reports.
ANY_ROOT = Path("/a-root-standing-for-any-target")


def _beneath_any_root(path: Path) -> str:
    try:
        return path.relative_to(ANY_ROOT).as_posix()
    except ValueError:
        return ""


#: The harness's resolvers of a record directory, by the directory each
#: resolves under this repository's configuration.
RESOLVED_BY = {
    harness_config.history_dir.__name__:
        _beneath_any_root(harness_config.history_dir(ANY_ROOT, CONFIG)),
    harness_config.run_log_path.__name__:
        _beneath_any_root(harness_config.run_log_path(ANY_ROOT, CONFIG, "_").parent),
}

#: The resolvers whose directory is tracked here, and so whose answer for this
#: repository's root is a read the scan reports.
WATCHED_RESOLVERS = tuple(sorted(
    name for name, directory in RESOLVED_BY.items()
    if directory in TRACKED_RECORD_DIRECTORIES))


# --------------------------------------------------------------------------
# The scan
# --------------------------------------------------------------------------


def _identifier(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def names_holding(directory: str, tree: ast.Module) -> set[str]:
    """Every name a module could join on to reach `directory`.

    harness_config's constants holding it, and the names this module assigns,
    at module level, either the directory itself or one of those constants.
    """
    constants = {name for name, value in vars(harness_config).items()
                 if isinstance(value, str) and value.rstrip("/") == directory}
    held = set(constants)
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        value = node.value
        literal = (isinstance(value, ast.Constant) and isinstance(value.value, str)
                   and value.value.rstrip("/") == directory)
        if literal or _identifier(value) in constants:
            held.add(node.targets[0].id)
    return held


def outermost_joins(tree: ast.Module) -> list[ast.AST]:
    """Every path join in a module that is not itself part of a longer one, so
    `REPO_ROOT / ".harness" / "history"` is one join rather than two."""
    joins = [node for node in ast.walk(tree) if rules._is_path_join(node)]
    nested = set()
    for node in joins:
        inner = node.left if isinstance(node, ast.BinOp) else node.func.value
        if rules._is_path_join(inner):
            nested.add(id(inner))
    return [node for node in joins if id(node) not in nested]


def reaches(join: ast.AST, directory: str, held: set[str]) -> bool:
    """Whether a join's segments name `directory`: every part of it among the
    join's literal segments, or a name holding it among the join's names."""
    if set(Path(directory).parts) <= set(rules._path_fragments(join)):
        return True
    return any(_identifier(inner) in held for inner in ast.walk(join)
               if isinstance(inner, (ast.Name, ast.Attribute)))


def _root_argument(call: ast.Call) -> ast.AST | None:
    root = next((keyword.value for keyword in call.keywords
                 if keyword.arg == "target_root"), None)
    if root is None and call.args:
        root = call.args[0]
    return root


def record_directory_reads(source: str, module: str, *,
                           directories: tuple[str, ...] = TRACKED_RECORD_DIRECTORIES,
                           resolvers: tuple[str, ...] = WATCHED_RESOLVERS,
                           ) -> list[rules.Flag]:
    """Every place one module reaches a tracked record directory under this
    repository's root, by either route.

    No exemption is applied here: the declared list is asserted equal to what
    this returns, so it records the set rather than hiding it.
    """
    tree = ast.parse(source)
    flags = []
    for directory in directories:
        held = names_holding(directory, tree)
        for join in outermost_joins(tree):
            if rules._names_the_repository_root(join) and reaches(join, directory, held):
                flags.append(rules.Flag(
                    module=module, line=join.lineno,
                    reason=(f"joins {directory} onto this repository's root, "
                            f"which a completed run's records change after its "
                            f"suite has run")))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and rules._callee_name(node) in resolvers
                and rules._is_a_repository_root_name(_root_argument(node))):
            flags.append(rules.Flag(
                module=module, line=node.lineno,
                reason=(f"resolves a record directory this repository tracks "
                        f"through {rules._callee_name(node)} handed this "
                        f"repository's root")))
    return flags


def reading_modules() -> list[str]:
    """Every module under tests/ the scan reports, discovered by globbing."""
    return sorted(path.name for path in rules.all_modules()
                  if record_directory_reads(path.read_text(encoding="utf-8"),
                                            path.name))


#: Every module permitted to reach a tracked record directory under this
#: repository's root, and why its answer cannot move between the tree a
#: clean-clone check tested and a pushed tip differing from it only in its
#: record directories. A mapping, so a name cannot sit here without a reason.
DECLARED_RECORD_READERS = {
    "test_planner_receives_the_standards.py":
        "it does not read what the history directory holds: it resolves the "
        "path of an earlier story's own ending record there and hands it to "
        "the shared baseline resolution, which asks this repository's commit "
        "graph which commits touched that path, to find that story's range. "
        "No later run writes into an earlier story's segment, so no run's "
        "records change which commits touched that record, and the answer is "
        "the same on the tree a clean-clone check tested and on the tip its "
        "run pushed.",
}


# --------------------------------------------------------------------------
# The live suite
# --------------------------------------------------------------------------


def test_the_scan_has_a_tracked_record_directory_to_look_for():
    """The companion assertion every scan needs: a check over no directory
    passes for the wrong reason. Each directory it looks for is one the
    fingerprint leaves out, and git tracks a file under it."""
    assert TRACKED_RECORD_DIRECTORIES
    assert set(TRACKED_RECORD_DIRECTORIES) <= set(
        suite_pass.record_directories(REPO_ROOT, CONFIG))
    assert all(tracked(directory) for directory in TRACKED_RECORD_DIRECTORIES)


def test_the_modules_reaching_a_tracked_record_directory_are_exactly_the_declared_ones():
    assert reading_modules() == sorted(DECLARED_RECORD_READERS)


def test_every_declared_reader_exists_and_says_why_its_answer_cannot_move():
    for name, reason in DECLARED_RECORD_READERS.items():
        assert (TESTS_DIR / name).is_file(), name
        assert reason.strip(), name


# --------------------------------------------------------------------------
# The demonstrations
# --------------------------------------------------------------------------


def planted_reads(directory: str) -> dict[str, str]:
    """Each route to `directory` under this repository's root, as a module."""
    parts = Path(directory).parts
    segments = " / ".join(repr(part) for part in parts)
    root = 'from pathlib import Path\nREPO_ROOT = Path(".")\nHARNESS_ROOT = REPO_ROOT\n'
    planted = {
        "segment-by-segment":
            root + f"RECORDS = REPO_ROOT / {segments} / 'story-001'\n",
        "one-literal":
            root + f"def test_it():\n    assert (REPO_ROOT / {directory!r}).is_dir()\n",
        "joinpath":
            root + f"RECORDS = HARNESS_ROOT.joinpath({', '.join(map(repr, parts))})\n",
        "a-module-level-literal":
            root + f"HELD = {directory!r}\n\n\ndef test_it():\n"
                   f"    assert list((REPO_ROOT / HELD).iterdir())\n",
    }
    constants = [name for name, value in vars(harness_config).items()
                 if isinstance(value, str) and value.rstrip("/") == directory]
    for constant in constants:
        planted[f"harness-config-{constant}"] = (
            root + f"import harness_config\n"
                   f"RECORDS = REPO_ROOT / harness_config.{constant}\n")
        planted[f"an-alias-of-{constant}"] = (
            root + f"import harness_config\nHELD = harness_config.{constant}\n\n\n"
                   f"def test_it():\n    assert (REPO_ROOT / HELD).exists()\n")
    for resolver in WATCHED_RESOLVERS:
        planted[f"the-resolver-{resolver}"] = (
            root + f"import harness_config\n"
                   f"RECORDS = harness_config.{resolver}(REPO_ROOT, {{}})\n")
    return planted


def benign_shapes(directory: str) -> dict[str, str]:
    """Shapes that name `directory`, or this repository, and read neither."""
    parts = Path(directory).parts
    segments = " / ".join(repr(part) for part in parts)
    sibling = " / ".join(repr(part) for part in
                         (*parts[:-1], f"{parts[-1]}-of-the-project"))
    root = 'from pathlib import Path\nREPO_ROOT = Path(".")\n'
    benign = {
        "a-targets-own-records":
            f"def test_it(tmp_path):\n    (tmp_path / {segments}).mkdir(parents=True)\n",
        "the-whole-repository-copied":
            root + "import shutil\n\n\ndef test_it(tmp_path):\n"
                   "    shutil.copytree(REPO_ROOT, tmp_path / 'copy')\n",
        "a-sibling-named-like-it":
            root + f"NOTES = REPO_ROOT / {sibling}\n",
        "a-mention-in-prose":
            f"NOTE = 'a run writes its records under {directory}'\n",
    }
    for resolver in WATCHED_RESOLVERS:
        benign[f"the-resolver-{resolver}-handed-a-target"] = (
            f"import harness_config\n\n\ndef test_it(target):\n"
            f"    harness_config.{resolver}(target, {{}})\n")
    return benign


@pytest.mark.parametrize("directory", TRACKED_RECORD_DIRECTORIES)
def test_the_scan_reports_each_route_to_a_tracked_record_directory(directory):
    for case, source in planted_reads(directory).items():
        assert record_directory_reads(source, case), case


@pytest.mark.parametrize("directory", TRACKED_RECORD_DIRECTORIES)
def test_the_scan_leaves_these_alone(directory):
    for case, source in benign_shapes(directory).items():
        assert record_directory_reads(source, case) == [], case


def test_the_scan_reports_a_directory_it_is_handed_rather_than_one_it_assumes():
    """The scan reads the directories it is given: an untracked directory is
    not looked for, and the same source is reported once the directory is
    handed to it — so the live report is about the directories git tracks
    here, not about a name this module wrote."""
    untracked = "kept/elsewhere/records"
    source = planted_reads(untracked)["segment-by-segment"]

    assert record_directory_reads(source, "planted") == []
    assert record_directory_reads(source, "planted", directories=(untracked,))
