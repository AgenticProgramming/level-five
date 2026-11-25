# Model accounts and agent runtimes

**Status: planned.** Every section below is marked *planned* or *built*.
A planned section states what the harness is designed to do, not what it
does today. The documenter rewrites a planned section only when a story
builds it, then marks it built and makes it describe the code. The
verifier fails a story that changes a planned section the story did not
build, marks a section built that the code does not carry out, or leaves
planned a section the story built. The Inspector does not report a planned
section as documentation drift.
`ARCHITECTURE.md` describes what exists and points here for the rest.

## What this is for

*Planned.*

A harness run spends model usage, and one account's usage runs out. Today
the harness runs every stage on whatever single Claude Code login the
developer's shell has, and when that account hits a limit the run pauses
until it resets.

This design lets a developer list several model accounts, in the order they
should be spent, across more than one provider: Claude Code and OpenAI's
Codex to begin with. The harness spends from the first account with usage
left and moves to the next without stopping when one runs out. It logs each
move, naming the account by a tag the developer gives it. It pauses only
when no account a stage may use has usage left, and resumes at the earliest
reset among those accounts. Each stage, and each of the harness's other
model uses (planning, the assistant, the Inspector), names the models it
prefers in order, possibly from different providers, and the effort it runs
at. A developer who has only Codex, or only Claude Code, can use the whole
harness.

It leaves alone what each stage does and how its result is judged. Stages,
their artifacts, the coordinator's checks and the retry rules are the same
whichever runtime and account an invocation ran under.

## The central fact: a provider is an agent runtime

*Planned.*

The harness does not call a model API. It runs a complete coding agent, a
**runtime**: Claude Code (`claude`) or Codex (`codex`). Several of the
harness's guarantees are runtime features: the Bash guard and turn-end
check (hooks), tool grants, the per-invocation dollar ceiling, permission
modes, session resume, and the event stream cost and refusals are read
from. Two consequences shape everything below:

- **Subscriptions are spent only through the vendor's own runtime.** A
  Claude Max or ChatGPT plan cannot be spent through the raw API. A design
  that called model APIs directly would give up subscriptions, so the
  harness drives the vendors' runtimes.
- **Runtimes differ in what they can enforce.** A stage's guarantees must
  hold on every runtime it may run on, either enforced by the runtime or
  checked by the coordinator afterwards. A runtime that can do neither for
  something a stage requires is refused for that stage.

## Layers

*Planned.* Each layer knows one thing.

| Layer | Knows | Does not know |
|---|---|---|
| **Model policy** | for each *role* (every workflow stage, the pre-stage inspection, planner, assistant, Inspector, workflow selector), an ordered list of `runtime:model` choices with an effort | accounts, credentials |
| **Account registry** | the developer's accounts in order: tag, runtime, billing mode, cap, where its login lives | which role uses what |
| **Usage ledger** | per account and limit window, the latest usage reading and its reset time; which accounts are out and why | configuration |
| **Selector** | given policy, registry, ledger and the clock: the account, model and effort to use, or "nothing until T" | processes, files |
| **Runtime adapter**, one per runtime | how to start, stream, cancel and render an invocation and an interactive session; its event vocabulary; its capabilities | the order of accounts, stages |
| **Coordinator** | when to ask the selector, and what to do with its answer | any runtime's vocabulary |

The selector is a pure function. It is tested with the fake-runner pattern
the suite already uses, and nothing in it reads a file or starts a process.

## Configuration

*Planned.*

