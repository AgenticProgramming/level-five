"""Validate structured artifacts against the schemas in schemas/.

schemas/ is the single source of truth for every artifact shape the harness
routes on: the same file is injected into the prompt that asks an agent to
produce the artifact and read here to check what the agent produced. It also
holds the harness's own vocabularies, the lists those shapes draw their
allowed values from, each stated once in a file of its own, so that a list
several shapes and prompts need is never typed out in each of them. A target
may name a file of its own for the kinds a brief may be filed under; that
file is written in the same form, read by the same code and held to the same
checks, and a loader handed it fills the shapes from it in place of the
harness's list.

This is a deliberately small subset of JSON Schema — type, required,
properties, items, enum — because the harness depends on the standard
library only. A schema keyword outside that subset raises rather than being
silently ignored, so a schema can never claim a constraint the validator
does not enforce. A schema node may instead refer to a vocabulary by name;
load_schema fills that reference with an enum of the vocabulary's names, in
its order, so what is enforced is still only an enum. The reference is not in
the subset, so a schema read raw, with its reference unfilled, raises rather
than validating anything.

additionalProperties is not enforced by design: the failure mode that
matters is a missing or mistyped field a later stage routes on, and an
extra harmless key should not end a run.
"""
from __future__ import annotations

import json
from pathlib import Path

# Schemas ship with the harness code, so they are resolved relative to this
# module rather than to a caller-supplied root.
HARNESS_ROOT = Path(__file__).resolve().parents[1]

# The declared inventory of shipped schemas, beside the schemas it names.
MANIFEST_NAME = "manifest.json"
MANIFEST_KEY = "schemas"

# The manifest's second key, declaring the vocabularies beside the schemas.
# Its files are named apart from a schema's, so the glob that finds the
# schemas never takes a vocabulary for one.
VOCABULARY_MANIFEST_KEY = "vocabularies"
VOCABULARY_SUFFIX = ".vocabulary.json"

# Every key the manifest declares, one per kind of file schemas/ holds.
MANIFEST_KEYS = (MANIFEST_KEY, VOCABULARY_MANIFEST_KEY)

# The vocabulary the kinds a brief may be filed under are declared in: the one
# a target may supply a file of its own for, which a loader handed that file
# reads in place of the harness's.
BRIEF_CATEGORIES_VOCABULARY = "brief-categories"

# A schema node carrying this keyword, naming a vocabulary, is given that
# vocabulary's names as its enum by load_schema. It is deliberately in neither
# set below, so validate refuses a schema whose reference was never filled.
VOCABULARY_KEYWORD = "vocabulary"

# What one entry of a vocabulary carries: its name, what it means, and whether
# it is a defect.
VOCABULARY_ENTRIES = "kinds"
ENTRY_NAME = "name"
ENTRY_DEFINITION = "definition"
ENTRY_DEFECT = "defect"

# The names a kind replaced: a name it was renamed from, or a removed kind
# whose work it took over. Optional; a kind recording none carries no key.
# A brief filed under one of these names is still recognised as filed, and is
# read as the kind that replaced it, so renaming or removing a kind never
# refiles the work already filed under the old name.
ENTRY_REPLACES = "replaces"

SUPPORTED_KEYWORDS = frozenset({"type", "required", "properties", "items", "enum"})

# Annotations carry no constraint, so ignoring them ignores nothing.
ANNOTATION_KEYWORDS = frozenset({"$schema", "$id", "title", "description"})

_TYPES: dict[str, type | tuple[type, ...]] = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def schemas_dir(harness_root: Path | None = None) -> Path:
    return (harness_root or HARNESS_ROOT) / "schemas"


def vocabulary_file(name: str, harness_root: Path | None = None) -> Path:
    """Where the harness's own vocabulary <name> is: schemas/<name>.vocabulary.json."""
    return schemas_dir(harness_root) / f"{name}{VOCABULARY_SUFFIX}"


