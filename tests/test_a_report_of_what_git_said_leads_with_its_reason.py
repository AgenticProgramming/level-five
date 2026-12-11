"""Validation for #594: a report of what git said leads with git's reason.

Wherever the harness reports what git said about a command that did not
succeed, it puts git's reason first and keeps the report to one line. On
Windows git prints line-ending warnings ahead of the reason, so a report that
kept git's own order led with the warning and left the reason on a line of its
own in a run's log. `orchestration/git_words.py` states the rule once, and this
module holds it in two ways.

  * **the rule itself, by unit tests.** The reason -- what git, or a hook it
    ran, wrote that git does not mark as a warning or as advice -- comes
    first; the lines git marks as warnings follow; the lines it marks as
    advice are left out; the report is one line, or the same lines in the
    same order for a caller listing problems one per line; the ordinary
    output is read where the error output holds no reason; a git that said
    nothing gets the caller's own fallback; and a command captured as bytes is
    read as one captured as text is. The finished commands are built here, as
    `subprocess` hands them back, so each case is one git can produce without
    a git having to be made to produce it.

  * **no second copy of the rule.** A source scan finds every read, under
    `orchestration/`, `scripts/` and `hooks/` outside the rule's own module,
    of a command's error output: the attribute a finished command carries it
    in, read as an attribute or by name through `getattr`; the second of the
    pair `communicate()` returns, unpacked or taken by its index; and a file
    the command was told to write it to, read back through the file or
    through the path it was opened at. Each read is classified here, with its
    reason, as one of two kinds: a read of a command that is not git, or a
    read that only builds the finished command and hands it back whole to a
    caller or to the rule -- and a read of that second kind is held to being
    in a definition that hands back a finished command carrying the error
    output. A read the scan finds that is not classified reddens this, and so
    does a classification naming a read the scan no longer finds. Each route
    is shown against a planted module, beside one that reads git's words
    through the rule, and the rule's own module read as if it were any other
    is shown reported, so its exemption is what keeps it from being reported
    rather than a scan that sees nothing.

The process's own error stream, `sys.stderr`, is where the harness writes and
not what a command said, and is not a read of one.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

import git_words
from test_each_os_difference_is_decided_in_the_platform_layer import (
    HARNESS_ROOT,
    shipped_modules,
)
from test_no_test_bounds_the_machine import _reached

#: Lines a hook wrote to refuse a commit: tokens no harness message carries,
#: so finding them in a report is finding what git relayed.
HOOK_SAID = "zzz-the-hook-refused-this-commit"
HOOK_ALSO_SAID = "zzz-and-said-a-second-line"

#: A line-ending warning in the form Git for Windows prints ahead of a
#: refusal, marked as git marks a warning.
CONVERSION_WARNING = (f"{git_words.WARNING} in the working copy of 'a.txt', "
                      "LF will be replaced by CRLF the next time Git touches it")

#: Advice in the form git prints after a refused push.
ADVICE = f"{git_words.ADVICE} Updates were rejected; try pulling first."

#: What a caller says where git said nothing, in a test's own words.
FALLBACK = "zzz-the-callers-own-fallback"


def finished(*, stderr="", stdout="", returncode=1) -> subprocess.CompletedProcess:
    """A command that did not succeed, as `subprocess` hands one back."""
    return subprocess.CompletedProcess(["git", "commit"], returncode,
                                       stdout=stdout, stderr=stderr)


def lines(*said: str) -> str:
    return "".join(f"{line}\n" for line in said)


# ==========================================================================
# The rule
# ==========================================================================


def test_the_reason_comes_first_and_the_warnings_follow_it():
    """Git's own order puts the warning first; the report puts it last."""
    refused = finished(stderr=lines(CONVERSION_WARNING, HOOK_SAID))

    assert git_words.said_lines(refused) == [HOOK_SAID, CONVERSION_WARNING]
    assert git_words.said(refused, FALLBACK) == f"{HOOK_SAID} {CONVERSION_WARNING}"


