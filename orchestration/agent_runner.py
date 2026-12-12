"""Invoke a coding agent headlessly and capture its final result.

This is the only module in the harness that talks to a model. The
coordinator injects a runner function, so tests substitute a fake runner
and never invoke a model.
"""
from __future__ import annotations

import json
import shlex
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import launching
import process_tree

# The hooks ship with the harness code, like the schemas, so they are resolved
# relative to this module rather than to a caller-supplied root.
HARNESS_ROOT = Path(__file__).resolve().parents[1]

SETTINGS_NAME = "settings.json"
GUARD_NAME = "bash_guard.py"
#: Where the hook declaration names the interpreter running the harness, which
#: starts each hook: a hook is never started by its shebang, which Windows does
#: not read.
INTERPRETER_PLACEHOLDER = "{interpreter}"
GUARD_PLACEHOLDER = "{guard_path}"
GUARD_ARGUMENTS_PLACEHOLDER = "{guard_arguments}"
#: The turn-end check, registered only for a workflow stage invocation: it
#: needs the run directory and the stage to have anything to check, and an
#: invocation that names neither — the planner, the workflow selector, the
#: inspector — is given the declaration it was given before the entry existed.
STOP_EVENT = "Stop"
STOP_NAME = "stop_check.py"
STOP_PLACEHOLDER = "{stop_path}"
STOP_ARGUMENTS_PLACEHOLDER = "{stop_arguments}"


#: The levels the invoked CLI accepts for how hard an agent thinks, in
#: increasing order. Named here rather than in the coordinator because this is
#: the one module that talks to the CLI and so the one module that may know the
#: CLI's own vocabulary — the same reason `CAPACITY_FLAGS` below is here. The
#: coordinator's pre-flight check reads this set rather than restating it, so a
#: level the CLI gains later is admitted in one place.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

#: The flags the CLI puts on the assistant message that ended an invocation
#: the service refused for capacity rather than for anything about the work:
#: `rate_limit` where the account has reached a usage limit, and `overloaded`
#: where the service itself had no room. They are the CLI's public vocabulary
#: for that `error` field, and its own schema tells a consumer to key on them
#: and to treat the wording beside them as a fallback that may change — the
#: wording did change, on 2026-11-20, to "You've hit your monthly spend limit",
#: and runs that matched phrases spent their retry on a second refusal. Spelled
#: here and nowhere else, in the one module that may know what the CLI says,
#: so the coordinator routes on `AgentResult.capacity` and on no string.
#:
#: Every other flag, `billing_error` among them, and a failure carrying no
#: flag at all are ordinary failures and escalate exactly as before. That
#: asymmetry is deliberate: a wrong classification either hangs a broken run
#: or discards a recoverable one, so this answers no unless the flag is one it
#: holds.
RATE_LIMIT = "rate_limit"
OVERLOADED = "overloaded"
CAPACITY_FLAGS = (RATE_LIMIT, OVERLOADED)

#: Where the CLI carries the structured record of the limit a refusal met: on
#: the refused message, under `api_error_params`, and in the `rate_limit_event`
#: the stream reports just before it. `resetsAt` is the epoch second the limit
#: resets. An event's record counts only where its status is `rejected`,
#: because the same event is reported, `allowed`, throughout an ordinary
#: invocation.
ERROR_PARAMS = "api_error_params"
RATE_LIMIT_INFO = "rate_limit_info"
RATE_LIMIT_EVENT = "rate_limit_event"
RESETS_AT = "resetsAt"
REJECTED = "rejected"

#: The flag the CLI puts on the assistant message that ended an invocation
#: which stopped because it could not log in. The flag is read rather than the
#: wording because the wording varies and the flag does not: an expired session
#: that could not be refreshed ("Failed to authenticate: OAuth session expired
#: and could not be refreshed"), an invalid long-lived token ("Failed to
#: authenticate. API Error: 401 OAuth access token is invalid.") and an invalid
#: API key ("Invalid API key · Fix external API key") each carry this same flag,
#: and the CLI's own strings hold further wordings under it. A refresh that
#: failed only because another CLI process held the refresh lock is flagged
#: differently, as a server error, and is not a login failure. Spelled here and
#: nowhere else, for the reason `CAPACITY_FLAGS` is: this is the one module
#: that may know what the CLI says, and the coordinator routes on the field
#: below rather than on this string. It is read off the same message the
#: capacity flags are read off.
AUTHENTICATION_FAILED = "authentication_failed"


