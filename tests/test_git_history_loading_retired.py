"""Independent validation for story-029: loading code out of git history is
retired, and the rule is enforced mechanically.

The story's subject is a *capability that must be gone* and *two scans that
must report it coming back*. Both halves are absences, so nothing here is
asserted by looking once:

  * "no module under tests/ builds a module at runtime" and "no module under
    tests/ other than the shared one asks git for a file's text" are scanned
    here by an implementation written for this file rather than by calling the
    implementer's — two independent readings of the same rule — and each
    absence sits beside the four modules recovered at this story's baseline,
    which the same reading reports;
  * "the scans have reach" is shown against violations planted here, written
    to be different sources from the ones planted beside the scans themselves,
    including a renamed copy of the shared loader — renaming is how the scan
    being replaced was evaded;
  * "each restated comparison fails when its subject is violated" is not
    argued: for each one, this file copies the repository, mutates the
    coordinator so the named subject is violated, runs that one test in the
    copy, and requires it to go red — and runs the same test in the unmutated
    copy first, so a copy that could not run anything would fail as itself
    rather than pass as eleven demonstrations.

Nothing here invokes a model. The coordinator runs that do happen are driven
by the modules under test, in a copy of this repository, through their own
fake runners.

This module is itself governed by the two scans it validates: it constructs no
module and asks git for no file's text, reaching the repository's history only
through the shared reader in `tests/conftest.py`. The one construct it uses
that the construction scan does not cover is a `subprocess` pytest run, which
is a limit that scan states about itself.
"""
import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import story_coordinator
from conftest import (
    BASELINE,
    function_source,
    repository_file_at,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
THIS_FILE = Path(__file__)

#: The one module the story exempts from both rules, stated here rather than
#: read off the implementation, so a widened exemption fails this file too.
SHARED_MODULE = "conftest.py"

#: The four modules that carried the retired practice at this story's
#: baseline. Named independently of the implementer's list.
CARRIED_THE_PRACTICE = (
    "tests/test_story_020_validation.py",
    "tests/test_story_021_validation.py",
    "tests/test_story_024_validation.py",
    "tests/test_story_027_validation.py",
)

#: Where each file named at a past revision in this module lives *now*.
#: story-038 renamed every per-story validation module for the behaviour it
#: validates. A path is asked for at a revision under the name it has there,
#: so every constant naming a revision-era path keeps its historical spelling
#: and every read of the working tree — or node id run against it — goes
#: through this.
TODAY = {
    "tests/test_story_020_validation.py": "tests/test_escalation_resume.py",
    "tests/test_story_021_validation.py": "tests/test_foreign_work_refusal.py",
    "tests/test_story_024_validation.py": "tests/test_escalation_summary.py",
    "tests/test_story_027_validation.py": "tests/test_rerun_refusal.py",
}

def baseline_text(rel: str) -> str:
    """One repository file as it stood at this story's baseline.

    Through the shared reader, bounded at this file's own story range: while
    story-029 is in flight that is HEAD, and once it commits it is the parent
    of its run commit. Both are this story's baseline, and neither is a pinned
    sha a rebase could move.
    """
    return repository_file_at(rel, validation_file=THIS_FILE, bound=BASELINE,
                              repo=REPO_ROOT)


def module_sources() -> dict[str, str]:
    """Every module this suite ships, keyed by file name. Globbed, not named."""
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(TESTS_DIR.glob("*.py"))}


# --------------------------------------------------------------------------
# Rule one, read independently: nothing under tests/ builds a module
# --------------------------------------------------------------------------


#: The closed set of ways source becomes a live module in this process. Named
#: from the language rather than from any helper, which is the whole point of
#: the rule: a module that renames its loader still has to call one of these.
BUILDERS = (
    "spec_from_file_location", "spec_from_loader", "module_from_spec",
    "exec_module", "SourceFileLoader", "SourcelessFileLoader",
    "ExtensionFileLoader", "ModuleType", "import_module", "run_path",
    "run_module",
)

