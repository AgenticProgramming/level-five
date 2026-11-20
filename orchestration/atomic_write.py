"""Writing a JSON record so that a reader finds the old record or the new one.

The one implementation of that write in the harness. A record written by
emptying its file and then refilling it is half a record for as long as the
refill takes, and a crash or a full disk inside that window leaves a file that
exists and cannot be read. Written here instead, the record goes to a
temporary file in the same directory, is flushed and synced to the disk, and
is then replaced into place in one step, so what a reader can find at the
record's name is either the record that was there before or the whole new
one, and never part of either.

The temporary sits beside the record because a replace is one step only
within one filesystem, and it is named so that no glob over that directory
matches it: it carries a suffix no reader of the directory reads, so even the
moment before the replace holds nothing a reader would meet. On any failure —
the directory cannot be made, the temporary cannot be created, a value cannot
be rendered, the disk is full, the replace is refused — the temporary is
removed and the error is raised as the operating system gave it, and the
record that was there before is left exactly as it was, or no record where
there was none. Whoever calls this decides what a failure costs.

Its callers are the durable queue's entries and the inspection's three
records in a run directory — the findings record, the held record and the
decisions record. The queue passes its own temporary prefix, its own suffix
and its sorted key order, so an entry is written byte for byte as it was
before the write moved here.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

#: The suffix a temporary carries until it is replaced into place. No reader
#: of a directory these records live in reads a name ending this way.
PARTIAL_SUFFIX = ".partial"


def write_json(path: Path, value, *, prefix: str | None = None,
               suffix: str = PARTIAL_SUFFIX, sort_keys: bool = False) -> Path:
    """Write `value` as JSON to `path` through a temporary replaced into place.

    The text is the value rendered with an indent of two, keys sorted where
    `sort_keys` asks for it, and a closing newline. `prefix` begins the
    temporary's name, defaulting to a dot and the record's own name, and
    `suffix` ends it. The parent directory is made where it is missing.

    Returns the path written. Raises whatever the write met, after removing
    the temporary, so the record already at `path` is untouched.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, indent=2, sort_keys=sort_keys) + "\n"
    handle, temporary = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}." if prefix is None else prefix,
        suffix=suffix,
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as open_file:
            open_file.write(text)
            open_file.flush()
            os.fsync(open_file.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path