def test_the_reasons_lines_keep_git_s_order_and_every_warning_is_kept():
    refused = finished(stderr=lines(CONVERSION_WARNING, HOOK_SAID,
                                    CONVERSION_WARNING, HOOK_ALSO_SAID))

    assert git_words.said_lines(refused) == [
        HOOK_SAID, HOOK_ALSO_SAID, CONVERSION_WARNING, CONVERSION_WARNING]


def test_advice_is_left_out():
    """The advice is gone and the reason it followed is kept, so what is left
    out is the advice rather than everything after the reason."""
    refused = finished(stderr=lines(HOOK_SAID, ADVICE, ADVICE))

    assert git_words.said_lines(refused) == [HOOK_SAID]
    assert ADVICE not in git_words.said(refused, FALLBACK)
    assert git_words.said(finished(stderr=lines(ADVICE, HOOK_SAID)), FALLBACK) \
        == HOOK_SAID


def test_the_report_is_one_line():
    refused = finished(stderr=lines(CONVERSION_WARNING, HOOK_SAID, HOOK_ALSO_SAID))

    said = git_words.said(refused, FALLBACK)

    assert said.splitlines() == [said]
    assert said == " ".join(git_words.said_lines(refused))


def test_the_ordinary_output_is_read_where_the_error_output_holds_no_reason():
    """A commit with nothing to commit says why on its ordinary output alone,
    and a warning on the error output still follows that reason."""
    nothing = "zzz-nothing-to-commit-on-the-ordinary-output"

    assert git_words.said(finished(stdout=lines(nothing)), FALLBACK) == nothing
    assert git_words.said_lines(
        finished(stderr=lines(CONVERSION_WARNING), stdout=lines(nothing))) == [
        nothing, CONVERSION_WARNING]


def test_a_git_that_said_nothing_gets_the_callers_fallback():
    """Nothing at all, blank lines only, or advice alone: each is a git that
    gave no reason, and the caller's own words name what failed."""
    for silent in (finished(), finished(stderr="\n  \n", stdout="\n"),
                   finished(stderr=lines(ADVICE))):
        assert git_words.said_lines(silent) == []
        assert git_words.said(silent, FALLBACK) == FALLBACK


def test_a_command_captured_as_bytes_is_read_as_one_captured_as_text():
    """Line endings included: a Windows git ends its lines with CRLF."""
    text = finished(stderr=lines(CONVERSION_WARNING, HOOK_SAID))
    as_bytes = finished(
        stderr=f"{CONVERSION_WARNING}\r\n{HOOK_SAID}\r\n".encode("utf-8"),
        stdout=b"")

    assert git_words.said_lines(as_bytes) == git_words.said_lines(text)
    assert git_words.said(as_bytes, FALLBACK) == git_words.said(text, FALLBACK)


def test_a_line_is_marked_only_as_git_spells_its_marks():
    """A hook writing its own `WARNING:` is giving its reason, not a warning
    git added, so it leads the report rather than following it."""
    hook_shouting = f"{git_words.WARNING.upper()} {HOOK_SAID}"
    refused = finished(stderr=lines(CONVERSION_WARNING, hook_shouting))

    assert git_words.said_lines(refused) == [hook_shouting, CONVERSION_WARNING]


def test_the_rule_takes_anything_carrying_a_commands_outputs():
    """The finished command is taken whole, whatever its class: anything
    carrying the outputs and the status, as `_RemoteOutcome` does."""
    class Outcome:
        stderr = lines(CONVERSION_WARNING, HOOK_SAID)
        stdout = ""
        returncode = 1

    assert git_words.said(Outcome(), FALLBACK) == f"{HOOK_SAID} {CONVERSION_WARNING}"


# ==========================================================================
# No second copy: every other read of a command's error output is of a
# command that is not git
# ==========================================================================

#: The attribute a finished command carries its error output in.
ERROR_OUTPUT = "stderr"

#: The process's own streams, which carry the same name and are where the
#: harness writes rather than what a command said.
PROCESS_STREAMS = "sys"


def _enclosing(tree: ast.Module) -> dict[int, str]:
    """Each node's enclosing definitions, as one dotted name, by node id."""
    owners: dict[int, str] = {}

    def visit(node: ast.AST, owner: str) -> None:
        for child in ast.iter_child_nodes(node):
            named = owner
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef,
                                  ast.ClassDef)):
                named = f"{owner}.{child.name}" if owner else child.name
            owners[id(child)] = named
            visit(child, named)

    visit(tree, "")
    return owners