#: Builtins that run source here. Bare calls only — `re.compile` and
#: `ast.literal_eval` are qualified and are not these.
RUNNERS = ("exec", "eval", "compile", "__import__")


def builds_a_module(source: str) -> list[tuple[int, str]]:
    """Every construction site in one module's source: (line, construct).

    Written for this file rather than imported, so that "the suite is clean"
    is established by two implementations that were not derived from each
    other.
    """
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in BUILDERS:
            found.append((node.lineno, func.attr))
        elif isinstance(func, ast.Name) and func.id in BUILDERS + RUNNERS:
            found.append((node.lineno, func.id))
    return found


def test_no_module_under_tests_builds_a_module_except_the_shared_one():
    """The rule, read by this file's own scan.

    Its control is the four modules recovered at this story's baseline, below:
    the same reading reports every one of them, so the emptiness here is the
    practice being gone rather than the reading having stopped seeing.
    """
    offenders = {name: builds_a_module(source)
                 for name, source in module_sources().items()
                 if name != SHARED_MODULE and builds_a_module(source)}
    assert offenders == {}, offenders


@pytest.mark.parametrize("rel", CARRIED_THE_PRACTICE)
def test_this_files_scan_reports_each_module_at_this_storys_baseline(rel):
    """The direct evidence that the rule would have caught what it is for,
    read by this file's own scan rather than by the implementation's."""
    found = builds_a_module(baseline_text(rel))
    assert found, rel


def test_this_files_scan_reports_a_loader_however_its_helpers_are_named():
    """Renaming is how the superseded name-matching scan was evaded, so it is
    shown rather than argued: two loaders that do the same thing and share not
    one identifier, both reported with the same constructs.

    The shared loader in `tests/conftest.py` is the third: it is reported too,
    which is why it is the module the rule exempts by name.
    """
    one = ("import importlib.machinery, importlib.util\n"
           "def load_variant(label, where):\n"
           "    ldr = importlib.machinery.SourceFileLoader(label, str(where))\n"
           "    sp = importlib.util.spec_from_loader(ldr.name, ldr)\n"
           "    mod = importlib.util.module_from_spec(sp)\n"
           "    ldr.exec_module(mod)\n"
           "    return mod\n")
    renamed = ("import importlib.machinery as m, importlib.util as u\n"
               "def _summon_the_old_one(tag, place):\n"
               "    fetcher = m.SourceFileLoader(tag, str(place))\n"
               "    plan = u.spec_from_loader(fetcher.name, fetcher)\n"
               "    thing = u.module_from_spec(plan)\n"
               "    fetcher.exec_module(thing)\n"
               "    return thing\n")

    assert set(renamed.split()).isdisjoint(
        {"load_variant", "ldr", "sp", "mod", "where", "label"})
    assert [construct for _, construct in builds_a_module(one)] \
        == [construct for _, construct in builds_a_module(renamed)]
    assert len(builds_a_module(renamed)) == 4
    assert builds_a_module(function_source(
        (TESTS_DIR / SHARED_MODULE).read_text(encoding="utf-8"), "_load_module"))


@pytest.mark.parametrize("planted", [
    pytest.param("import importlib.util as u\n"
                 "def probe(p):\n"
                 "    s = u.spec_from_file_location('x', p)\n"
                 "    m = u.module_from_spec(s)\n"
                 "    s.loader.exec_module(m)\n", id="aliased-importlib"),
    pytest.param("from importlib.machinery import SourceFileLoader as L\n"
                 "def probe(p):\n"
                 "    L('x', str(p)).exec_module(object())\n",
                 id="loader-imported-under-another-name"),
    pytest.param("def probe(text):\n"
                 "    ns = {}\n"
                 "    exec(text, ns)\n"
                 "    return ns['run_story']\n", id="exec-recovered-source"),
    pytest.param("from importlib import import_module\n"
                 "def probe():\n"
                 "    return import_module('story_coordinator')\n",
                 id="import-module"),
])
def test_this_files_scan_reports_a_planted_construction(planted):
    """Its reach, demonstrated on sources written here — deliberately not the
    ones planted beside the scan under test."""
    assert builds_a_module(planted), planted


