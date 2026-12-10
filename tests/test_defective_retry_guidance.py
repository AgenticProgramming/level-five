"""Independent validation for story-050 and story-263: retry guidance may not
sanction the failure it corrects, and only a failure the guidance covered says
that it did.

The subject is a *decision a run makes at runtime*, so every routing assertion
below is made against what a real run wrote — `state.json`, the execution
history, the run directory listing, the self-route evidence, the rendered
prompts — rather than by calling the branch that made it.

**Which workflow the runs are driven against.** An assertion about how the
coordinator routes needs *a* workflow, not the one this repository ships, so
the routing half of this module runs against a mirrored harness root carrying
a probe workflow derived from the shipped definition under a name this
repository does not ship. Every stage name, retry category, destination,
budget and artifact name used below is read off *that* definition — including
the guidance artifact, which is derived as the verifier's one conditional
output rather than spelled — so a workflow that grows a stage, gains a
category, renames an artifact or moves a budget changes what these tests
derive rather than reddening them.

The artifacts these stories change — the schemas and the two verifier
prompts — are the **subject** of the last two sections, not an input to them,
so those are reached through the shipped readers (`schema_validator.
load_schema`, `context_assembler.schema_context`,
`harness_config.workflow_names`) and the suite's one reader of a prompt as its
stage is given it (`conftest.prompt_as_given`), and the rendered prompt is
read back out of a real run's directory. Reading a shipped artifact is right
exactly there and nowhere else here, and it is reached through the helpers
that resolve it rather than through a path this module joins. The
live-artifact scan in `tests/test_baseline_honesty.py` reports a prompt read
through such a helper, so this module is on the scan's declared list, with its
reason.

The distinctions these stories live on are between failed verdicts that
differ in one field. One reports an entry of its guidance unmet: ordinary
under-delivery, which routes exactly as a failed verdict always has. One
reports every entry met and places at least one blocking issue under an entry
of that guidance: the contradiction, which runs the verifier again in place.
And since story-263 one reports every entry met and places no blocking issue
under any entry, which is the shape story-261's final verdict had: its
problems are new rather than the guidance's, and it routes as the first does,
spending a retry. Each is driven here beside the verdict that differs from it
in one field, and the last two beside each other in one blocking issue's name.

Every absence these stories assert carries a demonstration that the same
assertion fails when the behaviour is violated:

  * "no retry was consumed" and "no attempts/attempt-N/ was written for it"
    sit beside the identical verdict under a coordinator with the
    defective-guidance branch disabled, which falls through to the routing
    path, archives the attempt and increments the count — so both assertions
    report;
  * "the budget was genuinely available" is stated as the recorded count
    against the ceiling the run's own rules declare, and sits beside a run
    that does spend it;
  * "the check is not applied where no guidance was in force" sits beside the
    same verdict shape on an attempt that *was* routed with guidance, where
    the same run escalates on the mismatch — so the untouched routing is a
    statement about the guidance in force rather than about a check that
    stopped looking;
  * "a red fresh-clone run writes no retry entry of its own" sits beside the
    verdict-routed retries of the same run, which do write one each, and the
    guidance a verdict wrote is read off `state.json` still in force at every
    verification a red run was handed to, beside the first verification's
    entry, where none was;
  * "no unmet entry, so nothing under-delivered" sits beside the same run with
    one entry marked unmet, which routes as an ordinary retry;
  * "the rendered prompt leaves no placeholder unresolved" sits beside the
    template it was rendered from, which does carry them, checked by the same
    regex;
  * "a verdict meeting every entry and naming none runs no re-run and writes
    no self-route record" sits beside the same verdict with one blocking issue
    naming an entry in force, which does both;
  * "a name equal to no entry counts as none" sits beside the exact entry,
    which runs the verifier again in place;
  * "the run's events say so only where nothing falls under an entry" sits
    beside the runs whose verdict names an entry or reports one unmet, whose
    events carry no such note;
  * "the reason names no entry the blocking issues do not fall under" sits
    beside the same run with the placement swapped, whose reason names it;
  * "neither verifier prompt states the field's shape" sits beside the same
    check over the passage with a shape planted in it.

Nothing here invokes a model: every run goes through the fake agent runner,
under the guard `test_retry_routing` installs over the one call that would
reach one.
"""
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

import context_assembler
import conftest
import harness_config
import schema_validator
import story_coordinator
from agent_runner import AgentResult
from conftest import load_mutant
from test_retry_routing import (COORDINATOR_PATH, OMITTED, PASS, PLACEHOLDER,
                                STORY_ID, attempt_dirs, build_target,
                                escalation_of, events, failing, git,
                                history_of,
                                no_model,  # noqa: F401 - autouse guard
                                probe_harness, retry_records_of,
                                routed_retries, run_dir_of, state_of,
                                summary_of, verifier_stage_of, write_json)
from test_a_check_that_could_not_run_is_run_again_on_resume import kind
from test_self_routing_retry import FAILURE_IDS as MECHANICAL_FAILURES
from test_unfinishable_retry_verdict import SHAPE_STATEMENTS

#: The name the probe workflow is built under. This repository ships no
#: workflow by this name, so a run driven against it is a run against a
#: definition this module owns.
PROBE_WORKFLOW = "defective-retry-guidance"

#: The self-route failure this module is about, read off the coordinator's
#: declaration rather than typed here. The schema section below asserts that
#: the schema's enum carries it and that the three it joined are still there.
DEFECTIVE = story_coordinator.DEFECTIVE_RETRY_GUIDANCE

#: The field of a blocking issue naming the guidance entry it falls under,
#: read off the coordinator's declaration for the same reason.
FIELD = story_coordinator.GUIDANCE_ENTRY_FIELD

#: The kinds of history entry story-263's assertions read the events by,
#: each held by the shared helper to being one the execution history
#: declares, so an absence read by kind is never the absence of a renamed one.
NOTE = kind("note")
STAGE_STARTED = kind("stage-started")
RESUMED = kind("resumed")
SELF_ROUTED = kind("self-routed")

#: The mark planted in the guidance entries. Nothing else in a run directory
#: could produce it, which is what makes "this text reached the re-running
#: verifier" a statement about *these* entries rather than about any text at
#: all.
MARK = "mark-7be2-defective-guidance"

#: The reason an entry is reported unmet. Its wording is varied deliberately in
#: one test below, to show no branch reads it.
UNMET = f"the retry converted two of the seventeen modules [{MARK}]"

#: What the coordinator's mismatch reason says it is about. A phrase rather
#: than the whole sentence, so rewording the reason around it costs nothing
#: and dropping the mismatch escalation reddens.
MISMATCH_PHRASE = "does not match the retry guidance in force"


@dataclass(frozen=True)
class Guidance:
    """One retry guidance, and the entries a verdict must account for.

    The entries are written here rather than derived through the coordinator's
    own reader of them: what is in force is exactly one focus and one
    preserved behaviour, and asserting that against the coordinator's own
    extraction would be asserting the implementation against itself.
    """

    focus: str
    satisfied_when: str
    preserved: str

    @property
    def document(self) -> dict:
        return {
            "current_focus": [{"focus": self.focus,
                               "satisfied_when": self.satisfied_when}],
            "preserve_behavior": [self.preserved],
            "retry_scope": ["src/"],
        }

    @property
    def entries(self) -> list[str]:
        return [self.focus, self.preserved]


#: The guidance every run below writes unless it says otherwise. Its focus
#: asks for the whole job and its satisfied_when says so, which is the shape
#: the story asks a verifier to write; whether it is honest is not this
#: harness's business, and no branch reads either string as language.
GUIDANCE = Guidance(
    focus=f"empty the list of modules awaiting conversion [{MARK}]",
    satisfied_when=f"the list names no module [{MARK}]",
    preserved=f"the conversions already made keep passing [{MARK}]",
)

#: The same guidance said differently, entry for entry. Used to show the
#: comparison is set equality over strings: the sets differ between the two
#: runs, each run's own two sets are equal, and the routing is identical.
REWORDED = Guidance(
    focus="finish the conversion of every module the inventory names",
    satisfied_when="the inventory is exhausted",
    preserved="nothing already converted regresses",
)


# --------------------------------------------------------------------------
# The fixture workflow the routing runs are driven against
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Fixture:
    """A mirrored harness root, and every name read off its own workflow."""

    harness: Path
    workflow: dict
    ceiling: int
    build: object

    @property
    def stage_names(self) -> list[str]:
        return [stage["name"] for stage in self.workflow["stages"]]

    @property
    def verifier(self) -> dict:
        """The stage that declares the routing table, found by the declaration
        rather than by name."""
        return next(s for s in self.workflow["stages"] if "on_failure" in s)

    @property
    def verifier_name(self) -> str:
        return self.verifier["name"]

    @property
    def routes(self) -> dict:
        return self.verifier["on_failure"]["retry_routing"]

    @property
    def categories(self) -> list[str]:
        return sorted(self.routes)

    @property
    def category(self) -> str:
        """The category the runs below recommend when they recommend one."""
        return self.categories[0]

    @property
    def destination(self) -> str:
        return self.routes[self.category]["stage"]

    @property
    def self_route_budget(self) -> int:
        """The budget the verifier's own stage declares. No number is written
        here: the self-route this story raises spends this and nothing else."""
        return self.verifier.get("max_self_routes", 0)

    @property
    def guidance_artifact(self) -> str:
        """The verifier's one conditional output: the retry guidance.

        Derived through the same reader the coordinator uses, so this module
        writes the artifact's name nowhere.
        """
        conditional = story_coordinator.conditional_artifacts(self.verifier)
        assert len(conditional) == 1, conditional
        return conditional[0]

    @property
    def verdict_artifact(self) -> str:
        required = story_coordinator.required_artifacts(self.verifier)
        assert len(required) == 1, required
        return required[0]

    @property
    def clean_clone_result(self) -> str:
        return self.verifier["clean_clone"]["result"]

    def unknown_category(self) -> str:
        return "not-a-" + "-or-".join(self.categories)


#: The retry ceiling the probe harness runs under: the module's own, written
#: into the harness in place of the shipped rules. The runs below spend a
#: second retry and hold a single one below the ceiling, which needs a ceiling
#: of at least two; stating it here keeps those runs off whatever ceiling this
#: repository happens to ship.
MAX_RETRIES = 2
RULES = {**harness_config.load_rules(conftest.HARNESS_ROOT),
         "max_retries": MAX_RETRIES}


