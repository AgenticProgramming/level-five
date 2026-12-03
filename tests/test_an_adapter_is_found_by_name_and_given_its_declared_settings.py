"""The adapter convention, held against an adapter of this module's own.

A configuration block names its adapter; the adapter is found by that name
among the ones the caller says the harness ships, and is given its settings
read against its own declaration: an absent setting at its default, an
undeclared one refused naming it and listing those declared, a value of the
wrong kind refused naming the setting and the value. The adapter declared
here is no tracker and runs nothing, which is what shows the convention can
carry an adapter of another family, and the convention's module is shown to
load none of the tracker's modules.
"""
import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

import adapters

ORCHESTRATION = Path(adapters.__file__).resolve().parent

#: An adapter declaring one setting of each kind the convention knows.
FIXTURE = adapters.Adapter(
    name="zzz-greeter",
    settings=(
        adapters.Setting("greeting", adapters.TEXT, "hello"),
        adapters.Setting("names", adapters.TEXT_LIST, ("ann",)),
        adapters.Setting("attempts", adapters.POSITIVE_INTEGER, 2),
        adapters.Setting("pause", adapters.NON_NEGATIVE_NUMBER, 0.5),
    ),
)

#: A second shipped adapter, declaring nothing, so a lookup has a choice.
OTHER = adapters.Adapter(name="zzz-silent", settings=())

#: What this module says the harness ships, by name.
SHIPPED = {FIXTURE.name: lambda: FIXTURE, OTHER.name: lambda: OTHER}

#: Values each kind reads, in the shapes the configuration reader hands them
#: over, beside what each reads as.
READS = {
    adapters.TEXT: [("hi", "hi"), ([], "")],
    adapters.TEXT_LIST: [(["a", "b"], ("a", "b")), ([], ())],
    adapters.POSITIVE_INTEGER: [("3", 3), (" 1 ", 1)],
    adapters.NON_NEGATIVE_NUMBER: [("0", 0.0), ("2.5", 2.5)],
}

#: Values no setting of each kind may hold.
WRONG = {
    adapters.TEXT: [["a"]],
    adapters.TEXT_LIST: ["a"],
    adapters.POSITIVE_INTEGER: ["0", "x", "-1", "1.5"],
    adapters.NON_NEGATIVE_NUMBER: ["-1", "nan", "inf", "x"],
}


def block(**settings) -> dict:
    """A block naming the fixture adapter with `settings` beside it."""
    return {adapters.ADAPTER_KEY: FIXTURE.name, **settings}


def setting_of(kind: str) -> adapters.Setting:
    return next(one for one in FIXTURE.settings if one.kind == kind)


def test_a_block_naming_an_adapter_finds_it_with_every_setting_at_its_default():
    chosen, problems = adapters.read_block(block(), SHIPPED)
    assert problems == []
    assert chosen.adapter is FIXTURE
    assert chosen.settings == FIXTURE.defaults()
    # The control that the name decides which adapter is found.
    other, _ = adapters.read_block({adapters.ADAPTER_KEY: OTHER.name}, SHIPPED)
    assert other.adapter is OTHER


@pytest.mark.parametrize("kind", adapters.KINDS)
def test_a_setting_given_is_read_by_its_kind_in_place_of_its_default(kind):
    named = setting_of(kind).name
    for value, read in READS[kind]:
        chosen, problems = adapters.read_block(block(**{named: value}), SHIPPED)
        assert problems == [], (value, problems)
        assert chosen.settings == {**FIXTURE.defaults(), named: read}


def test_an_undeclared_setting_is_refused_naming_it_and_listing_those_declared():
    chosen, problems = adapters.read_block(block(zzz_unheard_of="x"), SHIPPED)
    assert chosen is None
    assert len(problems) == 1, problems
    assert "zzz_unheard_of" in problems[0]
    for name in FIXTURE.declared():
        assert name in problems[0], (name, problems[0])


@pytest.mark.parametrize("kind", adapters.KINDS)
def test_a_value_of_the_wrong_kind_is_refused_naming_the_setting_and_the_value(kind):
    declared = setting_of(kind)
    for value in WRONG[kind]:
        chosen, problems = adapters.read_block(block(**{declared.name: value}), SHIPPED)
        assert chosen is None, value
        assert len(problems) == 1, problems
        assert declared.name in problems[0]
        assert repr(value) in problems[0], problems[0]
        assert declared.kind in problems[0], problems[0]


#: An adapter whose two numbers each declare the most it can use, one with a
#: reason and one without.
BOUNDED = adapters.Adapter(
    name="zzz-bounded",
    settings=(
        adapters.Setting("batch", adapters.POSITIVE_INTEGER, 4, maximum=10,
                         maximum_reason="the service answers ten at a time"),
        adapters.Setting("wait", adapters.NON_NEGATIVE_NUMBER, 1.0, maximum=2.5),
    ),
)

