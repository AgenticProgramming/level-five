"""Independent validation for story-078: the shared pty teardown does not
race the status the test asserts.

`drain` in `tests/test_plan_commit.py` is the teardown every terminal-driven
module in this suite runs through. It used to give up after a window of
silence, close the pty master, and only then reap the child -- so the master
could be closed while the child still held it and still had unflushed output,
the child's exit-time flush then failed, and the status the parent read back
was the interpreter's flush-failure status rather than the one the child meant
to exit with. That is what turned `assert status == 130` into an observed
`120` in two full-suite runs on macOS.

What this module holds of that helper is its deadline: a child that never
exits is reported as a failure naming the deadline that expired -- never as a
skip -- and its process group is killed rather than left running. "The killed
child's process group does not survive" sits beside the same probe run
against that group while the child is still alive, which reports it alive.

The child driven here is of this module's making: a short script run under
`sys.executable` on a pty this module opens. One precondition depends on the
machine: the child has to have announced itself before the parent drives
`drain` against it, and `start_child` waits `ANNOUNCE_DEADLINE` for that
announcement. A child that has not spoken by then is killed and reaped, and
what is reported is `machine_load.inconclusive` rather than a failure -- the
test never reached the teardown it exists to be about, so a failure would say
the teardown is broken when what happened is that the run could not be
conducted. The child ignores the interrupt from before it announces and never
exits, so nothing but the deadline ends it, and how slowly it runs decides
nothing else about it.
"""
import os
import selectors
import signal
import subprocess
import sys
import textwrap
import time

import pytest

import conftest
import machine_load
from test_plan_commit import drain

# A module that exists on macOS and Linux only, bound where it exists so this
# module loads on Windows too; a test using it there fails naming it.
pty = conftest.module_where_it_exists("pty")

#: The status a child below exits with when it takes the signal: the one
#: story-023's contract asserts, which is the status the old teardown
#: substituted.
SIGNAL_STATUS = 130

#: How long a child's signal handler waits before it exits, holding any
#: buffered output that long.
HANDLER_DELAY = 0.4

#: How long a child gets to announce itself before the helper gives up. A
#: child that dies before announcing leaves nothing to wait for, so this is a
#: hang guard rather than a timing tolerance.
ANNOUNCE_DEADLINE = 30.0

def _appended(fragment: str) -> str:
    """A fragment ready to append at column zero, or nothing where it is empty.

    Appended rather than interpolated into the indented templates below: a
    multi-line fragment substituted there would carry the template's
    indentation on its first line and none on the rest, which
    `textwrap.dedent` cannot repair and the child would refuse to run.
    """
    dedented = textwrap.dedent(fragment).strip("\n")
    return dedented + "\n" if dedented else ""


def child_source(body: str, *, before_announcing: str = "") -> str:
    """A child that announces itself, then runs `body`.

    The announcement goes to stderr and is flushed there, so the parent can
    wait for the child to be running before it acts on it. It goes to stderr
    because that stream's buffer is separate from stdout's: announcing flushes
    nothing a child holds in stdout's buffer, so output written there with no
    newline stays in the interpreter's own buffer across the announcement,
    which is the condition the substitution needs -- output that has left the
    buffer for the kernel is already written and there is nothing left to fail
    at exit. Both streams are the same pty, so the parent reads the
    announcement wherever it went.

    `before_announcing` is where a case puts whatever its child must already
    have in place when the parent acts on it, such as the interrupt the child
    below ignores. The announcement is the child's claim to be *ready for what
    the parent does next* rather than merely to have started, because the
    parent acts the instant it
    reads "ready": setup left in `body` is setup a child descheduled between
    the flush and its first line has not reached when the parent acts, and the
    case then observes a child acted on too early rather than the teardown it
    exists to be about. That is not
    hypothetical -- a registration in `body` cost a clean-clone run of this
    suite one failure, the child taking the signal with nothing registered,
    exiting with the signal's own status and writing nothing at all. The
    window is a couple of bytecodes wide and an `import` sits inside it, which
    is enough under a loaded machine; closing it is cheaper than tolerating
    it, and a bound would only have moved the load at which it reopens. A case
    with nothing to set up passes nothing.
    """
    setting_up = textwrap.dedent(f"""\
        import signal, sys, time

        def handler(signum, frame):
            time.sleep({HANDLER_DELAY})
            sys.exit({SIGNAL_STATUS})

        signal.signal(signal.SIGINT, handler)
        # Closing the master hangs the child's terminal up as well as
        # orphaning its buffered output. Ignoring the hangup leaves the flush
        # as the only way a closed master can reach this child, so what the
        # control below demonstrates is the flush and nothing else.
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        """)
    announcing = textwrap.dedent("""\
        sys.stderr.write("ready\\n")
        sys.stderr.flush()
        """)
    return (setting_up + _appended(before_announcing)
            + announcing + _appended(body))