def with_rules_of_its_own(harness: Path, rules: dict) -> None:
    """Replace the link to the shipped rules a probe harness carries.

    `probe_harness` links `rules/` at this repository's own directory, so the
    link is removed before anything is written: writing through it would
    rewrite the shipped file.
    """
    linked = harness / "rules"
    assert linked.is_symlink(), (
        f"{linked} is not the link to the shipped rules a probe harness carries")
    linked.unlink()
    linked.mkdir()
    (linked / "execution-rules.json").write_text(
        json.dumps(rules, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def fixture(tmp_path: Path) -> Fixture:
    """A harness root carrying a workflow this repository does not ship, and a
    factory for target repositories pointed at it.

    Derived from the definition tests/test_retry_routing.py builds, with the one
    declaration this module's subject requires added to it: a self-route budget
    on the verifying stage, which is what a defective-guidance finding spends.
    Stated here rather than inherited, because a module whose subject is "a
    self-route the verifier takes on its own declared budget" must not depend on
    some other definition happening to grant one. The retry ceiling is the
    module's own for the same reason.
    """
    def grant_the_verifying_stage_a_budget(workflow: dict) -> None:
        verifier_stage_of(workflow)["max_self_routes"] = 1

    harness = probe_harness(tmp_path, PROBE_WORKFLOW,
                            grant_the_verifying_stage_a_budget)
    with_rules_of_its_own(harness, RULES)

    def build(label: str, **kwargs) -> Path:
        return build_target(tmp_path / f"target-{label}",
                            workflow=PROBE_WORKFLOW, **kwargs)

    return Fixture(
        harness=harness,
        workflow=conftest.shipped_workflow(harness, PROBE_WORKFLOW),
        ceiling=harness_config.load_rules(harness)["max_retries"],
        build=build,
    )


# --------------------------------------------------------------------------
# The fake runner
#
# Every stage writes the artifacts its own declaration in the loaded workflow
# requires, never a list written here. The verifier's verdicts are scripted as
# functions of the guidance in force at the moment the verdict is written,
# which is what a real verifier answers, and the guidance in force is read off
# state.json through the shared reader rather than re-derived.
# --------------------------------------------------------------------------


def guidance_in_force_now(run_dir: Path) -> list[str]:
    """The guidance in force at this instant, empty before a run has state.

    The shared reader, guarded for the one moment it cannot answer: the first
    stage of a run is entered before any state has been saved.
    """
    if not (run_dir / "state.json").is_file():
        return []
    return conftest.guidance_in_force(run_dir)


class Runner:
    """A fake agent runner whose verifier answers the guidance in force.

    It records, at the entry to every invocation, the guidance the run's own
    `state.json` carried — which is how "a reroute left no guidance in force"
    is checked as a fact observed during the run rather than inferred from
    what the following verification did.
    """

    def __init__(self, target_root: Path, fixture: Fixture, verdicts: list,
                 guidance: Guidance = GUIDANCE):
        self.target_root = target_root
        self.fixture = fixture
        self.run_dir = run_dir_of(target_root)
        self.verdicts = list(verdicts)
        self.guidance = guidance
        self.calls: list[str] = []
        self.prompts: list[tuple[str, str]] = []
        #: (stage, the guidance in force state.json held at this entry)
        self.in_force: list[tuple[str, list[str]]] = []

    def _declaration(self, stage: str) -> dict:
        return next(s for s in self.fixture.workflow["stages"]
                    if s["name"] == stage)

    def _write(self, artifact: str, stage: str, call: int, verdict) -> None:
        path = self.run_dir / artifact
        if verdict is not None and artifact == self.fixture.verdict_artifact:
            write_json(path, verdict)
        elif artifact == self._declaration(stage).get("changed_files"):
            write_json(path, {"modified": ["src/app.py"], "created": [],
                              "deleted": []})
        elif artifact.endswith(".json"):
            write_json(path, {"status": "passed", "tests_written": 1,
                              "tests_run": 1, "tests_passed": 1,
                              "tests_failed": 0, "failures": []})
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{artifact} written by {stage} call {call}.\n",
                            encoding="utf-8")

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None,
                 max_budget_usd=None, suite_command=None, run_dir=None,
                 effort=None):
        self.calls.append(stage)
        self.prompts.append((stage, prompt))
        entries = guidance_in_force_now(self.run_dir)
        self.in_force.append((stage, entries))
        call = self.calls.count(stage)

        verdict = None
        if stage == self.fixture.verifier_name:
            scripted = self.verdicts[min(call - 1, len(self.verdicts) - 1)]
            verdict = scripted(entries) if callable(scripted) else scripted

        # The target's working tree has to move, or the run has nothing to
        # commit and nothing for the clean-clone check to see.
        if stage == self.fixture.stage_names[0]:
            # The tree the stage was invoked in, which since story-117 is the
            # run's worktree rather than the tree the run was invoked from.
            tree = Path(cwd) if cwd else Path(self.target_root)
            source = tree / "src" / "app.py"
            source.write_text(f"print('attempt {call}')\n", encoding="utf-8")

        for artifact in story_coordinator.required_artifacts(
                self._declaration(stage)):
            self._write(artifact, stage, call, verdict)

        if verdict is not None and verdict.get("status") == "failed":
            write_json(self.run_dir / self.fixture.guidance_artifact,
                       self.guidance.document)
        return AgentResult(ok=True, result_text=f"{stage} done")


def run(fixture: Fixture, label: str, verdicts: list, *,
        guidance: Guidance = GUIDANCE, coordinator=story_coordinator,
        **target_kwargs) -> tuple[Path, Runner, int]:
    target = fixture.build(label, **target_kwargs)
    runner = Runner(target, fixture, verdicts, guidance)
    code = coordinator.run_story(STORY_ID, fixture.harness, target, runner)
    return target, runner, code


# --------------------------------------------------------------------------
# The verdicts, as functions of the guidance in force
# --------------------------------------------------------------------------


def verdict(fixture: Fixture, *, retry: bool = True, target=None, **extra) -> dict:
    """A failed verdict, built on the one the routing module already shares."""
    named = fixture.category if target is None else target
    return dict(failing(named, retry=retry), **extra)


def answering(base: dict, *, unmet: str | None):
    """`base`, echoing whatever guidance is in force when it is written.

    `unmet=None` reports every entry met, which is the contradiction; a string
    reports every entry unmet, which is ordinary under-delivery. With no
    guidance in force the verdict is returned untouched, carrying no
    `guidance_outcomes` key at all.
    """
    def build(entries: list[str]) -> dict:
        if not entries:
            return base
        return dict(base,
                    guidance_outcomes=conftest.echo_guidance(entries, unmet=unmet))
    return build


def echoing(base: dict, outcomes):
    """`base` echoing exactly what `outcomes` makes of the entries in force."""
    def build(entries: list[str]) -> dict:
        return dict(base, guidance_outcomes=outcomes(entries))
    return build


def under_delivery(fixture: Fixture, **kwargs):
    return answering(verdict(fixture, **kwargs), unmet=UNMET)


def fully_met(fixture: Fixture, **kwargs):
    """Every entry met, and the blocking issues placed under an entry in force.

    The verdict the defective-guidance re-run is for. Since story-263 meeting
    every entry is not enough on its own: a blocking issue has to fall under
    an entry the verdict reports met, which the shared helper composes.
    """
    met = answering(verdict(fixture, **kwargs), unmet=None)

    def build(entries: list[str]) -> dict:
        return conftest.placing_issues_under(met(entries), entries)
    return build


#: Two blocking issues, so "at least one falls under an entry" is told apart
#: from "every one does". Their words are varied deliberately in one test
#: below, to show no branch reads them.
ISSUES = (
    {"severity": "high",
     "issue": f"a module the retry converted lost its import [{MARK}]",
     "location": "src/app.py:3",
     "required_behavior": "every converted module imports what it calls"},
    {"severity": "medium",
     "issue": f"the inventory still lists a converted module [{MARK}]",
     "location": "src/inventory.py:9",
     "required_behavior": "the inventory names no converted module"},
)

#: The same two issues said differently in every field a verifier writes
#: about the problem itself, issue for issue.
REWORDED_ISSUES = (
    {"severity": "low",
     "issue": "an import went missing during the conversion",
     "location": "lib/converted.py:41",
     "required_behavior": "the converted code loads"},
    {"severity": "high",
     "issue": "a stale line remains in the list of pending work",
     "location": "lib/pending.txt:2",
     "required_behavior": "the list is current"},
)


def placed(fixture: Fixture, names, *, unmet: str | None = None,
           issues=ISSUES, **kwargs):
    """A failed verdict carrying `issues`, each placed by `names`.

    `names(entries)` is handed the guidance in force and answers one name per
    blocking issue, or None for an issue that falls under no entry; a name is
    written into the field the coordinator declares, and None leaves the field
    off. `unmet=None` reports every entry met and a string reports every entry
    unmet. With no guidance in force the verdict carries no guidance_outcomes,
    and its issues are still placed by what `names` answers for none.
    """
    base = verdict(fixture, blocking_issues=list(issues), **kwargs)

    def build(entries: list[str]) -> dict:
        answered = dict(base)
        if entries:
            answered["guidance_outcomes"] = conftest.echo_guidance(
                entries, unmet=unmet)
        answered["blocking_issues"] = [
            dict(issue) if name is None else dict(issue, **{FIELD: name})
            for issue, name in zip(issues, names(entries), strict=True)]
        return answered
    return build


def naming_none(entries: list[str]) -> list:
    """No blocking issue falls under an entry: story-261's final verdict."""
    return [None] * len(ISSUES)


def naming_one(entries: list[str]) -> list:
    """The last blocking issue falls under the first entry in force and the
    others under none."""
    return [None] * (len(ISSUES) - 1) + [entries[0]]


def naming_every(entries: list[str]) -> list:
    """Every blocking issue falls under an entry in force."""
    return [entries[position % len(entries)] for position in range(len(ISSUES))]


def met_naming_none(fixture: Fixture, **kwargs):
    """Every entry met and no blocking issue under one: the shape story-261's
    final verdict had, which since story-263 spends a retry."""
    return placed(fixture, naming_none, **kwargs)


def met_naming_one(fixture: Fixture, **kwargs):
    """The same verdict with one blocking issue naming an entry in force,
    which runs the verifier again in place."""
    return placed(fixture, naming_one, **kwargs)


def with_the_judgement(build):
    """`build`'s verdict carrying the judgement that retrying cannot finish."""
    return lambda entries: dict(build(entries),
                                **{UNFINISHABLE: UNFINISHABLE_JUDGEMENT})


def ran_again_in_place(runner: Runner, stage: str) -> bool:
    """Whether `stage` was ever invoked twice with nothing between."""
    positions = [i for i, name in enumerate(runner.calls) if name == stage]
    return any(later == earlier + 1
               for earlier, later in zip(positions, positions[1:]))


def notes_at_verification(target: Path, verifier: str, nth: int,
                          history: list[dict] | None = None) -> list[str]:
    """The notes the run's events carry at its nth (1-based) verification:
    after that verification's stage started and before the next stage did.
    Counted over `history` where one is given, a part of the run's events,
    and over all of them otherwise."""
    history = history_of(target) if history is None else history
    starts = [i for i, entry in enumerate(history)
              if entry["event"] == STAGE_STARTED]
    verifying = [i for i in starts if history[i].get("stage") == verifier]
    assert len(verifying) >= nth, (nth, verifying)
    begin = verifying[nth - 1]
    end = next((i for i in starts if i > begin), len(history))
    return [entry["message"] for entry in history[begin:end]
            if entry["event"] == NOTE]


def self_route_records(target: Path) -> list[dict]:
    """Every self-route evidence artifact the run left, by filename order."""
    return [json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(run_dir_of(target).glob("self-route-*.json"))]


def self_route_names(target: Path) -> list[str]:
    return sorted(p.name for p in run_dir_of(target).glob("self-route-*.json"))


def prompt_names(target: Path) -> list[str]:
    return sorted(p.name for p in run_dir_of(target).glob("prompt-*.md"))


def verification_iterations(target: Path) -> list[str]:
    archive = run_dir_of(target) / "verification"
    return sorted(p.name for p in archive.glob("*.json")) if archive.is_dir() else []


def in_force_at(runner: Runner, stage: str, nth: int) -> list[str]:
    """The guidance in force at the nth (1-based) entry to `stage`."""
    seen = [entries for name, entries in runner.in_force if name == stage]
    assert len(seen) >= nth, (stage, nth, runner.calls)
    return seen[nth - 1]


# --------------------------------------------------------------------------
# 1. The guidance in force is recorded on the state when a retry is routed
# --------------------------------------------------------------------------


def test_a_retry_routed_with_fresh_guidance_records_its_entries_on_the_state(
    fixture,
):
    """The routing input, read off `state.json` rather than out of history.

    Both what the state carries and what the stage that ran next saw, because
    the state is overwritten as the run goes on and the second verification is
    the moment the value is actually used.
    """
    target, runner, code = run(
        fixture, "in-force",
        [under_delivery(fixture), under_delivery(fixture), PASS])

    assert code == 0
    assert in_force_at(runner, fixture.verifier_name, 2) == GUIDANCE.entries
    assert in_force_at(runner, fixture.destination, 2) == GUIDANCE.entries
    # Nothing beyond the two entries, and nothing that only history knows.
    assert in_force_at(runner, fixture.verifier_name, 1) == []


def test_the_recorded_entries_are_reconstructable_from_the_state_file_alone(
    fixture,
):
    """No routing decision reads the retry history or the attempts archive.

    Stated as the state file answering on its own: the entries are there, and
    they are there while `retry-history.json` and `attempts/` also exist, so
    the assertion is about which of the three the value was taken from being
    irrecoverable — the state alone carries it in a form a resume can read.
    """
    target, _, code = run(
        fixture, "state-alone",
        [under_delivery(fixture), under_delivery(fixture), under_delivery(fixture)])

    assert code == 2
    assert (run_dir_of(target) / "retry-history.json").is_file()
    assert attempt_dirs(target) != []
    assert conftest.guidance_in_force(run_dir_of(target)) == GUIDANCE.entries


