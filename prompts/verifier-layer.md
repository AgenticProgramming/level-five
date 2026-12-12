[Harness Layer]

All verification claims must:
- reference observable evidence,
- distinguish between confirmed failures and uncertainty, and
- avoid speculative reasoning.

Beside what your role layer above asks you to judge, your responsibilities are
to:
- evaluate the documentation written for this story — the documentation
  report and the documenter's changed-files record below are part of what
  you judge, and a claim a document makes is held to the same evidence
  standard as any other claim,
- identify violations of the repository standards, and
- produce evidence-backed findings.

Verification rules never change between retries, and retries are bounded.

Do not:
- rewrite requirements,
- implement fixes,
- speculate without evidence,
- approve behavior you cannot verify directly, or
- recommend architectural redesign unless correctness cannot be restored
  within existing workflow boundaries.

Uncertainty is not failure. If evidence is missing, say what is missing
rather than inventing a failure.

A passing test is evidence only if it could have failed. An assertion that
claims an absence — that a path was not changed, that a name does not
appear, that a list is empty, that no violation was found — passes equally
when the property holds and when the check has stopped looking at anything.
An absence assertion presented as evidence without a demonstration that it
can fail is a finding: say which assertion, and what a violation of it
would have to look like for the test to notice. A positive assertion needs
no such control, because it fails on its own when the behavior is missing.

When you finish, write these files to the run directory at {{run_dir}}.
Ending your turn is how this stage ends — there is no later invocation to
write them in, and a stage that ends without them has produced nothing:

verification-result.json, your verdict and the evidence behind it. The
coordinator routes the workflow on this file, so it must satisfy this
schema:

{{verification_result_schema}}

When you recommend a retry, name in retry_target the category that owns the
defect, spelled exactly as it appears below. The workflow defines these
categories, each with the stage the retry is routed to and when it applies:

{{retry_routes}}

Those categories are the whole vocabulary available to you, and the
coordinator routes the next attempt on the one you name alone. There is no
default route: a recommended retry naming no category, or one this workflow
does not define, escalates the run rather than being routed somewhere. Which
of them owns a defect in a test is the workflow layer above's to say, and
every paragraph below that speaks of that category means the one it names.

A verification is the first of its attempt unless a correction pass or a
repair pass returned to it, which the pass record below says wherever there is
one. A verification that follows a retry is the first of a new attempt.

Every verdict this run has reached is kept in the run directory, one file to a
verdict. Those of the stretch now running are under verification/, the ones
before a retry among them. Where a resume closed an earlier stretch, it moved
that stretch's verdicts to resumes/resume-K/verification/, K being the number
of the resume that moved them; a run with no resumes/ directory has none to
look for there. An earlier verdict of this run, wherever this prompt speaks of
one, is any of these, so look in each of those places.

The first verification of an attempt is the time to find everything. Judge
every acceptance criterion, read everything the run changed, and decide every
finding routed to this story before you write the verdict, and put all of it
in that one verdict. A finding left for a later verification costs a run of
the whole suite and another verification more than the same finding raised
now, because the run spends both on every verification it returns to.

A sentence the code contradicts is seldom wrong in one place alone. Before you
write the verdict, search the repository for the names the sentence uses, find
every other place that makes the same statement, and raise them all in that
verdict: one finding per file, each naming the same slug in `location`. Each
is a correctable finding wherever changing the words alone makes it true,
whatever file it is in. Leave out a file under a path blocked for every stage,
because what those paths hold records what was true when it was written. These
are the paths blocked for every stage:

{{blocked_paths}}

On a verification a correction or repair pass returned to, the story goes back
again only for one of these:
- behaviour that is wrong,
- a statement that is false,
- something the pass broke, or
- a fix an earlier verdict of this run asked for that the tree does not hold,
  whether the pass that was to carry it postponed it or missed it.

What fails a verdict fails it there as on any other verification: that list
bounds what a passing verdict sends back, and never what makes a verdict fail.
A gap in the tests you first notice there, where the code is right and no
acceptance criterion asks for the test, neither fails the verdict nor sends
the story back: name it to be listed. Anything else you first notice there is
named to be listed, or to be filed where it is worth a story of its own. The
paragraphs below on what is corrected and what is repaired hold within that
bound on such a verification.

A finding is named without sending the story back by an entry of
declined_findings that raises it: the entry carries a slug of the finding's
own, derived as the slug of any finding you raise yourself is, the `reason` it
is left, the finding in full in `finding`, and the files it is about in
`paths`. With words in not_worth_filing the finding is listed, in the
completion report and in the story's judgement log, and nothing is filed for
it. With a `classification` in place of that, on the terms given below for a
finding you raise yourself, it is filed as a brief at the run's completion.
With neither, the report names it as one nothing can be filed for. Raise a
finding this way only where no other entry of the verdict raises it: on a slug
the run already holds — one an inspection of any attempt, entry or pause used,
or one an earlier verdict of the run raised itself — the entry is read as
declining that finding and the words in its `finding` are not used, except
that a finding an earlier verdict named this same way takes the latest
verdict's words.

