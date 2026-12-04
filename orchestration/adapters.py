"""The adapter convention: how a built-in adapter is declared, found and set up.

An adapter is a part of the harness that carries out work against an outside
service on the harness's behalf — the GitHub and GitLab tracker adapters are
built in, and the runtime adapters `.harness/docs/model-accounts.md` plans are
meant to follow the same convention. This module is the generic part, and it
knows nothing about trackers:

- **Declared by a block.** A configuration block names its adapter with
  `adapter: <name>` and carries that adapter's settings beside it.
- **Found by name.** The name is looked up among the adapters the caller says
  the harness ships; an unknown name is refused, listing the ones shipped.
- **Given its settings through its own declaration.** Each adapter declares
  every setting it reads — its name, its kind and its default. The block is
  read against that declaration: a setting the adapter does not declare is
  refused naming it and listing those declared, a value of the wrong kind is
  refused naming the setting and the value, a value outside a text setting's
  declared choices is refused naming the setting, the value and the choices,
  and an absent setting takes its default. A setting's name and default are
  therefore stated once, in the declaration, and a test reads them from there.
- **Tested against a fake.** An adapter reaches its service through one seam
  the suite can replace; that seam is the adapter's own, and this module
  says only that there is one.

Configuration values arrive as `harness_config.load_config` produces them:
text, or a list of text. Nothing here coerces anything else, and nothing here
raises: every problem comes back as a sentence a caller may refuse on.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Mapping

#: The key a block names its adapter under.
ADAPTER_KEY = "adapter"

#: The kinds a setting may be declared as.
TEXT = "text"
TEXT_LIST = "list of text"
POSITIVE_INTEGER = "positive whole number"
NON_NEGATIVE_NUMBER = "non-negative number"
KINDS = (TEXT, TEXT_LIST, POSITIVE_INTEGER, NON_NEGATIVE_NUMBER)


@dataclass(frozen=True)
class Setting:
    """One setting an adapter declares: its name, kind and default.

    A number may also declare `maximum`, the most the adapter can use, with
    `maximum_reason` saying why; a value above it is refused like a value of
    the wrong kind, naming the setting, the value and the maximum. A text
    setting may declare `choices`, the only values it takes; a value outside
    them is refused the same way, naming the setting, the value and the
    choices.
    """

    name: str
    kind: str
    default: object
    description: str = ""
    maximum: float | None = None
    maximum_reason: str = ""
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Adapter:
    """A shipped adapter: its name, its declared settings and what runs it.

    `runner` is whatever carries the adapter's work out; this module never
    calls it, so its shape is the adapter's family's business.
    """

    name: str
    settings: tuple[Setting, ...]
    runner: object = None

    def declared(self) -> tuple[str, ...]:
        """The names of the settings this adapter declares, in declared order."""
        return tuple(setting.name for setting in self.settings)

    def defaults(self) -> dict:
        """Every declared setting at its default."""
        return {setting.name: setting.default for setting in self.settings}


@dataclass(frozen=True)
class Chosen:
    """An adapter a block named, with its settings read against its declaration."""

    adapter: Adapter
    settings: dict = field(default_factory=dict)


def read_value(setting: Setting, value) -> tuple[object, str]:
    """`value` read as `setting`'s kind, or the reason it cannot be.

    Returns `(read, problem)`; `problem` is empty where the value was read.
    """
    shown = repr(value)
    if setting.kind == TEXT:
        if value == []:
            value = ""
        if not isinstance(value, str):
            return None, f"{setting.name}: {shown} is not text"
        if setting.choices and value not in setting.choices:
            return None, (f"{setting.name}: {value!r} is not one of its choices: "
                          f"{', '.join(setting.choices)}")
        return value, ""
    if setting.kind == TEXT_LIST:
        if isinstance(value, list) and all(isinstance(one, str) for one in value):
            return tuple(value), ""
        return None, f"{setting.name}: {shown} is not a list of text"
    if setting.kind == POSITIVE_INTEGER:
        if isinstance(value, bool):
            return None, f"{setting.name}: {shown} is not a positive whole number"
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            number = 0
        if number <= 0:
            return None, f"{setting.name}: {shown} is not a positive whole number"
        return number, _above_maximum(setting, number, shown)
    if setting.kind == NON_NEGATIVE_NUMBER:
        if isinstance(value, bool):
            return None, f"{setting.name}: {shown} is not a non-negative number"
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError):
            number = -1.0
        if not math.isfinite(number) or number < 0:
            return None, f"{setting.name}: {shown} is not a non-negative number"
        return number, _above_maximum(setting, number, shown)
    return None, f"{setting.name}: declares a kind ({setting.kind!r}) the convention does not know"


def _above_maximum(setting: Setting, number: float, shown: str) -> str:
    """Why `number` is more than `setting` can use, or empty where it is not."""
    if setting.maximum is None or number <= setting.maximum:
        return ""
    most = setting.maximum
    if isinstance(most, float) and most.is_integer():
        most = int(most)
    reason = f": {setting.maximum_reason}" if setting.maximum_reason else ""
    return f"{setting.name}: {shown} is more than {most}, the most it can be{reason}"


def read_settings(adapter: Adapter, block: Mapping) -> tuple[dict | None, list[str]]:
    """Every declared setting, read from `block` or taken at its default.

    Returns `(settings, problems)`. A key `block` carries that the adapter does
    not declare is a problem naming it and listing those declared; a value of
    the wrong kind is a problem naming the setting and the value. Where there
    is any problem, `settings` is None.
    """
    problems: list[str] = []
    declared = {setting.name: setting for setting in adapter.settings}
    settings = adapter.defaults()
    for name, value in block.items():
        if name == ADAPTER_KEY:
            continue
        setting = declared.get(name)
        if setting is None:
            problems.append(
                f"{name!r} is not a setting the {adapter.name} adapter declares; "
                f"it declares: {', '.join(adapter.declared())}"
            )
            continue
        read, problem = read_value(setting, value)
        if problem:
            problems.append(problem)
        else:
            settings[name] = read
    if problems:
        return None, problems
    return settings, []


def find(name, shipped: Mapping[str, Callable[[], Adapter]]) -> tuple[Adapter | None, str]:
    """The shipped adapter called `name`, or why there is none."""
    listed = ", ".join(sorted(shipped)) or "none"
    if not isinstance(name, str) or not name.strip():
        return None, (
            f"names no adapter ({ADAPTER_KEY}: <name>); the harness ships: {listed}"
        )
    make = shipped.get(name.strip())
    if make is None:
        return None, (
            f"{ADAPTER_KEY}: {name!r} is not an adapter the harness ships; "
            f"it ships: {listed}"
        )
    return make(), ""


def read_block(block, shipped: Mapping[str, Callable[[], Adapter]]
               ) -> tuple[Chosen | None, list[str]]:
    """The adapter a configuration block names, with its settings, or the problems.

    `block` is what the configuration holds under the key the caller reads;
    a block that is not a mapping is refused, as is one naming no adapter or
    an unknown one, a setting the adapter does not declare and a value of the
    wrong kind.
    """
    if not isinstance(block, Mapping):
        return None, [
            f"is not a block of settings ({ADAPTER_KEY}: <name> and the adapter's "
            f"settings indented beneath it); it is {block!r}"
        ]
    adapter, problem = find(block.get(ADAPTER_KEY), shipped)
    if adapter is None:
        return None, [problem]
    settings, problems = read_settings(adapter, block)
    if problems:
        return None, problems
    return Chosen(adapter=adapter, settings=settings), []
