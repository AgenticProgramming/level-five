"""Which operating system the harness is acting for.

The harness runs on macOS, Linux and Windows. The few mechanisms that really
differ between them — taking a lock, reading the keyboard, stopping a command
and everything it started, keeping the machine awake, finding and starting
programs, splitting a configured command into words, linking a directory,
replacing a file another program holds open, and choosing between
per-system configuration lines — each live in one small module of the
platform layer, named in `LAYER` below. Those modules, and no other module,
ask which system the harness is on, and they ask here.

Every module of the layer takes the system it acts for as an argument that
defaults to the running one, so its Windows logic can be exercised on any
system by naming Windows, and its Unix logic by naming POSIX.

macOS and Linux are one system here, POSIX: where they differ — which program
holds the machine awake — the module that cares reads `sys.platform` itself,
and it is a module of the layer.
"""
from __future__ import annotations

import os

#: The two systems the layer distinguishes.
WINDOWS = "windows"
POSIX = "posix"
SYSTEMS = (WINDOWS, POSIX)

#: The modules that make up the platform layer, by module name. They are the
#: only modules under `orchestration/`, `scripts/` and `hooks/` that ask which
#: system they are on, import a module that exists on one system only, or name
#: a process-creation setting only one system honours.
LAYER = (
    "operating_system",
    "exclusive_lock",
    "terminal_input",
    "process_tree",
    "keep_awake",
    "launching",
    "command_words",
    "directory_link",
    "atomic_write",
    "per_system_config",
)


def running() -> str:
    """The system this process is running on."""
    return WINDOWS if os.name == "nt" else POSIX


def resolve(system: str | None) -> str:
    """The system a caller asked to act for, or the running one where it named none.

    A name that is neither system is refused, so a typo in a test cannot
    quietly act for the running system instead.
    """
    if system is None:
        return running()
    if system not in SYSTEMS:
        raise ValueError(
            f"{system!r} is not a system the harness acts for; it acts for "
            f"{' and '.join(SYSTEMS)}"
        )
    return system