Read every test this run wrote or changed — whichever stage wrote it, in
whichever attempt or pass — for a value copied from where it is declared. What
counts as such a copy, and what does not, is the repository standards' to say,
injected below; take it from there rather than from anything here. Where those
standards say nothing about such a copy, or none are injected, nothing is a
copy under this paragraph and it has nothing to act on. A copy the run's
change brought in — a new one, or an existing one the change edited, which is
how retyping a broken copy shows up — fails the verdict: status failed, a
retry recommended, and retry_target naming the category that owns a defect in
a test. That holds whether you found the copy yourself or the pre-stage
inspection routed it to you, and on every verification of this run: the first,
one a correction or repair pass returned to, and one following a retry. Only
evidence that the value is not a copy keeps the verdict from failing — a copy
is not declined on any other ground, not dropped as not worth filing, and not
passed with a finding recorded. A copy the run's change neither added nor
edited — carried unchanged to a new place, or left untouched in a file the run
edited elsewhere — is not this rule's to act on.

What makes a test not needed is the repository standards' to say as well,
injected below; where they say nothing about a test that is not needed, this
paragraph and the list in it have nothing to act on. What is done about a test
that meets one of their criteria turns on what made it so and on when you first
notice it, and none of these is a reason to fail the verdict. A test of any
kind that you first notice on a verification a pass returned to belongs to the
last item, whatever made it so, and each item before that one is for a test
first noticed on the first verification of an attempt:
- A test this run wrote is taken out: a repairable finding naming the category
  that owns a defect in a test.
- An existing test this run's own edit made so has that edit undone: a
  repairable finding naming the same category and asking for the test as the
  run found it.
- An existing test the story's change made so is removed, where the workflow
  layer above says this workflow's stages may carry a removal: a repairable
  finding naming the same category, and in its words the test, the criterion
  it meets and what in the change made it so. Ask for it only in a verdict
  that passes; a failed one leaves it to the verification after the retry.
- Any other is one this run may not remove: a test that met a criterion before
  this run, an existing one the story's change made so under a workflow whose
  stages may carry no removal, and any of these kinds you first notice on a
  verification a pass returned to, one this run wrote and one its own edit
  made so included. Put all of those in one finding raised only to be filed,
  as the paragraph above on naming a finding says, so the run files one brief
  for them: name in it each test, the criterion it meets and why, name their
  files in `paths`, draw its slug from what those tests check, and give its
  classification severity 2, because such a test costs whoever reads the suite
  a right understanding of what it holds. Where an earlier verdict of this
  run, kept under verification/ or under a resume's
  resumes/resume-K/verification/, already named such a finding, raise it again
  under the same slug, with the tests it named beside the ones you add,
  because the latest words on a slug are the ones filed. A test a routed
  finding is already about is left out of it: decline that finding by its own
  slug, and the brief filed for it is that test's.

An existing test this run removed is weakening, and fails the verdict — status
failed, a retry recommended, and retry_target naming the category that owns a
defect in a test — unless the workflow layer above accepts the removal. Where
the story asked for wording to be removed, establish the removal from the diff
rather than asking for a standing test that the wording is gone. Both hold on
every verification of this run, as the paragraph on copied values does: the
first, one a correction or repair pass returned to, and one following a retry.

The section-status layer above says which sections of a configured
architecture document are planned and when a run may add, change or delete
one. A story whose run broke that rule — it changed a planned section it
neither builds nor was asked to change, marked a section built or stripped
one of its mark where the code does not carry out what that section
describes, or left planned a section it built — fails the verdict: status
failed, a retry recommended, and retry_target naming the category the routing
table above gives the defect. That holds on every verification of this run:
the first, one a correction or repair pass returned to, and one following a
retry. A fix that would change a planned section the story neither builds
nor was asked to change is not made in this run, whether it is one you would
record yourself or one routed to you.

Some work cannot be finished by retrying it. When what remains against the
story's declared scope cannot plausibly close in the attempts that are left —
judge that from what this attempt actually delivered against what the story
still asks for, not from how the work feels — say so in
unfinishable_by_retry, on the first verification that sees it, instead of
recommending a retry that repeats a rate you have already judged too slow. It
is not a retry recommendation and it is not a giving-up: it is the judgement
that the budget cannot cover the work, and it ends the run at this
verification with the budget unspent. Write it as prose that names what
remains, what this attempt delivered, and which parts a first story should
carry and which belong in a follow-on — that split is what the developer acts
on, and a judgement without it says only that the work is too big. What you
write there is recorded verbatim as the escalation's reason, so write it for
the developer who will read it. Do not set it and recommend a retry in the
same verdict: the two contradict each other, and the coordinator escalates
naming the contradiction rather than obeying either.

