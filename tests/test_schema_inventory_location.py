"""story-013 validation: the schema inventory moved out of `tests/`.

The story's deliverable is a relocation, not a behavior. So almost nothing
here reads the new code and agrees with it. Instead:

* The single-inventory claim is established by **search** — an AST scan for
  literal collections of schema names across `tests/` and `orchestration/` —
  and the scan is controlled by feeding it the pre-story text of
  `tests/test_schema_validator.py`, recovered from git, which really did hold
  one. A scan that finds nothing is worth nothing until it has found
  something.

* The inventory checks are exercised by **mutation**. A throwaway harness
  root is built from real copies of `orchestration/`, `schemas/` and the two
  inventory test files, and the checks are run there by a real pytest. Each
  of the four violations the story names — a schema file with no manifest
  entry, a manifest entry with no schema file, a stray non-schema file in
  `schemas/`, a malformed manifest — must turn it red, and the failure must
  name what was planted. Every "still fails" claim below is a run, not a
  reading.

Every absence asserted here carries a control that constructs the violation
and shows the same check reporting it. Baselines come from
`tests/conftest.py`; none is resolved as HEAD against this repository.
"""
import ast
import inspect
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import context_assembler
import schema_validator
import story_coordinator
from conftest import NothingToCompareAgainst

REPO_ROOT = Path(schema_validator.__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
SCHEMAS_DIR = REPO_ROOT / "schemas"
MANIFEST = SCHEMAS_DIR / schema_validator.MANIFEST_NAME

SHIPPED = schema_validator.shipped_schemas()

#: The two assertions that hold the directory to the manifest. Named as node
#: ids because they are *run*, in a mutated copy of this repository, rather
#: than read.
INVENTORY_NODES = (
    "tests/test_schema_validator.py::test_shipped_schemas_are_exactly_the_named_ones",
    "tests/test_artifact_schemas.py::test_schemas_directory_holds_exactly_the_named_schemas",
)

#: The per-schema checks parametrized over the manifest. A manifest entry with
#: no file has to fail one of these loudly rather than quietly shrink the
#: parametrization.
PARAMETRIZED_NODES = (
    "tests/test_schema_validator.py::test_shipped_schema_is_valid_json_draft_2020_12_and_supported",
    "tests/test_schema_validator.py::test_no_shipped_schema_forbids_additional_properties",
)

WALK_NODES = (
    "tests/test_artifact_schemas.py::test_every_required_field_is_also_a_declared_property",
    "tests/test_artifact_schemas.py::test_no_schema_constrains_a_field_the_validator_cannot_check",
)

ALL_NODES = INVENTORY_NODES + PARAMETRIZED_NODES + WALK_NODES

#: The test files copied into the throwaway harness. Copying only these keeps
#: collection there to the inventory checks and their dependencies.
#: `machine_load.py` is among them because `conftest.py` imports the
#: inconclusive-result ceiling's hooks from it, so a copy without it cannot
#: import the shared module at all, and `whole_module_split.py` because
#: `conftest.py` registers it as a plugin, so a copy without it cannot load.
COPIED_TESTS = ("conftest.py", "machine_load.py", "whole_module_split.py",
                "test_schema_validator.py", "test_artifact_schemas.py")

THROWAWAY = "throwaway-artifact"
THROWAWAY_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": THROWAWAY,
    "description": "A schema that exists only inside one test's temp directory.",
    "type": "object",
    "required": ["status"],
    "properties": {"status": {"type": "string"}},
}


# --------------------------------------------------------------------------
# This story's own two ends, carried rather than resolved
#
# Every comparison below is between two frozen past states of this repository:
# what `schemas/` and `tests/` held before this story's run commit, and what
# they held at it. Both were resolved out of this repository's commit graph
# until story-053, and that made every one of them depend on facts about the
# graph rather than about what the story did. A rename gives a path a new
# add-commit and empties the range silently; a squash makes the range
# unresolvable in a clone; CI carried `fetch-depth: 0` for no other reason.
# None of that is a property of which files story-013 touched.
#
# So the two ends are committed under `tests/history-fixtures/`, lifted from
# exactly the bounds this used to resolve:
#
#   * the text of each file an assertion below actually reads, at the bound it
#     reads it — a fixture holds what an assertion reads and no more;
#   * and one tree fixture, `story-013-tree.json`, giving the name and content
#     digest of every file in `schemas/` and `tests/` at each end. The
#     listings below are *recomputed* from it rather than restated as a list,
#     so what a directory held at each end is found by reading two states
#     rather than by being named here.
# --------------------------------------------------------------------------


