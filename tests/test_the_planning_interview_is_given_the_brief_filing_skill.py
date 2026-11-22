"""Independent validation for story-239's launch: the planning interview is
started carrying the brief-filing skill, and the workflow-selection turn is
not.

story-239 has the planner file each gap its plan leaves as a brief of its own,
during the interview, through the skill an assist session files a brief with.
An instruction to do that is worth nothing unless the session can reach the
skill and the entry point the skill runs, in whatever target it is planning
for. So `scripts/l5-plan` starts the interview the way `scripts/l5-assist`
starts its session: with the harness's plugin directory, and with the harness
root in the variable the skill reads. Both launchers take the directory and the
variable's name from one definition in `orchestration/harness_config.py`.

Written from the acceptance criteria rather than from the implementation, at
two altitudes:

  * **the launch.** A real `l5-plan` session is driven through a terminal
    against the mirrored harness, with the stub `claude` that
    `tests/test_workflow_proposal.py` installs on PATH, and both invocations
    are read off the stub's log: the argument list each was given and the
    value of the variable each inherited. The interview is asked whether it
    was handed the plugin directory the definition gives for the harness the
    script ran from, whether that directory holds the skill that runs the
    entry point, and whether the variable holds that harness's root, where
    the entry point sits. The workflow-selection turn is asked whether it was
    handed either. The session, the probe and the readings of an invocation
    are `tests/test_planning_declares_how_hard_it_thinks.py`'s, imported
    rather than rebuilt; the plugin directory is read from its definition and
    the skill from the module that resolves it, rather than named here.
  * **the definition.** Neither launcher writes the directory's name or the
    variable's name as a value of its own, and the variable's name is written
    as a value in exactly one module of the harness's source.

Every absence here carries a demonstration that the same reading reports the
violation it exists to catch:

  * "the workflow-selection turn is handed neither" sits beside the interview
    of the same session, where the same readings find both;
  * "the interview is handed both" sits beside a probe copy of the script that
    launches the interview without them, where the same readings find neither
    while every other argument of the interview is still the one expected, so
    the probe took the two and nothing else;
  * "a value the developer's own environment carries does not reach the
    interview" sits beside the workflow-selection turn of the same session,
    which inherits that value untouched;
  * "neither launcher writes either name" sits beside the same scan over a
    launcher's source with a second spelling planted in it, and beside the
    same spelling in a docstring, which is prose about the value rather than a
    definition of it and is not reported.

The variable is taken out of this process's own environment before a session
is run, wherever what an invocation inherited is the question: the suite may
itself be run from a session that carries it, and then a turn would inherit
it from the shell rather than from anything `l5-plan` did.

Nothing here invokes a model and nothing here reads this repository's history.
"""
from __future__ import annotations

import ast
import shutil
from pathlib import Path

import pytest