#: A configured suite that fails wherever it runs, so every verification of a
#: run under it is given a red fresh-clone run before its turn.
FAILING_SUITE = "sh -c 'exit 1'"


def red_runs(target: Path) -> list[dict]:
    """Every event recording a red fresh-clone run, read by its kind."""
    return [entry for entry in history_of(target)
            if entry["event"] == kind("clean-clone-failed")]


def test_a_red_run_handed_to_the_verifier_leaves_the_guidance_in_force(fixture):
    """Since story-286 a red fresh-clone run is not a reroute of its own: it is
    handed to the verifier, and the only retries are the ones a verdict
    routes. So the guidance a verdict wrote stays in force across the red run
    the next verification is given, read off `state.json` at the entry of each
    stage, and the retry history holds one entry per verdict-routed retry and
    none for any red run.

    Every verification is given a red run, so the red run stands between each
    verdict and the next verifier turn. The first verifier turn, before any
    verdict, is the reading where nothing is in force, so the readings after
    it are a statement about what the red run left rather than about a reader
    that reports the entries whatever happened.
    """
    target, runner, code = run(
        fixture, "red-run-keeps-guidance",
        [under_delivery(fixture)] * (fixture.ceiling + 1),
        test_command=FAILING_SUITE)
    verifications = runner.calls.count(fixture.verifier_name)

    assert code == 2
    # A red run really was made and handed on before every verification.
    assert verifications == fixture.ceiling + 1
    assert len(red_runs(target)) == verifications
    assert json.loads((run_dir_of(target) / fixture.clean_clone_result).read_text(
        encoding="utf-8"))["exit_code"] != 0

    assert in_force_at(runner, fixture.verifier_name, 1) == []
    for nth in range(2, verifications + 1):
        assert in_force_at(runner, fixture.verifier_name, nth) == \
            GUIDANCE.entries, nth
        assert in_force_at(runner, fixture.destination, nth) == \
            GUIDANCE.entries, nth
    assert conftest.guidance_in_force(run_dir_of(target)) == GUIDANCE.entries

    # One entry per retry a verdict routed, each to the verdict's destination;
    # none for a red run, which routes nothing of its own.
    assert state_of(target)["retry_count"] == fixture.ceiling
    assert [entry["retry_stage"] for entry in routed_retries(target)] == \
        [fixture.destination] * fixture.ceiling
    assert [record["retry_stage"] for record in retry_records_of(target)] == \
        [fixture.destination] * fixture.ceiling
    assert all("retry_decision" not in entry for entry in red_runs(target))


def test_the_verification_a_red_run_is_handed_to_is_held_to_the_guidance(
    fixture,
):
    """The check applies where guidance is in force, a red run
    notwithstanding, and not where none is.

    Both verdicts are the shape that escalates on mismatch — failed,
    recommending a routable retry, carrying no `guidance_outcomes` at all —
    and each verification is given a red run. The first has no guidance in
    force, so it is read as an ordinary failed verdict and spends a retry. The
    second judges the attempt that retry routed with guidance, so the red run
    handed to it does not exempt it: it escalates naming the mismatch, as
    `test_the_same_verdict_on_a_guided_attempt_does_escalate_on_the_mismatch`
    does over a suite that passes.
    """
    target, runner, code = run(fixture, "red-run-checked",
                               [verdict(fixture), verdict(fixture)],
                               test_command=FAILING_SUITE)

    assert code == 2
    assert runner.calls.count(fixture.verifier_name) == 2
    assert len(red_runs(target)) == 2
    assert [entry["retry_stage"] for entry in routed_retries(target)] == \
        [fixture.destination]
    assert state_of(target)["retry_count"] == 1
    assert MISMATCH_PHRASE in escalation_of(target)["retry_reason"]


def test_the_same_verdict_on_a_guided_attempt_does_escalate_on_the_mismatch(
    fixture,
):
    """The control for the assertion above.

    The identical verdict — failed, recommending a routable retry, carrying no
    `guidance_outcomes` — on an attempt that *was* routed with guidance. It
    escalates naming the mismatch, so the untouched routing above is a
    statement about the guidance in force rather than about a check that has
    stopped looking.
    """
    target, _, code = run(
        fixture, "guided-mismatch",
        [under_delivery(fixture), verdict(fixture)])

    assert code == 2
    assert MISMATCH_PHRASE in escalation_of(target)["retry_reason"]


# --------------------------------------------------------------------------
# 2. Under-delivery routes exactly as a failed verdict always has
#
# The distinction the story lives or dies on: this and the section below it
# differ in one field of one verdict.
# --------------------------------------------------------------------------


def test_a_verdict_reporting_an_entry_unmet_routes_as_a_failed_verdict_does(
    fixture,
):
    """Every entry accounted for, every one unmet: ordinary under-delivery.

    Two retries against a ceiling of two, then escalation at the ceiling —
    which is what a failed verdict recommending a routable retry has always
    done, and it is asserted against the same route and count as the runs in
    section 6 that carry no guidance at all.
    """
    target, runner, code = run(
        fixture, "under-delivery", [under_delivery(fixture)])

    assert code == 2
    assert state_of(target)["retry_count"] == fixture.ceiling
    assert attempt_dirs(target) == [f"attempt-{n}"
                                    for n in range(1, fixture.ceiling + 1)]
    assert [entry["retry_stage"] for entry in routed_retries(target)] == \
        [fixture.destination] * fixture.ceiling
    assert len(retry_records_of(target)) == fixture.ceiling
    assert self_route_names(target) == []
    assert str(fixture.ceiling) in escalation_of(target)["retry_reason"]


def test_one_entry_unmet_among_several_met_is_still_under_delivery(fixture):
    """Presence on one entry is the whole signal; the rest being met is not.

    The verdict reports the preserved behaviour met and the focus unmet, which
    is exactly the retry that did some of what it was asked. It reroutes.
    """
    def outcomes(entries: list[str]) -> list[dict]:
        return [{"guidance": entry} if entry != GUIDANCE.focus
                else {"guidance": entry, "unmet": UNMET}
                for entry in entries]

    target, _, code = run(
        fixture, "one-unmet",
        [echoing(verdict(fixture), outcomes), PASS])

    assert code == 0
    assert state_of(target)["retry_count"] == 1
    assert attempt_dirs(target) == ["attempt-1"]
    assert self_route_names(target) == []
    assert [entry["retry_stage"] for entry in routed_retries(target)] == \
        [fixture.destination]


def test_dropping_the_one_unmet_marker_turns_the_same_run_into_a_self_route(
    fixture,
):
    """The control for the two assertions above, and the story's own claim.

    The same fixture, the same guidance, the same verdict — with `unmet`
    removed from the single entry that carried it. It stops routing and
    self-routes instead, so "under-delivery routes as it always has" is a
    statement about the marker rather than about a branch that never fires.
    """
    target, _, code = run(
        fixture, "unmet-dropped",
        [under_delivery(fixture), fully_met(fixture), PASS])

    assert code == 0
    assert [record["failure"] for record in self_route_records(target)] == \
        [DEFECTIVE]
    assert state_of(target)["retry_count"] == 1


# --------------------------------------------------------------------------
# 3. A fully-met guidance on a failed verdict self-routes the verifier
# --------------------------------------------------------------------------


@pytest.fixture
def defective(fixture) -> tuple[Path, Runner, int]:
    """One legitimate retry, then a verdict that reports its guidance met in
    full and fails the work anyway, then a passing verdict.

    The legitimate retry is what puts guidance in force and what leaves the
    retry budget partly spent, so "the count did not move" is measured against
    a count that had somewhere to move to.
    """
    return run(fixture, "defective",
               [under_delivery(fixture), fully_met(fixture), PASS])


def test_a_fully_met_guidance_on_a_failed_verdict_spends_no_retry(defective,
                                                                  fixture):
    """The count is unmoved and the budget was genuinely available.

    Both halves, because "unmoved" alone passes just as happily when the
    ceiling had already been reached and the run had nothing left to spend.
    """
    target, _, code = defective

    assert code == 0
    state = state_of(target)
    assert state["retry_count"] == 1
    assert state["retry_count"] < fixture.ceiling
    assert len(retry_records_of(target)) == 1


def test_no_attempt_directory_is_written_for_the_self_routed_verification(
    defective, fixture,
):
    """Read by listing the run directory, not by trusting the path taken.

    The only archive is the one the earlier legitimate retry wrote, and it
    carries the attempt number that retry ended.
    """
    target, _, _ = defective

    assert attempt_dirs(target) == ["attempt-1"]
    assert (run_dir_of(target) / "attempts" / "attempt-1").is_dir()
    assert not (run_dir_of(target) / "attempts" / "attempt-2").exists()


def test_the_self_route_record_on_disk_names_the_defective_guidance_failure(
    defective, fixture,
):
    """The evidence the coordinator wrote, read as the run left it.

    The filename is compared against the one the harness's own name-builder
    produces for that stage, attempt and try, so this module spells no
    self-route filename of its own.
    """
    target, _, _ = defective
    records = self_route_records(target)

    assert len(records) == 1
    record = records[0]
    assert record["stage"] == fixture.verifier_name
    assert record["attempt"] == 2
    assert record["try"] == 1
    assert record["failure"] == DEFECTIVE
    assert self_route_names(target) == [
        story_coordinator.self_route_result_file(fixture.verifier_name, 2, 1)]
    # The artifacts the contradiction is between, named off the stage's own
    # declarations rather than written here.
    assert set(record["artifacts"]) == {fixture.guidance_artifact,
                                        fixture.verdict_artifact}
    assert schema_validator.validate(
        record, schema_validator.load_schema("self-route-result")) == []


def test_the_run_records_a_self_route_and_no_retry_for_that_verification(
    defective,
):
    """The history says which of the two decisions was taken."""
    target, _, _ = defective

    assert len(events(target, "self-routed")) == 1
    assert len(routed_retries(target)) == 1
    assert events(target, "self-routed")[0]["stage"]
    assert events(target, "self-routed")[0]["retry_reason"]


def test_the_verifier_ran_again_and_no_other_stage_ran_between(defective,
                                                               fixture):
    """A self-route runs the stage again *in place*."""
    target, runner, _ = defective
    verifier = fixture.verifier_name

    positions = [i for i, stage in enumerate(runner.calls) if stage == verifier]
    assert len(positions) == 3
    # The second and third verifier calls are adjacent: the self-route put the
    # verifier straight back, with nothing in between.
    assert positions[2] == positions[1] + 1


def test_disabling_the_branch_makes_both_absences_report(fixture, tmp_path):
    """The control for "no retry consumed" and "no attempt archive written".

    One coordinator, one mutation: the branch that reads the fully-met
    comparison is disabled. The identical verdict — recommending a retry and
    naming a routable category, so the path below can take it — then falls
    through to the routing path, and both absences above are present.
    """
    module = load_mutant(
        COORDINATOR_PATH,
        [("                and comparison.named\n            ):",
          "                and comparison.named\n                and False\n            ):")],
        name="mutant_coordinator_without_the_defective_guidance_branch",
        tmp_path=tmp_path)

    target, _, code = run(
        fixture, "branch-disabled",
        [under_delivery(fixture), fully_met(fixture), PASS],
        coordinator=module)

    assert code == 0
    assert state_of(target)["retry_count"] == 2
    assert attempt_dirs(target) == ["attempt-1", "attempt-2"]
    assert self_route_names(target) == []


# --------------------------------------------------------------------------
# 4. The statement reaches the re-running verifier
# --------------------------------------------------------------------------


def test_the_statement_names_the_met_entries_and_the_verdict_that_failed(
    defective, fixture,
):
    """The planted mark, found in the record the coordinator wrote."""
    target, _, _ = defective
    statement = self_route_records(target)[0]["statement"]

    for entry in GUIDANCE.entries:
        assert entry in statement, entry
    assert MARK in statement
    assert fixture.verdict_artifact in statement
    assert fixture.guidance_artifact in statement