# --------------------------------------------------------------------------
# Rule two, read independently: only the shared module asks git for text
# --------------------------------------------------------------------------


CONTENT_SUBCOMMANDS = ("show", "cat-file")


def _literals(node: ast.AST) -> str:
    """An argument's literal fragments joined; computed pieces contribute
    nothing, so `f"{rev}:{path}"` reads as `":"`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value for part in node.values
                       if isinstance(part, ast.Constant)
                       and isinstance(part.value, str))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _literals(node.left) + _literals(node.right)
    return ""


def _mentions_this_repository(node: ast.Call) -> bool:
    """Whether a call names one of the names that stand for this repository,
    in an argument or in `cwd=`. A throwaway repository a test built for
    itself is another history and is not this rule's subject."""
    roots = ("REPO_ROOT", "HARNESS_ROOT")
    candidates = list(node.args) + [kw.value for kw in node.keywords
                                    if kw.arg in ("cwd", "repo")]
    return any(isinstance(inner, ast.Name) and inner.id in roots
               for candidate in candidates for inner in ast.walk(candidate))


def reads_a_files_text(source: str) -> list[int]:
    """Every call in one module that asks git for a repository file's text.

    Both shapes: the spawned list, `subprocess.run(["git", ...])`, and the
    wrapped one, `git(REPO_ROOT, "show", f"{rev}:{path}")`, which is what the
    four offending modules actually wrote. Recognized by shape — a content
    subcommand beside a `<revision>:<path>` argument — so no helper name
    appears here and renaming one changes nothing.
    """
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if node.args and isinstance(node.args[0], ast.List) \
                and node.args[0].elts \
                and _literals(node.args[0].elts[0]) == "git":
            words = list(node.args[0].elts)
            targeted = _mentions_this_repository(node) or not any(
                _literals(word) == "-C" for word in words)
        elif _mentions_this_repository(node):
            words = list(node.args)
            targeted = True
        else:
            continue
        if not targeted:
            continue
        if not any(_literals(word) in CONTENT_SUBCOMMANDS for word in words):
            continue
        spec = [_literals(word) for word in words]
        if any(":" in text and not text.startswith("--") for text in spec) \
                or any(text in ("blob", "-p") for text in spec):
            found.append(node.lineno)
    return found


def test_no_module_under_tests_reads_a_files_text_out_of_git_except_the_shared_one():
    """The rule, read by this file's own scan. Its control is the same four
    baseline modules below, every one of which this reading reports."""
    offenders = {name: reads_a_files_text(source)
                 for name, source in module_sources().items()
                 if name != SHARED_MODULE and reads_a_files_text(source)}
    assert offenders == {}, offenders


@pytest.mark.parametrize("rel", CARRIED_THE_PRACTICE)
def test_this_files_reader_scan_reports_each_module_at_this_storys_baseline(rel):
    assert reads_a_files_text(baseline_text(rel)), rel


@pytest.mark.parametrize("planted", [
    pytest.param("import subprocess\n"
                 "def probe(rev, rel):\n"
                 "    return subprocess.run(['git', '-C', str(REPO_ROOT),\n"
                 "        'show', f'{rev}:{rel}'], capture_output=True).stdout\n",
                 id="spawned-show"),
    pytest.param("def probe(rev, rel):\n"
                 "    return git(HARNESS_ROOT, 'show', rev + ':' + rel)\n",
                 id="wrapped-show-with-a-concatenated-spec"),
    pytest.param("import subprocess\n"
                 "def probe(sha):\n"
                 "    subprocess.check_output(['git', 'cat-file', 'blob', sha],\n"
                 "                            cwd=REPO_ROOT)\n",
                 id="cat-file-blob"),
])
def test_this_files_reader_scan_reports_a_planted_read(planted):
    assert reads_a_files_text(planted), planted