@dataclass(frozen=True)
class LoginStop:
    """Why an invocation stopped because its agent could not log in.

    `message` is what the CLI said, carried so a paused run can repeat it to
    the developer rather than paraphrase it. A login stop carries no reset
    time: nothing about a lapsed login clears by waiting, so a run paused for
    one never waits in place.
    """

    message: str


@dataclass(frozen=True)
class CapacityStop:
    """Why an invocation was refused for capacity, and when capacity is back.

    `signal` is the flag on the refused message — one of `CAPACITY_FLAGS` —
    so a reader of the run's record learns what was detected rather than only
    that something was. `reset_at` is the epoch second the limit resets, taken
    from the structured rate-limit record the CLI reports for the refusal, and
    None where there is no such record, where it cannot be read, or where the
    reset it names is at or before the moment of the refusal. None is the
    answer the harness acts on most conservatively: a wait whose length it
    does not know is a wait it does not take, and a stale reset would restart
    the stage at once into the same refusal, again and again.

    `message` is what the CLI said, carried so the run can repeat it rather
    than paraphrase it; for a spend limit it says where the limit is raised.
    `limit_record` says whether the refusal came with a record of the
    account's limit at all, which is what tells a usage limit from a service
    that refused for capacity. Both default, so `CapacityStop(signal,
    reset_at)` is constructed exactly as it always was.
    """

    signal: str
    reset_at: float | None = None
    message: str = ""
    limit_record: bool = False


