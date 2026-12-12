"""story-039 validation: every configured value is proven to govern.

The keys listed in `KEY_PROOFS` below are read out of `.harness/config.yaml`.
Until this module, the
suite could not tell a key that is obeyed from a key that was moved into
configuration and then hardcoded to the same literal, because every fixture
in the repository configured the value the harness would have picked anyway.

So nothing here asserts that a key is *mentioned*. Each key is set to a value
this harness would never choose, and the harness is then observed acting on
that value. Almost every value carries the token ``xyzzy``, which makes an
accidental coincidence with anything the harness would pick impossible rather
than unlikely. The keys whose value is a *number* are exempt from that
convention, and each exemption is forced rather than chosen: the value is a
duration, a retention bound, a count of hops — parsed as one and refused or
defaulted when it is not, so a value carrying the token would prove nothing
about anything. What stands in for the token is stated at each of them in
`VARYING`: a number no harness would pick, pinned from both sides by that
key's own proof, which observes the harness obeying the bound on one side and
declining past it on the other.

* `KEY_PROOFS` maps each declared key to the node id that proves it and to
  what "proven" means for it. Most are proven **behaviourally**: the fixture
  configures the varying value and the run is observed following it. `model`,
  `permission_mode` and `allowed_tools` are handed straight to the agent
  runner and are observable nowhere else, so their proof is an
  **argument-list** assertion on the invocation the coordinator builds for a
  fake runner. `allowed_tools` covers both sites that pass it: the runner call
  and the rendered prompt. `interactive_permission_mode` is an argument-list
  proof of a different invocation. It is handed to Claude Code on the command
  line of the two sessions the harness opens at the developer's terminal, and
  no run reads it, so its proof captures those command lines from a real
  `l5-plan` and a real `l5-assist`, through the stub `claude` that
  `tests/test_workflow_proposal.py` puts on PATH, rather than from a fake
  runner.

* What the key set *is* comes from `schemas/harness-config.schema.json`,
  through `harness_config.declared_config_keys()`. The mutation control below
  runs over that set, so a key added with no proof or no mutation fails as a
  missing entry, and an AST scan of `orchestration/` and `scripts/` is held
  equal to it in both directions, so a key the harness reads and the schema
  does not declare fails. Neither is held against a second maintained list.

Every absence asserted here carries a control that constructs the violation:

* the AST scan is fed a synthetic module reading a fourteenth key, and
  reports it;
* and, the control that matters most, for **every** declared key a throwaway
  copy of `orchestration/` has that key's read replaced by the literal it
  falls back to, and that key's own proof is run there by a real pytest and
  required to go red. Every proof first runs green in an unmutated copy, so
  the red is the mutation's. A proof that set a key and asserted nothing about
  its effect would pass that unmutated run and die here.

Nothing in this module resolves a baseline out of git; the shared resolution
in `tests/conftest.py` is used where history is read at all. Nothing invokes
a model: every run below goes through a fake runner.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import agent_runner
import command_transport
import conftest
import context_assembler
import filed_query
import github_tracker
import harness_config
import inspection
import item_update
import launching
import machine_load
import outbox
import outbox_sweep
import output_check
import run_status
import schema_validator
import story_coordinator
import story_inspection
import suite_pass
import tracker
import worktrees
from agent_runner import AgentResult, CapacityStop
from test_workflow_proposal import (  # noqa: F401 - planning_harness is a
    ADDING,                           # fixture the terminal-session proof
    build_planning,                   # requests
    invocations,
    plan_on_a_terminal,
    planning_harness,
)

REPO_ROOT = Path(harness_config.__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
MODULE_NAME = Path(__file__).name
NODE_PREFIX = f"tests/{MODULE_NAME}::"

#: The declaration. Read once, here, so every comparison below is against the
#: schema rather than against a list this module maintains.
DECLARED = harness_config.declared_config_keys()

#: This repository's own configuration, which no varying value may coincide
#: with — a proof whose value is what the repository already carries would
#: pass against a hardcoded literal and prove nothing.
THIS_REPO_CONFIG = harness_config.load_config(REPO_ROOT)


# --------------------------------------------------------------------------
# The varying values, and what "proven" means for each key
# --------------------------------------------------------------------------

#: How long the pause wait fixture is configured to allow. A duration no
#: harness would choose and this repository does not configure, standing in
#: for the token the value cannot carry. The proof pins it from both sides —
#: a reset time inside it is waited for, one outside it is not — so the number
#: itself is what is being obeyed rather than merely something non-zero.
PAUSE_WAIT = 4919
WITHIN_THE_BOUND = PAUSE_WAIT - 19
BEYOND_THE_BOUND = PAUSE_WAIT + 61

#: The moment the pause wait proof's runs read as the current time, through
#: the clock `run_story` is handed, and the moment each reset time is set
#: from. Fixed, so the two offsets above are exactly the distance from the
#: decision to the reset and nothing the machine does between setting a reset
#: and deciding on it moves either one across the bound. Years in the past,
#: so a run that read the real clock instead would find every reset long gone
#: and wait for nothing, which the proof's first half reports.
PAUSE_PROOF_NOW = 1_000_000_000.0

#: How far back the retention fixture is configured to keep records. A bound no
#: harness would choose and this repository does not configure, standing in for
#: the token the value cannot carry, and pinned from both sides by the proof —
#: a record just outside it is dropped, one just inside it is kept — so the
#: number itself is what is being obeyed rather than merely something non-zero.
RETENTION_DAYS = 4363
DROPPED_AT_THE_BOUND = RETENTION_DAYS + 11
KEPT_AT_THE_BOUND = RETENTION_DAYS - 11

#: How many links of a mandate's source chain the fixture allows. Zero, and
#: the choice is forced rather than made: this deployment's lookup answers for
#: nothing, so a chain that is not a human is unresolvable at its first link
#: under every bound above zero, and zero is therefore the only bound whose
#: effect a *run* can be observed taking. It is a bound no harness would pick —
#: the default is eight and this repository configures none — and it is pinned
#: from both sides by the proof, which observes the same artifact refused for
#: the bound under it and refused for something else without it. A story whose
#: mandate names a human is unaffected by it, which is why every other fixture
#: in this module still completes with it configured.
MANDATE_DEPTH = 0

#: How long the fixture allows a sync command to run. Not a whole number of
#: seconds, which no harness would pick: the default written in harness source
#: is sixty and this repository configures a hundred and twenty. It stands in
#: for the token the value cannot carry, and the proof pins it from both sides
#: — a command that finishes inside it lands and one that runs past it is
#: killed — so the number itself is what is obeyed rather than merely
#: something non-zero.
#:
#: What makes both sides cheap *and* decisive is that the bound sits below the
#: default: a command asked to sleep for `SLEEPS_PAST_THE_BOUND` is killed at
#: the configured bound, and under the default it would finish and land. So a
#: harness that stopped reading the key fails the killed half in seconds
#: rather than after a minute of waiting.
#:
#: The bound has to leave room for a shell to be spawned, because every site
#: that observes a command *landing* needs one started and finished inside it.
#: At 1.3s it did not: this bound was the tightest of the three, five times
#: tighter than the query command's `FILED_QUERY_TIMEOUT` of 6.5 and about
#: half the item command's `ITEM_UPDATE_TIMEOUT` of 2.7, and on story-130's
#: run a loaded machine took two of those sites past it — the landing half
#: reporting inconclusive is the escape for a precondition that is genuinely
#: out of reach, not cover for a number set at the floor. It now sits among
#: those siblings rather than below both. What that costs is one sleep,
#: since `SLEEPS_PAST_THE_BOUND` has to stay above it and exactly one test
#: asks for that sleep.
#:
#: The three halves are still three tests, because the bound cannot be raised
#: far enough to make a wall-clock claim safe and raising it that far is not
#: what would make it safe: the number the transport was built with and the
#: kill past it are decided without any race, and only the landing half
#: depends on the machine — which reports inconclusive rather than failing,
#: and takes neither of the others with it.
SYNC_TIMEOUT = 5.3
SLEEPS_PAST_THE_BOUND = 12

#: The default the bound above sits below, read off the transport rather than
#: written here.
DEFAULT_SYNC_TIMEOUT = command_transport.DEFAULT_TIMEOUT_SECONDS

#: The bound the sync proofs that are *not* about the bound configure instead
#: of `SYNC_TIMEOUT` — the one for `sync_command` and the one for
#: `sweep_max_entries`. The account of why the number is made irrelevant to
#: them rather than widened is kept in one place, above
#: `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER`, and holds for this command
#: exactly as it holds for the query command.
BOUND_THE_OTHER_SYNC_PROOFS_RUN_UNDER = DEFAULT_SYNC_TIMEOUT

#: How many entries the fixture allows one sweep to attempt filing. A bound no
#: harness would pick: the default written in harness source is twenty and this
#: repository configures none. It stands in for the token the value cannot
#: carry, and its proof pins it from both sides — a queue holding more pending
#: entries than the bound has exactly the bound attempted and the remainder
#: left untouched — so the number itself is what is obeyed rather than merely
#: something non-zero.
#:
#: What makes both sides decisive is that the bound sits below the default and
#: the seeded queue sits between them: under the configured bound two entries
#: are left unattempted, and under the default every one of them would be
#: filed. So a harness that stopped reading the key fails on the count rather
#: than on anything that could also have gone wrong for another reason.
SWEEP_MAX_ENTRIES = 3
SEEDED_PENDING_ENTRIES = SWEEP_MAX_ENTRIES + 2

#: How long the fixture allows a filed-query command to run. Not a whole
#: number of seconds, which no harness would pick: the default written in
#: harness source is thirty and this repository configures none. It stands in
#: for the token the value cannot carry, and its proof pins it from both sides
#: — a command that answers inside it is heard and one that runs past it is
#: killed — so the number itself is what is obeyed rather than merely
#: something non-zero.
#:
#: What makes both sides cheap *and* decisive is that the bound sits below the
#: default: a command asked to sleep for `QUERY_SLEEPS_PAST_THE_BOUND` is
#: killed at the configured bound, and under the default it would finish and
#: answer. So a harness that stopped reading the key fails the second half in
#: seconds rather than after half a minute of waiting.
#:
#: The half where the command answers is a wall-clock race the fixture cannot
#: win by being fast: a command that only prints a document still has to be
#: spawned, and this suite runs its modules in parallel while several of them
#: spawn whole nested pytest runs. This number is not what settles that. It was
#: once chosen to carry enough headroom that the spawn would fit under load,
#: which made the suite's greenness a claim about the machine; now the number
#: the settings resolve and the kill past the bound are their own tests that
#: consult no clock, and the answering half reports inconclusive when the spawn
#: does not fit. So the headroom decides how often that is reported rather than
#: whether the suite is red. Both sides are pinned exactly as before.
FILED_QUERY_TIMEOUT = 6.5
QUERY_SLEEPS_PAST_THE_BOUND = 12

#: How many items the fixture allows one answer to carry. A bound no harness
#: would pick, and this repository configures none. Its proof pins it from both
#: sides — a command answering with more than the bound about one path has
#: exactly the bound read and the path named as not checked in full — and what
#: makes both sides decisive is that the answered count sits between the
#: configured bound and the default the query module declares, so a harness
#: that had fallen back to the default would read every item and name nothing.
FILED_QUERY_MAX_ITEMS = 3
ITEMS_THE_COMMAND_ANSWERS_WITH = FILED_QUERY_MAX_ITEMS + 2
assert ITEMS_THE_COMMAND_ANSWERS_WITH <= filed_query.DEFAULT_MAX_ITEMS

#: The default `FILED_QUERY_TIMEOUT` sits below, read off the query module
#: rather than written here.
DEFAULT_FILED_QUERY_TIMEOUT = filed_query.DEFAULT_TIMEOUT_SECONDS

#: The bound the query proofs that are *not* about the bound configure instead
#: of `FILED_QUERY_TIMEOUT`. Two proofs here spawn a command and read what it
#: answered — the one for `filed_query_command` and the one for
#: `filed_query_max_items` — and neither says anything about how long a command
#: may run. Left under the tight bound, each of them was also asserting that
#: this machine spawns a shell inside 6.5 seconds while the suite runs its
#: modules in parallel and several of them spawn whole nested pytest runs, and
#: that assertion is the one that goes red on a loaded machine. Neither may
#: report inconclusive in its place: both are proof nodes, and the unmutated
#: run the mutation template makes requires every proof node to have *passed*.
#:
#: So the number is made irrelevant to them rather than widened: the bound is
#: an input to these two and the subject of neither, and it is set to the value
#: the harness itself falls back to so that nothing about the number is a claim
#: this module makes here. The bound's own two proofs are untouched and still
#: pin it from both sides at `FILED_QUERY_TIMEOUT`.
#:
#: This is the module's whole account of the shape, and it holds for all three
#: commands a fixture here spawns. The sync proofs for `sync_command` and
#: `sweep_max_entries` and the item proof for `item_update_command` are the
#: same kind of proof — a command that sleeps for nothing, and an assertion
#: about which command ran or how many entries were attempted — and under
#: `SYNC_TIMEOUT` and `ITEM_UPDATE_TIMEOUT` they made the same claim about the
#: machine; story-177's second attempt went red on exactly that and passed
#: unchanged once the machine was quiet. So each of them runs under the
#: default for its command, through `BOUND_THE_OTHER_SYNC_PROOFS_RUN_UNDER`
#: and `BOUND_THE_OTHER_ITEM_PROOFS_RUN_UNDER`, handed to the fixture by the
#: `not_about_the_*_bound()` helper for that command. The bound's own proofs
#: — the number read off what the harness built, the kill past it, and for the
#: sync and query commands the landing half that reports inconclusive — still
#: run under the tight values. `tests/test_no_test_bounds_the_machine.py`
#: holds that every proof here which spawns a fixture command is one or the
#: other: about the bound it names, or run under the default for its command.
BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER = DEFAULT_FILED_QUERY_TIMEOUT

#: How long the fixture allows an item-update command to run. Not a whole
#: number of seconds, which no harness would pick: the default written in
#: harness source is a minute and this repository configures none. It stands in
#: for the token the value cannot carry, and its proof pins it from both sides
#: — a command asked to sleep for longer than it and less than the default is
#: killed at this bound, where under the default it would finish and publish.
#: So a harness that stopped reading the key fails in seconds rather than after
#: a minute of waiting.
#:
#: Only the killed half is a proof: a loaded machine makes the kill more
#: certain rather than less, so nothing here reports inconclusive and nothing
#: here is a claim about the machine.
ITEM_UPDATE_TIMEOUT = 2.7
ITEM_SLEEPS_PAST_THE_BOUND = 9

#: The default the bound above sits below, read off the item-update module
#: rather than written here.
DEFAULT_ITEM_UPDATE_TIMEOUT = item_update.DEFAULT_TIMEOUT_SECONDS

#: The bound the item proof that is *not* about the bound — the one for
#: `item_update_command` — configures instead of `ITEM_UPDATE_TIMEOUT`. The
#: account of why the number is made irrelevant to it rather than widened is
#: kept in one place, above `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER`, and
#: holds for this command exactly as it holds for the query command.
BOUND_THE_OTHER_ITEM_PROOFS_RUN_UNDER = DEFAULT_ITEM_UPDATE_TIMEOUT

#: Where the fixture's item-update command lives inside the target, and what a
#: publish put to it is about. The path, the item's key and the projected
#: document all carry the token, so a publish recorded under this key can only
#: have come from the harness running the configured command.
ITEM_COMMAND_REL = "xyzzy-item/publishes-the-plan.sh"
ITEM_KEY = "xyzzy-planned-from-item"
ITEM_PROJECTION = "xyzzy-projection: the plan as it was committed"

#: How long the fixture allows a suite-pass command to run. Not a whole number
#: of seconds, which no harness would pick: the default written in harness
#: source is a minute and this repository configures none. It stands in for the
#: token the value cannot carry, and its proof pins it from both sides — a
#: command asked to sleep for longer than it and less than the default is
#: killed at this bound, where under the default it would finish and publish.
#: Only the killed half is a proof, for the reason given at
#: `ITEM_UPDATE_TIMEOUT`.
SUITE_PASS_TIMEOUT = 2.3
PASS_SLEEPS_PAST_THE_BOUND = 9

#: The default the bound above sits below, read off the module that reads the
#: key rather than written here.
DEFAULT_SUITE_PASS_TIMEOUT = suite_pass.DEFAULT_TIMEOUT_SECONDS

#: The bound the pass proof that is *not* about the bound configures instead of
#: `SUITE_PASS_TIMEOUT`, for the reason kept above
#: `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER`.
BOUND_THE_OTHER_PASS_PROOFS_RUN_UNDER = DEFAULT_SUITE_PASS_TIMEOUT

#: Where the fixture's suite-pass command lives inside the target, and the
#: name of the clean-clone record its proofs hand the publish. The path carries
#: the token, so a question recorded by it can only have come from the harness
#: running the configured command.
PASS_COMMAND_REL = "xyzzy-pass/publishes-the-pass.sh"
PASS_RECORD = "xyzzy-clean-clone-result.json"

#: The shape a finding the fixture writes must satisfy, loaded as it ships so
#: this module spells no enum member of its own — the severity the findings
#: carry and the floor the fixture configures are both read off it.
INSPECT_BRIEF = schema_validator.load_schema(inspection.BRIEF_SCHEMA)

#: How many briefs the fixture allows one inspection to file. A bound no
#: harness would pick: the default written in harness source is ten and this
#: repository configures none. It stands in for the token the value cannot
#: carry, and its proof pins it from both sides — an inspection that found
#: more findings than the bound files exactly the bound and names the rest as
#: excluded — and what makes both sides decisive is that the number found sits
#: between the configured bound and the default, so a harness that had fallen
#: back to that default would file every one of them and name nothing.
INSPECT_MAX_FINDINGS = 2
FINDINGS_THE_INVOCATION_WRITES = INSPECT_MAX_FINDINGS + 2

#: What the fixture allows one Inspector invocation to spend. Not a whole
#: number of dollars, which no harness would pick: the default written in
#: harness source is five and this repository configures none. It is handed to
#: the invocation rather than checked after it, so its proof observes the
#: allowance the invocation was given.
INSPECT_MAX_COST = 0.29

#: The severity the fixture floors one inspection at, and the severity every
#: finding this module's inspections write carries. A floor no harness would
#: pick: it is the lowest severity the scale defines, which is no floor at all,
#: where the default written in harness source is a real one and this
#: repository configures none. It stands in for the token the value cannot
#: carry, and its proof pins it from both sides at once — the finding the
#: fixture writes is filed under the configured floor and dropped beneath the
#: default — so what is observed is this number rather than merely a number the
#: reader did not refuse.
#:
#: It is also why every other inspection proof in this module still observes
#: what it observed before the key existed: the findings they write sit at that
#: severity, and under the harness default the floor would drop them all before
#: the cap, the scopes or the allowance could be asked about.
INSPECT_MIN_SEVERITY = min(INSPECT_BRIEF["properties"]["severity"]["enum"])

#: How many files the fixture allows one post-story inspection to take into
#: scope. It stands in for the token the value cannot carry, and its proof pins
#: it from both sides: the repository the run inspects holds more files in
#: scope than the bound, so exactly the bound reaches the invocation and the
#: rest are reported as trimmed, where an unbounded scope would carry every one
#: of them. Since story-294 the key's absence is the harness's declared default
#: rather than the mechanism switched off, so a read of the key replaced by
#: nothing — the source pin below — inspects under that default. The bound is
#: therefore chosen to differ from the default, read from its declaration: the
#: replaced read then hands the invocation a scope of another size, and the
#: proof goes red, whatever number the default is.
INSPECT_AFTER_STORY_MAX_FILES = (
    3 if story_inspection.DEFAULT_MAX_FILES != 3 else 2)

#: How many files the fixture puts in the inspected part of that repository.
#: More than the bound, which is what gives the bound something to trim.
FILES_IN_THE_INSPECTED_SCOPE = INSPECT_AFTER_STORY_MAX_FILES + 2

#: The part of the fixture target an inspection covers, and the file under it.
#: The prefix carries the token, so a scope named after it can only have come
#: from the harness reading the configured key.
INSPECT_SOURCE_DIR = "xyzzy-source/"
INSPECT_SOURCE_FILE = f"{INSPECT_SOURCE_DIR}inspected.py"

#: Where the fixture's filed-query command lives inside the target, what it
#: says when it answers, and what it is asked about. The path and the item key
#: carry the token, so an answer naming this key can only have come from the
#: harness running the configured command.
QUERY_COMMAND_REL = "xyzzy-query/answers-what-is-filed.sh"
QUERY_ITEM_KEY = "xyzzy-filed-item"
QUERY_PATHS = ("xyzzy-src/asked-about.py",)

#: Where the fixture's sync command lives inside the target, and what it
#: prints. The path carries the token, so a landed entry naming this reference
#: can only have come from the harness running the configured command.
SYNC_COMMAND_REL = "xyzzy-sync/files-the-entry.sh"
SYNC_REFERENCE = "https://tracker.example/xyzzy-issue-1"

#: The command each of the four fakes above is configured as: its shell, then
#: the path it lives at. A fake written as a shell script is started by naming
#: its shell, which is what its first line asks for on macOS and Linux and what
#: Windows, which reads no first line, needs; the path still carries the token.
ITEM_COMMAND = conftest.fake_command(Path(ITEM_COMMAND_REL))
PASS_COMMAND = conftest.fake_command(Path(PASS_COMMAND_REL))
QUERY_COMMAND = conftest.fake_command(Path(QUERY_COMMAND_REL))
SYNC_COMMAND = conftest.fake_command(Path(SYNC_COMMAND_REL))

#: Where the fixture keeps its own list of the kinds a brief may be filed
#: under, and what that list is: the harness's own, read from its file, less
#: its last kind and plus one carrying the token. The kind left out is told
#: by the harness's list and not by the fixture's, and the kind added the
#: other way about, so a run telling a stage either list is told apart. The
#: first kind stays, because the findings the inspection proofs file are of it.
BRIEF_KINDS_REL = ".harness/xyzzy-brief-kinds.json"
HARNESS_KINDS_DOCUMENT = json.loads(schema_validator.vocabulary_file(
    schema_validator.BRIEF_CATEGORIES_VOCABULARY).read_text(encoding="utf-8"))
HARNESS_KINDS = HARNESS_KINDS_DOCUMENT[schema_validator.VOCABULARY_ENTRIES]
KIND_LEFT_OUT = HARNESS_KINDS[-1]
KIND_ADDED = {
    schema_validator.ENTRY_NAME: "xyzzy-kind",
    schema_validator.ENTRY_DEFINITION: "xyzzy: a kind of work only the fixture "
                                       "repository files briefs under.",
    schema_validator.ENTRY_DEFECT: True,
}
FIXTURE_KINDS_DOCUMENT = {
    **HARNESS_KINDS_DOCUMENT,
    schema_validator.VOCABULARY_ENTRIES: HARNESS_KINDS[:-1] + [KIND_ADDED],
}

#: The permission mode the terminal sessions' proof names. No Claude Code
#: release accepts it, and no harness would pick it. That is the point: the
#: harness keeps no list of modes and passes a named one through as written, so
#: an invented name reaching both command lines can only have come from the
#: configuration. Nothing here starts a real session, so nothing ever hands it
#: to Claude Code.
INTERACTIVE_MODE = "xyzzyAskAboutEverything"

VARYING: dict[str, object] = {
    "allowed_tools": ["Bash(xyzzy:*)"],
    "architecture_docs": ["docs/xyzzy-architecture.md"],
    "base_branch": "xyzzy-base",
    "branch_prefix": "xyzzy-branch/",
    "brief_categories_file": BRIEF_KINDS_REL,
    "census_command": "xyzzy-census --count",
    "filed_query_command": QUERY_COMMAND,
    "filed_query_max_items": str(FILED_QUERY_MAX_ITEMS),
    "filed_query_timeout_seconds": str(FILED_QUERY_TIMEOUT),
    "history_dir": ".harness/xyzzy-history",
    "history_retention_days": str(RETENTION_DAYS),
    "inspect_after_story_max_files": str(INSPECT_AFTER_STORY_MAX_FILES),
    "inspect_max_cost_usd": str(INSPECT_MAX_COST),
    "inspect_max_findings": str(INSPECT_MAX_FINDINGS),
    "inspect_min_severity": str(INSPECT_MIN_SEVERITY),
    "interactive_permission_mode": INTERACTIVE_MODE,
    "item_update_command": ITEM_COMMAND,
    "item_update_timeout_seconds": str(ITEM_UPDATE_TIMEOUT),
    "logs_dir": ".harness/xyzzy-logs",
    "mandate_max_depth": str(MANDATE_DEPTH),
    "max_pause_wait_seconds": str(PAUSE_WAIT),
    "model": "xyzzy-model",
    "permission_mode": "xyzzyPrompt",
    "runs_dir": ".harness/xyzzy-runs",
    "source_dirs": [INSPECT_SOURCE_DIR],
    "standards_dir": ".harness/xyzzy-standards",
    "stories_dir": ".harness/xyzzy-stories",
    "suite_pass_command": PASS_COMMAND,
    "suite_pass_timeout_seconds": str(SUITE_PASS_TIMEOUT),
    "sweep_max_entries": str(SWEEP_MAX_ENTRIES),
    "sync_command": SYNC_COMMAND,
    "sync_timeout_seconds": str(SYNC_TIMEOUT),
    "test_command": "xyzzy-runner --all",
    "test_selection_command": "xyzzy-selector --only {test}",
    "tests_dir": "xyzzy-checks/",
    # `tracker` is the one declared key not varied here. A block naming an
    # adapter is refused beside the four command keys every fixture above
    # configures, so the block is varied only in its own proof, which drops
    # those four: see `filed_through_a_tracker_block`.
    "verification_runner": "/xyzzy/bin/interpreter",
    "workflow": "xyzzy-workflow",
    # Relative, so the resolution against the target root is exercised as
    # well as the value: it lands beside the target rather than in the
    # sibling directory the harness would have picked for itself.
    "worktree_dir": "../xyzzy-worktrees",
}

BEHAVIOURAL = "behavioural"
ARGUMENT_LIST = "argument-list"


@dataclass(frozen=True)
class Proof:
    """Which node proves a key, and what proving it consists of.

    `kind` is recorded rather than left to a reader's inference. The keys
    handed to the agent runner never touch the repository, the run directory
    or the rendered prompt in a form anything else can observe, so "proven"
    for them means the invocation the coordinator built carried the configured
    value. The key naming the terminal sessions' permission mode is in the
    same position for a different invocation: it is handed to Claude Code on
    the command line `l5-plan` and `l5-assist` start their sessions with, and
    no run reads it, so "proven" for it means both of those command lines
    carried the configured value. Saying so is the honest description of a
    weaker observation, not an excuse for it: the mutation control holds every
    argument-list proof to exactly the same standard as the behavioural ones.
    """

    node: str
    kind: str

    @property
    def node_id(self) -> str:
        return NODE_PREFIX + self.node


KEY_PROOFS: dict[str, Proof] = {
    "allowed_tools": Proof(
        "test_allowed_tools_reaches_both_the_runner_and_the_rendered_prompt",
        ARGUMENT_LIST),
    "architecture_docs": Proof(
        "test_architecture_docs_names_the_documents_injected_into_a_stage",
        BEHAVIOURAL),
    "base_branch": Proof(
        "test_base_branch_is_the_base_the_run_resolves_and_cuts_its_tree_from",
        BEHAVIOURAL),
    "branch_prefix": Proof(
        "test_branch_prefix_names_the_branch_the_run_creates_and_works_on",
        BEHAVIOURAL),
    "brief_categories_file": Proof(
        "test_brief_categories_file_is_the_list_a_stage_is_told_the_kinds_from",
        BEHAVIOURAL),
    "census_command": Proof(
        "test_census_command_is_the_command_the_suite_census_runs",
        BEHAVIOURAL),
    "filed_query_command": Proof(
        "test_filed_query_command_is_the_command_the_question_is_put_to",
        BEHAVIOURAL),
    "filed_query_max_items": Proof(
        "test_filed_query_max_items_is_the_bound_on_what_one_answer_carries",
        BEHAVIOURAL),
    # The killed half rather than the read-off-the-settings half: it is the
    # one that separates the configured value from the harness default by
    # observing what the bound *did*, and it cannot report inconclusive, so
    # the proof of the key survives whatever the landing half reports.
    "filed_query_timeout_seconds": Proof(
        "test_a_query_command_sleeping_past_the_bound_is_killed_and_unanswered",
        BEHAVIOURAL),
    "history_dir": Proof(
        "test_history_dir_is_where_the_cross_run_records_are_written",
        BEHAVIOURAL),
    "history_retention_days": Proof(
        "test_history_retention_days_is_the_bound_the_prune_applies",
        BEHAVIOURAL),
    "inspect_after_story_max_files": Proof(
        "test_inspect_after_story_max_files_bounds_what_a_completed_run_inspects",
        BEHAVIOURAL),
    "inspect_max_cost_usd": Proof(
        "test_inspect_max_cost_usd_is_the_allowance_each_invocation_is_given",
        BEHAVIOURAL),
    "inspect_max_findings": Proof(
        "test_inspect_max_findings_is_the_bound_on_what_one_inspection_files",
        BEHAVIOURAL),
    "inspect_min_severity": Proof(
        "test_inspect_min_severity_is_the_floor_on_what_an_inspection_files",
        BEHAVIOURAL),
    "interactive_permission_mode": Proof(
        "test_interactive_permission_mode_is_the_mode_both_terminal_sessions_start_in",
        ARGUMENT_LIST),
    "item_update_command": Proof(
        "test_item_update_command_is_the_command_a_story_is_published_by",
        BEHAVIOURAL),
    # The killed half rather than a settings read: it is the one that separates
    # the configured value from the harness default by observing what the bound
    # *did*, and it cannot report inconclusive.
    "item_update_timeout_seconds": Proof(
        "test_an_item_command_sleeping_past_the_bound_is_killed_and_publishes_nothing",
        BEHAVIOURAL),
    "logs_dir": Proof(
        "test_logs_dir_is_where_the_stage_log_is_written",
        BEHAVIOURAL),
    "mandate_max_depth": Proof(
        "test_mandate_max_depth_is_the_bound_the_resolution_walk_is_held_to",
        BEHAVIOURAL),
    "max_pause_wait_seconds": Proof(
        "test_max_pause_wait_seconds_is_the_only_bound_on_an_in_place_wait",
        BEHAVIOURAL),
    "model": Proof(
        "test_model_is_the_model_every_stage_invocation_carries",
        ARGUMENT_LIST),
    "permission_mode": Proof(
        "test_permission_mode_is_the_mode_every_stage_invocation_carries",
        ARGUMENT_LIST),
    "runs_dir": Proof(
        "test_runs_dir_is_where_the_run_state_is_written_and_read_back",
        BEHAVIOURAL),
    "source_dirs": Proof(
        "test_source_dirs_names_the_scopes_an_inspection_covers",
        BEHAVIOURAL),
    "standards_dir": Proof(
        "test_standards_dir_is_where_the_injected_standards_are_read_from",
        BEHAVIOURAL),
    "stories_dir": Proof(
        "test_stories_dir_is_where_the_story_artifact_is_read_from",
        BEHAVIOURAL),
    "suite_pass_command": Proof(
        "test_suite_pass_command_is_the_command_a_pass_is_published_by",
        BEHAVIOURAL),
    # The killed half, for the reason given at `item_update_timeout_seconds`.
    "suite_pass_timeout_seconds": Proof(
        "test_a_pass_command_sleeping_past_the_bound_is_killed_and_publishes_nothing",
        BEHAVIOURAL),
    "sweep_max_entries": Proof(
        "test_sweep_max_entries_is_the_bound_on_what_one_sweep_attempts",
        BEHAVIOURAL),
    "sync_command": Proof(
        "test_sync_command_is_the_command_an_entry_is_filed_by_running",
        BEHAVIOURAL),
    # The killed half, for the reason given at `filed_query_timeout_seconds`.
    "sync_timeout_seconds": Proof(
        "test_a_sync_command_sleeping_past_the_bound_is_killed_and_left_pending",
        BEHAVIOURAL),
    "test_command": Proof(
        "test_test_command_is_the_command_the_clean_clone_path_builds",
        BEHAVIOURAL),
    "test_selection_command": Proof(
        "test_test_selection_command_is_what_a_nomination_is_substituted_into",
        BEHAVIOURAL),
    "tests_dir": Proof(
        "test_tests_dir_is_the_location_the_workflow_and_the_prompt_are_governed_at",
        BEHAVIOURAL),
    "tracker": Proof(
        "test_the_tracker_block_names_the_adapter_an_entry_is_filed_through",
        BEHAVIOURAL),
    "verification_runner": Proof(
        "test_verification_runner_is_the_executable_the_check_resolves",
        BEHAVIOURAL),
    "workflow": Proof(
        "test_workflow_names_the_definition_the_run_actually_executes",
        BEHAVIOURAL),
    "worktree_dir": Proof(
        "test_worktree_dir_is_where_a_run_cuts_the_tree_it_works_in",
        BEHAVIOURAL),
}


# --------------------------------------------------------------------------
# The mutations: each key's read replaced by the literal it falls back to
#
# This is what makes every proof above non-vacuous. A proof that configured a
# key and asserted nothing about its effect passes in an unmutated copy and
# dies here, because in the copy it runs in the key is no longer read where
# the behaviour under proof consults it: a literal stands in place of that
# read, so the configured value cannot reach the proof.
#
# Where a key is read in more than one place, the substitution replaces the
# read the proof goes through, and a read left standing elsewhere is one that
# proof does not pass through. `branch_prefix` is the instance: the
# coordinator reads it to name the branch a run stands on, which is what its
# proof asserts and what the substitution below replaces, while
# `orchestration/worktrees.py` reads the same key to strip that prefix off a
# branch before naming the tree — a derivation the branch proof never reaches.
#
# Four keys have no fallback, so the substitution is `None` — which is what
# the code would compute if the key were absent. `test_command` has neither a
# default nor a fallback, so its substitution is this repository's own
# configured value: a literal standing where a configured read used to be is
# precisely the defect this story exists to detect.
# --------------------------------------------------------------------------

HARDCODED_TEST_COMMAND = '".venv/bin/python -m pytest tests/ -q"'

MUTATIONS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "allowed_tools": (
        ("orchestration/story_coordinator.py",
         'allowed_tools=config.get("allowed_tools"),',
         "allowed_tools=None,"),
    ),
    "architecture_docs": (
        ("orchestration/context_assembler.py",
         'config.get("architecture_docs", [])',
         "[]"),
    ),
    "base_branch": (
        ("orchestration/story_coordinator.py",
         'configured = config.get("base_branch")',
         "configured = None"),
    ),
    "branch_prefix": (
        ("orchestration/story_coordinator.py",
         'config.get("branch_prefix", "story/")',
         '"story/"'),
    ),
    # Read once, in the one resolver every caller asks: with the read gone,
    # the resolver answers the harness's own file for every target.
    "brief_categories_file": (
        ("orchestration/harness_config.py",
         "configured = config.get(BRIEF_CATEGORIES_FILE_KEY)",
         "configured = None"),
    ),
    "census_command": (
        ("orchestration/story_coordinator.py",
         'config.get("census_command")',
         "None"),
    ),
    # The three query keys are read in the seam, which is the only module in
    # the repository that invokes the configured filed-query command.
    # story-290 moved the four tracker command reads into the tracker seam,
    # which decides whether each job is carried out by an adapter, its
    # command or nothing; the mutations follow the reads, the proofs unmoved.
    "filed_query_command": (
        ("orchestration/tracker.py",
         'QUERY: config.get("filed_query_command"),',
         "QUERY: None,"),
    ),
    "filed_query_max_items": (
        ("orchestration/filed_query.py",
         "declared_max = config.get(MAX_ITEMS_KEY)",
         "declared_max = None"),
    ),
    "filed_query_timeout_seconds": (
        ("orchestration/filed_query.py",
         "declared_timeout = config.get(TIMEOUT_KEY)",
         "declared_timeout = None"),
    ),
    "worktree_dir": (
        ("orchestration/worktrees.py",
         "configured = config.get(WORKTREE_DIR_KEY)",
         "configured = None"),
    ),
    "history_dir": (
        ("orchestration/harness_config.py",
         'config.get("history_dir", DEFAULT_HISTORY_DIR)',
         "DEFAULT_HISTORY_DIR"),
    ),
    "history_retention_days": (
        ("orchestration/story_coordinator.py",
         "configured = config.get(HISTORY_RETENTION_KEY)",
         "configured = None"),
    ),
    # The file cap is read in the module that holds the run integration: what
    # a completed story puts in scope, and the bound on it, are that module's
    # and nothing else's.
    "inspect_after_story_max_files": (
        ("orchestration/story_inspection.py",
         "declared = config.get(MAX_FILES_KEY)",
         "declared = None"),
    ),
    # The two bounds an invocation runs under are read in the module that holds
    # every deterministic decision an inspection makes, which is the only
    # module that resolves a scope or bounds an invocation.
    "inspect_max_cost_usd": (
        ("orchestration/inspection.py",
         "declared = config.get(MAX_COST_KEY)",
         "declared = None"),
    ),
    "inspect_max_findings": (
        ("orchestration/inspection.py",
         "declared = config.get(MAX_FINDINGS_KEY)",
         "declared = None"),
    ),
    "inspect_min_severity": (
        ("orchestration/inspection.py",
         "declared = config.get(MIN_SEVERITY_KEY)",
         "declared = None"),
    ),
    # Read once, in the one reading both terminal-session scripts ask, and in
    # neither script: with the read gone, the reading answers the default for
    # every target, so both command lines carry it and the proof goes red on
    # each.
    "interactive_permission_mode": (
        ("orchestration/harness_config.py",
         "configured = config.get(INTERACTIVE_PERMISSION_MODE_KEY)",
         "configured = None"),
    ),
    # The two publish keys are read in the seam, which is the only module in
    # the repository that invokes the configured item-update command.
    "item_update_command": (
        ("orchestration/tracker.py",
         'ITEM: config.get("item_update_command"),',
         "ITEM: None,"),
    ),
    "item_update_timeout_seconds": (
        ("orchestration/item_update.py",
         "declared = config.get(TIMEOUT_KEY)",
         "declared = None"),
    ),
    "logs_dir": (
        # The read moved into harness_config when the run log path became a
        # shared derivation; the mutation follows it rather than the proof
        # changing, since what it establishes — the configured directory is
        # where the stage log is written — is unmoved.
        ("orchestration/harness_config.py",
         'config.get("logs_dir", DEFAULT_LOGS_DIR)',
         "DEFAULT_LOGS_DIR"),
    ),
    "mandate_max_depth": (
        ("orchestration/story_coordinator.py",
         "config.get(MANDATE_MAX_DEPTH_KEY, DEFAULT_MANDATE_MAX_DEPTH)",
         "DEFAULT_MANDATE_MAX_DEPTH"),
    ),
    "max_pause_wait_seconds": (
        ("orchestration/story_coordinator.py",
         'config.get("max_pause_wait_seconds", NO_PAUSE_WAIT)',
         "NO_PAUSE_WAIT"),
    ),
    "model": (
        ("orchestration/story_coordinator.py",
         'model=config.get("model"),',
         "model=None,"),
    ),
    "permission_mode": (
        ("orchestration/story_coordinator.py",
         'config.get("permission_mode", "acceptEdits")',
         '"acceptEdits"'),
    ),
    "runs_dir": (
        ("orchestration/story_coordinator.py",
         'config.get("runs_dir", ".harness/runs")',
         '".harness/runs"'),
        ("orchestration/run_status.py",
         'config.get("runs_dir", ".harness/runs")',
         '".harness/runs"'),
    ),
    "source_dirs": (
        ("orchestration/inspection.py",
         "declared = config.get(SOURCE_DIRS_KEY) or []",
         "declared = []"),
    ),
    "standards_dir": (
        ("orchestration/context_assembler.py",
         'config.get("standards_dir", ".harness/standards")',
         '".harness/standards"'),
    ),
    # story-306 moved every read of the stories directory, the coordinator's
    # among them, into `harness_config.stories_dir`, the one reading beside
    # the default it falls back to. The anchor follows the read; the proof is
    # unmoved, because it asserts where a run reads its story from.
    "stories_dir": (
        ("orchestration/harness_config.py",
         'config.get("stories_dir", DEFAULT_STORIES_DIR)',
         "DEFAULT_STORIES_DIR"),
    ),
    # The two pass keys are read in the module that holds the publish decision,
    # which the coordinator asks for both; nothing else reads either.
    "suite_pass_command": (
        ("orchestration/tracker.py",
         'PASS: config.get("suite_pass_command"),',
         "PASS: None,"),
    ),
    "suite_pass_timeout_seconds": (
        ("orchestration/suite_pass.py",
         "declared = config.get(TIMEOUT_KEY)",
         "declared = None"),
    ),
    # The three sweep keys are read in the seam rather than in the script.
    # story-092 moved the transport build out of `scripts/l5-sync` and into
    # `orchestration/outbox_sweep.py` so the script and the two sweeps inside a
    # run cannot drift about what a transport is; the script imports the moved
    # functions, so the read the mutation has to reach is now in the module.
    "sweep_max_entries": (
        ("orchestration/outbox_sweep.py",
         "declared = config.get(LIMIT_KEY)",
         "declared = None"),
    ),
    "sync_command": (
        ("orchestration/tracker.py",
         'SYNC: config.get("sync_command"),',
         "SYNC: None,"),
    ),
    "sync_timeout_seconds": (
        ("orchestration/outbox_sweep.py",
         "declared = config.get(TIMEOUT_KEY)",
         "declared = None"),
    ),
    # story-286 moved the coordinator's read into `configured_test_command`,
    # the one reading the fresh-clone check and the revert check share, so a
    # target configuring none is stopped rather than raising. The anchor
    # follows the read; the proof is unmoved.
    "test_command": (
        ("orchestration/story_coordinator.py",
         '(config or {}).get("test_command")',
         HARDCODED_TEST_COMMAND),
        ("orchestration/context_assembler.py",
         'config.get("test_command")',
         HARDCODED_TEST_COMMAND),
    ),
    "test_selection_command": (
        ("orchestration/story_coordinator.py",
         'config.get("test_selection_command")',
         "None"),
    ),
    "tests_dir": (
        ("orchestration/harness_config.py",
         'config.get("tests_dir")',
         "None"),
        ("orchestration/context_assembler.py",
         'config.get("tests_dir")',
         "None"),
    ),
    # Read once, in the tracker seam, which every job asks what carries it
    # out. With the read gone the seam answers as for a configuration with no
    # block, so the fixture filing through the block has no transport and its
    # entry stays pending.
    "tracker": (
        ("orchestration/tracker.py",
         'block = config.get("tracker")',
         "block = None"),
    ),
    "verification_runner": (
        ("orchestration/story_coordinator.py",
         'config.get("verification_runner")',
         "None"),
    ),
    # story-207 moved this read out of the coordinator: what a target
    # configures when it configures no workflow is one fact with a second
    # reader now — an inspection supplies it into a finding that named none —
    # so it is derived in `harness_config.configured_workflow` and the
    # coordinator calls that. The anchor follows the read; the proof is
    # unmoved, because it asserts what a run executes and not where the value
    # was read.
    "workflow": (
        ("orchestration/harness_config.py",
         'config.get("workflow", "story-workflow")',
         '"story-workflow"'),
    ),
}


# --------------------------------------------------------------------------
# The fixture target and the fixture harness root
# --------------------------------------------------------------------------

STORY_ID = "story-001"
FIXTURE_WORKFLOW = "xyzzy-workflow"

#: A stage no shipped workflow defines. Its appearance in the run's stage
#: sequence is what proves the coordinator loaded the *named* definition
#: rather than the one that ships.
AUDIT_STAGE = "xyzzy-auditor"
AUDIT_ARTIFACT = "xyzzy-audit-report.md"

STANDARDS_MARKER = "xyzzy-standard: the marker that proves standards_dir"
ARCHITECTURE_MARKER = "xyzzy-architecture: the marker that proves architecture_docs"

PASS_VERDICT = {"status": "passed", "blocking_issues": [], "unverified": [],
                "retry_recommended": False}


def _yaml_lines(values: dict[str, object]) -> str:
    lines = ["# fixture configuration for story-039's proofs"]
    for key in sorted(values):
        value = values[key]
        if isinstance(value, list):
            lines.append(f"{key}:")
            lines += [f'  - "{item}"' for item in value]
        else:
            lines.append(f"{key}: {value}")
    return "\n".join(lines) + "\n"


def fixture_config(**overrides: object) -> dict[str, object]:
    """The varying value for every key, with per-test departures applied.

    Every key is varied in every fixture. A test that names one key asserts
    about that key alone; the rest being varied too is what makes the fixture
    a repository the harness has never seen defaults for.

    No varying value may be the one this repository's own configuration sets
    for its key: that is the literal a hardcoding would most plausibly be, so a
    proof built on it would pass against the defect it exists to catch.
    """
    own = sorted(key for key, value in VARYING.items()
                 if key in THIS_REPO_CONFIG and value == THIS_REPO_CONFIG[key])
    assert own == [], (
        f"{own} vary to the value this repository already configures, so the "
        f"proofs built on this fixture could pass against a hardcoded literal")
    values = dict(VARYING)
    values.update(overrides)
    return values


def build_harness(tmp_path: Path) -> Path:
    """A runnable harness root carrying a workflow named for the varying value.

    `prompts/`, `rules/` and `schemas/` are the shipped ones, copied rather
    than symlinked so nothing here can reach back into this repository.
    `workflows/` carries the shipped definition under the configured name,
    with every suite-executing check removed — the clean-clone check and the
    revert check each run the configured `test_command`, which in this
    fixture is deliberately not a command that exists — and with one extra
    stage no shipped workflow defines.
    """
    root = tmp_path / "xyzzy-harness"
    ignore = shutil.ignore_patterns("__pycache__")
    for directory in ("prompts", "rules", "schemas"):
        shutil.copytree(REPO_ROOT / directory, root / directory, ignore=ignore,
                        copy_function=story_coordinator.copy_with_current_access_time)
    (root / "workflows").mkdir()

    shipped = json.loads(
        (REPO_ROOT / "workflows" / "story-workflow.json").read_text(encoding="utf-8"))
    shipped["name"] = FIXTURE_WORKFLOW
    for stage in shipped["stages"]:
        stage.pop("clean_clone", None)
        stage.pop("revert_check", None)
    shipped["stages"].append({
        "name": AUDIT_STAGE,
        "prompt": "documenter.md",
        "outputs": [AUDIT_ARTIFACT],
    })
    (root / "workflows" / f"{FIXTURE_WORKFLOW}.json").write_text(
        json.dumps(shipped, indent=2) + "\n", encoding="utf-8")
    return root


def build_target(tmp_path: Path, config: dict[str, object], *,
                 checkout: str | None = None,
                 extra_branches: tuple[str, ...] = ()) -> Path:
    """A target repository configured with `config` and nothing at a default.

    Every directory the configuration names is created at the configured
    path and nowhere else, so a read that ignored the configuration would
    find nothing rather than finding this repository's own defaults sitting
    where it looked.
    """
    root = tmp_path / "xyzzy-target"
    stories = root / str(config["stories_dir"])
    standards = root / str(config["standards_dir"])
    for directory in (stories, standards, root / "src"):
        directory.mkdir(parents=True)
    (root / ".harness").mkdir(exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(_yaml_lines(config),
                                                   encoding="utf-8")
    (stories / f"{STORY_ID}.yaml").write_text(conftest.STORY, encoding="utf-8")
    (standards / "coding.md").write_text(
        f"# Coding Standards\n- {STANDARDS_MARKER}\n", encoding="utf-8")
    (standards / "testing.md").write_text(
        "# Testing Standards\n- test everything\n", encoding="utf-8")
    for relative in config.get("architecture_docs", []):  # type: ignore[union-attr]
        doc = root / str(relative)
        doc.parent.mkdir(parents=True, exist_ok=True)
        doc.write_text(f"# Architecture\n{ARCHITECTURE_MARKER}\n", encoding="utf-8")
    # The list of brief kinds the configuration names, at that path, so a run
    # varying the key loads a list rather than being refused for a missing one.
    kinds = config.get(harness_config.BRIEF_CATEGORIES_FILE_KEY)
    if kinds:
        (root / str(kinds)).parent.mkdir(parents=True, exist_ok=True)
        (root / str(kinds)).write_text(
            json.dumps(FIXTURE_KINDS_DOCUMENT, indent=2) + "\n",
            encoding="utf-8")
    (root / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")

    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "initial")
    # Named explicitly rather than inherited: `git init`'s default branch
    # varies by version and by the developer's own git configuration, and the
    # base-branch proof below decides on which branch HEAD is standing.
    _git(root, "branch", "-M", "main")
    for branch in extra_branches:
        # Each extra branch carries a commit `main` does not, so a tree cut
        # from it can be told from a tree cut from `main` by what is in it.
        # That is what the base proof below decides on now that a run cuts its
        # worktree from the base by name rather than from wherever HEAD stands.
        _git(root, "checkout", "-q", "-b", branch)
        (root / branch_marker(branch)).write_text(
            f"committed on {branch}\n", encoding="utf-8")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", f"a commit only {branch} has")
        _git(root, "checkout", "-q", "main")
    if checkout:
        _git(root, "checkout", "-q", checkout)
    return root


def branch_marker(branch: str) -> str:
    """The file committed on `branch` and on no other, named for it."""
    return f"only-on-{branch.replace('/', '-')}.txt"


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, check=True)


def branches(root: Path) -> set[str]:
    listing = _git(root, "branch", "--format=%(refname:short)").stdout
    return set(listing.split())


def fixture_definition(harness: Path) -> dict:
    """The workflow `build_harness` wrote into `harness`, as it was written."""
    return json.loads(
        (harness / "workflows" / f"{FIXTURE_WORKFLOW}.json").read_text(
            encoding="utf-8"))


class RecordingRunner:
    """Stands in for `agent_runner.run_agent`, recording every invocation.

    It writes each stage's declared artifacts so the run reaches completion,
    and it writes to whatever `log_path` it is handed — exactly as the real
    runner does — so `logs_dir` is observable as a file on disk rather than
    only as an argument. What each stage writes is keyed on that stage's
    declaration in the fixture definition the run executes.
    """

    def __init__(self, run_dir: Path, harness: Path,
                 changed: list[str] | None = None):
        self.run_dir = run_dir
        self.changed = list(changed or ["src/app.py"])
        self.calls: list[dict] = []
        self.stages = fixture_definition(harness)["stages"]

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None, run_dir=None, effort=None):
        self.calls.append({
            "stage": stage, "prompt": prompt, "cwd": Path(cwd),
            "log_path": Path(log_path), "permission_mode": permission_mode,
            "model": model, "allowed_tools": allowed_tools,
        })
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"===== stage: {stage} =====\n")
        declaration = next(s for s in self.stages if s["name"] == stage)
        for artifact in story_coordinator.required_artifacts(declaration):
            path = self.run_dir / artifact
            if artifact == conftest.VERIFICATION_RESULT:
                _write_json(path, PASS_VERDICT)
            elif artifact == conftest.CHANGED_FILES:
                _write_json(path, {"modified": self.changed, "created": [],
                                   "deleted": []})
            elif artifact == conftest.TEST_RESULTS:
                _write_json(path, {
                    "status": "passed", "tests_written": 1, "tests_run": 1,
                    "tests_passed": 1, "tests_failed": 0, "failures": [],
                })
            elif artifact == conftest.TESTER_CHANGED_FILES:
                # Written at the location the *target* configures rather than
                # at a literal, because that is where this stage may write: the
                # workflow confines it to the configured test location, and a
                # record naming somewhere else is governed. A fixture whose
                # subject is some other configuration key would otherwise have
                # its run stopped by a check it has nothing to say about.
                location = harness_config.load_config(Path(cwd))["tests_dir"]
                _write_json(path, {"modified": [],
                                   "created": [f"{location}test_app.py"],
                                   "deleted": []})
            elif artifact == conftest.DOCUMENTER_CHANGED_FILES:
                _write_json(path, {"modified": [], "created": [], "deleted": []})
            else:
                # The implementation summary, the documentation report and the
                # audit stage's report: prose the coordinator requires to exist.
                path.write_text(f"{artifact} written by {stage}.\n",
                                encoding="utf-8")
        return AgentResult(ok=True, result_text=f"{stage} done")


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


@dataclass
class Run:
    """One completed fixture run, and everything a proof reads off it."""

    target: Path
    harness: Path
    config: dict
    run_dir: Path
    runner: RecordingRunner
    code: int
    values: dict = field(default_factory=dict)
    run_root: Path | None = None

    @property
    def stages(self) -> list[str]:
        return [call["stage"] for call in self.runner.calls]

    @property
    def definition(self) -> dict:
        """The fixture definition this run executed, resolved against the
        run's configuration exactly as the coordinator loads it."""
        return harness_config.load_workflow(self.harness, FIXTURE_WORKFLOW,
                                            self.config)

    @property
    def first_stage(self) -> str:
        """The name of the first stage that definition declares."""
        stages = self.definition["stages"]
        assert stages, f"{FIXTURE_WORKFLOW} declares no stage"
        return stages[0]["name"]

    def prompt_for(self, stage: str) -> str:
        for call in self.runner.calls:
            if call["stage"] == stage:
                return call["prompt"]
        raise AssertionError(f"{stage} never ran; stages were {self.stages}")

    def argument(self, name: str) -> list:
        return [call[name] for call in self.runner.calls]

    @property
    def state(self) -> dict:
        return json.loads((self.run_dir / "state.json").read_text(encoding="utf-8"))