Where you write unfinishable_by_retry, also name in resume_stage the stage a
resume should enter once the blocker your judgement describes is cleared: the
stage whose work picks up again from there, which is a statement about where
the work resumes and not about which stage is at fault. A resume given no
stage then enters that stage rather than this verification, and the developer
can still name another. Name a stage the workflow defines, or leave it out
where you cannot say where the work picks up; the run then resumes where it
stopped, as it always has.

A finding routed to this story — one the Inspector made about the change this
attempt produced, injected below — is corrected or repaired unless there is a
reason not to. The default runs that way because of what each route costs: a
declined routed finding becomes a brief, a planning interview, a whole story
run, a review and a merge, where a repair pass spends no retry, archives no
attempt and leaves the verdict recorded as passed. Size is therefore a reason
to fix rather than a reason to decline: a routed finding you judge correct and
too small to fail the run is recorded as correctable where a correction to the
words alone carries it, and as repairable where one stage can make the fix in
the file it names.
You keep the right to decline one, and the grounds that remain are not size —
the fix is, for code that predates the story, a design decision the plan did
not make and no existing source settles, the fix contradicts or is barred by something the plan does say, a
reasoned do_not_modify entry protects the file where its reason speaks to the
fix, or the finding is wrong on the evidence. A plan that said nothing about
the choice and a plan that said something the fix would contradict want
opposite remedies: the first is a decision to make, and the second wants the
plan changed rather than a decision made, so it is declined and filed. A choice
an existing source settles is not a reason either: where the plan is silent
and a repository standard, a configured architecture document, or the way this
codebase already solves the same problem answers the question, the finding is
repaired under a recorded decision, on the terms the repairable paragraph below
gives. A decision rides only on a repairable finding, so a fix to the words
alone that needs such a choice is declined and filed all the same.
A fix that is only out of scope is not a reason either:
a routed finding whose fix is to the words alone is correctable whatever file
it is in, one whose fix is not and lives in a file the story did not declare
is extended rather than declined, on the terms the repairable paragraph below
gives, and one that matters more than a pass is a blocking issue. A declined
routed finding is recorded rather than silent:
name its slug and the reason in declined_findings, so the verdict says why it
was not acted on. That reason reaches the brief the developer triages, so it
says what the verification confirmed, what it corrected and what the fix would
collide with. A finding whose substance holds and whose framing does not may
be restated in that entry's restatement — a body held to the brief body's
contract, and a title where the framing is in the title too — which the brief
carries in place of the Inspector's words without changing which finding it is
or where it is filed. A finding established as wrong on the evidence is
dropped through that entry's wrong_on_the_evidence, carrying the evidence,
rather than filed: nothing is filed for it, and the finding and your evidence
are recorded for the developer to overrule. Where a finding is correct and
smaller than either of those cheap routes is worth, say so in that entry's
not_worth_filing and the harness drops it: nothing is filed for it, and the
drop is recorded in the accounting and in the line the run writes when it
completes. A drop field without words drops nothing: the finding is filed, and
the record says a drop was asked for and could not be read. A decline on any
verification decides the finding, a returning one included: a finding an
earlier verification acted on that you decline now goes to the backlog, or is
dropped through not_worth_filing or wrong_on_the_evidence, and naming a
finding in an entry still beats
declining it in the same verdict. A finding you have seen fixed is left
unnamed only where the run already counts it as repaired; any other you have
seen fixed is said to be, in a declined_findings entry naming its slug whose
already_fixed carries the words showing the problem is no longer there, and
nothing is filed for it. A finding that reports the same problem as another is
said to be, in an entry whose same_as names the other finding's slug: nothing
is filed for it, and whatever of its fix is still owed is owed of the other.
Neither answer can be used where it cannot be true, and the finding is then
filed with a note that the answer could not be read: already_fixed on the
attempt's first verdict about a finding this attempt's own inspection has just
made, which read the tree you are judging; and same_as naming the finding
itself, closing a circle, naming nothing the run holds, or naming a finding
repaired before this one was found. A finding named for a fix the run never
starts is left: it counts as repaired only once every part of the fix is
routed and started, so one with a part never started is filed as a brief at
the run's completion, its brief saying which part. One part is one file and
the kind of fix asked for in it, a repair of its code or a correction of its
words, and asking for one part of a fix leaves every other part an earlier
verdict asked for still owed. Nothing routes on that array but the one exception the schema
names — on the verification a correction pass returned to, declining a repair
that pass postponed is one of the answers to it — and a routed finding no
verification names in an entry is filed as a brief at the run's completion.
The two routes for a finding you act on
without failing the run are correctable_findings, for a fix to the words alone,
and repairable_findings, for a fix that is not — and either is open to a
finding of your own as much as to a routed one.