**Accounts are the developer's own, so they live in a user-level file**,
not in the target's committed configuration. The harness is open source and
a target's configuration is shared; which accounts a person holds is not.
The file's location follows the platform rule in the Windows platform layer
(#564): under the user's configuration directory on each operating system.

```yaml
accounts:
  - tag: BYU Claude $200
    runtime: claude
    billing: subscription
    home: ~/.l5/homes/byu-claude      # the login lives here, not in this file
    max_use: 80                       # percent; default 100
  - tag: Personal Claude
    runtime: claude
    billing: subscription
    home: ~/.l5/homes/personal-claude
  - tag: Personal Claude (extra usage)
    runtime: claude
    billing: overage                  # same login, entered again further down
    home: ~/.l5/homes/personal-claude
  - tag: Personal ChatGPT
    runtime: codex
    billing: subscription
    home: ~/.l5/homes/personal-codex
cap_stop: between_invocations         # or mid_invocation
```

- **Order is spending order.** A paid mode (Claude's extra usage, Codex
  credits) is a separate, later entry for the same login. Every
  subscription is then spent before any money is. A per-token API key is
  an entry of its own, with `billing: per_token`.
- **No credential is ever in a file the harness reads.** `home` names the
  runtime's own login folder (`CLAUDE_CONFIG_DIR` for Claude Code,
  `CODEX_HOME` for Codex), which the vendor's own login fills. An API-key
  entry names an environment variable or a system credential-store item
  instead, never the key itself.
- **Role policy ships as defaults in the workflow definitions**, beside
  each stage's existing `effort`, and the target's configuration may
  override any role. Roles outside a workflow (planner, assistant,
  Inspector, selector) get shipped defaults the same way. The present
  single `model` key and the workflow `effort` keys are replaced by this.

```yaml
# target configuration, overriding a shipped default
models:
  verifier:
    - {model: claude:opus, effort: max}
    - {model: codex:gpt-astra, effort: xhigh}
  documenter:
    - {model: claude:sonnet, effort: high}
```

- **Everything is checked before a run starts.** Every role must have at
  least one choice with an account that can serve it and a runtime allowed
  to run it. Every effort must be one its runtime accepts for that model.
  Every `home` must exist and be logged in. A configuration problem stops
  the run before its first stage, never in its third.

## Choosing an account

*Planned.*

For each invocation, the selector walks the role's choices in order. For
each choice it walks the accounts in order, and takes the first account
whose runtime matches, is allowed for this role, and is not out. An account
is **out** for a model when any of these holds:

- the vendor refused it for a usage limit, until the reset it named;
- it reached its `max_use` cap on any limit window, until that window
  resets;
- a subscription-only entry began spending paid usage;
- its login failed, until a person logs it in again;
- it hit a spend limit with no reset, until a person says otherwise.

Limits are per account *and* per model: Claude has a separate weekly limit
for Opus, so an account out for Opus may still serve Sonnet. The ledger
keeps readings at that grain.

**A service overload is not the account running out.** Another account on
the same service rarely helps, so the selector treats an overload as a
reason to try the next *runtime*, not the next account.

Preferences are re-read for every invocation. A stage that fell back to its
second choice does not hold the next stage to it.

## Switching and pausing

*Planned.*

The harness already restarts a stage cleanly after a capacity refusal: it
commits a pause, and `resume_from_capacity` re-enters the stage without
spending a retry. Waiting in place is that resume plus a sleep. **An
account switch is that resume without the sleep.** When an invocation comes
back out of usage, the coordinator marks the ledger, asks the selector
again, and then does one of two things:

- **Another choice is available:** log one line naming the account now in
  use, and its model, (`switched to "Personal Claude" (claude:opus):
  "BYU Claude $200" reached its five-hour limit`), record it in
  `events.log`, and restart the stage on it.
- **Nothing is available:** take today's pause, with the reset set to the
  earliest time any account that could serve *this role* becomes usable.
  At a terminal the existing question is asked; unattended, the existing
  rules apply.

A restarted stage may run on a different model and may produce a different
result, and the run's record says so.

## The usage cap

*Planned.*

`max_use` on an account is the share of each of its limit windows the
harness may spend, and defaults to 100. The rest is kept for the
developer's own use.