import brief_filing
import conftest
import harness_config
import story_coordinator
import test_the_assist_agent_files_a_brief as filing
from test_planning_declares_how_hard_it_thinks import (  # noqa: F401 - probe
    PLUGIN_ARGUMENT,                                     # is a fixture these
    SCRIPTS_DIR,                                         # cases request
    SCRIPT_NAME,
    THE_CEILING,
    THE_CLASSIFYING_LEVEL,
    a_session,
    arguments_of,
    classifying_arguments,
    interview_arguments,
    plugin_dir_for,
    probe,
    prompt_of,
    session_id_of,
)
from test_stage_tool_grants import _non_docstring_string_constants
from test_workflow_proposal import (  # noqa: F401 - fixtures these cases request
    planning,
    planning_harness,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The variable the shipped skills read the harness root from, and the name the
#: plugin directory has beneath a harness root, each read from its one
#: definition rather than written here.
VARIABLE = harness_config.HARNESS_ROOT_VARIABLE
PLUGIN_DIR_NAME = harness_config.PLUGIN_DIR_NAME

#: The two launchers that start a session at the developer's terminal, by
#: the names the modules driving each already declare.
ASSIST_LAUNCHER = filing.ASSIST_LAUNCHER
PLANNING_LAUNCHER = SCRIPT_NAME

#: Where the entry point the skill runs sits beneath a harness root, derived
#: from the module rather than spelled, so a harness copied whole is asked for
#: its own copy at the same place.
ENTRY_POINT_UNDER_A_ROOT = Path(brief_filing.__file__).resolve().relative_to(
    HARNESS_ROOT)

#: What the stub writes for a variable it inherited no value for.
NOT_INHERITED = None

#: A value standing for a harness root some other session set in the
#: developer's environment: not a path any harness here lives at.
A_ROOT_NO_LAUNCHER_HERE_WROTE = "a harness root no launcher here wrote"


# --------------------------------------------------------------------------
# Readings of one invocation, as the stub logged it
# --------------------------------------------------------------------------


def plugin_dirs_handed(invocation: dict) -> list[str]:
    """Every directory the invocation was handed with the plugin flag, in the
    order it was handed them; empty where it was handed the flag not at all.

    A list rather than the first one, so a launch that passed the flag twice is
    seen as passing it twice rather than read as the first."""
    argv = invocation["argv"]
    return [argv[index + 1] for index, argument in enumerate(argv[:-1])
            if argument == PLUGIN_ARGUMENT]


def root_inherited(invocation: dict) -> str | None:
    """The value of the variable the invocation inherited, as the shared stub
    session records it, or None where it inherited none."""
    return invocation["harness_root"]


def harness_of(session) -> Path:
    """The root of the harness the session's script ran from, resolved as the
    script resolves its own location."""
    return session.script.resolve().parents[1]


def filing_skills_under(directory: Path) -> list[Path]:
    """The skills beneath `directory` that run the brief-filing entry point,
    recognised as the assist module recognises the shipped one: by naming
    the entry point."""
    return sorted(path for path in directory.rglob("SKILL.md")
                  if filing.ENTRY_POINT in path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# The sessions
# --------------------------------------------------------------------------


@pytest.fixture
def the_variable_unset(monkeypatch):
    """This process's environment without the variable, for the length of one
    test, so what an invocation inherited is what l5-plan gave it."""
    monkeypatch.delenv(VARIABLE, raising=False)


@pytest.fixture
def carrying_the_plugin(planning_harness) -> Path:
    """The mirrored harness with the shipped plugin directory copied to where
    the definition places it beneath that harness.

    The mirror copies the scripts and the orchestration and nothing else, so
    without this the directory the interview is handed would be a path with
    nothing at it, and "the session can reach the skill" could not be asked.
    """
    shutil.copytree(harness_config.plugin_dir(HARNESS_ROOT),
                    harness_config.plugin_dir(planning_harness),
                    dirs_exist_ok=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    return planning_harness


@pytest.fixture
def session(the_variable_unset, planning, carrying_the_plugin):
    """One `l5-plan` run with no workflow named, so that both invocations
    happen, against the script this repository ships."""
    return a_session(planning, carrying_the_plugin)


def launched_without_the_skill(source: str) -> str:
    """`source` with the interview launched as it was before story-239: the
    plugin flag and the directory after it taken out of the argument list that
    carries the flag, and that call's own environment taken away, so the
    session inherits this process's environment untouched.

    Found through the parsed source, as the one call whose argument list holds
    the flag, rather than by a line number; and refused unless exactly one call
    holds it and that call names its environment, so a launch rewritten into
    some other shape reddens the probe rather than leaving a copy that still
    carries both. Each part is taken out with the whole lines it occupies,
    which is how the script lays its argument lists out.
    """
    carrying = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and node.args
                and isinstance(node.args[0], ast.List)):
            continue
        elements = node.args[0].elts
        flags = [index for index, element in enumerate(elements)
                 if isinstance(element, ast.Constant)
                 and element.value == PLUGIN_ARGUMENT]
        if flags:
            carrying.append((node, elements, flags))
    assert len(carrying) == 1, "not exactly one call is handed the plugin flag"
    call, elements, flags = carrying[0]
    assert len(flags) == 1, "the interview is handed the plugin flag twice"
    flag, directory = elements[flags[0]], elements[flags[0] + 1]
    environments = [keyword for keyword in call.keywords if keyword.arg == "env"]
    assert len(environments) == 1, "the interview names no environment of its own"
    environment = environments[0]

    dropped = (set(range(flag.lineno, directory.end_lineno + 1))
               | set(range(environment.lineno, environment.end_lineno + 1)))
    lines = source.splitlines(keepends=True)
    without = "".join(line for number, line in enumerate(lines, start=1)
                      if number not in dropped)
    ast.parse(without)
    return without


# ==========================================================================
# The interview is handed the skill
# ==========================================================================


def test_the_interview_is_handed_the_plugin_directory_its_harness_defines(
        session):
    """The interview is handed exactly one plugin directory, and it is the one
    the definition gives for the harness the script ran from — the mirror's,
    not this repository's, because each launcher resolves its harness from its
    own location. That directory holds the skill that runs the entry point,
    the one the assist module resolves as the shipped brief-filing skill, so
    the session started there can reach it."""
    assert session.status == 0, session.output
    handed = plugin_dirs_handed(session.interview)
    assert handed == [plugin_dir_for(session.script)]
    assert handed[0] != str(harness_config.plugin_dir(HARNESS_ROOT))

    skills = filing_skills_under(Path(handed[0]))
    assert len(skills) == 1, skills
    assert filing.frontmatter(skills[0].read_text(encoding="utf-8"))["name"] \
        == filing.SKILL_NAME


def test_the_interview_inherits_its_harness_root_in_the_variable_the_skill_reads(
        session):
    """The interview inherits the root of the harness the script ran from, in
    the variable the shipped skill runs the entry point through, and the entry
    point sits beneath that root where the skill looks for it."""
    root = root_inherited(session.interview)
    assert root == str(harness_of(session))
    assert (Path(root) / ENTRY_POINT_UNDER_A_ROOT).is_file()

    skill = filing.SKILL_PATH.read_text(encoding="utf-8")
    assert f"${VARIABLE}/{ENTRY_POINT_UNDER_A_ROOT.as_posix()}" in skill


def test_the_workflow_selection_turn_is_handed_neither(session):
    """The short classifying turn is headless and files nothing, so it is
    handed no plugin directory and inherits no harness root. The control is
    the interview of the same session, read by the same two readings, which
    find both — so the absence here is the turn being started without them
    rather than readings that cannot see either. That the turn's whole
    argument list is otherwise what it was is
    `tests/test_planning_declares_how_hard_it_thinks.py`'s equality."""
    assert plugin_dirs_handed(session.classifying) == []
    assert root_inherited(session.classifying) is NOT_INHERITED

    assert plugin_dirs_handed(session.interview) != []
    assert root_inherited(session.interview) is not NOT_INHERITED


def test_a_root_the_developers_environment_carries_does_not_reach_the_interview(
        monkeypatch, planning, carrying_the_plugin):
    """A developer may run l5-plan from inside a session some other harness
    started, whose root is already in the variable. The interview inherits
    this harness's root whatever the environment carried, and the classifying
    turn — which l5-plan gives nothing — inherits the developer's value
    untouched, which is the control that the value really was in the
    environment the script ran in."""
    monkeypatch.setenv(VARIABLE, A_ROOT_NO_LAUNCHER_HERE_WROTE)
    carried = a_session(planning, carrying_the_plugin)

    assert root_inherited(carried.interview) == str(harness_of(carried))
    assert root_inherited(carried.classifying) == A_ROOT_NO_LAUNCHER_HERE_WROTE


def test_the_same_readings_report_an_interview_launched_without_the_skill(
        the_variable_unset, probe):
    """The control for both interview assertions above: the whole session run
    again against a copy of the script whose interview is launched without
    the plugin flag and without an environment of its own. The same readings
    find no plugin directory and no inherited root at the interview, while its
    argument list is otherwise exactly the one expected and the classifying
    turn is unchanged — so the probe took those two things and nothing else,
    and the readings are what tell a launch carrying them from one that does
    not."""
    without = probe(launched_without_the_skill, name="no-skill")

    assert plugin_dirs_handed(without.interview) == []
    assert root_inherited(without.interview) is NOT_INHERITED

    expected = interview_arguments(
        without.interview_mode, THE_CEILING, prompt_of(without.interview),
        plugin_dir=plugin_dir_for(without.script),
        session_id=session_id_of(without.interview))
    at = expected.index(PLUGIN_ARGUMENT)
    del expected[at:at + 2]
    assert arguments_of(without.interview) == expected
    assert arguments_of(without.classifying) == classifying_arguments(
        without.classifying_mode, THE_CLASSIFYING_LEVEL,
        prompt_of(without.classifying))


# ==========================================================================
# One definition, read by both launchers
# ==========================================================================


def names_written_in(source: str) -> list[str]:
    """The string values in `source` that write out either name rather than
    reading it from harness_config: any carrying the variable's name, and any
    path holding the plugin directory's name as a segment of its own. A
    docstring is prose about a value rather than a definition of it, so it is
    not read; neither is a comment, which the parser never sees."""
    return [value for value in _non_docstring_string_constants(source)
            if VARIABLE in value or PLUGIN_DIR_NAME in value.split("/")]


def launcher_source(name: str) -> str:
    return (HARNESS_ROOT / SCRIPTS_DIR / name).read_text(encoding="utf-8")


def harness_sources() -> dict[str, str]:
    """Every module of the harness's own source, by its path beneath the
    harness: the orchestration package and the entry points beside it."""
    orchestration = Path(harness_config.__file__).resolve().parent
    found = {path: path.read_text(encoding="utf-8")
             for path in sorted(orchestration.glob("*.py"))}
    found.update({path: path.read_text(encoding="utf-8")
                  for path in sorted((HARNESS_ROOT / SCRIPTS_DIR).iterdir())
                  if path.is_file()})
    return {path.relative_to(HARNESS_ROOT).as_posix(): text
            for path, text in found.items()}


@pytest.mark.parametrize("launcher", [ASSIST_LAUNCHER, PLANNING_LAUNCHER])
def test_neither_launcher_writes_the_directory_or_the_variable_of_its_own(
        launcher):
    """Each reads both names from harness_config, so moving either is an edit
    in one place that both sessions follow. Its control is the test below."""
    assert names_written_in(launcher_source(launcher)) == []


def test_that_scan_reports_a_second_spelling_and_leaves_a_docstring_alone():
    """The control for the absence above. A launcher's source with either name
    written into it as a value, the way l5-assist wrote both before this
    story, is reported; the same words in a docstring are not, because they
    say what a value is rather than defining it."""
    shipped = launcher_source(ASSIST_LAUNCHER) + "\n"
    for planted in (f"HARNESS_ROOT_VARIABLE = {VARIABLE!r}\n",
                    f"PLUGIN_DIR = HARNESS_ROOT / {PLUGIN_DIR_NAME!r}\n",
                    f"PLUGIN_DIR = f\"{{HARNESS_ROOT}}/{PLUGIN_DIR_NAME}\"\n"):
        assert names_written_in(shipped + planted) != [], planted

    described = (f"def described():\n"
                 f"    \"\"\"Reads {VARIABLE} and the {PLUGIN_DIR_NAME}/ "
                 f"directory.\"\"\"\n")
    assert names_written_in(shipped + described) == []


def test_the_variables_name_is_written_as_a_value_in_one_module_alone():
    """Across the orchestration package and the entry points beside it, the
    variable's name is written as a value only where harness_config defines
    it. The same scan reports both names in that module, which is the control
    that it sees each: a module writing either is reported by it."""
    writing = [path for path, text in harness_sources().items()
               if any(VARIABLE in value for value in names_written_in(text))]
    defining = Path(harness_config.__file__).resolve().relative_to(
        HARNESS_ROOT).as_posix()
    assert writing == [defining]

    defined = names_written_in(harness_sources()[defining])
    assert VARIABLE in defined
    assert PLUGIN_DIR_NAME in defined


def test_the_assist_session_is_bound_to_the_same_definition():
    """l5-assist's two names resolve to the definition, applied to its own
    harness root, and the directory that gives for this repository is the one
    the shipped brief-filing skill sits in — which is what the assist session
    was started with before this story, and what the interview is now started
    with for the harness its script runs from."""
    assist = conftest.load_script(ASSIST_LAUNCHER,
                                  name="l5_assist_for_the_one_definition")
    assert Path(assist.PLUGIN_DIR) == harness_config.plugin_dir(
        assist.HARNESS_ROOT)
    assert assist.HARNESS_ROOT_VARIABLE == VARIABLE
    assert harness_config.plugin_dir(HARNESS_ROOT) in filing.SKILL_PATH.parents
    assert Path(assist.PLUGIN_DIR) == filing.PLUGIN_DIR