def test_this_files_reader_scan_reports_a_renamed_reader():
    """The same renaming demonstration as for rule one: two readers with no
    identifier in common, both reported."""
    one = ("def old_text(rel):\n"
           "    revision = pre_story()\n"
           "    return git(REPO_ROOT, 'show', f'{revision}:{rel}')\n")
    renamed = (one.replace("old_text", "way_back_when")
               .replace("revision", "moment").replace("pre_story", "before"))
    assert "old_text" not in renamed
    assert reads_a_files_text(one) and reads_a_files_text(renamed)


# --------------------------------------------------------------------------
# The scans as the story requires them to be stated
# --------------------------------------------------------------------------


def test_the_construction_scan_reports_violations_written_here():
    """Its reach, against sources this file wrote, including the renamed
    loader: the implementation under test is held to what this file's own scan
    reports, so a scan narrowed to its own planted examples fails here."""
    from test_baseline_honesty import module_construction

    for planted in (
        "import importlib.util as u\n"
        "def probe(p):\n"
        "    return u.module_from_spec(u.spec_from_file_location('x', p))\n",
        "def probe(text):\n    ns = {}\n    exec(text, ns)\n",
        "from importlib import import_module\n"
        "def probe():\n    return import_module('story_coordinator')\n",
    ):
        assert module_construction(planted, "probe.py"), planted


def test_the_reader_scan_reports_violations_written_here():
    from test_baseline_honesty import git_text_reads

    for planted in (
        "def probe(rel):\n"
        "    return git(REPO_ROOT, 'show', f'{pre_story()}:{rel}')\n",
        "import subprocess\n"
        "def probe(rev, rel):\n"
        "    subprocess.run(['git', '-C', str(HARNESS_ROOT), 'show',\n"
        "                    rev + ':' + rel])\n",
    ):
        assert git_text_reads(planted, "probe.py"), planted


@pytest.mark.parametrize("rel", CARRIED_THE_PRACTICE)
def test_both_shipped_scans_report_each_module_at_this_storys_baseline(rel):
    """The verification requirement stated per module: this is the only direct
    evidence either scan would have caught the practice it retires."""
    from test_baseline_honesty import git_text_reads, module_construction

    before = baseline_text(rel)
    assert module_construction(before, Path(rel).name), rel
    assert git_text_reads(before, Path(rel).name), rel
    assert before != (REPO_ROOT / TODAY[rel]).read_text(encoding="utf-8"), rel


# --------------------------------------------------------------------------
# The restated comparisons, each shown red when its subject is violated
# --------------------------------------------------------------------------


COORDINATOR_REL = "orchestration/story_coordinator.py"