def run_root_of(target: Path) -> Path:
    """The tree a run of STORY_ID invoked from `target` works in.

    Resolved the way the coordinator resolves it rather than assumed to be the
    invoked tree: since story-117 a run works in a worktree of its own unless
    the invoked tree is already standing on the story branch.
    """
    config = harness_config.load_config(target)
    return story_coordinator.resolve_run_root(
        target, config, story_coordinator.story_branch(config, STORY_ID)
    ).path


def start_run(tmp_path: Path, **overrides: object) -> Run:
    """Build the fixture and execute one story through the fake runner.

    Returns whatever the coordinator returned; callers that need a completed
    run use `complete_run`, which asserts on it.
    """
    checkout = overrides.pop("_checkout", None)
    extra_branches = tuple(overrides.pop("_branches", ()) or ())
    values = fixture_config(**overrides)
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values, checkout=checkout,
                          extra_branches=extra_branches)
    config = harness_config.load_config(target)
    # A run works in the tree the coordinator resolves as its run root, which
    # for a target standing on anything but the story branch is a worktree
    # outside the target root. The fake runner writes its artifacts into that
    # run's directory, so the path is resolved the way the coordinator resolves
    # it rather than assumed to be under the invoked tree.
    run_root = run_root_of(target)
    run_dir = run_root / str(values["runs_dir"]) / STORY_ID
    runner = RecordingRunner(run_dir, harness)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    return Run(target=target, harness=harness, config=config, run_dir=run_dir,
               runner=runner, code=code, values=values, run_root=run_root)