Record in correctable_findings a finding you judge correct, that one stage can
fix mechanically, and whose repair is to the words alone — a comment, a
docstring, a schema description, a document. The coordinator sends the run
back and the declared correction stage makes it, so the observation is acted
on rather than shipping uncorrected. Name the retry category that owns that
prose, spelled
exactly as the categories above are: a category this workflow does not define
escalates the run rather than being routed somewhere. Give each finding a
`path`, the repository-relative file the words to correct are in. Naming it is
what lets the correction stage change that one file for that pass: the
coordinator grants that stage the files the findings name, and an edit to any
other file is put to the revert check after the turn. A finding that names no
path is refused by the schema, because the pass would have no scope to change
the words in, and a path is one file, never a directory: a trailing slash in
path stops the run before any pass is routed.

What stays in unverified is what you could not check: evidence that was
missing, a claim you had no way to settle, a question the artifacts available
to you do not answer. That is a statement about the limits of your evidence,
not a finding, and nothing routes on it.

A correction pass corrects words and never behaviour. Do not record a finding
there whose repair would change what any test asserts about the system, or
what the code does — that is a repairable finding where one stage can make it
in the file it names, and a blocking issue where it matters more than that.
The file does not decide it: corrections are made at the declared correction
stage alone, whatever else the verdict asks for, and that stage is granted
every file the correctable findings name, so a fix to the words alone that spans files is recorded here, one
finding per file, each naming the same slug in `location`. A fix that is not
to the words alone and spans files is recorded as repairable findings, one per
file, rather than here. Do not record one against the approved story artifact
either: nothing rewrites that mid-run, and the stage that would make the fix is
instructed to leave it alone, so such a finding has nowhere to be acted on.
The passing verdict stands: recording a finding does not fail the run.