#: One entry per restated comparison: the test that replaced it, and an edit
#: to the coordinator that violates the subject that test names. The edit is
#: the demonstration — a replacement assertion that cannot go red is a
#: description of today's output rather than a check on it.
RESTATED = [
    pytest.param(
        "tests/test_story_021_validation.py",
        "test_a_clean_fresh_run_is_what_it_was_before_the_check_existed",
        'f"{name} stage completed"', 'f"{name} stage finished"',
        id="021-clean-run-events"),
    pytest.param(
        "tests/test_story_021_validation.py",
        "test_a_story_artifact_no_longer_reaches_a_story_commit",
        # Since story-117 what keeps the artifact out of the story commit is
        # that the run works in a worktree the artifact was never written into,
        # rather than a refusal for the developer's dirty tree. So the edit
        # that violates the subject is the one that puts the run back in the
        # tree it was invoked from, where `git add -A` reaches the artifact.
        "    if worktrees.stands_on(target_root, branch):",
        "    if True:",
        id="021-artifact-absorbed"),
    pytest.param(
        "tests/test_story_027_validation.py",
        "test_a_first_run_of_a_story_whose_branch_does_not_exist_is_unaffected",
        # The test reads the marker from the coordinator, so rewording the
        # marker is no violation. What it holds is that the completion commit
        # closes on the marker, so the edit composes the message to close on
        # text of its own instead.
        "    body = COMPLETION_COMMIT_MARKER",
        '    body = "Made by something else entirely."',
        id="027-first-run-commit-message"),
    pytest.param(
        "tests/test_story_027_validation.py",
        "test_a_completed_state_still_meets_the_already_ended_refusal",
        "already ended with status", "has already ended with status",
        id="027-already-ended-message"),
    pytest.param(
        "tests/test_story_027_validation.py",
        "test_the_defect_this_closes_is_recorded_and_the_same_move_is_refused",
        "            return _refuse_finished_branch(branch, run_dir, finished)",
        "            pass",
        id="027-rerun-onto-finished-branch"),
    pytest.param(
        "tests/test_story_024_validation.py",
        "test_the_four_pre_existing_sections_carry_the_text_they_carried",
        'f"## Status\\nEscalated"', 'f"## Status\\nStopped"',
        id="024-status-section-body"),
    pytest.param(
        "tests/test_story_024_validation.py",
        "test_escalation_reason_returns_the_string_it_returned_before",
        '"verification failed and retries are exhausted"',
        '"verification failed, and that is all we will say"',
        id="024-escalation-reason-string"),
    pytest.param(
        "tests/test_story_024_validation.py",
        "test_an_escalation_writes_no_new_file_to_the_run_directory",
        # Since story-256 the summary is written as one part of a recording
        # that attempts every part; the stray artifact is planted after it.
        '            escalation_summary(run_dir, state, reason),\n'
        '        ),\n'
        '    )\n'
        '    return 2\n',
        '            escalation_summary(run_dir, state, reason),\n'
        '        ),\n'
        '    )\n'
        '    (run_dir / "a-stray-artifact.json").write_text("{}\\n", encoding="utf-8")\n'
        '    return 2\n',
        id="024-escalation-run-directory"),
    pytest.param(
        "tests/test_story_024_validation.py",
        "test_reason_is_still_the_section_immediately_after_status",
        '        f"## Reason\\n{reason}",',
        '        "## Interloper\\nwedged in",\n        f"## Reason\\n{reason}",',
        id="024-reason-immediately-after-status"),
    pytest.param(
        "tests/test_story_020_validation.py",
        "test_the_refusal_this_story_narrowed_is_named_at_both_ends_of_its_range",
        'if state and state.status == "completed":',
        'if state and state.status != "running":',
        id="020-narrowed-refusal"),
    # The assertion reads RunState's fields rather than a typed copy of them,
    # so a defaulted field added to the dataclass loads from an old file and
    # is no violation. What it still holds is that an old file loads because
    # every later field is defaulted when it is missing, so the violation is a
    # loader that stops defaulting them.
    pytest.param(
        "tests/test_story_020_validation.py",
        "test_a_state_file_written_before_this_story_still_loads",
        '    return RunState(**json.loads(path.read_text(encoding="utf-8")))',
        '    loaded = json.loads(path.read_text(encoding="utf-8"))\n'
        "    return RunState(**{name: loaded[name]\n"
        "                       for name in RunState.__dataclass_fields__})",
        id="020-pre-story-state-shape"),
]


def ignored_paths(repo: Path) -> frozenset[str]:
    """Every path `repo`'s git reports as ignored, relative to its root.

    Asked of git rather than read out of `.gitignore`, so that a directory
    added to that file later is known here with nobody editing this module.
    `--directory` collapses a wholly-ignored directory to one entry, which is
    what keeps this from listing every file under `.harness/runs`; `-z` asks
    for NUL-separated paths, which is the form git does not quote, so a path
    carrying an unusual byte arrives as itself.

    Entries come back with a trailing slash on directories and that slash is
    stripped here, because the caller below compares these against bare
    directory entry names rather than against git's spelling of them.
    """
    listed = subprocess.run(
        ["git", "ls-files", "--others", "--ignored", "--directory",
         "--exclude-standard", "-z"],
        cwd=repo, capture_output=True, text=True, check=True).stdout
    return frozenset(entry.rstrip("/") for entry in listed.split("\0") if entry)