def _is_named_read(node: ast.AST) -> bool:
    """`getattr(x, "stderr")`, which reads the attribute by name."""
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "getattr" and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == ERROR_OUTPUT)


#: The method that waits on a started command and hands back the pair of its
#: outputs, the error output second.
PAIR = "communicate"
ERROR_OUTPUT_IN_THE_PAIR = 1

#: The calls that open a file a command can be told to write its error output
#: to, by the name each is called by however it is qualified.
FILE_OPENERS = frozenset({"open", "TemporaryFile", "NamedTemporaryFile",
                          "SpooledTemporaryFile", "fdopen"})

#: The calls on a file, or on the path it was opened at, that read it back.
FILE_READS = frozenset({"read", "readline", "readlines", "read_text",
                        "read_bytes"})


def _called(call: ast.Call) -> str:
    """The name a call is made by, however it is qualified."""
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _is_pair_read(node: ast.AST) -> bool:
    """The error output taken from the pair `communicate()` returns: the pair
    unpacked with its second named, or the pair indexed for its second."""
    def is_pair(value: ast.AST) -> bool:
        return (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                and value.func.attr == PAIR)

    if isinstance(node, ast.Assign) and is_pair(node.value):
        return any(
            isinstance(target, (ast.Tuple, ast.List))
            and len(target.elts) > ERROR_OUTPUT_IN_THE_PAIR
            and isinstance(target.elts[ERROR_OUTPUT_IN_THE_PAIR], ast.Name)
            and target.elts[ERROR_OUTPUT_IN_THE_PAIR].id != "_"
            for target in node.targets)
    return (isinstance(node, ast.Subscript) and is_pair(node.value)
            and isinstance(node.slice, ast.Constant)
            and node.slice.value == ERROR_OUTPUT_IN_THE_PAIR)


def _scopes(tree: ast.Module) -> list[list[ast.AST]]:
    """The nodes of each definition in `tree`, nested ones included, and the
    module's own top-level nodes outside every definition, as one list each,
    so a name a file is bound to is followed within the code that binds it."""
    scopes = [list(ast.walk(node)) for node in ast.walk(tree)
              if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    top: list[ast.AST] = []
    pending = [node for node in tree.body
               if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                        ast.ClassDef))]
    while pending:
        node = pending.pop()
        top.append(node)
        pending += [child for child in ast.iter_child_nodes(node)
                    if not isinstance(child, (ast.FunctionDef,
                                              ast.AsyncFunctionDef, ast.ClassDef))]
    return [*scopes, top]


def _file_reads(nodes: list[ast.AST]) -> list[ast.Call]:
    """Every read, among `nodes`, of a file a command was told to write its
    error output to, through the file or through the path it was opened at.

    The file is a name bound to a file an opener made -- by `with ... as` or
    by assignment -- and handed to a call as its `stderr`. A read is a read
    call on that name or on the path the file was opened at, or the name or
    the path handed to any other call, which is how a helper reads it back.
    """
    opened: dict[str, str] = {}
    for node in nodes:
        pairs = []
        if isinstance(node, (ast.With, ast.AsyncWith)):
            pairs = [(item.context_expr, item.optional_vars) for item in node.items]
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            pairs = [(node.value, node.targets[0])]
        for value, target in pairs:
            if (isinstance(value, ast.Call) and _called(value) in FILE_OPENERS
                    and isinstance(target, ast.Name)):
                path = value.args[0] if value.args else None
                opened[target.id] = path.id if isinstance(path, ast.Name) else ""
    told = {keyword.value.id for node in nodes if isinstance(node, ast.Call)
            for keyword in node.keywords
            if keyword.arg == ERROR_OUTPUT and isinstance(keyword.value, ast.Name)
            and keyword.value.id in opened}
    names = told | {opened[name] for name in told if opened[name]}
    reads = []
    for node in nodes:
        if not isinstance(node, ast.Call) or _called(node) in FILE_OPENERS:
            continue
        func = node.func
        read_call = (isinstance(func, ast.Attribute) and func.attr in FILE_READS
                     and isinstance(func.value, ast.Name) and func.value.id in names)
        handed_on = any(isinstance(argument, ast.Name) and argument.id in names
                        for argument in node.args)
        if read_call or handed_on:
            reads.append(node)
    return reads