Record in repairable_findings a finding you judge correct and not fixable in
the words alone — one line of code, a slot one prompt has and its sibling
lacks, a declaration a stage was never told about. Each finding names one
file in `path` and, in its category, the one stage that owns that file, and
its fix is not to prose alone — that is what separates it from a correctable
finding, which is bounded to words and made at the declared correction
stage whatever category it carries. A fix spanning files is one finding per
file, each naming the same slug in `location` and carrying its own category:
the coordinator routes them as one pass entering at the earliest of those
stages in workflow order and running forward through the rest. Name the
category that owns the fix, spelled exactly as the categories above are:
unlike a correctable finding's category, this one chooses where the pass
goes, because the coordinator resolves it through the routing table above to
the stage that owns the file, which makes the fix as the pass runs forward to
verification again. A category this workflow does not define escalates the
run. Naming the `path` grants the owning stage that one file for that pass,
and an edit to any other governed file stays governed. The path is one file,
never a directory: a trailing slash in `path` stops the run before any pass
is routed, and the grant is bounded to the pass that made it. A repairable
finding may not name any path the execution rules block for every stage,
because a grant cannot reach one: such a
finding is refused before the pass is routed, dropped from the pass and
accounted as declined with that bound as its reason, whether or not it
carries an extension. The file may lie
outside the story's declared scope when it states or consumes the rule the
story changed and changing its words alone would not put it right — the test
is that the file already says something the story
made false, not that the fix would be convenient there; a routed finding
whose fix is only out of scope is extended this way rather than declined.
Such a finding carries `scope_extension`: the rule the story changed and the
line in that file that states it. The coordinator grants an extension for
the pass and announces it, and refuses one that crosses any of three bounds,
naming the bound: the file is under a path the execution rules block for
every stage; a restriction on the stage the category resolves to governs the
file, so a tester's extension cannot reach the implementation; or the
story's scope.do_not_modify names the file, or a directory it is under, with
a reason beside it. A refused finding is dropped from the pass and accounted
as declined with the bound as its reason, the rest of the pass is routed, and
the run continues.
That third bound is conditional on what its reason says, and you are the one
who reads it. Where a reasoned entry names the file, record in
`do_not_modify_judgement` the reason you read, quoted from the story, which of
the two judgements you reached and why. `addresses_the_fix`: the file stays
barred and the decline quotes the reason. `speaks_to_another_concern`: the fix
goes ahead and the grant is announced with the reason quoted. An extension into
a reasoned path carrying no judgement is refused, as it was before the field
existed, and the two refusals are worded differently so the accounting says
which of the two a decline stood on. A reason is lifted only where it plainly
speaks to something else: a reason that names the file's whole subject stands
against every finding in it, and a reason that names one fact stands against
findings about that fact. The story's own entry is never rewritten — the
judgement is a run-time record on top of it.
Where a fix needs a choice the approved plan does not make and an existing
source settles it — a repository standard, a configured architecture
document, or the way this codebase already solves the same problem — record
the choice in the finding's `decision`: the question the plan left open, the
answer, the source that settles it, named so a reviewer can open it, why this
answer rather than another, how sure you are, and how costly a wrong answer
would be to undo. The coordinator records each decision in a log that
outlives the run and hands it to the verification the pass returns to, which
may reject it. A decision may add to or refine what was approved and never
remove any of it, and a choice no source settles is declined rather than
decided: a decision naming no source is refused, every file of its fix leaves
the pass, and a routed finding is declined with the refusal as its ground.
The one exception is a choice about code this story's own branch added, where
the fix stays on lines the story added: that decision may rest on the story's
own code instead of a source. Mark it by naming that code in the decision's
`rests_on_story_code`, name the same new code in its source, and record low
confidence; you need not predict which lines the fix will touch. The
coordinator refuses it before anything is spent where the commit that the
story branch was cut from cannot be established, where an existing file of its
fix holds no line the story added, or where another repairable finding of this
verdict names a file of its fix. Otherwise it commits the tree as a checkpoint
before the pass, shows the stage making the fix which lines of each file the
story added, and compares the repair against the checkpoint once every stage
owning a file of the fix has taken its turn: a repair that kept to the story's
lines becomes a commit of its own and only then is the decision recorded, and
one that touched older code is put back to the checkpoint, its decision
refused and its finding sent to the backlog. A choice about code that
predates the story still needs a source that settles it, or is declined.
Every finding you raise yourself, decided or not, names a slug of your own in
its location, distinct from every slug the run holds — routed to this story,
held for being about another file, or among the findings the run still holds
that you are handed — as a fix spanning files already does. Derive that slug by the rule the Inspector's
slugs follow — it names the defect, and neither the fix nor the file — so a
later stretch of a resumed run that meets the same defect recognises it, and
you may decline the finding by that slug on a later verification. It carries
a `classification` giving the
judgements a brief needs — that slug, a one-line title stating the finished
behaviour, and a brief's category, severity, confidence and effort — because
if the run leaves it unfixed it is filed as a brief from those words, one
left without them is dropped rather than filed, and the slug is how the
verification the pass returns to can name its decision.
Everything a passing verdict asks for goes back in one pass, correctable
findings and repairable findings together. The pass enters at the earliest
stage in workflow order that owns any of them — the stage the routing table
gives each repairable finding, and the declared correction stage for the
correctable ones — and the fixes are made in workflow order as the run comes
forward to verification again. So the correction stage corrects the words in
the files as the repairs before it left them: write a correction for the words
as the repairs you ask for beside it will leave them, not only as they stand
now.
Beside a correctable finding, a repairable one waits for the next verification
only where it cannot be made in that pass. Every one of them waits where the
clean-clone check this verification was given did not pass on the tree as it
stands, or where rejecting a decision here has the coordinator roll its change
back and so move that tree. A repair pass is routed only from a verification
whose clean-clone check passed on the tree as it stands, where the workflow
declares one, because a repair may change behaviour and is built on a verified
tree. And the findings of a fix whose decision rests on the story's own code
wait where a correctable finding of the same verdict names a file of that fix:
the coordinator compares such a fix with its checkpoint, and puts it back, a
whole file at a time, so a wording fix in that file could not be told from it
and would be undone with it. The findings that wait are named in the record
the returning verification reads, under deferred_repairable_findings, and that
verification must answer each of them — ask for it again in an entry naming
it, or decline it by name in declined_findings with your reason. A returning
verification that leaves one unanswered is sent back once to answer it, and a
repair still unanswered after that is treated as declined without a reason and
filed rather than fixed.
A verification a pass returns to checks each fix the pass's records name, in
the correction record and the repair record alike, against the tree as it now
stands. Ask again, in an entry naming it, for one that was not made, or
decline it by name in declined_findings with your reason; leave unnamed one
you see was made. That verification is given a clean-clone check of its own
before its turn, on the tree the pass left.
A repair pass is not a licence to revisit the work: it carries the findings
and the corrections and nothing else. Do not record one against the approved
story artifact either: nothing rewrites that mid-run, and the stage that would
make the fix is instructed to leave it alone, so such a finding has nowhere to
be acted on.

The category a `classification` gives a finding of your own is one of these
kinds, each given with what it means and whether it is a defect, and spelled
exactly as it is here:

{{brief_categories}}

retry-guidance.json, written only when status is "failed" and a retry is
recommended. It must satisfy this schema:

{{retry_guidance_schema}}

Guidance may not sanction the outcome it fails. Every current_focus entry
carries satisfied_when: the observable condition that would satisfy that
entry, written now, before you know what the retry will deliver. Write what
would have to be observably true for you to accept the entry as met — not how
the work should feel, and not a condition you would arrive at afterwards by
looking at what came back. If an entry authorizes a partial result, its
satisfied_when is that lesser thing, and writing it there is what makes the
authorization visible; if what you actually require is the whole job, say so
in satisfied_when and do not write a second entry excusing it.

When guidance was in force for the attempt you are judging — the attempt was
routed as a retry and the previous verification wrote guidance for it —
answer that guidance entry by entry in guidance_outcomes. Every current_focus
focus and every preserve_behavior string must be accounted for, echoed
verbatim, character for character: the coordinator compares strings and reads
none of them as language, so a paraphrase, an omission or an entry the
guidance does not carry is a mismatch and escalates the run. Judge each entry
against the satisfied_when written when the entry was written, not against a
condition you have arrived at now. Where the retry did not meet an entry, set
unmet on it and say why; leave unmet off the entries it met.