def complete_run(tmp_path: Path, **overrides: object) -> Run:
    run = start_run(tmp_path, **overrides)
    assert run.code == 0, (
        f"the fixture run did not complete (exit {run.code}); stages were "
        f"{run.stages}")
    assert run.state["status"] == "completed"
    return run


def clean_clone_record(run: Run) -> dict:
    """What the clean-clone path builds for the fixture's configuration.

    The command is *observed*, not executed: `verification_runner` names an
    executable that does not exist, so `run_clean_clone` reports a check that
    did not run, with the command it would have run and the runner it
    resolved, before any clone is built. That keeps the proof deterministic
    and free of any dependency on a second toolchain being installed.
    """
    artifact = "xyzzy-clean-clone-result.json"
    # The check is invoked by hand here rather than reached through a run —
    # this fixture's workflow strips the declaration, because `test_command`
    # names a command that does not exist. Its announcement therefore has no
    # declaring stage to name, and which stage it names is not what these
    # proofs are about, so the stage is taken off the fixture's own definition
    # rather than written down.
    definition = json.loads(
        (run.harness / "workflows" / f"{FIXTURE_WORKFLOW}.json").read_text(
            encoding="utf-8"))
    story_coordinator.clean_clone_check(
        run.run_dir, run.target, run.config, artifact,
        stage_name=definition["stages"][-1]["name"])
    return json.loads((run.run_dir / artifact).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# The declaration and its only reader
# --------------------------------------------------------------------------

def test_declared_config_keys_returns_exactly_the_declared_names():
    """Read against the schema file itself rather than a copy of its keys
    typed here, so declaring a key is a change to the schema alone: the reader
    returns every property the file declares, in the file's order, each once."""
    schema = json.loads(
        (REPO_ROOT / "schemas" / "harness-config.schema.json").read_text(
            encoding="utf-8"))
    assert DECLARED == tuple(schema["properties"])
    assert len(set(DECLARED)) == len(DECLARED)


def test_the_schema_is_in_the_inventory_and_declares_no_key_the_harness_ignores():
    assert "harness-config" in schema_validator.shipped_schemas()
    schema = schema_validator.load_schema("harness-config")
    assert "additionalProperties" not in json.dumps(schema)
    assert schema_validator.unsupported_keywords(schema) == []
    # The schema's top-level claim made concrete, now that an undeclared key
    # refuses the run: this repository's own config carries nothing outside
    # the declared set, and the declared set is what the harness *reads*.
    assert [key for key in THIS_REPO_CONFIG if key not in DECLARED] == []


#: The three shapes `declared_config_keys` must raise on rather than degrade
#: to an empty or partial tuple, each constructed rather than described.
MALFORMED_SCHEMAS = {
    "missing": None,
    "unparseable": "{ not json",
    "not-an-object": "[]",
    "no-properties": '{"type": "object"}',
    "properties-not-an-object": '{"type": "object", "properties": []}',
    "properties-empty": '{"type": "object", "properties": {}}',
}


@pytest.mark.parametrize("case", sorted(MALFORMED_SCHEMAS))
def test_declared_config_keys_raises_rather_than_returning_a_partial_tuple(
        case, tmp_path):
    root = tmp_path / case
    (root / "schemas").mkdir(parents=True)
    text = MALFORMED_SCHEMAS[case]
    if text is not None:
        (root / "schemas" / "harness-config.schema.json").write_text(
            text, encoding="utf-8")
    with pytest.raises(ValueError) as raised:
        harness_config.declared_config_keys(root)
    assert "harness-config.schema.json" in str(raised.value)


def test_the_same_reader_returns_the_declared_names_from_a_copied_schema(tmp_path):
    """The positive control for the six refusals above.

    Each of them asserts a raise. That says nothing about whether the reader
    can succeed at all against a root it was handed, so one well-formed
    throwaway root is read here and must return exactly what this repository's
    does.
    """
    root = tmp_path / "well-formed"
    (root / "schemas").mkdir(parents=True)
    story_coordinator.copy_with_current_access_time(
        REPO_ROOT / "schemas" / "harness-config.schema.json",
        root / "schemas" / "harness-config.schema.json")
    assert harness_config.declared_config_keys(root) == DECLARED


# --------------------------------------------------------------------------
# Coverage: the declared set against what the harness actually reads
# --------------------------------------------------------------------------


def _module_level_strings(tree: ast.Module) -> dict[str, str]:
    """Module-level names bound to a string literal, and what they are bound to.

    A key named once at module scope and read through that name is still a
    read: `story_coordinator` spells `history_retention_days` as a constant so
    that the key and the sentence announcing a prune cannot disagree. Resolving
    the binding is what keeps the equality below a statement about the keys the
    harness reads rather than about how it spells them. Only module scope is
    resolved, so a local variable — the loop variable
    `harness_config.load_config` builds its mapping through — resolves to
    nothing and is not collected.
    """
    bound: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not (isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                bound[target.id] = node.value.value
    return bound


def keys_read_in(path: Path) -> set[str]:
    """Every key read out of a `config` mapping in one source file.

    Both forms the harness uses: `config.get(key)` and `config[key]`, where the
    key is a string literal or a module-level name bound to one. A subscript
    through any *other* variable is not a read of a named key and is not
    collected — `harness_config.load_config` builds the mapping with
    `config[key]` inside a loop, and counting that would report the parser's own
    loop variable as a key.
    """
    found: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    constants = _module_level_strings(tree)

    def named(node) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return constants.get(node.id)
        return None

    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "config"
                and node.args):
            key = named(node.args[0])
            if key is not None:
                found.add(key)
        if (isinstance(node, ast.Subscript)
                and isinstance(node.value, ast.Name)
                and node.value.id == "config"):
            key = named(node.slice)
            if key is not None:
                found.add(key)
    return found


def sources_to_scan(root: Path = REPO_ROOT) -> list[Path]:
    """Every file the scan reads: `orchestration/*.py` and all of `scripts/`.

    The scripts carry no `.py` suffix — they are entry points on PATH — so
    they are listed by iterating the directory rather than by globbing an
    extension, and parsed as Python text. A listing missing either half would
    leave every "read nowhere" claim made through it true of nothing, so both
    halves must be found.
    """
    sources = sorted((root / "orchestration").glob("*.py"))
    scripts = sorted(path for path in (root / "scripts").iterdir()
                     if path.is_file())
    assert sources, f"no orchestration module was found under {root}"
    assert [path for path in scripts if not path.suffix], (
        f"no extensionless entry point was found under {root / 'scripts'}")
    return sources + scripts


def keys_read_under(paths) -> set[str]:
    found: set[str] = set()
    for path in paths:
        found |= keys_read_in(path)
    return found


def test_the_keys_the_harness_reads_and_the_keys_the_schema_declares_are_equal():
    read = keys_read_under(sources_to_scan())
    assert read == set(DECLARED)


def test_the_scan_reports_a_module_reading_a_key_the_schema_does_not_declare(
        tmp_path):
    """The control for the scan above, constructed rather than reasoned about.

    A scan that returns nothing new is worth nothing until it has been shown
    to return something. So a fourteenth key is planted in a synthetic module
    and the same comparison is run over it.
    """
    planted = tmp_path / "reads_a_fourteenth_key.py"
    planted.write_text(
        "def read(config):\n"
        '    return config.get("xyzzy_fourteenth"), config["xyzzy_fifteenth"]\n',
        encoding="utf-8")
    read = keys_read_under([planted])
    assert read == {"xyzzy_fourteenth", "xyzzy_fifteenth"}
    assert read - set(DECLARED) == {"xyzzy_fourteenth", "xyzzy_fifteenth"}


def test_the_scan_resolves_a_key_read_through_a_module_level_constant(tmp_path):
    """The other half of the scan's claim, also constructed.

    A key spelled once at module scope and read through that name is still a
    key the harness reads. A scan that saw only string literals would report
    such a key as unread, and the equality above would then have to be weakened
    to accommodate a key the schema declares and the scan cannot see — which is
    how a coverage rule stops meaning anything.
    """
    planted = tmp_path / "reads_through_a_constant.py"
    planted.write_text(
        'SOME_KEY = "xyzzy_named"\n'
        "def read(config):\n"
        "    return config.get(SOME_KEY), config[SOME_KEY]\n",
        encoding="utf-8")
    assert keys_read_under([planted]) == {"xyzzy_named"}

    # And the negative half: a name bound inside a function is not a module
    # constant, so it resolves to nothing rather than to whatever a same-named
    # constant elsewhere happens to hold.
    local = tmp_path / "reads_through_a_local.py"
    local.write_text(
        "def read(config, names):\n"
        "    for chosen in names:\n"
        "        yield config.get(chosen)\n",
        encoding="utf-8")
    assert keys_read_under([local]) == set()

    # And over the real module that does it: the constant the coordinator
    # spells the retention key with resolves to the key the schema declares.
    read = keys_read_in(REPO_ROOT / "orchestration" / "story_coordinator.py")
    assert "history_retention_days" in read
    assert "HISTORY_RETENTION_KEY" not in read


# --------------------------------------------------------------------------
# The behavioural proofs
# --------------------------------------------------------------------------


def test_branch_prefix_names_the_branch_the_run_creates_and_works_on(tmp_path):
    run = complete_run(tmp_path)
    assert run.state["branch"] == "xyzzy-branch/story-001"
    assert "xyzzy-branch/story-001" in branches(run.target)
    assert "story/story-001" not in branches(run.target)
    assert story_coordinator.story_branch(run.config, STORY_ID) == \
        "xyzzy-branch/story-001"


def test_worktree_dir_is_where_a_run_cuts_the_tree_it_works_in(tmp_path):
    """The configured directory is where the run's worktree is created.

    Varied to a value the harness would never pick, and relative, so the
    resolution against the target root is exercised as well as the value: the
    tree lands beside the target rather than in the sibling directory named for
    it that the harness picks for itself. What is observed is the run *working*
    there — its run directory, its state and the branch that tree stands on —
    rather than a directory merely existing, and the harness's own default path
    is observed not to have been created at all.

    With the key no longer read the resolution falls back to that default and
    the run's tree is somewhere else entirely, so the run directory this
    fixture's fake runner writes into is not the one the coordinator resolves
    and the run cannot complete.
    """
    run = complete_run(tmp_path)
    # The tree inside the configured directory is named for the branch with the
    # configured branch_prefix dropped off the front since story-197, so the
    # varied `xyzzy-branch/` is stripped and `story-001` is what remains. The
    # key this proof is about is the directory above it, which is unchanged;
    # the branch itself is still read off the tree below.
    configured = run.target.parent / "xyzzy-worktrees" / "story-001"
    assert run.run_root == configured
    assert configured.is_dir()
    assert run.run_dir == configured / str(VARYING["runs_dir"]) / STORY_ID
    assert (run.run_dir / "state.json").is_file()
    assert worktrees.standing_branch(configured) == "xyzzy-branch/story-001"
    # The sibling the harness would have picked for itself, absent because the
    # configured value is what was obeyed.
    assert not (run.target.parent / f"{run.target.name}-worktrees").exists()
    # And the developer's own checkout is left where it was, with no run
    # directory in it and standing on the branch it started on.
    assert not (run.target / str(VARYING["runs_dir"]) / STORY_ID).exists()
    assert worktrees.standing_branch(run.target) == "main"


def test_base_branch_is_the_base_the_run_resolves_and_cuts_its_tree_from(
        tmp_path):
    """The configured base is what `resolve_base` returns and what the run's
    worktree is cut from.

    `xyzzy-base` carries a commit `main` does not, and the file that commit
    adds is the whole of the difference between the two: it is in the tree the
    run works in exactly when the branch was cut from the configured base. With
    the key no longer read the base resolves to `main`, the worktree is cut
    from there, and the file is not in it — so this cannot pass against a
    harness that ignores the key.

    What is decided on is what the branch is cut *from* rather than where the
    invoked checkout is standing. Since story-117 a run cuts its worktree from
    the base by name and `base_problems` is asked without its
    HEAD-standing-on-the-base leg, which is the leg
    `tests/test_planning_runs_on_its_own_worktree.py` holds for the caller that
    still cuts from HEAD.
    """
    run = complete_run(tmp_path, _branches=("xyzzy-base",))
    assert story_coordinator.resolve_base(run.target, run.config, None) == \
        "xyzzy-base"
    assert run.state["branch"] == "xyzzy-branch/story-001"
    marker = branch_marker("xyzzy-base")
    assert (run.run_root / marker).is_file()
    # The control for the half above: the marker is not everywhere in the
    # fixture. The invoked checkout is standing on `main`, which is where a
    # harness ignoring the key would have cut the worktree from, and the file
    # is not there — so its presence in the run root is the base being obeyed
    # rather than the fixture carrying it on every branch.
    assert not (run.target / marker).exists()


def test_stories_dir_is_where_the_story_artifact_is_read_from(tmp_path):
    run = complete_run(tmp_path)
    assert (run.target / ".harness" / "xyzzy-stories" /
            f"{STORY_ID}.yaml").is_file()
    assert not (run.target / ".harness" / "stories").exists()
    # The story text the run actually read reached the stage prompts, so this
    # is the artifact at the configured path governing rather than merely
    # sitting there.
    assert "Sample story for coordinator tests" in run.prompt_for(run.first_stage)


#: What the fixture enqueues so there is something for a sync command to file.
#: The identity carries the token for the same reason every varying value
#: does: nothing the harness recognises may be what makes this land.
SYNC_IDENTITY = {"kind": "xyzzy-finding", "subject": STORY_ID}
SYNC_PAYLOAD = {"title": "xyzzy: something to file"}


@dataclass
class Sweep:
    """One drain of a fixture target's queue, and what it left behind.

    The sweep keys are read in `orchestration/outbox_sweep.py`, which both
    `scripts/l5-sync` and the coordinator's two opportunistic sweeps go
    through. Their proofs are driven at that seam rather than through
    `run_story`, because what they govern is the drain rather than anything a
    stage does. The script is loaded through the shared loader, so a proof
    running in a mutated copy loads that copy's script — and, through it, that
    copy's seam — rather than this repository's.
    """

    entry: dict
    transport: object
    problem: str


def swept(tmp_path: Path, *, sleeps: int = 0, run: bool = True,
          **overrides: object) -> Sweep:
    """Build a fixture target, install its sync command, and drain its queue.

    The command is a file this fixture writes, at the path the configuration
    names, printing a reference this module chose. Nothing reaches a network,
    and the path carries the token — so an entry landed with that reference
    can only have come from the harness running the *configured* command.

    `run=False` stops before the drain, so a caller whose subject is the bound
    the harness *built the transport with* can read it off the transport
    without running any command at all. That half of the bound's proof then
    depends on no machine at all.
    """
    values = fixture_config(**overrides)
    target = build_target(tmp_path, values)
    command = target / SYNC_COMMAND_REL
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(
        "#!/bin/sh\n"
        + (f"sleep {sleeps}\n" if sleeps else "")
        + f'echo "{SYNC_REFERENCE}"\n',
        encoding="utf-8")
    command.chmod(0o755)

    queue = outbox.queue_dir(target)
    key = outbox.enqueue(queue, SYNC_PAYLOAD, SYNC_IDENTITY)
    l5_sync = conftest.load_script("l5-sync")
    transport, problem = l5_sync.build_transport(
        harness_config.load_config(target), target)
    if run and (transport is not None or not problem):
        outbox.sync(queue, transport)
    return Sweep(entry=entry_of(target, key), transport=transport,
                 problem=problem)


def entry_of(target: Path, key: str) -> dict:
    """The entry at `key`, from whichever of the two directories holds it.

    story-107 split the queue in two: what is still to be filed stays in the
    queue, and a landed entry is relocated into the receipt index. What the
    proofs below read off an entry is which command filed it, with what
    reference and under what bound — a question about the entry rather than
    about a directory — so this asks in the index-first order the outbox's own
    single-key read uses.
    """
    for directory in (outbox.receipts_dir(target), outbox.queue_dir(target)):
        path = outbox.entry_path(directory, key)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise AssertionError(f"neither directory beneath {target} holds {key}")


def test_sync_command_is_the_command_an_entry_is_filed_by_running(tmp_path):
    """The configured command is the one that ran, observed at the entry.

    The reference on the landed entry is the one the fixture's own script
    printed, and that script sits at the configured path and nowhere else. A
    harness that had stopped reading the key would build no transport at all,
    and the entry would still be pending.

    Nothing here is about how long a command may run, so the sweep is not held
    to the tight bound the three proofs below pin — the command key is what is
    asserted, and the machine's spawn latency is not.
    """
    swept_queue = swept(tmp_path, **not_about_the_sync_bound())
    assert swept_queue.problem == ""
    assert swept_queue.transport.command == SYNC_COMMAND
    assert swept_queue.entry["state"] == outbox.LANDED
    assert swept_queue.entry["reference"] == SYNC_REFERENCE


def test_sync_timeout_seconds_is_the_bound_a_sync_command_is_held_to(tmp_path):
    """The configured number is the bound the harness built the transport with.

    Read off the transport the harness built for a fixture target, with no
    command run and no clock consulted, so nothing about this half can depend
    on the machine. A harness that had fallen back to the default written in
    harness source would carry that number here instead.
    """
    built = swept(tmp_path, run=False)
    assert built.problem == ""
    assert built.transport.timeout == SYNC_TIMEOUT


def test_a_sync_command_sleeping_past_the_bound_is_killed_and_left_pending(
        tmp_path):
    """The half that separates the configured value from the harness default.

    A command asked to sleep for longer than the configured bound and less
    than the default is killed at the configured bound, and its entry is left
    pending naming that bound. A loaded machine makes the command slower and
    the kill more certain, so this half never reports inconclusive: it is the
    proof of the key, and it survives whatever becomes of the half below.
    """
    beyond = swept(tmp_path, sleeps=SLEEPS_PAST_THE_BOUND)
    assert beyond.entry["state"] == outbox.PENDING
    assert "reference" not in beyond.entry
    assert str(SYNC_TIMEOUT) in beyond.entry["last_error"]


def entry_that_got_to_land(sweep: Sweep, bound: float) -> dict:
    """The swept entry, or an inconclusive report if the bound arrived first.

    An entry left pending naming the bound, from a command that was asked to
    sleep for nothing at all, says that the fixture's own shell script did not
    finish inside `bound` on this machine. That is a claim about how fast the
    machine spawns a process rather than about whether the harness obeyed the
    key, and the two tests above have already settled the key without it.
    """
    entry = sweep.entry
    if entry["state"] == outbox.PENDING and str(bound) in entry.get(
            "last_error", ""):
        machine_load.inconclusive(
            f"a sync command asked to sleep for nothing was still killed at "
            f"the configured {bound}s bound, so this machine did not let a "
            f"command that lands be observed landing")
    return entry


def test_a_sync_command_that_finishes_inside_the_bound_lands(tmp_path):
    """The other side of the bound: it kills, and it also lets through.

    The command here sleeps for nothing, so the only thing between it and the
    entry is how long the machine takes to spawn a shell. That is a
    precondition rather than the claim, and when the machine does not meet it
    this reports inconclusive — taking neither of the two tests above with it.
    """
    entry = entry_that_got_to_land(swept(tmp_path), SYNC_TIMEOUT)
    assert entry["state"] == outbox.LANDED
    assert entry["reference"] == SYNC_REFERENCE


def counting_sync_command(target: Path, values: dict) -> Path:
    """The fixture's sync command, rewritten to record every invocation.

    The same script `swept` installs — at the configured path, printing the
    reference this module chose, reaching no network — with one line added that
    appends the key it was handed to a journal. Counting the lines is how many
    entries were *attempted*, which is what the bound bounds.
    """
    command = target / SYNC_COMMAND_REL
    command.parent.mkdir(parents=True, exist_ok=True)
    journal = target / "xyzzy-filing-attempts.log"
    command.write_text(
        "#!/bin/sh\n"
        f'echo "$L5_SYNC_KEY" >> "{launching.posix_path(journal)}"\n'
        f'echo "{SYNC_REFERENCE}"\n',
        encoding="utf-8")
    command.chmod(0o755)
    return journal


def test_sweep_max_entries_is_the_bound_on_what_one_sweep_attempts(tmp_path):
    """The configured bound decides how much of the queue one sweep touches.

    A queue holding more pending entries than the bound has exactly the bound
    attempted, observed at the command rather than inferred from the summary:
    the fixture's own script records each invocation, and it sits at the
    configured path and nowhere else. What the bound left is named rather than
    truncated silently, so the note is asked for the bound and the remainder.

    Both numbers are pinned. The seeded queue sits between the configured bound
    and the default written in harness source, so a harness that had fallen
    back to that default would file every entry and leave no remainder at all.

    Nothing here is about how long a command may run, so the sweep is not held
    to the tight sync bound — the count is what is asserted, and the machine's
    spawn latency is not.
    """
    values = fixture_config(**not_about_the_sync_bound())
    target = build_target(tmp_path, values)
    journal = counting_sync_command(target, values)

    queue = outbox.queue_dir(target)
    for ordinal in range(SEEDED_PENDING_ENTRIES):
        assert outbox.enqueue(
            queue, SYNC_PAYLOAD, {**SYNC_IDENTITY, "ordinal": ordinal})

    summary = outbox_sweep.sweep(
        target, harness_config.load_config(target), REPO_ROOT)

    attempted = journal.read_text(encoding="utf-8").splitlines()
    assert len(attempted) == SWEEP_MAX_ENTRIES
    assert len(set(attempted)) == SWEEP_MAX_ENTRIES, "one entry was filed twice"
    assert summary.landed == SWEEP_MAX_ENTRIES
    # The rest are left pending and unattempted rather than dropped, and what
    # landed became a receipt rather than being lost — so every entry seeded is
    # still held, in one of the two directories story-107 split them across.
    left = SEEDED_PENDING_ENTRIES - SWEEP_MAX_ENTRIES
    assert summary.pending == left
    assert len(outbox.entry_files(queue)) == left
    assert len(outbox.entry_files(outbox.receipts_dir(target))) == \
        SWEEP_MAX_ENTRIES

    stated = " ".join(summary.notes)
    assert str(SWEEP_MAX_ENTRIES) in stated, stated
    assert str(left) in stated, stated


def filed_through_a_tracker_block(directory: Path, *, block: bool
                                  ) -> tuple[dict, Path, str]:
    """Build a fixture target, give it the `tracker` block or not, and drain its queue.

    The target configures every varying value except the four command keys,
    which a block naming an adapter is refused beside. With `block`, its
    configuration file also carries a block naming the GitHub adapter. The
    fake `gh` the suite writes stands in for GitHub, named in this process's
    environment because the adapter runs in this process, so nothing reaches
    a network. Returns the entry, the fake's ledger and the entry's key.
    """
    values = {key: value for key, value in
              fixture_config(**not_about_the_sync_bound()).items()
              if key not in tracker.COMMAND_KEYS.values()}
    target = build_target(directory, values)
    if block:
        configuration = target / ".harness" / "config.yaml"
        configuration.write_text(
            configuration.read_text(encoding="utf-8")
            + conftest.tracker_block_text(), encoding="utf-8")
    environment, ledger = conftest.fake_tracker(directory)
    queue = outbox.queue_dir(target)
    key = outbox.enqueue(queue, SYNC_PAYLOAD, SYNC_IDENTITY)
    with conftest.tracker_environment(environment):
        transport, problem = outbox_sweep.build_transport(
            harness_config.load_config(target), target)
        assert problem == "", problem
        if transport is not None:
            outbox.sync(queue, transport)
    return entry_of(target, key), ledger, key


def test_the_tracker_block_names_the_adapter_an_entry_is_filed_through(tmp_path):
    """The block is what reaches the tracker, observed at the fake `gh`.

    With the block naming the GitHub adapter, the entry lands on the one issue
    the fake filed, whose body carries the entry's key. A harness that had
    stopped reading the block would build no transport, the fake would file
    nothing and the entry would still be pending.
    """
    entry, ledger, key = filed_through_a_tracker_block(
        tmp_path / "with-the-block", block=True)
    filed = conftest.tracker_ledger(ledger)["issues"]
    assert len(filed) == 1, filed
    assert f"{github_tracker.KEY_MARKER_PREFIX}{key}" in filed[0]["body"]
    assert entry["state"] == outbox.LANDED
    assert entry["reference"] == filed[0]["url"]

    # Without the block the same fixture asks the fake nothing and its entry
    # stays pending. The half above is this absence's control: the same fake
    # under the same fixture records what it is asked, so its silence here is
    # the missing block's doing rather than a fake that cannot be reached.
    left, untouched, _ = filed_through_a_tracker_block(
        tmp_path / "without-the-block", block=False)
    assert left["state"] == outbox.PENDING
    assert conftest.tracker_attempts(untouched) == []


def asked_what_is_filed(tmp_path: Path, *, sleeps: int = 0, items: int = 1,
                        **overrides) -> filed_query.Answer:
    """Build a fixture target, install its query command, and ask it a question.

    The command is a file this fixture writes, at the path the configuration
    names, printing a document this module composed. Nothing reaches a network,
    and the path and the item keys carry the token — so an answer naming those
    keys can only have come from the harness running the *configured* command.

    The three query keys are read in `orchestration/filed_query.py`, which is
    the only module that invokes the command, so their proofs are driven at
    that seam rather than through `run_story`: what they govern is one question
    put to one command rather than anything a stage does.
    """
    values = fixture_config(**overrides)
    target = build_target(tmp_path, values)
    command = target / QUERY_COMMAND_REL
    command.parent.mkdir(parents=True, exist_ok=True)
    answer = json.dumps({"items": [
        {"key": f"{QUERY_ITEM_KEY}-{ordinal}",
         "title": f"the {ordinal}th thing already filed"}
        for ordinal in range(items)]})
    document = command.parent / "answer.json"
    document.write_text(answer, encoding="utf-8")
    command.write_text(
        "#!/bin/sh\n"
        + (f"sleep {sleeps}\n" if sleeps else "")
        + f'cat "{launching.posix_path(document)}"\n',
        encoding="utf-8")
    command.chmod(0o755)

    return filed_query.query(
        QUERY_PATHS, harness_config.load_config(target), target)


def not_about_the_bound() -> dict[str, object]:
    """The departure a query proof that says nothing about the bound makes.

    The key is read off the query module rather than written here, so it is the
    key the harness reads. See `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER` for why
    these proofs configure a bound of their own.
    """
    return {filed_query.TIMEOUT_KEY: BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER}


def not_about_the_sync_bound() -> dict[str, object]:
    """The departure a sync proof that says nothing about the bound makes.

    The key is read off the sweep module rather than written here, so it is
    the key the harness reads. See `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER`
    for why these proofs configure a bound of their own; the reason is the
    same for every command a fixture here spawns.
    """
    return {outbox_sweep.TIMEOUT_KEY: BOUND_THE_OTHER_SYNC_PROOFS_RUN_UNDER}


def not_about_the_item_bound() -> dict[str, object]:
    """The departure an item proof that says nothing about the bound makes.

    The key is read off the item-update module rather than written here, so
    it is the key the harness reads. See
    `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER` for why these proofs configure a
    bound of their own; the reason is the same for every command a fixture
    here spawns.
    """
    return {item_update.TIMEOUT_KEY: BOUND_THE_OTHER_ITEM_PROOFS_RUN_UNDER}


def test_filed_query_command_is_the_command_the_question_is_put_to(tmp_path):
    """The configured command is the one that answered, observed at the answer.

    The item key the answer carries is the one the fixture's own script
    printed, and that script sits at the configured path and nowhere else. A
    harness that had stopped reading the key would ask nothing at all, and the
    answer would know nothing instead of reporting an item.

    Nothing here is about how long a command may run, so the query is not held
    to the tight bound the two proofs below pin — the command key is what is
    asserted, and the machine's spawn latency is not.
    """
    answer = asked_what_is_filed(tmp_path, **not_about_the_bound())
    assert answer.answered is True, answer.reason
    assert [item.key for item in answer.items] == [f"{QUERY_ITEM_KEY}-0"]

    settings, problem = filed_query.resolve_settings(dict(VARYING))
    assert problem == ""
    assert settings.command == QUERY_COMMAND


def test_filed_query_timeout_seconds_is_the_bound_a_query_is_held_to(tmp_path):
    """The configured number is the bound the harness resolves for a query.

    Read off the settings the query module resolves, with no command run and
    no clock consulted, so nothing about this half can depend on the machine.
    A harness that had fallen back to the default written in harness source
    would carry that number here instead.
    """
    settings, problem = filed_query.resolve_settings(dict(VARYING))
    assert problem == ""
    assert settings.timeout == FILED_QUERY_TIMEOUT


def test_a_query_command_sleeping_past_the_bound_is_killed_and_unanswered(
        tmp_path):
    """The half that separates the configured value from the harness default.

    A command asked to sleep for longer than the configured bound and less
    than the default is killed at the configured bound, and the answer knows
    nothing and names that bound. A loaded machine makes the command slower
    and the kill more certain, so this half never reports inconclusive: it is
    the proof of the key, and it survives whatever becomes of the half below.
    """
    beyond = asked_what_is_filed(tmp_path, sleeps=QUERY_SLEEPS_PAST_THE_BOUND)
    assert beyond.answered is False
    assert beyond.items == ()
    assert str(FILED_QUERY_TIMEOUT) in beyond.reason


def answer_that_got_to_be_heard(answer: filed_query.Answer,
                                bound: float) -> filed_query.Answer:
    """The answer, or an inconclusive report if the bound arrived first.

    An unanswered query naming the bound, from a command that was asked to
    sleep for nothing at all, says that the fixture's own shell script did not
    finish inside `bound` on this machine. That is a claim about how fast the
    machine spawns a process rather than about whether the harness obeyed the
    key, and the two tests above have already settled the key without it.
    """
    if not answer.answered and str(bound) in answer.reason:
        machine_load.inconclusive(
            f"a query command asked to sleep for nothing was still killed at "
            f"the configured {bound}s bound, so this machine did not let a "
            f"command that answers be observed answering")
    return answer


def test_a_query_command_that_answers_inside_the_bound_is_heard(tmp_path):
    """The other side of the bound: it kills, and it also lets through.

    The command here sleeps for nothing, so the only thing between it and the
    answer is how long the machine takes to spawn a shell. That is a
    precondition rather than the claim, and when the machine does not meet it
    this reports inconclusive — taking neither of the two tests above with it.
    """
    inside = answer_that_got_to_be_heard(asked_what_is_filed(tmp_path),
                                         FILED_QUERY_TIMEOUT)
    assert inside.answered is True, inside.reason


def test_filed_query_max_items_is_the_bound_on_what_one_answer_carries(tmp_path):
    """The configured bound decides how much of an answer is read.

    A command answering with more items than the bound has exactly the bound
    read, in the command's own order. One path is asked about, so there is no
    question about fewer to ask in its place, and the path is named as not
    checked in full with the bound and how many items were not read, rather
    than the rest being dropped silently. Both numbers are pinned: the
    answered count sits between the configured bound and the default written
    in harness source, so a harness that had fallen back to that default would
    read every item and name nothing.
    """
    answer = asked_what_is_filed(tmp_path,
                                 items=ITEMS_THE_COMMAND_ANSWERS_WITH,
                                 **not_about_the_bound())
    assert answer.answered is True, answer.reason
    assert [item.key for item in answer.items] == [
        f"{QUERY_ITEM_KEY}-{ordinal}" for ordinal in range(FILED_QUERY_MAX_ITEMS)]

    not_read = ITEMS_THE_COMMAND_ANSWERS_WITH - FILED_QUERY_MAX_ITEMS
    assert [one.path for one in answer.unchecked] == list(QUERY_PATHS)
    stated = answer.unchecked[0].reason
    assert str(FILED_QUERY_MAX_ITEMS) in stated, stated
    assert str(not_read) in stated, stated


def published_from(tmp_path: Path, *, sleeps: int = 0,
                   **overrides) -> tuple[item_update.Published, Path]:
    """Build a fixture target, install its item command, and publish onto it.

    The command is a file this fixture writes, at the path the configuration
    names, recording the question it was handed. Nothing reaches a tracker, and
    the path, the item key and the projected document carry the token — so a
    record naming them can only have come from the harness running the
    *configured* command.

    The two publish keys are read in `orchestration/item_update.py`, which is
    the only module that invokes the command, so their proofs are driven at
    that seam rather than through `run_story`: no run reaches this path at all.
    """
    values = fixture_config(**overrides)
    target = build_target(tmp_path, values)
    command = target / ITEM_COMMAND_REL
    command.parent.mkdir(parents=True, exist_ok=True)
    recorded = command.parent / "published.json"
    command.write_text(
        "#!/bin/sh\n"
        + (f"sleep {sleeps}\n" if sleeps else "")
        + f'cat > "{launching.posix_path(recorded)}"\n',
        encoding="utf-8")
    command.chmod(0o755)

    answer = item_update.publish(
        ITEM_KEY, STORY_ID, ITEM_PROJECTION,
        harness_config.load_config(target), target)
    return answer, recorded


def test_item_update_command_is_the_command_a_story_is_published_by(tmp_path):
    """The configured command is the one that published, observed at the item.

    The question the fixture's own script recorded is the one the harness sent,
    and that script sits at the configured path and nowhere else. A harness
    that had stopped reading the key would publish nothing at all, and there
    would be no record to read.

    Nothing here is about how long a command may run, so the publish is not
    held to the tight bound the proof below pins — the command key is what is
    asserted, and the machine's spawn latency is not.
    """
    answer, recorded = published_from(tmp_path, **not_about_the_item_bound())

    assert answer.published is True, answer.reason
    question = json.loads(recorded.read_text(encoding="utf-8"))
    assert question["key"] == ITEM_KEY
    assert question["story_id"] == STORY_ID
    assert question["document"] == ITEM_PROJECTION


def test_an_item_command_sleeping_past_the_bound_is_killed_and_publishes_nothing(
        tmp_path):
    """The half that separates the configured value from the harness default.

    A command asked to sleep for longer than the configured bound and less than
    the default is killed at the configured bound, and the answer says it did
    not publish and names that bound. A loaded machine makes the command slower
    and the kill more certain, so this never reports inconclusive.

    Its control is the test above: the same command with no sleep in it, which
    publishes and is recorded. That control runs under the harness default
    bound rather than this one, since nothing it asserts is about the bound —
    so what ties this kill to the configured number is not the control but the
    reason the answer carries, which names `ITEM_UPDATE_TIMEOUT` and would
    name the default had the harness fallen back to it.
    """
    answer, recorded = published_from(tmp_path,
                                      sleeps=ITEM_SLEEPS_PAST_THE_BOUND)

    assert answer.published is False
    assert str(ITEM_UPDATE_TIMEOUT) in answer.reason
    assert not recorded.exists()


@dataclass
class PublishedPass:
    """What one suite-pass publish said, and where its command recorded."""

    said: str
    recorded: Path
    commit: str


def not_about_the_pass_bound() -> dict[str, object]:
    """The departure a pass proof that says nothing about the bound makes.

    The key is read off the suite-pass module rather than written here, so it
    is the key the harness reads. See `BOUND_THE_OTHER_QUERY_PROOFS_RUN_UNDER`
    for why these proofs configure a bound of their own.
    """
    return {suite_pass.TIMEOUT_KEY: BOUND_THE_OTHER_PASS_PROOFS_RUN_UNDER}


def published_pass_from(tmp_path: Path, *, sleeps: int = 0,
                        **overrides) -> PublishedPass:
    """A fixture target whose push landed, its pass command, and one publish.

    The target is pushed to a bare repository standing in for its remote, and
    the clean-clone record beside it is an unnarrowed pass of exactly the
    pushed tip, so the one thing between the publish and the command is the
    configuration. The command is a file this fixture writes at the path the
    configuration names, recording the question it was handed outside the
    target. Nothing reaches a tracker.

    The two keys are read in `orchestration/suite_pass.py` and the coordinator
    acts on them after a completed run's push, so their proofs are driven at
    that publish rather than through `run_story`: the fixture workflow strips
    the clean-clone check, because the fixture's test command does not exist.
    """
    values = fixture_config(**overrides)
    target = build_target(tmp_path, values)
    remote = tmp_path / "xyzzy-remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(target, "remote", "add", "origin", str(remote))
    _git(target, "push", "-q", "origin", "main")
    commit = _git(target, "rev-parse", "HEAD").stdout.strip()
    config = harness_config.load_config(target)

    tree = suite_pass.tree_of(target, commit)
    run_dir = target / str(values["runs_dir"]) / STORY_ID
    run_dir.mkdir(parents=True)
    _write_json(run_dir / PASS_RECORD, {
        "ran": True, "command": str(values["test_command"]),
        "runner": str(values["verification_runner"]), "scope": [],
        "exit_code": 0, "tree": tree,
        "fingerprint": suite_pass.fingerprint(target, tree, target_root=target,
                                              config=config),
    })

    command = target / PASS_COMMAND_REL
    command.parent.mkdir(parents=True, exist_ok=True)
    recorded = tmp_path / "xyzzy-published-pass.json"
    command.write_text(
        "#!/bin/sh\n"
        + (f"sleep {sleeps}\n" if sleeps else "")
        + f'cat > "{launching.posix_path(recorded)}"\n',
        encoding="utf-8")
    command.chmod(0o755)

    standing = story_coordinator.RemoteStanding(
        remote="origin", branch="main", local_tip=commit, remote_tip=commit)
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        story_coordinator._publish_suite_pass(
            story_coordinator.RunState(story_id=STORY_ID, branch="main"),
            target, config,
            [{"name": "xyzzy-verifier", "clean_clone": {"result": PASS_RECORD}}],
            story_coordinator.BranchPush(remote="origin", branch="main",
                                         standing=standing),
            "origin", run_dir)
    return PublishedPass(said.getvalue(), recorded, commit)


def test_suite_pass_command_is_the_command_a_pass_is_published_by(tmp_path):
    """The configured command is the one that published, observed at its record.

    The question the fixture's own script recorded is the one the harness
    handed it, and that script sits at the configured path and nowhere else. A
    harness that had stopped reading the key would invoke nothing at all, and
    there would be no record to read.

    Nothing here is about how long a command may run, so the publish is not
    held to the tight bound the proof below pins.
    """
    published = published_pass_from(tmp_path, **not_about_the_pass_bound())

    question = json.loads(published.recorded.read_text(encoding="utf-8"))
    assert question["commit"] == published.commit
    assert question["story_id"] == STORY_ID
    assert question["remote"] == "origin"


def test_a_pass_command_sleeping_past_the_bound_is_killed_and_publishes_nothing(
        tmp_path):
    """The half that separates the configured value from the harness default.

    A command asked to sleep for longer than the configured bound and less than
    the default is killed at the configured bound, and the line the run says
    names that bound. A loaded machine makes the command slower and the kill
    more certain, so this never reports inconclusive. Its control is the test
    above: the same command with no sleep in it, which publishes and is
    recorded.
    """
    published = published_pass_from(tmp_path,
                                    sleeps=PASS_SLEEPS_PAST_THE_BOUND)

    assert not published.recorded.exists()
    assert str(SUITE_PASS_TIMEOUT) in published.said


def inspection_finding(ordinal: int) -> dict:
    """One conforming finding, distinguishable from the ones beside it.

    It names the fixture's own workflow, because the workflows a finding may
    name are the definitions the harness root holds and this fixture's harness
    holds exactly one.
    """
    return {
        "title": f"xyzzy: the {ordinal}th defect this inspection found",
        "slug": f"xyzzy-defect-{ordinal}",
        "body": f"{INSPECT_SOURCE_FILE}:1 is where it is",
        "category": INSPECT_BRIEF["properties"]["category"]["enum"][0],
        "severity": min(INSPECT_BRIEF["properties"]["severity"]["enum"]),
        "confidence": INSPECT_BRIEF["properties"]["confidence"]["enum"][0],
        "effort": INSPECT_BRIEF["properties"]["effort"]["enum"][0],
        "workflow": FIXTURE_WORKFLOW,
        "paths": [INSPECT_SOURCE_FILE],
    }


class InspectingRunner:
    """Stands in for `agent_runner.run_agent` for one inspection.

    It reaches no model: it records what each invocation was handed and writes
    the findings artifact the invocation was asked for. Only the *first*
    invocation writes findings, so the count the cap is applied to is the one
    this fixture chose rather than that count multiplied by however many
    scopes the configuration happens to produce.

    Every invocation writes a findings artifact all the same, an empty report
    where it has no findings to give. That is what the sentence above means
    and it is not the same as writing nothing: since story-198 an invocation
    that produces *no* artifact is made a second time, so a fixture that wrote
    nothing on its later calls would have every scope after the first invoked
    twice — coupling each proof here to the retry's bound, which none of them
    is about. An empty report is a real answer and is invoked once.
    """

    def __init__(self, artifact: Path, findings: list):
        self.artifact = Path(artifact)
        self.findings = list(findings)
        self.calls: list[dict] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode,
                 model, allowed_tools=None, max_budget_usd=None,
                 suite_command=None, run_dir=None, effort=None):
        first = not self.calls
        self.calls.append({"stage": stage, "prompt": prompt,
                           "max_budget_usd": max_budget_usd})
        self.artifact.write_text(
            json.dumps({"findings": self.findings if first else []}),
            encoding="utf-8")
        return AgentResult(ok=True, result_text="inspected")


