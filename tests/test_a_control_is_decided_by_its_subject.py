"""Independent validation for story-206: a negative control that cannot fail
is reported by a check rather than left to a rule.

A test that asserts something is absent passes for two very different reasons:
the thing really is absent, or the test has stopped looking. The story adds a
mechanical rule for one narrow version of the second — a test that plants a
phrase into a value and then asserts that same phrase against that same value,
without ever handing the result to the check it claims to be demonstrating —
and repairs the sites in this suite that the rule reports.

What this module holds of that rule:

  * each form of the plant the story names — a phrase added and found, and a
    phrase cut and not found, each written more than one way — is reported;
  * the clause that separates a sound control from a vacuous one turns on a
    call into something this repository wrote, shown as a pair differing only
    in which module the call is reached through, the vacuous half of which the
    scan reports;
  * the rule names no register of known violations, and a planted control is
    reported whatever module it is said to belong to.

The sources planted here are written for this file and are spelled differently
from the ones planted beside the scan itself, so a scan narrowed to the shapes
its author wrote goes red here. Every claim about what the scan reports is made
by calling the scan.
"""
import ast
from pathlib import Path

import pytest

from test_baseline_honesty import Flag, planted_assertions

REPO_ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__)

#: The module the story delivers the rule into, and the rule's name, written
#: here rather than read off anything — a rule that moved house fails this file.
THE_RULES_MODULE = "tests/test_baseline_honesty.py"
THE_NEW_SCAN = "planted_assertions"

#: A module holding a sound control of exactly the written shape the rule
#: reports, and so a name a register of tolerated modules would be the first to
#: carry.
THE_SOUND_CONTROL = "tests/test_mutation_controls.py"

def the_rules_module() -> str:
    return (REPO_ROOT / THE_RULES_MODULE).read_text(encoding="utf-8")


def flags_for(source: str, module: str = "test_a_probe.py") -> list[Flag]:
    """The scan, called. Every claim in this file about what it reports goes
    through here or through the scan directly."""
    return planted_assertions(source, module)


# --------------------------------------------------------------------------
# The sources planted here
#
# One control, written several ways: each is the defect the rule exists for,
# in a spelling a real control reaches for.
# --------------------------------------------------------------------------


#: A phrase added to a value, and that phrase found in it.
ADDED_AND_FOUND = (
    "def a_control(shipped):\n"
    "    doctored = shipped + THE_RETIRED_LINE\n"
    "    assert THE_RETIRED_LINE in doctored\n"
)

#: The needle interpolated into the added part rather than concatenated whole,
#: which is how a control that plants a key and a value usually reads.
INTERPOLATED_AND_FOUND = (
    "def a_control(key, value):\n"
    "    doctored = TEMPLATE + f'  {key}: {value}\\n'\n"
    "    assert key in doctored\n"
)

#: The needle reached through a subscript on both sides, which is how a
#: parametrized control over a table of files usually reads.
SUBSCRIPTED_AND_FOUND = (
    "def a_control(relative):\n"
    "    doctored = SOURCES[relative] + RETIRED[relative]\n"
    "    assert RETIRED[relative] in doctored\n"
)

#: A phrase taken out of a value, and that phrase not found in it.
CUT_AND_NOT_FOUND = (
    "def a_control(prose):\n"
    "    cut = prose.replace(THE_RULE, '')\n"
    "    assert THE_RULE not in cut\n"
)

#: The same removal bounded to one occurrence, which is the spelling a control
#: over a document stating a rule once reaches for.
CUT_ONCE_AND_NOT_FOUND = (
    "def a_control(prose):\n"
    "    cut = prose.replace(THE_RULE, '', 1)\n"
    "    assert THE_RULE not in cut\n"
)

PLANTED_CONTROLS = {
    "a-phrase-added-and-found": ADDED_AND_FOUND,
    "a-needle-interpolated-into-the-added-part": INTERPOLATED_AND_FOUND,
    "a-needle-reached-through-a-subscript": SUBSCRIPTED_AND_FOUND,
    "a-phrase-cut-and-not-found": CUT_AND_NOT_FOUND,
    "a-phrase-cut-once-and-not-found": CUT_ONCE_AND_NOT_FOUND,
}

# --------------------------------------------------------------------------
# The scan, held to the shape the story says it delivers
# --------------------------------------------------------------------------


@pytest.mark.parametrize("planted", list(PLANTED_CONTROLS),
                         ids=list(PLANTED_CONTROLS))
def test_each_form_of_the_plant_is_reported(planted):
    """Both forms the story names, each written more than one way: a phrase
    added and found, and a phrase cut and not found. Demonstrated by calling
    the scan, since a scan with no reported source is indistinguishable from
    one that has stopped looking."""
    flags = flags_for(PLANTED_CONTROLS[planted])
    assert len(flags) == 1, flags


# --------------------------------------------------------------------------
# The clause that separates a sound control from a vacuous one
#
# It is the only part of the rule that decides anything about a *control* as
# opposed to about string arithmetic, so it is not asserted by one source. It
# is shown as a pair over sources composed here, turning on whether the call is
# to something this repository wrote rather than to something the standard
# library provides.
# --------------------------------------------------------------------------


def test_the_clause_turns_on_a_call_this_repository_wrote_not_on_any_call():
    """Where the boundary of "a real check" is, stated as a pair that differs
    only in which module the call is reached through.

    A call into the standard library is not the check a control vouches for —
    a search re-run over the cut text says what the removal said — so the pair
    is still reported. A call into something this repository imports is, so it
    is not. Without both halves, a clause satisfied by any call at all and a
    clause satisfied by none would look the same from here.
    """
    into_the_standard_library = (
        "import re\n"
        "def a_control(prose):\n"
        "    cut = prose.replace(THE_RULE, '')\n"
        "    assert THE_RULE not in cut\n"
        "    assert re.search(THE_RULE, cut) is None\n"
    )
    assert len(flags_for(into_the_standard_library)) == 1

    into_this_repository = into_the_standard_library.replace(
        "import re\n", "import story_coordinator\n").replace(
        "    assert re.search(THE_RULE, cut) is None\n",
        "    assert story_coordinator.load_state(cut) is None\n")
    assert flags_for(into_this_repository) == []


# --------------------------------------------------------------------------
# No register of known violations
# --------------------------------------------------------------------------


def register_constants(source: str) -> set[str]:
    """Every module-level constant naming modules a rule excuses or tolerates."""
    return {node.targets[0].id
            for node in ast.parse(source).body
            if isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and (node.targets[0].id.endswith("EXEMPT_MODULES")
                 or "KNOWN" in node.targets[0].id)}


def test_the_new_rule_names_no_register_of_known_violations():
    """The absence, read three ways: no register exists for this rule, the
    scan's body tests no module name against one, and a planted control is
    reported whatever module it is said to belong to — including the names the
    rules above excuse."""
    source = the_rules_module()
    assert not [name for name in register_constants(source)
                if "PLANT" in name or "CONTROL" in name]

    scan = next(node for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef)
                and node.name == THE_NEW_SCAN)
    mentioned = {inner.id for inner in ast.walk(scan) if isinstance(inner, ast.Name)}
    assert not [name for name in mentioned if name.endswith("EXEMPT_MODULES")
                or "KNOWN" in name]

    for module in ("conftest.py", Path(THE_SOUND_CONTROL).name,
                   Path(THE_RULES_MODULE).name, THIS_FILE.name):
        assert len(flags_for(ADDED_AND_FOUND, module)) == 1, module