def test_the_statement_reaches_the_re_running_verifier_in_its_rendered_prompt(
    defective, fixture,
):
    """Read out of the prompt the run actually rendered for the re-run.

    The filename comes from the harness's own name-builder for that stage,
    attempt and try, so nothing here spells a prompt filename.
    """
    target, _, _ = defective
    name = story_coordinator.prompt_file(fixture.verifier_name, 2, 1)
    rendered = (run_dir_of(target) / name).read_text(encoding="utf-8")

    assert MARK in rendered
    for entry in GUIDANCE.entries:
        assert entry in rendered, entry
    assert PLACEHOLDER.search(rendered) is None


def test_the_prompt_of_the_invocation_that_failed_is_not_overwritten(defective,
                                                                     fixture):
    """The attempt number in every rendered prompt filename is unmoved.

    Both prompts for that attempt exist — the one the failed invocation was
    given and the one the re-run was — and only the re-run's carries the try
    suffix. The mark appears in the second and not the first, which is what
    says they are two renderings rather than one file read twice.
    """
    target, _, _ = defective
    plain = story_coordinator.prompt_file(fixture.verifier_name, 2)
    retried = story_coordinator.prompt_file(fixture.verifier_name, 2, 1)

    assert plain in prompt_names(target)
    assert retried in prompt_names(target)
    assert MARK not in (run_dir_of(target) / plain).read_text(encoding="utf-8")
    # No prompt carries an attempt number beyond the one retry that was taken.
    suffixes = {name.rsplit("-attempt-", 1)[1].split("-")[0].split(".")[0]
                for name in prompt_names(target)}
    assert suffixes == {"1", "2"}


def test_the_ordinary_self_route_prompt_names_carry_no_mark(fixture):
    """The control for the search above.

    A run with no defective-guidance finding renders no try-suffixed verifier
    prompt at all, so finding one above is a statement about this branch.
    """
    target, _, code = run(fixture, "no-self-route",
                          [under_delivery(fixture), PASS])

    assert code == 0
    assert [name for name in prompt_names(target) if "-try-" in name] == []


def test_two_verdicts_within_one_attempt_write_two_verification_iterations(
    defective,
):
    """Two verdicts were written, so two iterations were archived — within the
    one attempt, whose number moved for neither."""
    target, _, _ = defective

    assert verification_iterations(target) == [
        "iteration-1.json", "iteration-2.json", "iteration-3.json"]
    assert state_of(target)["verification_iterations"] == 3
    assert state_of(target)["retry_count"] == 1


# --------------------------------------------------------------------------
# 5. The exhausted budget escalates, and still consumes no retry
# --------------------------------------------------------------------------


def test_a_defective_guidance_with_no_budget_left_escalates_naming_both(
    fixture,
):
    """The budget is the verifier's own declared one, spent by the first
    finding; the second has nothing left and escalates.

    The recorded reason names both halves — the guidance that sanctioned the
    outcome and the exhausted self-route budget — because a developer reading
    the escalation has to learn what failed and why the stage stopped trying.
    """
    verdicts = [under_delivery(fixture)]
    verdicts += [fully_met(fixture)] * (fixture.self_route_budget + 1)
    target, _, code = run(fixture, "budget-spent", verdicts)

    assert code == 2
    reason = escalation_of(target)["retry_reason"]
    assert "sanctioned the outcome it failed" in reason
    assert "self-route budget" in reason
    assert str(fixture.self_route_budget) in reason
    assert MARK in reason
    assert story_coordinator.escalation_reason(run_dir_of(target)) == reason
    assert MARK in summary_of(target)


def test_that_escalation_still_consumed_no_retry_and_archived_nothing_new(
    fixture,
):
    verdicts = [under_delivery(fixture)]
    verdicts += [fully_met(fixture)] * (fixture.self_route_budget + 1)
    target, _, code = run(fixture, "budget-spent-books", verdicts)

    assert code == 2
    assert state_of(target)["retry_count"] == 1
    assert state_of(target)["retry_count"] < fixture.ceiling
    assert attempt_dirs(target) == ["attempt-1"]
    assert len(retry_records_of(target)) == 1
    assert len(self_route_records(target)) == fixture.self_route_budget


# --------------------------------------------------------------------------
# 6. A mismatched guidance_outcomes escalates naming what did not match
# --------------------------------------------------------------------------


def dropped(entries: list[str]) -> list[dict]:
    """Every entry but the first, each reported unmet."""
    return conftest.echo_guidance(entries[1:], unmet=UNMET)


def added(entries: list[str]) -> list[dict]:
    """Every entry, plus one the guidance in force does not carry."""
    return conftest.echo_guidance(list(entries) + [INVENTED], unmet=UNMET)


def misquoted(entries: list[str]) -> list[dict]:
    """Every entry, with the first paraphrased rather than echoed."""
    return conftest.echo_guidance(
        [f"roughly: {entries[0]}"] + list(entries[1:]), unmet=UNMET)


def none_at_all(entries: list[str]) -> list[dict]:
    """An empty array: present, and accounting for nothing."""
    return []


#: An entry no guidance below carries, built so it cannot collide with one.
INVENTED = f"an entry the guidance never carried [{MARK}]"


MISMATCHES = [
    ("absent", None),
    ("empty", none_at_all),
    ("missing-an-entry", dropped),
    ("an-extra-entry", added),
    ("a-misquoted-entry", misquoted),
]


@pytest.mark.parametrize("label,outcomes", MISMATCHES,
                         ids=[label for label, _ in MISMATCHES])
def test_a_mismatched_guidance_outcomes_escalates_spending_nothing(
    fixture, label, outcomes,
):
    """Every shape of mismatch the story names, each read from the record.

    `absent` carries no key at all and the rest carry a wrong one; all five
    escalate, and none is read as everything met or as nothing met — no
    self-route was taken and no retry was spent for any of them.
    """
    second = (verdict(fixture) if outcomes is None
              else echoing(verdict(fixture), outcomes))
    target, _, code = run(fixture, f"mismatch-{label}",
                          [under_delivery(fixture), second])

    assert code == 2, label
    entry = escalation_of(target)
    assert MISMATCH_PHRASE in entry["retry_reason"], label
    assert entry["retry_decision"] == "escalate"
    assert state_of(target)["retry_count"] == 1
    assert attempt_dirs(target) == ["attempt-1"]
    assert self_route_names(target) == []


def test_the_absent_case_says_so_and_the_wrong_case_names_what_was_wrong(
    fixture,
):
    """The two are distinguishable in the record, not only from a met set and
    an unmet one but from each other.

    Read from the recorded reason rather than the decision: all five
    escalations above record the same decision, and a developer has to be able
    to tell a verdict that answered nothing from one that answered wrongly.
    """
    absent, _, _ = run(fixture, "reason-absent",
                       [under_delivery(fixture), verdict(fixture)])
    wrong, _, _ = run(fixture, "reason-wrong",
                      [under_delivery(fixture),
                       echoing(verdict(fixture), misquoted)])

    absent_reason = story_coordinator.escalation_reason(run_dir_of(absent))
    wrong_reason = story_coordinator.escalation_reason(run_dir_of(wrong))

    assert "carried no guidance_outcomes at all" in absent_reason
    assert "carried no guidance_outcomes at all" not in wrong_reason
    # The misquote shows up as both directions of the difference, named.
    assert "does not account for" in wrong_reason
    assert GUIDANCE.focus in wrong_reason
    assert f"roughly: {GUIDANCE.focus}" in wrong_reason
    assert absent_reason != wrong_reason


def test_the_extra_entry_case_names_the_entry_the_guidance_does_not_carry(
    fixture,
):
    target, _, code = run(fixture, "reason-extra",
                          [under_delivery(fixture),
                           echoing(verdict(fixture), added)])

    assert code == 2
    reason = story_coordinator.escalation_reason(run_dir_of(target))
    assert INVENTED in reason
    assert "does not carry" in reason


def test_a_mismatch_reason_reads_as_neither_a_met_set_nor_an_unmet_one(fixture):
    """The control for the four assertions above.

    The three recorded reasons a run with guidance in force can end with,
    produced by three runs that differ only in the second verdict, and asserted
    distinct. A mismatch reported as "everything met" would read as the
    defective-guidance reason; reported as "nothing met" it would read as the
    ceiling.
    """
    mismatch, _, _ = run(fixture, "three-mismatch",
                         [under_delivery(fixture), verdict(fixture)])
    met, _, _ = run(fixture, "three-met",
                    [under_delivery(fixture)]
                    + [fully_met(fixture)] * (fixture.self_route_budget + 1))
    unmet, _, _ = run(fixture, "three-unmet", [under_delivery(fixture)])

    reasons = [story_coordinator.escalation_reason(run_dir_of(root))
               for root in (mismatch, met, unmet)]
    assert len(set(reasons)) == 3
    assert MISMATCH_PHRASE in reasons[0]
    assert MISMATCH_PHRASE not in reasons[1]
    assert MISMATCH_PHRASE not in reasons[2]


# --------------------------------------------------------------------------
# 7. The comparison reads no string as language
# --------------------------------------------------------------------------


def routing_signature(target: Path) -> dict:
    """What a run decided, with none of the words any of it was said in."""
    return {
        "retry_count": state_of(target)["retry_count"],
        "attempts": attempt_dirs(target),
        "routes": [entry.get("retry_stage") for entry in routed_retries(target)],
        "self_routes": [record["failure"] for record in self_route_records(target)],
        "decisions": [entry["retry_decision"] for entry in history_of(target)
                      if entry.get("retry_decision")],
        "status": state_of(target)["status"],
    }


@pytest.mark.parametrize("build,label", [
    (under_delivery, "under-delivery"),
    (fully_met, "fully-met"),
    (met_naming_none, "met-naming-none"),
])
def test_rewording_every_string_leaves_the_routing_unchanged(fixture, build,
                                                             label):
    """The whole comparison is set equality over strings the verifier echoed.

    Two runs whose guidance entries, satisfied_when conditions and unmet
    reasons share no wording at all — each run's own two sets equal, the two
    runs' sets disjoint. If any branch read what a string said, the two would
    route differently. The fully met case places its blocking issues under an
    entry of whichever guidance is in force, so it is also the guidance
    reworded while the names still equal its entries; the case naming none is
    the same rewording on the route a verdict naming no entry takes.
    """
    plain, _, plain_code = run(fixture, f"wording-plain-{label}",
                               [build(fixture), build(fixture), PASS],
                               guidance=GUIDANCE)
    other, _, other_code = run(fixture, f"wording-other-{label}",
                               [build(fixture), build(fixture), PASS],
                               guidance=REWORDED)

    assert not set(GUIDANCE.entries) & set(REWORDED.entries)
    assert other_code == plain_code
    assert routing_signature(other) == routing_signature(plain)


def test_varying_only_the_unmet_reason_leaves_the_routing_unchanged(fixture):
    """The same, for the other string the story says nothing reads.

    The guidance is held identical and only the reasons differ, so the sets
    compared are the same in both runs and only the words inside `unmet`
    change.
    """
    def with_reason(text: str):
        return answering(verdict(fixture), unmet=text)

    first, _, _ = run(fixture, "reason-a",
                      [with_reason("it ran out of time"),
                       with_reason("it ran out of time"), PASS])
    second, _, _ = run(fixture, "reason-b",
                       [with_reason("nothing was attempted at all"),
                        with_reason("nothing was attempted at all"), PASS])

    assert routing_signature(second) == routing_signature(first)


# --------------------------------------------------------------------------
# 8. Ordering: misdirection is ruled out before the confident exit
# --------------------------------------------------------------------------


#: The field story-049 added, named because the ordering is against it.
UNFINISHABLE = "unfinishable_by_retry"
UNFINISHABLE_JUDGEMENT = (
    f"fifteen modules remain and this attempt converted two, so retrying "
    f"cannot close the gap [{MARK}]"
)