def error_output_reads(source: str) -> list[tuple[str, str]]:
    """Every read of a command's error output in `source`, each as the
    definition it is in and the code it is: the attribute a finished command
    carries it in, read as an attribute or by name; the pair `communicate()`
    returns, taken for its second; and a file the command was told to write
    it to, read back.

    The process's own error stream is left out however the module reached
    `sys` -- imported under another name or bound to one -- by the resolver
    the machine-load scan reads its modules through.
    """
    tree = ast.parse(source)
    streams, _ = _reached(tree, PROCESS_STREAMS, set())
    owners = _enclosing(tree)
    found = []
    for node in ast.walk(tree):
        attribute = (isinstance(node, ast.Attribute) and node.attr == ERROR_OUTPUT
                     and isinstance(node.ctx, ast.Load)
                     and not (isinstance(node.value, ast.Name)
                              and node.value.id in streams))
        if attribute or _is_named_read(node) or _is_pair_read(node):
            found.append((owners.get(id(node), ""), ast.unparse(node)))
    for nodes in _scopes(tree):
        for node in _file_reads(nodes):
            read = (owners.get(id(node), ""), ast.unparse(node))
            if read not in found:
                found.append(read)
    return found


#: The rule's own module, which reads git's words for every other module.
RULE_MODULE = Path(git_words.__file__).resolve().relative_to(HARNESS_ROOT).as_posix()

#: What the scan finds a module doing, in the words a report about it uses.
SCANNED_FOR = "reads a command's error output outside the rule"


def scan_problems(modules: dict[str, str], classified, rule: str) -> list[str]:
    """What stops `classified` from covering exactly the reads of a command's
    error output in `modules`, every module but `rule` read, and anything the
    scan could not read.

    `modules` maps each module's repository-relative path to its source, and
    `classified` maps each classified read, as its module, its definition and
    its code, to the reason it is not a read of git's words. Parameters, so
    the scan the shipped source is held to is the one run over planted ones.
    """
    if not modules:
        return ["there is no module to read"]
    problems, found = [], set()
    for name, source in sorted(modules.items()):
        if name == rule:
            continue
        try:
            reads = error_output_reads(source)
        except (SyntaxError, ValueError) as error:
            problems.append(f"{name} could not be parsed: {error}")
            continue
        found |= {(name, owner, code) for owner, code in reads}
    for read in sorted(found - set(classified)):
        problems.append(f"{read[0]} {SCANNED_FOR}, in {read[1] or 'the module'}, "
                        f"and it is not classified: {read[2]}")
    for read in sorted(set(classified) - found):
        problems.append(f"{read[0]} is classified for {read[2]} in {read[1]}, "
                        "and that read is gone")
    return problems


