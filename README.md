# level-five (l5)

[![tests](https://github.com/jerodw/level-five/actions/workflows/tests.yml/badge.svg)](https://github.com/jerodw/level-five/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A **level 3 agentic harness** built by following *Agentic Programming* by Jerod W. Wilkerson. The harness is a story execution system: stories enter with an approved plan, move through implementation, testing, documentation, and verification, retry when verification fails, and end completed or escalated — or pause, when capacity runs out or an agent cannot log in, and continue where they stopped.

> **About the name.** The name is aspirational. What you'll find here is a *level 3* harness, but level five is where the ladder leads, and the repository is built to grow in that direction.

## Companion to the book

This repository tracks *Agentic Programming* through level 3. Part 3 (Chapters 12–19) explains how an agentic harness works, and **Appendix A, "Building a Sample Level 3 Harness,"** builds this one from an empty directory to a working system, including the real escalations that happened along the way.

The book is at **[agenticprogrammingbook.com](https://agenticprogrammingbook.com)**.

The appendix is the starting point, not the finish line. It stops at a deliberately small harness so the essential structure stays readable, and then hands you a roadmap: harden first, following Chapter 18, then scale, following Chapter 19. This repository is walking that roadmap. Every improvement arrives the way the book says it should — as a story the harness plans, executes, verifies, and documents itself.

### The appendix state

The exact harness Appendix A describes is tagged **`appendix-a`**. If you are reading the appendix and want to check your own build against it, or want to start where the appendix stops, use that tag:

    git clone https://github.com/jerodw/level-five.git
    cd level-five
    git checkout appendix-a

`main` has moved past it. The appendix's code excerpts — the workflow definition, the implementer prompt, the coordinator's routing loop — match the tag, and the differences on `main` are the point rather than drift.

## What the harness does now

Everything below arrived as a story the harness planned, executed, verified and documented itself. Where the book argues for a capability, the chapter is named.

**Planning.** An interactive session interviews you and writes a story artifact, and ends on one short screen naming the plan and how many gaps it leaves, and a numbered menu: read the full plan in your pager, approve and exit, approve and run, or reject. Reading brings the screen and the menu back; an approval validates, commits and pushes the plan, and approve and run then starts the run. A story can be planned from typed text or from a brief the harness filed earlier, named by its key alone (`l5-plan 464`) as `l5-run` names a story. A request of one word is read as a brief's key and fetched, and one that names no brief stops and says how to give the request as text; a request of more than one word is planned as text. `--brief <key>` is still accepted, and names a key with a space in it. Options may be written after the key or the request as well as ahead of it, as `l5-run`'s may — `l5-plan 464 --base story/story-250` plans brief 464 from that branch: where the request is one argument and the argument after it begins with a dash, everything after the request is read as `l5-plan`'s options, and one that is none of them stops with the usage. A request typed as several words whose second word does not begin with a dash is planned whole as text; quote such a request to put options after it. A story planned from typed text files a brief for itself: the planner writes a short classification of it into the plan, and once the developer approves the plan the harness composes the brief from the plan and that classification, sends it to the tracker, and records its key on the plan before committing it, so the story has an item on the board from then on just as one planned from a filed brief does. Where the tracker cannot be reached then, the plan is committed and pushed anyway and `l5-run` files or finds the same brief once the story's run completes, recording its key in a commit of its own and moving the item to ready to merge; a target with no sync command configured files nothing. The session proposes which workflow the work belongs under and will not begin the interview until that is settled, because a workflow's stage list shapes the interview. The session plans with the same repository standards every judged stage is judged against, and where the work would end in a new standing claim under a workflow with no stage confined to the tests directory — no stage whose work is validation — it says so and does not start the interview. Before scope is written it sweeps the target's declared source directories, architecture documents and tests directory for every text that states the rule the story changes and lists what it found for approval. Before it writes tasks and criteria it works through a standing set of questions about what the change will break, drawn from the classes of problem the harness's own reviews keep filing, and says what each found — and, where one found nothing, where it looked. The questions about a second place doing the same job, or a written statement the change makes untrue, reach past that sweep; the duplication question covers test helpers and fixtures as well as the code under test; and a criterion names the property wanted rather than a spelling or a fixed list standing in for it. A problem planning finds in the part of the system the story changes becomes part of the story. One may be left out only because it belongs elsewhere, the workflow cannot do it, or it waits on a decision the developer chooses to defer, and it then goes in a list of its own, each item with the developer's reason, counted on the short screen before approval and shown whole in the full plan; a plan that schedules work on a file no stage may change is refused. Every path a plan leaves alone carries the developer's reason, saying what leaving it alone protects so a change that would not harm that is not blocked — an entry without one is refused before the artifact is committed, and an entry that would block what the work needs is settled with the developer before approval. The interview thinks at the highest level and the short turn that picks a workflow at medium, both stated by the harness rather than inherited from the developer's own settings. The draft the developer approves opens in plain English — what is wrong or wanted, what the work does, what it leaves alone — with the harness's own vocabulary kept for the paragraphs after. Each time the planner presents the draft it writes the whole of it to a file in the planning worktree that git does not see, and when it asks for approval it says the story is not written yet and what leaving the session then costs. A session that ends with that draft and no story asks what to do with it: go back to the same conversation, keep the draft and leave, or discard it. Keeping holds the worktree, the claim on its story id and the draft, and names the command that goes back — `l5-plan --resume 464`, or `l5-plan --resume --story story-268` where another story records the same brief; the end of input, an interrupt or the lack of a terminal keeps them too. Discarding releases the claim and removes the worktree, as a session that wrote nothing does. Planning a brief whose earlier session is kept stops before anything is reserved and names that command, and `l5-run` refuses a story that is still being planned, because it has no plan to approve or run. Planning happens on a worktree of its own, so a plan written during a run does not land in that run's branch. *(Ch. 15, Ch. 18)*

**Execution.** The Story Coordinator advances a story stage by stage, assembling each stage's context, injecting it into a prompt and invoking the agent headlessly. Two workflows ship: the story workflow, and a refactor workflow whose correctness claim is that behaviour is unchanged and whose implementer is guarded by a suite census instead of the create and revert checks. Each stage declares how hard its agent thinks, with the reason beside the value, so effort is spent where being wrong is expensive and does not follow the developer's own editor. A run works in a worktree of its own, carrying the build state the configured commands need. Runs of one repository share the machine for their whole-suite runs: each starts its suite when it reaches one, whether or not another run is running its own, and the suites share the cores. *(Ch. 12–17, Ch. 19)*

**Governance.** Every writing stage declares what it may write and carries a check that records what it wrote — the implementer what it may not create, the tester the directory it is confined to, the documenter the architecture documents the target configures. An edit outside a confinement is not forbidden but asked about: it is undone where the suite passes without it, and where the suite needs it a confined stage's edit is still undone and routed to the stage that owns the work, because a stage may not author what it validates. A stage that check governs is told it can settle the question by naming one test that passes on the tree it leaves and fails once its edit is undone, so the answer takes seconds rather than a whole-suite run. A deny-only tool guard travels with each invocation, and a stage that executes no suite cannot invoke one. *(Ch. 15, Ch. 18)*

**Verification and routing.** The verifier writes a verdict and the coordinator routes from the artifact: advance, retry, or escalate. A retry goes to the stage that owns the defect, named by the verifier from a category table the workflow declares, carrying structured guidance. A verdict may also report that no retry can finish the work, which escalates without spending the budget, and may name the stage the work should resume at once the blocker it describes is cleared. On a passing verdict the suite runs again in a fresh clone with the story committed. A stage that fails *mechanically* runs again in place on a budget retries do not share. A red suite is carried forward for the verifier to judge rather than handed back to whichever stage ran last. A finding about the story's own change whose fix lies outside the plan's scope is not declined for that alone: the verifier extends the scope within declared bounds — never a blocked path, never a path a stage restriction forbids, and a path the developer left alone only where the verifier has recorded that it read the reason and the reason is about a different concern than the fix — and every extension is announced in the log and on the console. A finding whose fix needs a new test is repaired rather than declined, because the repair carries forward through the stage whose work is validation, and the verifier names the assertion that stage owes. A finding whose fix needs a design choice the plan left open is repaired where an existing source — a standard, the architecture document, or how the code already solves the same problem — settles it: the verifier names the source, and the decision, with its reason, its confidence and the cost of being wrong, is committed for review. The next check may reject it, which sends the finding to the backlog; a decision citing no source is never acted on. One exception: where the choice is about code the story's own branch added and the fix stays on it — the unfinished edge of a feature the run itself wrote — the verifier may make the choice with no outside source, marking it as resting on the story's own code. The harness proves rather than trusts that the fix stayed there: it commits the work as a checkpoint before the repair, compares the repair against it line by line, keeps a repair that touched only lines the story added as a commit of its own, and puts back one that touched older code and sends the finding to the backlog instead. Such a decision is reported apart from those citing a source, naming its repair commit, and one the next check rejects is rolled back as a commit of its own. A choice about code that predates the story still needs an existing source. *(Ch. 17–18)*

**Pausing and resuming.** An invocation stopped because capacity ran out, or because its agent could not log in, is not a failed one, so the run pauses rather than escalating: no retry is spent, nothing is reset, nothing archived, the work is committed where git allows it (see below for a commit git refuses), and the run either waits in place or exits for a later `l5-run` to continue where it stopped. A refusal for capacity is recognised from the flag the CLI puts on it — a usage limit, or a service with no room — whatever its wording, and its reset time is taken from the structured record the CLI reports with it. At a terminal the run then says in plain words that a usage limit stopped it, in which stage, when the limit resets and what the CLI said, and offers three choices: wait for the reset, stop now (naming the command that restarts the run), or restart now because capacity was added. It waits up to `max_pause_wait_seconds` — eight hours in the shipped configuration — for whichever comes first of the reset and an answer; an answer of wait waits for the reset however far off it is, and with neither the run stops when that time is up. With no terminal to ask on, or the run in a background job, it asks nothing: it restarts at a reset within `max_pause_wait_seconds` and otherwise stops at once. Every choice is recorded in the run's `events.log`. A run paused because its agent could not log in never waits, and says to log in again — or replace the token runs are given, see [How runs log in](#how-runs-log-in) — and run `l5-run` for the story again. Where a run paused before the attempt's first verdict resumes at the stage the pre-stage inspection precedes, that inspection is made again before the stage runs, because the pause may have interrupted it; the earlier records are kept in the run directory and read by nothing. A run paused after a verdict is not inspected again — the inspection had finished before that verdict — so its records, and every decision the earlier verdicts made on them, carry through the pause. A run that stopped only because a check after a stage could not run at all — the suite would not start, a fresh copy of the repository could not be built — is resumed the same way once the cause is fixed: running `l5-run` for the story again, with the story and its branch as the run left them and no `--stage`, runs that check again and the checks after it without redoing the stage's work, and is not refused for nothing having changed; committing on the branch, changing the story or naming a stage re-enters the stage instead. An escalated run is resumed the same way, by running `l5-run` for the story again: it re-enters at the stage it stopped at, or, where the verifier judged that retrying could not finish the work and named the stage it picks up at, at that stage; `--stage` overrides either, and a stage the workflow does not define is refused before anything is touched. The stage the resume enters is told that it is resuming, what stopped the earlier stretch and what is still outstanding, and a fix the earlier stretch asked for and that nothing has judged yet carries on into it. A run that cannot write one of its files — most often because the disk has filled — stops the same way any other run stops: it is recorded as escalated, with a reason naming what it was writing, where, and what the operating system said, and with an escalation summary; where the disk is too full even to record that, the run says so on the terminal, part by part, and exits with the escalation's status rather than a traceback. Every file a run rewrites or copies into its run directory is written so a reader finds the old version or the new one, never half of either, so a run stopped this way can be resumed once the disk is freed: running `l5-run` for the story again is not refused for nothing having changed, and re-enters the stage it stopped at. Any stop — an escalation or a pause — commits what the run left, and git can refuse that commit: a full disk, a pre-commit hook that rejects it, another process holding git's lock. The run then reports the refusal, leaves the stage's work uncommitted, and records on its state that its stop could not commit what it left. The escalation summary says the work is uncommitted rather than claiming a commit, and names no undo. Where the stop left changes uncommitted outside the harness's own record directories, running `l5-run` for the story again then refuses before anything runs, naming them as the work the stop could not commit together with anything changed since, and offering no stash — stashing would set aside the run's own work and history — until you commit what the resumed run should start from; where it left none outside them, the run resumes. Either way the resume is not refused for nothing having changed: your commit of the leftover work is never taken for the stop's own, a stop that also recorded a check it could not run re-enters its stage rather than running the check again, and the stage the resume enters is told that whatever of the stop's work lay outside the record directories was committed or discarded before the resume, so a commit it is shown may be the run's own earlier work rather than a fix. Uncommitted changes the developer made by hand after a stop whose commits went through are still refused as before, every path named. A run whose process died outright — killed, or the machine restarted — is still recorded as running. Where it left changes uncommitted outside the harness's own record directories, running `l5-run` for it again names them and refuses until you commit what the resumed run should start from and discard the rest; where it left none, the run resumes at the stage it was recorded at. While a run's process lives it holds a lock for its story, so a second `l5-run` of the same story, from this working tree or any other, is refused rather than taking over a run still going. *(Ch. 19)*

**Keeping the machine awake.** `l5-run` and `l5-inspect` hold the machine from idle sleep for as long as they run — through `caffeinate` on macOS, `systemd-inhibit` on Linux and `SetThreadExecutionState` on Windows, tied to the harness's own process so the hold lets go however that process ends. A closed lid or a nearly flat battery still sleeps the machine, and the display is not kept on. Where neither tool is available the command says so once and carries on; `l5-plan`'s interview holds nothing, but the run it offers to start goes through `l5-run` and does.

**Inspection and briefs.** A story's change is inspected within its own run — the files it changed, the architecture documents it changed, plus what the tree holds directly beside them. Where the workflow declares an inspection, as each shipped workflow does, it is made before the verifier on every attempt, and a finding about the story's own change is handed to that attempt's verifier as evidence; where the workflow declares none, the story is inspected once, after it completes. A finding about the code around the change is filed as a brief when the run completes. Every inspection's record says which of the two made it, and what an inspection spends is recorded with the run's costs but never counted against the run's spending limit. An inspection whose own process died is told apart from one that looked and found nothing: it runs again, and where it still cannot be made the run says so rather than reporting an empty result. Every routed finding is fixed, filed, or named in the run's own accounting, so none can go quiet: a finding counts as fixed exactly when a check in its attempt fixed it, whichever check that was, and only once the run actually started the fix that check asked for. One the run could not fix reaches the backlog, among other ways because its repair passes were spent, its fix needed a file the run may not touch, its design choice was rejected, a later check declined it, or the fix asked for was never started — and a finding a later stretch of a resumed run fixed is not filed from an earlier one, whether the verifier or the inspection found it. A finding complete in every other respect but naming no workflow to plan it under is filed with the target's configured one supplied and marked as supplied rather than chosen; a finding naming a workflow the harness does not define is still refused, and so is one missing any other required part. Size is a reason to fix and never a reason to file: a finding the verifier judges correct and too small to fail the run is corrected or repaired in the run, and one too small to be worth even that is dropped by name rather than sent to the backlog. Briefs open in the same plain English a story does, carry a category, a severity, a confidence and the area of the system they concern, and land in a triage column that classification already decides. *(Ch. 18)*

**The outbox.** Work to file externally goes to a durable local queue first and reaches a tracker on a sweep, so a provider that is slow or unreachable can never turn a finished story into a failed one. Entries are deduplicated by identity, receipts are kept apart from the queue, and a partly-filed entry says so. A read of the tracker that fails is tried again a few times before an update is given up, since a dropped connection looks like a misconfiguration from outside; a write is attempted once. *(Ch. 17)*

**Observability.** A run opens by saying what the whole story is expected to take — the time if it goes straight through, the time if it is sent back, and how often that happens — taken over the completed stories that ran the same workflow, counting each minute once; a target with too few stories to say so is told nothing. `l5-status` lists every story in flight, named by the brief it was planned from with its story number in parentheses — `#464 (story-239)` — wherever its work lives — being planned, waiting for approval, approved, running and at which stage, paused, escalated, or finished and waiting to be merged — with where the work is and how long the story has been in that state, a day or more highlighted on a terminal; `-d` adds every story the repository has run. Every run leaves its state, the same events in two renderings, a record of every retry, and the artifacts each stage produced. Long steps announce themselves before they start and say how long they are expected to take, from what earlier passes of the same kind have taken — a stage's first pass in a story from earlier first passes, a later pass from earlier later passes — and whether that time is part of the stage around it or comes on top of the stages; the inspection before a stage is a step of its own, announced before that stage's start line. A step with too little history of its kind announces nothing invented. What a run and an inspection cost is recorded where a reader meets it. A completed run's report says what became of every finding it made — repaired, sent to the backlog and on what grounds, discarded, abandoned, or left unfixed with nothing filed because the verifier gave it no classification — and lists every decision it made on the developer's behalf, costliest to get wrong first. That account is committed, so it outlives the run's working files, and the assist agent reads it when asked how a story went, opening each cited source and saying where it does not support the choice. *(Ch. 18)*

## What's next

The roadmap, in the order it is being worked:

- **One defect is filed once per run**, however many attempts the run takes. An inspection reads the change on each attempt and re-derives the name it files under, so one defect can reach the backlog three times.
- **A planning session runs under a declared tool policy**, as a stage does.
- **A completed story can be sent back for work** without editing its branch by hand.
- **The architecture document is inspected as the code is** — it is changed by nearly every story and read by no inspection.

Further out, in the order Chapters 18 and 19 recommend: per-agent logs and a watcher, a fuller hook-based tool policy in place of the static `allowed_tools` allowlist, an adjudicator, parallel story execution, and a real initialization library.

## How it was built

Every capability above arrived as a numbered story, and each story's commit is titled with the behaviour it produced. So the list of what has changed since the appendix is one command rather than a document somebody maintains:

    git log appendix-a..main --oneline --grep="^story-"

The approved plan behind each is committed in `.harness/stories/`, and the reasoning — why a thing is the way it is, and what it deliberately does not do — is in [`.harness/docs/ARCHITECTURE.md`](.harness/docs/ARCHITECTURE.md), which the documenter maintains as a stage of every run.

Run directories are execution state rather than source, so `.harness/runs/` is gitignored and does not travel with a clone. The runs worth keeping — the escalations, and the runs preserved for what they showed — are copied into `.harness/runs-archive/`.

## Prerequisites

**The harness runs on macOS, Linux and Windows.** Everything that differs between them — taking a lock, reading the keyboard, stopping a command and everything it started, keeping the machine awake, finding and starting programs, splitting a configured command into words, linking a directory, replacing a file another program has open, and choosing between per-system configuration lines — lives in a small platform layer under `orchestration/`, and nothing else in the harness asks which system it is on. CI runs the whole suite on Linux and on Windows.

- Claude Code CLI (`claude`) with an active subscription, and a long-lived token for runs to log in with — see [How runs log in](#how-runs-log-in)
- Python 3 (3.10+)
- Git

The harness itself has no third-party runtime dependency — it uses only the Python standard library. Running its test suite needs what `requirements-dev.txt` declares; see [Tests](#tests).

### On Windows

- **Python 3.10 or later** from python.org or the Microsoft Store, with the `py` launcher. The harness starts its own scripts and hooks through the interpreter running it, never by their first line, which Windows does not read, so every script is run as `py scripts\l5-run 464` rather than by its name.
- **Git for Windows.** Claude Code runs its Bash tool and its hook commands through Git Bash on Windows, so a stage's commands and the harness's hooks need it, and it is what runs a configured command that is a bash script, such as the reference tracker command (see [Configuration on more than one system](#configuration-on-more-than-one-system)).
- **Claude Code's native build**, installed as [Claude Code's setup guide](https://code.claude.com/docs/en/setup) describes for Windows, so that `claude.exe` is on PATH. A `claude.cmd` launcher of the kind a package manager installs is refused, naming what was found: Windows runs a batch file through `cmd.exe`, where text on its command line — a brief's, say — can be read as commands. The harness looks for `claude.exe` on PATH alone, never in the current directory, so a `claude.exe` or `git.exe` committed at a repository's root is never the one started. Set `L5_CLAUDE_COMMAND` to start another command in place of `claude` on any system; on Windows it is split by Windows' own rules and must name a program, not a batch file. `l5-plan`, `l5-run` and `l5-inspect` make this check before anything else — on Windows the lookup of `claude.exe` and the refusal of a batch file, on every system the reading of `L5_CLAUDE_COMMAND` — and refuse, saying why, where it fails, so nothing is reserved, approved, cut or recorded first.
- **Long paths.** A worktree's path can run past Windows' default limit of 260 characters. Turn long paths on once, in an elevated PowerShell, for both Windows and Git:

      New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
      git config --system core.longpaths true

The repository's `.gitattributes` checks every file out with Unix line endings, so a Windows checkout holds the same bytes as any other. The command `l5-plan` prints to run a story later, the one it prints to go back to a kept planning session, and the one it suggests for having a whole line planned as text are written for PowerShell on Windows, naming the interpreter, and for a POSIX shell elsewhere. The resume hint a stopped or paused run prints, `l5-run --story <id>`, names the script as on every system; on Windows, start it through `py`, as `py scripts\l5-run --story <id>`. Where Windows will not make a symlink, which needs Developer Mode or an elevated shell, the build state a worktree needs is linked in by a junction instead, and `l5-plan` and the run each say so.

## How runs log in

Every stage of a run is a separate Claude agent, started by the harness as its own `claude -p` process, and each one logs in with whatever login your machine has at that moment. If you rely on the login you use interactively, that login expires now and then and is refreshed in the background. When a refresh fails while runs are in flight, each of them stops in the stage it is running, because that stage's agent cannot log in, and nothing continues until someone logs in again. A run that stops this way is paused rather than failed (see **Pausing and resuming** under [What the harness does now](#what-the-harness-does-now)), but it still waits for you.

So give runs a **long-lived token** instead, and they stop depending on your interactive login.

**1. Create the token.** It needs a Claude subscription:

    claude setup-token

This prints a token. Treat it like a password: anyone holding it can use your subscription. Do not paste it into a chat, an issue or a commit.

**2. Store it somewhere safe.** Keep it in your operating system's secret store, and read it into your environment from your shell profile, so it is never written in plain text.

On macOS, store it in the Keychain. Put `-w` last, so `security` prompts for the token instead of taking it on the command line, where it would land in your shell history:

    security add-generic-password -a "$USER" -s claude-code-oauth-token -U -w

On Linux, store it with a Secret Service tool such as `secret-tool` (from libsecret), which also prompts for it:

    secret-tool store --label="Claude Code token for l5 runs" service claude-code-oauth-token

On Windows, store it with PowerShell's SecretManagement module and a vault such as SecretStore (`Install-Module Microsoft.PowerShell.SecretManagement, Microsoft.PowerShell.SecretStore`, then `Register-SecretVault -Name l5 -ModuleName Microsoft.PowerShell.SecretStore`), which prompts for it:

    Set-Secret -Name claude-code-oauth-token

If you have none of these, keep it in a file only you can read, outside any repository — for example, create `~/.config/l5/claude-token`, make it readable by you alone with `chmod 600` (on Windows, a file under your own profile folder, which other users cannot read), and paste the token into it with an editor.

**3. Hand it to runs.** The CLI reads the token from the `CLAUDE_CODE_OAUTH_TOKEN` environment variable. Export it in your shell profile (`~/.zshrc`, `~/.bashrc` or similar), so it is set in every shell you start `l5-plan` and `l5-run` from. Use the line that matches where you stored it:

    # macOS Keychain
    export CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -a "$USER" -s claude-code-oauth-token -w)"

    # Linux Secret Service
    export CLAUDE_CODE_OAUTH_TOKEN="$(secret-tool lookup service claude-code-oauth-token)"

    # A file only you can read
    export CLAUDE_CODE_OAUTH_TOKEN="$(cat ~/.config/l5/claude-token)"

On Windows, put the line in your PowerShell profile (the file `$PROFILE` names) instead:

    # PowerShell SecretManagement
    $env:CLAUDE_CODE_OAUTH_TOKEN = Get-Secret -Name claude-code-oauth-token -AsPlainText

    # A file only you can read
    $env:CLAUDE_CODE_OAUTH_TOKEN = (Get-Content "$HOME\.config\l5\claude-token" -Raw).Trim()

The harness never reads, stores or passes the token itself. It starts each agent with the environment it was started from — unchanged on macOS and Linux, and on Windows with only Claude Code's PowerShell tool turned off, so the Bash tool the harness's guard watches is the only shell an agent has — so the variable reaches every stage of every run. It also reaches any `claude` session you start from the same shell, which is harmless: it is your own login.

**4. Check it.** Open a new shell and run:

    claude auth status --text

It names `CLAUDE_CODE_OAUTH_TOKEN` as the token in use when the variable is set. If it does not, the variable is not reaching that shell.

**Where the token must never go.** Not into any repository, not into `.harness/config.yaml`, and not into anything a run commits — a run commits the working tree it ran in, so a file placed inside a repository can end up in a commit. Do not write the token itself into your shell profile either: the lines above fetch it each time a shell starts, so the profile holds no secret if it is ever shared or synced.

**When the token expires or is revoked.** A run whose agent cannot log in pauses at the stage it was in. Its console, its `events.log` and its pause commit say the agent could not log in and carry what the CLI reported; no retry is spent and nothing is escalated. Create a new token with `claude setup-token`, replace the stored one the same way you stored it, open a new shell so the variable is read again, and run `l5-run` with the story's brief key, or `l5-run --story <story-id>`, to continue the run from the stage it paused at. Running `l5-run` again before replacing the token pauses again at once and spends nothing.

## Scripts

All harness capabilities are invoked through `l5-` scripts in `scripts/`:

| Script | Purpose |
| --- | --- |
| `l5-init` | Initialize a `.harness/` structure in a target repository |
| `l5-plan` | Plan a story interactively, from request text or from a filed brief named by its key (`l5-plan 464`; `--brief` is still accepted), with options ahead of the key or the request or after it, as `l5-run`'s may be (`l5-plan 464 --workflow refactor-workflow`); ends on a numbered menu — read the full plan, approve and exit, approve and run, or reject — and commits and pushes the artifact on an approval. A session that ends with a draft and no story asks whether to go back to it, keep the draft or discard it; `--resume` goes back to a kept one, named by its brief key or with `--story` |
| `l5-run` | Execute an approved story through its workflow, named by its brief key (`l5-run 464`) or by its number with `--story`; at a terminal with neither, choose from a list of the stories it could act on. A run that completes pushes its story branch and confirms the remote holds it |
| `l5-status` | List every story in flight wherever its work lives, named by its brief with its number in parentheses (`-d` adds every story the repository knows), or one story's run, named by its brief key or with `--story` |
| `l5-assist` | Launch the interactive assist agent with harness context and the skills the harness ships |
| `l5-check` | Report whether a stage's required outputs are present, fresh and valid — the coordinator's own check, reachable while the turn is still open. It decides nothing |
| `l5-inspect` | Inspect a scope of the code deliberately and file what it finds as briefs |
| `l5-sync` | Drain the outbox, reporting what landed, what is pending, and what no sweep will clear on its own |
| `l5-prune` | Prune the cross-run history to `history_retention_days` on the default branch and commit the rewritten files; a run only reports what is past the bound |

Example:

    scripts/l5-plan "Add a --dry-run flag to l5-run"
    scripts/l5-plan 464                 # plan the brief filed under 464
    scripts/l5-plan --resume 464        # go back to its kept planning session
    scripts/l5-run 464                  # the story planned from brief 464
    scripts/l5-run --story story-001    # a story by its number
    scripts/l5-run                      # choose from a list, at a terminal
    scripts/l5-status

On Windows, start each script through Python, from PowerShell:

    py scripts\l5-plan "Add a --dry-run flag to l5-run"
    py scripts\l5-run 464
    py scripts\l5-status

### Configuration on more than one system

A team working on more than one system may need a key in `.harness/config.yaml` to differ by system — a test command naming its interpreter by a Windows path on Windows and a POSIX path elsewhere, say. Any key may be written for one system: a line keyed `test_command@windows` takes the place of `test_command` on Windows, and one keyed `test_command@posix` does on macOS and Linux, list keys included. The plain key is what a system reads where no line names it. The choice is made once, when the configuration is read, and a suffix naming neither system, or one on a key the harness does not read, refuses the run on every system, naming the key — so a mistyped line for the other system is caught on yours.

The harness does not translate a configured command for Windows. A command that is a bash script, such as the reference tracker command `.harness/scripts/github.sh`, runs there by naming Git Bash's `bash` in a line of its own:

    sync_command: .harness/scripts/github.sh sync
    sync_command@windows: "C:/Program Files/Git/bin/bash.exe" .harness/scripts/github.sh sync

The tracker script also needs `jq` and the GitHub CLI on PATH, on every system.

## Layout

    workflows/       workflow definitions: stages, artifact routes, retry rules
    schemas/         JSON Schemas for the structured artifacts, plus their manifest
    prompts/         reusable agent prompt templates ({{placeholder}} injection)
    plugin/          the skills the harness loads into the sessions it starts
    orchestration/   the Story Coordinator and its supporting modules
    rules/           execution rules enforced by the coordinator
    scripts/         thin l5- entry points
    hooks/           the deny-only tool guard each invocation carries, and the
                     turn-end check that asks a stage for the outputs it owes
    templates/       starter files l5-init copies into a new target repository
    tests/           the coordinator's test suite, run without model calls
    .harness/        target-repository state: config, standards, stories and
                     the architecture documents under docs/; plus runs, logs
                     and the outbox queue, which are gitignored execution state

The harness pieces are reusable across target repositories. The `.harness/` directory is target-repository state; run `l5-init` to create it in any other repository you want the harness to work on.

This repository is both the harness repository and its own first target repository. Every demo story is a real harness feature, so the harness participates in building itself from the start.

**Looking for the architecture document?** It is [`.harness/docs/ARCHITECTURE.md`](.harness/docs/ARCHITECTURE.md), not a top-level `docs/`. Its location is a configuration value rather than a fixed part of the layout: `architecture_docs` in `.harness/config.yaml` names it, and the coordinator injects whatever that key names into the implementer's context on every run. The key may name more than one document, and this repository also names [`.harness/docs/model-accounts.md`](.harness/docs/model-accounts.md), a design written before it is built. A configured document may carry sections marked planned, which state what the harness is designed to do rather than what it does, and which are kept as written until a story builds them; how a section is marked planned or built, and what a run may do to a planned one, is stated once in [`prompts/section-status-layer.md`](prompts/section-status-layer.md). A section carrying no mark is maintained as before. It sits beside `.harness/standards/` because both are agent context, and a target repository is free to keep them elsewhere.

## How a story runs

1. **Plan.** `l5-plan` interviews you, writes the story artifact, and offers a numbered menu: read the full plan, approve and exit, approve and run, or reject. An approval validates, commits and pushes it, and approve and run starts the run.
2. **Enter.** `l5-run` hands the story to the Story Coordinator, which stands the run on a story branch in a worktree of its own and creates a run directory under `.harness/runs/<story-id>/`.
3. **Advance.** The coordinator walks the workflow's stages, assembling context, rendering the stage prompt and invoking the agent. After each turn it checks what the stage produced: the required artifacts are present, they were written by this attempt, they satisfy their schemas, and what the stage changed is what it was allowed to change.
4. **Judge.** The documenter runs before verification, so what it writes is judged rather than taken on trust. Where the workflow declares an inspection, as each shipped workflow does, the story's change is inspected before the verifier on every attempt, and what it finds about the change is handed to the verifier. The verifier writes a verdict; the coordinator routes from it.
5. **Repair or retry.** A failing verdict routes to the stage that owns the defect. A passing verdict carrying small findings re-enters a stage to act on them without spending a retry. A stage that failed mechanically runs again in place.
6. **Confirm.** On a passing verdict the suite runs again in a fresh clone with the story committed, because the working tree is the one place that commit does not yet exist.
7. **Inspect or file.** Where the workflow declares no inspection before the verifier, the completed story is inspected once, after its completion commit, and what it finds is filed. Where it declares one, nothing is inspected again here: what the inspections found about the code around the change, and what the verifier left unfixed, is filed once, from the final attempt.
8. **Push.** Once its last commit is made, a completed run pushes its story branch to the remote — never forcing — and reads the remote's tip back to confirm the push landed. Where it did not, the run still completes, but it says why on the terminal, in its event log and in its completion report, names the commits the remote does not hold and the command that sends them, and does not tell the tracker the story is ready to merge. Where the push landed and a `suite_pass_command` is configured, the run then publishes the passing whole-suite run its fresh-clone check made — but only where that check ran the whole suite on exactly the files the pushed commit holds outside the harness's record directories — so your CI can trust that pass instead of running the suite again; see [Letting CI trust a pass the harness already made](#letting-ci-trust-a-pass-the-harness-already-made). What became of the publish is one line on the terminal, and it refuses nothing. A run that escalates or pauses pushes nothing and publishes nothing. Opening and merging the pull request stay with you.

Every one of these steps has a reason, a boundary and a set of things it deliberately does not do. Those are in [`.harness/docs/ARCHITECTURE.md`](.harness/docs/ARCHITECTURE.md), which the documenter maintains as a stage of every run.

## Letting CI trust a pass the harness already made

Before a story's branch can be merged, the harness has already run your whole suite on it, in a fresh clone with the story committed. Without this section's setup your CI runs the suite again on the pull request and again after the merge, usually on exactly the same files. With it, one passing run counts wherever it happened: the harness records its pass on the commit it pushed, your CI looks for a trusted pass of exactly the files it would test, and it runs the suite only where it finds none.

**What a pass vouches for.** When the fresh-clone check's suite passes, the harness writes down git's tree hash of the files it tested and a *fingerprint*: that tree with the harness's record directories left out — the history, run and log directories your configuration names (`history_dir`, `runs_dir`, `logs_dir`, or their defaults under `.harness/`), wherever they lie beneath the repository root. The harness writes those directories after its suite has run, so a pushed commit with the same fingerprint holds exactly the files that were tested. That is only true if **your suite never reads those directories** — a test that read `.harness/history/` could pass on the tested files and fail on the pushed ones, and the pass would vouch for something it did not test. One changed character anywhere else changes the fingerprint, so a needed run is never skipped. The pass also records the first line your test runner printed when asked `--version`, and the publish skips a run that was narrowed to part of the suite or that failed.

**Configuring the publish.** Name the command in `.harness/config.yaml`:

    suite_pass_command: .harness/scripts/github.sh pass

`l5-init` installs `.harness/scripts/github.sh`. Its `pass` job puts a commit status, under the context `l5/suite-pass`, on the pushed commit in the repository the push landed on, with a text naming the tree and the runner's version. It runs `gh`, so the account `gh` is authenticated as must be allowed to write commit statuses on the repository — on GitHub that is write access to the repository, or for a fine-grained token the *Commit statuses: read and write* permission. `suite_pass_timeout_seconds` bounds how long the command may run (60 seconds unset). With no `suite_pass_command` configured, nothing is invoked and nothing is said. A command that fails or times out changes nothing about the run: it is reported in one line on the terminal and the run completes as it would have. Nothing is published for a push that did not land or a repository with no remote, because a status can only go on a commit the remote holds; a branch you push later by hand carries no record, and CI simply runs the suite for it.

**Making CI honour a pass.** This repository's own [`.github/workflows/tests.yml`](.github/workflows/tests.yml) is the reference. It is one job, named `tests`, on the oldest interpreter the project supports. It works out the tree it would test — the merge commit's for a pull request, the pushed commit's for a push — and runs `.harness/scripts/github.sh lookup`, handing it that tree, a required version prefix and the commits to look on: the pull request's head commit, or for a push the pushed commit, its parents and the heads of the pull requests associated with it, which covers merge, squash and rebase merges. Where the lookup finds a trusted pass the job succeeds without installing or running anything and names the record it trusted. Otherwise it runs the suite and, on a first-attempt pass, records its own pass through the same `pass` job, so the push after merging a pull request it already tested is skipped too. Any failure to look runs the suite, and a record it cannot post — as with the read-only token a contributor's fork gets — is a warning that changes nothing. The job's permissions are `contents: read`, `statuses: write` and `pull-requests: read`, and it hands `gh` the job's own token.

**A pass counts only on the interpreter version CI runs.** The workflow requires the pass's runner version to begin with its own interpreter's major and minor version, so a pass the harness made under a different version is not trusted and the suite runs. Point the harness's fresh-clone check at the same version CI uses — this repository sets `verification_runner` to a 3.10 interpreter and runs CI on 3.10. A pass recorded without a version, because the runner did not answer `--version`, is never trusted by a workflow that requires one.

**Naming trusted accounts.** The lookup trusts a pass only where it is a status in the repository it was asked about, under the `l5/suite-pass` context, in the success state, whose text names exactly the tree asked about and the required version — and whose creator is the repository's owner, GitHub's Actions bot (`github-actions[bot]`), or an account you name. A contributor's fork cannot post a status in your repository, so it cannot make a pass the lookup trusts. An organisation cannot post a status itself, so an organisation-owned repository names the accounts that post its passes in `L5_PASS_TRUSTED_ACCOUNTS`, space-separated, at the top of its copy of `.harness/scripts/github.sh` or in the environment the lookup runs in.

**Requiring the check before merging is your decision.** Nothing here makes GitHub's merge button wait for the `tests` check. If you want it to, make that check required: in the repository's settings, add a branch protection rule or a ruleset for `main` that requires the status check `tests` to pass, or from the command line, for example `gh api --method PUT repos/OWNER/REPO/branches/main/protection --input protection.json` with a body whose `required_status_checks.contexts` lists `tests`. Then a pull request cannot be merged until the check is green. On a private repository this needs a paid GitHub plan. Without it, whoever merges is responsible for waiting until the `tests` check is green.

## Tests

The Story Coordinator is deterministic and fully unit-tested without any model calls (a fake runner plays back scripted stage artifacts). Run the suite with:

    .venv/bin/python -m pytest tests/ -q -n auto

The harness's own gates — the revert check, the coordinator's suite run in the tree, and the clean-clone check — run the command `test_command` in `.harness/config.yaml` names, so running that command is running what a gate runs. The command above runs the same suite and is not a copy of the configured one, which can carry options of its own. `-n auto` reads the core count of whatever machine it lands on, so no core count is written down anywhere.

The dependencies that command needs are declared in `requirements-dev.txt`, and it has to be installed into **both** interpreters this repository configures — the one you run the suite in and the one `verification_runner` names:

    .venv/bin/pip install -r requirements-dev.txt
    .venv310/bin/pip install -r requirements-dev.txt

Install it into only the first and your local suite is green while the clean-clone check dies on an unrecognized argument, because that check runs the same command under the second interpreter. That is the failure this instruction exists to prevent.

A test that asserts something is *absent* carries a demonstration that it can fail: the same check, run again over a case where the thing it looks for is present. That negative case is a mutation of a shipped file or of the reader, read back through the same reader the positive assertion runs — never a string the test built by concatenating the searched-for text onto it, which asserts a property of Python and stays green through any edit to the subject. A standing check reports that shape rather than leaving it to the rule: a test that plants a phrase into a value and then asserts that same phrase against that same value, without handing the result to the check it claims to demonstrate, is named by the suite. It reads what a test does rather than what it calls itself, so a control that never uses the word "control" carries no exemption.

## Contributing and feedback

This repository tracks the book through level 3, so its scope is what Part 3 and Appendix A describe. Small fixes — genuine bugs, or errors in the code and its docs — are welcome via pull request. Improvements the book's roadmap calls for are welcome as issues; they are best planned and executed through the harness itself, which is the whole point of it. Changes that would take the harness past level 3, or in a direction the book does not argue for, are out of scope here.

Found a bug in the harness code? Open a GitHub issue. For anything about the **book's content** — typos, unclear passages, errata — please use the feedback form at [agenticprogrammingbook.com/feedback](https://agenticprogrammingbook.com/feedback) rather than GitHub Issues.
