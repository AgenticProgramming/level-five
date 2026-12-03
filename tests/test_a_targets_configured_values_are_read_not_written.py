"""Independent validation for the rule this story leaves standing: the values
a target configures in its tracker block are read by the tests that check
them, never written into them.

Written from the story's acceptance criteria rather than from the
implementation. The subjects are kept apart deliberately:

  * **the shape, not the values.** What is asserted is *how* the suite comes to
    know this target's board — no board-naming value is bound to a string
    literal, and no module but the one deriving them binds one at all — rather
    than whether any particular string appears anywhere. A search of the suite for a
    configured value would break the very rule it is meant to hold: this
    target's project is a short string that occurs innocently all over the
    suite, and the name of its Status field is an ordinary English word that
    occurs as a heading in another module's prose. Whether an unrelated test
    happens to contain the string a target chose is not a property of the
    harness, so a value search could not promise that changing a value keeps
    the suite green — which is the promise this module exists to make.

  * **the modules it covers, discovered rather than listed.** `tests/` is
    parsed, and a module is covered when it imports one of the derived board
    values from the module that derives them. A listing written here would go
    stale the moment a module lands that nobody added to it. What this way of
    looking cannot see is stated rather than implied: a module that pins a
    board value *without* importing the derivation is outside the set this
    module discovers, and nothing here reports it. That is the cost of refusing
    to search test sources for values, and it is the cheaper of the two costs.

  * **this repository's tracker block, as a live harness artifact.** The
    `tracker:` block in `.harness/config.yaml` is what this target has
    configured, so it is the subject of the assertions that name it: each
    board-naming setting it declares must be non-empty, because a target that
    has configured no board would otherwise pass every board assertion in the
    suite vacuously — which is what happened when the item job carried no
    project for weeks and reported a failure for every status move it was
    asked to make.

  * **the drive, on two configurations.** The adapter is run on this
    repository's block alone and must file onto the board it declares. It is
    run the same way on a block whose board settings have been replaced with
    invented values and must file onto *those* — so what is asserted is that
    the adapter follows its configuration, rather than that it agrees with a
    number written down beside it.

  * **the triage a configuration declares, on the same two.** Which categories
    a filing defers for, which paths override that, and what the two columns
    are called are configured values like the rest, so they are read the same
    way and driven the same way: the invented block declares a deferring list
    that is every category this target does *not* defer, and the column each
    brief reaches is that block's, by that block's list. A suite that had
    learned this target's triage rather than read it files the third case in
    the wrong column.

Every absence asserted here carries a demonstration that it can fail:

  * "no covered module binds a board value to a string literal" sits beside the
    same scan over each of those modules' own source with such a binding
    planted in it, and beside a planted axis whose field name is a literal,
    both of which the same scan reports;
  * "no covered module binds a value read from the adapter's declaration to a
    string literal" sits beside the same scan over a planted binding of each
    such name, which reports it;
  * "every board setting this repository's block declares is non-empty" sits
    beside the same derivation over a block declaring an empty one, which
    refuses it;
  * "the board the adapter files onto is the board its settings declare" sits
    beside a block declaring invented values, driven identically, which files
    onto the invented board.

Nothing here reaches a network: the adapter is run in process against the fake
`gh` that `tests/conftest.py` wrote, and the invented values are this module's
own inventions rather than any board that exists.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import conftest
import test_filed_query
from test_filed_query import (  # noqa: F401 - shared idioms and fixtures
    A_REVIEW_COLUMN_APART,
    BOARD_SETTINGS,
    CLASSIFICATION,
    COLUMN_SETTINGS,
    DEFERRED_COLUMN_SETTING,
    DEFERRING_CATEGORIES_SETTING,
    ITEM_BRANCH_OPTION_SETTINGS,
    LIST_SETTINGS,
    OVERRIDING_PREFIXES_SETTING,
    PROJECT_OWNER_SETTING,
    PROJECT_SETTING,
    REPO_ROOT,
    REVIEW_COLUMN_SETTING,
    STATUS_FIELD_SETTING,
    STATUS_OPTION_SETTING,
    THIS_REPOSITORY,
    THIS_REPOSITORYS_BLOCK,
    a_filed_brief,
    declared_values,
    gh_column_key,
    ledger_state,
    run_the_sync,
    settings_of,
    stub_tracker,
    this_targets,
)

TESTS_DIR = REPO_ROOT / "tests"

#: The module that reads this repository's block — taken off the module object
#: rather than spelled here, so a rename that was not carried through is an
#: import that fails rather than a scan that quietly matches nothing.
DERIVATION_MODULE = test_filed_query.__name__
DERIVING_SOURCE = Path(test_filed_query.__file__)

#: How the suite names a value belonging to the board *this* target files
#: against. A Python binding convention rather than a configured value, which
#: is why it can be written here: what may not be written down is what the
#: values are, and this says only what they are called.
BOARD_VALUE_PREFIX = "THIS_TARGETS_"
BOARD_VALUE_NAMES = tuple(sorted(
    name for name in vars(test_filed_query) if name.startswith(BOARD_VALUE_PREFIX)))

#: The names the derivation also holds the adapter's declared defaults and
#: this repository's whole block under. They name no board, but a string bound
#: to one of them is a copy of a configured or declared value written beside
#: the declaration it was read from, so the scan for a written-down value
#: covers them as well. Read off the derivation's own objects by identity
#: rather than spelled here.
DERIVED_NAMES = tuple(sorted(
    name for name, value in vars(test_filed_query).items()
    if value is test_filed_query.DEFAULTS
    or value is test_filed_query.DECLARED_SETTINGS
    or value is test_filed_query.THIS_REPOSITORYS_BLOCK
    or value is test_filed_query.THIS_REPOSITORYS_SETTINGS))

#: The classification table's rows, and where in one of them the board's own
#: name for a column sits. Read off the tuple type rather than counted here, so
#: an axis that gained a part is a position resolved afresh.
AXIS_TYPE = test_filed_query.Axis.__name__
FIELD_NAME_POSITION = test_filed_query.Axis._fields.index("field_name")


# --------------------------------------------------------------------------
# 1. Which modules this holds, discovered by reading imports
# --------------------------------------------------------------------------


def imports_the_derived_values(source: str) -> bool:
    """Whether one module reads its board values from the derivation."""
    return any(
        isinstance(node, ast.ImportFrom) and node.module == DERIVATION_MODULE
        and any(alias.name in BOARD_VALUE_NAMES for alias in node.names)
        for node in ast.walk(ast.parse(source)))


def tracker_facing_modules(directory: Path) -> list[Path]:
    """Every module under `directory` this rule covers, and the deriving one.

    Discovery rather than a listing, and taking the directory as a parameter so
    the same discovery the live suite is held to is the one that can be run
    over a directory built to contain something.
    """
    found = [path for path in sorted(Path(directory).glob("test_*.py"))
             if imports_the_derived_values(path.read_text(encoding="utf-8"))]
    deriving = Path(directory) / DERIVING_SOURCE.name
    return ([deriving] if deriving.is_file() else []) + found


COVERED = tracker_facing_modules(TESTS_DIR)

# The scans below are over something: the deriving module and more than one
# module importing its values, which a discovery that found nothing, or no
# value to look for, would leave them silent about.
assert DERIVING_SOURCE in COVERED, [path.name for path in COVERED]
assert len([path for path in COVERED if path != DERIVING_SOURCE]) > 1, \
    [path.name for path in COVERED]


def test_the_discovery_leaves_a_module_that_imports_nothing_of_the_kind_alone(
        tmp_path):
    """The control for the discovery: it decides by what a module imports.

    A module importing something else from the same module is not covered, and
    one importing a board value is — so "covered" is a property of the import
    rather than of the file being under `tests/`.
    """
    (tmp_path / "test_unrelated.py").write_text(
        f"from {DERIVATION_MODULE} import ledger_state\n", encoding="utf-8")
    assert tracker_facing_modules(tmp_path) == []

    (tmp_path / "test_covered.py").write_text(
        f"from {DERIVATION_MODULE} import {BOARD_VALUE_NAMES[0]}\n",
        encoding="utf-8")
    assert [path.name for path in tracker_facing_modules(tmp_path)] == [
        "test_covered.py"]


# --------------------------------------------------------------------------
# 2. In each of them, no board value is written
# --------------------------------------------------------------------------


def _carries_a_string(node: ast.AST) -> bool:
    return any(isinstance(inner, ast.Constant) and isinstance(inner.value, str)
               for inner in ast.walk(node))


def _axis_field_name(node: ast.Call) -> ast.expr | None:
    """What one construction of the classification table names its column."""
    for keyword in node.keywords:
        if keyword.arg == test_filed_query.Axis._fields[FIELD_NAME_POSITION]:
            return keyword.value
    if len(node.args) > FIELD_NAME_POSITION:
        return node.args[FIELD_NAME_POSITION]
    return None


def board_values_written_down(source: str) -> list[tuple[str, int]]:
    """Every place in one module where a board value is a string rather than a
    reading: the name and the line.

    Two shapes, because a board value reaches the suite two ways. One is a
    binding of one of the derived names, or of a name the adapter's
    declaration is held under; the other is a row of the classification
    table, whose column name is the board's and whose other parts — what the
    payload calls the field, and what the adapter calls the setting — are not.
    """
    written = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = (node.targets if isinstance(node, ast.Assign)
                       else [node.target])
            names = [one.id for one in targets if isinstance(one, ast.Name)]
            for name in names:
                if name in BOARD_VALUE_NAMES + DERIVED_NAMES \
                        and node.value is not None \
                        and _carries_a_string(node.value):
                    written.append((name, node.lineno))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id == AXIS_TYPE:
            named = _axis_field_name(node)
            if named is not None and isinstance(named, ast.Constant) \
                    and isinstance(named.value, str):
                written.append((AXIS_TYPE, node.lineno))
    return sorted(written)


@pytest.mark.parametrize("module", COVERED, ids=lambda path: path.name)
def test_no_covered_module_writes_a_board_value_down(module: Path):
    """The rule itself, module by module."""
    found = board_values_written_down(module.read_text(encoding="utf-8"))
    assert found == [], (module.name, found)


#: A binding of a board value to a string, and a row of the classification
#: table naming a column with one. Both are what this module exists to catch,
#: written here — they are invented values rather than this target's — and
#: appended to each covered module's own source, so what is scanned is still
#: that module.
PLANTED_BINDING = '\n{name} = "an invented board"\n'
PLANTED_AXIS = (
    '\nA_PROBE = ' + AXIS_TYPE + f'("category", "{CLASSIFICATION[0].setting}",\n'
    '                  "An Invented Column", ())\n')


@pytest.mark.parametrize("module", COVERED, ids=lambda path: path.name)
def test_the_same_scan_reports_a_binding_planted_in_that_module(module: Path):
    """The negative control every one of the absences above needs: the scan is
    shown reporting what it is looking for, in the real source of the module it
    has just been silent about."""
    source = module.read_text(encoding="utf-8")
    name = BOARD_VALUE_NAMES[0]

    planted = source + PLANTED_BINDING.format(name=name)
    assert [one for one, _ in board_values_written_down(planted)] == [name]

    with_an_axis = source + PLANTED_AXIS
    assert [one for one, _ in board_values_written_down(with_an_axis)] == \
        [AXIS_TYPE]


@pytest.mark.parametrize("name", DERIVED_NAMES)
@pytest.mark.parametrize("module", COVERED, ids=lambda path: path.name)
def test_the_same_scan_reports_a_declared_value_copied_into_that_module(
        module: Path, name: str):
    """The control for the names the adapter's declaration is held under: a
    string bound to one of them, planted in each covered module's own source,
    is reported by the scan that is silent about the real source."""
    planted = module.read_text(encoding="utf-8") + \
        PLANTED_BINDING.format(name=name)
    assert [one for one, _ in board_values_written_down(planted)] == [name]


def test_the_derivation_holds_the_declared_values_under_names_the_scan_covers():
    """The scan above is over something: the derivation holds the adapter's
    defaults and this repository's block under names, and the names were
    found."""
    assert DERIVED_NAMES, "the derivation holds no declared value by a name"
    assert "DEFAULTS" in DERIVED_NAMES


# --------------------------------------------------------------------------
# 3. Only the deriving module binds them
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "module", [path for path in COVERED if path != DERIVING_SOURCE],
    ids=lambda path: path.name)
def test_an_importing_module_binds_no_board_value_of_its_own(module: Path):
    """One reading, so the modules cannot disagree about the board.

    An importing module may use the values and may not bind them: a second
    binding, however it was written, is a second answer available to that
    module alone.
    """
    bound = [node.lineno
             for node in ast.walk(ast.parse(module.read_text(encoding="utf-8")))
             if isinstance(node, ast.Assign)
             for target in node.targets
             if isinstance(target, ast.Name) and target.id in BOARD_VALUE_NAMES]
    assert bound == [], (module.name, bound)


# --------------------------------------------------------------------------
# 4. This repository's block declares a board, and a block declaring another
#    one is followed
# --------------------------------------------------------------------------


def test_every_board_setting_this_repositorys_block_declares_is_non_empty():
    """What the writing-down used to be for.

    Every other board test in the suite sets the adapter's settings, so a block
    whose board settings were empty would pass all of them while this target
    filed against no board at all. This is the claim that stands against that,
    and it names no value.
    """
    for name in BOARD_SETTINGS:
        assert this_targets(name), name


def emptied(name: str) -> dict:
    """The adapter's settings as this repository's block reads with `name` set
    to nothing, a list setting to an empty list."""
    nothing = [] if isinstance(test_filed_query.DEFAULTS[name], tuple) else ""
    return conftest.tracker_settings(**{**THIS_REPOSITORYS_BLOCK,
                                        name: nothing})


def test_the_same_derivation_refuses_a_block_declaring_an_empty_setting():
    """The negative control the assertion above needs: the derivation is shown
    refusing what it is looking for, over this repository's block with one
    setting emptied."""
    for name in BOARD_SETTINGS:
        settings = emptied(name)
        assert not settings[name], name
        with pytest.raises(AssertionError):
            this_targets(name, settings)
        # The rest of that block is untouched, so the refusal is about the one
        # setting rather than about a rewriting that broke the reading.
        for other in BOARD_SETTINGS:
            if other != name:
                assert this_targets(other, settings), (name, other)


#: A board this target does not have. Every board-naming setting gets one, so
#: a block declaring these has nothing whatever in common with this
#: repository's own board — which is what makes "the values that took effect
#: are the ones it declares" a statement about the configuration rather than
#: about a coincidence.
#: The categories a block declaring another triage defers: every category the
#: brief schema allows that this target does *not* defer. Derived rather than
#: written, so it is a different list by construction — and the brief the
#: drives below file, which this target reviews, is one that block defers.
INVENTED_DEFERRING = tuple(
    value for value in declared_values("category")
    if value not in this_targets(DEFERRING_CATEGORIES_SETTING))

#: A prefix no path this module files under, so a block declaring it overrides
#: on the path this module builds from it and on nothing else.
INVENTED_PREFIX = "an-invented-prefix/"

INVENTED = {
    PROJECT_SETTING: "4219",
    PROJECT_OWNER_SETTING: "@an-owner-this-target-is-not",
    STATUS_FIELD_SETTING: "Stage",
    STATUS_OPTION_SETTING: "Intake",
    REVIEW_COLUMN_SETTING: "Needs A Person",
    DEFERRED_COLUMN_SETTING: "Not Yet",
    DEFERRING_CATEGORIES_SETTING: list(INVENTED_DEFERRING),
    OVERRIDING_PREFIXES_SETTING: [INVENTED_PREFIX, "another-invented-one/"],
    **{one.setting: f"An Invented {one.payload_field.title()}"
       for one in CLASSIFICATION},
    **{name: f"An Invented {name.replace('_', ' ').title()}"
       for name in ITEM_BRANCH_OPTION_SETTINGS},
}

# The drive of a block declaring these is about the configuration only if they
# name a board this target does not have: a value for every board setting,
# none empty and none the value this target declares.
assert set(INVENTED) == set(BOARD_SETTINGS), \
    sorted(set(INVENTED) ^ set(BOARD_SETTINGS))
assert not [name for name, invented in INVENTED.items()
            if not invented or invented == this_targets(name)], INVENTED


def a_board_named_by(ledger: Path, values: dict) -> str:
    """Re-name the fake's board to the one a block declaring `values` files onto.

    Renamed by role, so what the fake offers is the board the block declares
    and nothing else: the Status field and each classification field take the
    name the block declares for that field, the project and its owner re-key
    the project, and the Status field's options are rebuilt from the columns
    the block declares. Every other option stays as the board had it, so a
    value of one role never renames a name of another — a project number that
    happens to spell a severity leaves that severity's option alone. Returned
    as the key it now answers to.

    The Status field's own options are rebuilt rather than renamed. A rename
    is a map from the name the board spells to the name the block declares, and
    this target declares one name for two of its columns — the column a block
    that routes nothing files at is the column it reviews in — so the map
    would carry one key with two answers and silently keep whichever came
    last. Rebuilt, the board offers exactly one option per column the block
    declares.

    `values` may name only settings that name a board field or a board
    column: the two lists the routing decides with name neither, and a list
    handed to a rename would be a column nothing calls a column.
    """
    assert not [name for name in values if name in LIST_SETTINGS], \
        "a list the routing decides with is not the name of anything on a board"
    state = ledger_state(ledger)
    field_names = {this_targets(name): values[name]
                   for name in (STATUS_FIELD_SETTING,) + tuple(
                       one.setting for one in CLASSIFICATION)}
    columns = dict.fromkeys(
        values[name]
        for name in COLUMN_SETTINGS + ITEM_BRANCH_OPTION_SETTINGS)
    board = state["projects"].pop(
        f"{this_targets(PROJECT_OWNER_SETTING)}/"
        f"{this_targets(PROJECT_SETTING)}")
    for field in board["fields"]:
        if field["name"] == this_targets(STATUS_FIELD_SETTING):
            field["options"] = [
                {"id": f"opt-invented-{index}", "name": name}
                for index, name in enumerate(columns)]
        field["name"] = field_names.get(field["name"], field["name"])
    key = f"{values[PROJECT_OWNER_SETTING]}/{values[PROJECT_SETTING]}"
    state["projects"][key] = board
    ledger.write_text(json.dumps(state), encoding="utf-8")
    return key


#: What `a_board_named_by` may be handed: the settings that name something a
#: board has. The two lists are left out, which is the whole of what makes the
#: invented block's routing a property of that block rather than of the fake.
NAMES_ON_A_BOARD = {name: value for name, value in INVENTED.items()
                    if name not in LIST_SETTINGS}


def the_item_filed_onto(ledger: Path, key: str) -> dict:
    items = ledger_state(ledger)["projects"][key]["items"]
    assert len(items) == 1, items
    return items[0]


def drive_on_the_settings_alone(tmp_path: Path, environment: dict, brief: dict,
                                settings: dict):
    """One filing by the adapter on `settings` and nothing else.

    No override is handed beside them, which is the whole claim: the board
    reached is the one the settings declare rather than one this module handed
    the run.
    """
    return run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                        key="k-declared", payload=brief, settings=settings)


def test_this_repositorys_block_files_onto_the_board_it_declares(tmp_path):
    """The property this target already had, kept: driven on its block alone,
    the adapter files against its own project and lands in its own column,
    with each classification written into the column it names.

    The column is the one the routing reaches for a brief whose category no
    list defers and whose paths override nothing, which is what this brief is.
    This target may declare that column as its status option, so that this
    landing is the routing rather than the routing switched off is held by the
    block below, which declares a review column of its own.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()

    result = drive_on_the_settings_alone(tmp_path, environment, brief,
                                         settings_of(THIS_REPOSITORY))

    assert result.returncode == 0, result.stderr
    filed = the_item_filed_onto(
        ledger, f"{this_targets(PROJECT_OWNER_SETTING)}/"
                f"{this_targets(PROJECT_SETTING)}")
    assert filed[gh_column_key(this_targets(STATUS_FIELD_SETTING))] == \
        this_targets(REVIEW_COLUMN_SETTING)
    for one in CLASSIFICATION:
        assert filed.get(gh_column_key(this_targets(one.setting))) == \
            str(brief[one.payload_field]), one.setting