- **When the cap is checked.** With `cap_stop: between_invocations` the
  harness lets a running invocation finish and switches before the next
  one, so a cap can be overshot by up to one invocation. With
  `mid_invocation` it stops the invocation as soon as the runtime reports
  the cap crossed, and the stage restarts on the next account. A stop
  partway through leaves the stage's edits half made. That is the state a
  vendor refusal leaves today, so it is handled by the same restart.
- **What each runtime reports.** Codex reports exact usage per window at
  any time, before an invocation and during one, so its cap is exact and
  can be checked before an account is chosen. Claude Code reports a usage
  figure only once an account passes a warning level Claude chooses: this
  repository's run logs show 75% most often, and 29% on the weekly window
  in one story. Above that level it reports again during the invocation at
  each percentage point. Below it, Claude says only "allowed". **A Claude
  cap below Claude's first report takes effect at that first report.** The
  README states this. On Claude the harness learns usage only from
  invocations it has started.
- **Resume honours the cap.** An account over its cap becomes usable again
  when the window that put it over resets. That is the recorded reset time
  for Claude, and a fresh reading for Codex.
- **Usage outside the harness keeps counting**, and runs at the same time
  can both start just under a cap. The cap is a bound the harness aims at,
  not an accounting guarantee.

## Billing

*Planned.*

- **The vendor's own setting is the real control over paid usage.** For an
  account that must never spend money, turn its extra usage (Claude) or
  credits (Codex) off at the vendor. That limit holds even if the harness
  has a bug.