def test_a_verdict_carrying_both_signals_self_routes_rather_than_escalating(
    fixture,
):
    """The ordering, observed by which of the two the run acted on.

    A fast exit paired with guidance that still sanctions partial results is
    worse than what came before it, so the misdirection is ruled out first:
    the verifier runs again in place, and the run goes on rather than ending
    on a confident judgement built on the misdirection.
    """
    both = fully_met(fixture, retry=False)
    target, _, code = run(
        fixture, "both-signals",
        [under_delivery(fixture),
         lambda entries: dict(both(entries), **{UNFINISHABLE: UNFINISHABLE_JUDGEMENT}),
         PASS])

    assert code == 0
    assert [record["failure"] for record in self_route_records(target)] == \
        [DEFECTIVE]
    assert state_of(target)["status"] == "completed"
    assert not (run_dir_of(target) / "escalation-summary.md").exists()


def test_the_same_verdict_without_the_met_guidance_does_end_the_run(fixture):
    """The control for the ordering above.

    The identical verdict, differing only in reporting its guidance entries
    unmet rather than met. The unfinishable judgement is then reached and the
    run ends on it — so the self-route above is a statement about which branch
    came first rather than about the judgement being ignored.
    """
    under = under_delivery(fixture, retry=False)
    target, _, code = run(
        fixture, "both-signals-unmet",
        [under_delivery(fixture),
         lambda entries: dict(under(entries), **{UNFINISHABLE: UNFINISHABLE_JUDGEMENT})])

    assert code == 2
    assert self_route_names(target) == []
    assert story_coordinator.escalation_reason(run_dir_of(target)) == \
        UNFINISHABLE_JUDGEMENT


def test_the_unroutable_escalations_still_come_first(fixture):
    """The two escalations above this check report exactly as they did.

    A verdict recommending a retry to a category nothing defines, carrying a
    fully-met guidance_outcomes that would otherwise self-route. It escalates
    naming the categories, so how an unroutable target is reported is
    unchanged by the branches placed below it.
    """
    unknown = fixture.unknown_category()
    target, _, code = run(
        fixture, "unroutable-first",
        [under_delivery(fixture), fully_met(fixture, target=unknown)])

    assert code == 2
    message = escalation_of(target)["message"]
    assert unknown in message
    for category in fixture.categories:
        assert category in message, category
    assert self_route_names(target) == []
    assert state_of(target)["retry_count"] == 1


# --------------------------------------------------------------------------
# 9. A first verification has no guidance in force and routes as it did
# --------------------------------------------------------------------------


@pytest.mark.parametrize("outcomes,label", [
    (None, "carrying none"),
    (lambda entries: [{"guidance": INVENTED}], "carrying an invented entry"),
    (none_at_all, "carrying an empty array"),
])
def test_a_first_verification_routes_as_it_does_today(fixture, outcomes, label):
    """Whatever `guidance_outcomes` it carries or omits.

    Nothing was in force, so there is nothing to compare against and nothing
    the coordinator could read as a mismatch — including an echo of an entry
    no guidance ever carried, which on a guided attempt escalates.
    """
    first = (verdict(fixture) if outcomes is None
             else echoing(verdict(fixture), outcomes))
    target, runner, code = run(fixture, f"first-{label.replace(' ', '-')}",
                               [first, PASS])

    assert code == 0, label
    assert in_force_at(runner, fixture.verifier_name, 1) == []
    assert state_of(target)["retry_count"] == 1
    assert attempt_dirs(target) == ["attempt-1"]
    assert self_route_names(target) == []
    assert [entry["retry_stage"] for entry in routed_retries(target)] == \
        [fixture.destination]


def test_the_invented_entry_that_passes_first_does_escalate_when_guided(
    fixture,
):
    """The control for the parametrization above.

    The same echo — one entry no guidance carries — on an attempt routed with
    guidance. It escalates as a mismatch, so the first verification's untouched
    routing is a statement about there being nothing in force.
    """
    target, _, code = run(
        fixture, "invented-when-guided",
        [under_delivery(fixture),
         echoing(verdict(fixture), lambda entries: [{"guidance": INVENTED}])])

    assert code == 2
    assert MISMATCH_PHRASE in escalation_of(target)["retry_reason"]


# --------------------------------------------------------------------------
# 10. Every routing behaviour outside this check is preserved exactly
# --------------------------------------------------------------------------


def test_a_passing_verdict_still_runs_the_clean_clone_check(fixture):
    target, _, code = run(fixture, "preserved-passing", [PASS])

    assert code == 0
    assert (run_dir_of(target) / fixture.clean_clone_result).is_file()
    assert any(entry["event"].startswith("clean-clone")
               for entry in history_of(target))
    assert state_of(target)["status"] == "completed"


def test_a_recommended_retry_below_the_ceiling_still_reroutes(fixture):
    for category in fixture.categories:
        destination = fixture.routes[category]["stage"]
        target, _, code = run(fixture, f"preserved-reroute-{category}",
                              [verdict(fixture, target=category), PASS])

        assert code == 0, category
        assert [entry["retry_stage"] for entry in routed_retries(target)] == \
            [destination]
        assert [entry["retry_category"] for entry in routed_retries(target)] == \
            [category]


def test_a_recommended_retry_naming_no_category_still_escalates(fixture):
    target, _, code = run(fixture, "preserved-no-category",
                          [verdict(fixture, target=OMITTED)])

    assert code == 2
    message = escalation_of(target)["message"]
    for category in fixture.categories:
        assert category in message, category
    assert state_of(target)["retry_count"] == 0
    assert attempt_dirs(target) == []


def test_an_unknown_category_still_escalates_naming_the_defined_ones(fixture):
    unknown = fixture.unknown_category()
    target, _, code = run(fixture, "preserved-unknown", [verdict(fixture,
                                                                target=unknown)])

    assert code == 2
    message = escalation_of(target)["message"]
    assert unknown in message
    for category in fixture.categories:
        assert category in message, category
    assert state_of(target)["retry_count"] == 0


def test_an_exhausted_retry_budget_still_escalates_naming_the_ceiling(fixture):
    target, _, code = run(fixture, "preserved-exhausted",
                          [under_delivery(fixture)])

    assert code == 2
    assert state_of(target)["retry_count"] == fixture.ceiling
    assert str(fixture.ceiling) in escalation_of(target)["retry_reason"]
    assert len(events(target, "escalated")) == 1


def test_unfinishable_by_retry_still_escalates_on_first_sighting(fixture):
    """No guidance is in force at a first verification, so the judgement is
    reached exactly as it was before these branches existed."""
    target, _, code = run(
        fixture, "preserved-unfinishable",
        [dict(failing(retry=False), **{UNFINISHABLE: UNFINISHABLE_JUDGEMENT})])

    assert code == 2
    assert story_coordinator.escalation_reason(run_dir_of(target)) == \
        UNFINISHABLE_JUDGEMENT
    assert state_of(target)["retry_count"] == 0
    assert attempt_dirs(target) == []


def test_a_failed_verdict_that_recommends_no_retry_still_escalates(fixture):
    target, _, code = run(fixture, "preserved-declined",
                          [verdict(fixture, retry=False, target=OMITTED)])

    assert code == 2
    assert state_of(target)["retry_count"] == 0
    assert attempt_dirs(target) == []
    assert self_route_names(target) == []


# --------------------------------------------------------------------------
# 11. Where the blocking issues fall decides whether the guidance is defective
#
# Since story-263 a verdict meeting every entry is defective guidance only
# where one of its blocking issues falls under an entry in force. Each route
# below sits beside the verdict that differs from it in one blocking issue's
# name, so a coordinator ignoring the field fails one side and one misreading
# it fails the other.
# --------------------------------------------------------------------------


def test_story_261s_verdict_spends_a_retry_and_naming_one_entry_runs_it_again(
    fixture,
):
    """story-261's final verdict, beside the same verdict naming one entry.

    Every entry met, a retry recommended, every blocking issue naming no
    entry: the retry did what its guidance asked and the problems are new, so
    the verdict spends a retry, archives its attempt, and the verifier is not
    run again for it. Beside it, the identical verdict whose last blocking
    issue names the first entry in force — an entry the same verdict reports
    met — spends no retry, archives nothing and runs the verifier again in
    place, writing the defective-guidance self-route record.
    """
    plain, plain_runner, plain_code = run(
        fixture, "story-261-shape",
        [under_delivery(fixture), met_naming_none(fixture), PASS])
    named, named_runner, named_code = run(
        fixture, "story-261-one-named",
        [under_delivery(fixture), met_naming_one(fixture), PASS])
    verifier = fixture.verifier_name

    assert plain_code == 0
    assert [entry["retry_stage"] for entry in routed_retries(plain)] == \
        [fixture.destination] * 2
    assert state_of(plain)["retry_count"] == 2
    assert attempt_dirs(plain) == ["attempt-1", "attempt-2"]
    assert len(retry_records_of(plain)) == 2
    assert self_route_records(plain) == []
    assert not ran_again_in_place(plain_runner, verifier)

    assert named_code == 0
    assert state_of(named)["retry_count"] == 1
    assert attempt_dirs(named) == ["attempt-1"]
    assert [record["failure"] for record in self_route_records(named)] == \
        [DEFECTIVE]
    assert ran_again_in_place(named_runner, verifier)


#: Where a second verdict sits in a run: below the ceiling, at it, and
#: declining a retry. Each is a function of the fixture and of a builder of
#: that verdict taking the keyword arguments `placed` takes.
LAYOUTS = {
    "below-the-ceiling": lambda fixture, make: [
        under_delivery(fixture), make(), PASS],
    "at-the-ceiling": lambda fixture, make: [
        under_delivery(fixture)] + [make()] * fixture.ceiling,
    "declining-a-retry": lambda fixture, make: [
        under_delivery(fixture), make(retry=False, target=OMITTED)],
}


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
def test_a_met_verdict_naming_no_entry_routes_as_the_one_reporting_it_unmet(
    fixture, layout,
):
    """Wherever it sits, the verdict meeting every entry and naming none
    routes exactly as the same verdict reporting its entries unmet does.

    The two differ only in `unmet`. Below the ceiling both spend a retry; at
    it both reach the ceiling's escalation; declining a retry both reach that
    escalation — with the same calls, the same routing and the same recorded
    reason, and no self-route record for either. That no self-route was taken
    is a statement about the field rather than a branch that never fires: the
    run beside it in the test above takes one.
    """
    build = LAYOUTS[layout]
    met, met_runner, met_code = run(
        fixture, f"met-{layout}",
        build(fixture, lambda **kwargs: placed(fixture, naming_none, **kwargs)))
    unmet, unmet_runner, unmet_code = run(
        fixture, f"unmet-{layout}",
        build(fixture, lambda **kwargs: placed(fixture, naming_none,
                                               unmet=UNMET, **kwargs)))

    assert met_code == unmet_code
    assert routing_signature(met) == routing_signature(unmet)
    assert met_runner.calls == unmet_runner.calls
    assert self_route_records(met) == []
    if met_code != 0:
        assert story_coordinator.escalation_reason(run_dir_of(met)) == \
            story_coordinator.escalation_reason(run_dir_of(unmet))


def test_an_entry_reported_unmet_routes_as_an_ordinary_failure_whatever_the_issues_name(
    fixture,
):
    """Presence of `unmet` on any entry is decisive, whatever the issues name.

    The verdict reports the focus unmet and the preserved behaviour met, and
    places every blocking issue under an entry — including the met one. It
    routes exactly as the same verdict naming nothing does. The control is
    the same verdict with its one unmet marker dropped, which runs the
    verifier again in place, so the routing above is a statement about the
    marker rather than about names that were never read.
    """
    def partly_unmet(names, *, drop_the_marker=False):
        base = placed(fixture, names)

        def build(entries: list[str]) -> dict:
            outcomes = [{"guidance": entry}
                        if entry != entries[0] or drop_the_marker
                        else {"guidance": entry, "unmet": UNMET}
                        for entry in entries]
            return dict(base(entries), guidance_outcomes=outcomes)
        return build

    named, _, named_code = run(
        fixture, "unmet-naming-every",
        [under_delivery(fixture), partly_unmet(naming_every), PASS])
    plain, _, plain_code = run(
        fixture, "unmet-naming-none",
        [under_delivery(fixture), partly_unmet(naming_none), PASS])
    control, _, control_code = run(
        fixture, "unmet-marker-dropped",
        [under_delivery(fixture),
         partly_unmet(naming_every, drop_the_marker=True), PASS])

    assert named_code == plain_code == 0
    assert routing_signature(named) == routing_signature(plain)
    assert self_route_records(named) == []
    assert state_of(named)["retry_count"] == 2

    assert control_code == 0
    assert [record["failure"] for record in self_route_records(control)] == \
        [DEFECTIVE]


