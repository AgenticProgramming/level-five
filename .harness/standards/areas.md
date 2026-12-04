# Areas

The parts of this system, as a vocabulary for saying which one a piece of work
concerns. Not a rule about the code — a list of names, so that a backlog can be
sorted by feature rather than only by kind and severity.

**Called an area rather than a feature, deliberately.** A feature is what an
epic delivers, and `feature` is already a value of a brief's `category` for
work the system does not have and should. An area is not delivered by
anything: it is a part of the system that work lands in, and a brief has one
whether or not any epic ever touches it. Keeping the two words apart leaves
`feature` free to mean what it means everywhere else here.

**Name exactly one, or name none.** Where a brief concerns two areas, name the
one the work would land in. Where none of them fits, name none and say so: a
missing area is reported and gets a name added here, and a wrong one is silent
and misfiles the work for everyone who filters later. A wrong area is worse
than a missing one.

**Never coin a name.** This list grows by a person editing this file, so that
one part of the system does not end up under three spellings. An area that
does not exist yet is a gap to report, not a name to invent.

Many areas share a file — `orchestration/story_coordinator.py` is most of
several of them — so the area is the concern the work is about rather than the
file it happens to touch.

- **run-execution** — driving a story's stages: invoking one, what it must
  produce, the record of what it changed, which paths it may write, the tool
  grants it runs under, and what stops a run on a spending ceiling.
- **retry-and-escalation** — what happens when a stage fails: retries,
  self-routes, correction passes, escalation, and resuming a stopped run.
- **branches-and-worktrees** — which branch a run stands on and which it
  records, the base it was cut from, the remote it resolves, and what a
  checkout or a history it cannot read does; cutting, finding and cleaning a
  working tree, its build state, and how the repository is located from inside
  one.
- **verification-checks** — what the coordinator runs between stages: the
  clean-clone check, the revert check, suite runs and their scope, the census,
  claim support.
- **planning** — `l5-plan` and everything it does: the interview, the mandate,
  story ids and their reservation, committing and validating the artifact,
  fetching a brief, offering the run.
- **agent-invocation** — what a stage's agent is given and how it is actually
  run: the prompts stages are given, the partials they share and how context
  is resolved into them; its permission mode, how many agents a stage is, and
  what comes back from a turn.
- **model-accounts** — which account, runtime and model an invocation runs
  under: the account registry and its logins, model policy and effort per
  role, the usage ledger and caps, choosing and switching accounts, and the
  runtime adapters with their capabilities.
- **artifact-schemas** — the schemas artifacts are held to, the validator that
  holds them, the inventory that keeps the set honest, and the parsing that
  reads an artifact against its schema.
- **inspection-and-briefs** — the Inspector, what it files and what it
  declines to, the brief contract, and filing a brief by hand.
- **outbox** — the durable queue: entries, identity and dedupe, receipts, and
  the sweeps that drain it.
- **configured-commands** — the commands a target configures and how each is
  run: the test command, the census and test-selection commands; a command's
  bound, its kill, its exit codes, and what its output is read as.
- **trackers** — talking to an issue tracker: the built-in tracker adapters and
  the interface they share, the `tracker:` configuration, the configured
  command a target uses instead for a tracker no adapter covers, what reaches
  the board, and the pass lookup CI asks.
- **platform-support** — which operating systems the harness runs on, and the
  small modules that hide the differences between them: locks, terminal input,
  stopping a process tree, launching the harness's own scripts, links and text
  encoding.
- **remote-execution** — running the harness's commands on a server machine:
  starting and stopping it, reaching it, the `l5r-*` commands that launch a
  local command there in a tmux session, and attaching to, copying from and
  cleaning up after what runs there.
- **configuration** — what a target may declare, how it is read, what an
  undeclared or unusable value does, and what `l5-init` installs.
- **observability** — what a run says about itself while it runs and
  afterwards: `l5-status`, run status, events, the history logs, and what is
  recorded about what a run and a stage spent.
- **workflows** — workflow definitions, the stage rules they declare, and
  choosing one for a piece of work.
- **phone-link** — connecting the harness to the Level Five phone app:
  `l5-serve`, the state repository it keeps and what it publishes there,
  pairing phones and the signed commands they send, push notifications, and
  starting, steering, planning and drafting from the phone.
- **suite-rules** — the standing rules the test suite holds itself to: what a
  test may bound, what it may pin, naming, and the controls over its controls.