def test_a_block_reviewing_apart_from_its_status_option_files_in_its_review_column(
        tmp_path):
    """The review column, told apart from the column a block that routes
    nothing files at.

    This repository's block differing only in a review column of its own — one
    the board the fake seeds offers, beside the block's status option — is
    driven alone over the same brief, whose category no list defers. It must
    land in that review column: a block whose routing had been switched off
    would land at its status option, which here is another column.
    """
    environment, ledger = stub_tracker(tmp_path)
    settings = settings_of(THIS_REPOSITORY,
                           **{REVIEW_COLUMN_SETTING: A_REVIEW_COLUMN_APART})
    review = this_targets(REVIEW_COLUMN_SETTING, settings)
    assert review != this_targets(STATUS_OPTION_SETTING, settings), settings

    result = drive_on_the_settings_alone(tmp_path, environment,
                                         a_filed_brief(), settings)

    assert result.returncode == 0, result.stderr
    filed = the_item_filed_onto(
        ledger, f"{this_targets(PROJECT_OWNER_SETTING, settings)}/"
                f"{this_targets(PROJECT_SETTING, settings)}")
    assert filed[gh_column_key(this_targets(STATUS_FIELD_SETTING,
                                            settings))] == review


def test_a_block_declaring_an_invented_board_files_onto_that_one(tmp_path):
    """The mocked configuration, and the control the test above needs.

    Identical drive, identical fake, a block differing from this repository's
    in every value its board settings declare — and every value that takes
    effect is the invented one. Green above therefore says the adapter follows
    its configuration, rather than that this module and that file happen to
    agree about a number.

    The column is that block's deferred one: this brief carries a category
    *this* target reviews, and the invented deferring list is every category
    this target does not defer, so a filing that lands anywhere else is one
    following a list written somewhere other than the settings being driven.
    """
    environment, ledger = stub_tracker(tmp_path)
    key = a_board_named_by(ledger, NAMES_ON_A_BOARD)
    brief = a_filed_brief()
    assert brief["category"] in INVENTED_DEFERRING, brief["category"]

    result = drive_on_the_settings_alone(
        tmp_path, environment, brief, conftest.tracker_settings(**INVENTED))

    assert result.returncode == 0, result.stderr
    filed = the_item_filed_onto(ledger, key)
    assert filed[gh_column_key(INVENTED[STATUS_FIELD_SETTING])] == \
        INVENTED[DEFERRED_COLUMN_SETTING]
    for one in CLASSIFICATION:
        assert filed.get(gh_column_key(INVENTED[one.setting])) == \
            str(brief[one.payload_field]), one.setting