@dataclass
class Inspection:
    """One inspection of a fixture target, and what a proof reads off it."""

    report: object
    runner: InspectingRunner
    target: Path

    @property
    def scopes(self) -> list[str]:
        return [scope.path for scope in self.report.scopes]

    @property
    def entries(self) -> list[Path]:
        return outbox.entry_files(outbox.queue_dir(self.target))


def inspected(tmp_path: Path, *, findings: int = 1, omit: tuple = (),
              **overrides) -> Inspection:
    """Build the fixture and inspect it through a fake runner.

    `omit` deletes keys from the fixture's configuration, which is how a proof
    observes what the harness does with a key the target never declared — the
    other half of pinning a bound, beside configuring a value no harness would
    pick.

    The two bounds an invocation runs under are read in
    `orchestration/inspection.py`, which is the only module that resolves a
    scope or bounds an invocation, so their proofs are driven at that seam
    rather than through `run_story`. The file cap the post-story inspection is
    bounded by is a different question and is proven through a run, below.
    """
    values = fixture_config(**overrides)
    for key in omit:
        values.pop(key, None)
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values)
    source = target / INSPECT_SOURCE_FILE
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("def inspected():\n    return True\n", encoding="utf-8")
    _git(target, "add", "-A")
    _git(target, "commit", "-q", "-m", "the tree to be inspected")

    config = harness_config.load_config(target)
    artifact, _ = inspection.findings_paths(target, config)
    runner = InspectingRunner(
        artifact, [inspection_finding(ordinal) for ordinal in range(findings)])
    report = inspection.inspect(target, config, harness, runner=runner)
    return Inspection(report=report, runner=runner, target=target)