def _number(value: Any) -> float | None:
    """`value` as a number, or None where it is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def record_time(record: object) -> float | None:
    """The epoch second a record of the CLI's stream says it was written, or
    None where it says none that can be read.

    Read off the record's own `timestamp`, which the CLI writes in ISO 8601 —
    in UTC ending in Z on the records that carry one. The Z is read as the
    offset it stands for, because on the oldest interpreter the harness
    supports `datetime.fromisoformat` reads an offset and not a Z, and any
    other offset is honoured as written. A record that is not an object, or whose
    timestamp is absent, is not a text, or is not a time that can be read,
    has none, and nothing here raises.
    """
    stamp = record.get("timestamp") if isinstance(record, dict) else None
    if not isinstance(stamp, str) or not stamp.strip():
        return None
    try:
        return datetime.fromisoformat(
            stamp.strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def _refused_at(ending: dict, now: float | None) -> float:
    """The epoch second the refused message was written, or `now`.

    Read off the message's own `timestamp` through `record_time`; where that
    is absent or unreadable, the moment the caller gives, and the wall clock
    where it gives none.
    """
    written = record_time(ending)
    if written is not None:
        return written
    return time.time() if now is None else now


def _limit_record(ending: dict, rejection: dict | None) -> dict | None:
    """The structured record of the limit this refusal met, if one was given.

    The refused message's own `api_error_params.rate_limit_info` first, and
    otherwise the `rate_limit_info` of the rate-limit event reporting
    `rejected` just before it. A record that is not an object is no record.
    """
    params = ending.get(ERROR_PARAMS)
    record = params.get(RATE_LIMIT_INFO) if isinstance(params, dict) else None
    if isinstance(record, dict):
        return record
    if isinstance(rejection, dict):
        record = rejection.get(RATE_LIMIT_INFO)
        if isinstance(record, dict) and record.get("status") == REJECTED:
            return record
    return None


def capacity_stop(
    result_event: dict | None,
    ending: dict | None,
    rejection: dict | None = None,
    *,
    now: float | None = None,
) -> CapacityStop | None:
    """Classify an invocation as a capacity stop, or not at all.

    `ending` is the assistant event that ended the invocation, which is the
    one the CLI flags, `result_event` the result event that followed it, and
    `rejection` the most recent rate-limit event the stream reported. A
    capacity stop is recognised by the `error` flag on `ending` alone — one of
    `CAPACITY_FLAGS` — and never by the wording of anything: an invocation the
    CLI did not flag is not a capacity stop, whatever its text says, and one it
    flagged is, whatever its text says. It is the message `login_stop` reads
    its own flag off.

    The reset is the `resetsAt` of the structured record (see
    `_limit_record`), and counts only where it is a number later than the
    moment of the refusal: the message's own timestamp, or `now` where it
    carries none. A record that is missing or unreadable, or a reset at or
    before that moment, gives no reset time. What the CLI said is the result
    event's text where it carries one, and the flagged message's own text
    otherwise.
    """
    if not isinstance(ending, dict):
        return None
    signal = ending.get("error")
    if signal not in CAPACITY_FLAGS:
        return None
    record = _limit_record(ending, rejection)
    reset = _number(record.get(RESETS_AT)) if record is not None else None
    if reset is not None and reset <= _refused_at(ending, now):
        reset = None
    said = (str((result_event or {}).get("result") or "").strip()
            or _message_text(ending))
    return CapacityStop(
        signal=signal,
        reset_at=reset,
        message=said or signal,
        limit_record=record is not None,
    )


def _message_text(event: dict) -> str:
    """The text an assistant event's message carries, joined."""
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return ""
    return " ".join(
        str(block.get("text") or "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    ).strip()


def login_stop(result_event: dict, ending: dict | None) -> LoginStop | None:
    """Classify an invocation as a login stop, or not at all.

    `ending` is the assistant event that ended the invocation, which is the
    one the CLI flags, and `result_event` is the result event that followed
    it. A login stop is recognised by the flag on `ending` alone and never by
    the wording of either: an invocation the CLI did not flag is not a login
    stop, whatever its text says about logging in. What the CLI said is taken
    from the result event's text where it carries one, and from the flagged
    message's own text otherwise.
    """
    if not isinstance(ending, dict) or ending.get("error") != AUTHENTICATION_FAILED:
        return None
    said = str(result_event.get("result") or "").strip() or _message_text(ending)
    return LoginStop(message=said or AUTHENTICATION_FAILED)


@dataclass
class AgentResult:
    ok: bool
    result_text: str
    #: What the invocation reported spending, in US dollars, taken from the
    #: total_cost_usd the result event already carries. Defaulted to None so a
    #: caller constructing a result without one — every fake runner the suite
    #: injects — is unchanged, and so that "this invocation reported no cost"
    #: stays distinguishable from "this invocation cost nothing".
    cost_usd: float | None = None
    #: Why this invocation stopped, when it stopped because capacity ran out.
    #: Defaulted to None for the reason `cost_usd` is: every fake runner in the
    #: suite constructs a result without one and none of them needs changing,
    #: and None keeps meaning "nothing was said" rather than "nothing was
    #: wrong". The coordinator routes on this field and on no string.
    capacity: CapacityStop | None = None
    #: Why this invocation stopped, when it stopped because its agent could not
    #: log in. Defaulted to None for the reason `capacity` is, so every fake
    #: runner in the suite stays valid without one. The coordinator routes on
    #: this field and on no string.
    login: LoginStop | None = None


def hooks_dir(harness_root: Path | None = None) -> Path:
    return (harness_root or HARNESS_ROOT) / "hooks"


def _rendered(node: Any, values: dict[str, str]) -> Any:
    """`node` with each placeholder replaced wherever a string carries one."""
    if isinstance(node, dict):
        return {key: _rendered(value, values) for key, value in node.items()}
    if isinstance(node, list):
        return [_rendered(item, values) for item in node]
    if isinstance(node, str):
        for placeholder, value in values.items():
            node = node.replace(placeholder, value)
        return node
    return node


def guard_settings(
    harness_root: Path | None = None,
    *,
    suite_command: str | None = None,
    run_dir: Path | None = None,
    stage: str | None = None,
) -> str | None:
    """The shipped hook declaration, with the guard's own path resolved.

    The declaration's shape lives in hooks/settings.json, a data file, because
    the harness root varies by installation and only the absolute path can be
    computed here. An absent, unreadable or unparseable declaration returns
    None and the stage runs without the hook: the guard is the net behind the
    allowlist, which is the gate, so failing to register it must not stop a run.

    `suite_command` is the target's configured test command, handed to the
    guard as its own argument so that the suite denial is decided from the
    target's configuration rather than from anything written here. It is
    rendered by loading the declaration as JSON, substituting, and dumping it
    again — a command carrying a quote cannot break a declaration built that
    way — and it is shell-quoted, so the hook runner's word splitting passes it
    to the guard as one word. Unset, the placeholder resolves to nothing and
    the guard is registered with exactly the command line it had before this
    argument existed.

    `run_dir` and `stage` are what a workflow stage invocation has and no other
    invocation does, so the Stop entry is rendered when both are given and
    dropped from the declaration when either is not — which is why the planner,
    the workflow selector and the inspector are given exactly the declaration
    they were given before that entry existed. It is dropped on a missing hook
    file too, for the reason an unregisterable guard returns None: a check the
    harness cannot install must not stop a run. Both are quoted for the reason
    the suite command is.

    Each hook is started through the interpreter running the harness, named
    first in its command, and the interpreter and the hook are written with
    forward slashes and quoted where they need to be: the hook runner reads
    the command as a POSIX shell does, Git Bash's on Windows.
    """
    directory = hooks_dir(harness_root)
    guard = directory / GUARD_NAME
    stop = directory / STOP_NAME
    try:
        declaration = json.loads(
            (directory / SETTINGS_NAME).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    if not guard.is_file():
        return None
    arguments = f" {shlex.quote(suite_command)}" if suite_command else ""
    stop_wanted = run_dir is not None and stage and stop.is_file()
    if not stop_wanted and isinstance(declaration.get("hooks"), dict):
        declaration["hooks"].pop(STOP_EVENT, None)
    stop_arguments = (
        f" {shlex.quote(str(run_dir))} {shlex.quote(str(stage))}"
        if stop_wanted
        else ""
    )
    return json.dumps(
        _rendered(
            declaration,
            {
                INTERPRETER_PLACEHOLDER: launching.shell_path(
                    launching.interpreter()),
                GUARD_PLACEHOLDER: launching.shell_path(guard),
                GUARD_ARGUMENTS_PLACEHOLDER: arguments,
                STOP_PLACEHOLDER: launching.shell_path(stop),
                STOP_ARGUMENTS_PLACEHOLDER: stop_arguments,
            },
        )
    )



#: How long an agent asked to stop is given before it is killed. It bounds a
#: wait for a process that has been told to exit, not how long a turn may take.
STOP_GRACE_SECONDS = 10


#: The attribute marking an OSError that names a write the harness could not
#: make. The run log's failures carry it, and so does every failure the story
#: coordinator composes for its own writes, so the coordinator's stop can say a
#: write failed exactly where one did and name any other operating-system
#: error in words that claim no write.
WRITE_FAILURE_MARK = "_l5_names_its_write"


#: The line each agent's turn opens its part of a log with, naming the stage
#: whose agent it is. `l5-watch` reads it to say whose the lines after it are.
TURN_OPENING = "===== stage: {stage} ====="


def _failed_log_write(log_path: Path, error: OSError) -> OSError:
    """An OSError naming the run log, where a failed write names nothing."""
    words = error.strerror or str(error) or type(error).__name__
    failure = OSError(f"could not append to the run log {log_path}: {words}")
    failure.errno = error.errno
    setattr(failure, WRITE_FAILURE_MARK, True)
    return failure


def _write_log(log, log_path: Path, text: str) -> None:
    """Append to the run log, naming it where the write fails.

    What is written is handed to the file before this returns, so whatever
    reads the log while the agent works finds each line once the harness has
    read it, rather than when a buffer happens to fill.
    """
    try:
        log.write(text)
        log.flush()
    except OSError as error:
        raise _failed_log_write(log_path, error) from error


def _close_log(log, log_path: Path) -> None:
    """Close the run log, naming it where the last of it cannot be written."""
    try:
        log.close()
    except OSError as error:
        raise _failed_log_write(log_path, error) from error


def _stop_and_wait(proc: subprocess.Popen) -> None:
    """Stop the agent's process and wait for it, killing it if it lingers.

    How it is stopped differs by system, so it is `process_tree`'s: told to
    stop and given the grace on macOS and Linux, as it always was, and stopped
    with every process it started on Windows.
    """
    process_tree.stop_agent(proc, STOP_GRACE_SECONDS)


def run_agent(
    prompt: str,
    *,
    stage: str,
    cwd: Path,
    log_path: Path,
    permission_mode: str = "acceptEdits",
    model: str | None = None,
    allowed_tools: list[str] | None = None,
    max_budget_usd: float | None = None,
    suite_command: str | None = None,
    run_dir: Path | None = None,
    effort: str | None = None,
) -> AgentResult:
    """Run `claude -p` with the rendered prompt on stdin.

    Raw stream-json output is appended to log_path, each line as it is read,
    so a run can be watched while its agent works and remains inspectable
    after the fact. The agent's final result message is
    returned to the coordinator, along with what the invocation reported
    spending, whether the service refused it for capacity, and whether it
    stopped because its agent could not log in. The text and the cost come off
    the one result event the loop below already reads. The two stops come off
    the assistant event that ended the invocation — the one the CLI flags when
    it was refused for capacity and when its agent could not log in — read as
    the loop passes it and classified at the result event that follows,
    together with the most recent rate-limit event, whose structured record
    carries the reset time. Nothing here reads the log back, and no wording is
    matched.

    Nothing here sets an environment for the CLI on macOS or Linux: it is
    started with no `env`, so it inherits the environment the harness was
    started from unchanged. That is how a long-lived token a developer
    exported before running `l5-run` reaches each agent, and why the harness
    never reads, stores or passes one itself. On Windows it inherits that same
    environment with Claude Code's PowerShell tool turned off, so the Bash
    tool the guard watches is the only shell an agent has; that environment is
    `launching.agent_environment`'s.

    The words that start the CLI are `launching.claude_command`'s: `claude`
    on PATH on macOS and Linux, as always; on Windows a native `claude.exe`
    on PATH, never a batch launcher; and on every system whatever
    `L5_CLAUDE_COMMAND` names, where it is set. Where none can be started it
    raises `launching.ClaudeUnavailable`, an `OSError`, before anything is
    started, as a missing `claude` always raised.

    `effort` is how hard this invocation thinks, one of `EFFORT_LEVELS`. It is
    appended to the command beside the model, because it is the same kind of
    fact: a property of the invocation the caller decides and this module only
    passes on. It is last in the signature rather than beside `model` there, so
    that the standing pin on this signature is satisfied by appending one name
    to its list of what was added since — which is the deliberate edit that pin
    asks a widening to cost. Unset, no effort argument appears in the command at
    all and it is
    exactly the command this built before the parameter existed — so an
    invocation under no declaration thinks as hard as the CLI's own default,
    which is what every invocation did before. Nothing here validates the
    level: a value the CLI does not accept is refused at pre-flight, so a typo
    costs a refused run rather than every invocation in one.

    `max_budget_usd` is the allowance this one invocation may spend. It is
    handed to the CLI, so the invocation stops itself rather than being stopped
    afterwards — which is what makes a ceiling a ceiling rather than a gate
    between stages. Unset, no budget argument appears in the command at all and
    it is exactly the command this built before the parameter existed.

    `suite_command` is the target's configured test command, passed on to the
    guard so it can deny a run of it. It is given only for a stage whose
    workflow entry declares that it runs no suite; unset, the guard is
    registered exactly as it was before the parameter existed and denies
    nothing on that account.

    `run_dir` is the run directory of a workflow stage invocation, handed on to
    `guard_settings` with the stage name it already has so the turn-end check
    can be registered against them. Unset, no Stop entry is declared at all and
    the settings are exactly the settings this built before the parameter
    existed.
    """
    cmd = [
        *launching.claude_command(),
        "-p",
        "--permission-mode",
        permission_mode,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    if allowed_tools:
        cmd += ["--allowedTools", *allowed_tools]
    # `is not None` rather than truthiness: zero is a deliberate refusal to
    # spend anything and must reach the CLI, where an unset budget must not.
    if max_budget_usd is not None:
        cmd += ["--max-budget-usd", str(max_budget_usd)]
    # Every stage invocation carries the deny-only Bash guard. The settings are
    # still resolved here rather than passed in, so no caller assembles the hook
    # declaration. What a caller does now carry, since story-073, is the
    # configured test command, threaded through `suite_command` for a stage
    # declaring `may_not_run_suite` — which is why a fake runner driving one of
    # the shipped definitions has to accept that keyword.
    settings = guard_settings(
        suite_command=suite_command, run_dir=run_dir, stage=stage
    )
    if settings:
        cmd += ["--settings", settings]

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(log_path, "a", encoding="utf-8", newline="\n")
    except OSError as error:
        raise _failed_log_write(log_path, error) from error
    result_text = ""
    cost_usd: float | None = None
    capacity: CapacityStop | None = None
    login: LoginStop | None = None
    # The most recent assistant event, kept so the result event that follows
    # can be classified against the message that ended the invocation, and the
    # most recent rate-limit event, whose record a refusal's reset is read
    # from where the refused message carries none of its own.
    ending: dict | None = None
    rejection: dict | None = None
    proc: subprocess.Popen | None = None
    try:
        _write_log(log, log_path, f"\n{TURN_OPENING.format(stage=stage)}\n")
        options = dict(
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            # The CLI writes UTF-8, and the prompt it reads is UTF-8, on every
            # system, whatever the locale's encoding is.
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
            text=True,
        )
        environment = launching.agent_environment()
        if environment is not None:
            options["env"] = environment
        # Started by this module's own `subprocess.Popen`, so a test standing
        # in for the CLI process here starts no real one.
        proc = process_tree.start_agent(cmd, popen=subprocess.Popen, **options)

        def feed() -> None:
            assert proc.stdin is not None
            try:
                proc.stdin.write(prompt)
                proc.stdin.close()
            except OSError:
                # The agent stopped reading before the prompt was all written:
                # the process is being stopped, or has died, and its exit
                # status is what says so.
                pass

        writer = threading.Thread(target=feed)
        writer.start()
        assert proc.stdout is not None
        for line in proc.stdout:
            _write_log(log, log_path, line)
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "assistant":
                ending = event
            if event.get("type") == RATE_LIMIT_EVENT:
                rejection = event
            if event.get("type") == "result":
                result_text = event.get("result") or ""
                # The cost is carried, not computed. It is read off the same
                # result event the text is read off, so nothing re-derives it
                # by reading the log back — that would be a second parser of
                # the harness's own output.
                reported = event.get("total_cost_usd")
                if isinstance(reported, (int, float)) and not isinstance(
                    reported, bool
                ):
                    cost_usd = float(reported)
                # And whether the service refused it for capacity, from the
                # flag on the assistant message that ended it and the
                # structured record of the limit, rather than from any wording.
                capacity = capacity_stop(event, ending, rejection)
                # And whether its agent could not log in, from the flag on the
                # assistant message that ended it rather than from any wording.
                login = login_stop(event, ending)
        writer.join()
        code = proc.wait()
        _close_log(log, log_path)
    except BaseException:
        # Handling the turn failed — most often the run log could not be
        # written. The agent's process is stopped and waited for before the
        # failure goes on, so nothing the run records about the stop is
        # recorded while an agent is still working in the tree.
        if proc is not None:
            _stop_and_wait(proc)
        try:
            log.close()
        except OSError:
            pass
        raise

    return AgentResult(
        ok=(code == 0),
        result_text=result_text,
        cost_usd=cost_usd,
        capacity=capacity,
        login=login,
    )