BASELINE_BOUND = "baseline"
ENDPOINT_BOUND = "endpoint"


def _tree() -> dict:
    """Both ends of `schemas/` and `tests/`, as name-to-digest maps."""
    return json.loads(conftest.history_fixture("story-013-tree.json"))


def _listing_at(bound: str, directory: str) -> set[str]:
    """The file names one directory held at one end of this story's range."""
    return set(_tree()[bound][directory])


def _text_at(bound: str, rel: str) -> str:
    """One file's text at one end of this story's range.

    Raises `NothingToCompareAgainst` for a path this story's range does not
    carry a fixture for, which is what the reader raised before.
    """
    name = f"{Path(rel).name}.at-story-013-{bound}.py.txt"
    if not (conftest.HISTORY_FIXTURES / name).is_file():
        raise NothingToCompareAgainst(
            f"{rel} is not carried at this story's {bound}")
    return conftest.history_fixture(name)


def _schema_stems(names: set[str]) -> set[str]:
    suffix = ".schema.json"
    return {name[: -len(suffix)] for name in names if name.endswith(suffix)}


# --------------------------------------------------------------------------
# The throwaway harness root
# --------------------------------------------------------------------------


def harness_copy(tmp_path: Path, name: str = "harness") -> Path:
    """A real, runnable copy of the parts of this harness the inventory needs.

    `orchestration/` is copied rather than symlinked on purpose:
    `schema_validator.HARNESS_ROOT` is `Path(__file__).resolve().parents[1]`,
    and `resolve()` follows a symlink straight back to this repository, which
    would make every mutation below invisible.
    """
    root = tmp_path / name
    ignore = shutil.ignore_patterns("__pycache__")
    copy = story_coordinator.copy_with_current_access_time
    shutil.copytree(REPO_ROOT / "orchestration", root / "orchestration",
                    ignore=ignore, copy_function=copy)
    shutil.copytree(SCHEMAS_DIR, root / "schemas", ignore=ignore,
                    copy_function=copy)
    (root / "tests").mkdir()
    for name_ in COPIED_TESTS:
        copy(TESTS_DIR / name_, root / "tests" / name_)
    return root


def run_checks(root: Path, *nodes: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         *(nodes or ALL_NODES)],
        cwd=root, capture_output=True, text=True,
    )


def manifest_of(root: Path) -> dict:
    return json.loads((root / "schemas" / schema_validator.MANIFEST_NAME).read_text(
        encoding="utf-8"))


def write_manifest(root: Path, names) -> None:
    """A manifest declaring `names` as its schemas, and every other key as
    this repository's manifest declares it, so a mutation of the schema
    inventory leaves the rest of the declaration as it was."""
    manifest = {**json.loads(MANIFEST.read_text(encoding="utf-8")),
                schema_validator.MANIFEST_KEY: sorted(names)}
    (root / "schemas" / schema_validator.MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# One declared inventory, established by search
# --------------------------------------------------------------------------


#: A literal collection of two or more shipped schema names. Two, not three,
#: so no threshold is quietly hiding a small inventory; the two collections
#: that legitimately match are declared below by name rather than excused by
#: the cutoff.
MIN_NAMES = 2

def _per_prompt_values(tree: ast.Module) -> set[int]:
    """Collections that are a dict value under a prompt-filename key.

    The one structure in the suite that legitimately lists schema names:
    `{"story-tester.md": ["test-results", "changed-files"]}` in
    `tests/test_context_assembler.py` says which schemas *that prompt*
    injects. It is not an inventory — adding a seventh schema would not
    change the line, because it never claimed to enumerate what the harness
    ships. Recognised by shape rather than excused by name or line number, so
    the exemption cannot be borrowed by a real inventory.
    """
    exempt = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values):
            if (isinstance(key, ast.Constant) and isinstance(key.value, str)
                    and key.value.endswith(".md")):
                exempt.add(id(value))
    return exempt