def test_source_dirs_names_the_scopes_an_inspection_covers(tmp_path):
    """The configured prefixes are the scopes, one invocation each.

    Observed at the runner rather than inferred from the configuration: the
    invocation is handed the file under the configured prefix, and the scopes
    the inspection covered are that prefix and the configured tests directory
    beside it. A harness that had stopped reading the key would inspect the
    whole tracked tree as one scope instead, which is a different first scope
    and a different prompt.
    """
    found = inspected(tmp_path)

    assert found.scopes == [INSPECT_SOURCE_DIR, str(VARYING["tests_dir"])]
    assert len(found.runner.calls) == 2
    assert INSPECT_SOURCE_FILE in found.runner.calls[0]["prompt"]
    assert inspection.scopes((), dict(VARYING))[0].path == INSPECT_SOURCE_DIR


def test_inspect_max_findings_is_the_bound_on_what_one_inspection_files(
        tmp_path):
    """The configured bound decides how many briefs reach the queue.

    An inspection that found more than the bound files exactly the bound and
    names each excluded finding with its severity, observed at the queue
    rather than inferred from the report alone. Both numbers are pinned: what
    the invocation wrote sits between the configured bound and the default
    written in harness source, so a harness that had fallen back to that
    default would file every one of them and exclude nothing.
    """
    found = inspected(tmp_path, findings=FINDINGS_THE_INVOCATION_WRITES)

    assert len(found.report.filed) == INSPECT_MAX_FINDINGS
    assert len(found.entries) == INSPECT_MAX_FINDINGS

    excluded = found.report.dropped_for(inspection.PAST_THE_CAP)
    assert len(excluded) == FINDINGS_THE_INVOCATION_WRITES - INSPECT_MAX_FINDINGS
    # Named rather than truncated silently: each carries what it was.
    for drop in excluded:
        assert drop.severity is not None
        assert "xyzzy-defect-" in drop.detail


