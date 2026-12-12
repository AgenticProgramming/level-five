"""What a brief is filed under, defined once because there are several producers.

The Inspector reads a scope of a target's code deliberately and files what it
finds; an assist session files a brief a developer asked for; a planning
session files a brief for each gap its plan leaves; and the harness files a
brief for a story planned from typed request text, composed from the plan
itself. All of them file the same artifact, and all must file it under the
same name — so this module holds the kind, the bare-path rule, the identity
and the payload, and no producer derives any of them for itself.

**That is the whole reason this module exists.** An identity derived twice is
two derivations that agree today, and the first time they stop agreeing the
same piece of work is filed twice: once by whoever noticed it by hand and again
by every inspection that follows, with nothing local able to notice, because a
landed entry drops the payload the comparison would have needed. The cost of
one shared derivation is one import; the cost of two is a duplicate a human
reconciles.

**The identity carries the mechanically stable parts of a brief and never its
prose.** Kind, category, sorted bare paths and slug; not the title, not the
body, not the severity, not the confidence. Those are the parts a writer
rephrases and re-rates between two writings of one piece of work, and an
identity carrying them is an identity that drifts.

**The paths a brief carries are bare repository-relative paths.** Each
built-in adapter's sync job writes one marker per entry of the payload's
paths, and its query job looks for the marker of a bare path — the GitHub
adapter by searching for it or, for a large scope, by reading it out of every
filed brief, the GitLab adapter by reading it out of each open or rejected
brief — as a command for another tracker is asked to, so a path
carrying a line number would be filed under a marker no scoped query ever asks
for, and the dedupe both producers depend on would silently never match. The
line is not lost: file:line evidence is the evidentiary standard and it lives
in the body, where a person reads it rather than a script searching for it.

**A brief may already be filed under more than one identity.** A kind's name
is part of the identity, and a list of kinds can be edited, so a brief filed
under a kind since renamed or removed carries an identity this brief's own no
longer matches. `identities` gives the brief's own identity first and then the
same identity once per other name its kind is given, which is what every check
for whether a brief is already filed asks about. New briefs are still filed
under their own identity alone.

**Nothing here hashes anything.** `outbox.identity_key` is the only derivation
of a key in the harness and `outbox.enqueue` is the only way a brief reaches
the queue; this module says what goes into that derivation and nothing about
how it is made.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import schema_validator

#: The vocabulary a brief's category is drawn from, named once.
CATEGORY_VOCABULARY = "brief-categories"

#: What both producers file. Part of every identity, so an entry either of them
#: wrote is distinguishable from any other producer's without reading its
#: payload — which a landed entry no longer has.
KIND = "story-brief"


def bare_path(path: str) -> str:
    """One path with any line-level suffix taken off it.

    `orchestration/inspection.py:42` and `…:42:7` both become the file. The
    reason is mechanical rather than stylistic and is stated in this module's
    docstring: a path filed with a line number is invisible to every scoped
    query that follows.
    """
    head = path.strip()
    while True:
        stem, separator, tail = head.rpartition(":")
        if not separator or not tail.isdigit() or not stem:
            return head
        head = stem


def bare_paths(brief: dict) -> tuple[str, ...]:
    """The paths a brief is about: bare, deduplicated and sorted.

    Sorted and deduplicated because they are part of the identity, and an
    identity that depended on the order a writer happened to put two paths in
    would file one piece of work twice.
    """
    declared = brief.get("paths") or []
    return tuple(sorted({
        bare_path(one) for one in declared
        if isinstance(one, str) and one.strip()
    }))


def identity(brief: dict) -> dict:
    """What a brief is filed under, and nothing else.

    The kind, the category, the sorted bare paths and the slug. Two briefs
    carrying those four alike are the same piece of work however differently
    they are written, which is what makes a brief a developer filed by hand and
    a finding the Inspector reported land on one key.
    """
    return {
        "kind": KIND,
        "category": brief["category"],
        "paths": list(bare_paths(brief)),
        "slug": brief["slug"],
    }


def identities(brief: dict, other_names: tuple[str, ...] = ()) -> tuple[dict, ...]:
    """The identities a brief may already be filed under: its own first, then
    the same identity once per other name its kind is given.

    A kind's name is part of the identity, so a brief filed under a kind since
    renamed or removed was filed under an identity this brief's own no longer
    matches. The other names are what the caller has learned it may have been
    filed under — the names the list of kinds records the brief's kind as
    replacing, and at filing time any kind the tracker reported for an item
    about the brief's paths that the list does not account for. Each other
    identity differs from the brief's own in its category alone, so what an
    identity is made of is unchanged; a name equal to the brief's own kind, or
    given twice, adds nothing. Nothing here hashes: a caller derives every key
    from these through `outbox.identity_key`.
    """
    own = identity(brief)
    found = [own]
    seen = {own["category"]}
    for name in other_names:
        if not isinstance(name, str) or not name or name in seen:
            continue
        seen.add(name)
        found.append({**own, "category": name})
    return tuple(found)


@dataclass(frozen=True)
class KindList:
    """What the list of kinds says about names, read once for a filing.

    `accounted` is every name the list accounts for — its kinds and the names
    they recorded replacing. `replaced` maps a kind to the names it replaced,
    and `replacing` maps a replaced name to the kind that replaced it. `file`
    is the list's file, which a report names when it says where to record a
    name. The answers are the vocabulary reader's, read through it here rather
    than parsed a second time.
    """

    accounted: frozenset = frozenset()
    replaced: dict = field(default_factory=dict)
    replacing: dict = field(default_factory=dict)
    file: Path | None = None


def kind_list(
    harness_root: Path | None = None, kinds_file: Path | None = None
) -> KindList | None:
    """The list of kinds a brief is filed under, or None where it cannot be read.

    Read afresh on every call and cached nowhere, so a name recorded between
    two filings is used by the second. Raises nothing: a list that cannot be
    loaded is a list whose accounting is unknown, so nothing is tried as an
    old name and no kind is reported as unaccounted — and the paths that hold
    a brief to its shape refuse an unloadable list on their own terms.

    Every answer is the vocabulary reader's own — which names the list
    accounts for, which names a kind replaced and which kind replaced a name —
    so this module states no rule of its own for either. `kinds_file` is the
    target's own list where its configuration names one; supplying none reads
    the harness's list, as the schema a brief is held to does.
    """
    try:
        kinds = schema_validator.vocabulary_names(
            CATEGORY_VOCABULARY, harness_root, kinds_file)
        accounted = schema_validator.accounted_names(
            CATEGORY_VOCABULARY, harness_root, kinds_file)
        replaced = {
            kind: schema_validator.replaced_names(
                kind, CATEGORY_VOCABULARY, harness_root, kinds_file)
            for kind in kinds
        }
        replacing = {
            old: schema_validator.replacing_kind(
                old, CATEGORY_VOCABULARY, harness_root, kinds_file)
            for old in sorted(accounted - set(kinds))
        }
    except (OSError, ValueError):
        return None
    return KindList(
        accounted=accounted,
        replaced=replaced,
        replacing=replacing,
        file=kinds_file or schema_validator.vocabulary_file(
            CATEGORY_VOCABULARY, harness_root),
    )


@dataclass(frozen=True)
class UnaccountedKind:
    """A kind the tracker reported items filed under that the list of kinds
    neither declares nor records as replaced, with the keys of those items."""

    kind: str
    items: tuple[str, ...] = ()


def _about(item, paths: set) -> bool:
    """Whether a reported item is about any of `paths`.

    An item reporting no paths is taken to be about all of them: the command
    may know an item matched without being able to say on which path, and
    trying its kind as an old name costs a key that matches only where the
    whole identity does.
    """
    reported = getattr(item, "paths", ()) or ()
    return not reported or bool(paths & set(reported))


def unaccounted_kinds(items, kinds: KindList | None,
                      paths=None) -> tuple[UnaccountedKind, ...]:
    """The kinds reported for `items` that `kinds` does not account for.

    The one place a filing works out which reported kinds the list does not
    account for, from the filed query's answer and the list's accounting;
    every filing path asks it. In the order the kinds were first reported,
    each with the keys of the items filed under it. An item reporting no kind
    contributes nothing, and a list that could not be read accounts for
    nothing knowable, so nothing is reported. `paths`, where given, narrows
    the items to those about any of them.
    """
    if kinds is None:
        return ()
    wanted = None if paths is None else set(paths)
    found: dict = {}
    for item in items or ():
        kind = getattr(item, "category", "") or ""
        if not kind or kind in kinds.accounted:
            continue
        if wanted is not None and not _about(item, wanted):
            continue
        found.setdefault(kind, []).append(getattr(item, "key", ""))
    return tuple(
        UnaccountedKind(kind=kind, items=tuple(dict.fromkeys(keys)))
        for kind, keys in found.items()
    )


def merged(*groups) -> tuple[UnaccountedKind, ...]:
    """Several answers' unaccounted kinds as one, each kind once with every
    item it was reported for, in first-reported order."""
    found: dict = {}
    for group in groups:
        for one in group or ():
            found.setdefault(one.kind, []).extend(one.items)
    return tuple(
        UnaccountedKind(kind=kind, items=tuple(dict.fromkeys(keys)))
        for kind, keys in found.items()
    )


def other_names(brief: dict, kinds: KindList | None, items=()) -> tuple[str, ...]:
    """The other names a brief may already be filed under.

    The names the list records the brief's kind as replacing, then each kind
    the tracker reported for an item about the brief's paths that the list
    does not account for. What the identities checked are made from; a list
    that could not be read gives none.
    """
    if kinds is None:
        return ()
    names = list(kinds.replaced.get(brief.get("category"), ()))
    for one in unaccounted_kinds(items, kinds, bare_paths(brief)):
        names.append(one.kind)
    return tuple(dict.fromkeys(names))


def unaccounted_report(unaccounted, kinds: KindList | None) -> tuple[str, ...]:
    """One sentence per unaccounted kind, saying how to account for it.

    The words every filing report uses, written once: the kind, the items
    filed under it, and that it is accounted for by recording it as a name the
    kind that took over its work replaced, in the list's file. Nothing is held
    back on its account, and the sentence says so.
    """
    where = str(kinds.file) if kinds is not None and kinds.file else (
        f"the {CATEGORY_VOCABULARY} vocabulary")
    return tuple(
        f"the tracker reports {', '.join(one.items) or 'items'} filed under "
        f"{one.kind!r}, a kind the list of kinds neither declares nor records "
        f"as replaced; briefs about the same paths were asked about under it "
        f"too and nothing was held back on its account. To account for it, "
        f"record {one.kind!r} under \"{schema_validator.ENTRY_REPLACES}\" on "
        f"the kind that took over its work, in {where}"
        for one in unaccounted
    )


def payload(brief: dict, scope: str = "") -> dict:
    """What is filed with a brief: the brief, with its paths made bare.

    `scope` is where the brief came from. That is a part of the tree for a
    broad inspection, which passes its own scope; it is an account of what
    produced the brief for a producer that is not reading a part of the tree at
    all, such as an inspection of what one story changed; and it is empty for a
    brief nothing scoped, which is every brief a developer files by hand. It is
    payload rather than identity in every one of those cases, so a brief about
    one file files under the same key whichever producer found it — which is
    what stops one mode's findings and another's dividing the dedupe.

    Everything here is JSON-serializable by construction: it came out of a JSON
    document and the fields added to it are strings, which matters because the
    outbox coerces nothing and a value it cannot render is an item it drops.
    """
    return {
        **brief,
        "kind": KIND,
        "scope": scope,
        "paths": list(bare_paths(brief)),
    }


#: The field a brief names what it waits on under.
BLOCKED_BY = "blocked_by"


def resolve_blockers(brief: dict, own_key: str, target_root: Path,
                     harness_root: Path | None = None) -> tuple[list, str]:
    """What a brief's `blocked_by` names, resolved, or why it cannot be filed.

    The one check brief filing and the inspection's filing hold a brief to.
    Returns `(waits_on, problem)`: `waits_on` is what the outbox entry
    records (`outbox.WAITS_ON`), and `problem` is empty where every entry
    passed. Each entry names exactly one of `key` — an item already filed,
    opaque and unchecked as every key is — or `slug`, another brief this
    harness holds (queued, being sent or landed). A slug must name exactly
    one such brief, read through the reading `outbox.local_index` makes of
    the receipt index, the queue and the in-flight directory, and that brief
    may be neither this one (`own_key`) nor one that already waits on this
    one, directly or through others. A brief naming nothing passes with
    nothing to record.
    """
    import outbox

    named = brief.get(BLOCKED_BY)
    if not named:
        return [], ""
    if not isinstance(named, list):
        return [], f"{BLOCKED_BY} is not a list"
    waits_on: list = []
    held = None
    for position, one in enumerate(named, 1):
        said = f"{BLOCKED_BY} entry {position}"
        fields = one if isinstance(one, dict) else {}
        key = fields.get("key")
        slug = fields.get("slug")
        has_key = isinstance(key, str) and bool(key.strip())
        has_slug = isinstance(slug, str) and bool(slug.strip())
        if has_key == has_slug:
            return [], (f"{said} must name exactly one of key or slug, and it "
                        f"names {'both' if has_key else 'neither'}")
        if has_key:
            waits_on.append({"key": key})
            continue
        if held is None:
            held, problem = outbox.held_entries(target_root, harness_root)
            if problem:
                return [], (f"{said} names the slug '{slug}', and the briefs "
                            f"this harness holds could not be read: {problem}")
        matches = sorted({entry["key"] for entry in held
                          if isinstance(entry.get("identity"), dict)
                          and entry["identity"].get("slug") == slug})
        if not matches:
            return [], (f"{said} names the slug '{slug}', which names no brief "
                        "this harness holds (queued, being sent or landed)")
        if len(matches) > 1:
            return [], (f"{said} names the slug '{slug}', which names more than "
                        f"one brief this harness holds: {', '.join(matches)}")
        if matches[0] == own_key:
            return [], f"{said} names the slug '{slug}', which is this brief itself"
        if _waits_on(matches[0], own_key, held):
            return [], (f"{said} names the slug '{slug}', a brief that already "
                        "waits on this one, directly or through others")
        waits_on.append({"slug": slug, "entry": matches[0]})
    return waits_on, ""


def _waits_on(start: str, sought: str, held: list) -> bool:
    """Whether the held entry `start` waits on `sought`, directly or through others."""
    import outbox

    waits = {}
    for entry in held:
        records = entry.get(outbox.WAITS_ON) or []
        waits.setdefault(entry["key"], set()).update(
            one.get("entry") for one in records
            if isinstance(one, dict) and one.get("entry"))
    seen, frontier = set(), [start]
    while frontier:
        current = frontier.pop()
        if current in seen:
            continue
        seen.add(current)
        for blocker in waits.get(current, ()):
            if blocker == sought:
                return True
            frontier.append(blocker)
    return False