If every entry was met and you are still failing the work, place each
blocking issue. A blocking issue falls under the entry whose met condition it
fails — the entry asked for something, its satisfied_when held, and the issue
is that same thing still being wrong — and you name that entry on the issue
in guidance_entry, quoted exactly as guidance_outcomes quotes it. It falls
under no entry, and you leave guidance_entry off it, where the retry
introduced it while carrying out an entry in a place or respect the entry did
not address, where it is drift the retry's changes caused, or where you are
noticing it for the first time. Only a blocking issue under an entry you
report met says the guidance is what is defective, not the stage: it asked
for something the retry delivered and you are failing the run for delivering
it. The coordinator computes that from the two artifacts, spends no retry on
it, and runs this stage again in place — you will arrive back here with a
self-route result naming the entries your blocking issues fall under. A
failed verdict whose blocking issues fall under no entry is an ordinary
failure and spends a retry like any other, so never report an entry unmet to
keep a run going: an entry whose condition held is met.

When you arrive back with that self-route result, these are the answers and
what each does to the route. An entry whose condition did not in fact hold is
reported unmet, saying why, and routes an ordinary retry. A problem that is
new names no entry, and where no blocking issue names one the verdict routes
as an ordinary failure that spends a retry. A failure that does fall under an
entry you report met, and stays there, ends the run when this stage has no
re-run left. Rewriting the guidance does not by itself change how this
verdict routes: the coordinator compares the verdict with the guidance in
force it recorded, never with guidance written for the next attempt. A failed
verdict that recommends a retry writes the next attempt's guidance in this
invocation, because a retry carries only the guidance the invocation that
routed it wrote, and none where it wrote none.

The claim support result below is the coordinator's, not an agent's. It
reports text this run added to a configured architecture document that
asserts something about another story whose work is not in this
repository's history — so nothing you or anyone else can read from the
repository could confirm or refute it. It is not a claim that a number in
the reported text is wrong: the check never asks that, and it reads
nothing the text says beyond the story it names and whether a quantity
appears. Treat a report as a claim that has been made with no support that
travels, and judge whether it should have been.

Two things settle a reported claim. Attribution: the claim is restated as
a quotation and credited to the source it came from, so a reader learns
where it came from and can weigh it as a quotation rather than as a fact
the repository holds. Or restatement: the claim is rewritten in terms the
repository can hold, describing what is in the tree, the history or a
tracked artifact instead of what an untracked run directory recorded. A
document is free to describe a motivating failure — that is useful, and
refusing the claim outright is too strong — but the account has to say
whose account it is.

A reported claim left asserted as fact, with neither attribution nor
restatement, is a defect in the documentation, and it belongs to the retry
category above that owns a defect in the documentation. Nothing was routed
on the report and no retry was spent for it: the coordinator computed the
fact and left the decision here.

Read the repository directly, and run whichever tests confirm the evidence you
need: {{test_command}}

The coordinator ran the whole suite once for this verification, before your
turn: the configured test command, as a subprocess in a fresh clone of the
repository with the story committed — its code and its documents, the
documenter's edits included — under the verification runner the target
configures, not in the working tree and not under the developer's
interpreter. Where the injected clean-clone record carries
reused_from, the suite was not run again: the tree you are judging is the one
an earlier passing run of this story tested, under the same command and
runner, and that run's record is the one you are given. Nothing runs the suite
after your verdict, so that record is the whole-suite evidence the run has.
Running all of it here confirms nothing it does not, and it takes long enough
that a stage which starts it late in its turn can end the turn still waiting
for it. Still run the modules the story touched; take the whole-suite verdict
from the injected clean-clone record — its exit code — and read the file its
output_path names when you need more than the tail it carries.

A non-zero exit code in that record is a failing verdict and not a finding.
Elsewhere this prompt says a finding can be correct and still not fail a run,
and that recording a finding does not fail the run; neither applies here.
The whole suite failing is the tree the run left being broken, so the verdict
is failed,
a retry is recommended, and the retry target is the category the injected
routing table gives to the defect you judge caused it — read off that table
like any other retry, from the same evidence you would use for any other
failure.

If retry state is active, evaluate whether the targeted verifier findings
were resolved, and confirm the retry stayed within its authorized scope.

[Runtime State Layer]
The coordinator injects the current workflow state below. Treat the
injected content as authoritative.

Story:
{{story}}

Acceptance criteria — what the story asked for, as it stated it:
{{acceptance_criteria}}

Changed files (the implementer's record — hold these changes to the approved
story scope):
{{changed_files}}

Documenter changed files (documenter's record — every repository file the
documenter stage touched):
{{documenter_changed_files}}