def test_inspect_min_severity_is_the_floor_on_what_an_inspection_files(
        tmp_path):
    """The configured floor decides which severities reach the queue.

    Pinned from both sides in one test, because the two sides need two
    configurations rather than two findings: the finding the invocation writes
    carries the lowest severity the scale defines, which is what the fixture
    floors at, so it is filed — and the same inspection with the key deleted
    runs under the default written in harness source, which is a real floor,
    drops that same finding beneath it and files nothing. A harness that had
    stopped reading the key would fail the first half.

    Observed at the queue as well as at the report, so what is asserted is the
    filing rather than a partition the report happened to describe.
    """
    configured = inspected(tmp_path / "at-the-configured-floor")

    assert [one.slug for one in configured.report.filed] == \
        [inspection_finding(0)["slug"]]
    assert len(configured.entries) == 1
    assert configured.report.dropped_for(inspection.BENEATH_THE_FLOOR) == ()

    defaulted = inspected(tmp_path / "with-the-key-deleted",
                          omit=(inspection.MIN_SEVERITY_KEY,))

    assert defaulted.report.filed == ()
    assert defaulted.entries == []
    dropped = defaulted.report.dropped_for(inspection.BENEATH_THE_FLOOR)
    assert len(dropped) == 1
    assert dropped[0].severity == INSPECT_MIN_SEVERITY


#: Where the fixture puts the files a completed run's inspection reads, and the
#: file the run's own implementer stage changes inside it. The prefix carries
#: the token for the reason every other varying value does.
CHANGED_SOURCE_DIR = "xyzzy-changed/"
CHANGED_SOURCE_FILE = f"{CHANGED_SOURCE_DIR}changed.py"


def files_in_the_inspected_scope() -> list[str]:
    """Every file the fixture tracks in the part of the tree a completed run's
    inspection covers: the one the story changed, and the ones beside it."""
    beside = [f"{CHANGED_SOURCE_DIR}beside_{ordinal}.py"
              for ordinal in range(FILES_IN_THE_INSPECTED_SCOPE - 1)]
    return [CHANGED_SOURCE_FILE, *beside]


class PostStoryInspector:
    """Stands in for `agent_runner.run_agent` for a post-story inspection.

    The coordinator resolves the runner for that invocation itself rather than
    handing down the one a run was given, so this is installed where the
    coordinator reaches for it. It records what it was handed and finds
    nothing: the proof below is about which files reached the invocation.
    """

    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None, run_dir=None, effort=None):
        self.calls.append({"prompt": prompt, "stage": stage, "cwd": Path(cwd)})
        artifact, _ = inspection.findings_paths(
            Path(cwd), harness_config.load_config(Path(cwd)))
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text(json.dumps({"findings": []}), encoding="utf-8")
        return AgentResult(ok=True, result_text="inspected")


@pytest.fixture(autouse=True)
def post_story_inspector(monkeypatch) -> PostStoryInspector:
    """Substituted for every test in this module.

    Every fixture run here configures the file cap, because every declared key
    is varied in every fixture — so every completing run inspects, and without
    this the runs would reach a provider.
    """
    inspector = PostStoryInspector()
    monkeypatch.setattr(agent_runner, "run_agent", inspector)
    return inspector


def test_inspect_after_story_max_files_bounds_what_a_completed_run_inspects(
        tmp_path, post_story_inspector):
    """The configured number of files reaches the invocation, and no more.

    The fixture's inspected directory holds more files than the bound and the
    story changes one of them, so the expansion is the change plus the files
    beside it — more than the bound — and exactly the bound is what the
    invocation is handed. A harness that had stopped reading the key would
    inspect under the declared default, which the fixture's bound differs from,
    and so hand over another number of them; one that read it and ignored it
    would hand over all of them.
    """
    assert INSPECT_AFTER_STORY_MAX_FILES != story_inspection.DEFAULT_MAX_FILES
    assert FILES_IN_THE_INSPECTED_SCOPE > INSPECT_AFTER_STORY_MAX_FILES
    values = fixture_config(source_dirs=[CHANGED_SOURCE_DIR])
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values)
    for relative in files_in_the_inspected_scope():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {relative}\n", encoding="utf-8")
    _git(target, "add", "-A")
    _git(target, "commit", "-q", "-m", "the tree the story changes")

    # The run works in the tree the coordinator resolves as its run root,
    # so the fake runner writes into that run's directory rather than into
    # one under the invoked tree.
    run_root = run_root_of(target)
    run_dir = run_root / str(values["runs_dir"]) / STORY_ID
    runner = RecordingRunner(run_dir, harness, changed=[CHANGED_SOURCE_FILE])
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)

    assert code == 0, runner.calls
    assert len(post_story_inspector.calls) == 1, post_story_inspector.calls
    prompt = post_story_inspector.calls[0]["prompt"]
    reached = [one for one in files_in_the_inspected_scope() if one in prompt]
    assert len(reached) == INSPECT_AFTER_STORY_MAX_FILES, reached
    # The file the story changed is never what the bound trims, and every file
    # the bound took away is named rather than counted: a reader of this run
    # can tell which files the inspection did not read.
    assert CHANGED_SOURCE_FILE in reached
    # Named in the run's own log rather than in events.log: the summary line
    # carries the counts and names the log, and the names themselves live where
    # a watcher reads them. The claim is unchanged — every file the bound took
    # away is named rather than counted.
    said = harness_config.run_log_path(
        run_root, values, STORY_ID).read_text(encoding="utf-8")
    for relative in files_in_the_inspected_scope():
        if relative not in reached:
            assert relative in said, (relative, said)


def test_inspect_max_cost_usd_is_the_allowance_each_invocation_is_given(
        tmp_path):
    """The configured allowance is handed to the invocation, per scope.

    Observed at the runner, which is the only place it is observable: it is
    given to the invocation so the invocation stops itself rather than being
    stopped after the fact. Every invocation carries it, and the report says
    how many invocations were made, so a reader can see that the ceiling
    multiplies with the scopes.
    """
    found = inspected(tmp_path)

    assert [call["max_budget_usd"] for call in found.runner.calls] == \
        [INSPECT_MAX_COST] * len(found.runner.calls)
    assert found.report.invocations == len(found.runner.calls)


def test_runs_dir_is_where_the_run_state_is_written_and_read_back(tmp_path):
    """The configured directory, read inside the tree the run works in.

    A run works in the worktree the coordinator resolves as its run root, so
    the configured directory is resolved against that tree rather than against
    the invoked one — which is also where the default's absence is checked, for
    the same reason.
    """
    run = complete_run(tmp_path)
    assert (run.run_root / ".harness" / "xyzzy-runs" / STORY_ID /
            "state.json").is_file()
    assert not (run.run_root / ".harness" / "runs").exists()
    # The status reader resolves the same directory from the same key, so a
    # run recorded under the configured path is a run `l5-status` can find.
    assert run_status._runs_dir(run.run_root) == \
        run.run_root / ".harness" / "xyzzy-runs"


def test_logs_dir_is_where_the_stage_log_is_written(tmp_path):
    run = complete_run(tmp_path)
    expected = run.run_root / ".harness" / "xyzzy-logs" / f"{STORY_ID}.log"
    assert expected.is_file()
    assert not (run.run_root / ".harness" / "logs").exists()
    assert run.argument("log_path") == [expected] * len(run.stages)


#: A story whose mandate is not a human, so the run's resolution walk has a
#: link to follow and the bound has something to bound. The kind carries the
#: token for the same reason every other varying value does: nothing the
#: harness recognises may be what makes this resolve or fail to.
UNRESOLVED_MANDATE = """
mandate:
  source:
    kind: xyzzy-record
    id: xyzzy-source-1
  conferred_at: 2026-08-28 09:00:00
  conferred_by: ''
  recorded_by: l5-plan
"""


def refused_for_its_mandate(tmp_path: Path, **overrides: object) -> None:
    """One fixture run whose story's mandate does not resolve, and its refusal.

    The story the fixture installs is rewritten before the run and committed,
    so what the run reads is the artifact this proof is about and the tree it
    starts from is one it can account for.
    """
    values = fixture_config(**overrides)
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values)
    story = target / str(values["stories_dir"]) / f"{STORY_ID}.yaml"
    stripped = conftest.STORY.replace(conftest.MANDATE_BLOCK, "")
    assert stripped != conftest.STORY, "the fixture story carried no mandate"
    story.write_text(stripped + UNRESOLVED_MANDATE, encoding="utf-8")
    _git(target, "add", "-A")
    _git(target, "commit", "-q", "-m", "a mandate that does not resolve")
    # The run works in the tree the coordinator resolves as its run root,
    # so the fake runner writes into that run's directory rather than into
    # one under the invoked tree.
    run_root = run_root_of(target)
    run_dir = run_root / str(values["runs_dir"]) / STORY_ID
    runner = RecordingRunner(run_dir, harness)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    assert code == 1
    assert runner.calls == []
    assert not run_dir.exists()


def test_mandate_max_depth_is_the_bound_the_resolution_walk_is_held_to(
        tmp_path, capsys):
    """The configured bound decides which refusal the same artifact gets.

    Under the fixture's bound the chain is refused before its first link is
    followed, and the refusal names the key and the number. Under a bound that
    accommodates it the same chain is followed and refused for the id nothing
    answered for instead — so the number in the configuration is the whole of
    what separates them. A harness that had stopped reading the key would give
    the second refusal both times.
    """
    refused_for_its_mandate(tmp_path / "at-the-bound")
    at_the_bound = capsys.readouterr().err
    assert story_coordinator.MANDATE_MAX_DEPTH_KEY in at_the_bound
    assert f"({MANDATE_DEPTH})" in at_the_bound

    refused_for_its_mandate(tmp_path / "beyond-the-bound",
                            mandate_max_depth=str(MANDATE_DEPTH + 8))
    beyond = capsys.readouterr().err
    assert story_coordinator.MANDATE_MAX_DEPTH_KEY not in beyond
    assert "did not resolve" in beyond

    assert story_coordinator.mandate_max_depth(
        {story_coordinator.MANDATE_MAX_DEPTH_KEY:
            VARYING["mandate_max_depth"]}) == MANDATE_DEPTH


