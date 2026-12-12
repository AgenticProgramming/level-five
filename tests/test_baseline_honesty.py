"""A test that cannot fail must not count as validation.

Five stories shipped an "X is unchanged" assertion that resolved its
baseline as `git diff HEAD` — the working tree against the last commit.
The coordinator commits the working tree in `_complete`, so on the finished
branch that diff is empty for every path in the repository and the
assertion holds no matter what the story did. story-009's
`test_the_definitions_this_story_injects_are_unchanged` asserted `schemas/`
was unchanged and passed on a branch that added `schemas/manifest.json`.

Prose guidance was tried here and failed: `.harness/docs/ARCHITECTURE.md`
recorded the rule, `.harness/config.yaml` injects that document into every
stage, and `git diff HEAD` was written four more times anyway. So this
module is a mechanical check rather than a paragraph.

What it covers, and only this: a `subprocess` git invocation that targets
*this* repository's root and carries a HEAD-derived revision or a
working-tree status query. It is deliberately narrow. It catches the one
idiom above.

The rules that joined it are each as narrow, and the newest of them is the
one that reads the negative control itself: a test that plants a phrase into
a value and then asserts that same phrase against that same value has
demonstrated string concatenation rather than the check it stood beside.
Each rule here decides one mechanical question about one shape. **This module
does not catch the general class of vacuous assertions, and nothing in it
should be read as claiming it does.** An assertion can still be empty on both
sides of an honest baseline, tautological, or aimed at the wrong subject, and
no AST scan will say so. What is left to `prompts/story-tester.md` is
everything the shapes do not reach: that an absence assertion carries a
negative control at all, and that the control it carries is one the subject
could actually turn red.

The regression set is committed evidence rather than a constructed fixture:
the four merged instances are recovered from git history at the revision
preceding this story's own commit, and story-013's is read from the
archived pre-reset copy under `.harness/runs-archive/`.
"""
import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import context_assembler
from conftest import BASELINE, repository_config, repository_file_at

REPO_ROOT = Path(__file__).resolve().parents[1]
#: The suite every scan here reads, where this repository's configuration
#: says its tests live.
TESTS_DIR = REPO_ROOT / repository_config()["tests_dir"]

#: The exemption, stated here rather than inferred from anything. Exactly one
#: module is exempt: the one holding the shared baseline resolution, which is
#: the single place in the suite where comparing the working tree against HEAD
#: is the *correct* answer — it is the right baseline while a story is still
#: in flight, and the resolution exists so no other module has to write it.
#: Every per-story validation file is subject to the check, including the four
#: this story repaired.
EXEMPT_MODULES = ("conftest.py",)

#: Module-level names that stand for the repository under test. A git call
#: pointed at one of these is asking about this repository; a call pointed at
#: a path a test built for itself under tmp_path is not, and is not the check's
#: business.
REPOSITORY_ROOT_NAMES = ("REPO_ROOT", "HARNESS_ROOT")

#: The four files this story repaired, plus the archived fifth instance.
REPAIRED_FILES = (
    "tests/test_story_007_validation.py",
    "tests/test_story_008_validation.py",
    "tests/test_story_009_validation.py",
    "tests/test_story_010_validation.py",
)
ARCHIVED_INSTANCE = (
    ".harness/runs-archive/story-013-vacuous-tests/"
    "pre-reset-test_story_013_validation.py"
)

#: Where each of the files named at a past revision above lives *now*.
#: story-038 renamed every per-story validation module for the behaviour it
#: validates, and merged two pairs of them. A path is asked for at a revision
#: under the name it has there, so the constants above keep their historical
#: spelling and every read of the working tree goes through this.
TODAY = {
    "tests/test_story_007_validation.py": "tests/test_stage_output_ownership.py",
    "tests/test_story_008_validation.py": "tests/test_planner_injection.py",
    "tests/test_story_009_validation.py": "tests/test_planner_injection.py",
    "tests/test_story_010_validation.py": "tests/test_attempt_archiving.py",
    "tests/test_story_020_validation.py": "tests/test_escalation_resume.py",
    "tests/test_story_021_validation.py": "tests/test_foreign_work_refusal.py",
    "tests/test_story_024_validation.py": "tests/test_escalation_summary.py",
    "tests/test_story_027_validation.py": "tests/test_rerun_refusal.py",
    "tests/test_story_029_validation.py":
        "tests/test_git_history_loading_retired.py",
}


# --------------------------------------------------------------------------
# The check
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Flag:
    module: str
    line: int
    reason: str

    def __str__(self) -> str:
        return f"{self.module}:{self.line}: {self.reason}"


def _literal_text(node: ast.AST) -> str | None:
    """The leading literal text of an argument, or None if it has none.

    A plain string yields itself. An f-string yields its literal prefix, so
    `f"HEAD~{n}"` is read as a HEAD-derived revision while `f"{revision}:{path}"`
    — which resolves a revision the test computed — is not.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
    return None


def _names_the_repository_root(node: ast.AST) -> bool:
    return any(
        isinstance(inner, ast.Name) and inner.id in REPOSITORY_ROOT_NAMES
        for inner in ast.walk(node)
    )


#: The call names that spawn a process. Matched on the name alone, never on
#: what it is qualified by: `subprocess.run`, `sp.run` under an aliased
#: import, and a bare `run` under `from subprocess import run` are the same
#: call, and requiring the module to be spelled a particular way made the
#: check evadable by an import statement. What identifies these calls is the
#: literal "git" at the head of their argument list, which _git_argument_list
#: already insists on, so matching the tail loses nothing.
SPAWNING_CALLS = ("run", "check_output", "Popen", "call", "check_call")


def _imported_names(tree: ast.Module, module: str,
                    wanted: object) -> dict[str, str]:
    """What this module bound from `module`, as local name to original name.

    Read off the import statements, which is a fact stated in the source, not
    a value anything has to resolve. `from subprocess import run` binds `run`
    to `run`; `from subprocess import run as sh` binds `sh` to `run`.

    The alias handling lives here once. The reader rule below reaches it
    through `_imported_spawners`, and the history rule at the foot of this
    module reaches it directly for the helpers it names — a second copy of
    "which local name stands for which import" is exactly the kind of thing
    that gets fixed in one place and left wrong in the other.
    """
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == module:
            bound.update({alias.asname or alias.name: alias.name
                          for alias in node.names if alias.name in wanted})
    return bound


def _imported_spawners(tree: ast.Module) -> frozenset[str]:
    """Names this module bound directly from `subprocess`."""
    return frozenset(_imported_names(tree, "subprocess", SPAWNING_CALLS))


def _is_subprocess_call(node: ast.Call, imported: frozenset[str]) -> bool:
    """Whether this call spawns a process, however subprocess was imported.

    Two forms, and the asymmetry between them is deliberate.

    A qualified call matches on the attribute alone, whatever qualifies it:
    `subprocess.run` and `sp.run` under an aliased import are the same call,
    and requiring the module to be spelled one way made the check evadable by
    an import statement.

    A bare call matches only when the module imported that name from
    `subprocess`. Matching every bare `run(...)` would flag the legitimate
    `run = functools.partial(subprocess.run, cwd=root)` idiom, where the
    target *is* declared — one line above the call. Chasing that binding
    means following assignments, and this check does not evaluate or track
    values; it reads what the source states. Imports are stated. A local
    rebinding is not, and is left uncovered rather than guessed at.
    """
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr in SPAWNING_CALLS
    return isinstance(func, ast.Name) and func.id in imported


def _git_argument_list(node: ast.Call) -> list[ast.expr] | None:
    """The argument list of a git invocation, or None if this is not one."""
    if not node.args:
        return None
    first = node.args[0]
    if not isinstance(first, ast.List) or not first.elts:
        return None
    if _literal_text(first.elts[0]) != "git":
        return None
    return list(first.elts)


def _declared_target(node: ast.Call, elements: list[ast.expr]) -> ast.expr | None:
    """The expression naming where this git call runs, or None if it names none.

    `-C <path>` in the argument list, or the `cwd=` keyword. Which of the two
    is used does not matter; that a target was stated at all does.
    """
    for index, element in enumerate(elements[:-1]):
        if _literal_text(element) == "-C":
            return elements[index + 1]
    for keyword in node.keywords:
        if keyword.arg == "cwd":
            return keyword.value
    return None


def _targets_the_repository_root(node: ast.Call, elements: list[ast.expr]) -> bool:
    """Whether this git call runs against the repository under test.

    Three cases, and the third is why this is not simply "does it say
    REPO_ROOT". A call that states no target inherits the parent process's
    working directory — that is what `subprocess` does, not a guess about
    what the author meant — and pytest runs this suite from the repository
    root. So saying nothing is not neutral: it names this repository by
    default, and the check must read it that way or the dishonest baseline
    the whole module exists to catch simply moves one keyword away.

    The scan never evaluates an expression or reasons about what a variable
    holds. It asks only whether a target was stated, and if so whether it is
    written as one of the two names that stand for this repository. A stated
    target that is anything else is somebody's throwaway repository and is
    not this check's business.
    """
    target = _declared_target(node, elements)
    if target is None:
        return True
    return _names_the_repository_root(target)


def _head_derived(text: str) -> bool:
    return text == "HEAD" or text.startswith(("HEAD:", "HEAD~", "HEAD^"))


def _dishonest_baseline(elements: list[ast.expr]) -> str | None:
    """Why this git invocation resolves a baseline that cannot fail."""
    literals = [_literal_text(element) for element in elements]
    for text in literals:
        if text is not None and _head_derived(text):
            return (f"resolves a baseline as {text!r} against the repository "
                    f"root; the story's own commit becomes HEAD when the "
                    f"coordinator commits the working tree")
    if "status" in literals and "--porcelain" in literals:
        return ("queries the working tree with `status --porcelain` against "
                "the repository root; the answer is empty once the "
                "coordinator commits")
    return None


def flagged_calls(source: str, module: str) -> list[Flag]:
    """Every dishonest git baseline in one module's source.

    Exemptions are not applied here: this is the scan, and a caller that
    means to exempt a module does not scan it. That keeps the exemption a
    stated policy at one call site rather than a condition buried in the
    detector, and it is what lets the regression set below be fed to the
    same function the live suite is held to.
    """
    flags = []
    tree = ast.parse(source)
    imported = _imported_spawners(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_subprocess_call(node, imported):
            continue
        elements = _git_argument_list(node)
        if elements is None or not _targets_the_repository_root(node, elements):
            continue
        reason = _dishonest_baseline(elements)
        if reason is not None:
            flags.append(Flag(module=module, line=node.lineno, reason=reason))
    return flags


def undeclared_targets(source: str, module: str) -> list[Flag]:
    """Every git invocation in one module that does not say where it runs.

    A second, independent rule, and a stricter one: it does not care what the
    call asks for. An implicit target is the ambiguity that let the baseline
    check above be evaded by deleting a keyword, and the same ambiguity would
    return through any other subcommand. Requiring the target to be stated
    removes the question rather than answering it each time.

    No module is exempt. The baseline exemption exists because comparing the
    working tree against HEAD is *correct* in exactly one place; there is
    nowhere that leaving the target unsaid is correct.
    """
    flags = []
    tree = ast.parse(source)
    imported = _imported_spawners(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_subprocess_call(node, imported):
            continue
        elements = _git_argument_list(node)
        if elements is None or _declared_target(node, elements) is not None:
            continue
        flags.append(Flag(
            module=module, line=node.lineno,
            reason=("runs git without saying where: no `-C` and no `cwd=`, so "
                    "it inherits the process working directory, which is this "
                    "repository"),
        ))
    return flags


def scanned_modules() -> list[Path]:
    """Discovered by globbing, never by naming, so a new module is covered
    the moment it lands. A glob that found nothing would leave the scan
    nothing to report, so an empty answer is refused here."""
    modules = [path for path in sorted(TESTS_DIR.glob("*.py"))
               if path.name not in EXEMPT_MODULES]
    assert modules, f"no module under {TESTS_DIR} is left to scan"
    return modules


def all_modules() -> list[Path]:
    """Every module, including the one the baseline check exempts. An empty
    glob would let every scan over it pass on nothing, so it is refused."""
    modules = sorted(TESTS_DIR.glob("*.py"))
    assert modules, f"no module found under {TESTS_DIR}"
    return modules


# --------------------------------------------------------------------------
# The live suite
# --------------------------------------------------------------------------


def test_no_module_in_the_suite_resolves_a_dishonest_baseline():
    flags = [
        flag
        for path in scanned_modules()
        for flag in flagged_calls(path.read_text(encoding="utf-8"), path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


def test_no_module_runs_git_without_saying_where():
    """The stricter companion rule, over every module including the exempt one.

    This is what closes the evasion the baseline check had: a call stating no
    target inherits the process working directory, so `git diff HEAD` without
    a `cwd=` asked about this repository while reading as though it asked
    about nothing.
    """
    flags = [
        flag
        for path in all_modules()
        for flag in undeclared_targets(path.read_text(encoding="utf-8"), path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


def test_an_undeclared_target_is_flagged_whatever_the_call_asks_for():
    """The rule is about the missing target, not about the subcommand.

    Both sources below are dishonest in the same way and neither names a
    revision, so the baseline check has nothing to say about them; this one
    does.
    """
    benign = "import subprocess\nsubprocess.run(['git', 'status'])\n"
    assert len(undeclared_targets(benign, "probe.py")) == 1
    assert flagged_calls(benign, "probe.py") == []

    declared = "import subprocess\nsubprocess.run(['git', 'status'], cwd=tmp)\n"
    assert undeclared_targets(declared, "probe.py") == []


@pytest.mark.parametrize("source", [
    pytest.param("import subprocess\nsubprocess.run(['git', 'diff', 'HEAD'])\n",
                 id="plain-import"),
    pytest.param("import subprocess as sp\nsp.run(['git', 'diff', 'HEAD'])\n",
                 id="aliased-module"),
    pytest.param("from subprocess import run\nrun(['git', 'diff', 'HEAD'])\n",
                 id="imported-name"),
    pytest.param("from subprocess import run as sh\nsh(['git', 'diff', 'HEAD'])\n",
                 id="imported-name-aliased"),
    pytest.param("import subprocess\nsubprocess.check_output(['git', 'diff', 'HEAD'])\n",
                 id="check_output"),
    pytest.param("import subprocess\nsubprocess.Popen(['git', 'diff', 'HEAD'])\n",
                 id="popen"),
])
def test_the_spawn_is_recognized_however_subprocess_was_imported(source):
    """An import statement must not be able to hide a call from the check.

    Matching only `subprocess.run` meant renaming the import was enough to
    disappear; every form below spawns the same process.
    """
    assert len(flagged_calls(source, "probe.py")) == 1
    assert len(undeclared_targets(source, "probe.py")) == 1


def test_a_partial_bound_runner_is_not_flagged():
    """The target is declared on the partial, one line above the call.

    Reading it would mean following an assignment, and this check does not
    track values. `tests/test_story_016_validation.py` uses this idiom, so the
    case is real rather than hypothetical — and treating a bare `run(...)` as
    a spawn regardless of imports would flag it wrongly.
    """
    source = ("import functools, subprocess\n"
              "run = functools.partial(subprocess.run, cwd=root)\n"
              "run(['git', 'diff', 'HEAD'])\n")
    assert undeclared_targets(source, "probe.py") == []
    assert flagged_calls(source, "probe.py") == []

    # The same module *also* importing run from subprocess binds the name, and
    # then the call is a spawn by the module's own declaration.
    declared = ("from subprocess import run\n"
                "run(['git', 'diff', 'HEAD'])\n")
    assert len(undeclared_targets(declared, "probe.py")) == 1


def test_an_undeclared_target_carrying_head_is_caught_by_both_rules():
    """The hole this closes, stated as a test.

    Before the target became three-valued, dropping `cwd=REPO_ROOT` from a
    `git diff HEAD` call made it invisible to the baseline check while
    changing nothing about what it did.
    """
    evasion = "import subprocess\nsubprocess.run(['git', 'diff', 'HEAD'])\n"
    assert len(flagged_calls(evasion, "probe.py")) == 1
    assert len(undeclared_targets(evasion, "probe.py")) == 1

    elsewhere = ("import subprocess\n"
                 "subprocess.run(['git', 'diff', 'HEAD'], cwd=tmp_path)\n")
    assert flagged_calls(elsewhere, "probe.py") == []


def test_a_throwaway_repository_call_is_unflagged_even_written_with_head():
    """The distinction stated as a control rather than as an absence: the
    same command is flagged against the repository root and ignored against
    a repository the test built."""
    against_a_temp_repo = (
        "import subprocess\n"
        "def probe(root):\n"
        "    subprocess.run(['git', '-C', str(root), 'diff', 'HEAD'])\n"
        "    subprocess.run(['git', 'status', '--porcelain'], cwd=root)\n"
    )
    assert flagged_calls(against_a_temp_repo, "probe.py") == []

    against_this_repo = against_a_temp_repo.replace("root)", "REPO_ROOT)")
    assert len(flagged_calls(against_this_repo, "probe.py")) == 2


def test_the_exemption_is_by_name_and_covers_nothing_else():
    """The exempt module is excluded from the scan; an identical call in any
    other module is not."""
    source = (
        "import subprocess\n"
        "subprocess.run(['git', '-C', str(REPO_ROOT), 'diff', 'HEAD'])\n"
    )
    assert len(flagged_calls(source, "conftest.py")) == 1  # the scan itself is blind
    scanned = {path.name for path in scanned_modules()}
    assert scanned.isdisjoint(EXEMPT_MODULES)
    assert len(scanned) + len(EXEMPT_MODULES) == len(list(TESTS_DIR.glob("*.py")))


# --------------------------------------------------------------------------
# A second rule: no module under tests/ builds a module at runtime
#
# Its own rule, with its own purpose, and it draws nothing from the baseline
# rule above. That one is about a *comparison that cannot fail*. This one is
# about an *instrument with a shelf life*: a module built at runtime out of
# source recovered from git history runs against today's workflow, schemas and
# config, so a legitimate change to any of those breaks it for reasons
# unrelated to what it tested. story-028 reshaped two workflow keys and ten
# tests went red, every one of them decay.
#
# It matches on **language constructs**, never on helper names. The scan it
# replaced (`tests/test_story_016_validation.py`, deleted by story-029) named
# two history readers and five loaders; four modules written after it defined
# their own helpers under different names and went unreported for three
# stories. A rule that names no helper cannot be evaded by renaming one.
#
# What it does not cover, stated here because this is where a reader meets it:
#
#   * **source run in a subprocess rather than in-process.** A module that
#     writes recovered source to a file and runs `sys.executable` over it is
#     not building a module in this process and is not seen. This is a real
#     idiom in the suite — `tests/test_story_016_validation.py` copies
#     `orchestration/` into a throwaway repository and runs pytest there — and
#     it must stay unflagged, so the boundary is drawn at this process.
#   * **historical text written to a file and passed in as a path.** The
#     shared loader takes a path, and the scan does not evaluate expressions or
#     track values, so it cannot tell a working-tree path from a path a caller
#     wrote recovered text into. That is why the shared mutation-loader takes a
#     working-tree path and its replacements rather than arbitrary source text:
#     the shape of the helper is what makes recovered source an unnatural
#     argument, and the scan is not what stops it.
#   * **deliberate obfuscation of a banned construct.** `getattr(builtins,
#     "ex" + "ec")`, an alias assigned at runtime, or a construct reached
#     through a local rebinding is not seen. The scan reads what the source
#     states; it does not evaluate it.
#
# And the limit it shares with everything mechanical in this repository: it is
# not tamper-proof. An edit that deletes a check alongside a genuinely forced
# repair is not caught, at any granularity, because deleting the check that
# fails you satisfies the revert rule's own definition of a forced edit.
# --------------------------------------------------------------------------


#: Constructs that build or execute a module, reached through a module or
#: bound directly. Matched on the name alone, whatever qualifies it — the same
#: reasoning `_is_subprocess_call` uses for a spawn: requiring `importlib.util`
#: to be spelled a particular way would make the check evadable by an import
#: statement.
MODULE_CONSTRUCTORS = (
    "spec_from_file_location", "spec_from_loader", "module_from_spec",
    "exec_module", "SourceFileLoader", "SourcelessFileLoader",
    "ExtensionFileLoader", "ModuleType", "import_module",
    "run_path", "run_module",
)

#: Builtins that run source in this process. Matched **only** as bare calls,
#: because a builtin is never qualified: `re.compile` compiles a regular
#: expression and `ast.literal_eval` evaluates a literal, and neither runs
#: source. Reaching a builtin through an attribute is the obfuscation case the
#: docstring above puts outside this scan.
SOURCE_EXECUTORS = ("exec", "eval", "compile", "__import__")

#: The one module allowed to do it, stated here rather than inferred. It holds
#: the shared loaders — the mutation-loader every non-vacuity check goes
#: through, and the loader for the extensionless entry points under
#: `scripts/`, which have no suffix and so cannot be imported.
CONSTRUCTION_EXEMPT_MODULES = ("conftest.py",)


def _construction_reason(name: str) -> str:
    return (f"builds or runs a module at runtime with `{name}`; the shared "
            f"loaders in tests/conftest.py are the one place under tests/ "
            f"that may")


def module_construction(source: str, module: str) -> list[Flag]:
    """Every construct in one module's source that builds or runs a module.

    Exemptions are not applied here, exactly as `flagged_calls` does not apply
    its own: this is the scan, and a caller that means to exempt a module does
    not scan it. That is what lets the regression set below be fed to the same
    function the live suite is held to.
    """
    flags = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in MODULE_CONSTRUCTORS:
            flags.append(Flag(module=module, line=node.lineno,
                              reason=_construction_reason(func.attr)))
        elif isinstance(func, ast.Name) and func.id in (
                MODULE_CONSTRUCTORS + SOURCE_EXECUTORS):
            flags.append(Flag(module=module, line=node.lineno,
                              reason=_construction_reason(func.id)))
    return flags


def constructing_modules() -> list[Path]:
    """Every module this rule covers. Discovered by globbing, never by naming,
    and never empty: a glob finding nothing would leave the rule nothing to
    report."""
    modules = [path for path in sorted(TESTS_DIR.glob("*.py"))
               if path.name not in CONSTRUCTION_EXEMPT_MODULES]
    assert modules, f"no module under {TESTS_DIR} is left to scan"
    return modules


def test_no_module_under_tests_builds_a_module_at_runtime():
    """The rule, run rather than inspected."""
    flags = [
        flag
        for path in constructing_modules()
        for flag in module_construction(path.read_text(encoding="utf-8"), path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


@pytest.mark.parametrize("planted,expected", [
    pytest.param(
        "import importlib.util\n"
        "def probe(path):\n"
        "    spec = importlib.util.spec_from_file_location('x', path)\n"
        "    module = importlib.util.module_from_spec(spec)\n"
        "    spec.loader.exec_module(module)\n",
        3, id="spec-from-file-location"),
    pytest.param(
        "import importlib.machinery\n"
        "def probe(path):\n"
        "    loader = importlib.machinery.SourceFileLoader('x', path)\n"
        "    loader.exec_module(object())\n",
        2, id="source-file-loader"),
    pytest.param(
        "def probe(source):\n"
        "    namespace = {}\n"
        "    exec(source, namespace)\n"
        "    return namespace\n",
        1, id="exec-into-a-namespace"),
    pytest.param(
        "import types\n"
        "def probe(source):\n"
        "    module = types.ModuleType('x')\n"
        "    exec(compile(source, 'x', 'exec'), module.__dict__)\n",
        3, id="module-type-and-compile"),
])
def test_the_construction_scan_reports_a_planted_violation(planted, expected):
    """Its reach demonstrated rather than asserted. A scan with no planted
    violation is indistinguishable from one that has stopped looking, which
    is the failure mode this whole module exists about."""
    flags = module_construction(planted, "probe.py")
    assert len(flags) == expected, flags


def test_the_construction_scan_reports_a_module_that_renamed_its_helpers():
    """Renaming is exactly how the scan this replaces was evaded, so it is the
    case that must be shown rather than argued.

    Two sources, identical in what they do and sharing not one helper name.
    Both are reported, because the rule names constructs and no helper.
    """
    one = ("import importlib.machinery, importlib.util\n"
           "def load_variant(name, path):\n"
           "    loader = importlib.machinery.SourceFileLoader(name, str(path))\n"
           "    spec = importlib.util.spec_from_loader(loader.name, loader)\n"
           "    module = importlib.util.module_from_spec(spec)\n"
           "    loader.exec_module(module)\n"
           "    return module\n")
    renamed = (one.replace("load_variant", "_summon_the_old_one")
               .replace("(name, path)", "(label, where)")
               .replace("name, str(path)", "label, str(where)"))

    assert "load_variant" not in renamed
    assert "_summon_the_old_one" in renamed
    assert len(module_construction(one, "one.py")) == 4
    assert len(module_construction(renamed, "renamed.py")) == 4


# --------------------------------------------------------------------------
# A third rule: only the shared reader asks git for a repository file's text
#
# Its own rule again, and it is not the construction rule's enforcement. That
# one says a module may not be built here; this one says a file's historical
# text is read in one place. Either could hold without the other: a module
# could be built from text read some other way, and text can be read for a
# hundred honest reasons that never build anything.
#
# The purpose is the one `story_commit_range` was written for and that six
# repairs have re-derived: a per-story assertion has to be bounded at *both*
# ends of its own story's commit range, and every private copy of the reader
# was a place that bounding could be got wrong again. Eleven copies existed
# when story-029 folded them.
#
# What it does not cover, stated here rather than implied:
#
#   * **git run in a subprocess this scan cannot attribute** — a call assembled
#     through `functools.partial` or a local helper is not seen, for the same
#     reason `_is_subprocess_call` does not see it: this check reads what the
#     source states and does not track values. The throwaway-repository tests
#     are written that way and must stay unflagged.
#   * **a file's text obtained without asking git for it** — reading a path a
#     caller has already written historical text into, or a `git worktree` or
#     clone built elsewhere and read with `read_text`, is outside this rule.
#   * **deliberate obfuscation** — a subcommand assembled from pieces, or a
#     revision spec built by concatenation at runtime, is not seen.
#
# And the same tamper limit: an edit that deletes this check alongside a
# genuinely forced repair is not caught, and no granularity closes that.
# --------------------------------------------------------------------------


#: The subcommands that hand back a file's *content*. `git show <rev>` and
#: `git show --name-only` name commits and paths, which is a different
#: question and not this rule's business.
CONTENT_SUBCOMMANDS = ("show", "cat-file")

#: The module holding the shared reader, stated by name. The same file the
#: other two rules exempt, and for a third reason: it is where reading a
#: repository file's text at a bound is the *correct* thing to do.
READER_EXEMPT_MODULES = ("conftest.py",)


def _joined_literal(node: ast.AST) -> str:
    """Every literal fragment of an argument, joined.

    An f-string's computed fields contribute nothing, so `f"{revision}:{path}"`
    reads as `":"` — which is the revision-and-path shape this looks for, and
    is what a computed revision cannot hide.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(value.value for value in node.values
                       if isinstance(value, ast.Constant)
                       and isinstance(value.value, str))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _joined_literal(node.left) + _joined_literal(node.right)
    return ""