def literal_inventories(source: str, module: str) -> set[tuple[str, tuple[str, ...]]]:
    """Every literal list/tuple/set holding `MIN_NAMES` or more schema names."""
    tree = ast.parse(source)
    exempt = _per_prompt_values(tree)
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            continue
        if id(node) in exempt:
            continue
        names = tuple(sorted(
            element.value for element in node.elts
            if isinstance(element, ast.Constant)
            and isinstance(element.value, str)
            and element.value in SHIPPED
        ))
        if len(names) >= MIN_NAMES:
            found.add((module, names))
    return found


def _scanned() -> set[tuple[str, tuple[str, ...]]]:
    found = set()
    for directory in ("tests", "orchestration"):
        for path in sorted((REPO_ROOT / directory).glob("*.py")):
            found |= literal_inventories(path.read_text(encoding="utf-8"), path.name)
    return found


def test_no_literal_inventory_of_schema_names_survives_under_tests_or_orchestration():
    """The story's headline claim, by search rather than by inspection."""
    assert _scanned() == set()


def test_the_search_finds_the_inventory_it_is_looking_for(tmp_path):
    """The control. Two subjects, one synthetic and one real.

    The real one matters more: it is the pre-story text of
    `tests/test_schema_validator.py`, recovered from git, which held the
    `SHIPPED` tuple this story deleted. The same scan that reports nothing
    today reports it — so today's silence is an absence, not a blind spot.
    """
    synthetic = 'INVENTORY = [%s]\n' % ", ".join(repr(name) for name in SHIPPED)
    assert literal_inventories(synthetic, "probe.py") == {
        ("probe.py", tuple(sorted(SHIPPED)))}

    before = _text_at(BASELINE_BOUND, "tests/test_schema_validator.py")
    hits = literal_inventories(before, "test_schema_validator.py")
    assert hits, "the pre-story file was expected to hold a literal inventory"
    # The inventory it held was the one that revision shipped, resolved from
    # the same revision rather than from today's `SHIPPED` — a later story
    # that adds a schema does not make this file's old copy wrong.
    shipped_then = _schema_stems(_listing_at(BASELINE_BOUND, "schemas"))
    assert shipped_then
    assert any(set(names) == shipped_then for _, names in hits), hits

    # And the file as it stands now holds none.
    after = (TESTS_DIR / "test_schema_validator.py").read_text(encoding="utf-8")
    assert literal_inventories(after, "test_schema_validator.py") == set()

    before_004 = _text_at(BASELINE_BOUND, "tests/test_story_004_validation.py")
    assert literal_inventories(before_004, "test_story_004_validation.py")
    after_004 = (TESTS_DIR / "test_artifact_schemas.py").read_text(encoding="utf-8")
    assert literal_inventories(after_004, "test_story_004_validation.py") == set()


def test_the_manifest_is_the_declaration_and_names_what_is_on_disk():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    # The keys are the ones the validator declares, one per kind of file
    # schemas/ holds, rather than a list restated here.
    assert list(manifest) == list(schema_validator.MANIFEST_KEYS)
    assert manifest["schemas"] == sorted(manifest["schemas"])
    on_disk = sorted(p.name[: -len(".schema.json")]
                     for p in SCHEMAS_DIR.glob("*.schema.json"))
    assert manifest["schemas"] == on_disk
    assert schema_validator.shipped_schemas() == tuple(manifest["schemas"])

    suffix = schema_validator.VOCABULARY_SUFFIX
    vocabularies = manifest[schema_validator.VOCABULARY_MANIFEST_KEY]
    assert vocabularies == sorted(p.name[: -len(suffix)]
                                  for p in SCHEMAS_DIR.glob(f"*{suffix}"))
    assert schema_validator.shipped_vocabularies() == tuple(vocabularies)


# --------------------------------------------------------------------------
# shipped_schemas(): signature, override, and refusal to degrade
# --------------------------------------------------------------------------