#: The logs the cross-run history declares, read off the declaration rather
#: than written here: the two proofs below need somewhere to look and something
#: to seed, and which logs exist is settled in the schema.
HISTORY_LOGS = tuple(schema_validator.load_schema(
    story_coordinator.CROSS_RUN_HISTORY_SCHEMA)["properties"])


def seeded_history(target: Path, directory: str, days_ago: dict[str, float]) -> None:
    """Write one record per marker into every declared log, and commit them.

    Committed because a run refuses to start from a tree holding work it cannot
    account for, and a history the test seeded is part of the repository the run
    starts *from*.
    """
    path = target / directory
    path.mkdir(parents=True, exist_ok=True)
    for log in HISTORY_LOGS:
        lines = []
        for marker, age in sorted(days_ago.items()):
            when = time.strftime(
                story_coordinator.HISTORY_TIMESTAMP_FORMAT,
                time.localtime(time.time() - age * 86400))
            lines.append(json.dumps({"story_id": marker, "timestamp": when}))
        (path / log).write_text("".join(f"{line}\n" for line in lines),
                                encoding="utf-8")
    _git(target, "add", "-A")
    _git(target, "commit", "-q", "-m", "a history this run did not produce")


def history_markers(target: Path, directory: str, log: str) -> list[str]:
    """The markers a log holds after a run, read in the tree the run worked in.

    The seeding above goes into the invoked checkout and is committed there, so
    the worktree the run cuts inherits it; the pruning then happens in that
    worktree, which is where what survived is read.
    """
    text = (run_root_of(target) / directory / log).read_text(encoding="utf-8")
    return [json.loads(line)["story_id"] for line in text.splitlines() if line]


def test_history_dir_is_where_the_cross_run_records_are_written(tmp_path):
    """The configured directory holds the run's cross-run records, and the
    default holds nothing.

    A harness that had stopped reading the key would write the same records to
    `.harness/history`, where the second assertion finds them.
    """
    run = complete_run(tmp_path)
    configured = run.run_root / str(VARYING["history_dir"])
    assert configured.is_dir()
    # Beneath the configured directory the run's records are in the story's
    # own segment, where a run's records go since story-165.
    segment = harness_config.history_segment(configured, STORY_ID)
    assert segment.is_dir()
    assert {path.name for path in segment.iterdir()} <= set(HISTORY_LOGS)
    assert {path.name for path in segment.iterdir()}
    assert not (run.run_root / harness_config.DEFAULT_HISTORY_DIR).exists()
    # The record really is this run's, so the directory is where the harness
    # wrote rather than merely a directory it created.
    written = [json.loads(line) for log in segment.iterdir()
               for line in log.read_text(encoding="utf-8").splitlines() if line]
    assert [record for record in written if record["story_id"] == STORY_ID]
    assert harness_config.history_dir(run.run_root, run.config) == configured


def test_history_retention_days_is_the_bound_the_prune_applies(tmp_path):
    """The configured bound decides what the run reports, observed rather than
    read.

    Since story-168 a run rewrites nothing: a seeded record older than the
    bound and one newer than it both survive the run byte for byte, and what
    the bound decides is the note the run ends with — naming the bound's value,
    the file holding the older record and the count past the bound in it. A
    harness that had stopped reading the key would fall back to an unset bound
    and end with no such note, which is the half that separates the configured
    value from the fallback.
    """
    values = fixture_config()
    directory = str(values["history_dir"])
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values)
    seeded_history(target, directory, {"older-record": DROPPED_AT_THE_BOUND,
                                       "newer-record": KEPT_AT_THE_BOUND})
    # The run works in the tree the coordinator resolves as its run root,
    # so the fake runner writes into that run's directory rather than into
    # one under the invoked tree.
    run_root = run_root_of(target)
    run_dir = run_root / str(values["runs_dir"]) / STORY_ID
    runner = RecordingRunner(run_dir, harness)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)

    assert code == 0, runner.calls
    for log in HISTORY_LOGS:
        surviving = history_markers(target, directory, log)
        assert "older-record" in surviving, log
        assert "newer-record" in surviving, log
    # The run reported what the bound would drop, naming the bound's value,
    # each file and the count past the bound in it, and the command that
    # prunes — one note, at the run's end.
    events = (run_dir / "events.log").read_text(encoding="utf-8")
    notes = [line for line in events.splitlines()
             if f"history_retention_days={RETENTION_DAYS}" in line]
    assert len(notes) == 1, events
    assert story_coordinator.PRUNE_COMMAND in notes[0]
    for log in HISTORY_LOGS:
        assert f"{log}: 1" in notes[0], notes[0]


def test_standards_dir_is_where_the_injected_standards_are_read_from(tmp_path):
    run = complete_run(tmp_path)
    assert STANDARDS_MARKER in run.prompt_for(run.first_stage)
    assert not (run.target / ".harness" / "standards").exists()


def test_architecture_docs_names_the_documents_injected_into_a_stage(tmp_path):
    run = complete_run(tmp_path)
    # The first stage is told where the configured documents are and opens
    # them itself: their text is not pasted into its prompt, because a
    # document grown large enough pushes the prompt past the model's limit.
    first = run.prompt_for(run.first_stage)
    for document in run.config["architecture_docs"]:
        assert document in first, document
    assert ARCHITECTURE_MARKER not in first
    # The stage confined to a configured architecture document, found by the
    # restriction the coordinator resolves rather than by a name written here.
    documenting = {restriction.stage for restriction
                   in story_coordinator.stage_restrictions(run.definition["stages"])
                   if any(path in run.config["architecture_docs"]
                          for path in restriction.paths)}
    assert documenting, "no stage is confined to a configured architecture document"
    for stage in documenting:
        assert "docs/xyzzy-architecture.md" in run.prompt_for(stage), stage
    assert not (run.target / ".harness" / "docs").exists()


def test_brief_categories_file_is_the_list_a_stage_is_told_the_kinds_from(
        tmp_path):
    """The stage told every kind is told the fixture's list: the kind only
    that list declares, with its definition, and not the harness kind it
    leaves out. A harness that had stopped reading the key would tell the
    stage its own list, which carries the second and not the first."""
    assert KIND_LEFT_OUT is not HARNESS_KINDS[0]
    assert INSPECT_BRIEF["properties"]["category"]["enum"][0] in [
        kind[schema_validator.ENTRY_NAME]
        for kind in FIXTURE_KINDS_DOCUMENT[schema_validator.VOCABULARY_ENTRIES]]

    run = complete_run(tmp_path)
    told = run.prompt_for(conftest.VERIFYING_STAGE)
    assert KIND_ADDED[schema_validator.ENTRY_NAME] in told
    assert KIND_ADDED[schema_validator.ENTRY_DEFINITION] in told
    assert KIND_LEFT_OUT[schema_validator.ENTRY_DEFINITION] not in told
    # The control for that absence: the harness's own list, rendered the way
    # the stage's kinds are, does carry the definition the stage was not told.
    every = context_assembler.BRIEF_CATEGORIES_KEY
    assert context_assembler.brief_category_context(
        run.harness, run.target / BRIEF_KINDS_REL)[every] in told
    assert KIND_LEFT_OUT[schema_validator.ENTRY_DEFINITION] in \
        context_assembler.brief_category_context(run.harness)[every]


def test_workflow_names_the_definition_the_run_actually_executes(tmp_path):
    run = complete_run(tmp_path)
    # The stage no shipped definition declares. Its presence is what
    # distinguishes "the named definition was loaded" from "a definition with
    # the same stages as the shipped one was loaded".
    assert AUDIT_STAGE in run.stages
    assert run.stages == [stage["name"] for stage
                          in fixture_definition(run.harness)["stages"]]
    assert run.stages[-1] == AUDIT_STAGE
    assert (run.run_dir / AUDIT_ARTIFACT).is_file()
    assert AUDIT_STAGE not in [
        stage["name"] for stage in conftest.shipped_workflow(
            REPO_ROOT, "story-workflow")["stages"]]


def test_tests_dir_is_the_location_the_workflow_and_the_prompt_are_governed_at(
        tmp_path):
    """The configured location governs both halves, observed rather than read.

    The fixture configures its tests somewhere no harness would guess, and the
    workflow definition names no directory at all — it carries the token. So
    the restriction the coordinator enforces can only have come from the
    configuration, and the same value has to reach the stage that writes the
    tests, or the stage is told to write them somewhere the coordinator does
    not govern.
    """
    run = complete_run(tmp_path)
    workflow = harness_config.load_workflow(run.harness, FIXTURE_WORKFLOW,
                                            run.config)
    restrictions = story_coordinator.stage_restrictions(workflow["stages"])
    assert restrictions
    # Every prefix the run enforces is one of the run's configured values, and
    # the test location is among them. Which keys the stages reference is the
    # workflow's to say; nothing here is the directory the harness used to
    # assume.
    configured = {run.config["tests_dir"], *run.config["architecture_docs"]}
    prefixes = {path for restriction in restrictions
                for path in restriction.paths}
    assert run.config["tests_dir"] in prefixes
    assert prefixes <= configured, prefixes - configured
    assert "tests/" not in prefixes
    # The stage confined to the test location, which is the stage that writes
    # the tests, is told that location.
    writing_tests = [restriction.stage for restriction in restrictions
                     if restriction.sense == story_coordinator.CONFINEMENT
                     and run.config["tests_dir"] in restriction.paths]
    assert writing_tests, "no stage is confined to the test location"
    assert run.config["tests_dir"] in run.prompt_for(writing_tests[0])
    # The definition itself names no directory: what the restriction resolves
    # to is the configuration's answer and nothing else.
    definition = (run.harness / "workflows" / f"{FIXTURE_WORKFLOW}.json"
                  ).read_text(encoding="utf-8")
    assert "xyzzy-checks/" not in definition
    assert "{{tests_dir}}" in definition


def test_test_command_is_the_command_the_clean_clone_path_builds(tmp_path):
    run = complete_run(tmp_path)
    assert "xyzzy-runner --all" in run.prompt_for(run.first_stage)
    record = clean_clone_record(run)
    # The configured command's own arguments, under the configured
    # runner: `--all` is the half that comes from `test_command`.
    assert record["command"] == "/xyzzy/bin/interpreter --all"


#: The test a stage's record nominates, for the selection proof below. It
#: names nothing that exists: what the proof observes is the command the
#: nomination was substituted into, which is built before anything is run.
NOMINATED_TEST = "xyzzy-nominated-test"


def nomination_record(run: Run) -> dict:
    """What the revert check builds when a record nominates a test.

    Observed rather than completed, for the reason `clean_clone_record` above
    is: `verification_runner` names an executable that does not exist, so the
    selector run reports a run that did not happen — carrying the command it
    would have run — before any clone is built. The check then falls through to
    the whole suite, which cannot run either, so the proof is deterministic and
    depends on no second toolchain.

    Invoked by hand rather than reached through a run, because this fixture's
    workflow strips the declaration that turns the check on; which stage
    declares it is not what this proof is about, so the stage is taken off the
    fixture's own definition rather than written down.
    """
    artifact = "xyzzy-revert-check-result.json"
    definition = json.loads(
        (run.harness / "workflows" / f"{FIXTURE_WORKFLOW}.json").read_text(
            encoding="utf-8"))
    governed = [str(run.values["tests_dir"])]
    baseline = story_coordinator.capture_stage_baseline(
        run.run_dir, run.target, "xyzzy-revert-baseline", "xyzzy-stage",
        governed, accounted_for=set())
    story_coordinator.revert_check(
        run.run_dir, run.target, run.config, artifact,
        (f"{run.values['tests_dir']}test_xyzzy.py",), baseline,
        stage_name=definition["stages"][-1]["name"],
        nomination=NOMINATED_TEST)
    return json.loads((run.run_dir / artifact).read_text(encoding="utf-8"))


def test_test_selection_command_is_what_a_nomination_is_substituted_into(tmp_path):
    """The configured command, with its substitution point replaced and its
    first word swapped for the configured runner.

    `--only` is the half that can only have come from `test_selection_command`,
    and the nominated test standing where `{test}` stood is the substitution
    itself. A harness that had stopped reading the key would record a check
    that fell through with no command built at all.
    """
    run = complete_run(tmp_path)
    record = nomination_record(run)
    assert record["nomination"]["command"] == \
        f"/xyzzy/bin/interpreter --only {NOMINATED_TEST}"
    assert record["nomination"]["short_circuited"] is False
    assert record["nomination"]["test"] == NOMINATED_TEST


def census_record(run: Run) -> dict:
    """What the census check builds for the fixture's configuration.

    Observed rather than completed, for the reason `clean_clone_record` above
    is: the configured census command names a program that does not exist, so
    the check reports a census it could not take — carrying the command it was
    asked to run and the reason it could not. That keeps the proof
    deterministic and free of any dependency on a second toolchain.

    Invoked by hand rather than reached through a run, because no shipped
    definition declares the census on the stages this fixture's workflow
    carries; which stage declares it is not what this proof is about, so the
    stage is taken off the fixture's own definition rather than written down.
    """
    artifact = "xyzzy-census-result.json"
    definition = json.loads(
        (run.harness / "workflows" / f"{FIXTURE_WORKFLOW}.json").read_text(
            encoding="utf-8"))
    governed = [str(run.values["tests_dir"])]
    baseline = story_coordinator.capture_stage_baseline(
        run.run_dir, run.target, "xyzzy-stage-baseline", "xyzzy-stage",
        governed, accounted_for=set())
    story_coordinator.suite_census_check(
        run.run_dir, run.target, run.config, artifact, governed, baseline,
        stage_name=definition["stages"][-1]["name"])
    return json.loads((run.run_dir / artifact).read_text(encoding="utf-8"))


def test_census_command_is_the_command_the_suite_census_runs(tmp_path):
    run = complete_run(tmp_path)
    record = census_record(run)
    assert record["command"] == "xyzzy-census --count"
    assert record["ran"] is False
    assert "xyzzy-census" in record["reason"]


class PausingRunner(RecordingRunner):
    """A `RecordingRunner` whose first invocation stops for capacity.

    The reset time is handed in as an offset from `PAUSE_PROOF_NOW`, the
    moment the run's clock reads, so the two halves of the proof differ in
    one number and in nothing else — not in how long the run took to reach
    the invocation, which no longer moves the reset.
    """

    def __init__(self, run_dir: Path, harness: Path, offset: int):
        super().__init__(run_dir, harness)
        self.offset = offset

    def __call__(self, prompt, **keywords):
        if len(self.calls) == 0:
            self.calls.append({
                "stage": keywords["stage"], "prompt": prompt,
                "cwd": Path(keywords["cwd"]),
                "log_path": Path(keywords["log_path"]),
                "permission_mode": keywords["permission_mode"],
                "model": keywords["model"],
                "allowed_tools": keywords.get("allowed_tools"),
            })
            return AgentResult(
                ok=False,
                result_text="a usage limit was reached",
                capacity=CapacityStop(
                    signal="a capacity stop",
                    reset_at=PAUSE_PROOF_NOW + self.offset,
                ),
            )
        return super().__call__(prompt, **keywords)


def paused_run(tmp_path: Path, offset: int) -> tuple[Run, list[float]]:
    """One run whose first invocation stops for capacity, and what it slept.

    The sleep is injected rather than taken, so nothing here waits: what the
    proof observes is the duration the harness decided on, which is the whole
    of what the configured bound governs. The clock is injected beside it and
    reads `PAUSE_PROOF_NOW` however long the run has taken, so the reset is
    exactly `offset` seconds from the moment the decision reads.
    """
    values = fixture_config()
    harness = build_harness(tmp_path)
    target = build_target(tmp_path, values)
    config = harness_config.load_config(target)
    # The run works in the tree the coordinator resolves as its run root,
    # so the fake runner writes into that run's directory rather than into
    # one under the invoked tree.
    run_root = run_root_of(target)
    run_dir = run_root / str(values["runs_dir"]) / STORY_ID
    runner = PausingRunner(run_dir, harness, offset)
    slept: list[float] = []
    code = story_coordinator.run_story(
        STORY_ID, harness, target, runner, sleep=slept.append,
        clock=lambda: PAUSE_PROOF_NOW)
    return (
        Run(target=target, harness=harness, config=config, run_dir=run_dir,
            runner=runner, code=code, values=values),
        slept,
    )


def test_max_pause_wait_seconds_is_the_only_bound_on_an_in_place_wait(tmp_path):
    """The configured bound decides both halves, observed rather than read.

    A capacity signal whose reset time falls inside the configured bound is
    waited for and the stage re-entered; one whose reset time falls outside it
    is not waited for at all and the process exits paused. The two runs differ
    only in that reset time, so what separates them can only be the number the
    configuration carries — and a harness that had stopped reading the key
    would fall back to never waiting and fail the first half.

    Both resets are set against the clock the runs are handed, so the whole
    wait is the offset and the restart margin exactly, and neither half's
    verdict depends on how long the machine took to reach the decision.
    """
    inside, slept = paused_run(tmp_path / "inside", WITHIN_THE_BOUND)
    # The whole wait, taken in pieces: the offset to the reset and the margin
    # the coordinator restarts after it.
    assert sum(slept) == float(
        WITHIN_THE_BOUND + story_coordinator.RESTART_MARGIN_SECONDS)
    assert inside.code == 0
    assert inside.state["status"] == "completed"
    # Re-entered at the same stage — the first the definition declares, which
    # is the one the pausing runner stops on — and the run went on from there.
    assert inside.stages[0] == inside.stages[1] == inside.first_stage

    outside, not_slept = paused_run(tmp_path / "outside", BEYOND_THE_BOUND)
    assert not_slept == []
    assert outside.code == story_coordinator.PAUSE_EXIT_CODE
    assert outside.state["status"] == "paused"

    assert story_coordinator.pause_wait_bound(inside.config) == float(PAUSE_WAIT)


def test_verification_runner_is_the_executable_the_check_resolves(tmp_path):
    run = complete_run(tmp_path)
    record = clean_clone_record(run)
    assert record["runner"] == "/xyzzy/bin/interpreter"
    assert record["ran"] is False
    assert "/xyzzy/bin/interpreter" in record["reason"]