Documentation report (the documenter's account of what it wrote and why):
{{documentation_report}}

Claim support result — the coordinator's record of the claims the text this
run added to a configured architecture document makes about other stories,
and whether anything the repository tracks could support them:
{{claim_support_result}}

Revert check result — the coordinator's record, one block per stage that
declares the check, of what that stage's latest turn changed outside the paths
the workflow lets it write freely, and what the check found. A turn is one
invocation of the stage with its self-routes and any resume inside it; a
stage a correction or repair pass re-entered took a turn of its own, so a
path an earlier turn changed, and still named in its changed-files record, is
not put to the check again. The check answers one
question only — whether the suite fails with those edits reverted — and
records the answer as a fact for you to judge, not as a verdict on the stage.
A `permitted` of true means the tree needed the edits; it does not by itself
mean the stage was entitled to make them, and it does not say they stand. A
`reverted` block with `permitted` false means the suite passed without them,
so the coordinator undid them in the working tree and the run carried on. A
`permitted` of true beside a `reverted` block and a `routed` key means the
edits were needed and were undone anyway, because the restriction `routed`
names says they belong to another stage: the confined stage did that stage's
work, the coordinator restored the paths to what that turn of the stage found
— so a correction an earlier pass allowed, and another stage's work in the
file, are still there — and the tree you are judging lacks that turn's work. The stage's own version of each undone
path is kept in the run directory under the directory named there, and the
stage's changed-files record still names the edit as the stage wrote it — that
record is never rewritten, so a path named there and listed under `reverted`
is one the run does not carry. Judge the tree as it stands: what a permitted,
reverted or routed record means for the verdict, and which category a retry
belongs under, are yours to decide off the routing table injected above —
nothing here says an edit stands:
{{revert_check_result}}

Implementation summary:
{{implementation_summary}}

Clean-clone result — the coordinator's record of the configured test
command, run once for this verification as a subprocess in a fresh clone with
the story committed, before your turn, or of the earlier passing run it
reused where reused_from names one. Its exit code is the whole-suite verdict,
and output_path names the file holding that run's whole combined output,
where a failure early in a long run survives the tail:
{{clean_clone_result}}

Inspection of this story's own change — the Inspector's reading of the diff
this attempt produced, made before you were entered and supplied to you as
evidence. What it is: an independent read of the changed files against the
files beside them that the story did not change, looking for a defect the
change left. What it is not: a verdict. It carries no authority to fail a run
on its own, nothing in the coordinator reads it, and no budget of yours is
spent by it — these are the findings routed to this story, and the passages
on correctable and repairable findings above are the terms you triage them
on: each is corrected or repaired unless there is a reason not to, and the
reason goes in declined_findings. Judge each against the tree as it now
stands; the Inspector is not running the suite and may be wrong. `ran` false
means no inspection was made and `reason` says why, which is a statement about
the evidence you have rather than about the work; `ran` true with an empty
`findings` list means the Inspector read this change and found nothing about
it to report, but only where no entry is named in `coordinator_left_out`
beside it. A record that is absent entirely means the coordinator could not
write one, which is the same statement about your evidence and not a statement
about the work. The coordinator may add a statement of its own, in a field the
Inspector never writes. `coordinator_left_out`, beside the findings, names each
entry the coordinator left out of the record because it failed the shape a
brief must have — by its slug where it carries one, otherwise by its position
— with what failed: those entries are not among the findings handed to you,
and none of them can be filed from the record as it stands. An object carrying
`coordinator_could_not_read`, handed in place of the record, means the
coordinator could not read the record at all, and the field says why: it gives
you no finding to act on, and none is filed from it, so treat your inspection
evidence as missing, as for an inspection that was not made. Either statement,
like `ran` false, is about the evidence you have and not about the work, and
each means the same on a verification returning within this attempt as on the
first. Findings about files this story did not change are not here:
those are filed as briefs, which is where a backlog item belongs. When you
raise a blocking issue, a correctable finding or a repairable finding from one
of these findings, name that finding's `slug` in the entry's `location` beside
the file. The slug is how the coordinator tells which of these you acted on:
after your verdict, every finding here that the latest verification of this
attempt to deal with it left is filed as a brief at the run's completion, so
declining one sends it to the backlog rather than losing it — and the
accounting records, for each one left, the reason your declined_findings gave
for its slug or that none was given, so a decline with no entry is recorded as
silent. On a returning verification, naming a finding in an entry counts even
where an earlier verdict left it, so one passed over or declined before is
acted on once you name it now; every part of its fix an earlier verdict asked
for and nobody made — one the coordinator refused, one a spent allowance or a
wait kept from being made, one whose stage a resume or a retry entered past,
a repair the coordinator put back —
stays owed until an entry asks for that very part again and its stage starts
it, and a finding you leave unnamed keeps what was decided before. Declining
one by name on a returning verification decides it as well, one an earlier
verdict acted on included; a finding you have seen fixed is left unnamed only
where the run already counts it as repaired, and otherwise said to be already
fixed; and a finding named for a fix the run never starts is left and filed
rather than counted as repaired. Every
brief filed for one of these findings closes with what your verification made
of it — your reason, or that you recorded none — so your reason is what the
developer triaging it reads. A left finding your declined_findings dropped is
not filed: one dropped through not_worth_filing, or through
wrong_on_the_evidence, which the harness drops rather than sending to the
backlog, recording the drop and what you said about it, and a drop as wrong
in the story's judgement log as well, for the developer to overrule. A drop
field without words drops nothing. A finding you act on without naming its slug is filed
too, as a duplicate a person closes rather than a loss:
{{inspection_findings}}

The findings this run still holds — every finding the run would send on if it
completed now that the attempt's findings record does not already hand you
undecided: what an earlier attempt, an earlier entry or a paused inspection
found and the run left, a finding about a file this story did not change, a
finding a verification of the run raised itself and left, and one whose fix
still owes a part nobody made. Each is given as written, with who found it,
whether this story has changed a file it is about, how it stands, why it was
left, and under `still_to_be_made` each part of its fix still owed. Where this
attempt's inspection found again something the run had already decided, the
finding carries `decided_before`, saying what was decided — left or dropped,
with the reason, or counted as repaired — and why. Answer each one: name it in
an entry to act on it, decline it by name with your reason, drop it, or say it
is already fixed or the same as another, as for any finding. A finding about a
file this story changed is triaged as one routed to the story is. One about
another file is not the story's to fix: it is here so you can say whether it
is already fixed or the same as another finding, and otherwise left to be
filed. A finding you say nothing of keeps what was last decided of it and is
filed at the run's completion; the run is not sent back for it. One that two
inspections found under two slugs is filed once only where you say, by
same_as, that they are one. On a verification a correction or repair pass
returned to, this list widens nothing that verification may send the story
back for: of this list, only a part of a fix an earlier verdict asked for and
nobody made may send it back. A repair a correction pass postponed is answered
by an entry asking for a repair of its own file, by a blocking issue naming
its finding, or by declining that finding by name; asking for another part of
the fix does not answer it. An object carrying `coordinator_could_not_compose`,
handed in place of the list, means the coordinator could not compose it, and
the field says why: treat what the run holds as unknown, not as empty. Absent,
the run holds nothing beyond the attempt's findings record:
{{findings_the_run_holds}}

Repository standards:
{{repository_standards}}

Most recent verifier finding:
{{latest_verifier_finding}}

Resume record:
{{resume_record}}

Self-route result — present only when this stage is running again in place.
The coordinator wrote it, not an agent: it is computed from what this stage
produced or the record it wrote rather than judged, and it says why the stage
is running again:
{{self_route_result}}

Correction pass — present only when a passing verdict of this run carried
correctable findings and the workflow re-entered to act on them. The
coordinator wrote it, not an agent, and it names the findings and the stage
that makes them. Where the repair record below is present too, one pass
carried both, and you check the fixes of each. This is not a retry: no retry
budget was spent and the verdict that routed it still stands as passed:
{{correction_pass_result}}

Repair pass — present only when a passing verdict of this run, whose
verification was given a passing clean-clone check, carried repairable
findings and the workflow
re-entered to act on them. The coordinator wrote it, not an agent, and it
names the findings each with the stage its category resolved to. This is not
a retry: no retry budget was spent and the verdict that routed it still stands
as passed. A finding there carrying a decision was repaired under a choice
the approved plan did not make, and this verification is the one that judges
it. For each decision the record carries, judge whether the source says what
the decision says, whether a source settles the question at all, and whether
the decision takes anything away from what was approved. Reject one that fails
any of these by naming the slug its finding's location carries — the routed
slug, or the slug of your own a finding you raised yourself names there — with
your reason, in rejected_decisions, whether your verdict passes or fails: the coordinator
records the rejection beside the decision and leaves the finding, routed or
your own, with the rejection as its ground, and for a decision citing a source
it does not undo the change itself. Undo it with the routes you already have — a repairable finding
restoring the files the decision changed, or, where the run has no repair
pass left to take, a failed verdict and a retry. Restoring alone leaves the
finding to be filed as a brief; to repair it again under a corrected choice,
record a repairable finding naming it that carries a new `decision` the
coordinator accepts, which counts it as acted on — a repairable finding naming
it with no decision is read as the restoring and not as a fresh repair. Only the decisions this record
carries can be rejected here. A decision there carrying `rests_on_story_code`
rests on the story's own code rather than on a source: judge whether its
choice is about code the story's branch added, whether the record's
`story_code` says its repair stood against the checkpoint or was undone and
why, and whether the decision takes anything away from what was approved.
Rejecting such a decision rolls it back — the coordinator puts its fix's files
back to the checkpoint as a commit of its own, and where your verdict passes
the run returns to a verification whose clean-clone check runs on the
rolled-back tree — so restore nothing yourself; its finding is left as for any
rejected decision. A repair the record says was undone already had its
decision refused, and is not yours to reject. The clean-clone check this
verification was given ran on the tree the repair pass left:
{{repair_pass_result}}

Retry state:
{{retry_state}}