- **The harness checks too.** A subscription-only entry that reports paid
  usage (Claude's `isUsingOverage`) is stopped mid-invocation, marked out
  and switched from. A little paid usage may be spent before the stop takes
  effect.
- **Environment hygiene.** The adapter builds the runtime's environment
  for each entry. For a subscription entry it removes any API key the
  developer's shell exported, so a stray key cannot silently switch an
  invocation to per-token billing. Codex is additionally held to ChatGPT
  login for a subscription entry.
- **Per-token entries** rely on the vendor's spend limit as the hard stop.
  The harness counts spending against it only where the runtime reports
  dollars (Claude Code does; Codex reports tokens only).

## Runtime adapters

*Planned.*

Adapters follow the adapter convention the tracker adapters establish
(#561): how an adapter is declared in configuration, found, given its
settings, and tested against a fake. Where they run a process, lock a file,
read the terminal or stop a process tree, they use the platform layer
(#564) and contain no operating-system checks of their own.

An adapter provides:

- **an invocation**: start one (prompt, working tree, role settings,
  account), stream **neutral events**, and cancel it;
- **neutral events**: the result text; usage (tokens, and cost where the
  runtime reports it); a **usage reading** (window, percent where known,
  reset time, status, whether paid usage is in use); a **capacity stop**
  with its reason (usage limit, spend limit, overload) and reset; a
  **login stop**; and every **command the agent ran**;
- **an interactive session**, for the planner and the assistant;
- **a renderer** for its raw log, which the watcher (#522) uses, so the
  watcher never parses one runtime's format itself;
- **an optional usage read before starting**, where the runtime has one;
- **its capabilities**, each with a degree (below).

**Claude Code** is driven through `claude -p` with stream-json output, as
today. **Codex** is driven through `codex app-server`, its JSON-RPC
interface, and not through `codex exec`. `codex exec --json` reports every
error as a bare message string, so a usage limit could be recognised only
by its English wording. `app-server` carries Codex's structured error codes
(usage limit, rate limit, overload, spend limits), the reset time, live
usage updates, a usage read (`account/rateLimits/read`) and turn
cancellation.

## Capabilities and what each stage requires

*Planned.*

Each adapter declares what it provides and how strongly. Each workflow
stage, and each other role, declares what it requires. A runtime may run a
role only where every requirement is met, **either enforced by the runtime
or checked by the coordinator afterwards**. `l5-check` prints the resulting
table for the developer's configuration: each role, each runtime, allowed
or not, and why not.

| Guarantee | Claude Code | Codex | How Codex meets it |
|---|---|---|---|
| Forbidden commands are denied (the Bash guard; a stage that may not run the suite) | enforced; a failing guard denies | enforced, but a guard crash or timeout lets the command run | enforced, and checked afterwards: the coordinator checks the stage's list of commands it ran and fails the stage on a forbidden one. The guard catches its own errors and answers deny. |
| Hooks are installed for one invocation | `--settings` | from files, only once trusted | written to the worktree's `.codex/` (excluded from git), with `--dangerously-bypass-hook-trust` |
| The agent is held to its output (the turn-end check) | Stop hook | Stop hook | enforced |
| Tool grants (a read-only stage) | `--allowedTools` | the operating-system sandbox (`read-only`, `workspace-write`) and Codex's command rules | enforced, more strongly for read-only |
| A ceiling on one invocation's spending | dollars, enforced by the runtime | tokens only | a token ceiling per role, enforced by the harness cancelling the invocation |
| Limits recognised without matching wording | structured flags | structured codes, through `app-server` | enforced |

Codex's login folder is never copied per run: it holds login tokens the
vendor rotates when it refreshes them.

## Interactive sessions

*Planned.*

The planner and the assistant run inside the vendor's own interface, so
the harness cannot switch accounts partway through a session. It starts a
session on the first account available for the role. When that account
runs out, the vendor's interface reports it; on the next launch the harness
offers the next account.

Session transcripts live in the login folder. A planning interview resumed
under a different account would not find its session, and a session cannot
move between runtimes at all. A resume therefore stays on the account the
session began on, or the harness says why it cannot resume.

The harness's plugin skills, such as file-a-brief, are written for Claude
Code. Each is also supplied in Codex's skill format.

## Prompts

*Planned.*

The shared prompts (`prompts/*.md`) name no runtime, and a test holds them
to that. Instructions specific to one runtime come from that runtime's
adapter as a short preamble. Codex reads `AGENTS.md` and Claude Code reads
`CLAUDE.md`, falling back to `AGENTS.md` where a tree has no `CLAUDE.md`
(Claude Code 2.1.277 and later). The README recommends `AGENTS.md` to
targets, so both runtimes see the same project instructions.

## What the run records

*Planned.*

Every invocation's account tag, runtime, model, effort and cost or tokens
are recorded in `events.log`, the completion report and the history that
outlives the run. Every switch is recorded too, and `l5-status` shows the
account each run is on. A command shows each account's latest readings and
when each one that is out becomes usable again. Mixed-runtime runs, such as
a verifier on a different model family than the implementer, can then be
measured rather than guessed at.

## Operating notes

*Planned.*

- **A remote server** (the `l5r-*` commands) needs its own login in every
  account folder it uses.
- **Terms of use.** Using an institutional account, or rotating accounts to
  stretch limits, is the developer's to check against the vendors' terms
  and the institution's data policy.
- **Built-in multi-account in Codex** (`accountSession/switch`) is not
  used. It is new and still changing, and one login folder per account
  keeps both runtimes alike.

## Decisions this design records

| Decision | Why |
|---|---|
| Drive vendor runtimes, not model APIs | subscriptions are spent only through the vendor's runtime |
| One adapter per runtime, declaring its capabilities | adding a runtime is adding one module, and a stage is never run where its guarantees cannot hold |
| Accounts in a user-level file, with logins in the runtime's own folder | the harness is open source and target configuration is shared; credentials never sit in a file the harness reads |
| Paid modes as later entries | every subscription is spent before any money is |
| A switch is the capacity resume without the sleep | reuses a restart path already proven against real refusals |
| Codex through `app-server` | the only interface that reports a limit without matching wording |
| Full Codex-only support | a developer with one runtime can use the whole harness |
| Role policy defaults in workflows, overridable per target | a workflow states what its stages need; a target can trade cost for quality |
| Watcher before this design | the watcher reaches every runtime through the adapter's renderer |