#: Each bounded setting, a value just above its maximum, and its maximum, as
#: the configuration reader hands values over.
ABOVE_AND_AT = [
    pytest.param(BOUNDED.settings[0], str(int(BOUNDED.settings[0].maximum) + 1),
                 str(int(BOUNDED.settings[0].maximum)), id="whole-number"),
    pytest.param(BOUNDED.settings[1], str(BOUNDED.settings[1].maximum + 0.5),
                 str(BOUNDED.settings[1].maximum), id="number"),
]


@pytest.mark.parametrize("declared,above,at", ABOVE_AND_AT)
def test_a_number_above_the_most_its_setting_declares_is_refused_naming_it(
        declared, above, at):
    """story-290: a numeric setting may declare the most the adapter can use.

    A value above it is refused as a value of the wrong kind is: one problem,
    naming the setting, the value and the maximum, with the declared reason
    where there is one. The control is the value at the maximum, which reads,
    so the refusal is the bound's rather than one made of any value given.
    """
    shipped = {BOUNDED.name: lambda: BOUNDED}

    chosen, problems = adapters.read_block(
        {adapters.ADAPTER_KEY: BOUNDED.name, declared.name: above}, shipped)

    assert chosen is None
    assert len(problems) == 1, problems
    assert declared.name in problems[0], problems[0]
    assert repr(above) in problems[0], problems[0]
    assert str(declared.maximum) in problems[0].replace(repr(above), ""), problems[0]
    assert declared.maximum_reason in problems[0], problems[0]

    read, problems = adapters.read_block(
        {adapters.ADAPTER_KEY: BOUNDED.name, declared.name: at}, shipped)
    assert problems == [], problems
    assert read.settings[declared.name] == declared.maximum


def test_a_number_declaring_no_maximum_takes_any_value_of_its_kind():
    """The bound is the declaration's and not the kind's: the fixture above
    declares none for its whole number, which reads a value far past any
    maximum the bounded adapter declares."""
    named = setting_of(adapters.POSITIVE_INTEGER)
    assert named.maximum is None
    far = str(int(max(one.maximum for one in BOUNDED.settings)) * 1000)

    chosen, problems = adapters.read_block(block(**{named.name: far}), SHIPPED)

    assert problems == [], problems
    assert chosen.settings[named.name] == int(far)


def test_every_problem_a_block_carries_is_reported_together():
    wrong = setting_of(adapters.POSITIVE_INTEGER).name
    _, problems = adapters.read_block(
        block(zzz_first="x", zzz_second="y", **{wrong: "0"}), SHIPPED)
    assert len(problems) == 3, problems


def test_an_unknown_adapter_is_refused_listing_those_shipped():
    chosen, problems = adapters.read_block({adapters.ADAPTER_KEY: "zzz-nowhere"},
                                           SHIPPED)
    assert chosen is None
    assert len(problems) == 1, problems
    assert "zzz-nowhere" in problems[0]
    for name in SHIPPED:
        assert name in problems[0], (name, problems[0])


@pytest.mark.parametrize("named", [{}, {adapters.ADAPTER_KEY: ""},
                                   {adapters.ADAPTER_KEY: []}],
                         ids=["no key", "empty text", "empty list"])
def test_a_block_naming_no_adapter_is_refused(named):
    chosen, problems = adapters.read_block(named, SHIPPED)
    assert chosen is None
    assert len(problems) == 1, problems
    assert adapters.ADAPTER_KEY in problems[0]
    for name in SHIPPED:
        assert name in problems[0], (name, problems[0])


@pytest.mark.parametrize("value", [FIXTURE.name, [FIXTURE.name]],
                         ids=["text", "list"])
def test_a_block_that_is_not_a_mapping_is_refused(value):
    chosen, problems = adapters.read_block(value, SHIPPED)
    assert chosen is None
    assert len(problems) == 1, problems
    assert repr(value) in problems[0]


# --------------------------------------------------------------------------
# The convention knows nothing about trackers
# --------------------------------------------------------------------------


def imported(path: Path) -> set[str]:
    """The top-level names of every module `path`'s source imports."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


#: The tracker seam and every harness module that imports it.
TRACKER_MODULES = {"tracker"} | {path.stem for path in ORCHESTRATION.glob("*.py")
                                 if "tracker" in imported(path)}

#: A child that imports one harness module and prints every module loaded.
LOADED = ("import json, sys; sys.path.insert(0, sys.argv[1]); "
          "__import__(sys.argv[2]); print(json.dumps(sorted(sys.modules)))")


def loaded_by(module: str) -> set[str]:
    """Every module a fresh interpreter has loaded once it imports `module`."""
    done = subprocess.run([sys.executable, "-c", LOADED, str(ORCHESTRATION), module],
                          capture_output=True, text=True, check=True)
    return set(json.loads(done.stdout))


def test_the_convention_loads_none_of_the_trackers_modules():
    assert not loaded_by(adapters.__name__) & TRACKER_MODULES
    # The control: the same reading of a module that files through the
    # tracker finds the seam loaded, so an empty answer above is a fact
    # about the convention rather than a reading that sees nothing.
    assert "tracker" in loaded_by("outbox_sweep") & TRACKER_MODULES
