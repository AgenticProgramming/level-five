"""A text setting an adapter declares with choices takes those and no other.

The adapter convention lets a text setting declare the only values it takes.
A value outside them is refused when the configuration is read, as a value of
the wrong kind is: one problem, naming the setting, the value and every
choice, and no adapter chosen. Each choice reads as itself, and an absent
setting takes its declared default. A text setting declaring no choices takes
any text, so the refusal is the declaration's and not the kind's.

The adapter declared here is this module's own, no tracker and running
nothing, so the convention is what is held rather than any adapter the
harness ships; that the GitLab adapter's own settings with choices are
refused outside them is held in
`tests/test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system.py`.
"""
from __future__ import annotations

import pytest

import adapters

#: An adapter declaring one text setting with choices and one without.
CHOOSING = adapters.Adapter(
    name="zzz-chooser",
    settings=(
        adapters.Setting("flavour", adapters.TEXT, "zzz-plain",
                         choices=("zzz-plain", "zzz-spiced", "zzz-smoked")),
        adapters.Setting("note", adapters.TEXT, "zzz-anything"),
    ),
)
SHIPPED = {CHOOSING.name: lambda: CHOOSING}
(WITH_CHOICES,) = [one for one in CHOOSING.settings if one.choices]
(WITHOUT_CHOICES,) = [one for one in CHOOSING.settings if not one.choices]

#: Values no choice of `WITH_CHOICES` is: another word, a choice in another
#: letter case, a choice with a space beside it, and nothing at all.
OUTSIDE = ["zzz-sweet", WITH_CHOICES.choices[1].upper(), f" {WITH_CHOICES.choices[1]}", ""]


def block(**settings) -> dict:
    return {adapters.ADAPTER_KEY: CHOOSING.name, **settings}


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_value_outside_a_settings_choices_is_refused_naming_it_and_every_choice(value):
    chosen, problems = adapters.read_block(block(**{WITH_CHOICES.name: value}), SHIPPED)

    assert chosen is None
    assert len(problems) == 1, problems
    assert WITH_CHOICES.name in problems[0], problems[0]
    assert repr(value) in problems[0], problems[0]
    named = problems[0].replace(repr(value), "")
    for choice in WITH_CHOICES.choices:
        assert choice in named, (choice, problems[0])


@pytest.mark.parametrize("choice", WITH_CHOICES.choices)
def test_each_choice_reads_as_itself(choice):
    """The control for the refusal above: a value among the choices reads."""
    chosen, problems = adapters.read_block(block(**{WITH_CHOICES.name: choice}), SHIPPED)

    assert problems == [], problems
    assert chosen.settings == {**CHOOSING.defaults(), WITH_CHOICES.name: choice}


def test_a_setting_with_choices_left_out_takes_its_declared_default():
    chosen, problems = adapters.read_block(block(), SHIPPED)

    assert problems == [], problems
    assert chosen.settings[WITH_CHOICES.name] == WITH_CHOICES.default


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_text_setting_declaring_no_choices_takes_any_text(value):
    """The refusal is the declaration's: the same values, given to a text
    setting that declares no choices, read as themselves."""
    chosen, problems = adapters.read_block(block(**{WITHOUT_CHOICES.name: value}), SHIPPED)

    assert problems == [], problems
    assert chosen.settings[WITHOUT_CHOICES.name] == value


def test_a_value_of_the_wrong_kind_is_refused_as_before_choices_or_none():
    """A list given to a text setting is refused as not text, whether or not
    the setting declares choices."""
    for declared in CHOOSING.settings:
        chosen, problems = adapters.read_block(
            block(**{declared.name: ["zzz-a", "zzz-b"]}), SHIPPED)
        assert chosen is None, declared.name
        assert len(problems) == 1, problems
        assert declared.name in problems[0] and declared.kind in problems[0], problems[0]


def test_a_value_outside_the_choices_is_reported_beside_every_other_problem():
    _, problems = adapters.read_block(
        block(**{WITH_CHOICES.name: "zzz-sweet", "zzz_unheard_of": "x"}), SHIPPED)

    assert len(problems) == 2, problems
