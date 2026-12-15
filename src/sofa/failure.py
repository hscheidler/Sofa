"""The failure contract that the ledger's retirement derives from.

`read_worker_error` reads the pinned step transcript and `classify` maps one failure text to one
class, so a retry decision reads evidence rather than wording. `retire_local_attempt` is the only
writer wired to this module here: cancel_local_attempt, defer_local_attempt and the
MODEL_UNAVAILABLE prefix site keep their inline logic until the separate migration work item.

`classify` grades the exact string the writer records, so a persisted (error, error_class) pair
never disagrees: `retire_local_attempt` chooses the recorded text first (caller error, worker
transcript line, earlier row error) and only then classifies that same text.
"""

import json
import os
import re
from typing import Optional

MAX_ERROR_CHARS = 2000

# A worker can write one unterminated line larger than memory; lines are read in bounded chunks and an
# over-long line is drained and skipped, so no single read materializes more than this bound.
MAX_LINE_CHARS = 1 << 20

# Total scan bound: the worker has exited, so one retirement need not read a pathological many-gigabyte
# transcript to completion. Past this many characters the scan stops and returns the best text found so far.
MAX_SCAN_CHARS = 8 << 20

TRANSIENT_SIGNALS = (
    "model unavailable",
    "model_unavailable",
    "deployment unavailable",
    "deployment_unavailable",
    "unavailable",
    "rate limit",
    "rate_limit",
    "rate limited",
    "too many requests",
    "no inference",
    "interrupted turn",
    "interrupted_turn",
    "timeout",
    "timed out",
    "connection",
    "bad gateway",
    "gateway upstream error",
    "settings reload",
    "settings_reload",
    # A concurrent writer briefly holding the SQLite ledger must be retried, not parked as fatal.
    "database is locked",
    # A forge momentarily refusing a merge ("Please try again later") must retry the step, never rework.
    "temporarily unavailable",
    "try again later",
    # A pool paused by an unreconciled request is transient: the controller retires the worker-less
    # reservation and clears the pause, so a step refused by it should defer, not fail and charge a retry.
    "unreconciled provider request",
    # The same pause, refused at request time: `begin_request` raises this when the pool it reads is paused (or
    # the run is no longer reserved), which is a pre-inference refusal - nothing was generated - so it must
    # defer like the pause itself instead of charging the item a retry for a provider-side stall.
    "run not admitted or project paused",
    # A provider/model answer that did not arrive as the step expected is a transient refusal: retrying is the
    # right response and the item is not at fault. These match report.TRANSIENT so retirement and reporting
    # agree; without them a truncated answer charged the item a retry and held it for inspection.
    "did not return a single complete response",
    "did not return plain assistant text",
    "did not finish the answer",
    "assistant reply is not a single json object",
    "tool call markup as final text",
    "unexpected tools or non text provider output",
    "incomplete handover",
    "unknown protection verdict",
    "unknown test integrity",
    "missing text",
    "edit would overwrite",
    "empty response",
    "non json response",
    # The gateway/implement corrective re-ask refused a model formatting slip (empty reply, prose, a missing
    # required key or a wrong value type). The provider/model did not answer the step, not the work item, so
    # defer instead of charging a retry and eventually holding for inspection.
    "your last reply",
    "stopped before completion",
    # A worker pins the workflow stamp at launch and refuses when the config on disk changed under it (e.g. a
    # deploy syncs config before draining). report.failure_class already calls this transient; the retirement
    # path must agree, so the step defers until the relaunch instead of charging the item a retry.
    "project settings changed",
)

# Bare status numbers are matched on token boundaries, so an incidental 4290 is not a rate limit.
TRANSIENT_PATTERNS = (re.compile(r"\b429\b"),)


def clean(text):
    """Bounded, UTF-8-safe failure text: no NUL, no lone surrogate, no unbounded durable row."""
    if not isinstance(text, str):
        return None
    text = text.encode("utf-8", "replace").decode("utf-8").replace("\x00", " ").strip()
    return text[:MAX_ERROR_CHARS] or None


def classify(text, reason=""):
    """'interrupted' for absent evidence, 'transient' for a documented retryable signal, else 'fatal'.

    `reason` is the caller's retirement wording. It is accepted so a caller can pass its context and is
    never classified: absent transcript text stays 'interrupted' whatever that wording says, which keeps
    a reason of 'interrupted' from being graded fatal by accident.
    """
    if reason is not None and not isinstance(reason, str):
        raise TypeError("failure reason must be text")
    cleaned = clean(text)
    if cleaned is None:
        return "interrupted"
    # Fold hyphens to spaces so hyphenated and spaced spellings meet the listed space forms:
    # 'rate-limit' -> 'rate limit', 'timed-out' -> 'timed out', '429-throttled' -> '429 throttled'.
    folded = " ".join(cleaned.lower().replace("-", " ").split())
    if any(signal in folded for signal in TRANSIENT_SIGNALS):
        return "transient"
    if any(pattern.search(folded) for pattern in TRANSIENT_PATTERNS):
        return "transient"
    return "fatal"


def _worker_error(line):
    if "worker.error" not in line:
        return None
    try:
        record = json.loads(line)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict) or record.get("event") != "worker.error":
        return None
    return clean(record.get("error"))


def read_worker_error(step_log):
    """The last worker.error line's error text in the pinned transcript, or None when it has none.

    A missing or unreadable path, a line that is not JSON, and worker-written content that cannot be
    decoded or persisted all read as 'no evidence': the reader never raises out of a retirement. The
    path is accepted as text or as a path object; anything else is 'no evidence' too. The scan is bounded
    in memory per line and in total characters, so one pathological transcript cannot delay a retirement
    without limit; the best worker.error text found before the bound is returned.
    """
    if isinstance(step_log, os.PathLike):
        try:
            step_log = os.fspath(step_log)
        except TypeError:
            return None
    if not isinstance(step_log, str) or not step_log:
        return None
    try:
        handle = open(step_log, encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return None
    found: Optional[str] = None
    scanned = 0
    with handle:
        try:
            while scanned <= MAX_SCAN_CHARS:
                # Bounded reads: text-mode iteration materializes the whole line before any length check,
                # so one unterminated line could raise MemoryError out of a retirement. readline(n) never
                # returns more than n characters; an over-long line is drained chunk by chunk and skipped.
                line = handle.readline(MAX_LINE_CHARS + 1)
                if not line:
                    break
                scanned += len(line)
                if len(line) > MAX_LINE_CHARS:
                    while line and not line.endswith("\n") and scanned <= MAX_SCAN_CHARS:
                        line = handle.readline(MAX_LINE_CHARS)
                        scanned += len(line)
                    continue
                found = _worker_error(line) or found
        except (OSError, ValueError):
            return found
    return found