# --------------------------------------------------------------------------
# The argument-list proofs
# --------------------------------------------------------------------------


def test_model_is_the_model_every_stage_invocation_carries(tmp_path):
    run = complete_run(tmp_path)
    assert run.argument("model") == ["xyzzy-model"] * len(run.stages)


def test_permission_mode_is_the_mode_every_stage_invocation_carries(tmp_path):
    """Every fixture varies `interactive_permission_mode` too, to a value of
    its own, so this equality also holds that the terminal sessions' key
    reaches no stage invocation: a stage handed that key's value would carry
    something other than this one."""
    run = complete_run(tmp_path)
    assert run.argument("permission_mode") == ["xyzzyPrompt"] * len(run.stages)


def test_allowed_tools_reaches_both_the_runner_and_the_rendered_prompt(tmp_path):
    """Both sites that pass the configured grants, in one proof.

    The coordinator reads `allowed_tools` twice: once into the invocation it
    builds for the runner, and once into the context the stage's prompt is
    rendered from. A site left reading a hardcoded list would fail exactly one
    of these two assertions, so both are here.
    """
    run = complete_run(tmp_path)
    # The configured grants arrive whole, with the grant for the output check
    # every stage is invited to run appended: the coordinator adds one rather
    # than substituting for what the target configured, so a site that stopped
    # reading the key still fails this equality.
    granted = ["Bash(xyzzy:*)", output_check.grant(run.harness)]
    assert run.argument("allowed_tools") == [granted] * len(run.stages)
    assert "- Bash(xyzzy:*)" in run.prompt_for(run.first_stage)


#: What the terminal-session proof asks `l5-plan` to plan. Any request would
#: do; it carries the token so nothing the harness would write by itself can
#: be mistaken for it.
TERMINAL_SESSION_REQUEST = "xyzzy: a story request"

#: The flag a `claude` command line names its permission mode with. It is
#: Claude Code's flag rather than a harness value, and it is the flag the stub's
#: log is read for.
PERMISSION_MODE_FLAG = "--permission-mode"


def plan_at_a_terminal(target, harness: Path, *args: str,
                       reply: bytes) -> tuple[int, str]:
    """The real `l5-plan` with a terminal, and its status and output.

    On macOS and Linux this is `plan_on_a_terminal`'s pseudo-terminal for its
    three streams, exactly as this proof always ran. Windows has no
    pseudo-terminal a test can hand a child, so there the script is given
    `conftest.run_at_a_terminal`'s stand-in on its standard input, with the
    same reply, and its output is read from pipes.
    """
    if not conftest.ON_WINDOWS:
        return plan_on_a_terminal(target, harness, *args, reply=reply)
    completed = conftest.run_at_a_terminal(
        [sys.executable, str(harness / "scripts" / "l5-plan"), *args],
        reply=reply.decode("utf-8"), cwd=target.root, env=target.env(),
        capture_output=True, text=True, encoding="utf-8")
    return completed.returncode, completed.stdout + completed.stderr


def mode_carried_by(argv: list[str]) -> str | None:
    """The permission mode a command line carries, or None where it names
    none."""
    if PERMISSION_MODE_FLAG not in argv:
        return None
    following = argv[argv.index(PERMISSION_MODE_FLAG) + 1:]
    return following[0] if following else None


def test_interactive_permission_mode_is_the_mode_both_terminal_sessions_start_in(
        tmp_path, planning_harness):
    """Both sessions the harness opens at the developer's terminal, each
    started by its real script in one target that names the mode.

    The key reaches nothing a run leaves behind: it is read in
    `orchestration/harness_config.py` and handed to Claude Code on a command
    line. So the command lines are what is observed, through the stub `claude`
    the planning tests share, which logs every argument list it is started
    with. `l5-plan` runs on a terminal and names its workflow, so the interview
    is the only invocation it makes. `l5-assist` runs as a child and replaces
    itself with the same stub. Neither script reads the key itself, which is
    why the mutation lands in the module both of them ask.

    Both scripts are run out of this harness root: `l5-plan` through the
    planning harness, which copies it with `orchestration/` from here, and
    `l5-assist` directly. In the throwaway copy the mutation control builds,
    each therefore imports that copy's `harness_config`, where the read has
    been replaced.
    """
    key = harness_config.INTERACTIVE_PERMISSION_MODE_KEY
    target = build_planning(tmp_path, name="xyzzy-sessions",
                            declares=f"{key}: {VARYING[key]}\n")

    _, output = plan_at_a_terminal(
        target, planning_harness, "--workflow", ADDING["name"],
        TERMINAL_SESSION_REQUEST, reply=b"")
    assert len(invocations(target)) == 1, output

    assisted = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "l5-assist")],
        cwd=target.root, env=target.env(), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=120)
    started = invocations(target)
    assert len(started) == 2, assisted.stdout + assisted.stderr

    assert [mode_carried_by(one["argv"]) for one in started] == \
        [VARYING[key]] * len(started)


# --------------------------------------------------------------------------
# The mutation control: every proof is run against a harness that stopped
# reading its key, and required to go red
# --------------------------------------------------------------------------

#: What the throwaway root needs to run one proof node: the code under
#: mutation, the schema the module reads its key set from, the workflow,
#: prompt and rule files a run loads, this repository's config file (the
#: module reads it to check no proof value coincides with it), and the test
#: files below. Copying only this keeps collection there to one module.
#:
#: `scripts` is among them because some proofs drive an entry point rather
#: than a run, although no key is read in a script any longer and every
#: mutation lands under `orchestration/`. The sweep proofs load `l5-sync`, and
#: the terminal-session proof runs `l5-plan` and `l5-assist`. Each of those
#: imports the `orchestration/` beside it, so the copy's own scripts are what
#: carry a mutation in the copy's modules to the proof.
COPIED_TREES = ("orchestration", "schemas", "workflows", "prompts", "rules",
                "scripts")
#: `machine_load.py` among them because `conftest.py` installs the ceiling's
#: hooks from it and this module reports through it, so a copy without it
#: cannot import either file. `whole_module_split.py` among them because
#: `conftest.py` registers it as a plugin, so a copy without it cannot load
#: `conftest.py`. `test_workflow_proposal.py` and
#: `test_plan_commit.py` among them because the terminal-session proof imports
#: the stub `claude`, the throwaway planning target and the planning harness
#: from the first, which imports the target's shape from the second, so a copy
#: without them cannot import this module at all.
COPIED_TESTS = ("conftest.py", "machine_load.py", "whole_module_split.py",
                "test_workflow_proposal.py", "test_plan_commit.py",
                MODULE_NAME)


def build_harness_copy(root: Path) -> Path:
    """A real, runnable copy of the parts of this harness a proof needs.

    Copied rather than symlinked: every module here resolves its own root as
    `Path(__file__).resolve().parents[1]`, and `resolve()` follows a symlink
    straight back to this repository, which would make every mutation below
    invisible.
    """
    ignore = shutil.ignore_patterns("__pycache__")
    copy = story_coordinator.copy_with_current_access_time
    for directory in COPIED_TREES:
        shutil.copytree(REPO_ROOT / directory, root / directory, ignore=ignore,
                        copy_function=copy)
    (root / ".harness").mkdir()
    copy(REPO_ROOT / ".harness" / "config.yaml", root / ".harness" / "config.yaml")
    (root / "tests").mkdir()
    for name in COPIED_TESTS:
        copy(TESTS_DIR / name, root / "tests" / name)
    return root


@pytest.fixture(scope="session")
def harness_copy_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The tree above, built once per session and only ever copied from.

    Every mutation case below needs a copy of its own, because each edits the
    coordinator source in it, and the copy each one built for itself was the
    same copy every time until it was edited. So the tree is built once —
    under `-n auto`, once per worker — and `harness_copy` copies it per test.
    That is the one saving this module's shape admits: its proofs each build
    a different configuration and so cannot share a run, the way the contract
    module's readers can.

    Nothing runs pytest in the template and nothing edits it: `apply_mutation`
    is handed the copy. Before the template is handed out, every proof node is
    run in an unmutated copy of it and must pass. Each mutation case asserts a
    red, and that red means nothing unless the same proof is green with
    nothing changed, so a copy that could not run a proof at all fails here
    rather than lending every case a red that is not the mutation's.
    """
    root = tmp_path_factory.mktemp("throwaway-harness-template") / "throwaway-harness"
    build_harness_copy(root)
    pristine = tmp_path_factory.mktemp("throwaway-harness-pristine") / "throwaway-harness"
    shutil.copytree(root, pristine, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    result = run_nodes(pristine, *sorted(
        proof.node_id for proof in KEY_PROOFS.values()))
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"{len(KEY_PROOFS)} passed" in result.stdout, \
        result.stdout + result.stderr
    return root


@pytest.fixture
def harness_copy(tmp_path: Path, harness_copy_template: Path) -> Path:
    """A copy of the template at the path the per-test build always used."""
    root = tmp_path / "throwaway-harness"
    shutil.copytree(harness_copy_template, root, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    return root


def apply_mutation(root: Path, key: str) -> None:
    """Replace `key`'s read with the literal the harness falls back to.

    Every anchor must occur, so a mutation whose target has moved fails as
    itself rather than as a mutant that silently changed nothing and then
    reported the proof green — which would be a control asserting the
    opposite of what it means to.
    """
    for relative, old, new in MUTATIONS[key]:
        path = root / relative
        source = path.read_text(encoding="utf-8")
        assert old in source, (key, relative, old)
        path.write_text(source.replace(old, new), encoding="utf-8")


def run_nodes(root: Path, *nodes: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *nodes],
        cwd=root, capture_output=True, text=True)


@pytest.mark.parametrize("key", sorted(DECLARED))
def test_the_proof_for_each_key_goes_red_when_that_key_stops_being_read(
        key, harness_copy):
    """For every declared key, not for a sample of them.

    This is the assertion that makes the proofs above mean something. A proof
    that configured its key and then asserted nothing about its effect would
    satisfy the scan's equality, pass in an unmutated copy, and pass in a copy
    where a literal stands in place of the read it goes through — and only
    this reports it. The cases are the keys the schema declares rather than
    the keys `KEY_PROOFS` names, so a declared key with no proof or no
    mutation fails here instead of dropping out.
    """
    assert key in KEY_PROOFS and key in MUTATIONS, (
        f"{key} is declared in the schema and has no proof or no mutation "
        f"here, so nothing shows it is obeyed")
    root = harness_copy
    apply_mutation(root, key)
    node = KEY_PROOFS[key].node_id
    result = run_nodes(root, node)
    assert result.returncode != 0, (
        f"{node} still passed with {key}'s read replaced by the literal the "
        f"harness falls back to, so it does not prove {key} is obeyed:\n"
        f"{result.stdout}")
    # Non-zero is also what pytest returns when it collected nothing, so the
    # red is required to be one test that ran and failed rather than a node
    # that was never found.
    assert "1 failed" in result.stdout, result.stdout + result.stderr


# --------------------------------------------------------------------------
# The inventory holds the new schema, and would not hold it silently
# --------------------------------------------------------------------------

INVENTORY_NODES = (
    "tests/test_schema_validator.py::test_shipped_schemas_are_exactly_the_named_ones",
    "tests/test_artifact_schemas.py::test_schemas_directory_holds_exactly_the_named_schemas",
)

INVENTORY_TESTS = ("conftest.py", "machine_load.py", "whole_module_split.py",
                   "test_schema_validator.py", "test_artifact_schemas.py")


def inventory_copy(tmp_path: Path) -> Path:
    root = tmp_path / "inventory-harness"
    ignore = shutil.ignore_patterns("__pycache__")
    copy = story_coordinator.copy_with_current_access_time
    for directory in ("orchestration", "schemas"):
        shutil.copytree(REPO_ROOT / directory, root / directory, ignore=ignore,
                        copy_function=copy)
    (root / "tests").mkdir()
    for name in INVENTORY_TESTS:
        copy(TESTS_DIR / name, root / "tests" / name)
    return root


def test_removing_the_new_schemas_manifest_line_turns_the_inventory_red(tmp_path):
    """The control: the inventory accepts the file because it is *named*.

    Without this, "the manifest names it" and "the inventory happens not to
    look" are the same green.
    """
    root = inventory_copy(tmp_path)
    # The premise the red below rests on: with the manifest line still in
    # place the same nodes pass in this copy, so their failure once it is
    # removed is the removal's and not a copy that cannot run them.
    agreeing = run_nodes(root, *INVENTORY_NODES)
    assert agreeing.returncode == 0, agreeing.stdout + agreeing.stderr
    manifest = root / "schemas" / "manifest.json"
    names = json.loads(manifest.read_text(encoding="utf-8"))["schemas"]
    assert "harness-config" in names
    manifest.write_text(
        json.dumps({"schemas": [n for n in names if n != "harness-config"]},
                   indent=2) + "\n", encoding="utf-8")
    result = run_nodes(root, *INVENTORY_NODES)
    assert result.returncode != 0, result.stdout + result.stderr


# --------------------------------------------------------------------------
# A key the schema does not declare is refused
# --------------------------------------------------------------------------

def test_a_key_the_schema_does_not_declare_refuses_the_run(tmp_path):
    """The declaration is also the run-time check, since story-043.

    Constructed rather than argued: the same fixture target that completes
    without it is given a key the schema does not declare, and the run is
    refused instead. The control is `complete_run` everywhere else in this
    module — the fixture is otherwise identical.
    """
    run = start_run(tmp_path, xyzzy_undeclared_key="something-nobody-reads")
    assert "xyzzy_undeclared_key" not in DECLARED
    assert run.code == 1
    assert run.stages == []
    assert not run.run_dir.exists()


# --------------------------------------------------------------------------
# A target configuring no test command is stopped at whichever check it meets
#
# story-286: both checks that run the whole suite read the command through
# one reading, which answers why there is none rather than raising. A run
# reaching either check on such a target stops as a check that could not run,
# naming the missing setting and leaving the record a resume re-runs from.
# --------------------------------------------------------------------------


def the_test_command_key() -> str:
    """The configured key the shared reading reads, found by asking that
    reading which declared key it answers to rather than typed here."""
    found = [key for key in sorted(DECLARED)
             if not story_coordinator.configured_test_command(
                 {key: "a-command"})[1]]
    assert len(found) == 1, found
    return found[0]


def the_suite_runs():
    """The shared whole-run fixtures, imported where they are used: the
    throwaway harness the mutation cases above run in carries only
    `COPIED_TESTS`, so a module-level import would stop this module importing
    there."""
    import test_coordinator_runs_the_suite as suite
    return suite


#: Which check a run of each workflow reaches first: the revert check, on the
#: authoring stage's governed edit, ahead of the fresh-clone run before the
#: verifier; or the fresh-clone run, under a workflow declaring no revert check.
FIRST_CHECK = {
    "the-revert-check": ("ALL_RUNS", story_coordinator.UNRUN_REVERT_CHECK),
    "the-fresh-clone-check": ("WORKFLOW", story_coordinator.UNRUN_CLEAN_CLONE),
}


def a_run_reaching(tmp_path: Path, first: str, *, configured: bool):
    """One run of the shared fixture target under the workflow whose first
    check is `first`, its test command configured or removed from its
    configuration."""
    suite = the_suite_runs()
    workflow = getattr(suite, FIRST_CHECK[first][0])
    target = suite.build_suite_target(tmp_path / f"{first}-target",
                                      workflow=workflow["name"])
    if not configured:
        key = the_test_command_key()
        path = target / ".harness" / "config.yaml"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [line for line in lines if not line.startswith(f"{key}:")]
        assert len(kept) == len(lines) - 1, f"the target configured no {key}"
        path.write_text("".join(kept), encoding="utf-8")
        conftest.commit_setup(target, "a target configuring no test command")
        assert key not in harness_config.load_config(target)
    harness = suite.materialize(workflow, tmp_path / f"{first}-harness")
    code, runner, run_dir = suite.drive(target, harness, workflow=workflow)
    return suite, workflow, code, runner, run_dir


def record_of_check(workflow: dict, check: str, run_dir: Path) -> Path:
    """Where the check the stop names writes its record, off the declaration."""
    if check == story_coordinator.UNRUN_REVERT_CHECK:
        return run_dir / next(stage["revert_check"]["result"]
                              for stage in workflow["stages"]
                              if "revert_check" in stage)
    return run_dir / story_coordinator.clean_clone_artifact(workflow["stages"])


@pytest.mark.parametrize("first", sorted(FIRST_CHECK))
def test_a_target_configuring_no_test_command_stops_at_the_first_check(
        tmp_path, first):
    """The run returns rather than raising, escalated at the check it reached
    first, naming the missing setting in the reason the shared reading
    composes; the check's record says it could not run and why; the state
    carries the record of the unrun check a resume re-runs from; and the
    verifier is never invoked. The control is the same run with the command
    configured, below."""
    suite, workflow, code, runner, run_dir = a_run_reaching(
        tmp_path, first, configured=False)
    check = FIRST_CHECK[first][1]
    missing = story_coordinator.configured_test_command({})[1]
    state = suite.state_of(run_dir)
    record = suite.read_json(record_of_check(workflow, check, run_dir))

    assert code != 0
    assert state["status"] == "escalated"
    assert the_test_command_key() in missing
    assert missing in story_coordinator.escalation_reason(run_dir)
    assert state["unrun_check"][story_coordinator.UNRUN_CHECK] == check
    assert record["ran"] is False
    assert record["reason"] == missing
    assert runner.calls == [suite.AUTHORING]
    assert "clean-clone-passed" not in suite.events_of(run_dir)


@pytest.mark.parametrize("first", sorted(FIRST_CHECK))
def test_the_same_run_with_a_test_command_configured_passes_that_check(
        tmp_path, first):
    """The control: the two runs differ in the one configured key, and with
    it present the check the other stopped at runs, the verifier is invoked
    and the run completes with no unrun check recorded."""
    suite, workflow, code, runner, run_dir = a_run_reaching(
        tmp_path, first, configured=True)
    check = FIRST_CHECK[first][1]
    state = suite.state_of(run_dir)

    assert code == 0
    assert state["status"] == "completed"
    assert not state["unrun_check"]
    assert suite.read_json(record_of_check(workflow, check, run_dir))["ran"] is True
    assert runner.calls == suite.STAGE_NAMES
    assert "clean-clone-passed" in suite.events_of(run_dir)
