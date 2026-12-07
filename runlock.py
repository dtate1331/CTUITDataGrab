"""
Prevents two pulls (daily run, backfill, or a manual "Run" click in Task
Scheduler) from writing the master CSVs at the same time - two processes each
rewriting the same file interleaves their bytes and corrupts it.

Uses an OS-level lock on a file in the project folder; Windows releases it
automatically when the process exits or crashes, so there's no stale lock to
clean up by hand.
"""

import msvcrt
import os

LOCK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".run.lock")

_lock_file = None  # kept open for the life of the process


def acquire():
    """Call once at the start of a run. Raises RuntimeError if another pull is
    already running."""
    global _lock_file
    if _lock_file is not None:
        return
    f = open(LOCK_PATH, "a+")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise RuntimeError(
            "Another CTUIT pull (daily run or backfill) is already running - "
            "not starting a second one. Wait for it to finish and try again."
        )
    _lock_file = f