def shipped_sources() -> dict[str, str]:
    return {path.relative_to(HARNESS_ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in shipped_modules()}


#: Every read of a command's error output outside the rule's module, and why
#: it is not a read of git's words, in one of two kinds. Declared rather than
#: inferred, so a module that starts reading a command's error output is one
#: whose reason a person had to write down -- and one reading git's that way
#: is one the rule missed.
#:
#: The first kind: a read of a command that is not git.
NOT_GIT = {
    ("orchestration/story_coordinator.py", "run_clean_clone", "result.stderr"):
        "the suite's output in the clean-clone check, kept whole as the run's "
        "evidence: the command is the target's test command, not git",
    # story-313: the suite's streams are read as they come, so a run can be
    # watched while its suite goes.
    ("orchestration/story_coordinator.py", "_run_suite", "process.stderr"):
        "the suite's error output as the suite prints it, kept whole for the "
        "check and copied to the run's directory: the command is the target's "
        "test command, not git",
    ("orchestration/story_coordinator.py", "_take_census", "result.stderr"):
        "the census command's output, whose tail says why a census failed: "
        "the command is the target's census command, not git",
    ("orchestration/directory_link.py", "_make_junction", "completed.stderr"):
        "the platform's answer to a junction it was asked to make: the command "
        "is Windows' own `mklink`, not git",
    ("orchestration/command_transport.py", "CommandTransport.file", "run.stderr"):
        "the outbox's filing command's error output, whose tail says why a "
        "filing was refused or deferred: the command is the target's tracker "
        "command, not git",
    ("orchestration/filed_query.py", "run_bounded", "run.stderr"):
        "the filed query's error output, whose tail a non-zero exit carries: "
        "the command is the target's tracker command, not git",
    ("orchestration/item_update.py", "invoke", "run.stderr"):
        "the item-update or suite-pass command's error output, whose tail a "
        "non-zero exit carries: the command is the target's tracker command, "
        "not git",
    ("orchestration/suite_pass.py", "runner_version", "run.stderr"):
        "the runner's answer to being asked its version, which some runners "
        "write on their error output: the command is the target's test "
        "runner, not git",
    # story-290: the shared launch of a configured tracker command, and the
    # GitHub adapter's calls of gh, read the error output of commands that are
    # never git.
    ("orchestration/tracker.py", "run_command", "run.stderr"):
        "a configured tracker command's error output, handed back whole in the "
        "outcome each of its callers reads in its own terms: the command is the "
        "target's tracker command, not git",
    ("orchestration/github_tracker.py", "run_gh", "run.stderr"):
        "gh's error output, decoded and handed back whole in the answer to one "
        "gh call: the command is gh, not git",
    ("orchestration/tracker_jobs.py", "said", "result.stderr"):
        "the bounded tail of what a tracker adapter's tool said, which every "
        "failure of an adapter job carries, or of what ssh said when asked "
        "which server a push address's host stands for, which a failed pass "
        "carries beside the tool's: the command is gh, glab or ssh, not git",
    ("orchestration/tracker_jobs.py", "said_or_printed", "result.stderr"):
        "whether a tracker adapter's tool said anything on its error stream, "
        "before falling back to what it printed, for a failure to carry: the "
        "command is gh or glab, not git",
    ("orchestration/gitlab_tracker.py", "run_glab", "run.stderr"):
        "glab's error output, decoded and handed back whole in the answer to one "
        "glab call: the command is glab, not git",
    # story-295: the one start of ssh, asked which server a push address's
    # host stands for.
    ("orchestration/tracker_jobs.py", "run_ssh", "run.stderr"):
        "ssh's error output, decoded and handed back whole in the answer to one "
        "ssh -G call, for a failed pass to say why ssh gave no answer: the "
        "command is ssh, not git",
    ("orchestration/github_tracker.py", "_sync", "created.stderr"):
        "gh's answer to an issue create, searched for the new issue's address "
        "beside its standard output: the command is gh, not git",
    ("scripts/l5-tracker", "main", "answer.stderr"):
        "what the adapter's lookup or pass job said, passed through to this "
        "command's own error stream as the deleted script's jobs said it: the "
        "job runs gh, not git",
    # story-301: the answers of the adapter jobs that close a merged story's
    # brief and say what a tracker still needs.
    ("orchestration/brief_close.py", "_closed", "answer.stderr"):
        "what the adapter's close job said, whose tail a refused close or an "
        "unreadable state carries: the job runs gh or glab, not git",
    ("orchestration/target_init.py", "setup_report", "answer.stderr"):
        "what the adapter's setup job said, whose tail the one line l5-init "
        "prints for a setup job that failed carries: the job runs gh or glab, "
        "not git",
    # story-307: the answer of the adapter job that reads an item's column for
    # l5-reconcile.
    ("orchestration/reconcile.py", "read_status", "outcome.stderr"):
        "what the adapter's status job said, whose tail a read that could not "
        "be made carries: the job runs gh or glab, not git",
}

#: The second kind: a read that only builds the finished command and hands it
#: back whole, to a caller or to the rule, deciding nothing from what the
#: command said.
FINISHED_COMMAND = {
    # story-298: a limited read of the error output keeps its last bytes, so
    # the read names the end it is taken from.
    ("orchestration/process_tree.py", "run_bounded",
     "_read_back(err, stderr_limit, from_end=True)"):
        "the bounded run's read of the anonymous file its command's error "
        "output was kept in, its end where the caller named a limit, handed "
        "back in the run it returns to the caller that ran the command",
    ("orchestration/git_process.py", "bounded", "run.stderr"):
        "git's error output carried into the answer to a remote command, "
        "which `_bounded_remote` copies into the outcome `_remote_detail` "
        "hands whole to the rule",
}

CLASSIFICATION = {**NOT_GIT, **FINISHED_COMMAND}


def test_every_read_of_a_commands_error_output_outside_the_rule_is_classified():
    """The rule over the shipped source, in both directions. Every classified
    read is one the scan must find, so a scan that had stopped seeing reads
    would redden this rather than pass it."""
    assert CLASSIFICATION
    assert scan_problems(shipped_sources(), CLASSIFICATION, RULE_MODULE) == []


#: A module reading git's words through the rule, and writing to the
#: process's own error stream by each spelling the scan leaves out.
THROUGH_THE_RULE = """\
import subprocess
import sys
import sys as streams

import git_words

errors = sys


def commit(root):
    result = subprocess.run(["git", "-C", root, "commit"], capture_output=True,
                            text=True)
    if result.returncode != 0:
        print(git_words.said(result, "git commit failed"), file=sys.stderr)
        streams.stderr.write("\\n")
        errors.stderr.flush()
"""

#: A module reading git's error output itself, by each route the scan reads.
PLANTED_READS = {
    "an attribute read":
        "import subprocess\n\n\ndef commit(root):\n"
        "    result = subprocess.run(['git', '-C', root, 'commit'],\n"
        "                            capture_output=True, text=True)\n"
        "    return result.stderr.strip()\n",
    "a read by name":
        "import subprocess\n\n\ndef commit(root):\n"
        "    result = subprocess.run(['git', '-C', root, 'commit'],\n"
        "                            capture_output=True, text=True)\n"
        "    return getattr(result, 'stderr')\n",
    "a read at the module's top level":
        "import subprocess\n\n"
        "said = subprocess.run(['git', 'status'], capture_output=True).stderr\n",
    "the pair communicate() returns, unpacked":
        "import subprocess\n\n\ndef commit(root):\n"
        "    process = subprocess.Popen(['git', '-C', root, 'commit'],\n"
        "                               stdout=subprocess.PIPE,\n"
        "                               stderr=subprocess.PIPE, text=True)\n"
        "    _, said = process.communicate()\n"
        "    return said.strip()\n",
    "the pair communicate() returns, indexed":
        "import subprocess\n\n\ndef commit(root):\n"
        "    process = subprocess.Popen(['git', '-C', root, 'commit'],\n"
        "                               stdout=subprocess.PIPE,\n"
        "                               stderr=subprocess.PIPE, text=True)\n"
        "    return process.communicate()[1].strip()\n",
    "a file the command was told to write it to":
        "import subprocess\nimport tempfile\n\n\ndef commit(root):\n"
        "    with tempfile.TemporaryFile() as err:\n"
        "        subprocess.run(['git', '-C', root, 'commit'], stderr=err)\n"
        "        err.seek(0)\n"
        "        return err.read().decode()\n",
    "a file read back by a helper":
        "import subprocess\nimport tempfile\n\n\ndef commit(root):\n"
        "    err = tempfile.TemporaryFile()\n"
        "    subprocess.run(['git', '-C', root, 'commit'], stderr=err)\n"
        "    return read_back(err)\n",
    "the path that file was opened at":
        "import subprocess\nfrom pathlib import Path\n\n\n"
        "def commit(root, scratch):\n"
        "    path = Path(scratch) / 'stderr'\n"
        "    with open(path, 'w') as err:\n"
        "        subprocess.run(['git', '-C', root, 'commit'], stderr=err)\n"
        "    return path.read_text()\n",
}

PLANTED = "orchestration/planted.py"
BESIDE_IT = "orchestration/through_the_rule.py"


@pytest.mark.parametrize("route", sorted(PLANTED_READS))
def test_the_scan_reports_a_read_that_is_not_classified(route):
    """The control for the shipped source, one route at a time: the planted
    read is reported, and the module beside it, which reads git's words
    through the rule and writes to the process's own error stream, is not.
    Classified, the planted read is reported no longer."""
    modules = {PLANTED: PLANTED_READS[route], BESIDE_IT: THROUGH_THE_RULE}

    problems = scan_problems(modules, {}, RULE_MODULE)
    assert len(problems) == 1, problems
    assert problems[0].startswith(f"{PLANTED} {SCANNED_FOR}"), problems
    found = error_output_reads(PLANTED_READS[route])
    assert scan_problems(modules, {(PLANTED, owner, code): "planted"
                                   for owner, code in found}, RULE_MODULE) == []


def hands_back_a_finished_command(source: str, owner: str) -> bool:
    """Whether the definition `owner` in `source` hands back a finished
    command carrying the error output: a return of a call that is given it by
    name, which is what a read of the second kind builds."""
    tree = ast.parse(source)
    owners = _enclosing(tree)
    return any(
        isinstance(node, ast.Return) and isinstance(node.value, ast.Call)
        and owners.get(id(node)) == owner
        and any(keyword.arg == ERROR_OUTPUT for keyword in node.value.keywords)
        for node in ast.walk(tree))


@pytest.mark.parametrize("read", sorted(FINISHED_COMMAND),
                         ids=lambda read: f"{read[0]}::{read[1]}")
def test_a_read_that_builds_the_finished_command_is_in_a_definition_handing_it_back(
        read):
    module, owner, _code = read
    source = (HARNESS_ROOT / module).read_text(encoding="utf-8")

    assert hands_back_a_finished_command(source, owner), read


#: A definition reading a command's error output and deciding from it, rather
#: than handing the finished command back: a read the second kind does not
#: cover, beside the same read handed back whole.
DECIDES_FROM_IT = """\
import subprocess


def rejected(root):
    run = subprocess.run(["git", "-C", root, "push"], capture_output=True)
    return b"rejected" in run.stderr


def pushed(root):
    run = subprocess.run(["git", "-C", root, "push"], capture_output=True)
    return subprocess.CompletedProcess(run.args, run.returncode,
                                       stdout=run.stdout, stderr=run.stderr)
"""


def test_a_definition_that_decides_from_what_the_command_said_is_not_handing_it_back():
    """The control for the check above: a definition reading the error output
    and returning a decision is not one handing back a finished command, and
    the same read in a definition that does hand one back is."""
    assert not hands_back_a_finished_command(DECIDES_FROM_IT, "rejected")
    assert hands_back_a_finished_command(DECIDES_FROM_IT, "pushed")


def test_the_scan_reports_a_classification_whose_read_is_gone():
    """The control for the other direction: a read classified in a module
    that reads git's words only through the rule."""
    classified = {(BESIDE_IT, "commit", "result.stderr"): "retired"}

    assert scan_problems({BESIDE_IT: THROUGH_THE_RULE}, classified, RULE_MODULE) == [
        f"{BESIDE_IT} is classified for result.stderr in commit, "
        "and that read is gone"]


def test_the_rules_own_module_is_exempt_by_being_the_rule_and_nothing_else():
    """The rule's own source, read as if it were any other module, is
    reported: its exemption is what keeps it from being reported, and the
    scan does see what it reads."""
    source = Path(git_words.__file__).read_text(encoding="utf-8")

    assert scan_problems({RULE_MODULE: source}, {}, RULE_MODULE) == []
    assert scan_problems({PLANTED: source}, {}, RULE_MODULE) != []


def test_the_scan_fails_naming_a_module_it_cannot_parse():
    problems = scan_problems({PLANTED: "def broken(:\n",
                              BESIDE_IT: THROUGH_THE_RULE}, {}, RULE_MODULE)
    assert len(problems) == 1, problems
    assert problems[0].startswith(f"{PLANTED} could not be parsed: "), problems


def test_the_scan_fails_finding_no_module_to_read():
    assert scan_problems({}, {}, RULE_MODULE) == ["there is no module to read"]