def test_shipped_schemas_carries_type_hints_and_the_same_override_as_its_neighbours():
    signature = inspect.signature(schema_validator.shipped_schemas)
    parameter = signature.parameters["harness_root"]
    assert parameter.default is None
    assert parameter.annotation is not inspect.Parameter.empty
    assert signature.return_annotation is not inspect.Parameter.empty
    assert "tuple" in str(signature.return_annotation)

    # Identical in shape to the two functions it sits beside.
    for neighbour in (schema_validator.schemas_dir, schema_validator.load_schema):
        other = inspect.signature(neighbour).parameters["harness_root"]
        assert (other.default, str(other.annotation)) == (
            parameter.default, str(parameter.annotation))


def test_the_harness_root_override_really_redirects(tmp_path):
    """Positive and negative in one: a foreign root yields foreign names, and
    the real root is unmoved by the call."""
    (tmp_path / "schemas").mkdir()
    write_manifest(tmp_path, ["alpha", "beta"])
    assert schema_validator.shipped_schemas(tmp_path) == ("alpha", "beta")
    assert schema_validator.shipped_schemas() == SHIPPED


MALFORMED = {
    "missing-file": None,
    "not-json": "{ this is not json",
    "top-level-array": '["alpha", "beta"]\n',
    "top-level-string": '"alpha"\n',
    "no-schemas-key": '{"names": ["alpha"]}\n',
    "schemas-not-a-list": '{"schemas": {"alpha": true}}\n',
    "schemas-empty": '{"schemas": []}\n',
    "entry-not-a-string": '{"schemas": ["alpha", 7]}\n',
    "entry-empty-string": '{"schemas": ["alpha", ""]}\n',
}


@pytest.mark.parametrize("case", sorted(MALFORMED))
def test_a_missing_or_malformed_manifest_raises_rather_than_degrading(case, tmp_path):
    """The failure that matters is not the exception; it is the alternative.

    An empty or partial return would leave every parametrized per-schema check
    with nothing to iterate and every equality assertion comparing two empty
    collections — green, and meaningless.
    """
    root = tmp_path / case
    (root / "schemas").mkdir(parents=True)
    payload = MALFORMED[case]
    if payload is not None:
        (root / "schemas" / schema_validator.MANIFEST_NAME).write_text(
            payload, encoding="utf-8")

    with pytest.raises(ValueError):
        schema_validator.shipped_schemas(root)

    # The control: the same root with a well-formed manifest returns names, so
    # the raise above is about the payload and not about the directory.
    write_manifest(root, ["alpha"])
    assert schema_validator.shipped_schemas(root) == ("alpha",)


def test_a_malformed_manifest_turns_the_parametrized_checks_red_not_vacuous(tmp_path):
    """Run for real: the per-schema checks must not silently shrink to zero."""
    root = harness_copy(tmp_path)
    (root / "schemas" / schema_validator.MANIFEST_NAME).write_text(
        "{ broken", encoding="utf-8")
    result = run_checks(root, *PARAMETRIZED_NODES)
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "ValueError" in output, output
    assert "0 passed" not in output or "error" in output.lower(), output


# --------------------------------------------------------------------------
# Both failure directions, and the hole the narrowed glob could have opened
# --------------------------------------------------------------------------


def test_a_schema_file_with_no_manifest_entry_fails(tmp_path):
    root = harness_copy(tmp_path)
    (root / "schemas" / "undeclared.schema.json").write_text(
        json.dumps(THROWAWAY_SCHEMA) + "\n", encoding="utf-8")
    result = run_checks(root, *INVENTORY_NODES)
    assert result.returncode != 0, result.stdout
    assert "undeclared" in result.stdout, result.stdout


def test_a_manifest_entry_with_no_schema_file_fails(tmp_path):
    root = harness_copy(tmp_path)
    write_manifest(root, list(manifest_of(root)["schemas"]) + ["phantom"])
    result = run_checks(root, *INVENTORY_NODES)
    assert result.returncode != 0, result.stdout
    assert "phantom" in result.stdout, result.stdout

    # And the per-schema checks are where it fails loudest: a name with no
    # file cannot be loaded, so the parametrization cannot widen quietly. The
    # failure names the entry, so a copy that could not run the checks at all
    # does not pass for one that ran them and failed on it.
    parametrized = run_checks(root, *PARAMETRIZED_NODES)
    assert parametrized.returncode != 0, parametrized.stdout
    assert "phantom" in parametrized.stdout, parametrized.stdout