def run_git(arguments: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """Run one git command in `cwd` with its output captured, raising with
    what git wrote on stderr when it exits non-zero.

    `copy_repository` below routes every git command it makes through this
    rather than through `check=True`, because a `CalledProcessError` carries
    the exit status and nothing else: a clone that cannot be made would error
    the fixtures with `returned non-zero exit status 128`, and the line git
    wrote saying why would be in a captured stderr nobody printed. The shape
    of the message — the command, then git's stripped stderr — is the one
    `_build_clone` in orchestration/story_coordinator.py already raises in.
    """
    result = subprocess.run(["git", *arguments], cwd=cwd,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"Could not run git {' '.join(arguments)} in {cwd}: "
            f"{result.stderr.strip()}")
    return result


def copy_repository(destination: Path, source: Path = REPO_ROOT) -> Path:
    """Copy `source` to `destination`, carrying what the repository is and
    leaving behind what the runs left in it.

    What the copy exists for is the history and the working tree: every
    assertion the copy is made for bounds itself at its own story's commit
    range and cannot resolve one without the history, and a subprocess pytest
    run in the copy imports the tracked source and tests as they stand.

    The copy's `.git` is a git directory of its own, made by cloning `source`
    into `destination` before anything else is put there. It is not the
    source's `.git` entry copied across, because that entry is not always a
    directory: in a worktree `.git` is a one-line file, `gitdir: <path>`,
    naming the real repository's git directory. A copy that carried that file
    would look like a repository and be a pointer into the one it was copied
    from — every read of git in the copy would read the source's refs and
    objects, and every write would write them — which is exactly what copying
    rather than mutating in place exists to prevent. Every harness run of this
    suite happens in a worktree, so that is the case the copy meets on every
    run the harness makes of it. A clone resolves the pointer itself, so
    nothing here spells git's worktree layout, and the remote the clone
    records is removed afterwards so the copy holds no reference back to the
    source at all.

    The clone is made over git's normal transport (`--no-local`), so git
    negotiates a pack over a pipe and never reads the source's object files —
    the same decision `_build_clone` in orchestration/story_coordinator.py
    records for the clean-clone check, for the reason given in its docstring
    and in the ARCHITECTURE.md record of the CI runs that forced it. Two
    clones of this repository in one system should be made the way the
    repository decided clones of it are made. It also means the copy's object
    files are its own rather than hardlinks into the source, which is what
    "no reference back to the source" has to mean for the copy to be that.

    The working tree is then laid over the clone rather than taken from it.
    A clone checks out HEAD's tree, and what the nested pytest runs must see
    is the tree under test: on every harness run the story's own uncommitted
    edits are what is being validated, and a checkout would hand the copy the
    last commit instead. So the clone is made without a checkout, the source's
    working tree is copied over it with `.git` left behind at the root, and
    the copy's index is rebuilt from its HEAD so git in the copy reports the
    overlaid tree as the source would — the same edits, as modifications
    against the same commit.

    What the overlay leaves behind is everything git ignores. `.harness/runs`
    and `.harness/logs` are the reason that matters: they are where this
    harness's own runs accumulate, they are not part of the repository this
    copy reproduces, and they grow with every story that runs — so a copy that
    carried them would get slower without a line here changing. The venvs go
    for the same reason, and so does any directory `.gitignore` gains later,
    because the exclusion list is `ignored_paths` above and not a list of
    patterns written down here.

    A list of patterns is also the wrong instrument, which is why none is
    used: `shutil.ignore_patterns` fnmatches bare entry names, so `.harness/runs/`
    would match nothing and an exclusion that looked derived would exclude
    nothing. The callable below compares the repository-relative path of each
    entry instead, which is the form git reports.
    """
    # The clone is the first thing asked of the source, ahead of the ignored
    # listing: both only read it, and a source that is not a repository is
    # then reported with the line git wrote refusing to clone it rather than
    # with `ls-files` failing first.
    run_git(["clone", "--quiet", "--no-local", "--no-checkout", str(source),
             str(destination)], cwd=source)
    run_git(["remote", "remove", "origin"], cwd=destination)

    excluded = ignored_paths(source)

    def leave_behind(directory, names):
        relative = os.path.relpath(directory, source)
        if relative == os.curdir:
            return {name for name in names
                    if name == ".git" or name in excluded}
        prefix = f"{Path(relative).as_posix()}/"
        return {name for name in names if f"{prefix}{name}" in excluded}

    shutil.copytree(source, destination, ignore=leave_behind,
                    dirs_exist_ok=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    run_git(["reset", "--quiet"], cwd=destination)
    return destination


@pytest.fixture(scope="module")
def repo_copy(tmp_path_factory) -> Path:
    """A copy of this repository, history included, that a test may mutate.

    Copied rather than mutated in place because the subject of every case
    below is a coordinator edit, and the repository this suite is running from
    is the one being validated. That argument only holds if the copy's `.git`
    is its own: a copied `gitdir:` pointer — which is what `.git` is in the
    worktree every harness run works in — would make the copy's git *be* the
    source's, so a mutation committed or reset in the copy would land in the
    repository being validated. `copy_repository` above clones the history
    into a git directory of the copy's own and lays this working tree over it,
    uncommitted edits included, so the copy is a repository and not a name for
    this one. The run and log directories do not come along, because they are
    not part of the repository being validated. That helper is the only
    copying in this module, so what this fixture carries and what the
    assertions below inspect cannot drift apart.
    """
    return copy_repository(tmp_path_factory.mktemp("repo") / "level-five")


def run_one_test(repo: Path, rel: str, test: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", f"{rel}::{test}", "-q",
         "-p", "no:cacheprovider"],
        cwd=repo, capture_output=True, text=True,
    )


@pytest.mark.parametrize("rel,test,old,new", RESTATED)
def test_each_restated_assertion_fails_when_its_subject_is_violated(
    repo_copy, rel, test, old, new,
):
    """The other half, and it is the one that cannot be read off source: the
    replacement is run against a coordinator edited so the subject it names is
    violated, and it must go red.

    The unmutated run is the control, and it is what makes the red mean
    something: a copy that could not import, collect or run would fail
    identically under every mutation. So each case asserts green first, then
    red, on the same copy.
    """
    coordinator = repo_copy / COORDINATOR_REL
    # The control is the coordinator as it stands, not as it stood at this
    # story's endpoint. Pinning it there paired a frozen coordinator with a
    # workflow definition that keeps moving — story-028 reshaped the verifier's
    # on_failure and clean_clone keys, and the pinned coordinator could no
    # longer run against them, so every case failed its *control* rather than
    # its subject. The subject here is that a restated assertion goes red when
    # what it names is violated, which is a property of the assertion and the
    # code it is about; each `old` below is still matched exactly once, and the
    # green-then-red pair is unchanged.
    pristine = (REPO_ROOT / COORDINATOR_REL).read_text(encoding="utf-8")
    coordinator.write_text(pristine, encoding="utf-8")

    before = run_one_test(repo_copy, TODAY[rel], test)
    assert before.returncode == 0, before.stdout[-3000:] + before.stderr[-2000:]
    assert "1 passed" in before.stdout, before.stdout[-2000:]

    assert old in pristine, (test, old)
    coordinator.write_text(pristine.replace(old, new, 1), encoding="utf-8")
    try:
        after = run_one_test(repo_copy, TODAY[rel], test)
    finally:
        coordinator.write_text(pristine, encoding="utf-8")

    assert after.returncode != 0, (
        f"{test} passed with its subject violated\n" + after.stdout[-3000:])
    assert test in after.stdout, after.stdout[-2000:]