def load_schema(
    name: str, harness_root: Path | None = None, kinds_file: Path | None = None
) -> dict:
    """Read schemas/<name>.schema.json, its vocabulary references filled.

    Missing or malformed schemas raise. A node referring to a vocabulary is
    given an enum of that vocabulary's names, in its order, and the reference
    is removed; a vocabulary that cannot be loaded raises ValueError naming
    its file, so no schema is ever loaded with a partial or empty list.

    `kinds_file` is the file the kinds a brief may be filed under are read
    from, a target's own list; a reference to that vocabulary is filled from
    it rather than from the harness's. Supplying none reads the harness's list
    from the harness root given, exactly as before the argument existed.
    """
    path = schemas_dir(harness_root) / f"{name}.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(schema, dict):
        _fill_vocabularies(schema, path, harness_root, kinds_file)
    return schema


def load_schema_or_reason(
    name: str, harness_root: Path | None = None, kinds_file: Path | None = None
) -> tuple[dict | None, str]:
    """load_schema for a caller that raises on nothing: the schema and "", or
    None and why the shape could not be loaded, naming the file that failed.

    That file is the schema itself or the list of kinds filling it, and the
    reason calls it the harness's own only when it is: a target's own list of
    kinds that cannot be read is the target's to mend, not the harness's.

    The reason says the shape could not be read, never that whatever was to
    be checked against it is malformed: nothing has been checked yet.
    """
    path = schemas_dir(harness_root) / f"{name}.schema.json"
    try:
        return load_schema(name, harness_root, kinds_file), ""
    except (OSError, ValueError) as error:
        failed = error.path if isinstance(error, UnloadableVocabulary) else path
        if failed.parent != schemas_dir(harness_root):
            return None, (
                f"the {name} shape could not be filled from the list of kinds "
                f"at {failed}, so nothing was checked against it: {error}"
            )
        return None, (
            f"the harness's own {name} shape could not be loaded from {path}, "
            f"so nothing was checked against it: {error}"
        )


def shipped_schemas(harness_root: Path | None = None) -> tuple[str, ...]:
    """The declared inventory of schema names, read from schemas/manifest.json.

    The manifest is the single source of truth for what the harness ships;
    the tests that assert set equality against the directory are the check,
    not the declaration. A missing or malformed manifest raises rather than
    degrading to an empty or partial inventory, which would silently widen
    what an inventory test accepts.
    """
    return _declared(MANIFEST_KEY, harness_root)


def shipped_vocabularies(harness_root: Path | None = None) -> tuple[str, ...]:
    """The declared inventory of vocabulary names, read from the same manifest.

    Each names schemas/<name>.vocabulary.json. Refused on the same terms as
    the schema inventory beside it.
    """
    return _declared(VOCABULARY_MANIFEST_KEY, harness_root)


def _declared(key: str, harness_root: Path | None) -> tuple[str, ...]:
    path = schemas_dir(harness_root) / MANIFEST_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(f"{path} could not be read: {error}") from error
    try:
        manifest = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not parseable as JSON: {error}") from error
    if not isinstance(manifest, dict):
        raise ValueError(f"{path}: expected an object, found {type(manifest).__name__}")
    names = manifest.get(key)
    if not isinstance(names, list) or not names:
        raise ValueError(f"{path}: {key!r} must be a non-empty array of names")
    for name in names:
        if not isinstance(name, str) or not name:
            raise ValueError(f"{path}: every entry of {key!r} must be a name")
    return tuple(names)


class UnloadableVocabulary(ValueError):
    """A vocabulary file that cannot be used, carrying the file it names.

    A ValueError, so every caller that refused a broken vocabulary before goes
    on refusing it; the path is carried so a caller can say whose list it is
    without reading the message back.
    """

    def __init__(self, path: Path, message: str):
        self.path = Path(path)
        super().__init__(message)