def test_a_stray_non_schema_file_in_schemas_still_fails(tmp_path):
    """The narrowed `*.schema.json` glob would walk straight past this file.
    The companion `iterdir()` assertion is what still catches it."""
    root = harness_copy(tmp_path)
    (root / "schemas" / "notes.txt").write_text("a stray file\n", encoding="utf-8")
    result = run_checks(root, *INVENTORY_NODES)
    assert result.returncode != 0, result.stdout
    assert "notes.txt" in result.stdout, result.stdout


# --------------------------------------------------------------------------
# Nothing else moved
# --------------------------------------------------------------------------


def test_nothing_in_orchestration_routes_on_the_manifest():
    """Only the accessor knows the manifest exists; no other module reads it,
    and nothing branches on it."""
    readers = []
    for path in sorted((REPO_ROOT / "orchestration").glob("*.py")):
        if "manifest" in path.read_text(encoding="utf-8").lower():
            readers.append(path.name)
    assert readers == ["schema_validator.py"]

    # The control: the search is looking in the right place and can see the
    # string it is asserting the absence of.
    assert "manifest" in (
        REPO_ROOT / "orchestration" / "schema_validator.py"
    ).read_text(encoding="utf-8")

    # And the accessor is called from tests only — no coordinator code path
    # reaches it.
    callers = [path.name for path in sorted((REPO_ROOT / "orchestration").glob("*.py"))
               if "shipped_schemas(" in path.read_text(encoding="utf-8")
               and path.name != "schema_validator.py"]
    assert callers == []


# --------------------------------------------------------------------------
# The injected placeholder set
# --------------------------------------------------------------------------


def test_the_injected_placeholder_set_is_exactly_what_it_was():
    context = context_assembler.schema_context(REPO_ROOT)
    expected = {f"{name.replace('-', '_')}_schema" for name in SHIPPED}
    # Beside the schemas, exactly the renderings of the kinds a brief may be
    # filed under, which no schema file supplies.
    assert set(context) == expected | set(
        context_assembler.brief_category_context(REPO_ROOT))
    assert "manifest_schema" not in context

    # The set is unchanged *by this story*: same schema files at both ends of
    # its commit range, so same placeholders. Resolved from history rather
    # than restated here, and bounded at the story's own endpoint so a later
    # story that ships a schema is not reported as this story's doing.
    def placeholders(names: set[str]) -> set[str]:
        return {stem.replace("-", "_") + "_schema" for stem in _schema_stems(names)}

    before = placeholders(_listing_at(BASELINE_BOUND, "schemas"))
    assert before
    assert placeholders(_listing_at(ENDPOINT_BOUND, "schemas")) == before


def test_the_manifest_is_no_placeholder_because_of_its_name_not_by_luck(tmp_path):
    """The control for the absence above.

    `schema_context` is not blind to the file — rename it so the glob matches
    and the placeholder appears. Its absence today is the `*.schema.json`
    glob doing its job, which is the only thing keeping `{{manifest_schema}}`
    out of every rendered prompt.
    """
    root = tmp_path / "renamed"
    shutil.copytree(SCHEMAS_DIR, root / "schemas",
                    copy_function=story_coordinator.copy_with_current_access_time)
    (root / "schemas" / schema_validator.MANIFEST_NAME).rename(
        root / "schemas" / "manifest.schema.json")
    assert "manifest_schema" in context_assembler.schema_context(root)


def test_no_prompt_template_asks_for_a_manifest_placeholder():
    templates = sorted((REPO_ROOT / "prompts").glob("*.md"))
    assert templates
    for path in templates:
        assert "{{manifest_schema}}" not in path.read_text(encoding="utf-8"), path.name

    # The control: the placeholders that *are* injected do appear, so the scan
    # reads the files the renderer reads.
    implementer = (REPO_ROOT / "prompts" / "story-implementer.md").read_text(encoding="utf-8")
    assert "{{changed_files_schema}}" in implementer