def _asks_for_a_files_text(elements: list[ast.expr]) -> bool:
    """Whether these arguments ask git to hand back a file's content.

    A content subcommand, plus either a `<revision>:<path>` argument — read
    through its literal fragments, so a computed revision cannot hide the
    shape — or the object type `cat-file` prints.
    """
    literals = [_literal_text(element) for element in elements]
    if not any(text in CONTENT_SUBCOMMANDS for text in literals if text):
        return False
    for element in elements:
        joined = _joined_literal(element)
        if ":" in joined and not joined.startswith("--"):
            return True
    return any(text in ("blob", "-p") for text in literals if text)


def _git_words(node: ast.Call) -> list[ast.expr] | None:
    """The arguments of a git invocation, in either of the two forms.

    The spawned form, `subprocess.run(["git", ...])`, is the one the baseline
    rule above reads. The *wrapped* form, `git(REPO_ROOT, "show", ...)`, is
    the one every per-story module actually writes: a one-line local helper
    around `subprocess.run`, which the baseline rule deliberately does not
    chase because it does not track values.

    This rule cannot afford to skip it — all four modules that carried the
    retired practice wrote it that way — so it reads the wrapped form by its
    *shape* rather than by the helper's name: a call naming one of the
    repository-root names among its arguments, with a content subcommand and
    a revision-and-path argument beside it. No helper name appears here, so
    renaming one changes nothing.
    """
    if node.args:
        first = node.args[0]
        if isinstance(first, ast.List) and first.elts \
                and _literal_text(first.elts[0]) == "git":
            return list(first.elts)
    if any(_names_the_repository_root(argument) for argument in node.args):
        return list(node.args)
    return None


