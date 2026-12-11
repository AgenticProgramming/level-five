"""A red suite is described, in every prompt, where it lands.

`tests/test_a_red_suite_reaches_the_verifier.py` holds what the coordinator
*does* with a red whole-suite run: the run is made once per verification, in a
fresh clone before the judging stage's turn, and a red one is recorded as the
outstanding failure and handed to that stage, so no stage is returned to
itself over it and the verdict decides where the work goes. This module holds
what the prompts *say* about it, which is a separate thing — a prompt is an
instruction to an agent, so a prompt that describes a red suite as returning a
stage to itself buys a retry, an archived attempt and a retry-history entry
where it promised none of those would move.

The rules below, each derived from the shipped definitions under `workflows/`:

  * no prompt any shipped stage names says a red suite returns that stage to
    itself;
  * every prompt named by a stage the fresh-clone run is made for — the stage
    whose `clean_clone` declaration puts the run before its turn, which is
    where a red one lands — states what a non-zero exit in the injected record
    means: a failing verdict rather than a finding, a failed verdict, a
    recommended retry, and a target read off the injected routing table;
  * in every definition declaring that run, the stages before the one it is
    made for — whose turns end before the run, so a suite one of them leaves
    red is met by another stage — are told what follows a red one: some prompt
    among them, and every one of them that speaks of a suite its stage leaves
    red, says in one paragraph that the failure is handed to the judging stage,
    named as the definition names it, that the turn is not handed back on this
    attempt, and the cost — a failed verdict, a recommended retry, an archived
    attempt and a retry-history entry;
  * the self-route injection slots agree with one another, so the prompt that
    diverged is reported rather than read as one workflow's own wording.

Those middle two rules decide over a **passage** and not over the file: a
prompt satisfies one when some single paragraph of it carries every claim, and
what a rule reports is the paragraph that came closest together with what that
paragraph does not say. Deciding over the file asks only whether each accepted
phrasing appears somewhere, which prose written about something else answers —
a sentence about an out-of-confinement edit handed on as evidence says
"handed to the" judging stage, and a claim about a red suite is met by it, so a
prompt can lose the paragraph entirely and still be reported against by
nothing. Reading a passage buys back the thing the rules exist for: a claim met
by prose about something else no longer answers for a paragraph that is not
there. What it costs is that a prompt saying every one of these things, spread
over two paragraphs, is reported — which is asserted below rather than left to
be discovered, because the remedy for it is one paragraph and the remedy for
the alternative is nothing at all.

Rule one keeps the narrower reading it was deliberately given: it decides over
a sentence, because a red suite mentioned in one paragraph and a stage running
again in place mentioned in another are not one claim about the two together.

The shipped prompts and definitions are this module's **subject**, not an input
to it. "What this harness deploys says the same thing to every workflow" is not
a claim any constructed definition could carry, and the defect being held is one
workflow having been told something its sibling was not — so a check written per
workflow would reproduce the failure mode it exists to prevent. The mapping is
therefore derived: which prompts are read, which of them are held to the
judging rule, which precede the run, and the name of the stage a red run is
handed to, come off the definitions. No prompt filename, no stage name and no
workflow name is written into the rules, so a third workflow shipping a judging
prompt without the paragraph is reported with no edit here.

Every rule is asserted twice, following `tests/test_prompt_workflow_ownership.py`:
once over the shipped arrangement, where it must report nothing, and once over
an arrangement constructed under a temporary directory that breaks exactly that
rule, where it must report. The fixtures reading the shipped arrangement refuse
one that gives a rule nothing to hold — no judging prompt, no prompt before the
run, an empty prompt, fewer than two slots — so a shipped assertion cannot pass
by having nothing to look at. Two of those controls are superseded wordings
themselves, written out in this module rather than read out of history, so
"the corrections are in place" is held by the assertions rather than by the
edits alone.

Nothing here invokes a model, runs a subprocess, or reads a clock.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

import pytest

import conftest
import harness_config

REPO_ROOT = Path(__file__).resolve().parents[1]
PROMPTS = REPO_ROOT / "prompts"
WORKFLOWS = REPO_ROOT / "workflows"

#: The kinds of problem the rules report. Each is the subject of one shipped
#: assertion and of one constructed control.
SELF_ROUTED = "self-routed"
UNSTATED = "unstated"
SILENT = "silent"
DIVERGED = "diverged"

#: The declaration key the roles are read off: the stage carrying it is the one
#: the fresh-clone run is made for, before its turn. Workflow *vocabulary*
#: rather than the name of any stage, prompt or workflow, which is why deriving
#: from it leaves a third workflow covered on arrival.
CLEAN_CLONE = "clean_clone"

#: The routing table a constructed judging stage carries, so the controls'
#: definitions have the shape the shipped judging stages do.
ROUTING = "retry_routing"

#: The placeholder the coordinator substitutes the self-route record into. A
#: template variable, not an artifact or a stage: every prompt carrying the slot
#: carries this same name, so the slots can be found without naming a file.
SLOT = "{{self_route_result}}"


# --------------------------------------------------------------------------
# Reading the arrangement
# --------------------------------------------------------------------------


def declares(stage: dict, key: str) -> bool:
    """Whether a stage declaration carries `key` anywhere within it.

    Walked rather than looked up at the top level, because a workflow is free
    to nest a declaration — the routing table hangs off the failure block — and
    where it hangs is not what any rule here is about.
    """
    if key in stage:
        return True
    for value in stage.values():
        if isinstance(value, dict) and declares(value, key):
            return True
        if isinstance(value, list) and any(
                isinstance(item, dict) and declares(item, key) for item in value):
            return True
    return False


class Role(NamedTuple):
    """The two positions a prompt can occupy around the fresh-clone run.

    `judges` is where a red run lands: the stage whose `clean_clone`
    declaration puts the run before its turn, which is handed the run's record.
    `precedes` names the stages a prompt's stage comes before, among those: its
    turn ends before the run is made, so a suite it leaves red is met by the
    stage named there rather than by itself. Both are positions a definition
    puts a prompt in, which is why neither is read off a name.
    """

    judges: bool
    precedes: tuple[str, ...]


class Run(NamedTuple):
    """One definition's fresh-clone run, as the rules read it: the stages it is
    made for, and the prompts of the stages whose turns end before it."""

    definition: str
    judged_by: tuple[str, ...]
    before: tuple[str, ...]


def runs(definitions: dict[str, dict]) -> list[Run]:
    """Every definition declaring the fresh-clone run, with its positions.

    A definition declaring none is absent: no red run lands anywhere in it, so
    no rule about one holds its prompts.
    """
    found = []
    for name, definition in sorted(definitions.items()):
        stages = definition.get("stages", [])
        made_for = [index for index, stage in enumerate(stages)
                    if declares(stage, CLEAN_CLONE)]
        if not made_for:
            continue
        found.append(Run(
            name,
            tuple(stages[index]["name"] for index in made_for),
            tuple(dict.fromkeys(stage["prompt"]
                                for stage in stages[:made_for[0]]
                                if "prompt" in stage))))
    return found


def roles(definitions: dict[str, dict]) -> dict[str, Role]:
    """Prompt filename -> the positions the shipped definitions give it.

    A prompt shared by more than one definition holds a position if any of them
    puts it in that position. Every prompt a stage names is present, in no
    position where it holds none, because the first and last rules read them
    all.
    """
    held: dict[str, Role] = {}
    for definition in definitions.values():
        stages = definition.get("stages", [])
        made_for = [index for index, stage in enumerate(stages)
                    if declares(stage, CLEAN_CLONE)]
        for index, stage in enumerate(stages):
            if "prompt" not in stage:
                continue
            judges = index in made_for
            precedes = tuple(stages[later]["name"] for later in made_for
                             if index < later)
            was = held.get(stage["prompt"], Role(False, ()))
            held[stage["prompt"]] = Role(
                was.judges or judges,
                tuple(dict.fromkeys(was.precedes + precedes)))
    return held


def read_prompts(prompts_dir: Path, held: dict[str, Role]) -> dict[str, str]:
    return {prompt: conftest.prompt_as_given(prompts_dir / prompt)
            for prompt in sorted(held)}


def sentences(text: str) -> list[str]:
    """The text as sentences, each with its line wrapping collapsed.

    Sentence-wise rather than file-wise so that a red suite mentioned in one
    paragraph and a stage running again in place mentioned in another are not
    read as one claim about the two together.
    """
    flat = re.sub(r"\s+", " ", text)
    return [part.strip() for part in re.split(r"(?<=\.)\s+", flat) if part.strip()]


def paragraphs(text: str) -> list[str]:
    """The text as passages: each blank-line-separated block, wrapping collapsed.

    The same shape as `sentences` because it answers the same kind of question
    at a different width — a rule that asks a passage asks what one paragraph
    says, rather than what the file contains somewhere.
    """
    blocks = [re.sub(r"\s+", " ", block).strip()
              for block in re.split(r"\n\s*\n", text)]
    return [block for block in blocks if block]


#: The two halves of a passage-wise report, and what separates them. A report
#: names what the judged paragraph does not carry and then quotes the paragraph,
#: so the quote necessarily contains every claim that paragraph *does* meet.
#: "This claim is not reported against it" is therefore a statement about the
#: half before the quote, which `unmet_half` is how a control takes.
JUDGED = " — the paragraph judged was: "


def unmet_half(problem: str) -> str:
    """What a report says is missing, without the paragraph it quotes after."""
    return problem.split(JUDGED)[0]


def closest_passage(text: str, claims, met) -> tuple[str, list]:
    """The paragraph meeting the most claims, and the claims it does not meet.

    `met(passage, claim)` decides one claim against one passage, so a rule keeps
    its own idea of what satisfies a claim and shares only the search. Ties go
    to the earlier paragraph, so a report is the same on every run; a text with
    no paragraph at all answers with the empty passage, which meets nothing and
    is reported rather than passed over.
    """
    judged: str | None = None
    unmet = list(claims)
    for passage in paragraphs(text):
        missing = [claim for claim in claims if not met(passage, claim)]
        if judged is None or len(missing) < len(unmet):
            judged, unmet = passage, missing
    return judged or "", unmet


# --------------------------------------------------------------------------
# Rule one: no prompt says a red suite returns a stage to itself
# --------------------------------------------------------------------------

#: Affirmative ways of saying a stage runs again where it stands. Matched only
#: beside a red suite: on its own, every one of these is the true sentence about
#: a stage that failed mechanically, which several prompts carry.
IN_PLACE = (
    "back in place",
    "again in place",
    "on the same attempt",
    "re-invoked",
    "brings this stage back",
    "brings that stage back",
    "returns to this stage",
)

#: A sentence that denies the behaviour is describing it correctly. The limit is
#: deliberate and narrow: it costs a sentence that both negates and asserts,
#: which no prompt has reason to be, and it buys a rule that does not report the
#: sentence saying the thing does not happen.
DENIES = re.compile(r"\b(?:not|never|no longer|rather than)\b")


def a_red_suite_returning_a_stage_to_itself(
        prompts: dict[str, str]) -> list[str]:
    """Every sentence tying a red suite to a stage running again in place."""
    problems = []
    for prompt, text in sorted(prompts.items()):
        for sentence in sentences(text):
            if "suite" not in sentence or not re.search(r"\bred\b", sentence):
                continue
            if DENIES.search(sentence):
                continue
            said = [phrase for phrase in IN_PLACE if phrase in sentence]
            if said:
                problems.append(
                    f"{SELF_ROUTED}: {prompt} says a red suite returns the "
                    f"stage to itself — {said[0]!r} in: {sentence}")
    return problems


# --------------------------------------------------------------------------
# Rule two: a judging prompt says what a non-zero suite exit means
# --------------------------------------------------------------------------

#: The substance the paragraph must carry, one entry per thing it has to say.
#: Phrases rather than a whole paragraph, because the prompts holding it are
#: free to describe the run itself in their own words — what it was made over,
#: or which earlier run it reused — and no one wording of that is the rule.
FAILING_VERDICT = (
    "non-zero exit code",
    "failing verdict",
    "not a finding",
    "the verdict is failed",
    "a retry is recommended",
    "routing table",
)


def a_judging_prompt_not_stating_the_failing_verdict(
        prompts: dict[str, str], held: dict[str, Role]) -> list[str]:
    """Every judging prompt with no one paragraph carrying the whole rule.

    Decided over a passage: a prompt satisfies this when some single paragraph
    of it carries every phrase, so phrases scattered through prose about other
    things do not answer for the paragraph they were meant to be in.
    """
    problems = []
    for prompt, role in sorted(held.items()):
        if not role.judges:
            continue
        judged, missing = closest_passage(
            prompts[prompt], FAILING_VERDICT,
            lambda passage, phrase: phrase in passage)
        if missing:
            problems.append(
                f"{UNSTATED}: {prompt} is handed a fresh-clone run that may "
                f"come back red and no one paragraph of it says what a non-zero exit "
                f"means — missing "
                f"{', '.join(repr(phrase) for phrase in missing)}"
                f"{JUDGED}{judged}")
    return problems


# --------------------------------------------------------------------------
# Rule three: the stages before the run are told what follows a red one
# --------------------------------------------------------------------------

#: How a prompt speaks of a suite its own stage leaves red. A prompt before the
#: run that says nothing of one is held through its definition instead — some
#: prompt before the run must say it — so this decides only which prompts are
#: also held each on its own.
LEAVES_RED = (
    "a suite you leave red",
    "a red suite does not bring this stage back",
)


def speaks_of_a_suite_it_leaves_red(text: str) -> bool:
    flat = re.sub(r"\s+", " ", text).lower()
    return any(phrasing in flat for phrasing in LEAVES_RED)


def what_follows_a_red_suite(judged_by) -> tuple:
    """What a prompt before the run has to say about a suite it leaves red, as
    claims: a label, and the phrasings any one of which satisfies it. The label
    is what a failure reports, so a prompt held to this may say the thing in its
    own vocabulary — the shipped prompts here describe the same hand-off from
    opposite ends, one as a turn that is not repeated and one as a suite that
    is not handed back, and neither wording is the rule.

    The claims divide into where the failure goes — to the stage the run is
    made for, named as the definition names it, and not back to this one — and
    what it costs, which is everything after those. A prompt stating only where
    it goes leaves its agent believing a red suite is free, which is the
    exposure this rule exists for.
    """
    names = [name.lower() for name in judged_by]
    return (
        ("the failure is handed to the stage the run is made for", tuple(
            f"{verb} to the {name}" for name in names
            for verb in ("hands the failure", "hands it", "handed"))),
        *CARRY_FORWARD_COST,
    )


#: The claims after the hand-off, which name no stage.
CARRY_FORWARD_COST = (
    ("the turn is not handed back to repair it", (
        "not handed back",
        "is not repeated on this attempt",
        "does not bring this stage back",
        "does not hand the turn back",
        "is not brought back",
    )),
    ("the verdict is a failed one", (
        "a failed verdict",
        "the verdict is failed",
        "a failing verdict",
    )),
    ("a retry is recommended", (
        "a recommended retry",
        "a retry is recommended",
        "recommends a retry",
    )),
    ("the attempt is archived", (
        "an archived attempt",
        "the attempt archived",
        "the attempt is archived",
    )),
    ("the retry is recorded in the run's history", (
        "retry history",
        "retry-history",
    )),
)


def _met(passage: str, claim) -> bool:
    lowered = passage.lower()
    return any(phrasing in lowered for phrasing in claim[1])


def stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts: dict[str, str], definitions: dict[str, dict]) -> list[str]:
    """Every definition, and every prompt before its run, leaving a stage
    unaware of where a suite it leaves red goes and what that costs.

    Keyed on the declaration rather than on a prompt: in each definition
    declaring the fresh-clone run, some prompt of a stage before it must carry
    the paragraph, and each of those prompts that speaks of a suite its stage
    leaves red must carry the whole of it. So a third workflow declaring the
    run is held to this on arrival, and a definition whose prompts lose the
    paragraph is reported however many prompts precede its run.

    Decided over a passage, for the reason the judging rule is: a claim met by a
    sentence about something else — an out-of-confinement edit handed on as
    evidence — is not this prompt saying what follows a red suite.
    """
    problems: list[str] = []
    for run in runs(definitions):
        claims = what_follows_a_red_suite(run.judged_by)
        speaking = [prompt for prompt in run.before
                    if speaks_of_a_suite_it_leaves_red(prompts[prompt])]
        for prompt in speaking:
            judged, missing = closest_passage(prompts[prompt], claims, _met)
            if missing:
                problems.append(
                    f"{SILENT}: {prompt} speaks of a suite its stage leaves "
                    f"red before the run {run.definition} makes for "
                    f"{', '.join(run.judged_by)} and no one paragraph of it "
                    f"says what follows — unmet: "
                    f"{'; '.join(claim for claim, _ in missing)}"
                    f"{JUDGED}{judged}")
        if speaking or not run.before:
            continue
        closest: tuple[str, str, list] = ("", "", list(claims))
        for prompt in run.before:
            judged, missing = closest_passage(prompts[prompt], claims, _met)
            if not closest[0] or len(missing) < len(closest[2]):
                closest = (prompt, judged, missing)
        prompt, judged, missing = closest
        if missing:
            problems.append(
                f"{SILENT}: no prompt before the run {run.definition} makes "
                f"for {', '.join(run.judged_by)} ({', '.join(run.before)}) "
                f"says what follows a suite its stage leaves red; closest is "
                f"{prompt} — unmet: "
                f"{'; '.join(claim for claim, _ in missing)}"
                f"{JUDGED}{judged}")
    return list(dict.fromkeys(problems))


# --------------------------------------------------------------------------
# Rule four: the self-route injection slots agree
# --------------------------------------------------------------------------


def slot_wording(text: str) -> str | None:
    """The paragraph introducing the self-route slot, wrapping collapsed.

    None when the prompt carries no slot, which is not a fault: a stage with no
    budget to run again in place has nothing to be handed.
    """
    lines = text.splitlines()
    index = next((i for i, line in enumerate(lines) if SLOT in line), None)
    if index is None:
        return None
    paragraph: list[str] = []
    for line in reversed(lines[:index]):
        if not line.strip():
            break
        paragraph.append(line.strip())
    return re.sub(r"\s+", " ", " ".join(reversed(paragraph)))


def slots_that_disagree(prompts: dict[str, str]) -> list[str]:
    """Every slot wording that is not the one most of the prompts carry."""
    wordings = {prompt: slot_wording(text)
                for prompt, text in sorted(prompts.items())}
    carried = {prompt: wording for prompt, wording in wordings.items()
               if wording is not None}
    if len(carried) < 2:
        return []

    counted: dict[str, int] = {}
    for wording in carried.values():
        counted[wording] = counted.get(wording, 0) + 1
    agreed = max(counted, key=lambda wording: (counted[wording], wording))

    return [f"{DIVERGED}: {prompt} introduces the injected self-route record "
            f"in wording no other prompt carries: {wording}"
            for prompt, wording in carried.items() if wording != agreed]


def kinds(problems: list[str]) -> list[str]:
    return [problem.split(":", 1)[0] for problem in problems]


# --------------------------------------------------------------------------
# What this repository ships
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def definitions() -> dict[str, dict]:
    names = harness_config.workflow_names(REPO_ROOT)
    assert names, "this repository ships no workflow definition to read"
    return {name: json.loads(
        (WORKFLOWS / f"{name}.json").read_text(encoding="utf-8"))
        for name in names}


@pytest.fixture(scope="module")
def held(definitions) -> dict[str, Role]:
    positions = roles(definitions)
    assert any(role.judges for role in positions.values()), \
        "no shipped stage declares the fresh-clone run before its turn, so " \
        "the judging rule would hold nothing"
    assert any(run.before for run in runs(definitions)), \
        "no shipped stage comes before a fresh-clone run, so the rule about " \
        "the stages before it would hold nothing"
    return positions


@pytest.fixture(scope="module")
def shipped(held) -> dict[str, str]:
    texts = read_prompts(PROMPTS, held)
    assert all(text.strip() for text in texts.values()), \
        "a shipped prompt is empty, so every rule would pass over it unread"
    assert len([text for text in texts.values()
                if slot_wording(text) is not None]) > 1, \
        "fewer than two shipped prompts carry the self-route slot, so there " \
        "is nothing for the slots to disagree with"
    return texts


def test_no_shipped_prompt_says_a_red_suite_returns_that_stage_to_itself(
    shipped,
):
    assert a_red_suite_returning_a_stage_to_itself(shipped) == []


def test_every_shipped_judging_prompt_says_what_a_non_zero_suite_exit_means(
    shipped, held,
):
    assert a_judging_prompt_not_stating_the_failing_verdict(shipped, held) == []


def test_the_shipped_stages_before_each_run_are_told_what_follows_a_red_suite(
    shipped, definitions,
):
    assert stages_before_the_run_not_told_what_follows_a_red_suite(
        shipped, definitions) == []


def test_the_shipped_self_route_slots_agree_with_one_another(shipped):
    assert slots_that_disagree(shipped) == []


# --------------------------------------------------------------------------
# The controls
#
# Each builds a prompts directory and a set of definitions under a temporary
# directory and puts them to exactly the functions above. The shipped tree is
# never edited to make a control.
# --------------------------------------------------------------------------

def built_workflow(prefix: str, *before: str) -> dict:
    """A constructed definition: the stages `before` write, and the stage after
    them judges, declaring the fresh-clone run before its turn and a routing
    table back to the first of them. The names are the fixture's own, and the
    rules derive from them exactly as they derive from the shipped ones."""
    stages = [{"name": f"{prefix}-{name}", "prompt": f"{prefix}-{name}.md"}
              for name in before]
    stages.append({"name": f"{prefix}-judge", "prompt": f"{prefix}-judge.md",
                   CLEAN_CLONE: {"result": "a-suite-record.json"},
                   "on_failure": {ROUTING: {"a-category": {
                       "stage": stages[0]["name"],
                       "when": "the work is wrong"}}}})
    return {"stages": stages}


#: A constructed pair of definitions, one stage before each run.
def built_definitions() -> dict[str, dict]:
    return {"alpha-workflow": built_workflow("alpha", "writer"),
            "beta-workflow": built_workflow("beta", "writer")}


def judge_of(definitions: dict[str, dict], name: str) -> str:
    """The stage a definition's run is made for, read off it as the rules
    read it, so no control types a stage name of its own."""
    (run,) = [run for run in runs(definitions) if run.definition == name]
    (judge,) = run.judged_by
    return judge


#: A slot paragraph a prompt may carry, and the failing-verdict paragraph a
#: judging prompt must. Written in the fixture's own words rather than copied
#: out of a shipped prompt, so that these controls say what the rules accept
#: rather than what one file happens to contain.
BUILT_SLOT = ("Self-route result — present only when this stage is running "
              "again in place\nafter failing mechanically:\n" + SLOT + "\n")

BUILT_VERDICT = (
    "A non-zero exit code in that record is a failing verdict and not a "
    "finding,\nso the verdict is failed, a retry is recommended, and the "
    "retry target is\nthe category the injected routing table gives to the "
    "defect you judge\ncaused it.\n")

#: The paragraph the stages before a run must be told: where a suite one of
#: them leaves red goes, and what it costs. Written in the fixture's own words
#: for the same reason as the two above, and naming the stage the run is made
#: for, which the rule reads off the definition.
def built_carry_forward(judge: str) -> str:
    return (f"A suite you leave red is not handed back to you: the coordinator\n"
            f"hands the failure to the {judge} before its turn, and this turn\n"
            f"is not repeated on this attempt to repair it. What follows is a\n"
            f"failed verdict and a recommended retry, costing the run an\n"
            f"archived attempt and an entry in its retry history.\n")


#: The same paragraph with its cost removed: where the failure goes, and no more.
def built_without_the_cost(judge: str) -> str:
    return (f"A suite you leave red is not handed back to you: the coordinator\n"
            f"hands the failure to the {judge} before its turn, and this turn\n"
            f"is not repeated on this attempt to repair it.\n")


#: And the cost on its own. The one above and this one carry between them
#: every claim the rule holds, so putting the two in separate paragraphs is a
#: prompt that says all of it and satisfies none of it.
BUILT_ONLY_THE_COST = (
    "A suite you leave red costs the run a failed verdict and a recommended\n"
    "retry, an archived attempt and an entry in its retry history.\n")

#: The first sentence of the failing-verdict paragraph, and the rest of it. Same
#: purpose for the judging rule as the pair above serves for the rule about the
#: stages before the run.
BUILT_VERDICT_OPENING = (
    "A non-zero exit code in that record is a failing verdict and not a "
    "finding.\n")

BUILT_VERDICT_REMAINDER = (
    "So the verdict is failed, a retry is recommended, and the retry target "
    "is\nthe category the injected routing table gives to the defect you "
    "judge\ncaused it.\n")

#: Prose about something else that happens to carry an accepted phrasing. The
#: sentence is about an edit the revert check undoes and says nothing about a
#: suite, which is the shape of the defect this reading closes: read file-wise,
#: it answers the claim that the failure is handed to the judging stage.
def built_unrelated_hand_off_phrasing(judge: str) -> str:
    return (f"Your own version of an edit made outside the paths this stage\n"
            f"owns is kept in the run directory as evidence, and handed to the\n"
            f"{judge} with the record of its revert.\n")

#: The same shape for the judging rule: two FAILING_VERDICT phrases, in two
#: paragraphs about other things, neither of which says what a non-zero exit
#: means.
BUILT_UNRELATED_VERDICT_PHRASES = (
    "A finding can be correct and still be too small to fail a run, so "
    "recording\none is not a finding you must route on.\n"
    "\n"
    "The injected routing table is what a retry target is read off, for any "
    "defect\nyou judge caused a failure.\n")


def built_prompts(tmp_path: Path, texts: dict[str, str]) -> Path:
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for name, text in texts.items():
        (prompts / name).write_text(text, encoding="utf-8")
    return prompts


def arrangement(tmp_path: Path, definitions: dict | None = None,
                **overrides: str):
    """A whole arrangement the rules accept, with named prompts replaced.

    Returns the prompt texts and the derived roles, read back off the built
    definitions and the built directory by exactly the code the shipped
    assertions use — so a control differs from the shipped arrangement in what
    the prompts say and in nothing else.
    """
    held = roles(definitions or built_definitions())
    texts = {}
    for prompt, role in held.items():
        told = built_carry_forward(role.precedes[0]) if role.precedes else ""
        body = (f"A template.\n\n{BUILT_VERDICT if role.judges else ''}\n"
                f"{told}\n{BUILT_SLOT}")
        texts[prompt] = overrides.get(prompt.removesuffix(".md").replace("-", "_"),
                                      body)
    return read_prompts(built_prompts(tmp_path, texts), held), held


# -- rule one ---------------------------------------------------------------


#: The two superseded wordings this story removed, written out here rather than
#: read out of the commit graph: history is not the subject of this module, and
#: a sentence constructed in the test asserts the same thing with nothing under
#: it that a rebase or a squash could move.
SUPERSEDED_PARAGRAPH = (
    "A red suite brings this stage back in place, on the same attempt, with "
    "the\ncoordinator's record of the run and the path to that run's whole "
    "output\ninjected below. Read the output file rather than reaching for the "
    "suite\nyourself; repair what failed, record what you wrote, and end the "
    "turn.\n")

SUPERSEDED_SLOT = (
    "Self-route result — present only when this stage is running again in "
    "place\nafter failing mechanically, or after the suite the coordinator ran "
    "in your\ntree came back red:\n" + SLOT + "\n")


def test_a_prompt_saying_a_red_suite_hands_the_turn_back_is_reported(tmp_path):
    prompts, _ = arrangement(
        tmp_path,
        alpha_writer=f"A template.\n\n{SUPERSEDED_PARAGRAPH}\n{BUILT_SLOT}")
    problems = a_red_suite_returning_a_stage_to_itself(prompts)

    assert kinds(problems) == [SELF_ROUTED]
    assert "alpha-writer.md" in problems[0]


def test_a_slot_offered_over_a_red_suite_is_reported(tmp_path):
    """The other superseded wording: not a paragraph about the turn but a slot
    promising the record a red suite no longer produces."""
    prompts, _ = arrangement(
        tmp_path, alpha_writer=f"A template.\n\n{SUPERSEDED_SLOT}")
    problems = a_red_suite_returning_a_stage_to_itself(prompts)

    assert kinds(problems) == [SELF_ROUTED]
    assert "alpha-writer.md" in problems[0]


# -- rule two ---------------------------------------------------------------


def test_a_judging_prompt_without_the_failing_verdict_rule_is_reported(
    tmp_path,
):
    """The exposure this story closed: a stage that judges a run whose suite
    may come back red, whose prompt says nothing about what a non-zero exit
    means, so its agent is entitled to record the failures as findings on a
    passing verdict and the run stops at the end-of-run refusal."""
    prompts, held = arrangement(
        tmp_path, beta_judge=f"A template.\n\n{BUILT_SLOT}")
    problems = a_judging_prompt_not_stating_the_failing_verdict(prompts, held)

    assert kinds(problems) == [UNSTATED]
    assert "beta-judge.md" in problems[0]


def test_a_judging_prompt_stating_only_half_the_rule_is_reported(tmp_path):
    """Half is not the rule: a prompt calling a non-zero exit a failing verdict
    and saying nothing about the retry leaves the agent to invent a route."""
    half = ("A non-zero exit code in that record is a failing verdict and not "
            "a finding.\n")
    prompts, held = arrangement(
        tmp_path, beta_judge=f"A template.\n\n{half}\n{BUILT_SLOT}")
    problems = a_judging_prompt_not_stating_the_failing_verdict(prompts, held)

    assert kinds(problems) == [UNSTATED]
    assert "the verdict is failed" in problems[0]
    assert "a retry is recommended" in problems[0]


def test_a_judging_prompt_meeting_phrases_in_unrelated_prose_is_reported(
    tmp_path,
):
    """The defect the passage-wise reading closes, for this rule.

    The prompt carries no failing-verdict paragraph at all. What it carries is
    two of the rule's phrases in prose about other things — a paragraph about a
    finding too small to fail a run, and a paragraph about where a retry target
    is read off — neither of which says what a non-zero suite exit means. Read
    over the file those two phrases are found and are not reported missing;
    read over a passage the paragraph that came closest is weighed on its own,
    so `'routing table'`, which lives in a different paragraph, is reported
    against it.

    The phrase the judged paragraph *does* carry is not reported against it,
    which is the other half of the report being about one passage.
    """
    prompts, held = arrangement(
        tmp_path,
        beta_judge=(f"A template.\n\n{BUILT_UNRELATED_VERDICT_PHRASES}\n"
                    f"{BUILT_SLOT}"))
    problems = a_judging_prompt_not_stating_the_failing_verdict(prompts, held)

    assert kinds(problems) == [UNSTATED]
    assert "beta-judge.md" in problems[0]
    assert "'routing table'" in unmet_half(problems[0])
    assert "'not a finding'" not in unmet_half(problems[0])
    # And the report quotes the paragraph it weighed, so a reader sees which
    # passage was judged rather than only what is absent from it.
    assert problems[0].split(JUDGED)[1] == paragraphs(
        BUILT_UNRELATED_VERDICT_PHRASES)[0]


def test_a_judging_prompt_splitting_the_rule_across_paragraphs_is_reported(
    tmp_path,
):
    """What the passage-wise reading costs, asserted rather than discovered.

    Every phrase the rule holds is in this prompt, and no single paragraph
    carries them all — so the prompt is reported, and the remedy is to put them
    in one paragraph. The two halves meet three phrases each, so the tie is
    broken by document order and the opening paragraph is the one judged.
    """
    split = f"{BUILT_VERDICT_OPENING}\n{BUILT_VERDICT_REMAINDER}"
    prompts, held = arrangement(
        tmp_path, beta_judge=f"A template.\n\n{split}\n{BUILT_SLOT}")
    problems = a_judging_prompt_not_stating_the_failing_verdict(prompts, held)

    # Nothing is absent from the file: this is a claim about where they are.
    flat = re.sub(r"\s+", " ", prompts["beta-judge.md"])
    assert all(phrase in flat for phrase in FAILING_VERDICT)

    assert kinds(problems) == [UNSTATED]
    assert problems[0].split(JUDGED)[1] == paragraphs(BUILT_VERDICT_OPENING)[0]
    assert "'a retry is recommended'" in unmet_half(problems[0])
    assert "'routing table'" in unmet_half(problems[0])
    assert "'not a finding'" not in unmet_half(problems[0])


# -- rule three -------------------------------------------------------------


#: The labels the rule reports, read off its own claims rather than retyped.
HANDED_ON, NOT_HANDED_BACK, FAILED_VERDICT, RETRY, ARCHIVED, HISTORY = (
    claim for claim, _ in what_follows_a_red_suite(("any-stage",)))


def test_a_run_whose_earlier_prompts_are_silent_about_a_red_suite_is_reported(
    tmp_path,
):
    """The exposure this rule closes: the stages before a fresh-clone run,
    whose prompts say nothing about a red one, so an agent leaving the suite
    red has no reason to believe that costs anything or to know which stage
    meets it."""
    prompts, _ = arrangement(
        tmp_path, alpha_writer=f"A template.\n\n{BUILT_SLOT}")
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, built_definitions())

    assert kinds(problems) == [SILENT]
    assert "alpha-workflow" in problems[0]
    assert "alpha-writer.md" in problems[0]
    for claim, _ in what_follows_a_red_suite(
            (judge_of(built_definitions(), "alpha-workflow"),)):
        assert claim in problems[0], claim


def test_a_prompt_before_the_run_stating_where_but_not_what_it_costs_is_reported(
    tmp_path,
):
    """Where the failure goes is not the whole rule. A prompt saying the
    failure is handed to the judging stage and the turn is not handed back,
    and nothing about the verdict, the retry or the archived attempt, is
    reported — and the report names the claims it does not meet rather than a
    phrase it does not contain, so the prompt is free to meet them in its own
    words."""
    judge = judge_of(built_definitions(), "alpha-workflow")
    prompts, _ = arrangement(
        tmp_path, alpha_writer=(f"A template.\n\n{built_without_the_cost(judge)}"
                                f"\n{BUILT_SLOT}"))
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, built_definitions())

    assert kinds(problems) == [SILENT]
    assert "alpha-writer.md" in problems[0]
    assert FAILED_VERDICT in unmet_half(problems[0])
    assert RETRY in unmet_half(problems[0])
    assert ARCHIVED in unmet_half(problems[0])
    # And the claims the judged paragraph does meet are not reported against
    # it. The report quotes that paragraph, so this is a statement about the
    # half of the report before the quote — the quote carries what it meets by
    # definition, which is why it is there.
    assert HANDED_ON not in unmet_half(problems[0])
    assert NOT_HANDED_BACK not in unmet_half(problems[0])
    assert problems[0].split(JUDGED)[1] == paragraphs(
        built_without_the_cost(judge))[0]


def test_a_prompt_handing_the_failure_to_a_stage_the_run_is_not_made_for_is_reported(
    tmp_path,
):
    """The hand-off names the stage this definition makes the run for. The
    paragraph is otherwise whole but names the other definition's judging
    stage, so the stage reading it is told the failure goes somewhere it does
    not — and the hand-off is reported unmet."""
    other = judge_of(built_definitions(), "beta-workflow")
    prompts, _ = arrangement(
        tmp_path, alpha_writer=(f"A template.\n\n{built_carry_forward(other)}"
                                f"\n{BUILT_SLOT}"))
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, built_definitions())

    assert kinds(problems) == [SILENT]
    assert "alpha-writer.md" in problems[0]
    assert HANDED_ON in unmet_half(problems[0])
    assert ARCHIVED not in unmet_half(problems[0])


def test_a_second_prompt_before_the_run_speaking_of_a_red_suite_in_part_is_reported(
    tmp_path,
):
    """Some prompt before the run carrying the paragraph does not answer for
    another that speaks of a suite its own stage leaves red and says only part
    of it: each prompt that speaks of one is held on its own."""
    definitions = {**built_definitions(),
                   "gamma-workflow": built_workflow("gamma", "planner",
                                                    "writer")}
    judge = judge_of(definitions, "gamma-workflow")
    prompts, _ = arrangement(
        tmp_path, definitions,
        gamma_planner=(f"A template.\n\n{built_without_the_cost(judge)}\n"
                       f"{BUILT_SLOT}"))
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, definitions)

    # The other prompt before that run carries the whole paragraph.
    assert speaks_of_a_suite_it_leaves_red(prompts["gamma-writer.md"])
    assert kinds(problems) == [SILENT]
    assert "gamma-planner.md" in problems[0]
    assert "gamma-writer.md" not in problems[0]
    assert FAILED_VERDICT in unmet_half(problems[0])


def test_a_prompt_before_the_run_meeting_a_claim_in_unrelated_prose_is_reported(
    tmp_path,
):
    """The defect the passage-wise reading closes, for this rule.

    This prompt has no paragraph saying where a red suite goes. It says what
    such a suite costs in one paragraph, and elsewhere — in prose about an edit
    made outside the paths a stage owns, which mentions no suite at all — it
    happens to use an accepted phrasing of the claim that the failure is
    handed to the judging stage.

    Read over the file, that stray sentence answers the claim and the report
    never mentions it, so deleting the paragraph a prompt is supposed to carry
    is reported one claim more quietly than it should be. Read over a passage,
    the claim is reported against the paragraph that came closest, which is the
    paragraph that does not make it.
    """
    judge = judge_of(built_definitions(), "alpha-workflow")
    stray = built_unrelated_hand_off_phrasing(judge)
    prompts, _ = arrangement(
        tmp_path,
        alpha_writer=(f"A template.\n\n{stray}\n{BUILT_ONLY_THE_COST}\n"
                      f"{BUILT_SLOT}"))
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, built_definitions())

    # The stray sentence does carry an accepted phrasing of the hand-off.
    ((_, hand_off), *_) = what_follows_a_red_suite((judge,))
    assert any(phrasing in paragraphs(stray)[0].lower() for phrasing in hand_off)

    assert kinds(problems) == [SILENT]
    assert "alpha-writer.md" in problems[0]
    assert HANDED_ON in unmet_half(problems[0])
    assert NOT_HANDED_BACK in unmet_half(problems[0])
    # The cost, which the judged paragraph does make, is not reported against it.
    assert ARCHIVED not in unmet_half(problems[0])
    assert problems[0].split(JUDGED)[1] == paragraphs(BUILT_ONLY_THE_COST)[0]


def test_a_prompt_before_the_run_splitting_the_claims_across_paragraphs_is_reported(
    tmp_path,
):
    """What the passage-wise reading costs, asserted rather than discovered.

    Every claim the rule holds is somewhere in this prompt — where the failure
    goes in one paragraph, what it costs in the next — and no single paragraph
    makes them all, so it is reported. The remedy is one paragraph, which is
    what the shipped prompts speaking of a suite their stage leaves red carry.
    """
    judge = judge_of(built_definitions(), "alpha-workflow")
    split = f"{built_without_the_cost(judge)}\n{BUILT_ONLY_THE_COST}"
    prompts, _ = arrangement(
        tmp_path, alpha_writer=f"A template.\n\n{split}\n{BUILT_SLOT}")
    problems = stages_before_the_run_not_told_what_follows_a_red_suite(
        prompts, built_definitions())

    # Nothing is absent from the file: this is a claim about where they are.
    flat = re.sub(r"\s+", " ", prompts["alpha-writer.md"]).lower()
    assert all(any(phrasing in flat for phrasing in phrasings)
               for _, phrasings in what_follows_a_red_suite((judge,)))

    assert kinds(problems) == [SILENT]
    assert HANDED_ON in unmet_half(problems[0])


# -- rule four --------------------------------------------------------------


def test_a_slot_worded_unlike_every_other_is_reported(tmp_path):
    """The defect the third rule exists for: one prompt's slot carrying a fact
    its siblings' do not, which reads as that workflow's own wording until
    something compares them."""
    prompts, _ = arrangement(
        tmp_path,
        beta_writer=f"A template.\n\n{BUILT_VERDICT}\n{SUPERSEDED_SLOT}")
    problems = slots_that_disagree(prompts)

    assert kinds(problems) == [DIVERGED]
    assert "beta-writer.md" in problems[0]
    assert "came back red" in problems[0]
