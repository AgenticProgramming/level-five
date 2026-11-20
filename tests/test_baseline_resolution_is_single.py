"""story-026: one resolution of a story's own commit range, not two.

story-015 put the resolution of a story's own commit range in
`tests/conftest.py`. `tests/test_story_011_validation.py` kept a second one —
`story_revision()`, which walked the coordinator's own history for the oldest
revision carrying the marker string "execution-history". Both resolved the
same pair. This story deletes the local one and points its single caller at
the shared one.

Nothing here reads the two edits and agrees with them. What is validated is
that exactly one resolution survives under `tests/`, by a scan that is shown
reporting a reintroduced copy placed in front of it — and by committed
evidence, since the pre-story text of the very file this story edited carries
the copy the scan must catch.

The absence carries controls that construct the violation and show the same
check reporting it. The pre-story text recovered in `pre_story_source` is the
recurring one, and a recovery gone quietly empty fails those controls rather
than taking them with it: each asserts the scan reports that text.
"""
import ast
import functools
from pathlib import Path

from conftest import BASELINE, repository_file_at

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"

STORY_011_REL = "tests/test_story_011_validation.py"

SHARED_NAMES = ("story_commit_range", "story_diff")

# --------------------------------------------------------------------------
# Committed evidence: the tree this story started from
# --------------------------------------------------------------------------


@functools.lru_cache(maxsize=None)
def pre_story_source(rel: str) -> str:
    """One file as it stood before this story touched it.

    Resolved through the shared resolution applied to *this* file: HEAD while
    story-026 is in flight, the parent of this story's own run commit once it
    commits. No pinned SHA, so a rebase or a squash does not move the answer.
    """
    return repository_file_at(rel, validation_file=Path(__file__),
                              bound=BASELINE, repo=REPO_ROOT)


# --------------------------------------------------------------------------
# One resolution survives
# --------------------------------------------------------------------------


SPAWNING_CALLS = ("run", "check_output", "Popen", "call", "check_call")
REPOSITORY_ROOT_NAMES = ("REPO_ROOT", "HARNESS_ROOT")


def _literal_text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
    return None


def _git_argument_list(node: ast.Call) -> list[ast.expr] | None:
    if not node.args:
        return None
    first = node.args[0]
    if not isinstance(first, ast.List) or not first.elts:
        return None
    if _literal_text(first.elts[0]) != "git":
        return None
    return list(first.elts)


def _targets_the_repository_root(node: ast.Call, elements: list[ast.expr]) -> bool:
    """Whether this git call runs against the repository under test.

    Read the same way `tests/test_baseline_honesty.py` reads it: a `-C` or a
    `cwd=` naming one of the module-level names that stand for this
    repository, or no stated target at all — which inherits pytest's working
    directory and so names this repository by default.
    """
    target = None
    for index, element in enumerate(elements[:-1]):
        if _literal_text(element) == "-C":
            target = elements[index + 1]
            break
    else:
        for keyword in node.keywords:
            if keyword.arg == "cwd":
                target = keyword.value
                break
    if target is None:
        return True
    return any(isinstance(inner, ast.Name) and inner.id in REPOSITORY_ROOT_NAMES
               for inner in ast.walk(target))


def range_resolutions(source: str) -> list[int]:
    """Every line where a module bounds a diff of this repository itself.

    What this catches, and only this: a `subprocess` git invocation aimed at
    the repository under test whose subcommand is `diff`, or which passes a
    `--diff-filter`. That is the shape of a story's own commit range being
    resolved and compared locally — it is what the deleted `story_revision()`
    existed to feed, and it is what `conftest.story_diff` now does on every
    caller's behalf. A module that asks git for *text* (`show`) or walks a
    log for a revision it hands to `show` is not doing this; that is what
    story-011's `pre_story_coordinator_source` did, and this story
    deliberately left it alone.

    Deliberately narrow: it reports the shape the deleted copy had, whatever
    the helper carrying it is called.
    """
    found = []
    tree = ast.parse(source)
    imported = {alias.asname or alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and node.module == "subprocess"
                for alias in node.names if alias.name in SPAWNING_CALLS}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        spawns = (func.attr in SPAWNING_CALLS if isinstance(func, ast.Attribute)
                  else isinstance(func, ast.Name) and func.id in imported)
        if not spawns:
            continue
        elements = _git_argument_list(node)
        if elements is None or not _targets_the_repository_root(node, elements):
            continue
        literals = [_literal_text(element) for element in elements]
        if "diff" in literals or any(
                text is not None and text.startswith("--diff-filter")
                for text in literals):
            found.append(node.lineno)
    return found


def test_the_scan_reports_a_reintroduced_copy():
    """The control for the absence below, constructed rather than observed.

    A module carrying the copy this story removed — a revision resolved out
    of git history and handed to a diff of this repository — is reported. The
    same module with its diff aimed at a repository it built for itself is
    not, so the scan is reading the target and has not simply stopped seeing
    git calls.
    """
    reintroduced = (
        "import subprocess\n"
        "def story_revision():\n"
        "    return subprocess.run(['git', '-C', str(REPO_ROOT), 'log',\n"
        "                           '--format=%H'], capture_output=True).stdout\n"
        "def test_nothing_was_touched():\n"
        "    result = subprocess.run(['git', '-C', str(REPO_ROOT), 'diff',\n"
        "                             baseline, story_revision(), '--', 'prompts/'],\n"
        "                            capture_output=True)\n"
        "    assert result.stdout == ''\n"
    )
    assert range_resolutions(reintroduced)
    assert range_resolutions(reintroduced.replace("str(REPO_ROOT)", "str(root)")) == []


def test_the_scan_reports_the_copy_this_story_removed():
    """The second control, and this one is committed evidence rather than a
    construction: the pre-story text of the file this story edited carried
    exactly the copy the scan must catch."""
    assert range_resolutions(pre_story_source(STORY_011_REL))


def test_only_conftest_resolves_a_storys_own_commit_range():
    """The absence, over every module under tests/.

    `tests/conftest.py` is where the resolution lives; it is exempt here for
    the same reason `test_baseline_honesty.EXEMPT_MODULES` exempts it, and
    the assertion below checks it really still holds the resolution rather
    than taking the exemption on trust.
    """
    def sweep(sources: dict[str, str]) -> dict[str, list[int]]:
        return {name: lines for name, lines in
                ((name, range_resolutions(text)) for name, text in sources.items())
                if lines}

    sources = {path.name: path.read_text(encoding="utf-8")
               for path in sorted(TESTS_DIR.glob("*.py"))
               if path.name != "conftest.py"}
    assert sweep(sources) == {}, sweep(sources)
    assert len(sources) >= 15

    # The control, over the same sweep rather than over one file: put the
    # pre-story text of story-011's module back in front of it and the sweep
    # names that module. Without this, a sweep that had stopped seeing git
    # calls would report the same clean result.
    reintroduced = {**sources,
                    Path(STORY_011_REL).name: pre_story_source(STORY_011_REL)}
    assert set(sweep(reintroduced)) == {Path(STORY_011_REL).name}

    resolution = (TESTS_DIR / "conftest.py").read_text(encoding="utf-8")
    for name in SHARED_NAMES:
        assert f"def {name}" in resolution, name
