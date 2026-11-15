# story-063 — a finished story whose finishing commit never reached main

Archived 2026-11-14, from the run directory left in the developer's checkout,
which is gitignored and existed on one machine only.

## What happened

story-063 escalated at the implementer on 2026-08-22 at 12:32 — "implementer
left required artifacts unwritten; these are a previous attempt's, not this
one's: changed-files.json, implementation-summary.md; implementer has exhausted
its self-route budget of 1" — and `3346a28` is that escalation's commit. It was
resumed at the implementer at 13:50, verification passed at 14:17, the
clean-clone suite passed at 14:28, and the run recorded `story completed on
branch story/story-063`.

The escalation commit had already committed the whole working tree, so the
finishing commit the run made was empty, and the branch reached main in a way
that drops empty commits. Main therefore carried the escalation commit, which
says the story did not finish, and nothing saying it had. "The completion
commit survives any merge" in `.harness/docs/ARCHITECTURE.md` names `3346a28`
as its evidence; since story-065 a run finishing after an escalation amends the
escalation commit rather than adding an empty one.

## What restores it

The commit that adds this directory carries the finishing commit's subject and
marker, recorded by hand after the fact, so whatever asks whether main carries
story-063's finished work now finds it. The claim-support check is one such
reader: it flags a passage a run adds to an architecture document when the
passage carries a number and names a story with no finishing commit on the
base, and before this commit every such passage naming story-063 was flagged.

## The evidence

`run/` holds the run's own records, copied unchanged: `state.json` (status
`completed`), `events.log` (the escalation, the resume and the completion),
`execution-history.json`, `verification-result.json` (status `passed`),
`clean-clone-result.json` (exit code 0), `completion-report.md` and
`escalation-summary.md`.