def test_a_mismatch_escalates_exactly_as_before_whatever_the_issues_name(
    fixture,
):
    """The echoed set is checked first, and blocking issues do not move it.

    A verdict misquoting one entry and reporting every echoed entry met,
    with every blocking issue placed under an entry in force, escalates on
    the mismatch with the same reason, the same routing and no self-route as
    the same verdict naming nothing.
    """
    def mismatched(names):
        base = placed(fixture, names)

        def build(entries: list[str]) -> dict:
            echoed = [f"roughly: {entries[0]}"] + list(entries[1:])
            return dict(base(entries),
                        guidance_outcomes=conftest.echo_guidance(echoed,
                                                                 unmet=None))
        return build

    named, _, named_code = run(fixture, "mismatch-naming-every",
                               [under_delivery(fixture),
                                mismatched(naming_every)])
    plain, _, plain_code = run(fixture, "mismatch-naming-none",
                               [under_delivery(fixture),
                                mismatched(naming_none)])

    assert named_code == plain_code == 2
    reason = story_coordinator.escalation_reason(run_dir_of(named))
    assert MISMATCH_PHRASE in reason
    assert reason == story_coordinator.escalation_reason(run_dir_of(plain))
    assert routing_signature(named) == routing_signature(plain)
    assert self_route_names(named) == []


def test_a_met_verdict_carrying_no_blocking_issue_routes_as_an_ordinary_failure(
    fixture,
):
    """Nothing to place means nothing placed under an entry.

    A failed verdict meeting every entry with an empty list of blocking
    issues, and one carrying no list at all, each spend a retry and run no
    re-run. The control is the same verdict carrying one blocking issue that
    names an entry in force, which runs the verifier again in place.
    """
    def met(issues):
        def build(entries: list[str]) -> dict:
            answered = dict(verdict(fixture),
                            guidance_outcomes=conftest.echo_guidance(
                                entries, unmet=None))
            answered.pop("blocking_issues")
            if issues is not None:
                answered["blocking_issues"] = issues(entries)
            return answered
        return build

    for label, issues in (("an-empty-list", lambda entries: []),
                          ("no-list-at-all", None)):
        target, runner, code = run(fixture, f"no-issue-{label}",
                                   [under_delivery(fixture), met(issues), PASS])
        assert code == 0, label
        assert state_of(target)["retry_count"] == 2, label
        assert self_route_records(target) == [], label
        assert not ran_again_in_place(runner, fixture.verifier_name), label

    control, _, control_code = run(
        fixture, "no-issue-control",
        [under_delivery(fixture),
         met(lambda entries: [dict(ISSUES[0], **{FIELD: entries[0]})]), PASS])
    assert control_code == 0
    assert [record["failure"] for record in self_route_records(control)] == \
        [DEFECTIVE]


def test_with_no_guidance_in_force_the_issues_names_change_no_route(fixture):
    """A first verification routes as it does whatever its issues name.

    Its blocking issues name the very strings the guidance it writes will
    carry, but nothing is in force when it is judged, so it routes as the
    same verdict naming nothing does. The control is the same names on an
    attempt routed with that guidance, where they equal entries in force and
    the verifier runs again in place.
    """
    def the_guidance_to_come(entries: list[str]) -> list:
        return list(GUIDANCE.entries)

    named, runner, named_code = run(
        fixture, "unguided-names",
        [placed(fixture, the_guidance_to_come), PASS])
    plain, _, plain_code = run(fixture, "unguided-none",
                               [placed(fixture, naming_none), PASS])

    assert in_force_at(runner, fixture.verifier_name, 1) == []
    assert named_code == plain_code == 0
    assert routing_signature(named) == routing_signature(plain)
    assert self_route_names(named) == []

    guided, _, guided_code = run(
        fixture, "guided-names",
        [under_delivery(fixture), placed(fixture, the_guidance_to_come), PASS])
    assert guided_code == 0
    assert [record["failure"] for record in self_route_records(guided)] == \
        [DEFECTIVE]


def test_an_unfinishable_met_verdict_ends_the_run_unless_an_issue_names_an_entry(
    fixture,
):
    """The judgement that retrying cannot finish is reached when nothing
    falls under an entry, and the misdirection is ruled out first when
    something does.

    Every entry met and no blocking issue naming one: the run ends on the
    judgement, spending no retry and taking no self-route. The same verdict
    with one blocking issue naming an entry runs the verifier again in place
    instead, and the run goes on.
    """
    plain, _, plain_code = run(
        fixture, "unfinishable-naming-none",
        [under_delivery(fixture),
         with_the_judgement(met_naming_none(fixture, retry=False))])
    named, _, named_code = run(
        fixture, "unfinishable-naming-one",
        [under_delivery(fixture),
         with_the_judgement(met_naming_one(fixture, retry=False)), PASS])

    assert plain_code == 2
    assert story_coordinator.escalation_reason(run_dir_of(plain)) == \
        UNFINISHABLE_JUDGEMENT
    assert self_route_names(plain) == []
    assert state_of(plain)["retry_count"] == 1

    assert named_code == 0
    assert [record["failure"] for record in self_route_records(named)] == \
        [DEFECTIVE]
    assert state_of(named)["status"] == "completed"


@pytest.mark.parametrize("names,label", [
    (naming_none, "naming-none"),
    (naming_one, "naming-one"),
])
def test_rewording_a_blocking_issues_other_fields_leaves_the_routing_unchanged(
    fixture, names, label,
):
    """Severity, issue, location and required behaviour are not read.

    The same placement, with two sets of issues that share no value in any of
    those fields, routes identically — on the route naming no entry takes and
    on the one naming an entry takes.
    """
    plain, _, plain_code = run(fixture, f"issues-plain-{label}",
                               [under_delivery(fixture),
                                placed(fixture, names), PASS])
    other, _, other_code = run(fixture, f"issues-other-{label}",
                               [under_delivery(fixture),
                                placed(fixture, names, issues=REWORDED_ISSUES),
                                PASS])

    for first, second in zip(ISSUES, REWORDED_ISSUES, strict=True):
        assert not set(first.values()) & set(second.values())
    assert other_code == plain_code
    assert routing_signature(other) == routing_signature(plain)


# --------------------------------------------------------------------------
# 12. A name is an entry only by exact equality, and the events say so
# --------------------------------------------------------------------------


