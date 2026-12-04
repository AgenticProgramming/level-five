"""What both built-in tracker adapters need is written once, in the module they share.

Everything the GitHub adapter did that is not about GitHub moved into
`orchestration/tracker_jobs.py` when the GitLab adapter was added, and both
adapters use it, so the two cannot drift apart. A copy put back into either
adapter is what this module reports:

  * **a function** whose body, its docstring aside, is the body of one the
    shared module defines, under whatever name;
  * **a constant** an adapter assigns a literal to at module level that the
    shared module already holds — under the same name, or as the same text;
  * **a setting** both adapters declare under one name with the same kind,
    default and description, declared twice rather than once.

Each reading is shown able to fail: a copy of a shared function, a shared
constant written again, and a setting declared again in an adapter of this
module's own are each reported, beside the shipped adapters, which report
none.
"""
from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

import adapters
import github_tracker
import gitlab_tracker
import tracker_jobs

SHARED = Path(tracker_jobs.__file__)
ADAPTER_MODULES = (github_tracker, gitlab_tracker)


def _source(module) -> str:
    return Path(module.__file__).read_text(encoding="utf-8")


def _without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        return body[1:]
    return body


#: Bodies too slight to be a copy of anything: a stub's.
_STUBS = {ast.dump(ast.Module(body=ast.parse(text).body, type_ignores=[]))
          for text in ("pass", "...", "raise NotImplementedError",
                       "raise NotImplementedError()")}


def function_bodies(source: str) -> dict[str, list[str]]:
    """Each function body `source` defines, its docstring aside, as a dump,
    with the names it is defined under; a stub's body is left out."""
    found: dict[str, list[str]] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            dumped = ast.dump(ast.Module(body=_without_docstring(node.body),
                                         type_ignores=[]))
            if dumped not in _STUBS:
                found.setdefault(dumped, []).append(node.name)
    return found


def literal_constants(source: str) -> dict[str, object]:
    """Each name `source` assigns a text or number literal to at module level."""
    found = {}
    for node in ast.parse(source).body:
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if not (isinstance(value, ast.Constant) and isinstance(value.value, (str, int, float))
                and not isinstance(value.value, bool)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        found.update({one.id: value.value for one in targets if isinstance(one, ast.Name)})
    return found


def copies(adapter_source: str, shared_source: str) -> list[str]:
    """Every function and constant `adapter_source` writes again that
    `shared_source` already holds."""
    shared_bodies = function_bodies(shared_source)
    shared_constants = literal_constants(shared_source)
    shared_texts = {value for value in shared_constants.values() if isinstance(value, str)}
    found = [f"{name} copies {', '.join(shared_bodies[body])}"
             for body, names in function_bodies(adapter_source).items()
             if body in shared_bodies for name in names]
    found += [f"{name} = {value!r} is held by the shared module"
              for name, value in literal_constants(adapter_source).items()
              if name in shared_constants or value in shared_texts]
    return found


def settings_declared_twice(first: adapters.Adapter, second: adapters.Adapter) -> list[str]:
    """Each setting both adapters declare under one name, kind, default and
    description that is not one declaration."""
    theirs = {one.name: one for one in second.settings}
    return [one.name for one in first.settings
            if one.name in theirs and one is not theirs[one.name]
            and (one.kind, one.default, one.description)
            == (theirs[one.name].kind, theirs[one.name].default,
                theirs[one.name].description)]


# --------------------------------------------------------------------------
# The shipped adapters
# --------------------------------------------------------------------------

def test_the_shared_module_has_functions_and_constants_to_compare_against():
    """What the scans below rest on: they have something to look for."""
    assert function_bodies(SHARED.read_text(encoding="utf-8"))
    assert literal_constants(SHARED.read_text(encoding="utf-8"))


@pytest.mark.parametrize("module", ADAPTER_MODULES, ids=lambda module: module.NAME)
def test_neither_adapter_writes_again_what_the_shared_module_holds(module):
    assert copies(_source(module), SHARED.read_text(encoding="utf-8")) == []


def test_a_setting_both_adapters_declare_alike_is_declared_once():
    shared = [one.name for one in github_tracker.SETTINGS
              if one in gitlab_tracker.SETTINGS]
    assert shared, "the adapters declare no setting alike, so there is nothing to hold"
    assert settings_declared_twice(github_tracker.ADAPTER, gitlab_tracker.ADAPTER) == []


# --------------------------------------------------------------------------
# Controls: each copy, put back, is reported
# --------------------------------------------------------------------------

def a_shared_function_renamed() -> tuple[str, str]:
    """The source of a function the shared module defines, under a name of
    this module's own, and that name."""
    source = SHARED.read_text(encoding="utf-8")
    shared = next(node for node in ast.parse(source).body
                  if isinstance(node, ast.FunctionDef)
                  and len(_without_docstring(node.body)) > 1)
    copied = ast.get_source_segment(source, shared)
    name = f"zzz_{shared.name}_again"
    return copied.replace(f"def {shared.name}(", f"def {name}(", 1), name


@pytest.mark.parametrize("module", ADAPTER_MODULES, ids=lambda module: module.NAME)
def test_a_shared_function_copied_into_an_adapter_is_reported(module):
    copied, name = a_shared_function_renamed()

    planted = _source(module) + "\n\n" + copied + "\n"

    reported = copies(planted, SHARED.read_text(encoding="utf-8"))
    assert [one for one in reported if one.startswith(f"{name} ")], reported


@pytest.mark.parametrize("module", ADAPTER_MODULES, ids=lambda module: module.NAME)
def test_a_shared_constant_written_again_in_an_adapter_is_reported(module):
    shared = literal_constants(SHARED.read_text(encoding="utf-8"))
    text = next(value for value in shared.values() if isinstance(value, str))
    (number_name, number) = next((key, value) for key, value in shared.items()
                                 if not isinstance(value, str))

    planted = (_source(module) + f"\nZZZ_THE_SAME_TEXT = {text!r}\n"
               + f"{number_name} = {number!r}\n")

    reported = copies(planted, SHARED.read_text(encoding="utf-8"))
    assert any(one.startswith("ZZZ_THE_SAME_TEXT ") for one in reported), reported
    assert any(one.startswith(f"{number_name} ") for one in reported), reported


def test_a_setting_declared_again_alike_is_reported():
    again = adapters.Adapter(
        name="zzz-again",
        settings=tuple(dataclasses.replace(one) for one in gitlab_tracker.SETTINGS))

    reported = settings_declared_twice(github_tracker.ADAPTER, again)

    shared = [one.name for one in github_tracker.SETTINGS if one in gitlab_tracker.SETTINGS]
    assert sorted(reported) == sorted(shared)