def git_text_reads(source: str, module: str) -> list[Flag]:
    """Every git invocation in one module that asks this repository for a
    file's text.

    Which repository is read the way the baseline rule above reads it — a
    `-C` or `cwd=` naming one of the names that stand for this repository, or
    no stated target at all — with the wrapped form recognized by a
    repository-root name among its arguments. A throwaway repository a test
    built for itself is somebody else's history and is not this rule's
    business.
    """
    flags = []
    tree = ast.parse(source)
    imported = _imported_spawners(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        elements = _git_words(node)
        if elements is None:
            continue
        spawned = bool(node.args) and isinstance(node.args[0], ast.List)
        if spawned:
            if not _is_subprocess_call(node, imported):
                continue
            if not _targets_the_repository_root(node, elements):
                continue
        if _asks_for_a_files_text(elements):
            flags.append(Flag(
                module=module, line=node.lineno,
                reason=("asks git for a repository file's text; "
                        "tests/conftest.py holds the one reader, which bounds "
                        "it at a story's own commit range"),
            ))
    return flags


def reading_modules() -> list[Path]:
    """Every module this rule covers, never empty: a glob finding nothing
    would leave the rule nothing to report."""
    modules = [path for path in sorted(TESTS_DIR.glob("*.py"))
               if path.name not in READER_EXEMPT_MODULES]
    assert modules, f"no module under {TESTS_DIR} is left to scan"
    return modules


def test_no_module_under_tests_reads_a_repository_file_out_of_git():
    """The rule, run rather than inspected."""
    flags = [
        flag
        for path in reading_modules()
        for flag in git_text_reads(path.read_text(encoding="utf-8"), path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


@pytest.mark.parametrize("planted,expected", [
    pytest.param(
        "import subprocess\n"
        "def probe(revision, path):\n"
        "    return subprocess.run(\n"
        "        ['git', '-C', str(REPO_ROOT), 'show', f'{revision}:{path}'],\n"
        "        capture_output=True, text=True).stdout\n",
        1, id="show-a-blob"),
    pytest.param(
        "import subprocess\n"
        "def probe(path):\n"
        "    subprocess.check_output(\n"
        "        ['git', '-C', str(HARNESS_ROOT), 'show', 'HEAD~3:' + path])\n",
        1, id="show-a-blob-at-a-fixed-revision"),
    pytest.param(
        "import subprocess\n"
        "def probe(sha):\n"
        "    subprocess.run(['git', 'cat-file', 'blob', sha], cwd=REPO_ROOT)\n",
        1, id="cat-file-blob"),
    pytest.param(
        "import subprocess\n"
        "def probe(revision, path):\n"
        "    subprocess.run(['git', 'show', f'{revision}:{path}'])\n",
        1, id="no-stated-target-inherits-this-repository"),
])
def test_the_reader_scan_reports_a_planted_violation(planted, expected):
    """Its reach demonstrated rather than asserted, on the same terms as the
    construction scan's planted violations."""
    flags = git_text_reads(planted, "probe.py")
    assert len(flags) == expected, flags


def test_the_reader_scan_reports_a_module_that_renamed_its_helpers():
    """Renaming is how the superseded scan was evaded, so this rule is shown
    against it too: two readers with no name in common, both reported."""
    one = ("import subprocess\n"
           "def pre_story(path):\n"
           "    revision = baseline()\n"
           "    return subprocess.run(\n"
           "        ['git', '-C', str(REPO_ROOT), 'show', f'{revision}:{path}'],\n"
           "        capture_output=True, text=True).stdout\n")
    renamed = (one.replace("pre_story", "recover_the_old_text")
               .replace("revision", "moment").replace("baseline", "way_back"))

    assert "pre_story" not in renamed
    assert len(git_text_reads(one, "one.py")) == 1
    assert len(git_text_reads(renamed, "renamed.py")) == 1


# --------------------------------------------------------------------------
# A fourth rule: a mutation control mutates the working tree, never a pinned
# revision
#
# Its own rule, a fourth time, and it draws nothing from the three above. The
# first is about a *comparison that cannot fail*. The second is about an
# instrument built out of history. The third is about where a file's historical
# text is read. This one is about what a control is allowed to *mutate*.
#
# A control that mutates code to demonstrate an assertion can fail must mutate
# the code as it stands. The property being demonstrated — this assertion goes
# red when what it names is violated — is a property of the assertion and of the
# code it is about, and both are present in the working tree. Pinning the
# subject at a revision adds a second variable, and that variable can only ever
# make the control fail for reasons unrelated to what it shows.
#
# Observed, not predicted. story-029's own validation file pinned the
# coordinator at that story's endpoint, wrote it into a copy of the repository
# and ran a test against it under pytest. One story later two workflow keys were
# reshaped, the pinned coordinator could no longer run against the workflow
# definition it was paired with, and every case failed its control rather than
# its subject. It survived both of story-029's scans legitimately: it writes a
# file into a copy and shells out, which is a shape neither of them recognises.
#
# It is narrower than "never pin a revision", and it says so. Reading a pinned
# revision to establish what a story changed is correct, and is what
# `story_diff`, `repository_file_at` and `function_source_at` exist for. This
# rule is about mutation controls, which is why the pairing rather than either
# half is what it reports.
#
# **This rule names no exempt module, and the absence is deliberate.** The two
# rules above exempt `tests/conftest.py` because it is the one place the thing
# they forbid is the correct answer — the shared baseline resolution has to
# compare against HEAD, and the shared reader has to ask git for a file's text.
# A mutation of pinned source has no such place. The shared mutation loader
# takes a working-tree path and the substitutions to make in it, precisely so
# that pinned text is not a value it accepts, so there is nowhere under tests/
# where this rule would be wrong.
#
# It borrows rule two's construct list for what counts as *running* source
# rather than writing a second copy of it, which would be one fact in two
# places. Borrowing a word list is not drawing enforcement from another rule:
# neither scan calls the other, each reports its own subject, and each states
# its own limits.
#
# What it does not cover, stated here because this is where a reader meets it:
#
#   * **a read and an execution split across functions.** The pairing is
#     followed inside one function. A pinned read in one function whose value is
#     written or run in another — passed through a fixture, stashed on a class,
#     or laundered through a helper that returns it — is not seen. The execution
#     half alone is followed one step into a helper defined at this module's top
#     level, because that is stated in the source; nothing else is chased.
#   * **source text obtained without asking git for it.** A caller that reads a
#     path historical text was already written into, or a worktree or clone
#     built elsewhere and read with `read_text`, is pinning by a route this scan
#     cannot see: it reads what the source states and does not evaluate it or
#     track values.
#   * **deliberate obfuscation.** A revision spec assembled at runtime, a read
#     reached through a rebound local name, or a write performed by a subprocess
#     rather than in this process, is not seen.
#
# And the same standing limit as everything mechanical here: it is not
# tamper-proof. An edit deleting this check alongside a genuinely forced repair
# is not caught, at any granularity, because deleting the check that fails you
# satisfies the revert rule's own definition of a forced edit.
# --------------------------------------------------------------------------


#: Keyword arguments that bound a read at a revision. `revision=` names one
#: directly; `bound=` names one end of a story's own commit range. Both are
#: stated in the call, which is what this scan reads. A `revision=None` bounds
#: nothing and is not one — the shared reader takes it as "I named a bound
#: instead".
REVISION_KEYWORDS = ("revision", "bound")

#: Writing text to a path. Matched on the method alone, whatever the path
#: expression is, for the same reason `_is_subprocess_call` matches a spawn on
#: its attribute: how the path was spelled is not what the rule is about.
PATH_WRITES = ("write_text", "write_bytes")

#: The shared mutation loader's *interface*, not its name. It takes the
#: substitutions to make in a working-tree path and is called with both of
#: these keywords; matching the interface rather than the name is what keeps a
#: rename from changing anything, which is the property the superseded
#: name-matching scan lacked.
LOADER_INTERFACE = ("name", "tmp_path")


def _executes_source(node: ast.Call, imported: frozenset[str]) -> bool:
    """Whether one call runs source in this process or in another.

    Three shapes, and they are the three a mutation control has available: a
    process spawn, a call carrying the shared mutation loader's interface, and
    a construct that builds or runs a module — the last read off rule two's
    vocabulary rather than a second copy of it.
    """
    if _is_subprocess_call(node, imported):
        return True
    if set(LOADER_INTERFACE) <= {keyword.arg for keyword in node.keywords}:
        return True
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr in MODULE_CONSTRUCTORS
    return isinstance(func, ast.Name) and func.id in (
        MODULE_CONSTRUCTORS + SOURCE_EXECUTORS)


def _executing_functions(tree: ast.Module,
                         imported: frozenset[str]) -> frozenset[str]:
    """The top-level functions that execute source, directly or one step on.

    A control almost never spawns inline: story-029's wrote a one-line
    `run_one_test` helper beside itself. Following a call to a function defined
    at this module's top level is reading what the source states, the same
    thing `_imported_spawners` does with an import; nothing beyond this module
    is chased, and the limit is stated above.

    A revision-bounded read is never itself the execution, and excluding it is
    what keeps the pairing a pairing. The git form of such a read *is* a
    process spawn, so counting it would make every bounded read its own second
    half: a `git show` written to a path and never run would be reported, and
    the same control written through the shared reader would not. Some call
    other than the read has to run the text.
    """
    defined = {node.name: node for node in tree.body
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    direct, calls = set(), {}
    for name, node in defined.items():
        inner_calls = [inner for inner in ast.walk(node)
                       if isinstance(inner, ast.Call)]
        if any(_executes_source(inner, imported) for inner in inner_calls
               if not _is_revision_bounded_read(inner, imported)):
            direct.add(name)
        calls[name] = {inner.func.id for inner in inner_calls
                       if isinstance(inner.func, ast.Name)} & set(defined)
    executing = set(direct)
    growing = True
    while growing:
        growing = False
        for name in defined:
            if name not in executing and calls[name] & executing:
                executing.add(name)
                growing = True
    return frozenset(executing)


def _is_revision_bounded_read(node: ast.AST, imported: frozenset[str]) -> bool:
    """Whether one call resolves something at a revision.

    Two forms, so that reaching the history without the shared reader is still
    seen: a call stating a revision or a story bound in a keyword, and a git
    invocation asking for a file's text at a revision — the second read by the
    same shape the reader rule above reads, rather than by a second copy of it.
    """
    if not isinstance(node, ast.Call):
        return False
    for keyword in node.keywords:
        if keyword.arg not in REVISION_KEYWORDS:
            continue
        if isinstance(keyword.value, ast.Constant) and keyword.value.value is None:
            continue
        return True
    elements = _git_words(node)
    if elements is None:
        return False
    if bool(node.args) and isinstance(node.args[0], ast.List) \
            and not _is_subprocess_call(node, imported):
        return False
    return _asks_for_a_files_text(elements)


def _carries_a_revision_bounded_read(value: ast.AST,
                                     imported: frozenset[str]) -> bool:
    """Whether an expression has such a read anywhere inside it.

    The read is rarely the whole expression: a spawned `git show` is written
    `subprocess.run(...).stdout`, and a shared-reader call is as often
    `...strip()` as bare. Reading the expression whole is what keeps the shape
    from turning on a trailing attribute.
    """
    return any(_is_revision_bounded_read(inner, imported)
               for inner in ast.walk(value))


def _pinned_names(function: ast.AST, imported: frozenset[str]) -> set[str]:
    """The local names this function binds to a revision-bounded read."""
    names = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and _carries_a_revision_bounded_read(
                node.value, imported):
            names.update(target.id for target in node.targets
                         if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and node.value is not None \
                and isinstance(node.target, ast.Name) \
                and _carries_a_revision_bounded_read(node.value, imported):
            names.add(node.target.id)
    return names


def _flows_from_a_pinned_read(value: ast.AST, pinned: set[str],
                              imported: frozenset[str]) -> bool:
    """Whether a written value came from a revision-bounded read.

    Directly, as the read itself or as a name bound to one, and through a
    `.replace(...)` of such a value — which is how a control makes the one
    change it means to demonstrate, and is therefore the one transformation
    worth following.
    """
    if isinstance(value, ast.Name):
        return value.id in pinned
    if _carries_a_revision_bounded_read(value, imported):
        return True
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) \
            and value.func.attr == "replace":
        return _flows_from_a_pinned_read(value.func.value, pinned, imported)
    return False


def mutation_controls(source: str, module: str) -> list[Flag]:
    """Every mutation control in one module that mutates a pinned revision.

    A per-function pairing: a value from a revision-bounded read that flows
    into a write to a path, inside a function that also executes source. All
    three are required, because the point is the pairing — a bounded read that
    is only compared is the correct way to establish what a story changed, and
    a mutation of working-tree source is the correct way to show an assertion
    can fail.

    No exemption is applied, here or by any caller: this rule names no exempt
    module, for the reason stated above.
    """
    flags = []
    tree = ast.parse(source)
    imported = _imported_spawners(tree)
    executing = _executing_functions(tree, imported)
    for function in tree.body:
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if function.name not in executing:
            continue
        pinned = _pinned_names(function, imported)
        for node in ast.walk(function):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            if not isinstance(node.func, ast.Attribute) \
                    or node.func.attr not in PATH_WRITES:
                continue
            if not _flows_from_a_pinned_read(node.args[0], pinned, imported):
                continue
            flags.append(Flag(
                module=module, line=node.lineno,
                reason=(f"{function.name} writes source resolved at a revision "
                        f"to a path and runs it; a mutation control mutates the "
                        f"working tree, never a pinned revision"),
            ))
    return flags


def test_no_module_under_tests_mutates_a_pinned_revision():
    """The rule, run rather than inspected, over every module including the one
    the other three exempt."""
    flags = [
        flag
        for path in all_modules()
        for flag in mutation_controls(path.read_text(encoding="utf-8"), path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


@pytest.mark.parametrize("planted", [
    pytest.param(
        "import subprocess, sys\n"
        "def probe(repo, tmp_path):\n"
        "    pristine = repository_file_at(REL, validation_file=THIS_FILE,\n"
        "                                  bound=ENDPOINT)\n"
        "    (repo / REL).write_text(pristine.replace(OLD, NEW, 1))\n"
        "    return subprocess.run([sys.executable, '-m', 'pytest'], cwd=repo)\n",
        id="pinned-read-run-under-pytest-in-a-subprocess"),
    pytest.param(
        "def probe(tmp_path):\n"
        "    text = repository_file_at(REL, revision=BASELINE_OF_A_STORY)\n"
        "    target = tmp_path / 'subject.py'\n"
        "    target.write_text(text)\n"
        "    return load_mutant(target, [(OLD, NEW)], name='subject',\n"
        "                       tmp_path=tmp_path)\n",
        id="pinned-read-loaded-through-the-shared-mutation-loader"),
    pytest.param(
        "import subprocess\n"
        "def probe(repo, revision, rel):\n"
        "    recovered = subprocess.run(\n"
        "        ['git', '-C', str(REPO_ROOT), 'show', f'{revision}:{rel}'],\n"
        "        capture_output=True, text=True).stdout\n"
        "    (repo / rel).write_text(recovered)\n"
        "    subprocess.run(['python', '-m', 'pytest'], cwd=repo)\n",
        id="pinned-git-show-written-and-executed"),
])
def test_the_mutation_scan_reports_a_planted_control(planted):
    """Its reach demonstrated rather than asserted, on the same terms as the
    two scans above: a scan with no planted violation is indistinguishable from
    one that has stopped looking."""
    flags = mutation_controls(planted, "probe.py")
    assert len(flags) == 1, flags


def test_the_mutation_scan_follows_the_execution_through_a_helper_beside_it():
    """The shape the one known instance actually wrote: the spawn is one line
    of a helper defined beside the control rather than inline in it."""
    planted = (
        "import subprocess, sys\n"
        "def run_one_test(repo, rel, test):\n"
        "    return subprocess.run([sys.executable, '-m', 'pytest', rel],\n"
        "                          cwd=repo, capture_output=True)\n"
        "def probe(repo):\n"
        "    pristine = repository_file_at(REL, validation_file=THIS_FILE,\n"
        "                                  bound=ENDPOINT)\n"
        "    (repo / REL).write_text(pristine)\n"
        "    return run_one_test(repo, REL, 'test_it')\n"
    )
    assert len(mutation_controls(planted, "probe.py")) == 1


# --------------------------------------------------------------------------
# The fourth rule's regression set: the one known true positive, recovered at
# the bound of the story that repaired it
# --------------------------------------------------------------------------


#: The file that carried the one known instance, and the validation file of the
#: story whose run commit repaired it. The pre-repair text is that story's
#: baseline — the parent of its run commit — resolved through the shared reader
#: rather than written here as a sha, so a rebase does not move it.
THE_REPAIRED_MUTATION_CONTROL = "tests/test_story_029_validation.py"
THE_STORY_THAT_REPAIRED_IT = "tests/test_retry_routing.py"


def before_the_repair() -> str:
    """The one known true positive, as it stood before it was repaired."""
    return repository_file_at(
        THE_REPAIRED_MUTATION_CONTROL,
        validation_file=REPO_ROOT / THE_STORY_THAT_REPAIRED_IT,
        bound=BASELINE, repo=REPO_ROOT)


def test_the_mutation_scan_reports_the_one_known_instance():
    """The only direct evidence this rule would have caught what it is for.

    Everything else a new scan can say about itself — planted controls, benign
    probes, a clean suite — is about its reach in the abstract.
    """
    flags = mutation_controls(before_the_repair(),
                              Path(THE_REPAIRED_MUTATION_CONTROL).name)
    assert flags, "the pre-repair mutation control was expected to be reported"


# --------------------------------------------------------------------------
# The regression set for the two new rules: the four modules that carried the
# practice, recovered at this story's own baseline
# --------------------------------------------------------------------------


#: This story's own validation file. It does not exist while the implementer
#: is running and is written by the tester, so the shared resolution reports
#: the story as in flight and the baseline as HEAD — which is this story's
#: baseline — and reports the run commit and its parent once the story
#: commits. Named rather than pinned, so a rebase does not move it.
THIS_STORYS_VALIDATION_FILE = "tests/test_git_history_loading_retired.py"

#: The four modules that carried the retired practice at this story's
#: baseline. Every one of them postdates the name-matching scan that was
#: supposed to prevent it, and every one of them evaded it by defining its own
#: helpers under different names. This is the only direct evidence the
#: replacement would have caught what it is for.
CARRIED_THE_PRACTICE = (
    "tests/test_story_020_validation.py",
    "tests/test_story_021_validation.py",
    "tests/test_story_024_validation.py",
    "tests/test_story_027_validation.py",
)


def at_this_storys_baseline(rel: str) -> str:
    """One file as it stood before this story touched it."""
    return repository_file_at(
        rel, validation_file=REPO_ROOT / THIS_STORYS_VALIDATION_FILE,
        bound=BASELINE, repo=REPO_ROOT)


@pytest.mark.parametrize("rel", CARRIED_THE_PRACTICE)
def test_the_construction_scan_reports_each_module_at_this_storys_baseline(rel):
    flags = module_construction(at_this_storys_baseline(rel), Path(rel).name)
    assert flags, rel


@pytest.mark.parametrize("rel", CARRIED_THE_PRACTICE)
def test_the_reader_scan_reports_each_module_at_this_storys_baseline(rel):
    flags = git_text_reads(at_this_storys_baseline(rel), Path(rel).name)
    assert flags, rel


def test_all_four_are_caught_by_both_rules_and_none_survives_in_the_suite():
    """The regression set stated as one assertion each way, so a rule that
    was quietly narrowed while its modules were repaired shows up here."""
    recovered = {rel: at_this_storys_baseline(rel) for rel in CARRIED_THE_PRACTICE}
    for scan in (module_construction, git_text_reads):
        caught = {rel for rel, source in recovered.items()
                  if scan(source, Path(rel).name)}
        assert caught == set(recovered), scan.__name__

    for rel in CARRIED_THE_PRACTICE:
        after = (REPO_ROOT / TODAY[rel]).read_text(encoding="utf-8")
        assert module_construction(after, Path(TODAY[rel]).name) == [], rel
        assert git_text_reads(after, Path(TODAY[rel]).name) == [], rel


# --------------------------------------------------------------------------
# The regression set: five instances, all committed evidence
# --------------------------------------------------------------------------


def pre_repair_source(rel: str) -> str:
    """One repaired file as it stood before this story touched it.

    Resolved through the same shared baseline the repairs use: the parent of
    the commit that added *this* module. While this story is in flight that
    is HEAD, and once it commits it is the revision before it — the pre-repair
    text either way, without a pinned SHA that a rebase would invalidate.

    Read through `conftest.repository_file_at` since story-029, which folded
    this module's own `git show` into the shared reader along with the ten
    others. This module states the rule that no module but that one may read
    a repository file's text out of git, so carrying a private copy of the
    call would have been the first thing the rule reports.
    """
    return repository_file_at(rel, validation_file=Path(__file__),
                              bound=BASELINE, repo=REPO_ROOT)


@pytest.mark.parametrize("rel", REPAIRED_FILES)
def test_the_check_flags_the_pre_repair_version_of_each_merged_instance(rel):
    flags = flagged_calls(pre_repair_source(rel), Path(rel).name)
    assert flags, f"{rel} was expected to carry the idiom before its repair"
    assert all("HEAD" in flag.reason for flag in flags), flags


def test_the_check_flags_story_013s_archived_instance():
    """Read from the archive, which is read-only evidence: story-013's run
    was reset and only its story artifact is on main, awaiting a re-run. Its
    instance is not repaired here — the check catches it when story-013 runs
    again."""
    path = REPO_ROOT / ARCHIVED_INSTANCE
    assert path.is_file()
    flags = flagged_calls(path.read_text(encoding="utf-8"), path.name)
    assert len(flags) >= 4
    reasons = " ".join(flag.reason for flag in flags)
    assert "HEAD" in reasons
    assert "status --porcelain" in reasons


def test_all_five_known_instances_are_caught():
    """The regression set stated as one assertion, so a repair that also
    quietly narrowed the check would show up here."""
    sources = {rel: pre_repair_source(rel) for rel in REPAIRED_FILES}
    sources[ARCHIVED_INSTANCE] = (
        REPO_ROOT / ARCHIVED_INSTANCE).read_text(encoding="utf-8")
    caught = {rel for rel, source in sources.items()
              if flagged_calls(source, Path(rel).name)}
    assert caught == set(sources)


# --------------------------------------------------------------------------
# A fifth rule: a module under tests/ is named for what it checks
#
# Its own rule again, and it shares nothing with the four above but the file it
# lives in. Those are about what an assertion may do; this one is about what a
# module may be called. It is here because this is where the standing rules
# over the suite live, and because the stage that owns validation is the stage
# that names validation modules.
#
# The defect it prevents is not a vacuous assertion but an unfindable one. A
# module named `test_story_017_validation.py` says that somebody once worked on
# a numbered thing. The number is meaningful while the story is in flight and
# meaningless the moment it merges, and a reader looking for the revert check
# can then find it only by grep. story-038 renamed thirty-four such modules;
# the convention that keeps them renamed is held by three mechanisms — a
# plan-time refusal in `orchestration/plan_validation.py`, this scan, and one
# sentence in `prompts/story-tester.md`. The prompt is the layer that failed at this
# twice before and is not the one relied on.
#
# It matches on the *digits*, which is the whole of what makes such a name a
# story number: `test_story_parser.py` and `test_story_coordinator.py` are
# named for their subjects — the story parser and the story coordinator — and
# a rule keyed on the `test_story_` prefix alone would report both.
#
# What it does not cover, stated because this is where a reader meets it:
#
#   * **any other uninformative name.** `test_misc.py`, `test_stuff.py` and
#     `test_the_thing.py` are as unfindable as a story number and are not
#     reported. This rule knows one pattern, which is the one a stage
#     mechanically produced thirty-four times; the general question of whether
#     a name describes its subject is not decidable by a regular expression and
#     is not claimed here.
#   * **a story number written anywhere but the module's own name.** A module
#     named for its behaviour whose tests, constants and prose are all keyed to
#     a story number is unreported, and legitimately so — a module states which
#     story it validates in `conftest.STORY_ORIGINS`, and the historical path
#     it declares there *is* a story-numbered name.
#   * **a directory.** The scan reads the modules directly under tests/, which
#     is where every module in this suite lives, and a subdirectory this suite
#     does not have is not searched.
#
# And the same standing limit as everything mechanical here: it is not
# tamper-proof. An edit deleting this check alongside a genuinely forced repair
# is not caught, at any granularity, because deleting the check that fails you
# satisfies the revert rule's own definition of a forced edit.
# --------------------------------------------------------------------------


#: A module named for the story number that produced it. Anchored at the start
#: and requiring at least one digit after the prefix: the digits are what make
#: the name a story number rather than a subject, and without them
#: `test_story_parser.py` and `test_story_coordinator.py` — named for the story
#: parser and the story coordinator, which are subjects — would be reported.
STORY_NUMBERED_MODULE = re.compile(r"^test_story_\d+")

def story_numbered_modules(directory: Path) -> list[str]:
    """Every module under `directory` named for a story number.

    A search over the directory rather than a comparison against a listing: a
    listing is a second copy of the answer, and it goes stale silently the
    moment a module lands that nobody remembered to add to it. The directory
    is a parameter so the same search the live suite is held to can be run
    over a directory with a violation planted in it.
    """
    return [path.name for path in sorted(Path(directory).glob("*.py"))
            if STORY_NUMBERED_MODULE.match(path.name)]


def test_no_module_under_tests_is_named_for_a_story_number():
    """The rule, run rather than inspected."""
    found = story_numbered_modules(TESTS_DIR)
    assert found == [], (
        "name a validation module for the behaviour it validates: "
        + ", ".join(found))
    # The companion assertion the search needs: a search over zero files
    # reports nothing for the wrong reason.
    assert len(all_modules()) >= 15


def test_the_naming_scan_reports_a_planted_violation(tmp_path):
    """Its reach demonstrated rather than asserted, on the same terms as the
    three scans above: a scan with no planted violation is indistinguishable
    from one that has stopped looking at the directory it was pointed at."""
    for name in ("test_revert_check.py", "test_story_017_validation.py",
                 "test_story_006_single_reader.py", "conftest.py"):
        (tmp_path / name).write_text("def test_it():\n    pass\n",
                                     encoding="utf-8")

    assert story_numbered_modules(tmp_path) == [
        "test_story_006_single_reader.py", "test_story_017_validation.py"]


# --------------------------------------------------------------------------
# A sixth rule: a test reads a live harness artifact only when that artifact is
# what it is about
#
# Its own rule again, and it shares nothing with the five above. Those are about
# a comparison that cannot fail, an instrument built out of history, where a
# file's historical text is read, what a control may mutate, and what a module
# may be called. This one is about where an assertion's *inputs* come from.
#
# The shipped workflow, `rules/execution-rules.json`, this repository's own
# `.harness/config.yaml`, the prompt templates and the schemas are live harness
# artifacts. They are legitimate *subjects*: an assertion about what this
# harness ships has to read what it ships. They are usually the wrong *input*.
# An assertion about how the coordinator routes needs *a* workflow, not the
# shipped one, and reading the live one there turns a deployment fact into
# something the suite enforces.
#
# Observed, not predicted. story-047 granted one stage a `max_self_routes`
# budget — a correct one-line change — and reddened four assertions in a module
# with nothing to say about whether that grant was right. Adding a stage or
# renaming an artifact does the same thing to a different set.
#
# **This rule reports rather than forbids, and the declared list is why.**
# The list records every module the scan reports, each with a stated reason
# saying why the shipped artifact is that module's *subject* rather than an
# input to it. It is asserted *equal* to what the scan reports, in both
# directions: a module that joins the set fails because it is not on the list,
# and a module converted off the set fails because the list still names it. A
# subset assertion either way would let one of those pass silently.
#
# It reads these routes to the same artifact.
#
# The first matches on the **shape of the path**, never on a helper name — the
# same reasoning the second and third rules use. A path built by joining onto
# one of the module-level names that stand for this repository, reaching one of
# the five artifact families. Both join idioms the suite writes are read, the
# `/` operator and `.joinpath(...)`, because story-004 forces the second one in
# places and covering only the first would leave an unreported route to the
# same read. Renaming the local that holds the result changes nothing.
#
# The second, added by story-048, matches the **workflow resolvers**:
# `conftest.shipped_workflow` and `harness_config.load_workflow`, handed one of
# those same repository-root names or handed nothing at all. Those two join the
# path *inside* the helper, in a module the path-shape route is not reading
# while it reads this one — so before the widening they were invisible, and the
# idiom the suite actually writes was the invisible one. Widening it added
# eleven modules to the report in a single commit.
#
# The third and the fourth, added by story-309, are about a *prompt*, and
# exist because what a stage is told came to be read through one shared reader:
# a sentence may be in a stage's template or in a shared text the template
# names, so a module asking what a stage is told no longer joins a path at all.
# The third matches the **readers of a prompt**, `conftest.prompt_as_given` and
# `context_assembler.load_template`, handed this repository's root, by name or
# through the shared `harness_root` fixture, or left to the first one's
# default, which is this repository. The fourth follows a name **from the
# module that borrows it to the test module that defines it**: a module taking
# from another test module a function, a fixture or a constant that hands on a
# shipped prompt reads that prompt as surely as the module it borrowed from.
#
# What it does not cover, stated here because this is where a reader meets it:
#
#   * **an equivalent read of some artifact other than a workflow or a prompt
#     reached through a helper in another module.**
#     `harness_config.load_rules(REPO_ROOT)` resolves a live artifact and is not
#     reported: the path is joined inside the helper, in a module this scan is
#     not looking at while it reads this one, and only the workflow resolvers
#     and the prompt readers are named above. Nor is a workflow, a schema or the
#     configuration that one test module borrows from another: the fourth route
#     follows a prompt alone.
#   * **a function that only writes a copy of a shipped prompt into a root it
#     builds.** It hands nobody the prompt. The module that builds such a root
#     is reported for the read it makes, and one that borrows the builder runs
#     against the root it was given.
#   * **the difference between a subject and an input.** This is the rule's
#     central limit and it is not a small one. The scan cannot tell an assertion
#     *about* the shipped workflow — which must read it — from an assertion that
#     merely needed *a* workflow and reached for the shipped one. Every report is
#     a place to ask the question, not a verdict that the read is wrong, and the
#     reason recorded beside each listed module is a human answer to it rather
#     than something the scan derived.
#   * **a read resolved against a name this scan does not recognise.** A path
#     built from a fixture parameter, an `os.environ` lookup, or a string
#     concatenation rather than a `/` join is not seen; nor is a resolver handed
#     a root it computed, such as `Path(module.__file__).parents[1]`. The one
#     parameter it does recognise, and for a prompt alone, is `harness_root`
#     where the module binds no such name itself, because that is the shared
#     fixture answering with this repository. The scan evaluates no expression,
#     and the only values it follows are the ones the fourth route has to: which
#     of a definition's own names hold what it read.
#
# And the same standing limit as everything mechanical here: it is not
# tamper-proof. An edit deleting this check alongside a genuinely forced repair
# is not caught, at any granularity, because deleting the check that fails you
# satisfies the revert rule's own definition of a forced edit.
# --------------------------------------------------------------------------


#: The five families of live harness artifact, as the path segment each is
#: reached through from the repository root. Naming them here is not the
#: hard-coding the rule warns about: this scan's *subject* is what this
#: repository ships, so the families are the thing being asserted rather than an
#: input smuggled into an assertion about something else.
LIVE_ARTIFACT_SEGMENTS = (
    "workflows",     # the shipped workflow definition
    "rules",         # rules/execution-rules.json
    "prompts",       # the prompt templates
    "schemas",       # the artifact schemas
    "config.yaml",   # this repository's own .harness/config.yaml
)


def _path_fragments(node: ast.AST) -> list[str]:
    """Every literal path segment inside an expression.

    Fragments are split on "/" so a segment written as part of a longer literal
    — `REPO_ROOT / ".harness/config.yaml"` — reads the same as one written on
    its own. A computed field of an f-string contributes nothing, which is what
    keeps a resolved name from being mistaken for a literal segment.
    """
    fragments: list[str] = []
    for inner in ast.walk(node):
        if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
            fragments.extend(inner.value.split("/"))
        elif isinstance(inner, ast.JoinedStr):
            for value in inner.values:
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    fragments.extend(value.value.split("/"))
    return fragments


def _is_path_join(node: ast.AST) -> bool:
    """Whether an expression joins segments onto a path.

    Both idioms the suite writes: the `/` operator, and `.joinpath(...)`, which
    story-004 forces in the places where a `/` join would name a path under
    this repository's own run directory. Covering only the operator would leave
    the second idiom an unreported route to the same read.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return True
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "joinpath")


#: The two helpers that resolve a workflow definition out of a harness root.
#: `conftest.shipped_workflow` wraps `harness_config.load_workflow`, and both
#: reach `workflows/<name>.json` under the root they are handed. The join
#: happens *inside* the helper, in a module the path-shape route above is not
#: reading while it reads this one, which is why that route reports neither.
#: story-048 widened the scan to them because they are the idiom the suite
#: actually writes: the path-shape route saw seven modules and the helper route
#: sees twenty more resolving the very same artifact.
WORKFLOW_RESOLVERS = ("shipped_workflow", "load_workflow")


def _callee_name(node: ast.Call) -> str | None:
    """The called name, however it is qualified.

    `conftest.shipped_workflow`, a bare `shipped_workflow` under a
    `from conftest import ...`, and `harness_config.load_workflow` are the same
    call. Matched on the name alone for the reason `_is_subprocess_call` gives:
    requiring the module to be spelled a particular way makes the check
    evadable by an import statement.
    """
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def _is_a_repository_root_name(node: ast.AST) -> bool:
    """Whether this argument *is* one of the names standing for this repository.

    Narrower than `_names_the_repository_root`, deliberately, and not a second
    copy of it: that one asks whether such a name occurs anywhere inside an
    expression, which is the right question for a path join and the wrong one
    for an argument — `Path(REPO_ROOT).parent / "elsewhere"` names the root and
    does not resolve to it. Here the argument must *be* the name, written bare
    or qualified by the module that holds it (`conftest.HARNESS_ROOT`).
    """
    if isinstance(node, ast.Name):
        return node.id in REPOSITORY_ROOT_NAMES
    return isinstance(node, ast.Attribute) and node.attr in REPOSITORY_ROOT_NAMES


def _resolves_a_workflow_through_a_helper(node: ast.AST) -> bool:
    """Whether this call loads a workflow out of *this* repository.

    Two forms, and both are the same read:

      * a root argument that is one of the module-level names standing for this
        repository — `shipped_workflow(REPO_ROOT, ...)`,
        `load_workflow(HARNESS_ROOT, name, config)`;
      * no root argument at all — `conftest.shipped_workflow()`, whose default
        root *is* this repository. A defaulted read reaches the same file as a
        spelled one, so leaving it out would have made the widening evadable by
        deleting an argument.

    A root the test built for itself — a `tmp_path` harness, a fixture
    parameter, a local — is not this rule's business, exactly as for the path
    shape above.
    """
    if not isinstance(node, ast.Call):
        return False
    if _callee_name(node) not in WORKFLOW_RESOLVERS:
        return False
    root = next((keyword.value for keyword in node.keywords
                 if keyword.arg == "root"), None)
    if root is None and node.args:
        root = node.args[0]
    if root is None:
        return True
    return _is_a_repository_root_name(root)


#: The family a prompt is reached through.
PROMPTS = "prompts"

#: The helpers that read a prompt out of a harness root, each with the
#: parameter it takes the root by and where that stands among its arguments.
#: `conftest.prompt_as_given` is the one the suite reads a stage's prompt
#: through, and its root defaults to this repository;
#: `context_assembler.load_template` is the one the harness renders with, and
#: has no default.
PROMPT_READERS = {"prompt_as_given": ("root", 1),
                  "load_template": ("harness_root", 0)}
READS_HERE_BY_DEFAULT = ("prompt_as_given",)

#: The shared fixture that answers with this repository's root, by the name a
#: test asks for it under.
SHARED_ROOT_FIXTURE = "harness_root"


def _binds_at_the_top(tree: ast.Module, name: str) -> bool:
    """Whether a module defines or imports `name` itself."""
    return any(
        (isinstance(node, ast.FunctionDef) and node.name == name)
        or (isinstance(node, (ast.ImportFrom, ast.Import))
            and any((alias.asname or alias.name) == name for alias in node.names))
        for node in tree.body)


def _is_the_shared_root(node: ast.AST, tree: ast.Module) -> bool:
    """Whether this name is the shared fixture's, which it is wherever the
    module has no fixture of its own by that name."""
    return (isinstance(node, ast.Name) and node.id == SHARED_ROOT_FIXTURE
            and not _binds_at_the_top(tree, SHARED_ROOT_FIXTURE))


def _reads_a_prompt_through_a_helper(node: ast.AST, tree: ast.Module) -> bool:
    """Whether this call reads a prompt out of *this* repository, on the terms
    `_resolves_a_workflow_through_a_helper` reads a workflow's: the root is a
    name standing for this repository, the shared fixture's among them, or is
    left to a default that is this repository."""
    if not isinstance(node, ast.Call) or _callee_name(node) not in PROMPT_READERS:
        return False
    parameter, place = PROMPT_READERS[_callee_name(node)]
    root = next((keyword.value for keyword in node.keywords
                 if keyword.arg == parameter), None)
    if root is None and len(node.args) > place:
        root = node.args[place]
    if root is None:
        return _callee_name(node) in READS_HERE_BY_DEFAULT
    return _is_a_repository_root_name(root) or _is_the_shared_root(root, tree)


def _joins_the_path_of_a_prompt(node: ast.AST, tree: ast.Module) -> bool:
    """Whether this expression joins a path to this repository's prompts."""
    return (_is_path_join(node) and PROMPTS in _path_fragments(node)
            and any(_is_a_repository_root_name(inner)
                    or _is_the_shared_root(inner, tree)
                    for inner in ast.walk(node)))


def live_artifact_reads(source: str, module: str) -> list[Flag]:
    """Every place one module's own source resolves a live harness artifact.

    A join rooted at one of the module-level names that stand for this
    repository — `_names_the_repository_root`, the same recognition the first
    and third rules use rather than a second copy of it — whose literal
    segments reach one of the five families, a workflow resolver or a prompt
    reader handed this repository, or a join to a prompt from the shared root
    fixture. A path a test built for itself, under `tmp_path` or a local it
    assembled, names none of those roots and is not this rule's business.

    Only the outermost join of a chain is reported, so
    `REPO_ROOT / "prompts" / "story-tester.md"` is one read rather than two.

    No exemption is applied, here or by any caller. The grandfathered list is
    not an exemption: it is asserted equal to what this returns, so it records
    the set rather than hiding it.
    """
    tree = ast.parse(source)
    nested = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) \
                and _is_path_join(node.left):
            nested.add(id(node.left))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "joinpath" and _is_path_join(node.func.value):
            nested.add(id(node.func.value))

    flags = []
    for node in ast.walk(tree):
        if _resolves_a_workflow_through_a_helper(node):
            flags.append(Flag(
                module=module, line=node.lineno,
                reason=(f"resolves the live harness artifact under "
                        f"{LIVE_ARTIFACT_SEGMENTS[0]!r} through "
                        f"{_callee_name(node)}; that is right when the shipped "
                        f"artifact is what the assertion is about, and wrong "
                        f"when the assertion merely needed one — build a "
                        f"fixture for the second case"),
            ))
            continue
        if _reads_a_prompt_through_a_helper(node, tree):
            flags.append(Flag(
                module=module, line=node.lineno,
                reason=(f"reads the live harness artifact under {PROMPTS!r} "
                        f"through {_callee_name(node)}; that is right when what "
                        f"a stage is told is what the assertion is about, and "
                        f"wrong when the assertion merely needed a prompt — "
                        f"build a fixture for the second case"),
            ))
            continue
        if not _is_path_join(node) or id(node) in nested:
            continue
        if not (_names_the_repository_root(node)
                or _joins_the_path_of_a_prompt(node, tree)):
            continue
        reached = [segment for segment in _path_fragments(node)
                   if segment in LIVE_ARTIFACT_SEGMENTS]
        if not reached:
            continue
        flags.append(Flag(
            module=module, line=node.lineno,
            reason=(f"resolves the live harness artifact under {reached[0]!r} "
                    f"against this repository's root; that is right when the "
                    f"shipped artifact is what the assertion is about, and "
                    f"wrong when the assertion merely needed one — build a "
                    f"fixture for the second case"),
        ))
    return flags


# The fourth route: a prompt one test module takes from another
#
# Each module's top-level definitions are read for what they *hand on*: what a
# function returns, yields, asserts about or passes to something, and what a
# constant holds. A definition hands on a shipped prompt where one of those is
# a read the routes above report, or a name that itself hands one on, in the
# same module or another. A module that takes such a name from another test
# module is then reported at the place it takes it.


#: The calls that write a file. What is inside one is written, not handed on.
COPYING_CALLS = ("write_text", "write_bytes", "copyfile", "copy", "copy2",
                 "copytree")

#: What stands, among the things a definition hands on, for a shipped prompt
#: it read itself.
READ_HERE = ("", "")


def _bound_by(node: ast.AST) -> tuple[list[ast.expr], ast.expr] | None:
    """The targets and the value of a node that binds names to a value."""
    if isinstance(node, ast.Assign):
        return node.targets, node.value
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        return [node.target], node.value
    if isinstance(node, (ast.For, ast.comprehension)):
        return [node.target], node.iter
    if isinstance(node, ast.withitem) and node.optional_vars is not None:
        return [node.optional_vars], node.context_expr
    return None


def _names_in(targets: list[ast.expr]) -> set[str]:
    return {inner.id for target in targets for inner in ast.walk(target)
            if isinstance(inner, ast.Name)}


class _Module:
    """One test module as the fourth route reads it: its top-level
    definitions, and the names it takes from other modules of the suite."""

    def __init__(self, name: str, source: str, suite: set[str]):
        self.name = name
        self.tree = ast.parse(source)
        #: Each name it imports from another module of the suite, as that
        #: module and the name there.
        self.taken: dict[str, tuple[str, str]] = {}
        #: Each module of the suite it imports whole, by the name it uses.
        self.aliases: dict[str, str] = {}
        #: Every place it takes something from another module, as the line and
        #: what is taken.
        self.places: list[tuple[int, tuple[str, str]]] = []
        attributes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom) and node.module in suite:
                for alias in node.names:
                    taken = (node.module, alias.name)
                    self.taken[alias.asname or alias.name] = taken
                    self.places.append((node.lineno, taken))
            elif isinstance(node, ast.Import):
                self.aliases.update({alias.asname or alias.name: alias.name
                                     for alias in node.names if alias.name in suite})
            elif isinstance(node, ast.Attribute):
                attributes.append(node)
        self.places += [(node.lineno, self.named(node)) for node in attributes
                        if self.named(node)]
        self.definitions: dict[str, list[ast.AST]] = {}
        for node in self.tree.body:
            names = ({node.name} if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                     else _names_in(_bound_by(node)[0]) if _bound_by(node) else set())
            for name in names:
                self.definitions.setdefault(name, []).append(node)

    def named(self, node: ast.AST) -> tuple[str, str] | None:
        """The definition of the suite this node names, as its module and its
        name there, or None where it names none."""
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in self.taken:
                return self.taken[node.id]
            if node.id in self.definitions:
                return self.name, node.id
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in self.aliases):
            return self.aliases[node.value.id], node.attr
        return None

    def handed_on_by(self, name: str) -> set[tuple[str, str]]:
        """What the name hands on to whoever takes it from this module: what
        each definition of it here does, or, for a name this module only
        passes along, the one it took."""
        if name in self.taken and name not in self.definitions:
            return {self.taken[name]}
        return set().union(*map(self.hands_on, self.definitions.get(name, ())))

    def hands_on(self, definition: ast.AST) -> set[tuple[str, str]]:
        """What one definition hands on: `READ_HERE` for a shipped prompt it
        reads, and each definition of the suite it names — less what it only
        writes into a file, and less what it only binds to a name of its own,
        which is followed to where that name is used."""
        given: dict[int, set] = {}
        for node in ast.walk(definition):
            if (_reads_a_prompt_through_a_helper(node, self.tree)
                    or _joins_the_path_of_a_prompt(node, self.tree)):
                given[id(node)] = {READ_HERE}
            elif self.named(node):
                given[id(node)] = {self.named(node)}
        written = {id(inner) for call in ast.walk(definition)
                   if isinstance(call, ast.Call)
                   and _callee_name(call) in COPYING_CALLS
                   for inner in ast.walk(call)}
        held: dict[str, set] = {}

        def within(nodes) -> set:
            found: set = set()
            for node in nodes:
                if id(node) in written:
                    continue
                found |= given.get(id(node), set())
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    found |= held.get(node.id, set())
            return found

        bound = _bound_by(definition)
        if bound:
            return within(ast.walk(bound[1]))
        bindings = [one for one in map(_bound_by, ast.walk(definition)) if one]
        grew = True
        while grew:
            grew = False
            for targets, value in bindings:
                found = within(ast.walk(value))
                for name in _names_in(targets):
                    if not found <= held.get(name, set()):
                        held[name] = held.get(name, set()) | found
                        grew = True
        only_bound = {id(inner) for _, value in bindings for inner in ast.walk(value)}
        return within(node for node in ast.walk(definition)
                      if id(node) not in only_bound)


def borrowed_prompt_reads(sources: dict[str, str]) -> dict[str, list[Flag]]:
    """For each module of a suite, by file name, every place it takes from
    another module of it a name that hands on a shipped prompt."""
    suite = {Path(file).stem for file in sources}
    modules = {Path(file).stem: _Module(Path(file).stem, source, suite)
               for file, source in sources.items()}
    # Every name one module takes from another, and every name those hand on in
    # turn: the rest of the suite is nobody's to borrow.
    handed: dict[tuple[str, str], set] = {}
    asked = [taken for module in modules.values() for _, taken in module.places]
    while asked:
        home, name = taken = asked.pop()
        if taken == READ_HERE or taken in handed:
            continue
        handed[taken] = modules[home].handed_on_by(name)
        asked += handed[taken]
    reading = {READ_HERE}
    grew = True
    while grew:
        found = {taken for taken, given in handed.items() if given & reading}
        grew = not found <= reading
        reading |= found

    flags: dict[str, list[Flag]] = {file: [] for file in sources}
    for file in sources:
        for line, (home, name) in sorted(modules[Path(file).stem].places):
            if (home, name) in reading:
                flags[file].append(Flag(
                    module=file, line=line,
                    reason=(f"takes {name} from {home}, which hands on the live "
                            f"harness artifact under {PROMPTS!r}; that is right "
                            f"when what a stage is told is what the assertion is "
                            f"about, and wrong when the assertion merely needed "
                            f"a prompt"),
                ))
    return flags


def suite_sources() -> dict[str, str]:
    """Every module under tests/, by file name. Discovered by globbing, never
    by naming, so a module that starts reading a live artifact is scanned the
    moment it lands — which is what makes the equality below bite."""
    return {path.name: path.read_text(encoding="utf-8") for path in all_modules()}


def live_artifact_reading_modules(sources: dict[str, str] | None = None) -> list[str]:
    """Every module of a suite the scan reports, by file name: one whose own
    source resolves a live artifact, and one that takes a shipped prompt from
    another module. The suite is this repository's unless a control hands in
    one of its own."""
    sources = suite_sources() if sources is None else sources
    borrowed = borrowed_prompt_reads(sources)
    return sorted(file for file, source in sources.items()
                  if live_artifact_reads(source, file) or borrowed[file])


#: Every module permitted to resolve a live harness artifact, and why. The
#: reason is the answer to the question the scan cannot ask: is the shipped
#: artifact the *subject* of this module's assertions, or an input to them? A
#: module whose answer is "an input" does not belong here — it belongs on a
#: workflow it builds for itself, which is what story-048 converted a dozen
#: modules to.
#:
#: A mapping rather than a tuple, so each name is written beside its reason.
#: It is asserted equal to what the scan reports in both directions, so it
#: cannot grow silently and cannot keep a name whose module was converted.
DECLARED_LIVE_ARTIFACT_READERS = {
    "test_a_brief_is_not_only_a_defect.py":
        "it builds no fixture because it has none to build: what it resolves "
        "live are the documents that are its subject — "
        "schemas/story-brief.schema.json, whose category allows the kinds the "
        "vocabulary it refers to declares, whose severity scale orders as an "
        "inspection's cap orders it, whose declared values each validate, "
        "whose required fields are each required and whose identity is "
        "unchanged, and whose redefined severity and confidence descriptions "
        "are what the criteria are about; and prompts/inspector.md and "
        "prompts/assist.md, rendered, because the claim is that this "
        "repository's own two producers of briefs restate that contract as "
        "the schema states it and are handed the kinds from the vocabulary. "
        "Since story-223 no kind, scale or field list is typed out there: each "
        "is read from where it is declared. A fixture schema would say only "
        "what the module had just written into it, and a fixture prompt would "
        "say nothing about what either producer is told. The absences it asserts "
        "of those documents are controlled against the descriptions and the "
        "sentence this story replaced, and against copies of the shipped "
        "prompts with the violation planted in them, so no assertion here "
        "depends on the live text staying silent for a reason nobody checked",
    "test_a_brief_is_titled_for_its_end_state.py":
        "the four documents it resolves are its subject and there is nothing "
        "else they could be: the claim is that this repository ships one title "
        "rule to the two agents that write briefs and to the humans who read "
        "them, so schemas/story-brief.schema.json's title description, "
        "prompts/inspector.md, prompts/assist.md and the skill under plugin/ "
        "are read as they ship. A fixture schema would say back only what the "
        "module had just written into it, and a fixture prompt would say "
        "nothing about what either writer is told. Every absence it asserts of "
        "them is controlled against the wordings this story superseded, "
        "carried here as literals, and against copies of the shipped sections "
        "with the violation planted in them",
    "test_a_brief_names_its_area.py":
        "the artifacts it resolves live are the ones its criteria are about: "
        "schemas/story-brief.schema.json, whose optional free-text area and "
        "absent required entry are the whole of what this story adds to a "
        "brief; schemas/inspection-findings.schema.json, whose optional "
        "sibling of the findings is the channel a suggestion rides; "
        "prompts/inspector.md and plugin/skills/file-a-brief/SKILL.md, because "
        "the claim is that this repository's own two producers of briefs are "
        "told to name one area from the target's vocabulary, to take none for "
        "an answer and never to coin a name; and both copies of the sync "
        "script, because a sixth user of the board mechanism is a claim about "
        "the text this harness installs. A fixture schema would say back only "
        "what the module wrote into it and a fixture prompt would say nothing "
        "about what either producer is told. Where something *is* an input — "
        "the target whose standards declare no vocabulary, the envelope an "
        "invocation writes, the report a surface prints, the board the value "
        "lands on — the module builds it under tmp_path, and every absence it "
        "asserts of a shipped document is controlled by the same check against "
        "the same declaration with the violation planted in it",
    "test_a_briefs_evidence_follows_its_opening.py":
        "the documents telling a brief's writers where its evidence goes are "
        "its subject: the Inspector's and the assistant's prompts, the filing "
        "skill and the brief schema's account of a title, each taken as it "
        "ships from test_a_brief_is_titled_for_its_end_state.py, which "
        "declares the same read. The claim is that this repository tells its own two producers "
        "of briefs to open in plain English and put the evidence after it, "
        "which a prompt the module wrote could only say back. Each absence is "
        "controlled against the superseded wording planted into a copy of the "
        "shipped document",
    "test_a_completed_run_says_what_became_of_its_findings.py":
        "every run it drives goes through a workflow it derives from a built "
        "one and a target it constructs, because the stage list, the artifact "
        "names and the two pass allowances are inputs to what a spent allowance "
        "leaves behind. The one thing it resolves live is what its last "
        "criterion is about: the text of schemas/execution-history.schema.json "
        "and schemas/cross-run-history.schema.json, whose descriptions of the "
        "field carrying the count of what a run abandoned are among the shipped "
        "texts the story brings into line, the claim being that each says the "
        "completion report and the backlog are where such a finding is met; "
        "the event kind the module looks for is read against the first of them "
        "for the same reason. A fixture schema would say back only what the "
        "module had written into it and could say nothing about what this "
        "repository ships",
    "test_a_completed_story_is_inspected.py":
        "every run it drives goes through a workflow it builds, against a "
        "target repository it constructs and configures, because the stage "
        "list, the changed-files records, the source and tests directories and "
        "the file cap are all inputs to what the post-story inspection does "
        "with them. The one thing it resolves live is what the story's last "
        "criterion is about and nothing else: that this deployment's own "
        ".harness/config.yaml declares inspect_after_story_max_files, so that "
        "the harness inspects itself from the next story onward, and that "
        "templates/config.yaml offers a new target the same key commented "
        "beside the other inspection keys. Neither is a claim a fixture "
        "configuration could make, because both are claims about the files "
        "this repository ships",
    "test_a_confinement_to_several_paths_is_stated_once.py":
        "the restrictions, their wording, the rendered list, the plan refusal "
        "and the runs are all asked of a workflow it builds, whose stages are "
        "confined to paths invented there, because the declarations are "
        "inputs to how a confinement is worded. What it resolves live is the "
        "subject of the one assertion that reads it: the shipped prompt "
        "templates under prompts/, because the claim is that every template "
        "carrying the restriction list — among them the documenter's, the "
        "tester's and the planner's — renders it whole, one line naming every "
        "path of a confinement; the planner template's opening check is read "
        "for the same reason, the claim being what that sentence says. A "
        "fixture template would show only what the module had just written "
        "into it, and could say nothing about what this repository's stages "
        "are shown",
    "test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision.py":
        "every run it drives goes through a workflow it derives from the "
        "sibling modules' built ones. The prompts it reads are the subject of "
        "the criteria that read them: that each shipped workflow's verifier "
        "is told which choice a source settles, how a decided repair is "
        "recorded, and how the verification it returns to judges one. A "
        "fixture prompt would say nothing about what either verifier is told",
    "test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py":
        "every run it drives goes through a workflow it derives from the "
        "sibling modules' built ones and a target it constructs, because the "
        "passes, their allowances, the judging stage's re-run budgets and the "
        "artifact names are inputs to what becomes of a finding. What it "
        "resolves live is what its criteria about this harness's own text are "
        "about and nothing else: every prompt template and every schema under "
        "prompts/ and schemas/, because the claim is that none of them still "
        "states the rule the story superseded; and the stage declaring an "
        "inspection in each definition under workflows/, because the claim is "
        "that both shipped workflows record why each pass budget and the "
        "send-back budget is what it is, without any number being held. A "
        "fixture would say back only what the module had written into it. "
        "Each absence it asserts of those texts is controlled by the same "
        "reading over a shipped text with the superseded sentence planted "
        "back into it",
    "test_a_finding_missing_only_its_workflow_is_filed.py":
        "every inspection it drives runs against a mirrored harness root it "
        "builds and a target it configures, because which workflows exist and "
        "which one the target names are inputs to what the supply produces — "
        "the mirror deliberately names workflows this repository does not "
        "ship, so a brief filed under the configured name could not have "
        "arrived there by accident. What it resolves live is what three of the "
        "story's criteria are about and nothing else: prompts/inspector.md, "
        "because the claim is that the Inspector this repository ships is told "
        "an omitted workflow is supplied and marked while a name the harness "
        "does not define is refused; schemas/story-brief.schema.json, whose "
        "workflow description and unchanged required entry are the criterion "
        "itself; and the shipped orchestration/ and scripts/ trees together "
        "with the workflows/ directory, because the claim that the fallback "
        "spelling occurs in exactly one place, and names a workflow a run can "
        "actually execute, is a claim about the files this repository ships "
        "and about nothing a fixture could say back. A fixture prompt would "
        "say nothing about what the real Inspector is told, a fixture schema "
        "would say back only what the module wrote into it, and a fixture tree "
        "could not carry a second spelling to find. What it asserts of the two "
        "documents is presence rather than absence, so those assertions fail "
        "loudly on their own; the one absence it asserts of the shipped tree — "
        "that no second spelling of the fallback occurs in it — is controlled "
        "by the identical scan over the same files plus one the module plants "
        "carrying that spelling, which finds both, and the one absence it "
        "asserts of the shape — that the field cannot be left out — is "
        "controlled by the same validator against the same shipped schema with "
        "the field taken off a conforming brief, which reports it",
    "test_a_finding_raised_only_to_be_left_is_listed_or_filed.py":
        "every run it drives goes through the sibling modules' built workflow "
        "and targets. What it reads live is what each shipped verifier's "
        "prompt says about the finding naming the tests a run may not remove: "
        "the severity it asks for, because the claim is that a brief filed at "
        "the severity this repository asks for passes the floor this harness "
        "applies by default, and where it says this run's earlier verdicts "
        "are, because the claim is that a run keeps them there after a retry "
        "and after a resume. A severity or a place the module wrote could not "
        "be wrong about any of it",
    "test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision.py":
        "every run it drives goes through a workflow it derives from the "
        "sibling modules' built ones. The prompts it reads are the subject of "
        "the criteria that read them: that each shipped workflow's verifier is "
        "told when a decision may rest on the story's own code, when the "
        "coordinator refuses one, and that rejecting one rolls it back. A "
        "fixture prompt would say nothing about what either verifier is told",
    "test_a_necessary_edit_outside_the_confinement_is_routed.py":
        "every run it drives goes through workflows it builds. The verifier's "
        "prompt it reads is the subject of the criteria that read it: that "
        "the passages introducing the tester's record and the revert check's "
        "say what each record holds and leave the judgement to the stage, "
        "naming every field a run's own record carries. The old passage, "
        "carried as a literal, is what the same reading reports",
    "test_a_planned_section_is_kept_as_intent.py":
        "what this repository ships is the whole of its subject: that "
        "prompts/section-status-layer.md states each part of the section-status "
        "vocabulary and rule, that the template each shipped workflow gives "
        "its implementer, documenter and verifier, and the Inspector's and the "
        "planner's, each says what its own reader does with a planned section, "
        "and that the texts under workflows/ and schemas/ that say what a "
        "documentation defect is agree with the rule. The workflows are read "
        "to find each stage's template and the documentation route, and the "
        "configuration to find the documents the marks are carried in, so "
        "every name it needs is derived from what is deployed rather than "
        "typed; a fixture prompt would say only what the module had just "
        "written into it. The absences it asserts of those texts — that the "
        "partial names no stage, that no other text restates the marks, and "
        "that no configured document carries a near miss of one — are each "
        "controlled by the same reading over a copy with the violation "
        "planted in it, which reports it",
    "test_a_question_to_the_developer_is_about_consequences.py":
        "what this repository ships is the whole of its subject: that "
        "prompts/prose-layer.md carries the widened scope sentence, the "
        "conversational entry and the worked pair that teaches it, that "
        "prompts/assist.md carries the placeholder the partial lands in, and "
        "that the two developer-facing launchers under scripts/ resolve that "
        "one file through the one shared helper. A fixture layer would say "
        "only what the module had just written into it, and a fixture launcher "
        "would say nothing about what a developer is actually handed. Where a "
        "prompts tree *is* an input — that editing the layer alone changes "
        "both renders, and that a tree with no layer leaves both without it — "
        "the module builds one under tmp_path and drives the real launcher "
        "against that, rather than touching the shipped tree",
    "test_a_red_suite_is_described_where_it_lands.py":
        "what this harness deploys is the whole of its subject: the claim is "
        "that every prompt this repository ships describes what actually "
        "follows a red declared suite run, and that one workflow was not told "
        "something its sibling was. A constructed definition cannot carry that "
        "claim — a rule written per workflow would reproduce the very failure "
        "mode it exists to prevent — so the definitions under workflows/ and "
        "the prompts their stages name are read as they ship, and the mapping "
        "between them is derived rather than written down here. Where an "
        "arrangement *is* an input — that the rule reports a prompt saying a "
        "red suite hands the turn back, that it leaves a denial alone, that it "
        "holds a judging stage and not a writing one, that a diverged slot is "
        "reported — the module builds definitions and a prompts directory "
        "under tmp_path and puts them to exactly the deciding functions the "
        "shipped assertions use, so every absence it asserts of the shipped "
        "tree is controlled by the same check against a constructed tree with "
        "the violation planted in it",
    "test_a_repair_reaches_outside_the_storys_scope_within_bounds.py":
        "every run it drives goes through a workflow and under execution rules "
        "it builds, because the bounds are inputs to what is granted. The "
        "prompts it reads are the subject of the criteria that read them: that "
        "each shipped workflow's verifier is told the field that asks for an "
        "extension, the bounds the coordinator holds one to, and when a "
        "reasoned entry may be read as about something else. A fixture prompt "
        "would say nothing about what either verifier is told",
    "test_a_resumed_stage_is_told_why_it_is_running_again.py":
        "every run it drives goes through workflows the sibling modules build, "
        "against harness roots and targets under tmp_path, because the stages, "
        "the verdicts and the records a resume writes are inputs to the resume "
        "mechanism; the key the assembled context carries the resume record "
        "under is found the same way, under a workflow and a harness root the "
        "module builds. What it resolves live is its subject and nothing else: "
        "the prompt each shipped workflow names for one of its stages, found "
        "through the definitions under workflows/ rather than named, because "
        "the claim is that every stage prompt this repository ships carries "
        "the resume record's placeholder exactly once. A fixture prompt would "
        "only say back what the module had written into it",
    "test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run.py":
        "every run it drives goes through the sibling modules' built workflow. "
        "The prompts it reads are the subject of the criteria that read them: "
        "that each shipped workflow's verifier is told what a decline, a "
        "restatement and each way of dropping a finding now do, and that no "
        "shipped text says one of them is the only drop. A fixture prompt "
        "would say nothing about what either verifier is told, and the "
        "absence is controlled against each superseded wording planted into a "
        "copy of a shipped prompt",
    "test_a_routed_finding_is_repaired_unless_the_verdict_says_why.py":
        "what it resolves live is what its criteria are about and nothing "
        "else: the prompt of each shipped workflow's judging stage, as that "
        "stage is given it — found through the shipped workflows' inspection "
        "declarations rather than named — because the claim is that this "
        "repository's own verdict-writing prompts state the inverted default, "
        "carry the cost sentence once, state the right to decline once and "
        "give the repairable paragraph the story-artifact bound. It also "
        "declares the readings of a passage one workflow's prompt keeps for "
        "itself, which the modules about such a passage take from it. "
        "Which prompt that is comes off the shipped definitions "
        "under workflows/, resolved through conftest.shipped_workflow against "
        "this repository's own configuration, because a declaration read as "
        "text carries the tests-directory token rather than the directory and "
        "because which workflow declares a validating stage is exactly what "
        "such a passage says about its own. It also resolves "
        "schemas/verification-result.schema.json, because the claim is that "
        "the verdict shape this harness ships gained an optional "
        "declined_findings array and refuses nothing it accepted before. A "
        "fixture prompt would say nothing about what either verifier is told, "
        "and a fixture schema would say back only what the module had just "
        "written into it. Where a run *is* an input — the accounting written "
        "after a verdict — the module drives the coordinator against the "
        "workflow and target its sibling test_inspection_findings_reach_the_story "
        "builds and derives every name from that. Every absence it asserts of "
        "the shipped prompts is controlled against a copy with the repeated "
        "right put back into it or a statement cut out of it",
    "test_a_small_finding_is_repaired_or_dropped_never_filed.py":
        "every run it drives goes through the sibling modules' built workflow. "
        "The prompts it reads are the subject of the criteria that read them: "
        "that each shipped workflow's verifier is told size is a reason to "
        "fix, which grounds for declining remain, and which field drops a "
        "finding. A fixture prompt would say nothing about what either "
        "verifier is told, and the ground it asserts gone is controlled "
        "against a copy of a shipped prompt with the old clause put back",
    "test_a_stage_can_check_its_own_outputs.py":
        "every verdict it drives is taken against a workflow it builds with "
        "conftest.build_workflow, in a run directory it writes for itself, "
        "because the stage names, the required and conditional outputs and the "
        "schemas they carry are all inputs to what the check does with them. "
        "Two reads remain and both have what is shipped as their subject: "
        "prompts/harness-layer.md, because the criterion is that the partial "
        "this harness gives every stage carries the resolved command and calls "
        "it optional, which a fixture partial could only say back what the "
        "module had just written into it; and templates/config.yaml, because "
        "the criterion is that no target has to declare the grant, and the "
        "template every new target is created from is the file that claim is "
        "about",
    "test_a_stage_cannot_edit_its_own_story.py":
        "its runs are driven against a workflow it builds and under execution "
        "rules of its own, because what a run does with a record naming a "
        "blocked path is a mechanism and the stage list and the blocked "
        "prefixes are inputs to it. Two reads remain and both have what is "
        "shipped as their subject: the blocked_paths entry in "
        "rules/execution-rules.json, which is a deployment fact no stage can "
        "make — rules/ is blocked for every stage of every story — and which "
        "story-086 therefore asserts rather than makes; and the stories_dir "
        "this repository configures in .harness/config.yaml, because the "
        "claim is that this deployment's own story directory is the one the "
        "shipped rule set blocks, which a fixture's directory cannot say",
    "test_a_stage_declares_how_hard_its_agent_thinks.py":
        "every run it drives goes through a workflow it builds against a "
        "target it constructs, because how a declared effort reaches an "
        "invocation is a mechanism and the stage list, the levels and the "
        "inspection declaration are inputs to it. The one family it resolves "
        "live is the subject of two of the story's criteria and could be "
        "nothing else: the definitions under workflows/, because the claim is "
        "that this repository declares an effort on every stage it ships and "
        "on each verifier's inspection, and that each of those declarations "
        "carries a reason beside it. A definition the module built could only "
        "say back what the module wrote into it. Both of those are absence "
        "assertions and both are controlled against definitions built here — "
        "one declaring nothing, and one whose reason is absent or blank — so "
        "neither depends on the shipped text staying silent for a reason "
        "nobody checked",
    "test_a_target_declares_the_kinds_its_briefs_are_filed_under.py":
        "the shipped files are the subject of some of its claims and an input "
        "to others, and the module keeps those uses apart. Its subjects are "
        "what this repository ships: that a copy l5-init installs is byte for "
        "byte schemas/brief-categories.vocabulary.json, and that with no list "
        "named every path offers exactly the kinds that file declares, read "
        "from disk rather than through the loader under test; that the "
        "configuration schema declares the key; that the shipped prompt "
        "templates told the kinds are told a repository's; and that moving "
        "the path in templates/config.yaml moves the copy, which only the "
        "template a new repository is created from can answer, so "
        "orchestration/, schemas/ and templates/ are copied into a harness "
        "root with that one line rewritten; and that the list this "
        "repository's own .harness/config.yaml configures, or the harness's "
        "where it names none, loads and is the one the resolver answers, its "
        "control that same file with the key added. Wherever a list is an "
        "input it is "
        "this module's own — a target's file differing from the harness's in "
        "both directions — and every run it drives executes a workflow it "
        "builds",
    "test_a_test_copying_a_declared_value_fails_verification.py":
        "what it resolves live is what its criteria are about and nothing "
        "else. It loads each shipped workflow through conftest.shipped_workflow "
        "because the claims are about the routing table each workflow under "
        "workflows/ ships — that the when of the category routing to the stage "
        "owning the tests names a test holding a declared value to a typed "
        "copy, and no other when does — and about the verifier prompt each of "
        "those workflows names, which must tell the verifier that such a copy "
        "fails the verdict and name the category its own workflow routes it "
        "to. Which stage owns the tests, which category routes to it and which "
        "prompt is the verifier's are read off those same shipped definitions, "
        "because that is exactly what each prompt's statement says about its "
        "own workflow. It also reads this repository's testing standard "
        "through the assembler, and the starter standard l5-init installs into "
        "a target it builds, because the claims are that those two texts state "
        "the rule. A fixture workflow, prompt or standard would only say back "
        "what the module had just written into it. Every absence it asserts of "
        "those texts is controlled against a copy with the violation planted "
        "and put back through the same reading",
    "test_a_verdict_asking_for_both_kinds_of_fix_goes_back_once.py":
        "every run it drives goes through a workflow the sibling modules build, "
        "against a target under tmp_path, because the stages, the allowances, "
        "the categories and the record names are inputs to how a passing "
        "verdict's fixes go back. What it resolves live is what its criterion "
        "about this harness's own text is about and nothing else: the prompt "
        "under prompts/ of the stage each shipped workflow has make "
        "corrections, found through that workflow's own declaration, because "
        "the claim is that no stage this repository ships is told to make one "
        "kind of fix where its pass carries both. A fixture prompt would say "
        "back only what the module had written into it. The absence it asserts "
        "of those paragraphs is controlled by the same reading over each with "
        "its allowance for the other kind taken out",
    "test_a_verdict_asks_for_the_assertion_its_repair_needs.py":
        "the run it drives goes through a workflow it builds. The prompts and "
        "definitions it reads are its subject: that the verifier of the "
        "shipped workflow declaring a stage whose work is validation is told "
        "to ask for the assertion a fix needs, that the other shipped verifier "
        "is not, and that the shipped routing takes such a pair through that "
        "stage. It takes each prompt from "
        "test_a_routed_finding_is_repaired_unless_the_verdict_says_why.py, "
        "which declares the same read, and each absence is controlled over a "
        "copy of a whole shipped prompt with the passage cut or planted",
    "test_a_verdict_repairs_a_finding_needing_new_validation.py":
        "it drives no run: the claims are about the text two shipped prompts "
        "carry — that the verifier of the workflow declaring a stage whose "
        "work is validation is told a fix needing a new assertion is no reason "
        "to decline, that the other is told neither thing, and that both keep "
        "every other ground — so those prompts are the subject and are read "
        "as their stages are given them. Each absence is controlled over a "
        "copy of a whole shipped prompt with the passage cut or planted",
    "test_a_worktree_is_named_for_its_story.py":
        "the one thing it resolves live is the subject of one criterion and "
        "could be nothing else: schemas/harness-config.schema.json's "
        "worktree_dir description, which states the naming rule in prose to "
        "whoever configures this harness and would otherwise stand "
        "contradicting the function. The claim is that the description this "
        "repository ships says the configured branch prefix is dropped before "
        "the remainder is flattened, so a fixture schema would say back only "
        "what the module had just written into it. Everything the derivation "
        "itself is asserted against is built here — the configurations "
        "carrying a prefix, a non-default prefix and no prefix at all are "
        "plain dictionaries, and the scan for a recomputed flattening reads a "
        "directory it is handed, with planted violations under tmp_path "
        "proving it reports one",
    "test_an_unapproved_plan_is_approved_when_its_story_is_run.py":
        "every case drives the real scripts/l5-plan and scripts/l5-run, which "
        "resolve this repository as their own harness root, so the workflow "
        "this repository ships is the one each plan in it is checked against "
        "and the one each run it starts is refused by. The two reads of it "
        "say exactly that and nothing more: that the stage the module stops "
        "every run on is one no shipped workflow defines, so the refusal it "
        "reads as evidence of a started run cannot be a stage that ran; and "
        "which creation restriction the shipped workflow declares, so a plan "
        "whose acceptance turns on that restriction is refused or passed by "
        "the check the real scripts apply. A fixture workflow would be one "
        "neither script loads. The targets, their remotes, their planning "
        "worktrees and every plan are built under tmp_path",
    "test_artifact_schemas.py":
        "which schema each shipped stage is handed for what it writes is the "
        "subject of the cases that read a prompt: that the prompt of every "
        "stage declaring a schema carries that schema's slot and not a copy of "
        "it, and renders the schema file word for word. The stages and their "
        "schemas come off the shipped definition for the same reason, and a "
        "prompt the module wrote would carry whatever slot it had written",
    "test_baseline_honesty.py":
        "this module reads one prompt, rendered: the tester's, because the "
        "claim of the section reading it is that the stage writing tests is "
        "told to ask of this repository's commit graph whether it is the "
        "subject or an input, and to build a history where it is an input. "
        "Each phrase looked for is shown gone once that guidance is cut out of "
        "the same render",
    "test_bookkeeping_self_route_budget.py":
        "every run it drives goes through a workflow it builds with "
        "conftest.build_workflow, because the two budgets a stage declares and "
        "the stage that declares them are inputs to what the split does with "
        "them. The one artifact it resolves live is the one its criteria are "
        "about: schemas/self-route-result.schema.json, whose failure enum the "
        "story requires gained no value for the split and whose field list the "
        "story requires a record still satisfies. A fixture schema would say "
        "only what the module had just written into it, and the claim is about "
        "what this repository ships. Both absences are controlled — the enum "
        "comparison beside the same comparison against an enum with a value "
        "added to it, the record's validation beside the same validation of "
        "that record with each required field dropped",
    "test_branch_base.py":
        "every run it drives executes this repository's story workflow out of "
        "this repository's harness, and one claim is about that run of it: "
        "that a stale branch base leaves the run invoking the stages that "
        "definition declares, in its order, exactly as a run whose base is not "
        "stale does. The stage names are read off the shipped definition "
        "through conftest.shipped_workflow rather than typed, so the "
        "definition can gain, lose or rename a stage without moving the claim",
    "test_changed_files_records.py":
        "its subject is the shipped workflow's per-stage changed-files "
        "records: which stages of the story workflow declare the records the "
        "assembler reads by fixed names, and that the coordinator's "
        "blocked-path, missing-record and schema enforcement acts on exactly "
        "those declarations in a run of the shipped definition. The fake "
        "runner writes what each shipped stage declares, so the stage names "
        "and call lists it compares are read off that definition through "
        "conftest.shipped_workflow rather than named; a built workflow would "
        "only say back the names the module had just given it",
    "test_clean_clone_check.py":
        "its workflow reads were converted by story-048; what remains is the "
        "schema this repository ships for the clean-clone record and the retry "
        "ceiling it declares in rules/execution-rules.json, both of which are "
        "shipped declarations rather than inputs",
    "test_config_keys_are_obeyed.py":
        "its subject is this repository's own configuration — whether every "
        "key .harness/config.yaml declares is obeyed by the harness that reads "
        "it",
    "test_configured_test_location.py":
        "its subject is the configured test location and the token the shipped "
        "workflow carries for it, which only the shipped declaration states",
    "test_context_assembler.py":
        "what the assembler makes of the templates this repository ships is "
        "the subject of the cases that read one: that each renders with no "
        "placeholder left, carries the blocked paths the loaded rules declare "
        "and the schema files word for word, and holds no schema written "
        "inline. Where an edit to a shared text is the input, the shipped "
        "files are mirrored under tmp_path and the edit is made there",
    "test_contract_assertions_bite.py":
        "its subject is whether this repository's own contract assertions fail "
        "when violated, which is a claim about the artifacts it ships",
    "test_coordinator_runs_the_suite.py":
        "every run it drives goes through a workflow it builds, where the "
        "suite-run declaration, the stage names and the artifact names are "
        "inputs. What remains has what is shipped as its subject: the schemas "
        "this repository ships for the suite-run record, the test results and "
        "the two existing check records, together with the inventory the new "
        "one is registered in; the shipped workflow, because "
        "'the coordinator writes this record so no stage is asked to satisfy "
        "it' is a claim about what this repository deploys, and because which "
        "shipped schemas describe a coordinator suite record is answered by "
        "the artifacts this repository's own declarations name; and "
        "the prompts of the story workflow's verifier and tester, which are "
        "where a stage reads who runs the suite and what it is given "
        "afterwards, so the words those prompts carry are the criterion "
        "rather than an input to one",
    "test_correction_pass.py":
        "its runs are driven against a workflow it builds, where the "
        "declaration, the categories and the artifact name are inputs. What "
        "remains has what is shipped as its subject: the schemas this "
        "repository ships for the correction-pass record and the verification "
        "result, the retry ceiling "
        "in rules/execution-rules.json, and the verifier's prompt as that "
        "stage is given it, which is where a verifier reads what may go in "
        "the field and so is the only place the words-and-never-behaviour "
        "constraint can be asserted",
    "test_cross_run_history.py":
        "its runs are driven against a workflow it builds and under execution "
        "rules of its own, because what a record says about an execution is a "
        "mechanism and the stage list and the blocked prefixes are inputs to "
        "it. Two reads remain and both have what is shipped as their subject: "
        "the schema this repository ships for the cross-run declaration, which "
        "is the one place deciding which events reach which log and what a "
        "record there carries, so an assertion about that declaration has to "
        "read the shipped file; and the blocked_paths entry in "
        "rules/execution-rules.json, which is a deployment fact no stage can "
        "make — rules/ is blocked for every stage of every story — and which "
        "story-081 therefore asserts rather than makes",
    "test_defective_retry_guidance.py":
        "its routing runs go through workflows it builds. The prompts it "
        "reads are the subject of the criteria that read them: that the "
        "verifier of each shipped workflow is told where a blocking issue "
        "falls and what each answer to the self-route does, and states no "
        "shape of its own for a field the injected schema declares. A fixture "
        "prompt would say nothing about what either verifier is told, and the "
        "absence is controlled against a shape planted into each prompt",
    "test_documented_claim_support.py":
        "its runs are driven by a workflow it builds, which is where the "
        "declaration story-051 adds is an input. What remains has what is "
        "shipped as its subject: the schema this repository ships for the "
        "claim-support record and the inventory it is listed in; and "
        "the verifier's prompt and prompts/documenter.md, whose new criteria "
        "are asserted on the rendered prompt because what reaches the agent "
        "is the claim — a rendering that needs the shipped workflow to "
        "resolve the routing table the verifier's own prompt prints, and "
        "which reads this deployment's documentation retry category for the "
        "same reason story-045's module reads its routing table",
    "test_documenter_before_verification.py":
        "its runs were converted by story-048 to a workflow it builds; what "
        "remains are assertions whose subject is what is deployed. "
        "test_the_documentation_when_tells_the_document_from_the_code_it_"
        "describes reads the when clause of the route this deployment's "
        "routing table sends back to its documenting stage, whose wording is "
        "story-045's acceptance criterion and which a built table would only "
        "assert back to the builder's arguments. test_the_template_restates_no_category_"
        "destination_or_when, test_the_template_declares_both_placeholders "
        "and test_the_responsibilities_say_the_documenters_output_is_part_of_"
        "the_subject read the verifier's prompt this repository ships, as that "
        "stage is given it",
    "test_documenter_is_governed.py":
        "the shipped workflows are the whole of its subject: story-154's claim "
        "is that *this deployment's* documenter is confined to the configured "
        "architecture documents under the revert check, in both definitions, "
        "and that a correction pass under the shipped verifier's declaration "
        "is granted the files its findings name. That cannot be asked of a "
        "built workflow, which would only say back what the module declared. "
        "Every run it drives goes through the shipped story workflow against "
        "a target repository it builds, with a real suite the revert check's "
        "verdict comes from; the documenter stage, the artifact names and the "
        "correction-pass entry are derived from the definitions rather than "
        "written. It resolves the two schemas the finding's required path is "
        "declared in and the shipped verifier and documenter templates for "
        "the same reason: what this repository ships is the claim",
    "test_each_stage_checks_the_words_it_writes.py":
        "what each stage this repository ships is told is the whole of its "
        "subject: that every stage writing into the tree is given the rule on "
        "checking its own words and one file states it, what the documenter is "
        "told beside it, and what each verifier is told of its first look and "
        "of one a pass returned to. The stages, the paths blocked for them and "
        "the verdict schema injected into the same prompt are read off what "
        "ships for the same reason. A fixture prompt would say only what the "
        "module had written into it; each absence is controlled over a copy "
        "with the violation planted",
    "test_escalation_summary.py":
        "its workflow reads were converted by story-048; what remains is the "
        "retry ceiling this repository declares in rules/execution-rules.json, "
        "which a summary written *at* the ceiling is a summary about",
    "test_every_story_and_brief_opens_in_plain_english.py":
        "what this repository ships is the whole of its subject: the claim is "
        "that one rule, stated in prompts/prose-layer.md, reaches every "
        "document a story's description or a brief's body is written under — "
        "the prompt scripts/l5-plan renders for the planner, the prompt "
        "scripts/l5-assist appends, the render inspection.py builds for the "
        "Inspector, the descriptions in schemas/story.schema.json and "
        "schemas/story-brief.schema.json and the skill under plugin/ — and "
        "that neither schema field gained a constraint. A fixture layer would "
        "say only what the module had just written into it, and a fixture "
        "prompt or schema would say nothing about what a writer of either "
        "text is told. Where a prompts tree *is* an input — that the entry "
        "arrives through the layer rather than from a template's own words, "
        "and that each template's own application of the rule is its own — "
        "the module mirrors the shipped tree under tmp_path with the entry "
        "cut or the templates restored to their superseded text, and drives "
        "the real launchers against that. Every absence it asserts of the "
        "shipped documents is controlled against those mirrors, against the "
        "superseded wordings carried here as literals, and against copies "
        "with the violation planted in them",
    "test_everything_a_run_found_is_fixed_dropped_or_filed_once.py":
        "every run it drives goes through the sibling modules' built workflow "
        "and a judging template it writes, with the slot it reads appended. "
        "The prompts it reads, taken from the module that declares the same "
        "read, are the subject of the criterion that reads them: that both "
        "shipped verifier prompts say, in the one shared text, what the list "
        "of findings the run still holds is, how to answer each, that one part "
        "of a fix asked for leaves the others owed and that the verifier's own "
        "slugs differ from every slug the run holds. A fixture prompt would "
        "say nothing about what either verifier is told. The one target it "
        "gives kinds of brief of its own holds the list the kinds module "
        "builds — the harness's own less one kind and plus one — and every "
        "kind it files under is read off that list rather than typed, so a "
        "change to the harness's list changes which kinds it uses and not "
        "what it asserts",
    "test_forced_adaptation_declaration.py":
        "its plan-time half runs against a fixture workflow and fixture roots "
        "it builds, where the restricted stage and its prefix are inputs. What "
        "remains has what is shipped as its subject: the story schema this "
        "repository ships, which is where the declaration's contract is "
        "stated; prompts/planner.md, whose corrected passages are the story's "
        "criterion rather than an input to one; this repository's committed "
        "stories, because the two runs the rule was reasoned from are "
        "reconstructed rather than invented; the shipped workflow, because "
        "those reconstructions were planned against this deployment's "
        "restriction and against any other they would be reconstructions of a "
        "different story; and the scan over workflows/, rules/, schemas/ and "
        "prompts/, whose subject is which of the files this repository ships "
        "name the field at all",
    "test_foreign_work_refusal.py":
        "it runs the shipped story workflow end to end against a target it "
        "builds, because its claim that a clean fresh run is what it was "
        "before the clean-tree check existed is a claim about the run this "
        "repository deploys. Its fake runner, the clean run's stages, "
        "artifacts and event stream, and the stage records a commit is held "
        "to are all read from that definition through "
        "conftest.shipped_workflow rather than named, so a change to the "
        "shipped stages moves the expectation with it",
    "test_harness_layer_extraction.py":
        "its subject is which prompts this repository ships carry a shared "
        "partial and which do not, so the templates, the partials, the "
        "prompts a real run of the shipped workflow renders and the stages of "
        "every shipped workflow, found through "
        "conftest.shipped_workflow because which stages this repository ships "
        "is what the reach of the section-status partial and of the text both "
        "verifiers are given is asserted over, are the "
        "artifacts under test rather than inputs to it; the planner half "
        "drives the real scripts/l5-plan, which resolves this repository as "
        "its own harness root and so can only be compared against what is "
        "deployed",
    "test_inspection.py":
        "the workflows, the execution rules and the prompt template it renders "
        "against are built into a harness root it owns, because an assertion "
        "about how a finding naming an undefined workflow is dropped needs *a* "
        "set of definitions rather than the ones this repository deploys. What "
        "it resolves live are the artifacts that are its subject: "
        "schemas/story-brief.schema.json and "
        "schemas/inspection-findings.schema.json, because the shape a finding "
        "is held to is what the assertions are about and a fixture schema "
        "would say only what the test had just written into it; "
        "prompts/inspector.md and prompts/assist.md, because the criteria are "
        "that this repository's own two producers of briefs state the "
        "categories, the two mechanical rules and the slug rule, and that the "
        "shipped template enumerates no workflow of its own; and "
        "scripts/l5-inspect and orchestration/inspection.py, whose source is "
        "read to show that the entry point holds no decision and that the "
        "module reaches the queue one way",
    "test_inspection_findings_reach_the_story.py":
        "every run it drives goes through a workflow it builds against a "
        "target it constructs. The prompts it reads are the subject of one "
        "criterion: that each shipped stage declaring an inspection is told, "
        "where the findings are rendered, to name a finding by its slug and "
        "what becomes of one it does not name. They are found through the "
        "shipped definitions' declarations, and a fixture prompt would say "
        "nothing about what either judging stage is told",
    "test_l5_tracker_answers_as_the_adapters_lookup_and_pass.py":
        "the configurations l5-tracker is run under are written into "
        "directories it owns; what it resolves live is the file that is its "
        "subject, .github/workflows/tests.yml, because the claims are that "
        "this repository's CI looks a pass up and records one by running "
        "l5-tracker, gives it only jobs and flags it answers to, and builds no "
        "question with jq — claims about the workflow this repository ships, "
        "which a fixture workflow would only say back",
    "test_outbox.py":
        "one assertion, and what it claims is a deployment fact: that "
        "schemas/outbox-entry.schema.json is a file this repository ships and "
        "is named in schemas/manifest.json, which is one of story-089's "
        "acceptance criteria and which no fixture can say — a manifest built "
        "under a temporary directory would state only what the test had just "
        "written into it. Everything else in the module is driven against a "
        "queue under tmp_path, a fake transport and a fake runner, because "
        "what the outbox does with a transport's answer is a mechanism and the "
        "entries are inputs to it",
    "test_pass_grants_expire_with_the_pass.py":
        "every run it drives goes through the workflow tests/test_repair_pass.py "
        "builds, against a target under tmp_path, because the entry stage, the "
        "categories and the record names are inputs to the pass mechanism. "
        "What it resolves live is its subject and nothing else could be: the "
        "correctable and repairable sections of the prompt each shipped "
        "workflow's verifier is given, because the claim is that this "
        "repository tells both its verifiers that a repair which has to wait "
        "is named for the returning verification, which must answer it, the "
        "blocked-path bound and the one-file-never-a-directory rule, and the "
        "repair-pass slot paragraph in each shipped writing-stage prompt, "
        "because the claim is that no stage this repository ships is told the "
        "suite passed where the code ships. A fixture prompt would say nothing "
        "about what either verifier or any writing stage is told, and the "
        "absence it asserts of the slot paragraphs is controlled against the "
        "paragraph as it read before this story, carried as a literal",
    "test_plan_assignment_refusal.py":
        "the refusal is decided against this repository's own declarations: "
        "which stage may create what, here, in this deployment",
    "test_plan_commit.py":
        "its subject is what a plan commit of *this* repository contains",
    "test_plan_run_offer.py":
        "everything it drives runs against a harness root it builds under "
        "tmp_path, whose l5-run is a stub; what remains is the planner prompt "
        "as this deployment renders it, which is where the story's criterion "
        "about what the planner is and is no longer told lives — a rendering "
        "only the shipped template, workflow and rules can produce",
    "test_plan_time_validation.py":
        "it reads a real story against the real workflow, which is the pairing "
        "the plan-time check exists to validate",
    "test_planner_injection.py":
        "its workflow reads were converted by story-048; what remains is the "
        "planner template this repository ships, the story schema it injects "
        "and the schema directory it is drawn from — the artifacts under test "
        "rather than inputs to the test — together with the one end-to-end "
        "case that drives l5-plan, which resolves this repository as its own "
        "harness root and so can only be compared against what is deployed",
    "test_planner_receives_the_standards.py":
        "what it resolves live is what story-171's criteria are about and "
        "could not be anything else: the planner template this repository "
        "ships, because the criterion is that it renders the standards under "
        "the shared heading and carries the backstop; the two shipped workflow "
        "definitions, because the criterion is what their applies_when "
        "statements say; the shipped "
        "Inspector template, rendered to show the standards reach it through "
        "the shared reader; and scripts/l5-plan driven end to end, which "
        "resolves this repository as its own harness root. Every target it "
        "plans in or reads standards from is built under tmp_path, and the "
        "workflow its in-process renders inject is one it builds",
    "test_planning_runs_on_its_own_worktree.py":
        "the three things it resolves live are what story-117's criteria are "
        "about and could not be anything else: prompts/planner.md, because the "
        "criterion is that the planner this repository ships is told the id it "
        "is planning rather than asked to derive one; "
        "orchestration/story_coordinator.py, because the criterion is that the "
        "run root this harness resolves is decided above everything a run "
        "writes; and scripts/l5-plan driven end to end, which resolves this "
        "repository as its own harness root and so can only be compared "
        "against what is deployed. Every target it plans in and runs against "
        "is a repository it builds under tmp_path, with a bare repository of "
        "its own as the remote, so the reservation, the refused second claim "
        "and the release reach no network and no shipped configuration",
    "test_prompt_workflow_ownership.py":
        "the shipped prompts and the shipped workflow definitions are the "
        "whole of its subject: it asks whether the file this repository holds "
        "under prompts/ is named for the workflow this repository's own "
        "definitions say owns it. A built definition could not carry that "
        "claim — it would assert the builder's own arguments back to itself — "
        "and every rule the module states is asserted a second time over an "
        "arrangement constructed under tmp_path, which is where the inputs "
        "are built rather than read",
    "test_refactor_workflow.py":
        "the two shipped definitions are the whole of its subject: it asks "
        "whether this repository ships a refactor workflow that drops the "
        "ownership and revert declarations, and whether the same coordinator "
        "enforces differently under it and under story-workflow. That "
        "comparison is between the definitions this repository deploys, and a "
        "built workflow could not make it. The prompts, the schemas and the "
        "census it reads are shipped artifacts on the same terms",
    "test_repair_pass.py":
        "its runs are driven against a workflow it builds, where the "
        "declaration, the categories, the confinement and the artifact name "
        "are inputs. What remains has what is shipped as its subject: both "
        "shipped definitions declaring repair_pass on their verifier, which is "
        "story-155's acceptance criterion and which a built definition could "
        "only say back to itself; every prompt a shipped stage names carrying "
        "the slot, rendered through the shipped story workflow because what "
        "reaches the agent is the claim; the shipped verifier prompts, which "
        "are where a verifier reads what may go in the field and so the only "
        "place its bound can be asserted; the schemas this repository ships "
        "for the verification result and the execution history; and the retry "
        "ceiling in rules/execution-rules.json",
    "test_rerun_refusal.py":
        "every run it drives executes this repository's story workflow out of "
        "this repository's harness, and its claim that a first run of a story "
        "is unaffected by the refusal is a claim about that run: the stages it "
        "invokes, the artifacts it leaves and the events it logs are those the "
        "shipped definition declares, read off it through "
        "conftest.shipped_workflow and composed rather than listed, so the "
        "definition can change without moving them. Its fake runner writes "
        "what each stage of the loaded definition declares, and the control "
        "for each first-run expectation is the same repository refused",
    "test_retry_history.py":
        "its workflow reads were converted by story-048, and its retry "
        "ceiling is its own; what remains is the schema this repository ships "
        "for the artifact under test, a shipped declaration rather than an "
        "input",
    "test_retry_routing.py":
        "three of its assertions have the shipped definition as their subject: "
        "the retry-ceiling search over this repository, the check that no "
        "shipped stage declares a ceiling of its own, and the check that no "
        "name this deployment's routing table chooses is written into the "
        "orchestration source. Its mechanism half was converted to a workflow "
        "it builds",
    "test_revert_baseline.py":
        "its workflow reads were converted by story-048; what remains is the "
        "schema this repository ships for the record the check writes and the "
        "inventory it is listed in, including the assertion that the baseline "
        "directory carries no schema of its own",
    "test_revert_check.py":
        "its workflow reads were converted by story-048; what remains is the "
        "schema this repository ships for the record the check writes, and "
        "this repository's own stories",
    "test_schema_inventory_location.py":
        "its subject is the schema inventory this repository ships, against "
        "schemas/manifest.json",
    "test_self_routing_retry.py":
        "its workflow reads were converted by story-048; what remains is the "
        "schema this repository ships for the self-route record and the "
        "retry ceiling declared in rules/execution-rules.json",
    "test_shared_baseline_resolution.py":
        "the resolution itself is asked of repositories it builds. The two "
        "prompts it reads, rendered, are the subject of the cases that read "
        "them: that this repository's tester is told an absence needs a "
        "demonstration that it can fail and to use the shared resolution, and "
        "its verifier that an absence without one is a finding. The control "
        "renders a template without the guidance, which the same reading "
        "reports",
    "test_shipped_workflow_is_valid.py":
        "the shipped workflow is the whole of its subject: whether this "
        "deployment's definition is well-formed and says what this project "
        "intends of it",
    "test_stage_tool_grants.py":
        "its subject is whether this deployment grants its stages the tools "
        "they need, which is a fact about what it ships",
    "test_suite_census.py":
        "the workflow it runs is built and the census those runs configure is "
        "written by the fixture, because the comparison is a mechanism. What "
        "it resolves live is this repository's own census at .harness/census.py "
        "and the schema shipped for the record the check writes, both of which "
        "are the subject: what this repository counts, and what a reader of "
        "the artifact is told the count does not mean",
    "test_suite_parallelism.py":
        "what this deployment ships is the whole of its subject: that the "
        "command .harness/config.yaml configures pins no worker count and, "
        "where it names one, that the plugin it needs is declared; and that "
        "every pip install step of every CI workflow this repository ships, "
        "the Linux test job's in tests.yml and the Windows jobs' in "
        "windows.yml among them, installs the tracked dependency declaration "
        "that command needs rather than a hand-listed set. The scan reaches it "
        "through .github/workflows, whose path carries a 'workflows' segment "
        "and every workflow under which it reads; a fixture workflow could not "
        "answer either question, because both are about the files this "
        "repository deploys and about nothing else",
    "test_suite_run_denial.py":
        "every run it drives goes through a workflow it builds, against a "
        "target it constructs, where the may_not_run_suite declaration, the "
        "stage names and the configured test command are inputs. What it "
        "resolves live has what is shipped as its subject: both shipped "
        "workflow definitions, because the criterion is that whatever stage "
        "restriction this deployment declares is a boolean the coordinator "
        "reads correctly and passes the pre-flight validators, which only the "
        "shipped definitions can answer; and "
        "prompts/story-tester.md, because the criterion is that this "
        "repository's own tester prompt shortened and names the guard, which "
        "only the shipped template can answer",
    "test_suite_run_scope.py":
        "every run it drives goes through a workflow it takes from "
        "test_coordinator_runs_the_suite.py, which builds it. One of those "
        "runs gives its judging stage the shipped verifier's prompt, taken "
        "from the same module, because the claim is that the prompt this "
        "repository ships renders the scope the coordinator recorded, and the "
        "built workflow's own template would render whatever slot it had been "
        "written with",
    "test_the_approval_is_observed.py":
        "every session and run it drives is against a target it builds. The "
        "planner's prompt it reads, taken from test_planner_injection.py, is "
        "the subject of the cases that read it: that the planner this "
        "repository ships is told the mandate is not its to write, who writes "
        "it, and what becomes of an artifact that arrives carrying one, and is "
        "told so outside the story schema injected into it",
    "test_the_assist_agent_files_a_brief.py":
        "everything the filing decides is driven against a harness root it "
        "mirrors and a target repository it builds, because the workflow set, "
        "the blocked prefixes and the tracker's answers are inputs to that "
        "decision. What it resolves live is what this repository ships and "
        "nothing else: prompts/assist.md, because the criterion is that this "
        "deployment's own assist prompt keeps the brief shape and now names "
        "the skill, and because the launcher is asserted to hand the session "
        "that very file rather than a file shaped like it",
    "test_the_assist_agent_finds_a_live_run_through_the_status_listing.py":
        "the shipped prompts/assist.md is its subject and not an input a "
        "fixture could replace: the contract is that this deployment's own "
        "assist prompt names the status command under the variable l5-assist "
        "exports for the harness root, so the agent can run it from whatever "
        "tree it starts in, and a fixture prompt would say only what the "
        "module had written into it. The variable is read off the launcher "
        "rather than spelled, and the absence it asserts is controlled "
        "against a copy of the shipped prompt naming the command relative to "
        "where the agent started, which is the reach story-229 replaced",
    "test_the_assist_agent_receives_the_brief_schema_and_the_workflows.py":
        "what it resolves live is the one document its criteria are about: "
        "schemas/story-brief.schema.json, because the claim is that this "
        "deployment's own brief schema reaches the assist session verbatim "
        "through the launcher, which a fixture schema could only say back "
        "about itself. The workflow names it looks for are read through the "
        "same helper the filing refuses against, and where a definition *is* "
        "an input — that a workflow added to the harness reaches the prompt "
        "with no edit to the template — the module builds a harness root "
        "defining a workflow this repository does not ship and drives the "
        "real launcher against that. Every absence it asserts is controlled "
        "over a mutant of the shipped launcher that renders with the prose "
        "partial alone, over the partial that does carry the harness-layer "
        "marks, and over the superseded wording carried here as literals",
    "test_the_inspector_looks_up_what_is_filed_in_a_file.py":
        "it takes prompts/inspector.md from test_inspection.py, and renders "
        "it through the inspection itself, because two of its claims are "
        "about what this repository ships: that the Inspector is told to look "
        "each finding up in the file of filed briefs before writing it, and "
        "that the prompt names that file and holds no brief's own words. A "
        "fixture prompt would say back only what the module had written into "
        "it. The absence is controlled by the same search of the same prompt "
        "rendered with the briefs' words in it. Every other case runs "
        "against a harness root a sibling module builds",
    "test_the_judging_stage_is_told_what_the_run_could_not_use.py":
        "every record and run it drives is built under tmp_path. The prompts "
        "it reads are the subject of one criterion: that each shipped "
        "verifier is told of every field the coordinator adds to the findings "
        "it hands over, which are read off records the coordinator wrote. A "
        "fixture prompt would name whatever fields the module had written "
        "into it",
    "test_the_kinds_a_brief_is_filed_under_are_stated_once.py":
        "the shipped files are the subject of some of its claims and an input "
        "to others, and the module keeps those uses apart. That no shipped "
        "schema, prompt template or "
        "skill carries its own copy of the kinds, and that the filing skill "
        "enumerates neither a brief's parts nor its kinds, are claims about "
        "what this repository ships, so schemas/, prompts/ and the skill under "
        "plugin/ are read as they ship, and every absence is controlled over "
        "copies with the kinds planted in them and over the superseded wording "
        "carried as literals. That every reader takes the kinds from the "
        "vocabulary is a claim about the readers, so the vocabulary there is "
        "an input: the module builds a harness root whose vocabulary declares "
        "kinds this repository does not ship and drives each reader against "
        "it, copying the shipped schemas and templates in only because they "
        "are what those readers load and render",
    "test_the_starter_config_offers_every_declared_key.py":
        "its subject is what this repository gives a new one: that "
        "templates/config.yaml, the file l5-init writes into every repository "
        "it sets up, offers every key schemas/harness-config.schema.json "
        "declares, each commented-out key beneath its contract. Both are read "
        "as they ship because a fixture template or schema could only say back "
        "what the module wrote into it; each check is shown reporting a "
        "violation over a copy of the schema declaring one more key and over "
        "the template with lines taken out",
    "test_the_verifier_prompts_state_shared_text_once.py":
        "the verifier templates this repository ships, the text they share and "
        "the definitions naming them are the whole of its subject: that "
        "nothing is stated by two of them, that each passage a template keeps "
        "gives a reason its own workflow bears out, and that each reference "
        "to something above or below points the right way. Constructed "
        "templates could only say back what the module had written into them; "
        "each check is shown reporting a violation planted into a copy of the "
        "shipped ones",
    "test_the_whole_suite_runs_on_windows_in_ci.py":
        "its subject is the CI workflows this repository ships: that "
        ".github/workflows/windows.yml runs on a schedule, when started by "
        "hand and on a pull request through a paths filter selecting exactly "
        "the paths the code declares Windows-sensitive, and on nothing else, "
        "and that no other workflow under .github/workflows runs a job on "
        "Windows; that it runs the whole suite on Windows as "
        "parallel shares, every test the configured test command collects in "
        "exactly one share and each module's tests in the same one, as the "
        "suite's own split deals them by the times file the shares are given, "
        "on the interpreter the Linux test job in "
        ".github/workflows/tests.yml and the verdict set up, with no "
        "condition on the shares and none cancelling another; that each share "
        "hands its record of inconclusive results over whatever its outcome, "
        "under a name no other share or attempt uses; that the verdict runs "
        "whatever the shares' outcome, judges every share's record and fails "
        "unless every share passed; that no pass is looked up or recorded; "
        "and that long paths are turned on for git before the checkout. What "
        "the jobs are held to is read rather than typed — the tests the "
        "configured test command names, the script the configured pass "
        "command runs, the record option and the judgement "
        "tests/machine_load.py provides, the split's options as "
        "tests/whole_module_split.py declares them, and the paths the filter "
        "selects as operating_system.LAYER, the uses of conftest.windows_only "
        "and the files the Windows jobs name declare them — because the claim "
        "is that the shares run what the harness runs, split by the suite's "
        "own split, the verdict judges them by the suite's own rule, and the "
        "filter follows what the code declares. A fixture workflow would say "
        "back only what the module had written into it; each check is shown "
        "reporting a copy of the shipped workflows with its property taken "
        "away",
    "test_undeclared_config_keys.py":
        "its subject is this repository's own configuration keys, and the "
        "runs that show a target carrying none of them reaching its stages "
        "execute this repository's story workflow, so the stages they are "
        "held to are the ones that shipped definition declares, read off it "
        "rather than typed",
    "test_unfinishable_retry_verdict.py":
        "its routing runs go through a workflow it builds. The prompts it "
        "reads are the subject of the criteria that read them: that each "
        "shipped verifier asks, wherever it asks for the judgement that a "
        "retry cannot finish the work, for the stage a resume should enter, "
        "and states no shape for either field the injected schema declares. "
        "Each absence is controlled over a shape planted beside the field or "
        "a copy of the prompt with the paragraph taken out",
    "test_validation_module_naming.py":
        "its subject is this repository's own module names, and the prose "
        "about them this repository ships: the prompt of the stage its "
        "workflow confines to the tests directory, and its configured "
        "architecture documents, searched less the sections each marks "
        "planned by the marks prompts/section-status-layer.md defines, read "
        "off that partial through "
        "test_a_planned_section_is_kept_as_intent.py rather than typed, "
        "because which sections the deployed rule calls planned is what the "
        "search leaves out",
    "test_what_became_of_a_finding_is_true_on_every_path.py":
        "every run it drives goes through the sibling modules' built workflow. "
        "The prompts it reads, taken from the modules that declare the same "
        "reads, are the subject of the criteria that read them: that each "
        "shipped verifier is told the latest decline decides, that a fix the "
        "run never starts is left, and which rule its own slugs follow, and "
        "that no verifier text restates the Inspector's rule. A fixture "
        "prompt would say nothing about what either verifier is told",
    "test_what_the_inspector_files_is_not_noise.py":
        "every inspection it drives runs against a harness root it mirrors and "
        "a target repository it builds, where the configured floor, the "
        "findings an invocation returns and the prompt template are inputs — "
        "the render assertions read a template this module wrote. What it "
        "resolves live is what this repository ships and nothing else: "
        "prompts/inspector.md, because the criterion is that this deployment's "
        "own inspector template carries the floor's placeholder and renders "
        "with it filled, which only the shipped template can answer; and "
        "templates/config.yaml, because 'a target meets this key commented in "
        "beside the two existing bounds' is a claim about the template this "
        "repository ships",
    "test_which_tests_are_not_needed_is_the_standards_to_say.py":
        "what it resolves live is what its criteria are about and nothing "
        "else. It loads each shipped workflow through conftest.shipped_workflow "
        "because the claim is that the prompt of every stage those workflows "
        "leave free to change a test, and of the stage judging each run, "
        "points at the testing standards for what makes a test not needed — "
        "which stages those are, which owns the tests, which category a "
        "verifier routes a finding to and which output carries the list of "
        "removed tests are read off those same shipped definitions, because "
        "that is exactly what each prompt says about its own workflow. It "
        "reads each of those definitions' applies_when because the claim is "
        "that the statement every proposer chooses a workflow by turns away "
        "or claims work removing tests as that workflow's own verifier does. It "
        "reads prompts/inspector.md, this repository's testing standard "
        "through the assembler, the starter standard l5-init installs into a "
        "target it builds, and every shipped schema and orchestration module, "
        "because the claims are that those texts state the criteria or carry "
        "no copy of them. A fixture workflow, prompt, standard or schema would "
        "only say back what the module had just written into it. Every "
        "absence it asserts of those texts is controlled against a copy with "
        "the violation planted and put back through the same reading",
    "test_workflow_proposal.py":
        "the workflows it plans under are built and written into roots it "
        "owns; what it resolves live are the shipped declarations that are its "
        "subject — that every definition under workflows/ says when it "
        "applies, that prompts/workflow-selector.md enumerates no workflow of "
        "its own and carries no stage facts, that the selection schema is in "
        "this repository's manifest, and that scripts/l5-plan reads the "
        "configured workflow key on no path. The selector prompt is also "
        "copied into the harness root its sessions run out of, because 'a "
        "third definition is selectable with no edit to it' is a claim about "
        "the file this repository ships",
    "test_workflow_selection.py":
        "the workflows it runs are built and written into roots it owns; what "
        "it resolves live are the shipped declarations that are its subject — "
        "the story schema's optional workflow field, the planner template that "
        "must carry the selected name and ask for it to be recorded, and this "
        "repository's own committed story artifacts, which must still parse "
        "unchanged. The planner template is also copied into the harness root "
        "the l5-plan cases run out of, because the template a session renders "
        "is the one this repository ships",
}


def test_the_modules_reading_a_live_artifact_are_exactly_the_declared_ones():
    """The rule, run rather than inspected, and asserted in both directions.

    Set equality rather than either subset. A module that begins reading a live
    artifact is absent from the list and fails; a module converted to a fixture
    stops being reported and its stale entry fails. Written as two explicit
    differences so the failure says which of the two happened.
    """
    reported = set(live_artifact_reading_modules())
    listed = set(DECLARED_LIVE_ARTIFACT_READERS)

    joined = sorted(reported - listed)
    assert not joined, (
        "these modules resolve a live harness artifact and are not declared "
        "permitted to. Ask the question the scan cannot: is what this "
        "repository ships the subject of the assertion, or an input to it? If "
        "it is an input, build the workflow the test needs with "
        "conftest.build_workflow; if it is the subject, declare it here with "
        "the reason: " + ", ".join(joined))

    left = sorted(listed - reported)
    assert not left, (
        "these modules no longer resolve a live harness artifact and must be "
        "removed from the declared list: " + ", ".join(left))

    assert reported == listed
    # The companion assertion the glob needs: a scan over zero files agrees
    # with an empty list for the wrong reason.
    assert len(all_modules()) >= 15
    assert reported
    # And the one the list needs: it is written out in this module as a
    # literal mapping of module names, read off this module's own source. A
    # list derived from the scan would equal it by construction, and the
    # equality above would assert nothing.
    written = next(
        node.value for node in ast.parse(
            Path(__file__).read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "DECLARED_LIVE_ARTIFACT_READERS")
    assert isinstance(written, ast.Dict), "the declared list is not a literal"
    assert all(isinstance(key, ast.Constant) for key in written.keys), \
        "the declared list carries an entry it does not write out"
    assert [key.value for key in written.keys] \
        == list(DECLARED_LIVE_ARTIFACT_READERS)


@pytest.mark.parametrize("planted,segment", [
    pytest.param("P = REPO_ROOT / 'workflows' / 'story-workflow.json'\n",
                 "workflows", id="the-shipped-workflow"),
    pytest.param("P = REPO_ROOT / 'rules' / 'execution-rules.json'\n",
                 "rules", id="the-execution-rules"),
    pytest.param("T = (HARNESS_ROOT / 'prompts' / 'story-tester.md').read_text()\n",
                 "prompts", id="a-prompt-template"),
    pytest.param("S = REPO_ROOT / 'schemas' / 'story.schema.json'\n",
                 "schemas", id="a-schema"),
    pytest.param("C = REPO_ROOT / '.harness' / 'config.yaml'\n",
                 "config.yaml", id="the-target-configuration"),
    pytest.param("C = REPO_ROOT / '.harness/config.yaml'\n",
                 "config.yaml", id="the-target-configuration-in-one-literal"),
    pytest.param("def probe(name):\n"
                 "    return (REPO_ROOT / 'prompts' / f'{name}.md').read_text()\n",
                 "prompts", id="a-computed-leaf-under-a-live-family"),
    pytest.param("P = REPO_ROOT.joinpath('workflows', 'story-workflow.json')\n",
                 "workflows", id="the-joinpath-idiom-story-004-forces"),
])
def test_the_live_artifact_scan_reports_a_planted_violation(planted, segment):
    """Its reach demonstrated rather than asserted, on the same terms as the
    scans above: a scan with no planted violation is indistinguishable from one
    that has stopped looking. Each of the five families is planted, because a
    scan that had quietly lost one would still pass a control over the others.
    """
    flags = live_artifact_reads(planted, "probe.py")
    assert len(flags) == 1, flags
    assert segment in flags[0].reason


def test_the_live_artifact_scan_leaves_a_module_reading_its_own_fixture_alone():
    """The distinction stated as a control rather than as an absence.

    Two sources asking for the same five artifacts. The first builds a harness
    of its own under a temporary directory and reads that; the second reaches
    for what this repository ships. Only the second is reported, so "not
    reported" above is a property of where the path is rooted rather than of
    the scan having stopped looking.
    """
    against_a_fixture = (
        "def probe(tmp_path):\n"
        "    harness = tmp_path / 'harness'\n"
        "    workflow = harness / 'workflows' / 'story-workflow.json'\n"
        "    rules = harness / 'rules' / 'execution-rules.json'\n"
        "    prompt = harness / 'prompts' / 'tester.md'\n"
        "    schema = harness / 'schemas' / 'story.schema.json'\n"
        "    config = harness / '.harness' / 'config.yaml'\n"
        "    return workflow, rules, prompt, schema, config\n"
    )
    assert live_artifact_reads(against_a_fixture, "probe.py") == []

    against_this_repository = against_a_fixture.replace(
        "harness = tmp_path / 'harness'", "harness = REPO_ROOT")
    assert len(live_artifact_reads(against_this_repository, "probe.py")) == 0, (
        "a local rebound to the repository root is a stated limit: the scan "
        "does not track values")

    rooted = against_a_fixture.replace("harness /", "REPO_ROOT /")
    assert len(live_artifact_reads(rooted, "probe.py")) == 5


@pytest.mark.parametrize("planted", [
    pytest.param("W = conftest.shipped_workflow(REPO_ROOT, 'story-workflow')\n",
                 id="the-conftest-helper-with-a-root-argument"),
    pytest.param("W = conftest.shipped_workflow(conftest.HARNESS_ROOT)\n",
                 id="the-same-helper-with-a-qualified-root-name"),
    pytest.param("from conftest import shipped_workflow\n"
                 "W = shipped_workflow(HARNESS_ROOT, 'story-workflow')\n",
                 id="the-same-helper-imported-bare"),
    pytest.param("W = conftest.shipped_workflow()\n",
                 id="the-same-helper-with-the-root-defaulted"),
    pytest.param("W = harness_config.load_workflow(REPO_ROOT, NAME, config)\n",
                 id="the-loader-the-helper-wraps"),
])
def test_the_live_artifact_scan_reports_a_planted_helper_route_read(planted):
    """The widening story-048 made, demonstrated rather than asserted.

    Before it, every one of these resolved `workflows/<name>.json` under this
    repository and none was reported: the join happens inside the helper. A
    scan that had quietly lost the helper route would still pass the
    path-shape controls above, so each spelling the suite writes is planted
    here — qualified, bare, and defaulted.
    """
    flags = live_artifact_reads(planted, "probe.py")
    assert len(flags) == 1, flags
    assert "workflows" in flags[0].reason


def test_the_live_artifact_scan_leaves_a_module_that_builds_its_workflow_alone():
    """The other half of that control, and the one that makes the widening
    usable: a module whose only workflow comes from the builder is not
    reported, so "not reported" is a property of where the definition came
    from rather than of the scan having stopped looking at helpers.

    The two sources ask for the same thing and differ in exactly that.
    """
    built = (
        "W = conftest.build_workflow(\n"
        "    conftest.workflow_stage(outputs=('a.json',)),\n"
        "    conftest.workflow_stage(name=conftest.VERIFYING_STAGE))\n"
        "def harness(tmp_path):\n"
        "    return conftest.materialize_workflow(W, tmp_path / 'harness')\n"
        "def loaded(harness_root):\n"
        "    return harness_config.load_workflow(harness_root, W['name'], {})\n"
    )
    assert live_artifact_reads(built, "probe.py") == []

    reached_for = built.replace(
        "harness_config.load_workflow(harness_root, W['name'], {})",
        "harness_config.load_workflow(REPO_ROOT, W['name'], {})")
    assert len(live_artifact_reads(reached_for, "probe.py")) == 1


@pytest.mark.parametrize("planted", [
    pytest.param("T = conftest.prompt_as_given('a-stage.md')\n",
                 id="the-shared-reader-with-the-root-defaulted"),
    pytest.param("T = conftest.prompt_as_given('a-stage.md', REPO_ROOT)\n",
                 id="the-shared-reader-with-a-root-argument"),
    pytest.param("from conftest import prompt_as_given\n"
                 "T = prompt_as_given('a-stage.md', root=conftest.HARNESS_ROOT)\n",
                 id="the-shared-reader-imported-bare-with-a-named-root"),
    pytest.param("def probe(harness_root):\n"
                 "    return conftest.prompt_as_given('a-stage.md', harness_root)\n",
                 id="the-shared-reader-handed-the-shared-root-fixture"),
    pytest.param("T = context_assembler.load_template(REPO_ROOT, 'a-stage.md')\n",
                 id="the-loader-the-harness-renders-with"),
    pytest.param("def probe(harness_root):\n"
                 "    return (harness_root / 'prompts' / 'a-stage.md').read_text()\n",
                 id="a-path-joined-from-the-shared-root-fixture"),
])
def test_the_live_artifact_scan_reports_a_planted_read_of_a_prompt(planted):
    """The third route, in each spelling the suite writes it: none of these
    joins a path from a name the first route recognises, so a scan that had
    lost this route would leave every one of them unreported."""
    (flag,) = live_artifact_reads(planted, "probe.py")
    assert repr(PROMPTS) in flag.reason
    assert live_artifact_reading_modules({"test_probe.py": planted}) == ["test_probe.py"]


def test_the_live_artifact_scan_leaves_a_module_reading_a_prompt_it_wrote_alone():
    """The other half of that control: a root handed in by the module itself,
    and a `harness_root` fixture of the module's own, are the module's and not
    this repository's. The same source without that fixture is reported, for
    each place it takes the name."""
    asking = (
        "def probe(harness_root, built):\n"
        "    conftest.prompt_as_given('a-stage.md', built)\n"
        "    context_assembler.load_template(harness_root, 'a-stage.md')\n"
        "    return (harness_root / 'prompts' / 'a-stage.md').read_text()\n"
    )
    its_own = ("@pytest.fixture\n"
               "def harness_root(tmp_path):\n"
               "    return conftest.materialize_workflow(W, tmp_path)\n")
    assert live_artifact_reads(its_own + asking, "probe.py") == []
    assert len(live_artifact_reads(asking, "probe.py")) == 2


#: A suite with a module that hands on a shipped prompt in each form one takes
#: — what a function answers, what a constant holds — and one between it and
#: whoever borrows: it hands on what it took, and passes a name along unused.
#: Beside them, what that module hands on that is no prompt.
A_SUITE = {
    "test_reader.py": (
        "def told(name):\n"
        "    text = conftest.prompt_as_given(name)\n"
        "    words = text.split()\n"
        "    return words\n"
        "TOLD = told('a-stage.md')\n"
        "def counted(words):\n"
        "    return len(words)\n"
        "def a_root(tmp_path):\n"
        "    for name in ('a-stage.md',):\n"
        "        text = conftest.prompt_as_given(name)\n"
        "        (tmp_path / name).write_text(text)\n"
        "    return tmp_path\n"),
    "test_between.py": (
        "from test_reader import told\n"
        "import test_reader as reader\n"
        "def passed_on():\n"
        "    return [word for word in told('a-stage.md')]\n"
        "def counted_there(words):\n"
        "    return reader.counted(words)\n"),
}


def what_a_borrower_is_reported_for(planted: str) -> list[Flag]:
    """The places a module added to that suite takes a shipped prompt from
    another module, its own source reading none itself."""
    assert live_artifact_reads(planted, "test_borrower.py") == []
    sources = {**A_SUITE, "test_borrower.py": planted}
    reported = borrowed_prompt_reads(sources)["test_borrower.py"]
    assert ("test_borrower.py" in live_artifact_reading_modules(sources)) == \
        bool(reported)
    return reported


@pytest.mark.parametrize("planted,taken", [
    pytest.param("from test_reader import told\n", "told", id="a-function"),
    pytest.param("from test_reader import told as said\n", "told",
                 id="a-function-under-another-name"),
    pytest.param("from test_reader import TOLD\n", "TOLD", id="a-constant"),
    pytest.param("import test_reader as reader\n"
                 "def probe():\n"
                 "    return reader.told('a-stage.md')\n", "told",
                 id="a-function-of-a-module-imported-whole"),
    pytest.param("from test_between import passed_on\n", "passed_on",
                 id="a-function-handing-on-what-it-took"),
    pytest.param("from test_between import told\n", "told",
                 id="a-name-a-module-between-only-passes-along"),
])
def test_the_live_artifact_scan_reports_a_prompt_taken_from_another_module(
        planted, taken):
    """The fourth route, for each way a module takes a prompt from another:
    its own source reads none, so only following the name to where it is
    defined can report it."""
    (flag,) = what_a_borrower_is_reported_for(planted)
    assert f"takes {taken} from" in flag.reason


@pytest.mark.parametrize("planted", [
    pytest.param("from test_reader import counted\n",
                 id="a-function-that-reads-none"),
    pytest.param("from test_between import counted_there\n",
                 id="a-function-handing-on-one-that-reads-none"),
    pytest.param("from test_reader import a_root\n",
                 id="a-builder-that-writes-a-copy-into-a-root"),
])
def test_the_live_artifact_scan_leaves_what_hands_on_no_prompt_alone(planted):
    """Taken from the same modules the cases above are reported for, so "not
    reported" is about what the name hands on and not about a route that
    stopped following names."""
    assert what_a_borrower_is_reported_for(planted) == []


# --------------------------------------------------------------------------
# A seventh rule: a test resolves this repository's own history only when that
# history is what it is about
#
# Its own rule again, and it shares nothing with the six above. Those are about
# a comparison that cannot fail, an instrument built out of history, where a
# file's historical text is read, what a control may mutate, what a module may
# be called, and which of the files this repository *ships* an assertion may
# reach for. This one is about the commit graph those files sit in.
#
# The five shared helpers in `tests/conftest.py` — `story_commit_range`,
# `story_diff`, `repository_file_at`, `function_source_at` and
# `revision_carrying` — resolve commits out of the history the harness itself
# lives in, and they are the *sanctioned* route to it. The third rule above
# exists so that no module writes a second one, and nothing here reverses that.
# What they are not is a source of ordinary inputs. A module whose subject
# genuinely is this repository — that a value is defined exactly once across
# the tree, that a committed archive holds a particular patch, that a
# declaration moved in a named commit — reads the history as its subject and
# goes on reading it. A module that wants a sentence, a prior version of a
# function, or the set of paths some change touched is using the history as an
# *instrument*, and its answers then move when something is committed, renamed,
# squashed or rebased, none of which is a property of the code under test.
#
# Observed, not predicted. story-051 wrote one of these into a module created
# that day, for a single sentence, and spent that run's entire retry budget on
# it: a pinned revision rebased away by a squash merge, then a content search
# that collided with the story's own documentation quoting the very figure it
# searched for. The attempt that passes does so because no line of the prose
# happens to carry two words together, which is a property nobody is holding.
# The test immediately above it asserts the same behaviour against a sentence
# constructed in the test, with no git at all, and asserts more besides.
#
# Nothing caught it, and that is what this rule is for. The sixth rule covers
# five families of file that ship, and the commit graph is in none of them and
# structurally cannot be: that scan matches a path shape joined onto a
# repository-root name, and a history read has no path shape to match. It is a
# call, to a named helper, whose repository argument is defaulted or spelled.
# So this one is a call-site scan, and the two share neither a predicate nor a
# vocabulary.
#
# **This rule reports rather than forbids, and the declared list is why.** The
# list records every module the scan reports, each beside the reason this
# repository's history is what that module's assertions are about. The list is
# asserted *equal* to what the scan reports, in both directions, and that
# two-way equality is what holds it: a module that joins the set fails because
# it is not on the list until it is converted or declared, and a module
# converted off the set fails because the list still names it.
#
# What it does not cover, stated here because this is where a reader meets it:
#
#   * **git reached any other way.** A `subprocess` invocation of git spelled
#     out by hand is the first and third rules' business rather than this
#     one's, and a module's own helper wrapping one of the five is not followed
#     across the assignment that bound it. This scan reads the call the source
#     states and tracks no values, exactly as `_is_subprocess_call` does not.
#   * **a path a test has already written history into.** Reading a file the
#     test wrote, or a working-tree path, is not a history read and is not
#     reported — which is the point rather than a gap, since that is the shape
#     a converted module takes.
#   * **deliberate obfuscation.** A helper fetched with `getattr`, a resolver
#     reached through a module object bound at runtime, or a repository
#     argument assembled out of pieces is not seen.
#   * **the difference between a subject and an instrument.** The scan cannot
#     tell them apart, and this is the rule's central limit. Every report is a
#     place to ask the question, not a verdict that the read is wrong, and the
#     reason recorded beside each listed module is a human answer to it rather
#     than something the scan derived.
#
# And the same standing limit as everything mechanical here: it is not
# tamper-proof. An edit deleting this check alongside a genuinely forced repair
# is not caught, at any granularity, because deleting the check that fails you
# satisfies the revert rule's own definition of a forced edit.
# --------------------------------------------------------------------------


#: The module the shared helpers are imported from, named once. It is the
#: module the third rule above exempts, for the same reason: that is where
#: reaching this repository's history is the correct thing to do.
HISTORY_HELPER_MODULE = "conftest"

#: The five helpers that resolve a commit out of the history this harness lives
#: in, each mapped to the position its `repo` argument may be written at.
#: `story_commit_range(validation_file, repo, origin)` takes one positionally;
#: the other four take it keyword-only, and `None` records that. Reading the
#: interface rather than guessing at it is what lets a call against a
#: repository the test built for itself go unreported.
HISTORY_RESOLVERS = {
    "story_commit_range": 1,
    "story_diff": None,
    "repository_file_at": None,
    "function_source_at": None,
    "revision_carrying": None,
}


def _resolver_called(node: ast.Call, bound: dict[str, str],
                     resolvers: dict[str, int | None]) -> str | None:
    """Which of the five this call reaches, however the helper reached here.

    Three spellings, all of them the same call: imported by name
    (`story_diff(...)`), reached as an attribute of the module that holds it
    (`conftest.story_diff(...)`), and bound to a local alias by the import
    (`from conftest import story_diff as diff_of_this_story`). The alias case
    is read off `_imported_names`, which is the one place in this module that
    maps a local name back to what it imports; the attribute case matches on
    the name alone, whatever qualifies it, for the reason
    `_is_subprocess_call` gives — requiring the module to be spelled a
    particular way makes the check evadable by an import statement.
    """
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr if func.attr in resolvers else None
    if isinstance(func, ast.Name):
        if func.id in bound:
            return bound[func.id]
        return func.id if func.id in resolvers else None
    return None


def _asks_this_repositorys_history(node: ast.Call, resolver: str,
                                   resolvers: dict[str, int | None]) -> bool:
    """Whether this call asks *this* repository's history rather than another.

    Every one of the five defaults its repository to the root the harness lives
    in, so a call that states no repository states this one. A defaulted call
    is therefore reported rather than skipped: leaving it out would make the
    rule evadable by deleting an argument, which is the same reasoning the
    sixth rule applies to a defaulted workflow root.

    A stated repository is read the way the first and third rules read one,
    through `_names_the_repository_root`: a repository-root name means this
    repository, and anything else — a root under `tmp_path`, a fixture
    parameter, a local a test assembled — is somebody else's history and is not
    this rule's business.
    """
    stated = next((keyword.value for keyword in node.keywords
                   if keyword.arg == "repo"), None)
    index = resolvers[resolver]
    if stated is None and index is not None and len(node.args) > index:
        stated = node.args[index]
    return stated is None or _names_the_repository_root(stated)


def history_reads(source: str, module: str,
                  resolvers: dict[str, int | None] | None = None) -> list[Flag]:
    """Every call in one module that resolves this repository's own history.

    `resolvers` is a parameter rather than a constant read straight out of the
    module body, for the reason `story_numbered_modules` takes a directory: the
    same scan the live suite is held to can then be run over a vocabulary with
    one helper taken out of it, which is how each of the five is shown below to
    be doing work.

    No exemption is applied, here or by any caller. The module holding the
    helpers states a repository for every call it makes to them, so it is
    unreported by the rule rather than excused from it.
    """
    resolvers = HISTORY_RESOLVERS if resolvers is None else resolvers
    tree = ast.parse(source)
    bound = _imported_names(tree, HISTORY_HELPER_MODULE, resolvers)
    flags = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        resolver = _resolver_called(node, bound, resolvers)
        if resolver is None:
            continue
        if not _asks_this_repositorys_history(node, resolver, resolvers):
            continue
        flags.append(Flag(
            module=module, line=node.lineno,
            reason=(f"resolves this repository's own history through "
                    f"{resolver}; that is right when this repository's history "
                    f"is what the assertion is about, and wrong when the "
                    f"assertion merely wanted a sentence, an earlier version "
                    f"or a set of paths — build the history the test needs, or "
                    f"construct the value in the test"),
        ))
    return flags


def history_reading_modules() -> list[str]:
    """Every module under tests/ the history scan reports, by name.

    Discovered by globbing, never by naming, so a module that starts resolving
    this repository's history joins this set the moment it lands — which is
    what makes the equality below bite.
    """
    return sorted(
        path.name for path in all_modules()
        if history_reads(path.read_text(encoding="utf-8"), path.name)
    )


#: Every module the scan above reports, each with the reason this repository's
#: *history* is what its assertions are about.
#:
#: A mapping rather than a tuple, so each name is written beside its reason.
#: It is asserted equal to what the scan reports in both directions, and that
#: two-way equality is what holds it: it cannot grow silently and cannot keep a
#: name whose module was converted.
#:
#: The reasons live here rather than in the modules' docstrings: story-052
#: landed the mechanism and converted nothing, and writing a paragraph into a
#: module it was not converting would have been an edit with no assertion
#: behind it. story-053 then converted every module story-052 had left
#: undecided, so what is left is the subject readers below and their reasons.
DECLARED_HISTORY_READERS = {
    "test_a_small_finding_is_repaired_or_dropped_never_filed.py":
        "one of its assertions is about this repository's own source as it "
        "stood before the story that made size a reason to fix: that the "
        "accounting artifact still carries every field it carried, whose names "
        "are read out of write_accounting's and declined_accounting's own "
        "source rather than listed — a list would be a second copy of the "
        "answer and would go stale the moment a field is added for any other "
        "reason. No constructed repository holds the source this deployment "
        "shipped, and the read is through the shared reader at the module's "
        "own story bound rather than against HEAD or the working tree, which "
        "would go vacuously green the moment the story is committed; the "
        "field set read there is also required to have grown, so it is the "
        "source before the story rather than after it. Everything else in the "
        "module reads the shipped prompts and schema as its subject or runs "
        "against the sibling modules' built workflow",
    "test_a_target_declares_the_kinds_its_briefs_are_filed_under.py":
        "one of its criteria is a claim about this repository's own change and "
        "nothing else: that moving l5-init's install steps into orchestration "
        "left everything the script installed before installed still. What "
        "the script stated it installed exists nowhere but this repository's "
        "history, and a list of its directories and templates typed into the "
        "test would be a second copy of the answer. The script is read through "
        "the shared reader at the module's own story baseline rather than at "
        "HEAD, which would read the new script and compare it with itself once "
        "the story is committed, and it is compared and never run: what it "
        "states it creates is read off its source, and the new script's "
        "install is held to that. The same read is the control for the "
        "thin-entry-point scan, which must report the install calls the old "
        "script made itself",
    "test_baseline_honesty.py":
        "its regression set is committed evidence rather than a constructed "
        "fixture: the five known vacuous assertions are recovered from this "
        "repository's history at the bound of the story that carried each, and "
        "the archived pre-reset copy is read from the tree this repository "
        "commits. What this repository's own stories did is the subject",
    "test_baseline_resolution_is_single.py":
        "its subject is that the baseline resolution is written exactly once "
        "across this repository's tree, and the control for that absence is "
        "committed evidence: story-011's validation module as it stood before "
        "the story that removed its second copy, which the scan must report. "
        "What a file of this repository held before a named story changed it "
        "is a fact only this repository's history holds, which no constructed "
        "repository can answer",
    "test_git_history_loading_retired.py":
        "its subject is that a practice this repository retired is gone from "
        "it and stayed gone, and the only direct evidence that the scans "
        "retiring it would have caught it is the four modules that carried "
        "it, recovered at the baseline of the story that retired it, which "
        "each scan must report. That is a claim about this repository's own "
        "history of the defect",
    "test_planner_receives_the_standards.py":
        "its subject includes what story-171 itself changed: that the planner "
        "template and inspection.py at that story's baseline still carried "
        "the instruction, the private reader and none of the backstop — the "
        "controls for the absences the module asserts today. It holds a claim "
        "of story-172's about the definitions the same way, against the story "
        "workflow as it stood where that story's own range started, resolved "
        "through conftest's shared resolution by the record the story's run "
        "wrote when it ended rather than against today's files, which every "
        "later change to a configured number would move. The later stories whose "
        "sections the module carries read that same baseline for the same "
        "purpose: the planner template and schemas/story.schema.json as they "
        "stood at story-171's baseline are text that never carried what each "
        "of those stories added to the prompt or to the schema's "
        "descriptions, so every statement such a section asserts is shown "
        "absent there, read through conftest.repository_file_at at that "
        "bound rather than against HEAD, which would go vacuously green the "
        "moment the working tree is committed. And story-216's claims — that "
        "the duplication question was widened and that the found-nothing "
        "rule began asking its entry where the planner looked — are held "
        "against the planner template recovered through the same reader at "
        "a revision found by searching, with conftest.revision_carrying, for "
        "the narrow wording that question used to carry, rather than at a "
        "sha, which neither a rebase nor a squash merge preserves, and "
        "story-222 reads the same recovery for the consequence step's opening "
        "sentence as it stood before that story rewrote it. What a template "
        "this repository shipped said before a named story changed it is a "
        "fact only this repository's history holds, so each of these reads is "
        "a claim about this repository's own change, which no constructed "
        "repository can answer",
    "test_refactor_workflow.py":
        "its subject includes what story-070 itself left alone: that the "
        "coordinator's stage.get lookups read the same line before and after "
        "it, the before read through the shared reader at the module's own "
        "story baseline. That is a claim about this repository's own change, "
        "which no constructed repository can answer; its control is the same "
        "baseline text with one lookup mutated, which the same comparison "
        "reports",
    "test_the_decisions_a_run_made_are_read_riskiest_first.py":
        "one of its criteria is a claim about this repository's own change and "
        "nothing else: that the story putting a run's decisions on the "
        "completion report and in the assistant's prompt left the decision "
        "machinery, append_event, the filing at completion, the escalation "
        "summary, both verifier prompts, the schemas, scripts/l5-assist and "
        "l5-status alone, added no event and no emitter, and kept every "
        "sentence the report's account wrote before in its words and its "
        "order. No constructed repository can say what this story did not "
        "touch or what this deployment's report said before it, and every "
        "comparison is made through the shared helpers over the module's own "
        "story range rather than against HEAD, which would go vacuously green "
        "the moment the working tree is committed. Each has its control beside "
        "it over the same range: a path and a function this story did change, "
        "which the same comparisons report; a copy of the coordinator carrying "
        "one more emitter, which the same scans count; and the report's "
        "sentences read in the other direction, where the words this story "
        "added are found missing from the baseline. Everything else in the "
        "module drives runs against workflows and targets built under "
        "tmp_path, or reads the assistant's prompt as l5-assist hands it to a "
        "session, as its subject",
}


def disagreements(reported: set[str], listed: set[str]) -> tuple[list[str],
                                                                 list[str]]:
    """The two directions of the agreement, kept apart.

    A single set comparison says only that the two differ. These say which
    module joined the reported set without being declared, and which declared
    module the scan no longer reports — and they are a function rather than two
    inline expressions so each direction can be shown to fail below.
    """
    return sorted(reported - listed), sorted(listed - reported)


def test_the_modules_resolving_this_repositorys_history_are_exactly_declared():
    """The rule, run rather than inspected, and asserted in both directions.

    Set equality rather than either subset. A module that begins resolving this
    repository's history is absent from the list and fails; a module converted
    to a history it builds stops being reported and its stale entry fails.
    """
    reported = set(history_reading_modules())
    listed = set(DECLARED_HISTORY_READERS)
    joined, left = disagreements(reported, listed)

    assert not joined, (
        "these modules resolve this repository's own history and are not "
        "declared. Ask the question the scan cannot: is this repository's "
        "history what the assertion is about, or an instrument it reached for? "
        "If it is an instrument, build the history the test needs — the "
        "target_root fixture is a repository under a temporary directory — or "
        "construct the value in the test; if it is the subject, declare it "
        "here with the reason: " + ", ".join(joined))
    assert not left, (
        "these modules no longer resolve this repository's history and must be "
        "removed from the declared list: " + ", ".join(left))

    assert reported == listed
    # The companion assertion the glob needs: a scan over zero files agrees
    # with an empty list for the wrong reason.
    assert len(all_modules()) >= 15
    assert reported
    # And the one the list needs: it is written out in this module as a
    # literal mapping of module names, read off this module's own source. A
    # list derived from the scan would equal it by construction, and the
    # equality above would assert nothing.
    written = next(
        node.value for node in ast.parse(
            Path(__file__).read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "DECLARED_HISTORY_READERS")
    assert isinstance(written, ast.Dict), "the declared list is not a literal"
    assert all(isinstance(key, ast.Constant) for key in written.keys), \
        "the declared list carries an entry it does not write out"
    assert [key.value for key in written.keys] == list(DECLARED_HISTORY_READERS)


@pytest.mark.parametrize("planted,resolver", [
    pytest.param("R = story_commit_range(Path(__file__))\n",
                 "story_commit_range", id="the-range-imported-by-name"),
    pytest.param("D = story_diff(['orchestration/'], "
                 "validation_file=Path(__file__))\n",
                 "story_diff", id="the-diff-imported-by-name"),
    pytest.param("T = conftest.repository_file_at('x.py', bound=BASELINE, "
                 "validation_file=Path(__file__))\n",
                 "repository_file_at", id="a-files-text-as-a-module-attribute"),
    pytest.param("F = conftest.function_source_at('a.py', 'f', "
                 "revision=REVISION, repo=REPO_ROOT)\n",
                 "function_source_at", id="a-functions-source-at-a-revision"),
    pytest.param("from conftest import revision_carrying as newest\n"
                 "V = newest('docs/ARCHITECTURE.md', 'a phrase')\n",
                 "revision_carrying", id="a-content-search-under-a-local-alias"),
])
def test_the_history_scan_reports_a_planted_violation(planted, resolver):
    """Its reach demonstrated rather than asserted, on the same terms as the
    scans above, and one planting per helper: a scan that had quietly lost one
    of the five would still pass a control over the other four.

    The three spellings are spread across the five — imported by name, reached
    as an attribute of the module that holds it, and bound to a local alias —
    so no route to a helper is left undemonstrated.
    """
    flags = history_reads(planted, "probe.py")
    assert len(flags) == 1, flags
    assert resolver in flags[0].reason

    # The other half of the control: with that one helper dropped from the
    # vocabulary the same source is unreported, so each name is carrying the
    # report rather than some other name catching it.
    without = {name: index for name, index in HISTORY_RESOLVERS.items()
               if name != resolver}
    assert history_reads(planted, "probe.py", without) == []


@pytest.mark.parametrize("spelling", [
    pytest.param("S = story_diff(['x'], validation_file=Path(__file__))\n",
                 id="imported-by-name"),
    pytest.param("S = conftest.story_diff(['x'], "
                 "validation_file=Path(__file__))\n",
                 id="an-attribute-of-the-module-that-holds-it"),
    pytest.param("from conftest import story_diff as what_this_story_touched\n"
                 "S = what_this_story_touched(['x'], "
                 "validation_file=Path(__file__))\n",
                 id="bound-to-a-local-alias-by-the-import"),
])
def test_the_history_scan_reads_the_call_however_the_helper_arrived(spelling):
    """One helper, three spellings, one report each: a rule matching only the
    bare name would be evadable by an import statement, which is the failure
    `_is_subprocess_call` records having had."""
    flags = history_reads(spelling, "probe.py")
    assert len(flags) == 1, flags
    assert "story_diff" in flags[0].reason


def test_the_history_scan_leaves_a_module_that_builds_its_own_repository_alone():
    """The distinction stated as a control rather than as an absence.

    Two sources asking the same questions. The first builds a repository under
    a temporary directory, runs git inside it and resolves the helpers against
    *that*; the second reaches for the history the harness is running in. Only
    the second is reported, so "not reported" above is a property of which
    repository is named rather than of the scan having stopped looking.
    """
    against_a_fixture = (
        "import subprocess\n"
        "def probe(tmp_path):\n"
        "    root = tmp_path / 'repo'\n"
        "    subprocess.run(['git', '-C', str(root), 'init'])\n"
        "    subprocess.run(['git', '-C', str(root), 'commit', '-m', 'x'])\n"
        "    validation = root / 'tests' / 'test_thing.py'\n"
        "    span = story_commit_range(validation, root)\n"
        "    text = repository_file_at('a.py', revision=span.baseline, "
        "repo=root)\n"
        "    diff = story_diff(['a.py'], validation_file=validation, "
        "repo=root)\n"
        "    return span, text, diff\n"
    )
    assert history_reads(against_a_fixture, "probe.py") == []

    reached_for = (against_a_fixture.replace("repo=root", "repo=REPO_ROOT")
                   .replace("story_commit_range(validation, root)",
                            "story_commit_range(validation, REPO_ROOT)"))
    assert len(history_reads(reached_for, "probe.py")) == 3


# --------------------------------------------------------------------------
# The guidance the rendered tester prompt carries
#
# The shipped template is the *subject* here, not an input: the acceptance
# criterion is that the guidance reaches the agent, and what reaches the agent
# is the rendering rather than the file. It is read the way the harness reads
# it — through the loader, against the root the fixture hands over — so no path
# in this module is joined onto a repository-root name and the sixth rule's
# declared list does not grow. That is one of that rule's stated limits rather
# than a route around it.
#
# Every check here is a positive assertion over a rendering, which passes just
# as happily when it has stopped reading anything, so each is run again over
# the same rendering with the guidance cut out, where it must report.
# --------------------------------------------------------------------------


#: The tester's template, named because it is the subject of these assertions.
#: No stage name is written here: the template is loaded directly, so the
#: workflow's own naming of the stage that carries it is not something this
#: section has to restate.
TESTER_TEMPLATE = "story-tester.md"

#: Where the commit-graph half of the guidance begins, and where the role layer
#: ends. The cut for the control below is made at these rather than at a column.
COMMIT_GRAPH_GUIDANCE_START = "Ask the same question of this repository's own"
COMMIT_GRAPH_GUIDANCE_END = "When you finish, write these files"

#: The phrases the guidance has to carry. Phrases rather than sentences, so
#: rewording the prose around them does not redden this while dropping one
#: does. Each is unique to the commit-graph paragraphs — the fixture guidance
#: story-047 wrote sits immediately above them and shares its wording with
#: nothing here.
THE_COMMIT_GRAPH_QUESTION = "same question of this repository's own commit graph"
THE_SANCTIONED_ROUTE = "sanctioned route"
THE_INSTRUMENT = "using the history as an instrument"
THE_MOVEMENT = "committed, renamed, squashed or rebased"
THE_INSTRUCTION_TO_BUILD = "When the history is an input, build one"
THE_CONSTRUCTED_REPOSITORY = "constructs its own repository and commits into it"

#: The idiom the guidance has to name rather than describe, as the identifiers
#: the suite actually provides.
THE_HISTORY_IDIOMS = ("target_root", "git init", "commit_setup")


def flattened(text: str) -> str:
    """One rendering with its line wrapping taken out.

    The template is wrapped to a column, so a phrase of the guidance is broken
    across lines at a position nothing about the guidance decides. A phrase
    searched for in the raw text would then be absent for a reason that has
    nothing to do with whether the guidance is there.
    """
    return " ".join(text.split())


@pytest.fixture
def rendered_tester_prompt(harness_root) -> str:
    """The tester's prompt as the harness renders it, not as the file holds it."""
    template = context_assembler.load_template(harness_root, TESTER_TEMPLATE)
    rendered = context_assembler.render(template, {})
    # The rendering really is a rendering: the template carries placeholders
    # here and the result carries none, so a phrase found below was found in
    # what a stage is handed rather than in the file it came from.
    assert "{{" in template
    assert "{{" not in rendered
    return rendered


def without_the_commit_graph_guidance(rendered: str) -> str:
    """The same rendering with the commit-graph paragraphs cut out of it.

    The control the cases below lean on is asserted rather than assumed: the
    cut is shorter, and still carries the rest of the prompt at both ends —
    including the fixture guidance story-047 wrote, which sits immediately
    above the cut and must survive it."""
    cut = (rendered[:rendered.index(COMMIT_GRAPH_GUIDANCE_START)]
           + rendered[rendered.index(COMMIT_GRAPH_GUIDANCE_END):])
    stripped, whole = flattened(cut), flattened(rendered)
    assert len(stripped) < len(whole)
    assert stripped.startswith(whole[:200])
    assert stripped.endswith(whole[-200:])
    assert "is the shipped artifact the subject of this assertion" in stripped
    return cut


def test_the_rendered_tester_prompt_asks_the_question_of_the_commit_graph(
    rendered_tester_prompt,
):
    """The question story-047 put to the shipped artifacts, put to the history
    the harness itself lives in — and the five helpers named, because guidance
    that names four leaves the fifth reading as though it were exempt."""
    prose = flattened(rendered_tester_prompt)

    assert THE_COMMIT_GRAPH_QUESTION in prose
    for resolver in HISTORY_RESOLVERS:
        assert resolver in prose, resolver
    assert THE_SANCTIONED_ROUTE in prose
    assert THE_INSTRUMENT in prose
    assert THE_MOVEMENT in prose


def test_the_rendered_tester_prompt_says_a_test_that_needs_a_history_builds_one(
    rendered_tester_prompt,
):
    """The instruction, and the existing idiom named rather than a principle
    described: a tester is pointed at the fixture that already builds a
    repository under a temporary directory, and at the helper that commits what
    a test adds afterwards."""
    prose = flattened(rendered_tester_prompt)

    assert THE_INSTRUCTION_TO_BUILD in prose
    assert THE_CONSTRUCTED_REPOSITORY in prose
    for idiom in THE_HISTORY_IDIOMS:
        assert idiom in prose, idiom


@pytest.mark.parametrize("phrase", [
    THE_COMMIT_GRAPH_QUESTION, THE_SANCTIONED_ROUTE, THE_INSTRUMENT,
    THE_MOVEMENT, THE_INSTRUCTION_TO_BUILD, THE_CONSTRUCTED_REPOSITORY,
    *THE_HISTORY_IDIOMS, *HISTORY_RESOLVERS,
])
def test_every_phrase_this_section_looks_for_is_absent_once_it_is_removed(
    rendered_tester_prompt, phrase,
):
    """The control for every positive check above, stated once.

    Each phrase is found in the rendering and not found in the same rendering
    with the commit-graph guidance cut out. Without this, a check that had
    drifted to a phrase the prompt happens to carry elsewhere would pass while
    asserting nothing about the guidance.
    """
    assert phrase in flattened(rendered_tester_prompt)
    assert phrase not in flattened(
        without_the_commit_graph_guidance(rendered_tester_prompt))


# --------------------------------------------------------------------------
# A control that plants a phrase and then finds it has found nothing
#
# Its own rule: it calls no scan above it, no scan above it calls it, and its
# vocabulary is expressible in none of theirs. What sets it apart from its
# neighbours is not a position in a list but its subject — they read where a
# comparison's baseline comes from, how a module or an instrument is built,
# where a file's historical text is read, what a control may *mutate*, what a
# module under tests/ is named for, which live artifacts a test may read, and
# how this repository's own history is resolved. This one is the first to read
# what an `assert` compares, and it is about a control whose whole subject is
# the test's own arithmetic.
#
# A test that asserts something is absent passes for two very different
# reasons: the thing really is absent, or the search has stopped looking. The
# tester's prompt already asks for a negative control beside every absence —
# break the thing deliberately, and show the same check notices. That
# instruction works, in the sense that controls get written. What nothing
# checked is whether a control that got written is capable of noticing
# anything, and several have shipped that were not: each planted a phrase into
# some text and then asserted that the planting happened.
#
# Adding a phrase to a value and then finding it, or deleting a phrase from a
# value and then not finding it, establishes that string concatenation and
# string replacement work. It says nothing about the check the control is
# vouching for, because that check was never run. Every one of them was green,
# and every assertion they stood beside was unvouched for as long as they
# stood.
#
# So this rule reports a narrow, unmistakable version of that: a local name
# bound to a plant — `<value> + <needle>`, or `<value>.replace(<needle>, ...)`
# — and an `assert` in the same function comparing that same needle against
# that same name, with `in` for the concatenation form and `not in` for the
# removal form. It reads what a test *does* rather than what it calls itself,
# so a control that never uses the word "control" is caught anyway, and so is
# one written by someone who has never heard the term.
#
# The clause that makes it a rule about controls rather than about string
# arithmetic is the last one: the pair is left alone when the planted name is
# handed to a call this module defines, or imports from outside the standard
# library, anywhere in that function. That is what separates a sound control
# from a vacuous one, and it is not an afterthought —
# `tests/test_mutation_controls.py` writes exactly this plant-and-assert pair
# and is sound, because the stripped source then goes back through the real
# check, and it must be left alone.
#
# What it does not cover, stated here because this is where a reader meets it:
#
#   * **an assertion about the interpreter or the standard library over a file
#     the test itself wrote.** `open(p, "w").write("")` and then
#     `pytest.raises(ValueError, int, p.read_text())` is the same defect by a
#     different route — nothing about the subject is exercised — and it is
#     deliberately outside this rule. Catching it mechanically means deciding
#     that every operand of an assertion traces back to a literal the test
#     constructed, and that does not come out cleanly over a suite this size:
#     the shapes that decide it are the ordinary ones a sound test also writes.
#   * **a plant and an assertion split across functions.** The pairing is
#     followed inside one function. A value planted in one function and
#     asserted in another — through a fixture, a helper, or a module-level
#     constant — is not seen.
#   * **a plant written any other way.** `%`, `.format(...)`, an f-string that
#     interpolates the needle into the whole value, `join`, `textwrap` and a
#     list built and joined afterwards all plant, and none of them is this
#     rule's shape. It reads two constructs, and says so. It reads them as the
#     assigned value of a plain assignment, so a plant added to a name already
#     bound — `planted += needle`, an annotated assignment, a chained one — is
#     outside the rule even though it is one of the two constructs, and that
#     leaves the two forms disagreeing about the same accumulate-in-a-loop
#     shape: `stripped = stripped.replace(needle, "")` in a loop is read,
#     because it is still an assignment whose assigned value is the plant,
#     while its concatenation twin `planted += needle` is not an assignment of
#     that shape at all and is not read. A plant the binding
#     computes something further from — appended and then stripped, or built
#     and then handed to a reading — is outside it for the same reason: the
#     name has to be bound to the plant, since a name bound to what some
#     reading said about the plant is the sound shape rather than the defect.
#   * **whether an assertion is meaningful.** No scan decides that, and this
#     one decides one mechanical question about one shape. The disclaimer this
#     module's own docstring opens with holds over this rule as over the seven
#     before it.
#
# And the same standing limit as everything mechanical here: it is not
# tamper-proof. An edit deleting this check alongside a genuinely forced repair
# is not caught, at any granularity.
# --------------------------------------------------------------------------


#: The method that removes a phrase from a value. One name, matched on the
#: attribute alone for the reason `PATH_WRITES` is: how the value it is called
#: on was spelled is not what the rule is about.
PLANT_BY_REMOVAL = "replace"


def _expressions_within(node: ast.AST) -> set[str]:
    """Every expression inside one, dumped, so needles can be compared.

    Sub-expressions rather than the operand whole, because a needle is as often
    interpolated into the plant as concatenated onto it: `SOURCE + f'{key}={x}'`
    plants `x`, and a comparison against the operand as written would miss it.
    """
    return {ast.dump(inner) for inner in ast.walk(node)
            if isinstance(inner, ast.expr)}


def _plant(value: ast.AST) -> tuple[type, set[str]] | None:
    """The plant a name is bound to, as an (operator, needle) pair, or None.

    The operator is the one an assertion has to use for the plant to be
    vouching for nothing: `in` after adding a phrase, `not in` after removing
    one. Any other comparison is asking something the plant did not decide.

    The value must *be* the plant rather than carry one somewhere inside it,
    which is what the rule says and is what keeps the sound shape out. A plant
    handed straight to a reading — `found = the_check(SOURCE + BREAK)` — binds
    the name to what that reading said, so the assertion below it is about the
    reading, and a scan that walked into the argument would report it.
    """
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        return ast.In, (_expressions_within(value.left)
                        | _expressions_within(value.right))
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) \
            and value.func.attr == PLANT_BY_REMOVAL and value.args:
        return ast.NotIn, _expressions_within(value.args[0])
    return None


def _module_callables(tree: ast.Module) -> set[str]:
    """What a call in this module can name that is neither local nor stdlib.

    Two sources, both stated in the source rather than inferred: the functions
    and classes this module defines at its top level, and the names it imports
    from a module outside the standard library. `sys.stdlib_module_names` is
    what decides the second, so `re.sub` and `Path.read_text` are not routes to
    a real check while `story_coordinator.load_state` and a helper defined
    beside the test are.
    """
    names = {node.name for node in tree.body
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                  ast.ClassDef))}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in sys.stdlib_module_names:
                    names.add(alias.asname or root)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if node.level or root not in sys.stdlib_module_names:
                for alias in node.names:
                    names.add(alias.asname or alias.name)
    return names


def _call_root(node: ast.AST) -> str | None:
    """The name a call is reached through: `f(...)` is `f`, `a.b.c(...)` is `a`."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _handed_to_a_real_check(function: ast.AST, name: str,
                            callables: set[str]) -> bool:
    """Whether the planted value reaches something other than the assertion.

    Handed as an argument — positionally, by keyword, or unpacked — to a call
    reached through a name this module defines or imported from outside the
    standard library. That is the sound control's shape: plant the break, put
    the planted value back through the reading the assertion vouches for, and
    watch that reading report it.
    """
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        root = _call_root(node.func)
        if root is None or root not in callables:
            continue
        for argument in list(node.args) + [kw.value for kw in node.keywords]:
            inner = (argument.value if isinstance(argument, ast.Starred)
                     else argument)
            if isinstance(inner, ast.Name) and inner.id == name:
                return True
    return False


def planted_assertions(source: str, module: str) -> list[Flag]:
    """Every plant-then-assert-the-plant pair in one module.

    A per-function pairing, and all of it is required: a name bound to a plant,
    an assertion comparing that plant's own needle against that name with the
    operator the plant already decided, and the planted value reaching no call
    that could be the check the control claims to be demonstrating.

    No exemption is applied, here or by any caller. There is nowhere under
    `tests/` where asserting the plant is the right answer, so there is nothing
    to exempt — the sound shape is the third clause rather than a named module.
    """
    flags = []
    tree = ast.parse(source)
    callables = _module_callables(tree)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        planted: dict[str, list[tuple[type, set[str]]]] = {}
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                    and isinstance(node.targets[0], ast.Name):
                plant = _plant(node.value)
                if plant is not None:
                    planted.setdefault(node.targets[0].id, []).append(plant)
        if not planted:
            continue
        for node in ast.walk(function):
            if not isinstance(node, ast.Assert):
                continue
            test = node.test
            if not isinstance(test, ast.Compare) or len(test.ops) != 1:
                continue
            operator = test.ops[0]
            if not isinstance(operator, (ast.In, ast.NotIn)):
                continue
            subject = test.comparators[0]
            if not isinstance(subject, ast.Name) or subject.id not in planted:
                continue
            needle = ast.dump(test.left)
            for kind, needles in planted[subject.id]:
                if not isinstance(operator, kind) or needle not in needles:
                    continue
                if _handed_to_a_real_check(function, subject.id, callables):
                    continue
                flags.append(Flag(
                    module=module, line=node.lineno,
                    reason=(f"{function.name} asserts the phrase it planted in "
                            f"{subject.id} against {subject.id} itself, and "
                            f"hands {subject.id} to no check; a control that "
                            f"finds what it planted has found nothing"),
                ))
                break
    return flags


def test_no_module_under_tests_asserts_the_phrase_it_planted():
    """The rule, run rather than inspected, over every module the glob finds.

    It compares against the empty set and names no register of known
    violations, because the story that added it repaired the three sites the
    suite carried.
    """
    flags = [
        flag
        for path in all_modules()
        for flag in planted_assertions(path.read_text(encoding="utf-8"),
                                       path.name)
    ]
    assert flags == [], "\n".join(str(flag) for flag in flags)


@pytest.mark.parametrize("planted", [
    pytest.param(
        "def probe():\n"
        "    planted = SOURCE + SENTENCE\n"
        "    assert SENTENCE in planted\n",
        id="the-concatenation-form"),
    pytest.param(
        "def probe(key):\n"
        "    value = CONFIG[key]\n"
        "    planted = SCRIPT + f'\\n{key}=\"{value}\"\\n'\n"
        "    assert value in planted\n",
        id="the-concatenation-form-with-the-needle-interpolated"),
    pytest.param(
        "def probe():\n"
        "    stripped = SOURCE.replace(SENTENCE, '')\n"
        "    assert SENTENCE not in stripped\n",
        id="the-removal-form"),
    pytest.param(
        "def probe(phrases):\n"
        "    stripped = said\n"
        "    for phrase in phrases:\n"
        "        stripped = stripped.replace(phrase, '')\n"
        "    for phrase in phrases:\n"
        "        assert phrase not in stripped\n",
        id="the-removal-form-written-as-a-loop"),
])
def test_the_planted_assertion_scan_reports_a_source_composed_for_it(planted):
    """Its reach demonstrated rather than asserted, on the same terms as the
    scans above: a scan with no reported source is indistinguishable from
    one that has stopped looking."""
    flags = planted_assertions(planted, "probe.py")
    assert len(flags) == 1, flags


def test_the_scan_leaves_a_plant_that_goes_back_through_a_real_check():
    """The clause that separates a sound control from a vacuous one, stated as
    a pair over one source.

    The same plant and the same assertion, differing only in whether the
    planted value is put back through the reading the control vouches for.
    With the call there the scan reports nothing; with it removed the scan
    reports the pair — so the silence is that clause deciding rather than the
    scan having stopped seeing this shape.
    """
    sound = (
        "def the_real_check(text):\n"
        "    assert SENTENCE in text\n"
        "def probe():\n"
        "    stripped = SOURCE.replace(SENTENCE, '')\n"
        "    assert SENTENCE not in stripped\n"
        "    with pytest.raises(AssertionError):\n"
        "        the_real_check(stripped)\n"
    )
    assert planted_assertions(sound, "probe.py") == []

    without_the_check = sound.replace(
        "    with pytest.raises(AssertionError):\n"
        "        the_real_check(stripped)\n", "")
    assert len(planted_assertions(without_the_check, "probe.py")) == 1
