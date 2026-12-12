# level-five (l5)

[![tests](https://github.com/jerodw/level-five/actions/workflows/tests.yml/badge.svg)](https://github.com/jerodw/level-five/actions/workflows/tests.yml)
[![windows](https://github.com/jerodw/level-five/actions/workflows/windows.yml/badge.svg)](https://github.com/jerodw/level-five/actions/workflows/windows.yml)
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

Everything below arrived as a story the harness planned, executed, verified and documented itself. Where the book argues for a capability, the chapter is named. The largest addition since the appendix is inspection: every story's change is read by a second agent before it is judged.

**Planning.** `l5-plan` interviews you and turns a request into a story plan. The request can be typed text or a brief the harness filed earlier, named by its key (`l5-plan 464`). Before writing the plan, the session settles which workflow the work belongs under, sweeps the code, documents and tests for everything the change touches, and works through a standing set of questions about what the change could break. A problem it finds in the part of the system the story changes becomes part of the story. Anything left out is listed with your reason, and a gap the plan leaves is filed as a brief. The session ends on a short screen and a menu: read the full plan, approve, approve and run, or reject. Approving commits and pushes the plan. A session that ends with only a draft can be kept and gone back to. *(Ch. 15, Ch. 18)*

**Execution.** The Story Coordinator walks a story through its workflow's stages (implementer, tester, documenter, verifier), assembling each stage's context, rendering its prompt and invoking the agent headlessly. Two workflows ship: one for stories, and one for refactors, whose claim is that behaviour is unchanged. Each run works on its own branch in its own worktree, so several stories can run at once, and their test suites share the machine rather than taking turns. *(Ch. 12–17, Ch. 19)*

**Governance.** Each writing stage declares what it may change: the tester only the tests, the documenter only the architecture documents, and the implementer may not create tests. After every turn the coordinator checks what that turn actually changed. An edit outside a stage's limits is undone where the suite passes without it, and handed to the stage that owns that work where it does not, because a stage may not write the tests that judge its own code. Each invocation also carries a deny-only tool guard. *(Ch. 15, Ch. 18)*

**Verification and routing.** The verifier judges the work against the plan, the repository's standards and the evidence, and the coordinator routes from its verdict: advance, retry, or escalate. A retry goes to the stage that owns the defect, carrying guidance on what to fix. A verdict may also say that no retry can finish the work, which escalates without spending one, and may name the stage the work should resume at once the blocker is cleared. Smaller findings on a passing verdict are fixed in the run without spending a retry. Where a fix needs a design choice the plan left open, the verifier makes it only where an existing source settles it, such as a standard, the architecture document or how the code already solves the same problem, and the decision is recorded for your review. The exception is the unfinished edge of code the story itself wrote: there the harness checkpoints the work first and keeps the repair only if it touched nothing older. Before each verification the suite runs once in a fresh clone with the story committed, and the verifier judges its result; nothing runs the suite after the verdict, and a completed run pushes its branch. *(Ch. 17–18)*

**Inspection.** Before the verifier judges a story, the Inspector, an agent of its own, reads the story's change: the files it changed, the architecture documents it changed, and what sits directly beside them. Findings about the story's own change go to the verifier as evidence, and the run fixes them itself, by a retry or a repair pass. Findings about the code around the change, and anything the run could not fix, are filed as briefs when the run completes. Each brief opens in plain English and carries a category, a severity, a confidence, the area of the system it concerns and the verifier's judgement of it, so it lands in the backlog already triaged. No finding goes quiet: the completion report says which were fixed, which were filed and why, and which were dropped, and a damaged record costs only the findings it could not read. Sections of a design document marked planned are kept as intent rather than reported as drift. `l5-inspect` runs the same inspection over any part of the code on demand. One works in a working tree at a time, and not beside a run working in the same tree, since the two would share one findings file; inspections in different working trees go side by side. What an inspection spends is recorded, but never counted against the run's spending limit. *(Ch. 18)*

**Pausing and resuming.** A run whose agent hits a usage limit or cannot log in pauses instead of failing: no retry is spent and the work is committed. At a terminal, a usage limit offers to wait for the reset, stop, or carry on now; a login pause says to log in again and re-run. Running `l5-run` for the story again picks up where it stopped, whether it paused, escalated, could not run a check, ran out of disk or lost its process. An escalated run resumes at the stage it stopped at, or, where the verifier named the stage the work picks up at, at that one; `--stage` overrides either. The stage it resumes in is told why it is running and what is still outstanding, and an inspection a pause may have interrupted is made again. Every resume, a wait in place after a usage limit included, records who asked for it, and none changes who the run records as having started it. A lock keeps two processes from running the same story, and `l5-run` and `l5-inspect` keep the machine from idle sleep while they work, on macOS, Linux and Windows alike. *(Ch. 19)*

**The outbox.** Work to file externally goes to a durable local queue first and reaches a tracker on a sweep, so a provider that is slow or unreachable can never turn a finished story into a failed one. Entries are deduplicated, and a partly-filed entry says so. *(Ch. 17)*

**Observability.** `l5-status` lists every story in flight, named by the brief it was planned from, and says where each one is: being planned, waiting for approval, running and at which stage, stopped because its process has gone, paused, escalated, or waiting to be merged. `l5-watch` follows the live output of everything running in the repository at once, whichever working tree each run is in: what each run records, what its agents say and do, and what its test suite prints, as it happens, on lines that each open with the date and time of what they say, in the form the run's events use, and then the story they came from, with the inspections `l5-inspect` is making beside them. It picks up what starts while it watches, says how each run ended, and says that something is still going when it has been quiet for a while. Given a brief key or `--story` it follows that run alone and ends when the run does; `--inspections` follows inspections alone, and `--events` leaves out what agents and suites print. It changes nothing, so closing it stops nothing. What `l5-run` itself prints is a short account meant to be glanced at, not its events: a header naming the story, its workflow, branch and working folder, how long the story should take from the history of earlier runs, and where the rest is — the `l5-watch` command for the story and the run's `events.log`; one line as each step starts, with its expected time, and one as it ends, with a symbol for how it ended, how long it took and what it cost; a short line for what each check inside a stage decided and for each time the run goes back for another pass, saying why, how much there is to fix and how much of its allowance that uses; a line now and then while a step runs long; problems printed whole; and, however the run ends — Ctrl-C included, which prints no traceback — a summary table of its steps that says what to do next. Colour and symbols appear only where the terminal can show them. Every event a run records stays in its `events.log` word for word, and `l5-watch --events` shows them as they are written; nothing makes `l5-run` print them all. Every run keeps its state, an event log, its retries, its costs and each stage's artifacts. A run records who started it and who last resumed it, and a planning session who started it: the person named with `--requested-by`, or else the repository's git identity, or that no identity was given, each saying which it was. The committed history keeps a line for each start and each resume of a run, an approved plan's conferring record names who started its planning session, and `l5-status <story>` shows who started the run and who last resumed it. The identity is attribution, not authentication: nothing is decided from it, and nothing is refused for lacking one. A completed run's report says what became of every finding and lists every decision it made on your behalf, costliest to get wrong first. *(Ch. 18)*

## What's next

The roadmap, in the order it is being worked:

- **Multiple models and providers**, with each workflow stage able to use its own *(from Ch. 16)*.
- **Configured test runners**, so a story's test runs can go somewhere other than the machine the story runs on, chosen through an adapter the way the tracker is. Planned runners:
  - **Local**, the default, running every test where and how it runs today.
  - **AWS Batch on Fargate**, splitting the whole suite across many containers so several stories running at once no longer compete for one machine.
- **Remote harness execution** *(from Ch. 13)*.
- **Story review and pull request creation** as part of the story and refactor workflows.
- **A mobile app**, in a separate git repository, for watching and steering the harness's work from a phone.

Further out, from Chapters 18 and 19: a fuller hook-based tool policy in place of the static `allowed_tools` allowlist, an adjudicator, and a real initialization library.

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
- The GitHub CLI (`gh`), logged in with `gh auth login`, where your configuration names the GitHub tracker adapter. Nothing else is needed for it — no bash and no jq. Moving items across a project board also needs gh's `project` permission, which a plain `gh auth login` does not grant: add it with `gh auth refresh -s project`.
- The GitLab CLI (`glab`), logged in with `glab auth login` or given a token in `GITLAB_TOKEN`, where your configuration names the GitLab tracker adapter — see [Setting up GitLab](#setting-up-gitlab). Nothing else is needed for it either.
- Optionally, an OpenSSH client (`ssh`), which either adapter starts for one thing only: where a completed run's push went over SSH, it asks `ssh` which server the push address's host stands for, never connecting, so a nickname from your SSH settings, such as `git@github-work:org/repo.git`, reaches the real server, as it does for `gh` and `glab`. Without one, the host is read as written, except that GitHub's and GitLab's servers for SSH over port 443 still read as github.com and gitlab.com, and a pass that fails, or a lookup that finds no pass, says that `ssh` gave no answer.

The harness itself has no third-party runtime dependency — it uses only the Python standard library. Running its test suite needs what `requirements-dev.txt` declares; see [Tests](#tests).

### On Windows

- **Python 3.10 or later** from python.org or the Microsoft Store, with the `py` launcher. The harness starts its own scripts and hooks through the interpreter running it, never by their first line, which Windows does not read, so every script is run as `py scripts\l5-run 464` rather than by its name.
- **Git for Windows.** Claude Code runs its Bash tool and its hook commands through Git Bash on Windows, so a stage's commands and the harness's hooks need it. The tracker adapters do not need it: the GitHub adapter runs `gh` directly and the GitLab adapter runs `glab` directly. Like `claude`, `gh` is looked for as `gh.exe` on PATH alone and never as a batch file, and `L5_GH_COMMAND` names a command to start in its place on any system; `glab` is found by the same rule, as `glab.exe`, with `L5_GLAB_COMMAND` in place of `L5_GH_COMMAND`, and so is `ssh`, as the `ssh.exe` of the OpenSSH Client Windows ships, with `L5_SSH_COMMAND` — which is also how, on any system, you point the harness at an SSH command reading settings of your own.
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
| `l5-init` | Set a target repository up with a `.harness/` structure, or, run again in one already set up, install the list of brief kinds its configuration names and its tracker adapter's workflow where either is missing; ask which tracker it uses where none is set up (`--tracker` answers without a terminal); either way, list what it still has to fill in and what its tracker still needs |
| `l5-plan` | Plan a story interactively, from request text or a filed brief named by its key (`l5-plan 464`); approving commits and pushes the plan. `--resume` goes back to a session that was kept with only a draft. `--requested-by "Name <email>"` names the person the session is asked for, recorded as its starter in place of the repository's git identity and passed on to the run approve and run starts |
| `l5-run` | Execute an approved story through its workflow, named by its brief key (`l5-run 464`) or with `--story`, or chosen from a list at a terminal; a completed run pushes its branch. `--requested-by "Name <email>"` names the person a start or a resume is asked for, recorded in place of the repository's git identity |
| `l5-status` | List every story in flight, or show one story's run |
| `l5-watch` | Follow the live output of every run and inspection going in the repository, or of one story's run, named by its brief key (`l5-watch 464`) or with `--story`, until it ends. `--inspections` follows inspections alone; `--events` leaves out what agents and test suites print. Ctrl-C ends it and stops nothing it was following |
| `l5-assist` | Launch the interactive assist agent with harness context and the skills the harness ships |
| `l5-check` | Report whether a stage's required outputs are present, fresh and valid — the coordinator's own check, reachable while the turn is still open. It decides nothing |
| `l5-inspect` | Inspect a scope of the code deliberately and file what it finds as briefs |
| `l5-sync` | Drain the outbox, reporting what landed, what is pending, and what no sweep will clear on its own |
| `l5-tracker` | Look up or record a passing suite run through the configured tracker adapter (`lookup`, `pass`), or close the brief of every story a push to the default branch brought (`close`); what a repository's CI runs, from a checkout of the harness |
| `l5-reconcile` | Compare each story in flight with its item on the board and report every item that is not where the story's own record puts it, or that lacks the copy of its story's plan; `--apply` moves each one that is behind forward and puts each missing copy back, which is also how a branch you pushed by hand reaches planned or ready to merge |
| `l5-prune` | Prune the cross-run history to `history_retention_days` on the default branch and commit the rewritten files; a run only reports what is past the bound |

Example:

    scripts/l5-init --tracker github    # set up, its tracker GitHub's adapter
    scripts/l5-plan "Add a --dry-run flag to l5-run"
    scripts/l5-plan 464                 # plan the brief filed under 464
    scripts/l5-plan --resume 464        # go back to its kept planning session
    scripts/l5-run 464                  # the story planned from brief 464
    scripts/l5-run --story story-001    # a story by its number
    scripts/l5-run                      # choose from a list, at a terminal
    scripts/l5-status
    scripts/l5-watch                    # follow everything running here
    scripts/l5-watch 464                # follow one run until it ends
    scripts/l5-reconcile --apply        # catch each card up with its story

On Windows, start each script through Python, from PowerShell:

    py scripts\l5-plan "Add a --dry-run flag to l5-run"
    py scripts\l5-run 464
    py scripts\l5-status
    py scripts\l5-watch
    py scripts\l5-watch 464
    py scripts\l5-reconcile --apply

### Configuration on more than one system

A team working on more than one system may need a key in `.harness/config.yaml` to differ by system — a test command naming its interpreter by a Windows path on Windows and a POSIX path elsewhere, say. Any key may be written for one system: a line keyed `test_command@windows` takes the place of `test_command` on Windows, and one keyed `test_command@posix` does on macOS and Linux, list keys included. The plain key is what a system reads where no line names it. The choice is made once, when the configuration is read, and a suffix naming neither system, or one on a key the harness does not read, refuses the run on every system, naming the key — so a mistyped line for the other system is caught on yours.

A block may be written for one system the same way: a `tracker@windows` block takes the place of the `tracker` block whole on Windows. The harness does not translate a configured command for Windows. A command that is a bash script runs there by naming Git Bash's `bash` in a line of its own:

    sync_command: ./file-one-entry.sh
    sync_command@windows: "C:/Program Files/Git/bin/bash.exe" ./file-one-entry.sh

### A list setting takes one entry per line

A setting the configuration schema declares as a list — `allowed_tools`, `architecture_docs` and `source_dirs` — is written as its key with nothing after it and each entry on its own `- ` line beneath it. Written as one value on the key's line (`source_dirs: src/`), it would be read letter by letter, so `l5-run`, `l5-plan` (starting a session or resuming one) and `l5-inspect` refuse it before any work, naming the setting and saying how to write it, and `l5-init` lists it as unusable. The key with nothing after it and nothing beneath it is an empty list, which is not refused.

### Your tracker

The harness files briefs, asks what is already filed, publishes planned stories onto their items and moves them across a board, reads back for `l5-reconcile` a card's column and which stories' plans it carries a copy of, records passing suite runs and closes a merged story's brief — all through your tracker, and only once you opt in. The harness ships two tracker adapters, GitHub's and GitLab's, and a repository names one in a `tracker` block in `.harness/config.yaml`.

**`l5-init` asks which tracker the repository uses.** Where the configuration sets no tracker up — no `tracker` block and none of the four command keys, for any system — `l5-init` asks at a terminal before it writes anything. The answers are each adapter the harness ships (`github`, `gitlab`), `commands` for the repository's own tracker commands, and `none` for now. `--tracker <answer>` answers it without a terminal, and any other word is refused, listing the answers, with nothing written. With no terminal and no `--tracker`, and at the end of input, the answer is `none`, and `l5-init` says so and how to choose; an interrupt at the question writes nothing. Choosing an adapter writes that adapter's own block into the configuration, beneath the line the starter configuration marks for it (or, in a configuration without that line, at its end): every setting the adapter declares, at its default, with what it does written above it, and above the block what the adapter needs to run. Choosing `commands` writes nothing and names the line of each command key to fill in; choosing `none` writes nothing. Where a tracker is already set up nothing is asked: `--tracker` naming that tracker changes nothing and says so, and naming another is refused with nothing written, because briefs already filed stay on the tracker they were filed on — a switch is an edit you make yourself.

A GitHub repository's block names GitHub's adapter, with the settings it changes from their defaults:

    tracker:
      adapter: github
      project: 1
      new_item_column: Inbox

A project on gitlab.com or a self-managed GitLab names GitLab's (see [Setting up GitLab](#setting-up-gitlab)):

    tracker:
      adapter: gitlab
      status_scope: status
      new_item_column: Inbox

Each setting an adapter declares is stated once, in that adapter's own declaration, and the block `l5-init` writes is composed from it, so the starter configuration carries no adapter's settings. A setting you leave out takes its default, so `adapter: github` or `adapter: gitlab` alone works. A setting the adapter does not declare, a value of the wrong kind, a value outside the choices a setting offers, or an adapter the harness does not ship is refused before any work starts, naming it. A tracker no adapter covers is reached through four command keys instead — `sync_command`, `filed_query_command`, `item_update_command` and `suite_pass_command` — whose contracts the starter configuration states. A configuration naming an adapter together with any of those keys is refused, naming each one, because the jobs must agree about the markers an item carries.

**Changing where a brief's details are held.** Each part of a brief's classification — its kind, severity, confidence, effort, workflow and area — is held in the board field or the label scope its setting names (`severity_field`, `severity_scope` and the like), and in the issue's own text, or for the kind its own label, where that setting is empty or, on GitHub, no `project` is set. A brief keeps each part where the settings held it when it was filed: changing or emptying one of these settings, or naming another project, moves nothing already filed. Planning from an older brief then looks where the settings point now, and where a part it needs is found nowhere, `l5-plan` refuses the brief naming each such part and where it was looked for. Put the setting back, or give the values where the settings look now. A brief still waiting to be filed when a setting is emptied is the exception: it is filed with that part in the issue's text. On GitHub a field must be single-select; a brief waits, pending, while its board lacks the field or the option, or holds the field as another type.

**What reaches a story's card.** Once an approved plan's push has landed, the plan is copied onto its brief's item, and the card is moved to Planned in a request of its own, so the move lands whether or not the copy does, and you are told each outcome. A plan too long for the item — GitHub and GitLab each state the most an issue's body may hold, and the adapter holds to it — is copied as its opening paragraphs and a link to the committed plan at the revision it was pushed at. The card moves to In progress when a run starts and to Ready to merge when a finished run's branch has reached the remote. The copy and each move are best-effort: one that fails is a printed line, and a run never reads the board back. An approval whose push failed tells the card nothing, because the plan then exists only in your clone, and says so; a finished run whose push failed holds Ready to merge back and says so. Either way, once you push the branch yourself, `l5-reconcile --apply` catches the card up, because nothing tells the board on its own. In a repository with no remote an approval has nowhere to push, so `l5-reconcile --apply` is how a card there gets its copy and reaches Planned.

**`l5-reconcile` puts each card where its story is, and puts back a plan's copy its card is missing.** It lists the stories `l5-status` lists and works out where each one's card belongs: planning while it is being planned or waits for approval; planned once it is approved and the remote holds its plan; in progress once its run has begun; and ready to merge once its run finished and the remote holds the finished branch. A repository with no remote has nothing to wait for, so there approved is planned and finished is ready to merge. Where the branch has not reached the remote the card belongs a step behind, at planning or in progress, and its line says what it waits on. It reads each card through the adapter without changing it, and reports every card that disagrees, expected against actual, and every card lacking the copy of a plan the remote holds, whatever its column and whether or not a board is configured. With `--apply` it puts each missing copy back, the same copy an approval would have put there, and moves each card that is behind forward, through the same move a run makes, whether or not the copy succeeded. A closed issue is reported and left alone. A card ahead of its story, and a card two stories in flight both record, get their own story's copy and are reported and not moved. A second run writes nothing. It writes nothing to git and never fetches. It exits non-zero where a read, a copy or a move failed, after comparing the rest, and refuses before anything where no adapter is named: a repository reaching its tracker through command keys cannot use it, as with `l5-tracker`. Each read is held to `item_update_timeout_seconds`.

**What the tracker still needs.** Each run of `l5-init` ends, where an adapter is set up, with the adapter's own list of what its tracker still needs, each item with what goes wrong until it is done and where to do it. On the run that writes the block the list is read from the settings alone; on every later run it is checked against the live tracker, at a terminal or not, and a check the adapter could not make is reported as not checked, never as met. A live check only reads. GitHub's list names no board, each empty classification field, an empty review column or empty deferring categories while routing is on, every configured field, the Status field included, that the board lacks or holds as a type other than single-select, every configured column the board's Status field has no option for (exactly as spelled, with the options the board has), every value a classification field has no option for where the harness knows which values that part of a brief may have (the kinds your list of brief kinds declares, the severities, confidences and efforts a brief may carry, and the workflows the harness defines, but not the area, whose names are yours), the board's *Item closed* automation where it is off (turn it on from the project's ⋯ menu, then Workflows, and set its Status to Done, which GitHub's API does not show), the *Pull request linked to issue* and *Pull request merged* automations where they are on (they drive a card's Status from its linked pull request and fight the harness's moves), copied close-brief files the workflow below replaces, an unset `L5_HARNESS_REPOSITORY` variable where that workflow is installed (held neither by the repository's own Actions variables nor by its organization's shared with it, either of which the workflow reads), and a configured `base_branch` that is not the repository's default branch. The adapter cannot change a board automation: GitHub's API offers no way to. GitLab's list names an empty `status_scope`, the same routing gaps, each empty classification scope, and every configured column whose status label has no list on any of the project's boards. A setup job that fails, cannot start or runs past its bound is said in one line, and `l5-init` still succeeds. Under command keys, `l5-init` says the harness has no list for such a tracker.

### Closing a merged story's brief

Once a story's plan reaches the default branch, the brief it was planned from is closed — on by default, through `l5-tracker close --before <commit> --after <commit>`, which a repository's CI runs on every push to its default branch. It reads the stories whose plan the push brought. Each of the two commits is read with the configuration it holds itself: its stories directory is the one that commit's own `.harness/config.yaml` names in `stories_dir`, or `.harness/stories` where the commit holds no configuration, and a story was brought by the push where its artifact's name is in the later commit's stories directory and not in the earlier commit's. So a push that only moves the stories directory brings no story and closes again no brief someone reopened, while a story whose plan lands in that same push still has its brief closed; a story merged into another story's branch closes nothing until that branch reaches the default branch, a merge carrying several stories closes each one's brief, and every merge style, a push made without a pull request included, closes alike. The configuration of the checkout the command runs in supplies the `tracker` block and the bound below, and not the stories directory. Only a brief in the repository itself is closed: one recorded as another repository's issue address stays open. Nothing else is written on the issue — no comment, no closing keyword and no link from the pull request, because a linked pull request drives the card's Status and fights the harness's own moves. The harness never moves a card to Done itself; the tracker's own automation does that once the issue is closed. Each story's outcome is one line; the command exits zero for a story recording no brief, a brief elsewhere, one already closed, closing switched off and a branch's first push, and non-zero, after trying every other story, for a refused close, a state it could not read or an artifact it cannot read as a story. It exits non-zero and closes nothing, naming the commit, for a commit git cannot read, a commit written as an option, which reaches no git command, and a commit whose configuration is not UTF-8 text or names as its stories directory something that is not one directory, such as a list. Each close is held to `item_update_timeout_seconds` (60 seconds unset).

**Turning it off.** `close_merged_briefs: no` in the `tracker` block closes nothing. Unset, it reads `yes`.

**On GitHub,** `l5-init` installs `.github/workflows/l5-close-merged-briefs.yml` wherever the tracker is GitHub's adapter and `close_merged_briefs` reads `yes`, on the first run and every later one where nothing is at that path. It never overwrites the file, and with `close_merged_briefs: no` written a deleted copy is not installed again. The workflow runs on a push to the repository's default branch and nothing else, asks for `contents: read` and `issues: write` and nothing more, and hands the push's commits to `l5-tracker close` through the environment. It checks the harness out from the repository the `L5_HARNESS_REPOSITORY` Actions variable names, as `owner/name` — set it in the repository's Settings, then Secrets and variables, then Actions, or once for an organization as a variable shared with the repository — and, where that repository is private, with the `L5_HARNESS_TOKEN` secret, a token that can read it. Where the variable is unset it checks the repository itself out as the harness, which is right only for the harness's own repository, and fails with a sentence naming the variable where that holds no harness. Where `base_branch` is not the default branch, edit the job's `if:` guard to name it.

**Which revision of the harness the workflow runs.** The optional `L5_HARNESS_REF` Actions variable names the revision of the harness that checkout takes: a branch, a tag or a full commit SHA. Set it where you set `L5_HARNESS_REPOSITORY`, among the repository's Actions variables or as an organization variable shared with the repository. The revision it names must have `l5-tracker close`, which exits with its usage where it does not; a value naming no revision fails the checkout in its own words, and a revision holding no `scripts/l5-tracker` fails the workflow with a sentence naming both variables. While `L5_HARNESS_REF` is unset the checkout is given no revision, so it takes the harness repository's default branch as it stands at the moment of each push, or, in the harness's own repository, the pushed commit. That checkout runs with the workflow's permission to close the repository's issues, so while the variable is unset a change to the harness's default branch reaches the repository's next merge with no step on its side; name a tag or a commit to choose when a change to the harness reaches it. A copy of the workflow installed before the variable existed has no `ref:` line in its harness checkout, so it checks out the default branch whatever the variable says. Replace it by deleting `.github/workflows/l5-close-merged-briefs.yml` and running `l5-init` again, or add the line `ref: ${{ vars.L5_HARNESS_REF }}` beneath the `repository:` line of the step that checks out the harness.

**On GitLab,** run the same command in a job of your own on pushes to the default branch; the token is the masked `GITLAB_TOKEN` from [Setting up GitLab](#setting-up-gitlab), whose account must be allowed to close the project's issues, and `L5_HARNESS_URL`, `L5_HARNESS_REF` and `L5_CI_IMAGE` are the variables the CI job in [On GitLab](#on-gitlab) uses. `L5_HARNESS_REF` is an optional CI/CD variable naming the revision of the harness the job fetches, a branch, a tag or a full commit SHA, which must have `l5-tracker close`; while it is unset the job runs the harness's default branch as it stands at each push, with the job's permission to close the project's issues, so a change there reaches the project's next merge with no step on its side. On a GitLab served on a port other than its scheme's default, add `GITLAB_API_HOST: $CI_SERVER_FQDN` beside `GITLAB_HOST`: `CI_SERVER_FQDN` is the server and its port, so `glab`, told the server alone, reaches that port, while `GITLAB_HOST` stays `$CI_SERVER_HOST`, the server alone:

```yaml
close-merged-briefs:
  image: $L5_CI_IMAGE
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_PIPELINE_SOURCE == "push"
  variables:
    GIT_DEPTH: "0"
    GITLAB_HOST: $CI_SERVER_HOST
    L5: $CI_BUILDS_DIR/l5-harness
  script:
    # A checkout of the harness at L5_HARNESS_REF, or at its default branch
    # while that is unset; a fetch rather than a clone takes a commit too.
    - git init --quiet "$L5"
    - git -C "$L5" fetch --quiet --depth 1 "$L5_HARNESS_URL" "${L5_HARNESS_REF:-HEAD}"
    - git -C "$L5" checkout --quiet FETCH_HEAD
    - python3 "$L5/scripts/l5-tracker" close --before "$CI_COMMIT_BEFORE_SHA" --after "$CI_COMMIT_SHA"
```

A brief can name what it waits on under `blocked_by`, each entry either an item already filed (`{"key": ...}`) or another brief this harness holds (`{"slug": ...}`). A brief waiting on another is filed after it. The GitHub adapter records each dependency on the issue. The GitLab adapter records it as a blocking link where its `dependency_link` setting is `blocks`, which GitLab offers on Premium and Ultimate; by default, `relates_to`, it links the blocker as related, names it in a "Blocked by" line in the issue's description, and the filing reports the dependency as recorded only weakly.

### Setting up GitLab

The GitLab adapter talks to GitLab through `glab`, GitLab's own command-line tool, the way the GitHub adapter uses `gh`, so logging in and certificates stay `glab`'s business and the harness never reads, stores or prints a token. `l5-init --tracker gitlab` writes the block, and each later run of `l5-init` reports what this setup still lacks that the adapter can see — an empty `status_scope` or classification scope, and a configured column whose status label no board of the project has a list for (a group's boards are not read) — without refusing anything; a step it cannot see, such as a missing login or role, is learned from the first job that fails, in `glab`'s own words.

1. **Install `glab` and log in** with `glab auth login` (adding `--hostname gitlab.example.com` for a self-managed GitLab), or set `GITLAB_TOKEN` to a token `glab` reads. For a self-managed GitLab, set `GITLAB_HOST` too, or name the host in the block. A missing `glab` is refused with guidance on how to install it.

   A GitLab served under a sub-path, such as `https://example.com/gitlab`, is reached through `glab`'s subfolder setting. Log in with `glab auth login --hostname example.com/gitlab`, which records the server and the sub-path apart; `glab` applies the sub-path to its HTTP requests, and reads it from `GITLAB_SUBFOLDER` where that is set. Earlier `glab` versions take the path in `api_host` instead ([glab's configuration](https://docs.gitlab.com/cli/configuration/)). Wherever a host is asked for — `GITLAB_HOST`, the block's `host`, `l5-tracker`'s `--host` — name the server alone, `example.com`. Nothing about the sub-path is configured in the harness: where an address names an issue or a project, the adapter asks that GitLab where its web pages start.

   A GitLab served on a port other than its scheme's default, such as `https://gitlab.example.com:8443`, is reached through `glab`'s API-host setting, because `glab` refuses to be told a server carrying a port. Log in under the server's name, with the server and its port as the API host: `glab auth login --hostname gitlab.example.com --api-host gitlab.example.com:8443` (glab 1.49 or later). A login made under the server and its port, `--hostname gitlab.example.com:8443`, is one the harness cannot use, since `glab` refuses that name when the harness asks for it. Where `glab` has no login, as in CI, `GITLAB_API_HOST` names the server and its port instead, and `glab` applies it to every server it is told. Wherever a host is asked for — `GITLAB_HOST`, the block's `host`, `l5-tracker`'s `--host` — name the server alone, `gitlab.example.com`. The adapter does the same with every address it reads, an issue's or a push's: it tells `glab` the server without the port the address writes, and where that GitLab cannot be asked where its web pages start, the job's failure names the port it left out. A GitLab reached by an IP address in brackets, such as `https://[2001:db8::1]:8443`, always carries colons, which `glab` refuses whatever the port, so give it a name `glab` can be told.

   That question is asked on every GitLab, at the root of its server or under a sub-path alike: jobs handed an issue's address — fetching a brief by it, publishing onto or moving an issue named that way, a brief waiting on one — and a completed run's pass pushed over HTTPS ask GitLab about the account `glab` is logged in as (`GET user`). So the token `glab` uses must be allowed to read its own account, which a token with the `api` scope is.
2. **Give the account the role each job needs.** GitLab's permissions require Planner or above to edit an issue's labels or description, which filing, publishing a story and moving it do; Developer or above to create a commit status, which recording a pass does; and Reporter or above to read one, which looking a pass up does. Recording a pass on a protected branch's pipeline needs an account that may push or merge to that branch.
3. **Write the block** with `l5-init --tracker gitlab`, or by answering `gitlab` at its question. `adapter: gitlab` alone files into the project this repository's git remote names, on the remote's host. Name `host` and `project` — the project's full path, nested groups included (`group/subgroup/name`), or its numeric id — where `glab` cannot tell them from the remote.
4. **Make a board for the status labels.** A GitLab board's columns are labels, so a story's column is written as a scoped label under `status_scope` — with `status_scope: status`, the labels `status::Planning`, `status::Planned`, `status::In progress` and `status::Ready to merge`, and the column a new brief lands in. Add a board list for each. A move replaces every other label in that scope itself, so this works the same on every tier. A brief's classification is written the same way under `category_scope`, `severity_scope` and the other `*_scope` settings, where a fetch reads it back, so a label you correct is what the next plan reads. An empty scope, the default, holds that part in a hidden marker in the issue's description instead, and the kind in its own label under `category_label_prefix`.
5. **Close a brief nobody wants with the rejection label.** Asking what is already filed reads the open briefs and the closed ones carrying `rejected_label` (`l5-rejected` by default), so add that label when you close a brief you do not want filed again. A brief closed without it is treated as done, and a later finding about the same code can be filed afresh.
6. **On Premium or Ultimate, set `dependency_link: blocks`** to record a brief's blockers as blocking links. On Free and Community Edition GitLab refuses that link, so leave it at `relates_to`.
7. **For CI, make a token with the `api` scope** and keep it in a masked CI/CD variable named `GITLAB_TOKEN`. Which token depends on where the project lives:
   - **On a paid gitlab.com plan or a self-managed GitLab**, which offers project access tokens on every tier, make a project access token with a role of Developer or above, which creating a commit status needs. The token posts as a bot user who is a member of the project at the token's role, so the passes it records are trusted where that role is at least `trusted_minimum_role` (`maintainer` by default): give the token the Maintainer role, or name its bot user in `trusted_accounts`, which trusts its passes whatever its role.
   - **On gitlab.com's Free plan**, project access tokens are not offered — they need Premium or Ultimate, where a trial allows one — and neither are group access tokens. Make a personal access token with the `api` scope instead, from an account that is a member of the project at Developer or above. Its passes are trusted where that account's role reaches `trusted_minimum_role`, or where the account is named in `trusted_accounts`.

   CI's own job token is not documented as able to create a commit status or read a project's members, so it stands in for neither token. See [Letting CI trust a pass the harness already made](#letting-ci-trust-a-pass-the-harness-already-made).

### Moving from the tracker script to the adapter

Repositories set up before the adapter existed carry a copy of `.harness/scripts/github.sh` and four command keys naming it. **The script is no longer maintained**: it is deleted from the harness, and nothing installs or updates it. To move:

1. Delete the four keys `sync_command`, `filed_query_command`, `item_update_command` and `suite_pass_command`, then run `l5-init --tracker github`, which writes a `tracker` block naming `adapter: github` with every setting it declares at its default.
2. Carry each value you edited at the top of your copy of the script, or set in the environment, into the block under its setting: `L5_TRACKER_PROJECT` is `project`, `L5_SYNC_STATUS_OPTION` is `new_item_column`, the `L5_SYNC_*_FIELD` values are the six `*_field` settings, `L5_ITEM_*_OPTION` are the four `*_column` settings for a story's moments, `L5_QUERY_LIMIT` and `L5_QUERY_BATCH` are `search_limit` and `search_batch`, and `L5_PASS_TRUSTED_ACCOUNTS` is the `trusted_accounts` list. The block lists every setting.
3. Delete your copy of the script, and point your CI's lookup and record steps at `l5-tracker` (see [Letting CI trust a pass the harness already made](#letting-ci-trust-a-pass-the-harness-already-made)).

Issues the script filed carry the key and path markers the adapter writes, so they are found, deduped against and published onto exactly as before. Each also carries an encoded copy of its brief, which the adapter no longer writes: a fetch reads each part of such a brief from where the issue holds it now — its title, its body, its board fields, its kind label — and the copy only for a part held nowhere else, so nothing filed needs rewriting.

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
    templates/       starter files l5-init copies into a target repository
                     that lacks them, and under github/ the workflow GitHub's
                     tracker adapter offers
    tests/           the coordinator's test suite, run without model calls
    .harness/        target-repository state: config, standards, stories and
                     the architecture documents under docs/; plus runs, logs
                     and the outbox queue, which are gitignored execution state

The harness pieces are reusable across target repositories. The `.harness/` directory is target-repository state; run `l5-init` to set it up in any other repository you want the harness to work on. A first setup installs the harness's directories, the starter standards, a copy of the harness's list of brief kinds at the path the new configuration names, and the starter configuration, written last, so a setup that stops partway leaves no configuration and the next run sets the repository up again. Every number the starter configuration states that the harness declares is filled in from the harness when the configuration is written, and the test command is written exactly as given; a repository's copy keeps those numbers, so a later harness that changes a default leaves them as they are. Run again in a repository already set up, `l5-init` installs only the list of brief kinds, where the configuration names one and it is missing, and names it: a repository's standards and folders are its own once it is set up, so no starter standard and no folder is installed again, whether the repository deleted a starter, replaced the starters or reads its standards from another folder. It also installs the workflow its tracker adapter offers, where one is set up and closing merged briefs is on (see [Your tracker](#your-tracker)). It overwrites nothing and changes no setting, so `--test-command` is refused once the configuration exists; the one thing it adds to an existing configuration is the block of a tracker adapter chosen where none was set up. Every run ends by listing what the repository still has to fill in before a feature works, grouped by feature, with the line of `.harness/config.yaml` to change and what goes wrong until it is filled in; the settings it can list are the ones the starter configuration marks with a `Left to fill in` comment. A marked setting leaves the list only where the harness can use what is written there: an empty `test_command:`, an inspection cap the harness cannot read (named with its problem), a `source_dirs:` with nothing beneath it and a list setting written as one value each stay listed, and `allowed_tools` stays listed while it holds only read-only grants some starter configuration offered, so a list an earlier starter gave the repository stays listed after a later starter changes its own. A tracker block or command keys the harness refuses are listed with each problem and the fact that every harness command refuses the configuration until it is corrected. Where a tracker adapter is set up, the run then prints what that tracker still needs (see [Your tracker](#your-tracker)).

This repository is both the harness repository and its own first target repository. Every demo story is a real harness feature, so the harness participates in building itself from the start.

**Looking for the architecture document?** It is [`.harness/docs/ARCHITECTURE.md`](.harness/docs/ARCHITECTURE.md), not a top-level `docs/`. Its location is a configuration value rather than a fixed part of the layout: `architecture_docs` in `.harness/config.yaml` names it, and the coordinator injects whatever that key names into the implementer's context on every run. The key may name more than one document, and this repository also names [`.harness/docs/model-accounts.md`](.harness/docs/model-accounts.md), a design written before it is built. A configured document may carry sections marked planned, which state what the harness is designed to do rather than what it does, and which are kept as written until a story builds them; how a section is marked planned or built, and what a run may do to a planned one, is stated once in [`prompts/section-status-layer.md`](prompts/section-status-layer.md). A section carrying no mark is maintained as before. It sits beside `.harness/standards/` because both are agent context, and a target repository is free to keep them elsewhere.

## How a story runs

1. **Plan.** `l5-plan` interviews you, writes the story artifact, and offers a numbered menu: read the full plan, approve and exit, approve and run, or reject. An approval validates, commits and pushes it, copies it onto its brief's card and then, in a request of its own, moves the card to planned; approve and run starts the run. Where the push fails, the plan is kept, the card is left as it was and you are told so: once you have sent the branch, `l5-reconcile --apply` copies the plan onto the card and moves it.
2. **Enter.** `l5-run` hands the story to the Story Coordinator, which stands the run on a story branch in a worktree of its own and creates a run directory under `.harness/runs/<story-id>/`.
3. **Advance.** The coordinator walks the workflow's stages, assembling context, rendering the stage prompt and invoking the agent. After each turn it checks what the stage produced: the required artifacts are present, they were written by this attempt, they satisfy their schemas, and what the stage changed is what it was allowed to change.
4. **Judge.** The documenter runs before verification, so what it writes is judged rather than taken on trust. Where the workflow declares an inspection, as each shipped workflow does, the story's change is inspected before the verifier on every attempt, and what it finds about the change is handed to the verifier. Before each verification the coordinator runs the whole suite once, in a fresh clone with the story committed — because the working tree is the one place that commit does not yet exist — and hands the verifier that run's record; a tree an earlier passing run of the same story already tested reuses that run instead. A red run is handed to the verifier to judge rather than routed by the coordinator. The verifier writes a verdict; the coordinator routes from it.
5. **Repair or retry.** A failing verdict routes to the stage that owns the defect. A passing verdict carrying small findings re-enters a stage to act on them without spending a retry. The verifier is told that its first look at an attempt is the time to find everything, and to raise a wrong statement everywhere it is made. Once a story has come back from such a fix, only wrong behaviour, a false statement, something the fix broke, or a fix that was asked for and not made sends it back again. A stage that failed mechanically runs again in place.
6. **Confirm.** Nothing runs the suite after a verdict: a passing verdict was given the run made for its verification, and every pass the coordinator routes returns to a new verification with a run of its own. A passing verdict whose rejected repair the coordinator rolls back returns to a verification too, so the tree the run completes on is a tree its suite ran on.
7. **Inspect or file.** Where the workflow declares no inspection before the verifier, the completed story is inspected once, after its completion commit, and what it finds is filed. Where it declares one, nothing is inspected again here: every problem any inspection of the run found — on any attempt, before or after a pause or a resume — ends up fixed in full, dropped for a stated reason, or filed once, and what the verifier left unfixed is filed with the rest. Each verification is handed, beside its own attempt's findings, every finding the run still holds, so a later attempt's verifier answers what an earlier one left; it can say a finding is already fixed, or the same problem as another, and neither is filed. A fix counts as made only once every part of it — each file, and whether its code or its words were to change — was started, and a finding with a part never made is filed saying which. The verifier can also raise a finding only to leave it, on any attempt: one worth a story of its own is filed with the rest, and one that is not, such as a missing test it first noticed after a fix, is listed in the completion report instead.
8. **Push.** A completed run pushes its story branch, never forcing, and confirms the remote holds it, and only then tells its tracker the story is ready to merge. Where the push fails, the run still completes, says what the remote is missing and how to send it, and holds ready to merge back: once you have sent the branch, `l5-reconcile --apply` moves the story's card. Where the configuration's tracker records passes, the run also publishes its passing suite run so CI can skip running the suite again; see [Letting CI trust a pass the harness already made](#letting-ci-trust-a-pass-the-harness-already-made). Opening and merging the pull request stay with you.

Every one of these steps has a reason, a boundary and a set of things it deliberately does not do. Those are in [`.harness/docs/ARCHITECTURE.md`](.harness/docs/ARCHITECTURE.md), which the documenter maintains as a stage of every run.

## Letting CI trust a pass the harness already made

Before a story's branch can be merged, the harness has already run your whole suite on it, in a fresh clone with the story committed. Without this section's setup your CI runs the suite again on the pull request and again after the merge, usually on exactly the same files. With it, one passing run counts wherever it happened: the harness records its pass on the commit it pushed, your CI looks for a trusted pass of exactly the files it would test, and it runs the suite only where it finds none.

**What a pass vouches for.** When the fresh-clone check's suite passes, the harness writes down git's tree hash of the files it tested and a *fingerprint*: that tree with the harness's record directories left out — the history, run and log directories your configuration names (`history_dir`, `runs_dir`, `logs_dir`, or their defaults under `.harness/`), wherever they lie beneath the repository root. The harness writes those directories after its suite has run, so a pushed commit with the same fingerprint holds exactly the files that were tested. That is only true if **your suite never reads those directories** — a test that read `.harness/history/` could pass on the tested files and fail on the pushed ones, and the pass would vouch for something it did not test. One changed character anywhere else changes the fingerprint, so a needed run is never skipped. The pass also records the first line your test runner printed when asked `--version`, and the publish skips a run that was narrowed to part of the suite or that failed.

**Configuring the publish.** Name the GitHub or the GitLab adapter in `.harness/config.yaml`'s `tracker` block (see [Your tracker](#your-tracker)); a repository on another tracker names a `suite_pass_command` instead. The adapter's `pass` job puts a commit status, under the context `l5/suite-pass`, on the pushed commit, with a text naming the tree and the runner's version, in the repository or project the push landed in, on the server the push went to, reading the push address the way git reads it. Where the push went over SSH, that server is the one `ssh` says it would connect to for the push address's host — read the way `gh` and `glab` read the same addresses, so a nickname from your SSH settings reaches the real server — and where `ssh` gives no answer the host is used as written, and a pass that then fails, or a lookup that then finds no pass, says why beside the tool's own words. However the server was read, GitHub's and GitLab's servers for SSH over port 443 read as github.com and gitlab.com. A push with which git reaches no server — to a folder on the same machine, written as a path, a drive path such as `C:/repo` or a `file://` address whatever host it names, or handed to a helper program (`<helper>::<address>`) — is refused by either adapter, in one line and before anything is started. The GitHub adapter runs `gh`, so the account `gh` is authenticated as must be allowed to write commit statuses on the repository — on GitHub that is write access to the repository, or for a fine-grained token the *Commit statuses: read and write* permission. The GitLab adapter runs `glab`, posting a success status named `l5/suite-pass` on the pushed commit in the project the push address names, nested groups included — whatever project its `project` setting names for filing, so issues kept in one project and code in another, or a push to a fork, still put the pass where the commit is — and refusing, in one line and before anything is sent, a push that went somewhere that is not a GitLab project, such as a folder on the same machine; and on the host its `host` setting names where one is set, and otherwise on the server the push went to, so `ssh` is asked nothing where `host` is set. The account `glab` is logged in as must be Developer or above; GitLab adds the status to that commit's newest pipeline, or makes an external pipeline where the commit has none. `suite_pass_timeout_seconds` bounds how long the job may run (60 seconds unset). With no adapter named and no `suite_pass_command` configured, nothing is invoked and nothing is said. A job that fails or times out changes nothing about the run: it is reported in one line on the terminal and the run completes as it would have. Nothing is published for a push that did not land or a repository with no remote, because a status can only go on a commit the remote holds; a branch you push later by hand carries no record, and CI simply runs the suite for it.

**Making CI honour a pass.** This repository's own [`.github/workflows/tests.yml`](.github/workflows/tests.yml) is the reference. The job named `tests`, on the oldest interpreter the project supports, runs on every pull request and every push to `main`, and is the reference for honouring a pass. The whole suite also runs on Windows, on the same interpreter, in a workflow of its own, [`.github/workflows/windows.yml`](.github/workflows/windows.yml), split into parallel shares: jobs named `windows share N of M`, each running its own share of the tests on a runner of its own, so the suite takes roughly a share's time rather than the whole suite's. That workflow does not run on every change. It runs once a week against `main`; whenever you start it by hand, against any branch, from the Actions tab's *Run workflow* button or with `gh workflow run windows.yml --ref BRANCH`, which works once the workflow's file is on the default branch; and on a pull request that changes a file where Windows behaviour actually differs: a module of the platform layer, a test module holding a test that runs only on Windows, or one of the files the Windows run itself is made of. The workflow lists those files, and a test fails when the list and the code disagree. A change elsewhere that breaks only Windows is found by the next weekly run, or sooner by a run you start. The job named `tests (windows)` runs after the shares whatever their outcome and reports the Windows result. It passes only when every share passed and the suite's limit on tests that report the machine was too busy for them holds over every share together, which it checks from a record each share hands it. Neither the shares nor `tests (windows)` look for a trusted pass or record one, because the harness's fresh-clone check runs on the developer's machine and makes no Windows pass to trust. The job named `tests` works out the tree it would test — the merge commit's for a pull request, the pushed commit's for a push — and runs `scripts/l5-tracker lookup` from its checkout of the harness, handing it the repository, that tree, a required version prefix and each commit to look on as flags: the pull request's head commit, or for a push the pushed commit, its parents and the heads of the pull requests associated with it, which covers merge, squash and rebase merges. Where the lookup finds a trusted pass the job succeeds without installing or running anything and names the record it trusted. Otherwise it runs the suite and, on a first-attempt pass, records its own pass through `scripts/l5-tracker pass`, the same adapter job, so the push after merging a pull request it already tested is skipped too. Any failure to look runs the suite, and a record it cannot post — as with the read-only token a contributor's fork gets — is a warning that changes nothing. The job named `tests` runs with `contents: read`, `statuses: write` and `pull-requests: read`, and hands `gh` the job's own token; the shares ask only for `contents: read`, and `tests (windows)` asks for `actions: read` beside it, to read the shares' records through the artifact API. This repository's third workflow, [`.github/workflows/l5-close-merged-briefs.yml`](.github/workflows/l5-close-merged-briefs.yml), is exactly the file `l5-init` installs for a GitHub repository, and closes the briefs a push to `main` merged; see [Closing a merged story's brief](#closing-a-merged-storys-brief).

**A pass counts only on the interpreter version CI runs.** The workflow requires the pass's runner version to begin with its own interpreter's major and minor version, so a pass the harness made under a different version is not trusted and the suite runs. Point the harness's fresh-clone check at the same version CI uses — this repository sets `verification_runner` to a 3.10 interpreter and runs CI on 3.10. A pass recorded without a version, because the runner did not answer `--version`, is never trusted by a workflow that requires one.

**Naming trusted accounts.** The lookup trusts a pass only where it is a status in the repository it was asked about, under the `l5/suite-pass` context, in the success state, whose text names exactly the tree asked about and the required version — and whose creator is the repository's owner, GitHub's Actions bot (`github-actions[bot]`), or an account you name. Letter case is ignored in each account's name and in the repository's, as GitHub ignores it. A contributor's fork cannot post a status in your repository, so it cannot make a pass the lookup trusts. An organisation cannot post a status itself, so an organisation-owned repository names the accounts that post its passes in the `tracker` block's `trusted_accounts` list.

**Requiring the check before merging is your decision.** Nothing here makes GitHub's merge button wait for the `tests` check. If you want it to, make that check required: in the repository's settings, add a branch protection rule or a ruleset for `main` that requires the status check `tests` to pass, or from the command line, for example `gh api --method PUT repos/OWNER/REPO/branches/main/protection --input protection.json` with a body whose `required_status_checks.contexts` lists `tests`. Then a pull request cannot be merged until the check is green. Do not make `tests (windows)` required while the Windows workflow is filtered by path: a pull request that changes none of the files it lists never runs it, GitHub leaves a required check that never ran pending, and a pull request whose required check is pending cannot be merged, so every such pull request would be blocked. A repository that wants Windows to gate every merge takes the `paths` filter off the Windows workflow's `pull_request` trigger, so that it runs on every pull request, and then requires `tests (windows)` rather than a share: it is the one that reports whether every share passed, and a share's name changes with the number of shares. On a private repository this needs a paid GitHub plan. Without it, whoever merges is responsible for waiting until the `tests` check is green.

### On GitLab

**Which passes are trusted.** The GitLab adapter's lookup reads, for each commit it is asked about, every status named `l5/suite-pass` — all of them, not only the latest — and trusts one only where it succeeded, its text names exactly the tree asked about and, where asked, a runner version beginning with the prefix, and its author is named in the `tracker` block's `trusted_accounts`, letter case ignored as GitLab ignores it, or is a member of the project, directly or inherited, at `trusted_minimum_role` (`maintainer` by default) or above. A project or group access token posts as a bot user who is a member at the token's role, so its passes are trusted by that same rule, and naming its bot user in `trusted_accounts` trusts them whatever its role. A status read that fails is no pass, and the lookup says what `glab` said.

**A maintainer through a shared group.** A member whose role comes through a group shared with the project is counted where GitLab lists them to the account the lookup reads as. GitLab lists such a member where the shared group is public, where that account belongs to the group, or where that account is itself a member of the project, which GitLab has done by default since 17.0. Either token [Setting up GitLab](#setting-up-gitlab) describes reads as an account that is a member of the project — a project access token's bot user always is — so with one, such a maintainer is trusted on GitLab 17.0 and later. Otherwise, and on an earlier version where the group is private, their passes are not trusted and CI runs the suite, unless they are named in `trusted_accounts`.

**Making GitLab CI honour a pass.** This job mirrors this repository's `tests` workflow: it works out the tree it would test, asks `l5-tracker lookup` for a trusted pass of that tree before running anything, runs the suite only where it finds none, and records its own first-attempt pass through `l5-tracker pass`. It runs on merge request pipelines and on pushes to the default branch. It needs three CI/CD variables of yours: `GITLAB_TOKEN`, the masked token from [Setting up GitLab](#setting-up-gitlab); `L5_HARNESS_URL`, where the harness's repository is fetched from, since `l5-tracker` runs from a checkout of the harness; and `L5_CI_IMAGE`, an image carrying git, `glab`, Python 3.10 or later for the harness, and whatever your suite needs. A fourth, `L5_HARNESS_REF`, is optional: it names the revision of the harness the job fetches, a branch, a tag or a full commit SHA, and while it is unset the job runs the harness's default branch as it stands at each pipeline, so a change there reaches the project's next pipeline with no step on its side. Replace `./run-the-suite` with your own test command; `--version` asks its runner for the version line the harness records with a pass.

```yaml
tests:
  image: $L5_CI_IMAGE
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  variables:
    GIT_DEPTH: "0"
    GITLAB_HOST: $CI_SERVER_HOST
    L5: $CI_BUILDS_DIR/l5-harness
  script:
    # A checkout of the harness at L5_HARNESS_REF, or at its default branch
    # while that is unset; a fetch rather than a clone takes a commit too.
    # l5-tracker, run from it, finds this repository's configuration by
    # walking up from the current directory.
    - git init --quiet "$L5"
    - git -C "$L5" fetch --quiet --depth 1 "$L5_HARNESS_URL" "${L5_HARNESS_REF:-HEAD}"
    - git -C "$L5" checkout --quiet FETCH_HEAD
    - |
      # The commit a pass is recorded on: the merge request's head, or the
      # pushed commit. A trusted pass is looked for on the head, or for a
      # push on the pushed commit, its parents and the heads of the merge
      # requests that brought it in, which covers merge, squash and rebase.
      head="${CI_MERGE_REQUEST_SOURCE_BRANCH_SHA:-$CI_COMMIT_SHA}"
      tree="$(git rev-parse 'HEAD^{tree}')" || tree=""
      version="$(./run-the-suite --version 2>&1 | head -n 1)" || version=""
      if [ "$CI_PIPELINE_SOURCE" = merge_request_event ]; then
        commits="$head"
      else
        commits="$(git rev-list --parents -n 1 HEAD)" || commits="$CI_COMMIT_SHA"
        heads="$(glab api "projects/$CI_PROJECT_ID/repository/commits/$CI_COMMIT_SHA/merge_requests" \
          | python3 -c 'import json, sys; print(" ".join(m.get("sha") or "" for m in json.load(sys.stdin)))')" || heads=""
        commits="$commits $heads"
      fi
      set --
      for commit in $commits; do set -- "$@" --commit "$commit"; done
      # Any failure to look runs the suite.
      if [ -n "$tree" ] && [ -n "$version" ] && trusted="$(python3 "$L5/scripts/l5-tracker" lookup \
          --repo "$CI_PROJECT_PATH" --host "$CI_SERVER_HOST" --tree "$tree" \
          --version-prefix "$version" "$@")"; then
        echo "Tree $tree already passed the whole suite on $version; trusted record: $trusted"
        exit 0
      fi
      ./run-the-suite
      # A first-attempt pass is recorded; one that cannot be is a warning.
      if ! python3 "$L5/scripts/l5-tracker" pass --commit "$head" --tree "$tree" \
          --runner-version "$version" --repo "$CI_PROJECT_PATH" --host "$CI_SERVER_HOST"; then
        echo "This pass of tree $tree could not be recorded on $head, so a later run of the same tree will run the suite again."
      fi
```

The job has no retry, so every pass it records was made on the first attempt. `--repo` takes the project's full path, nested groups included, and `--host` its host, so the job works on gitlab.com and on a self-managed GitLab alike. On a GitLab served under a sub-path, give the job `GITLAB_SUBFOLDER` beside the variables it already sets, naming the sub-path as [glab's configuration](https://docs.gitlab.com/cli/configuration/) reads it, so `glab` reaches that GitLab; `GITLAB_HOST` and `--host` stay `$CI_SERVER_HOST`, the server alone. On a GitLab served on a port other than its scheme's default, give the job `GITLAB_API_HOST: $CI_SERVER_FQDN` beside the variables it already sets: `CI_SERVER_FQDN` is the server and its port, and `glab`, which has no login in CI, reaches the port it names for the server `--host` names, where without it `glab` would ask that server's default port, find no pass and run the suite. `GITLAB_HOST` and `--host` stay `$CI_SERVER_HOST` there too, since `glab` refuses a server carrying a port.

**Requiring the pipeline before merging is your decision.** Nothing here makes GitLab's merge button wait for this job. If you want it to, turn on *Pipelines must succeed* in the project's merge request settings; then a merge request cannot be merged until its pipeline has passed. Without it, whoever merges is responsible for waiting until the job is green.

## Tests

The Story Coordinator is deterministic and fully unit-tested without any model calls (a fake runner plays back scripted stage artifacts). Run the suite with:

    .venv/bin/python -m pytest tests/ -q -n auto

The harness's own gates — the revert check and the clean-clone check — run the command `test_command` in `.harness/config.yaml` names, so running that command is running what a gate runs. The command above runs the same suite and is not a copy of the configured one, which can carry options of its own. `-n auto` reads the core count of whatever machine it lands on, so no core count is written down anywhere.

The dependencies that command needs are declared in `requirements-dev.txt`, and it has to be installed into **both** interpreters this repository configures — the one you run the suite in and the one `verification_runner` names:

    .venv/bin/pip install -r requirements-dev.txt
    .venv310/bin/pip install -r requirements-dev.txt

Install it into only the first and your local suite is green while the clean-clone check dies on an unrecognized argument, because that check runs the same command under the second interpreter. That is the failure this instruction exists to prevent.

A test that asserts something is *absent* carries a demonstration that it can fail: the same check, run again over a case where the thing it looks for is present. That negative case is a mutation of a shipped file or of the reader, read back through the same reader the positive assertion runs — never a string the test built by concatenating the searched-for text onto it, which asserts a property of Python and stays green through any edit to the subject. A standing check reports that shape rather than leaving it to the rule: a test that plants a phrase into a value and then asserts that same phrase against that same value, without handing the result to the check it claims to demonstrate, is named by the suite. It reads what a test does rather than what it calls itself, so a control that never uses the word "control" carries no exemption.

## Contributing and feedback

This repository tracks the book through level 3, so its scope is what Part 3 and Appendix A describe. Small fixes — genuine bugs, or errors in the code and its docs — are welcome via pull request. Improvements the book's roadmap calls for are welcome as issues; they are best planned and executed through the harness itself, which is the whole point of it. Changes that would take the harness past level 3, or in a direction the book does not argue for, are out of scope here.

Found a bug in the harness code? Open a GitHub issue. For anything about the **book's content** — typos, unclear passages, errata — please use the feedback form at [agenticprogrammingbook.com/feedback](https://agenticprogrammingbook.com/feedback) rather than GitHub Issues.