#: How a blocking issue's name is made from the first entry in force, and
#: whether that name is the entry. Close misses beside the exact entry, so
#: "counts as none" is a statement about equality rather than about names
#: never being read.
PLACEMENTS = [
    ("the-exact-entry", lambda entry: entry, True),
    ("a-trailing-space", lambda entry: entry + " ", False),
    ("another-case", str.upper, False),
    ("a-paraphrase", lambda entry: f"roughly: {entry}", False),
    ("a-prefix-of-it", lambda entry: entry[: len(entry) // 2], False),
]


@pytest.mark.parametrize("label,make,is_the_entry", PLACEMENTS,
                         ids=[label for label, _, _ in PLACEMENTS])
def test_a_name_equal_to_no_entry_counts_as_none_and_the_events_name_it(
    fixture, label, make, is_the_entry,
):
    """Only the exact entry is an entry.

    The last blocking issue names the first entry in force, exactly or
    nearly. The exact name runs the verifier again in place and is not
    reported as a name matching nothing; each near miss spends a retry like
    a verdict naming nothing, and the run's events at that verification
    name the text it gave.
    """
    def names(entries: list[str]) -> list:
        return [None] * (len(ISSUES) - 1) + [make(entries[0])]

    target, runner, code = run(fixture, f"placement-{label}",
                               [under_delivery(fixture),
                                placed(fixture, names), PASS])
    given = make(GUIDANCE.entries[0])
    said = notes_at_verification(target, fixture.verifier_name, 2)

    assert code == 0
    assert (given in GUIDANCE.entries) is is_the_entry
    if is_the_entry:
        assert [record["failure"] for record in self_route_records(target)] \
            == [DEFECTIVE]
        assert state_of(target)["retry_count"] == 1
        assert ran_again_in_place(runner, fixture.verifier_name)
        assert not [note for note in said if given in note]
    else:
        assert self_route_records(target) == []
        assert state_of(target)["retry_count"] == 2
        assert not ran_again_in_place(runner, fixture.verifier_name)
        assert [note for note in said if given in note]


def test_the_events_say_so_at_the_verification_whose_issues_name_no_entry(
    fixture,
):
    """The route taken is reconstructable from the events alone.

    The run whose second verdict meets every entry and names none carries,
    at that verification and at no other, a note the run whose second verdict
    reports its entries unmet does not carry anywhere. It reaches events.log
    as well as the structured history. The controls are the unmet run itself
    and the run whose second verdict names an entry, neither of which writes
    that note anywhere, so finding it is a statement about this route.
    """
    plain, _, _ = run(fixture, "note-naming-none",
                      [under_delivery(fixture), met_naming_none(fixture), PASS])
    unmet, _, _ = run(fixture, "note-unmet",
                      [under_delivery(fixture), under_delivery(fixture), PASS])
    named, _, _ = run(fixture, "note-naming-one",
                      [under_delivery(fixture), met_naming_one(fixture), PASS])
    verifier = fixture.verifier_name

    def every_note(target: Path) -> set[str]:
        return {entry["message"] for entry in history_of(target)
                if entry["event"] == NOTE}

    said = notes_at_verification(plain, verifier, 2)
    added = [note for note in said if note not in every_note(unmet)]
    assert len(added) == 1, said
    (note,) = added
    assert note not in every_note(named)
    assert note not in notes_at_verification(plain, verifier, 1)
    assert note not in notes_at_verification(plain, verifier, 3)
    assert note in (run_dir_of(plain) / "events.log").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# 13. The same rule after a re-run and after a resume
# --------------------------------------------------------------------------


class RewritingRunner(Runner):
    """The module's runner, its verifier writing `rewritten` as the retry
    guidance on its `on`-th invocation instead of the module's own — so the
    guidance an attempt carries says which invocation wrote it."""

    def __init__(self, *args, rewritten: Guidance, on: int, **kwargs):
        super().__init__(*args, **kwargs)
        self.rewritten = rewritten
        self.on = on

    def __call__(self, prompt, **kwargs):
        result = super().__call__(prompt, **kwargs)
        stage = kwargs["stage"]
        if (stage == self.fixture.verifier_name
                and self.calls.count(stage) == self.on):
            write_json(self.run_dir / self.fixture.guidance_artifact,
                       self.rewritten.document)
        return result


def test_after_a_re_run_a_verdict_naming_no_entry_retries_on_the_re_runs_guidance(
    fixture,
):
    """The verdict a defective-guidance re-run writes meets the same rule.

    The second verdict names an entry, so the verifier runs again in place;
    the re-run's verdict meets every entry, names none, and writes guidance
    of its own. It routes an ordinary retry, and that retry carries the
    guidance the re-run wrote: the next verification judges against it, and
    the retry record holds it. The re-run itself was judged against the
    guidance still in force, not the one it was writing.

    The control is the same run whose re-run verdict still names an entry,
    which spends nothing and stops on the spent self-route budget.
    """
    target = fixture.build("re-run-naming-none")
    runner = RewritingRunner(
        target, fixture,
        [under_delivery(fixture), met_naming_one(fixture),
         met_naming_none(fixture), PASS],
        rewritten=REWORDED, on=3)
    code = story_coordinator.run_story(STORY_ID, fixture.harness, target,
                                       runner)
    verifier = fixture.verifier_name

    assert code == 0
    assert [record["failure"] for record in self_route_records(target)] == \
        [DEFECTIVE]
    assert state_of(target)["retry_count"] == 2
    assert in_force_at(runner, verifier, 3) == GUIDANCE.entries
    assert in_force_at(runner, verifier, 4) == REWORDED.entries
    carried = retry_records_of(target)[-1]["guidance"]
    assert carried["current_focus"] == REWORDED.document["current_focus"]
    assert carried["preserve_behavior"] == REWORDED.document["preserve_behavior"]

    control, _, control_code = run(
        fixture, "re-run-naming-one",
        [under_delivery(fixture)]
        + [met_naming_one(fixture)] * (fixture.self_route_budget + 1))
    assert control_code == 2
    assert state_of(control)["retry_count"] == 1
    assert "sanctioned the outcome it failed" in \
        escalation_of(control)["retry_reason"]


def stopped_on_the_spent_budget(fixture: Fixture, label: str) -> Path:
    """A run that stopped because its verifier kept placing a blocking issue
    under a met entry with no re-run left — story-261's first stop — and was
    then changed by hand and committed, so a resume is admitted."""
    target, _, code = run(
        fixture, label,
        [under_delivery(fixture)]
        + [met_naming_one(fixture)] * (fixture.self_route_budget + 1))
    assert code == 2
    assert conftest.guidance_in_force(run_dir_of(target)) == GUIDANCE.entries
    tree = conftest.run_root_for(target, STORY_ID)
    (tree / "src" / "app.py").write_text("print('changed by hand')\n",
                                         encoding="utf-8")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "what the developer decided to do")
    return target


def since_the_resume(target: Path) -> list[dict]:
    """The run's events from its last resume onward."""
    history = history_of(target)
    resumed = [i for i, entry in enumerate(history)
               if entry["event"] == RESUMED]
    assert resumed, "the run was meant to have been resumed"
    return history[resumed[-1]:]


def test_a_resumed_verification_under_the_guidance_still_in_force_meets_the_same_rule(
    fixture,
):
    """story-261's resume, under the rule as it now stands.

    The resume enters at the verification with the guidance still in force,
    and a verdict meeting every entry and naming none routes an ordinary
    retry there, with the events at that verification carrying a note the
    control's do not. The control resumes the same stop with a verdict
    naming an entry, which runs the verifier again in place and routes no
    retry.
    """
    verifier = fixture.verifier_name
    target = stopped_on_the_spent_budget(fixture, "resume-naming-none")
    runner = Runner(target, fixture, [met_naming_none(fixture), PASS])
    code = story_coordinator.run_story(STORY_ID, fixture.harness, target,
                                       runner)
    after = since_the_resume(target)

    control = stopped_on_the_spent_budget(fixture, "resume-naming-one")
    control_runner = Runner(control, fixture, [met_naming_one(fixture), PASS])
    control_code = story_coordinator.run_story(STORY_ID, fixture.harness,
                                               control, control_runner)
    control_after = since_the_resume(control)

    assert code == 0
    assert in_force_at(runner, verifier, 1) == GUIDANCE.entries
    assert [entry.get("retry_stage") for entry in routed_retries(target)
            if entry in after] == [fixture.destination]
    assert [entry for entry in after if entry["event"] == SELF_ROUTED] == []
    said = notes_at_verification(target, verifier, 1, after)
    unsaid = notes_at_verification(control, verifier, 1, control_after)
    assert [note for note in said if note not in unsaid], (said, unsaid)

    assert control_code == 0
    assert in_force_at(control_runner, verifier, 1) == GUIDANCE.entries
    assert [entry for entry in routed_retries(control)
            if entry in control_after] == []
    assert [entry.get("stage") for entry in control_after
            if entry["event"] == SELF_ROUTED] == [verifier]


# --------------------------------------------------------------------------
# 14. What the re-running verifier is told, and what the reason records
# --------------------------------------------------------------------------


#: What the statement says each answer does to the route, as phrases rather
#: than sentences, so rewording the prose around them costs nothing and
#: dropping one reddens.
WHAT_EACH_ANSWER_DOES = (
    "reported unmet",
    "routes an ordinary retry",
    "name no entry",
    "spends a retry",
    "ends the run when this stage has no re-run left",
    "does not by itself change how this verdict routes",
    "writes the next attempt's guidance in this invocation",
)


def test_the_statement_says_what_each_answer_does_to_the_route(defective):
    target, _, _ = defective
    statement = flowed(self_route_records(target)[0]["statement"])

    for phrase in WHAT_EACH_ANSWER_DOES:
        assert phrase in statement, phrase


def test_the_statement_and_reason_name_the_entries_the_issues_fall_under(
    fixture,
):
    """Placed under one entry, then under the other.

    The statement carries every entry in force and names the one the blocking
    issue falls under beyond that listing; the recorded reason names that
    entry and no other. Each placement is the other's control: the entry the
    reason leaves out in one run is the entry it names in the other.
    """
    records = {}
    for position, entry in enumerate(GUIDANCE.entries):
        def names(entries: list[str], position=position) -> list:
            return [None] * (len(ISSUES) - 1) + [entries[position]]

        target, _, code = run(fixture, f"statement-under-{position}",
                              [under_delivery(fixture), placed(fixture, names),
                               PASS])
        assert code == 0
        (records[entry],) = self_route_records(target)

    assert len(records) == len(GUIDANCE.entries) > 1
    for named, record in records.items():
        others = [entry for entry in GUIDANCE.entries if entry != named]
        statement, reason = record["statement"], record["reason"]
        for entry in GUIDANCE.entries:
            assert entry in statement, entry
        assert named in reason
        for other in others:
            assert statement.count(named) > statement.count(other), other
            assert other not in reason, other


# --------------------------------------------------------------------------
# 15. The schemas — the shipped declarations are the subject here
# --------------------------------------------------------------------------


def current_focus_items(schema: dict) -> dict:
    return schema["properties"]["current_focus"]["items"]


#: One value of each JSON type, so a field can be given a value of a type
#: other than the one its schema declares without that type being typed here.
ONE_OF_EACH_TYPE = {"string": "text", "integer": 1, "number": 1.5,
                    "boolean": True, "array": [], "object": {}, "null": None}


def a_value_not_of_type(declared: str):
    """A value of a JSON type other than `declared`, which accepts none of it.

    An integer is a number, so it is never offered against a declared number.
    """
    assert declared in ONE_OF_EACH_TYPE, (
        f"the schema declares a type no value here is built for: {declared!r}")
    return next(value for name, value in ONE_OF_EACH_TYPE.items()
                if name != declared
                and not (declared == "number" and name == "integer"))


def test_the_guidance_schema_declares_current_focus_as_objects(fixture):
    """Each current-focus entry is held to what the loaded schema declares of
    it, asked of the validator rather than of the declaration's words: the
    guidance this module plants is accepted, an entry missing any one name the
    schema requires is refused, and a condition of a type other than the one
    declared is refused."""
    schema = schema_validator.load_schema("retry-guidance")
    items = current_focus_items(schema)
    document = GUIDANCE.document

    assert schema_validator.validate(document, schema) == []
    required = items["required"]
    assert required, "the guidance schema requires nothing of a focus entry"
    for name in required:
        without = json.loads(json.dumps(document))
        without["current_focus"][0].pop(name)
        assert schema_validator.validate(without, schema) != [], name
    condition = items["properties"]["satisfied_when"]
    mistyped = json.loads(json.dumps(document))
    mistyped["current_focus"][0]["satisfied_when"] = a_value_not_of_type(
        condition["type"])
    assert schema_validator.validate(mistyped, schema) != []
    assert condition["description"].strip()


def test_the_validator_accepts_the_new_shape_and_rejects_the_old_one():
    """The control for the declaration above: the schema is enforced rather
    than merely worded, and an entry without its condition is refused."""
    schema = schema_validator.load_schema("retry-guidance")
    document = GUIDANCE.document

    assert schema_validator.validate(document, schema) == []
    without = json.loads(json.dumps(document))
    without["current_focus"][0].pop("satisfied_when")
    assert schema_validator.validate(without, schema) != []
    old_shape = dict(document, current_focus=[GUIDANCE.focus])
    assert schema_validator.validate(old_shape, schema) != []


def test_a_guidance_in_history_and_one_at_the_run_root_validate_identically():
    """The two definitions are the same shape, and the validator says so.

    Asserted by running both schemas over the same two documents rather than
    by comparing the two declarations as text: what matters is that a guidance
    accepted at the run root is accepted in history and that one refused at the
    root is refused there too.
    """
    root = schema_validator.load_schema("retry-guidance")
    history = schema_validator.load_schema("retry-history")
    inline = history["items"]["properties"]["guidance"]

    assert current_focus_items(inline)["required"] == \
        current_focus_items(root)["required"]

    good = GUIDANCE.document
    bad = json.loads(json.dumps(good))
    bad["current_focus"][0].pop("satisfied_when")

    assert schema_validator.validate(good, root) == []
    assert schema_validator.validate(good, inline) == []
    assert schema_validator.validate(bad, root) != []
    assert schema_validator.validate(bad, inline) != []


def test_a_recorded_retry_carries_the_new_guidance_shape_and_validates(fixture):
    """The history the harness actually wrote, against the schema it declares."""
    target, _, code = run(fixture, "history-shape",
                          [under_delivery(fixture), PASS])

    assert code == 0
    records = retry_records_of(target)
    assert records[0]["guidance"]["current_focus"] == \
        GUIDANCE.document["current_focus"]
    assert schema_validator.validate(
        records, schema_validator.load_schema("retry-history")) == []


def test_the_verdict_schema_declares_guidance_outcomes_optional():
    """Neither the field nor an outcome's `unmet` is required, and what the
    loaded schema does declare of them is enforced, asked of the validator
    beside the echoes the next test accepts: an outcome missing any one name
    the schema requires is refused, and a field or an `unmet` of a type other
    than the one declared is refused."""
    schema = schema_validator.load_schema("verification-result")
    declaration = schema["properties"]["guidance_outcomes"]
    items = declaration["items"]

    assert "guidance_outcomes" not in schema["required"]
    assert "unmet" not in items["required"]

    base = failing()
    outcomes = conftest.echo_guidance(GUIDANCE.entries, unmet=UNMET)
    assert schema_validator.validate(
        dict(base, guidance_outcomes=outcomes), schema) == []
    required = items["required"]
    assert required, "the verdict schema requires nothing of an outcome"
    for name in required:
        without = json.loads(json.dumps(outcomes))
        without[0].pop(name)
        assert schema_validator.validate(
            dict(base, guidance_outcomes=without), schema) != [], name
    assert schema_validator.validate(
        dict(base, guidance_outcomes=a_value_not_of_type(declaration["type"])),
        schema) != []
    mistyped = json.loads(json.dumps(outcomes))
    mistyped[0]["unmet"] = a_value_not_of_type(
        items["properties"]["unmet"]["type"])
    assert schema_validator.validate(
        dict(base, guidance_outcomes=mistyped), schema) != []
    # The record of why presence is the signal rather than a boolean with a
    # sibling reason, asserted as the reason being stated rather than as prose.
    assert "presence" in items["properties"]["unmet"]["description"]
    assert "dependentRequired" in items["properties"]["unmet"]["description"]


def test_the_validator_accepts_a_verdict_with_and_without_the_field():
    schema = schema_validator.load_schema("verification-result")
    base = failing()
    met = dict(base, guidance_outcomes=conftest.echo_guidance(GUIDANCE.entries,
                                                              unmet=None))
    unmet = dict(base, guidance_outcomes=conftest.echo_guidance(GUIDANCE.entries,
                                                                unmet=UNMET))

    assert schema_validator.validate(base, schema) == []
    assert schema_validator.validate(met, schema) == []
    assert schema_validator.validate(unmet, schema) == []
    assert schema_validator.validate(
        dict(base, guidance_outcomes=[{"unmet": UNMET}]), schema) != []
    assert schema_validator.validate(
        dict(base, guidance_outcomes=[{"guidance": ["not a string"]}]),
        schema) != []


def test_the_self_route_schema_declares_a_fourth_failure_and_says_why():
    """The fourth value, and what distinguishes it from the three beside it."""
    schema = schema_validator.load_schema("self-route-result")
    declaration = schema["properties"]["failure"]

    enum = declaration["enum"]

    assert DEFECTIVE in enum
    assert len(enum) == len(set(enum))
    # The three it joined are still there, named off the module that owns them
    # rather than written out a second time here.
    assert set(MECHANICAL_FAILURES) <= set(enum)
    assert DEFECTIVE not in MECHANICAL_FAILURES
    assert len(enum) >= len(MECHANICAL_FAILURES) + 1
    described = declaration["description"]
    assert "computed from" in described
    assert "judgement" in described
    assert schema["properties"]["artifacts"]["description"].strip()


def test_the_validator_rejects_a_fifth_failure_value():
    """The control for the declaration above: the enum is enforced."""
    schema = schema_validator.load_schema("self-route-result")
    record = {"stage": "s", "attempt": 1, "try": 1, "failure": DEFECTIVE,
              "reason": "r", "statement": "s"}

    assert schema_validator.validate(record, schema) == []
    assert schema_validator.validate(
        dict(record, failure="not-a-declared-failure"), schema) != []


def test_the_self_route_records_failure_description_covers_every_cause_it_declares():
    """Every value the failure field allows is described where it is
    declared, read off the enum rather than listed here, so a cause added
    later without a word of description reddens."""
    declaration = schema_validator.load_schema(
        "self-route-result")["properties"]["failure"]

    assert DEFECTIVE in declaration["enum"]
    for cause in declaration["enum"]:
        assert cause in declaration["description"], cause


def test_the_self_route_records_try_is_described_across_both_budgets():
    """The try counts the stage entry's re-entries across both of its
    budgets, so the description names each budget by the key the
    coordinator reads it under."""
    described = schema_validator.load_schema(
        "self-route-result")["properties"]["try"]["description"]

    assert story_coordinator.SELF_ROUTE_BUDGET_KEY in described
    assert story_coordinator.BOOKKEEPING_SELF_ROUTE_BUDGET_KEY in described


def blocking_issue_declarations() -> dict[str, dict]:
    """The blocking issue as each schema declaring one declares it: the
    verdict's, and the retry history's inline copy of it."""
    verdict = schema_validator.load_schema("verification-result")
    history = schema_validator.load_schema("retry-history")
    return {
        "verification-result":
            verdict["properties"]["blocking_issues"]["items"],
        "retry-history":
            history["items"]["properties"]["blocking_issues"]["items"],
    }


def test_a_blocking_issue_may_name_the_entry_it_falls_under_and_need_not():
    """The field is declared on a blocking issue and is not required, and
    the validator enforces that it is text: an issue naming an entry and one
    naming none both validate, one whose name is not text does not, and a
    verdict carrying the field nowhere validates as it did before."""
    declaration = blocking_issue_declarations()["verification-result"]
    schema = schema_validator.load_schema("verification-result")
    base = failing()
    named = dict(base, blocking_issues=[
        dict(issue, **{FIELD: GUIDANCE.focus})
        for issue in base["blocking_issues"]])
    not_text = dict(base, blocking_issues=[
        dict(issue, **{FIELD: [GUIDANCE.focus]})
        for issue in base["blocking_issues"]])

    assert FIELD in declaration["properties"]
    assert FIELD not in declaration["required"]
    assert all(FIELD not in issue for issue in base["blocking_issues"])
    assert schema_validator.validate(base, schema) == []
    assert schema_validator.validate(named, schema) == []
    assert schema_validator.validate(not_text, schema) != []


def test_the_history_declares_a_blocking_issue_with_the_verdicts_properties():
    """The two declarations of one shape stay the same shape.

    Every property of the verdict's blocking issue is declared in the
    history's, under the same name and with the same constraints apart from
    its description, and the same ones are required. Held by running the
    validator over the same issues as well as by comparing the declarations:
    an issue naming an entry validates under both, and one whose name is not
    text is refused by both.
    """
    declarations = blocking_issue_declarations()
    verdict, history = (declarations["verification-result"],
                        declarations["retry-history"])

    def constraints(declaration: dict) -> dict:
        return {name: {key: value for key, value in prop.items()
                       if key != "description"}
                for name, prop in declaration["properties"].items()}

    assert FIELD in verdict["properties"]
    assert constraints(history) == constraints(verdict)
    assert sorted(history.get("required", [])) == \
        sorted(verdict.get("required", []))

    issue = dict(failing()["blocking_issues"][0], **{FIELD: GUIDANCE.focus})
    for name, declaration in declarations.items():
        assert schema_validator.validate(issue, declaration) == [], name
        assert schema_validator.validate(
            dict(issue, **{FIELD: 7}), declaration) != [], name


# --------------------------------------------------------------------------
# 16. The verifier prompts — the shipped templates are the subject
# --------------------------------------------------------------------------


#: What the prompt must state, as phrases rather than sentences, so rewording
#: the prose around them costs nothing and dropping one of them reddens.
WHAT_SATISFIED_WHEN_CARRIES = (
    "the observable condition that would satisfy that entry",
    "before you know what the retry will deliver",
)
EVERY_ENTRY_ACCOUNTED_FOR = (
    "answer that guidance entry by entry in guidance_outcomes",
    "must be accounted for, echoed verbatim",
    "against the satisfied_when written when the entry was written",
)
WHAT_THE_SELF_ROUTE_MEANS = (
    "the guidance is what is defective",
    "spends no retry on it",
    "runs this stage again in place",
)
#: Where a blocking issue falls when every entry was met, and what each
#: placement does to the route — story-263's passage.
WHERE_A_BLOCKING_ISSUE_FALLS = (
    "falls under the entry whose met condition it fails",
    "falls under no entry",
    "in a place or respect the entry did not address",
    "drift the retry's changes caused",
    "for the first time",
    "Only a blocking issue under an entry you report met",
    "spends a retry like any other",
    "never report an entry unmet to keep a run going",
)

#: Where that passage starts and where it ends, as phrases. It is found by
#: both, so the identity asserted below is between two found passages rather
#: than between two failures to find one.
PASSAGE_OPENING = "If every entry was met and you are still failing the work"
PASSAGE_CLOSING = "writes the next attempt's guidance in this invocation"


@pytest.fixture
def rendered_verifier_prompt(tmp_path: Path, harness_root: Path):
    """A run of this repository's own harness, for the prompt it renders.

    The shipped prompt is this section's subject, so it is reached the way a
    stage receives it: rendered by a real run and read back out of the run
    directory, which is stronger than reading the template.
    """
    workflow = conftest.shipped_workflow(harness_root)
    # Named explicitly, because story-048 converted `build_target`'s home
    # module to a workflow it builds for itself and its default follows that
    # definition. This section's subject is the *shipped* verifier prompt, so
    # this one target configures the shipped definition on purpose.
    target = build_target(tmp_path / "target-shipped",
                          workflow=workflow["name"])
    verifier = next(s for s in workflow["stages"] if "on_failure" in s)
    runner = Runner(
        target,
        Fixture(harness=harness_root, workflow=workflow, ceiling=0,
                build=lambda label: target),
        [PASS])
    assert story_coordinator.run_story(
        STORY_ID, harness_root, target, runner) == 0
    name = story_coordinator.prompt_file(verifier["name"], 1)
    return (run_dir_of(target) / name).read_text(encoding="utf-8"), verifier


def flowed(text: str) -> str:
    """One line of it, so a phrase spanning a wrap is still one phrase."""
    return " ".join(text.split())


def prose_of(rendered: str, harness_root: Path) -> str:
    """The rendered prompt with every injected schema removed.

    What is left is what the template itself says, which is where the criteria
    below have to appear — a schema description carrying the same words would
    otherwise satisfy the search.
    """
    for injected in context_assembler.schema_context(harness_root).values():
        rendered = rendered.replace(injected, "")
    return rendered


@pytest.mark.parametrize("phrase", [
    *WHAT_SATISFIED_WHEN_CARRIES, *EVERY_ENTRY_ACCOUNTED_FOR,
    *WHAT_THE_SELF_ROUTE_MEANS, *WHERE_A_BLOCKING_ISSUE_FALLS,
])
def test_the_rendered_verifier_prompt_states_the_new_criteria(
    rendered_verifier_prompt, harness_root, phrase,
):
    rendered, _ = rendered_verifier_prompt
    assert phrase in flowed(prose_of(rendered, harness_root))


def test_the_prompt_injects_the_two_schemas_the_criteria_refer_to(
    rendered_verifier_prompt, harness_root,
):
    """The shape belongs to the schema; the prompt injects it rather than
    restating it, so the definition the verifier is asked to satisfy is the
    file the coordinator enforces."""
    rendered, _ = rendered_verifier_prompt
    injected = context_assembler.schema_context(harness_root)

    assert injected["retry_guidance_schema"] in rendered
    assert injected["verification_result_schema"] in rendered
    assert "satisfied_when" in injected["retry_guidance_schema"]
    assert "guidance_outcomes" in injected["verification_result_schema"]


def test_the_rendered_verifier_prompt_resolves_every_placeholder(
    rendered_verifier_prompt,
):
    rendered, _ = rendered_verifier_prompt
    assert PLACEHOLDER.search(rendered) is None


def test_the_placeholder_check_sees_the_ones_the_template_carries(
    rendered_verifier_prompt, harness_root,
):
    """The control for the absence above, against the same regex and the
    template the prompt was rendered from, which does carry them."""
    _, verifier = rendered_verifier_prompt
    template = conftest.prompt_as_given(verifier["prompt"], harness_root)

    assert PLACEHOLDER.search(template) is not None
    assert "{{retry_guidance_schema}}" in template


def guided_verifier_templates(harness_root: Path) -> dict[str, str]:
    """The prompt of every shipped stage the guidance comparison routes, as
    the stage is given it — each stage declaring a retry routing table, in
    every workflow the harness root holds — by prompt name. Found through the
    definitions rather than named."""
    found = {}
    for name in harness_config.workflow_names(harness_root):
        for stage in conftest.shipped_workflow(harness_root, name)["stages"]:
            if "on_failure" in stage:
                found[stage["prompt"]] = conftest.prompt_as_given(
                    stage["prompt"], harness_root)
    return found


def the_passage(template: str) -> str:
    """The paragraphs of `template` from the one opening the passage on a
    fully met guidance to the one closing it, each flowed."""
    paragraphs = [flowed(one) for one in template.split("\n\n") if one.strip()]
    (start,) = [i for i, one in enumerate(paragraphs) if PASSAGE_OPENING in one]
    (end,) = [i for i, one in enumerate(paragraphs) if PASSAGE_CLOSING in one]
    assert start <= end, (start, end)
    return "\n\n".join(paragraphs[start:end + 1])


def shape_statements(text: str) -> list[str]:
    """Every statement of the field's shape that a paragraph naming the field
    makes for itself."""
    return [statement
            for paragraph in text.split("\n\n") if FIELD in paragraph
            for statement in SHAPE_STATEMENTS if statement in paragraph.lower()]


def test_every_verifier_prompt_says_where_a_blocking_issue_falls(harness_root):
    """The refactor workflow's verifier is routed by the same branch, so it
    is told the same thing: the passage is in the prompt of every shipped
    stage the guidance comparison routes, and says what it must there."""
    templates = guided_verifier_templates(harness_root)
    assert len(templates) > 1, sorted(templates)
    for name, template in templates.items():
        passage = the_passage(template)
        for phrase in WHERE_A_BLOCKING_ISSUE_FALLS:
            assert phrase in passage, (name, phrase)


def test_neither_verifier_prompt_states_the_fields_shape(harness_root):
    """The field's type and optionality belong to the schema injected into
    the same prompt. Each template names the field, so the emptiness is
    about paragraphs that exist; and the control plants a shape beside the
    field in each template's own text, which the same check reports."""
    for name, template in guided_verifier_templates(harness_root).items():
        assert FIELD in template, name
        assert shape_statements(template) == [], name

        planted = template.replace(FIELD, f"{FIELD} (an optional string)", 1)
        assert shape_statements(planted) != [], name
