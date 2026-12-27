"""The failure contract that the ledger's retirement derives from.

`read_worker_error` reads the pinned step transcript and `classify` maps one failure text to one
failure class, so retry, deferral and budget accounting read evidence rather than wording.

Only `work_contract` failures belong to the work item: they consume its correction/retry budget and
can end in `failed-work`. Provider, gateway, timeout and output-contract failures describe the
service or the model call, not the candidate, so they must never consume that budget; the controller
defers transient ones and trips a provider-level pause/alarm on configuration and budget faults.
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

PROVIDER_PRE_INFERENCE = "provider_pre_inference"
PROVIDER_CONFIGURATION = "provider_configuration"
PROVIDER_BUDGET = "provider_budget"
LEDGER_BUDGET = "ledger_budget"
PROVIDER_TIMEOUT = "provider_timeout"
OUTPUT_CONTRACT = "output_contract"
WORK_CONTRACT = "work_contract"
INTERRUPTED = "interrupted"

FAILURE_CLASSES = (
    PROVIDER_PRE_INFERENCE,
    PROVIDER_CONFIGURATION,
    PROVIDER_BUDGET,
    LEDGER_BUDGET,
    PROVIDER_TIMEOUT,
    OUTPUT_CONTRACT,
    WORK_CONTRACT,
    INTERRUPTED,
)
# Failure classes that never charge the work item's correction/retry budget.
NON_WORK_CLASSES = frozenset({
    PROVIDER_PRE_INFERENCE, PROVIDER_CONFIGURATION, PROVIDER_BUDGET, LEDGER_BUDGET, PROVIDER_TIMEOUT,
    OUTPUT_CONTRACT, INTERRUPTED,
})
# Provider faults that must fail fast at controller level (pause/alarm), not per-item retry.
PROVIDER_FAULT_CLASSES = frozenset({PROVIDER_CONFIGURATION, PROVIDER_BUDGET})
# Non-work failures that return the claim without charging an item retry.
RETRYABLE_NON_WORK_CLASSES = frozenset({PROVIDER_PRE_INFERENCE, LEDGER_BUDGET, PROVIDER_TIMEOUT,
                                        OUTPUT_CONTRACT})

_PRE_INFERENCE_SIGNALS = (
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
    "connection",
    "could not read from remote repository",
    "permission denied (publickey)",
    "failed to update public key",
    "forgejo: internal server connection error",
    "bad gateway",
    "gateway upstream error",
    "gateway timeout",
    "unreconciled provider request",
    "run not admitted or project paused",
    "settings reload",
    "settings_reload",
    "project settings changed",
    "database is locked",
    "cannot lock ref",
    # A forge momentarily refusing a merge ("Please try again later") must retry the step, never rework.
    "forgejo: quota exceeded",
    "temporarily unavailable",
    "try again later",
    "service unavailable",
    "overloaded",
)

_TIMEOUT_SIGNALS = (
    "timeout",
    "timed out",
    "deadline exceeded",
    "deadline reached",
    "step interrupted: deadline",
    "interrupted turn",
    "interrupted_turn",
    "stopped before completion",
    "forced shutdown",
    "timeoutexpired",
)

_BUDGET_SIGNALS = (
    "provider credit exhausted",
    "credit exhausted",
    "provider budget exhausted",
    "gateway budget exhausted",
    "daily budget",
    "provider quota exceeded",
    "api quota exceeded",
    "openrouter quota exceeded",
    "insufficient credit",
    "insufficient balance",
    "insufficient funds",
    "insufficient_quota",
    "payment required",
    "http 402",
)

_CONFIGURATION_SIGNALS = (
    "credentials rejected",
    "credentials expired",
    "credential",
    "unauthorized",
    "forbidden",
    "route differs from the approved",
    "different or missing deployment id",
    "deployment authorization",
    "no endpoints found",
    "model_not_found",
    "model not found",
    "model does not exist",
    "unknown model",
    "deployment not found",
    "invalid model",
    "http 401",
    "http 403",
    "http 404",
)

_OUTPUT_CONTRACT_SIGNALS = (
    "did not return a single complete response",
    "did not return plain assistant text",
    "did not finish the answer",
    "assistant reply is not a single json object",
    "expected a json object",
    "tool call markup as final text",
    "tool-call markup as final text",
    "tool markup as final text",
    "unexpected tools or non-text provider output",
    "unexpected tools or non text provider output",
    "incomplete handover",
    "incomplete retrospective",
    "invalid retrospective",
    "unknown protection verdict",
    "unknown test integrity",
    "missing text",
    "missing or duplicated criterion",
    "invalid criterion verdict",
    "invalid review prediction",
    "invalid review checklist",
    "invalid referee decision",
    "invalid not_reproduced_kind",
    "invalid category-only result",
    "invalid dedupe decision",
    "invalid review probability",
    "empty response",
    "non json response",
    "non-json response",
    "your last reply",
    "expected list:",
    "plan leaves a criterion uncovered",
    "unknown criterion or forward/cyclic dependency",
    "invalid criterion",
    "invalid criterion revision",
    "new subcommand needs an executable criterion",
    "missing regression sensor",
    "protection may only touch tests",
    "cited path absent at base revision",
    "cited symbol not defined",
    "cited range past eof",
    "cited test case not found",
    "cited source unreadable at base revision",
    "cited source unparseable at base revision",
    "citation gate needs the base revision snapshot",
    "edit would overwrite",
    "edit preimage is missing or ambiguous",
    "the proposed edit did not apply",
    "the declared mutation did not apply",
    "the guard edit did not apply",
    "invalid edit",
    "possible secret in model edit",
    "pending request or step iteration limit",
    "step iteration limit",
    "context threshold reached",
    "edits must be an array",
    "guards must be an array",
    "criteria must be an array",
    "provider did not finish the answer",
    "provider did not return a single complete response",
)

# Bare status numbers are matched on token boundaries, so an incidental 4290 is not a rate limit.
_TRANSIENT_PATTERNS = (
    re.compile(r"\b429\b"),
    re.compile(r"\b(?:500|502|503|504|408)\b"),
)
_CONFIG_PATTERNS = (
    re.compile(r"\b(?:401|403|404)\b"),
)
_BUDGET_PATTERNS = (
    re.compile(r"\b402\b"),
)


def clean(text):
    """Bounded, UTF-8-safe failure text: no NUL, no lone surrogate, no unbounded durable row."""
    if not isinstance(text, str):
        return None
    text = text.encode("utf-8", "replace").decode("utf-8").replace("\x00", " ").strip()
    return text[:MAX_ERROR_CHARS] or None


def classify(text, reason=""):
    """Map one failure evidence text to its failure taxonomy class.

    Absent evidence stays 'interrupted' whatever wording the caller supplies as `reason`. The
    returned class distinguishes the provider/gateway, timeout and output-contract failures from
    a work-contract failure; only `work_contract` charges the work item's correction budget.
    """
    if reason is not None and not isinstance(reason, str):
        raise TypeError("failure reason must be text")
    cleaned = clean(text)
    if cleaned is None:
        return INTERRUPTED
    # Fold hyphens to spaces so hyphenated and spaced spellings meet the listed space forms:
    # 'rate-limit' -> 'rate limit', 'timed-out' -> 'timed out', '429-throttled' -> '429 throttled'.
    folded = " ".join(cleaned.lower().replace("-", " ").split())
    if "temporarily unavailable" in folded or "try again later" in folded:
        return PROVIDER_PRE_INFERENCE
    if ("work remains queued" in folded and "budget" in folded) or "sofa ledger budget" in folded:
        return LEDGER_BUDGET
    if "budget exhausted" in folded and not any(
            term in folded for term in ("provider", "gateway", "credit", "daily", "quota")):
        return LEDGER_BUDGET
    if any(pattern.search(folded) for pattern in _BUDGET_PATTERNS) or any(
            signal in folded for signal in _BUDGET_SIGNALS):
        return PROVIDER_BUDGET
    if any(pattern.search(folded) for pattern in _CONFIG_PATTERNS) or any(
            signal in folded for signal in _CONFIGURATION_SIGNALS):
        return PROVIDER_CONFIGURATION
    if any(signal in folded for signal in _TIMEOUT_SIGNALS):
        return PROVIDER_TIMEOUT
    if any(signal in folded for signal in _OUTPUT_CONTRACT_SIGNALS):
        return OUTPUT_CONTRACT
    if any(signal in folded for signal in _PRE_INFERENCE_SIGNALS) or any(
            pattern.search(folded) for pattern in _TRANSIENT_PATTERNS):
        return PROVIDER_PRE_INFERENCE
    return WORK_CONTRACT


def charges_item_budget(text, reason=""):
    """True only for a work-contract failure: the candidate, not the provider/model, is at fault."""
    return classify(text, reason) == WORK_CONTRACT


def is_provider_fault(text, reason=""):
    """True for configuration/budget faults the controller pauses on instead of retrying per item."""
    return classify(text, reason) in PROVIDER_FAULT_CLASSES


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
