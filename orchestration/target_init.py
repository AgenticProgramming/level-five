"""Install the .harness/ structure into a target repository.

What `scripts/l5-init` does, held here so the script parses its arguments and
hands control over, which is what the architecture standard asks of scripts/.
The templates directory beside this module holds what is installed: the
starter configuration, the starter standards and the reference tracker
commands. Beside them, the harness's own list of the kinds a brief may be
filed under is copied to the path the starter configuration names, so a new
repository starts with a list of its own to edit rather than one it cannot.

The test command is written into the starter configuration through
`harness_config.written_value`, the one writer of a configured value, so the
configuration reads back exactly the command given. A command no
configuration line can hold is refused before anything is created.
"""
from __future__ import annotations

import sys
from pathlib import Path

import harness_config

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The test command a repository is initialised with when it names none.
DEFAULT_TEST_COMMAND = "echo 'no test command configured'"

#: The directories every initialised repository's .harness/ holds.
HARNESS_SUBDIRECTORIES = ("standards", "docs", "stories", "runs", "logs", "scripts")


def initialize(target: Path, test_command: str = DEFAULT_TEST_COMMAND,
               harness_root: Path | None = None) -> int:
    """Install .harness/ into `target`; zero when it was installed.

    A repository already holding .harness/config.yaml is refused, exit one,
    with nothing written. So is a test command no configuration line can
    hold, named with the reason on stderr, before anything is created; any
    other is written through `harness_config.written_value`, so
    `load_config` reads back exactly the command given. An unwritable
    repository raises, exiting non-zero as it always has.
    """
    harness_root = harness_root or HARNESS_ROOT
    templates = harness_root / "templates"
    harness_dir = target / ".harness"
    if (harness_dir / "config.yaml").is_file():
        print(f"{harness_dir} already initialized.", file=sys.stderr)
        return 1
    try:
        written = harness_config.written_value(test_command)
    except harness_config.UnwritableValue as refusal:
        print(f"The test command is refused: {refusal}", file=sys.stderr)
        return 1

    for sub in HARNESS_SUBDIRECTORIES:
        (harness_dir / sub).mkdir(parents=True, exist_ok=True)

    config = (templates / "config.yaml").read_text(encoding="utf-8")
    config = config.replace("{test_command}", written)
    # Unix line endings on every system, so the configuration a Windows
    # developer initializes is the file a Mac developer would have.
    (harness_dir / "config.yaml").write_text(config, encoding="utf-8",
                                             newline="\n")

    _install(templates / "standards", "*.md", harness_dir / "standards")

    # The reference tracker commands, installed executable because the harness
    # launches one as a command rather than reading it. One file answers every
    # job — it dispatches on its first argument — so the tracker commands
    # cannot be installed apart from each other: the sync job records a path
    # and a payload in a tracker item, the query job searches for what it
    # recorded, the item job publishes a planned story onto that same item
    # without disturbing either marker, and the pass and lookup jobs record a
    # passing suite run on a commit and find one, sharing one declaration of
    # what such a record looks like. A target opts in by naming a job in
    # sync_command, filed_query_command, item_update_command or
    # suite_pass_command; installing the file files nothing, asks nothing and
    # publishes nothing.
    _install(templates / "scripts", "*.sh", harness_dir / "scripts", mode=0o755)

    install_brief_categories(target, harness_root)

    print(f"Initialized {harness_dir}")
    print(
        "Next: replace the starter standards in .harness/standards/, edit the "
        "kinds of brief in the list the configuration names if this repository "
        "files different ones, then plan a story with l5-plan."
    )
    return 0


def _install(source: Path, pattern: str, destination: Path,
             mode: int | None = None) -> None:
    """Copy every template under `source` matching `pattern` into
    `destination`, in name order, and give each `mode` where one is named.

    The one copy loop: the starter standards and the reference tracker
    commands both go through it, so installing a file is written once. Each
    is copied byte for byte, so a template keeps its Unix line endings on
    every system: a tracker command Git Bash runs on Windows would fail on a
    carriage return at the end of each line.
    """
    for template in sorted(source.glob(pattern)):
        installed = destination / template.name
        installed.write_bytes(template.read_bytes())
        if mode is not None:
            installed.chmod(mode)


def install_brief_categories(target: Path, harness_root: Path | None = None) -> None:
    """Copy the harness's own list of brief kinds to where the installed
    configuration names this repository's list, byte for byte.

    The path is read off the configuration just written from the template,
    through the one resolver of the key, so the template is the one place it
    is stated and moving it there moves where the copy lands with no other
    edit. A configuration naming no list of its own reads the harness's, and
    nothing is copied for it.
    """
    harness_root = harness_root or HARNESS_ROOT
    shipped = harness_config.brief_categories_file(target, {}, harness_root)
    named = harness_config.brief_categories_file(
        target, harness_config.load_config(target), harness_root
    )
    if named == shipped:
        return
    named.parent.mkdir(parents=True, exist_ok=True)
    named.write_bytes(shipped.read_bytes())