#: Which column a block declaring the invented triage files each kind of brief
#: into: a category that block defers with no overriding path, the same
#: category under a path that block overrides on, and a category that block's
#: list does not name — which is one *this* target defers, so a filing that
#: landed in the deferred column here would be following this target's list
#: rather than the settings being driven.
INVENTED_ROUTING = [
    pytest.param(INVENTED_DEFERRING[0], ("src/app.py",),
                 DEFERRED_COLUMN_SETTING, id="that-blocks-deferring-list"),
    pytest.param(INVENTED_DEFERRING[0], (f"{INVENTED_PREFIX}a-file.md",),
                 REVIEW_COLUMN_SETTING, id="that-blocks-overriding-prefix"),
    pytest.param(this_targets(DEFERRING_CATEGORIES_SETTING)[0],
                 ("src/app.py",), REVIEW_COLUMN_SETTING,
                 id="a-category-only-this-target-defers"),
]


@pytest.mark.parametrize("category,paths,expected", INVENTED_ROUTING)
def test_a_block_declaring_another_triage_routes_by_its_own(
        category, paths, expected, tmp_path):
    """The routing follows the configuration rather than something written
    beside it.

    A block declaring a different deferring list, different overriding
    prefixes and invented column names is driven alone against a fake board
    renamed to match, and the column each brief reaches is one that block
    declares, chosen by the list that block declares. A suite that had learned
    this target's triage rather than read it would put the third case in the
    deferred column.
    """
    environment, ledger = stub_tracker(tmp_path)
    key = a_board_named_by(ledger, NAMES_ON_A_BOARD)

    result = drive_on_the_settings_alone(
        tmp_path, environment,
        {**a_filed_brief(), "category": category, "paths": list(paths)},
        conftest.tracker_settings(**INVENTED))

    assert result.returncode == 0, result.stderr
    filed = the_item_filed_onto(ledger, key)
    assert filed[gh_column_key(INVENTED[STATUS_FIELD_SETTING])] == \
        INVENTED[expected]