def load_vocabulary(name: str, harness_root: Path | None = None) -> tuple[dict, ...]:
    """The kinds the harness's own schemas/<name>.vocabulary.json declares, in
    its order, held to load_vocabulary_file's checks."""
    return load_vocabulary_file(vocabulary_file(name, harness_root))


def load_vocabulary_file(path: Path) -> tuple[dict, ...]:
    """The kinds the vocabulary file at `path` declares, in its order.

    The one reading of a vocabulary, whoever's it is: the harness's own beside
    the schemas, or a target's own list of the kinds a brief may be filed
    under, at the path its configuration names. Both are held to the same
    checks by this code, so no second copy of them exists.

    Each kind is an object carrying a name, a definition and a boolean saying
    whether it is a defect. Anything short of a well-formed, non-empty list of
    uniquely named kinds, at least one of them a defect, raises
    UnloadableVocabulary, a ValueError, naming the file: a missing or
    unreadable file, one that is not valid UTF-8, one that is not JSON, an
    empty list, an entry without a name, a definition or the defect marker, a
    repeated name, or no kind marked as a defect. Nothing is ever read from a
    partial or empty list.

    A kind may record the names it replaced under "replaces": a list of names
    it was renamed from, or of removed kinds whose work it took over. A kind
    renamed again keeps the names it already replaced and adds the one it had;
    a kind split in two gives the old name to the kind most of its work went
    to. The record is held to checks of its own, and a malformed one refuses
    the whole list naming the file: "replaces" must be a list, each replaced
    name a non-empty name, none the name of a kind on the list, and none
    recorded twice anywhere in the list, so which kind replaced a name has one
    answer.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise UnloadableVocabulary(path, f"{path} is not valid UTF-8: {error}") from error
    except OSError as error:
        # The path is named once, beside the system's own reason: str(error)
        # repeats it, on Windows with every backslash doubled.
        reason = error.strerror or str(error)
        raise UnloadableVocabulary(path, f"{path} could not be read: {reason}") from error
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        raise UnloadableVocabulary(
            path, f"{path} is not parseable as JSON: {error}"
        ) from error
    if not isinstance(document, dict):
        raise UnloadableVocabulary(
            path, f"{path}: expected an object, found {type(document).__name__}"
        )
    kinds = document.get(VOCABULARY_ENTRIES)
    if not isinstance(kinds, list) or not kinds:
        raise UnloadableVocabulary(
            path, f"{path}: {VOCABULARY_ENTRIES!r} must be a non-empty array of kinds"
        )
    seen: set[str] = set()
    for position, kind in enumerate(kinds, start=1):
        if not isinstance(kind, dict):
            raise UnloadableVocabulary(path, f"{path}: kind {position} is not an object")
        named = kind.get(ENTRY_NAME)
        if not isinstance(named, str) or not named:
            raise UnloadableVocabulary(
                path, f"{path}: kind {position} carries no {ENTRY_NAME!r}"
            )
        definition = kind.get(ENTRY_DEFINITION)
        if not isinstance(definition, str) or not definition.strip():
            raise UnloadableVocabulary(
                path, f"{path}: kind {named!r} carries no {ENTRY_DEFINITION!r}"
            )
        if not isinstance(kind.get(ENTRY_DEFECT), bool):
            raise UnloadableVocabulary(
                path,
                f"{path}: kind {named!r} carries no {ENTRY_DEFECT!r} marker "
                "(true or false)",
            )
        if named in seen:
            raise UnloadableVocabulary(
                path, f"{path}: the kind {named!r} is declared more than once"
            )
        seen.add(named)
    if not any(kind[ENTRY_DEFECT] for kind in kinds):
        raise UnloadableVocabulary(path, f"{path}: no kind is marked as a defect")
    replaced_by: dict[str, str] = {}
    for kind in kinds:
        named = kind[ENTRY_NAME]
        if ENTRY_REPLACES not in kind:
            continue
        replaced = kind[ENTRY_REPLACES]
        if not isinstance(replaced, list):
            raise UnloadableVocabulary(
                path,
                f"{path}: kind {named!r} carries {ENTRY_REPLACES!r} that is not "
                "a list of names"
            )
        for old in replaced:
            if not isinstance(old, str) or not old.strip():
                raise UnloadableVocabulary(
                    path,
                    f"{path}: kind {named!r} records a replaced name that is not "
                    f"a non-empty name: {old!r}"
                )
            if old in seen:
                raise UnloadableVocabulary(
                    path,
                    f"{path}: kind {named!r} records {old!r} as a name it "
                    "replaced, but a kind on the list is named that"
                )
            if old in replaced_by:
                raise UnloadableVocabulary(
                    path,
                    f"{path}: the replaced name {old!r} is recorded more than "
                    f"once (by {replaced_by[old]!r} and by {named!r}), so which "
                    "kind replaced it has no one answer"
                )
            replaced_by[old] = named
    return tuple(kinds)


def _kinds_of(
    name: str, harness_root: Path | None, kinds_file: Path | None
) -> tuple[dict, ...]:
    """The kinds vocabulary `name` declares: read from `kinds_file`, a
    target's own list, where one is supplied and `name` is the vocabulary of
    brief kinds, and from the harness's own file otherwise — the choice
    _fill_vocabularies makes, so a list and the enum filled from it agree."""
    if kinds_file is not None and name == BRIEF_CATEGORIES_VOCABULARY:
        return load_vocabulary_file(kinds_file)
    return load_vocabulary(name, harness_root)


def vocabulary_names(
    name: str, harness_root: Path | None = None, kinds_file: Path | None = None
) -> tuple[str, ...]:
    """The names a vocabulary declares, in its order.

    The kinds' names alone: a name a kind replaced is never among them, so a
    schema enum filled from this list, and a prompt told the kinds, offers
    current kinds only.
    """
    return tuple(
        kind[ENTRY_NAME] for kind in _kinds_of(name, harness_root, kinds_file)
    )


def replaced_names(
    kind: str, name: str, harness_root: Path | None = None,
    kinds_file: Path | None = None,
) -> tuple[str, ...]:
    """The names the kind `kind` of vocabulary `name` records replacing.

    Empty for a kind recording none, and for a name that is not a kind on the
    list. Raises as load_vocabulary_file does on a list that cannot be loaded.
    """
    for entry in _kinds_of(name, harness_root, kinds_file):
        if entry[ENTRY_NAME] == kind:
            return tuple(entry.get(ENTRY_REPLACES, ()))
    return ()


def replacing_kind(
    old: str, name: str, harness_root: Path | None = None,
    kinds_file: Path | None = None,
) -> str:
    """The kind of vocabulary `name` recorded as replacing `old`, or "".

    "" where no kind records replacing it — whether `old` is itself a kind on
    the list or a name the list does not account for at all. The checks
    load_vocabulary_file holds the record to make the answer unique.
    """
    for entry in _kinds_of(name, harness_root, kinds_file):
        if old in entry.get(ENTRY_REPLACES, ()):
            return entry[ENTRY_NAME]
    return ""


def accounted_names(
    name: str, harness_root: Path | None = None, kinds_file: Path | None = None
) -> frozenset[str]:
    """Every name vocabulary `name` accounts for: its kinds and the names they
    recorded replacing.

    The one answer to whether a name a tracker reports a brief was filed
    under is one this list knows. A name outside it is one nobody recorded,
    tried as a possible old name for the filing and named in the filing's
    report so someone can record it.
    """
    names: set[str] = set()
    for entry in _kinds_of(name, harness_root, kinds_file):
        names.add(entry[ENTRY_NAME])
        names.update(entry.get(ENTRY_REPLACES, ()))
    return frozenset(names)


def _fill_vocabularies(
    schema: dict, path: Path, harness_root: Path | None, kinds_file: Path | None
) -> None:
    """Replace every vocabulary reference in `schema` with an enum of names.

    Walked the way unsupported_keywords walks a schema, through properties
    and items, so every node validate reaches is filled. A reference to the
    vocabulary of brief kinds is filled from `kinds_file` where one is
    supplied, and every other reference from the harness's own file.
    """

    def walk(node: object, where: str) -> None:
        if not isinstance(node, dict):
            return
        if VOCABULARY_KEYWORD in node:
            named = node[VOCABULARY_KEYWORD]
            if not isinstance(named, str) or not named:
                raise ValueError(
                    f"{path}: {where}{VOCABULARY_KEYWORD} must name a vocabulary"
                )
            if "enum" in node:
                raise ValueError(
                    f"{path}: {where}{VOCABULARY_KEYWORD} sits beside an enum, "
                    "so which list the node allows is ambiguous"
                )
            kinds = _kinds_of(named, harness_root, kinds_file)
            del node[VOCABULARY_KEYWORD]
            node["enum"] = [kind[ENTRY_NAME] for kind in kinds]
        properties = node.get("properties")
        if isinstance(properties, dict):
            for prop, subschema in properties.items():
                walk(subschema, f"{where}properties.{prop}.")
        walk(node.get("items"), f"{where}items.")

    walk(schema, "")


def unsupported_keywords(schema: dict) -> list[str]:
    """Every keyword anywhere in the schema that this validator cannot honor."""
    found: list[str] = []

    def walk(node: dict, path: str) -> None:
        for keyword, value in node.items():
            if keyword in ANNOTATION_KEYWORDS:
                continue
            if keyword not in SUPPORTED_KEYWORDS:
                found.append(f"{path}{keyword}")
                continue
            if keyword == "properties":
                for prop, subschema in value.items():
                    walk(subschema, f"{path}properties.{prop}.")
            elif keyword == "items":
                walk(value, f"{path}items.")

    walk(schema, "")
    return found


def validate(instance: object, schema: dict) -> list[str]:
    """Check instance against schema; return human-readable error strings.

    Each error names the failing JSON path, what the schema expected, and
    what was found, so an escalation message is actionable on its own.
    """
    unsupported = unsupported_keywords(schema)
    if unsupported:
        raise ValueError(
            "schema uses keyword(s) this validator does not support: "
            + ", ".join(unsupported)
        )
    errors: list[str] = []
    _validate(instance, schema, "$", errors)
    return errors


def _describe(value: object) -> str:
    return f"{_type_name(value)} ({json.dumps(value, default=str)})"


def _type_name(value: object) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    for name, py_type in _TYPES.items():
        if name in ("integer", "number", "boolean"):
            continue
        if isinstance(value, py_type):
            return name
    return type(value).__name__


def _matches_type(value: object, expected: str) -> bool:
    py_type = _TYPES.get(expected)
    if py_type is None:
        raise ValueError(f"schema declares unknown type {expected!r}")
    if expected in ("integer", "number") and isinstance(value, bool):
        return False
    if expected == "boolean":
        return isinstance(value, bool)
    return isinstance(value, py_type)


def _validate(value: object, schema: dict, path: str, errors: list[str]) -> None:
    expected_type = schema.get("type")
    if expected_type is not None and not _matches_type(value, expected_type):
        errors.append(
            f"{path}: expected type {expected_type}, found {_describe(value)}"
        )
        return

    if "enum" in schema and value not in schema["enum"]:
        allowed = ", ".join(json.dumps(option) for option in schema["enum"])
        errors.append(f"{path}: expected one of [{allowed}], found {_describe(value)}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(
                    f"{path}.{key}: expected a required property, found it missing"
                )
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                _validate(value[key], subschema, f"{path}.{key}", errors)

    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            _validate(item, schema["items"], f"{path}[{index}]", errors)