#: Never exits and never says anything more, so only a deadline ends it. It
#: ignores the interrupt from before it announces, so nothing a parent sends
#: once it has heard the announcement ends it either.
CHILD_THAT_NEVER_EXITS = child_source(
    'time.sleep(600)',
    before_announcing='signal.signal(signal.SIGINT, signal.SIG_IGN)')

def start_child(source: str):
    """Start a child on a pty of this module's making, running once it is.

    Returns the child, its pty master, and everything this helper read while
    waiting for the announcement, with the announcement itself taken out: what
    the child said before "ready" as well as whatever followed it in the same
    read. That third value is returned rather than discarded because a child
    can write a line ahead of its announcement -- a case's `before_announcing`
    is where it goes when the parent depends on it -- and a single read of the
    pty can carry the announcement and the child's next line together, so a
    test that asserts on what a teardown read would otherwise be missing a line
    this helper swallowed.
    """
    master, slave = pty.openpty()
    process = subprocess.Popen(
        [sys.executable, "-c", source],
        stdin=slave, stdout=slave, stderr=slave,
        start_new_session=True,
    )
    os.close(slave)
    announcement = b""
    # Bounded for the reason this whole module exists: an unbounded read of a
    # pty spins at full CPU when the child dies before it announces, and there
    # is nothing left to wait for. A child that never says "ready" is killed
    # and reported here rather than hanging the suite that runs this module.
    selector = selectors.DefaultSelector()
    selector.register(master, selectors.EVENT_READ)
    expires = time.monotonic() + ANNOUNCE_DEADLINE
    try:
        while b"ready" not in announcement:
            remaining = expires - time.monotonic()
            if remaining <= 0 or not selector.select(timeout=remaining):
                break
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break        # EIO: the child closed its side without announcing
            if not chunk:            # the same thing, where the platform reports
                break                # end of file rather than raising
            announcement += chunk
    finally:
        selector.close()
    if b"ready" not in announcement:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        process.wait(timeout=30)
        os.close(master)
        # The child is still killed and reaped; what changes is what is
        # reported. The announcement is a precondition of every case in this
        # module rather than any case's subject, so a child that never got as
        # far as speaking leaves the teardown untested rather than refuted.
        machine_load.inconclusive(
            f"the child never announced itself within "
            f"{ANNOUNCE_DEADLINE:g}s; it exited {process.returncode}")
    # Split on the announcement alone, not on the newline after it: a pty
    # translates the child's "\n" into "\r\n" on its way out, so a separator
    # carrying the newline matches nothing and would silently return "".
    before, _, after = announcement.decode(errors="replace").partition("ready")
    return process, master, before + after


def process_group_is_alive(pgid: int) -> bool:
    """Whether any process in `pgid` is still there to be signalled."""
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


# --------------------------------------------------------------------------
# The bound on a child that never exits.
# --------------------------------------------------------------------------


# The teardown is the pseudo-terminal's, and Windows has none: every case
# driving `drain` is itself skipped there, and what this checks of the hung
# child, that it is ended with everything it started, is checked on Windows
# against a real process tree by the counterpart named.
@conftest.skipped_on_windows(
    "tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py"
    "::test_a_stopped_command_leaves_nothing_it_started_running")
def test_a_child_that_never_exits_fails_naming_the_deadline():
    process, master, _ = start_child(CHILD_THAT_NEVER_EXITS)
    pgid = os.getpgid(process.pid)
    # The negative control for the absence asserted below: the same probe,
    # against this same group while the child is still running, reports it
    # alive -- so a report of "gone" afterwards is the kill and not a probe
    # that has stopped seeing anything.
    assert process_group_is_alive(pgid)

    # The child is one that never exits, driven against a deadline chosen to
    # expire. An expiry is a failure for every caller of `drain` -- the
    # deadline is the floor under a hang, and nothing a caller passes makes it
    # a skip. A skip is caught beside the failure so that one reddens this case
    # rather than being reported as a skip of it.
    with pytest.raises((AssertionError, pytest.skip.Exception)) as raised:
        drain(process, master, deadline=1.0)

    assert raised.type is AssertionError, (
        f"the expiry was reported as something other than a failure: "
        f"{raised.type.__name__}: {raised.value}")
    assert "1s" in str(raised.value), (
        f"the failure did not name the deadline that expired: {raised.value}")
    assert not process_group_is_alive(pgid)
    assert process.poll() is not None, "the hung child was never reaped"
