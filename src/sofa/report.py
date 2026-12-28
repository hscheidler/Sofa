"""A read-only status report over a project's work records, step ledger and controller log.

No dashboard yet: this presents the work as the queues a user thinks in — the input queues
that accept new issues, the internal queues where work waits, and the outputs that left the
backlog — plus step-run health (fatal vs transient failures) and cost by provider and model.
It never writes.
"""

import collections
import hashlib
import json
import re
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any

import yaml

from . import project_config
from .storage import is_parked, stalled_dependents


def prerequisite_state(issue):
    """The stall state of one prerequisite: closed, parked, held or open.

    One predicate shared with ``stalled_dependents`` and ``decisions._blocking_reasons``, so the report
    section and the offers blocker cannot disagree about which prerequisite still holds a dependent.
    """
    if issue.get("status") == "closed":
        return "closed"
    if is_parked(issue):
        return "parked"
    if "sofa:needs-inspection" in _labels(issue):
        return "held"
    return "open"


def stall_reason(issue, state):
    """Why one prerequisite still holds a dependent: its recorded park_reason, or 'held'.

    Both arms of the contracts the report and offers render: a parked prerequisite names its recorded reason
    and falls back to the documented text when none was recorded; a held prerequisite reads 'held'.
    """
    if state == "parked":
        return " ".join((_meta(issue).get("park_reason")
                         or "parked without a recorded reason").split())[:110]
    if state == "held":
        return "held"
    return state


def _meta(issue):
    return (issue.get("metadata") or {}).get("sofa") or {}


def _labels(issue):
    return issue.get("labels") or []


# The cached states the block lists, plus the one bucket the report derives itself: parking an item does not
# close its pull request, so a parked item's PR is reported under PARKED_OPEN instead of vanishing from the block.
_PR_STATES = ("in_review", "gated", "abandoned")
_PR_PARKED_OPEN = "parked_open"
_PR_SHOWN_MAX = 12


def _pr_sort_key(record):
    """Oldest instant first: a cached stamp may render one instant several ways (``Z`` versus
    ``+00:00``, differing fraction precision), so comparing strings would order 09:00:00.5Z before
    09:00:00Z. A stamp that cannot be parsed keeps a raw-string order after the parseable ones, so a
    malformed record renders last instead of raising out of a report.
    """
    raw = record.get("updated_at") or ""
    if not raw:
        return (1, 0.0, "")
    try:
        instant = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return (1, 0.0, raw)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return (0, instant.timestamp(), raw)


def _pr_bucket(issue, state):
    """The bucket a local PR record lands in, or None when the record is not shown.

    Parking an item does not close its pull request: a parked item's PR is still open
    (``parked_open``) unless the cached record already reads ``abandoned``. Hiding a parked item's
    PR would report the item as having no pull request at all, which is the failure this seam
    prevents. The decision lives in one named place so the parked_open bind is readable and the
    bucket cannot drift from the state whitelist beside it.
    """
    if is_parked(issue) and state != "abandoned":
        return _PR_PARKED_OPEN
    if state in _PR_STATES:
        return state
    return None


def _pull_requests(issues):
    """Local PR records only: no forge call, no network. Oldest updated first, capped."""
    records = []
    for issue in issues:
        # A store that yields a non-mapping row must not raise out of the report: skip it, the same way a
        # malformed sofa metadata mapping is skipped below.
        if not isinstance(issue, dict):
            continue
        if issue.get("status") == "closed":
            continue
        meta = _meta(issue)
        # Malformed sofa metadata (a string or list where a mapping belongs) must not raise out of the report:
        # skip that record, so one bad item cannot blank every other figure build() computes.
        if not isinstance(meta, dict):
            continue
        pr = meta.get("pull_request")
        if not isinstance(pr, dict):
            continue
        state = str(pr.get("state") or "").strip().lower()
        bucket = _pr_bucket(issue, state)
        if bucket is None:
            continue
        records.append({"id": issue.get("id"), "number": pr.get("number"),
                        "state": bucket, "updated_at": str(pr.get("updated_at") or "")})
    # Ties break on the item id, so the block orders the same whatever order the store lists its issues in.
    records.sort(key=lambda record: (_pr_sort_key(record), str(record.get("id") or "")))
    return records[:_PR_SHOWN_MAX]


# A step failure is transient when retrying without operator action is the right response (a provider rate
# limit, an unavailable deployment, an interrupted turn, a settings reload, or a provider/model answer that
# did not arrive as the step expected); anything else needs a person.
TRANSIENT = ("rate-limited", "too many requests", "http 429", "no inference", "unavailable",
             "timed out", "timeout", "connection", "bad gateway", "gateway upstream error",
             "did not return a single complete response",
             "did not return plain assistant text", "did not finish the answer",
             "assistant reply is not a single json object", "tool-call markup as final text",
             "unexpected tools or non-text provider output",
             "incomplete handover", "unknown protection verdict", "unknown test integrity", "missing text",
             "edit would overwrite",
             "empty response", "non-json response", "your last reply",
             "stopped before completion", "project settings changed", "database is locked")


def failure_class(error):
    """Report display class: retryable provider/timeout/output failures vs needs-attention ones.

    The ledger stores the finer failure taxonomy; the human report keeps its two-line retry-waste vs
    needs-attention summary.
    """
    from .failure import (OUTPUT_CONTRACT, PROVIDER_PRE_INFERENCE, PROVIDER_TIMEOUT, classify)
    return "transient" if classify(error) in (PROVIDER_PRE_INFERENCE, PROVIDER_TIMEOUT, OUTPUT_CONTRACT) else "fatal"


def _reason(error):
    return re.sub(r"\d+", "N", (error or "").strip())[:72]


def _close_reason(issue):
    """The text that took the entry out of the backlog, from its one home: the tracker close event, presented as
    ``close_reason`` (the field the work-item schema names). No caller keeps a second copy in metadata."""
    return " ".join(str(issue.get("close_reason") or "").split())


# A closed entry is reported by what it became, not by the fact that it closed. First match wins; a reason that
# matches nothing is shown as itself so the operator can still see why the item left.
OUTCOMES = (
    ("abandoned", ("abandoned",)),
    ("not-reproducible", ("not reproduced", "not reproducible",
                          "no trustworthy failing test", "no trustworthy failure")),
    ("not-a-defect", ("not-a-defect", "not a defect")),
    ("fixed-directly", ("fixed directly", "applied directly", "fixed in place", "fixed in the same commit",
                        "completed directly by operator")),
    ("other", ("other work class",)),
    ("superseded", ("superseded", "already present", "already implemented", "already exists", "already at",
                    "already does", "already done", "obsolete", "no longer needed", "no candidate")),
    ("done", ("planned tasks completed", "planned tasks are closed", "merged pull request",
              "accepted experiment revision")),
)
GATE_STATES = ("approved", "denied", "expired")
COLON_CODE_ALIASES = {"completed": "done"}


def outcome(issue):
    """Why a closed entry left the backlog: a short category, or the reason text itself — never a bare 'closed'.

    A gate record is not work: it records a decision, so it is reported by that decision and never by the free
    text of the operator's answer (which can contain any word, "duplicate" included). A work item is a duplicate
    because its metadata names the original (`duplicate_of`); a close reason that *leads* with "duplicate" (a
    manual or legacy close) is one too, but a bare mention of the word is not.
    """
    meta = _meta(issue)
    if issue.get("type") == "gate":
        state = str(meta.get("state") or "").strip().lower()
        return "gate-" + (state if state in GATE_STATES else "closed")
    if meta.get("duplicate_of"):
        return "duplicate"
    reason = _close_reason(issue)
    if not reason:
        return "closed-without-reason"
    low = reason.lower()
    # Operator closures prepend who closed the item to the outcome text. Strip that framing before reading the
    # outcome so "Closed by operator: all N planned tasks are closed" classifies by the outcome it records.
    operator_prefix = "closed by operator: "
    if low.startswith(operator_prefix):
        low = low[len(operator_prefix):]
    if low.startswith("duplicate"):
        return "duplicate"
    # A work_class=other item is closed because it is not code work, not because its dedupe evidence happened to
    # contain a superseded word ("already", "no candidate"). Older closures used the dedupe evidence as the close
    # reason; keep them in the same category unless a real terminal close reason supersedes it.
    if low.startswith("other work class"):
        return "other"
    # The judgement is the dedupe *decision*, never the presence of dedupe metadata: a genuine duplicate close of
    # an other-class item still reads "duplicate", and only a "unique" decision falls back to "other".
    if meta.get("work_class") == "other":
        terminal = ("abandoned", "not reproduced", "not reproducible", "fixed directly", "superseded")
        decision = (meta.get("dedupe") or {}).get("decision")
        if decision == "duplicate" and not low.startswith(terminal):
            return "duplicate"
        if decision == "unique" and not low.startswith(terminal + ("duplicate",)):
            return "other"
    for name, needles in OUTCOMES:
        if any(n in low for n in needles):
            return name
    # A reason that leads with "already …" or "fixed directly …" reads as its own category even when the rest of
    # the sentence varies, so the OUTPUTS line stays a clean set of categories.
    if low.startswith("already"):
        return "superseded"
    if low.startswith("fixed directly"):
        return "fixed-directly"
    # A machine-readable close reason may lead with a short code and colon
    # ("not-a-defect: ...", "already-fixed: ..."). Report that code as the category rather than
    # slicing a file extension or sentence fragment out of the explanation.
    head, sep, tail = low.partition(":")
    if sep and tail[:1].isspace() and re.fullmatch(r"[a-z][a-z0-9-]{1,39}", head):
        return COLON_CODE_ALIASES.get(head, head)
    return reason.split(". ")[0][:60]


def _active_log(log_dir):
    """The controller log of the current run. `sofa launch` rotates the previous log to a dated suffix and opens a
    new one, so counting only the active file reports failures since this launch, not for all time."""
    record = Path(log_dir) / "last-logs.json"
    try:
        path = Path(json.loads(record.read_text(encoding="utf-8"))["log"])
    except (OSError, ValueError, KeyError, TypeError):
        path = Path(log_dir) / "controller.log"
    return path if path.is_file() else None


def _failures(log_dir):
    """(class, cause) -> count, from this run's controller log only (see `_active_log`)."""
    causes = collections.Counter()
    path = _active_log(log_dir)
    if path is None:
        return causes
    try:
        stream = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return causes
    with stream:
        for line in stream:
            if '"event":"step.error"' not in line:
                continue
            try:
                error = json.loads(line).get("error", "")
            except (ValueError, TypeError):
                continue
            causes[(failure_class(error), _reason(error))] += 1
    return causes


def _read_only(path):
    """Open a SQLite ledger read-only: the report reads state, it never writes it.

    Every ledger read (`_ledger` and `recent_runs`) goes through this one connect, so this
    line is the single place a write handle could appear; the dashboard guard mutates it to
    prove the read-only pin would catch that.
    """
    return sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True)


def _has_runs_table(db):
    """Does the ledger hold a `runs` table? A zero-byte file or a foreign schema does not.

    Probed on the same read-only connection before any query, so a present-but-table-less
    ledger degrades to empty figures instead of raising
    `sqlite3.OperationalError: no such table: runs`. Only the missing table is answered
    here, so a locked or malformed ledger still surfaces its own error.
    """
    found = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone()
    return found is not None


def _table_columns(db, statement):
    """The column names a table actually has; a missing table answers with none.

    `PRAGMA table_info` returns no rows for an absent table, so one probe answers both a
    missing `requests` table and a foreign schema that lacks a read column. Callers query
    only when the columns they read are present, so a half-created ledger degrades to
    empty figures instead of raising `no such table`/`no such column` out of a report.
    """
    return {row[1] for row in db.execute(statement)}


def _ledger(path, *, include_rates=False):
    path = Path(path)
    if not path.is_file():
        return {}
    with closing(_read_only(path)) as db:
        has_runs = _has_runs_table(db)
        request_columns = _table_columns(db, "PRAGMA table_info(requests)")
        if not has_runs and not request_columns:
            # Neither half is readable: a foreign or table-less ledger keeps the empty
            # answer build() already consumes instead of raising `no such table: runs`.
            # One missing table is not this case, so a half-created ledger still reports
            # the half it can read and never blanks a readable cost table.
            return {}
        runs = {}
        if has_runs:
            run_columns = _table_columns(db, "PRAGMA table_info(runs)")
            if "state" in run_columns:
                if "progress" in run_columns:
                    # Waste is a failed run that stopped before any step made progress; a failed run that had
                    # made progress was resumed and failed later, so it is not waste.
                    runs = {s: n for s, n in db.execute(
                        "SELECT state, COUNT(*) FROM runs"
                        " WHERE state != 'failed' OR COALESCE(progress, 0) = 0"
                        " GROUP BY state")}
                else:
                    # A ledger written before step runs carried a progress mark has no `progress` column.
                    runs = {s: n for s, n in db.execute("SELECT state, COUNT(*) FROM runs GROUP BY state")}
        cost = []
        if {"route", "input", "output", "cost"} <= request_columns:
            if include_rates:
                cost = [dict(provider=r[0], model=r[1],
                             input_usd_per_token=r[2], output_usd_per_token=r[3],
                             requests=r[4], tokens=r[5] or 0, pico_usd=r[6] or 0)
                        for r in db.execute(
                            "SELECT json_extract(route,'$.provider'), json_extract(route,'$.model'),"
                            " json_extract(route,'$.input_usd_per_token'),"
                            " json_extract(route,'$.output_usd_per_token'),"
                            " COUNT(*), SUM(input+output), SUM(cost) FROM requests GROUP BY 1,2,3,4"
                            " ORDER BY 7 DESC")]
            else:
                cost = [dict(provider=r[0], model=r[1], requests=r[2], tokens=r[3] or 0, pico_usd=r[4] or 0)
                        for r in db.execute("SELECT json_extract(route,'$.provider'), json_extract(route,'$.model'),"
                                            " COUNT(*), SUM(input+output), SUM(cost) FROM requests GROUP BY 1,2"
                                            " ORDER BY 5 DESC")]
    return dict(runs=runs, cost=cost, requests=sum(c["requests"] for c in cost),
                spent_pico_usd=sum(c["pico_usd"] for c in cost))


def queue_groups(issues):
    """Group issue ids by their `sofa:q-*` queue label; unlabeled ones land in `default`.

    Members are sorted, so the grouping does not depend on the caller's input order.
    An issue carrying several queue labels appears in each of those groups. The report
    never writes: this only reads the issue records it is given.
    """
    groups = collections.defaultdict(list)
    for issue in issues:
        labels = [label for label in _labels(issue)
                  if isinstance(label, str) and label.startswith("sofa:q-")]
        if not labels:
            groups["default"].append(issue["id"])
        for label in labels:
            groups[label].append(issue["id"])
    return {name: sorted(groups[name]) for name in sorted(groups)}


_DASHBOARD_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _display_zone(name):
    """Return the requested IANA zone, or UTC when it is absent or invalid."""
    try:
        return ZoneInfo(str(name)) if name else timezone.utc
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return timezone.utc


def _local_day(value, zone):
    """Convert a stored UTC timestamp to a YYYY-MM-DD label in `zone`."""
    if isinstance(zone, str):
        zone = _display_zone(zone)
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(zone).strftime("%Y-%m-%d")
    except (ValueError, TypeError, OverflowError):
        return text[:10]


def ledger_dashboard(path, *, days=14, timezone_name="UTC"):
    """Read-only dashboard projections over the ledger: series, step/item attribution, events, pool.

    One bounded read serves the M3 charts and budget cards without giving the HTTP handler a
    writable ledger handle or a new schema. Wide runs/requests rows are read once in narrow
    projections and merged in Python; a small mtime/size-keyed in-process cache keeps ordinary
    page refreshes responsive while a changed ledger is always re-read. Every optional table or
    column combination is probed first and a missing/foreign ledger degrades to empty series.
    """
    import copy
    empty = {"series": [], "steps": [], "items": [], "events": [], "providers": [],
             "pool": None, "burn_per_day": 0.0, "error": ""}
    path = Path(path)
    if not path.is_file():
        return empty
    resolved = path if path.is_absolute() else path.resolve()
    try:
        stat = resolved.stat()
    except OSError:
        return empty
    wal = Path(str(resolved) + "-wal")
    try:
        wal_stat = wal.stat()
        wal_key = (wal_stat.st_mtime_ns, wal_stat.st_size)
    except OSError:
        wal_key = (0, 0)
    key = (str(resolved), stat.st_mtime_ns, stat.st_size, wal_key, days, str(timezone_name))
    cached = _DASHBOARD_CACHE.get(key)
    if cached is not None:
        return copy.deepcopy(cached)
    try:
        with closing(_read_only(resolved)) as db:
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if "runs" not in tables and "requests" not in tables:
                return empty
            run_cols = _table_columns(db, "PRAGMA table_info(runs)")
            req_cols = _table_columns(db, "PRAGMA table_info(requests)")
            from datetime import timedelta
            zone = _display_zone(timezone_name)
            now = datetime.now(zone)
            day_labels = [(now - timedelta(days=max(1, days) - 1 - offset)).strftime("%Y-%m-%d")
                          for offset in range(max(1, days))]
            earliest_day = min(day_labels)
            month_start = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                           .astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))

            run_rows: list[tuple[Any, Any, Any, Any]] = []
            if {"id", "item", "step", "state"} <= run_cols:
                run_rows = list(db.execute("SELECT id, item, step, state FROM runs"))
            step_stats: dict[str, dict[str, Any]] = {}
            item_stats: dict[str, dict[str, Any]] = {}
            state_by_id: dict[str, str] = {}
            meta_by_id: dict[str, tuple[str | None, str | None]] = {}
            for rid, item, step, state in run_rows:
                rid_s = str(rid)
                state_by_id[rid_s] = str(state or "")
                meta_by_id[rid_s] = (None if item is None else str(item),
                                     None if step is None else str(step))
                if step is not None:
                    row = step_stats.setdefault(str(step), {"step": str(step), "done": 0, "failed": 0,
                                                             "runs": 0, "pico_usd": 0, "tokens": 0})
                    row["runs"] += 1
                    if state == "done":
                        row["done"] += 1
                    elif state == "failed":
                        row["failed"] += 1
                if item is not None:
                    row = item_stats.setdefault(str(item), {"item": str(item), "done": 0, "failed": 0,
                                                             "runs": 0, "pico_usd": 0, "tokens": 0})
                    row["runs"] += 1
                    if state == "done":
                        row["done"] += 1
                    elif state == "failed":
                        row["failed"] += 1

            run_cost: dict[str, int] = {}
            run_tokens: dict[str, int] = {}
            if {"state", "cost", "input", "output", "run"} <= req_cols:
                for rid, cost, tokens in db.execute(
                        "SELECT run, COALESCE(SUM(cost),0), COALESCE(SUM(input+output),0)"
                        " FROM requests WHERE state='settled' GROUP BY run"):
                    if rid is None:
                        continue
                    rid_s = str(rid)
                    run_cost[rid_s] = int(cost or 0)
                    run_tokens[rid_s] = int(tokens or 0)
            run_model_cost: dict[str, list[tuple[str, int]]] = {}
            if {"state", "cost", "route", "run"} <= req_cols:
                for rid, model, cost in db.execute(
                        "SELECT run, COALESCE(json_extract(route,'$.model'),'unknown'),"
                        " COALESCE(SUM(cost),0) FROM requests"
                        " WHERE state='settled' AND run IS NOT NULL GROUP BY 1,2"):
                    if rid is None:
                        continue
                    run_model_cost.setdefault(str(rid), []).append((str(model), int(cost or 0)))
            for rid, cost in run_cost.items():
                meta = meta_by_id.get(rid)
                if meta is None:
                    continue
                item, step = meta
                if step is not None and step in step_stats:
                    row = step_stats[step]
                    row["pico_usd"] += cost
                    row["tokens"] += run_tokens.get(rid, 0)
                if item is not None and item in item_stats:
                    row = item_stats[item]
                    row["pico_usd"] += cost
                    row["tokens"] += run_tokens.get(rid, 0)

            by_day: dict[str, dict[str, int]] = {}
            if {"id", "timestamp"} <= run_cols:
                # The timestamp column sits after wide payload columns, so read only the newest
                # bounded tail by rowid; this keeps the recent series responsive on large ledgers.
                tail = list(db.execute(
                    "SELECT id, timestamp FROM runs ORDER BY rowid DESC LIMIT 6000"))
                id_day: dict[str, str] = {}
                for rid, timestamp in tail:
                    day = _local_day(timestamp, zone)
                    if not day or day < earliest_day:
                        continue
                    rid_s = str(rid)
                    id_day[rid_s] = day
                    rec = by_day.setdefault(day, {"done": 0, "failed": 0, "runs": 0,
                                                  "requests": 0, "tokens": 0, "pico_usd": 0,
                                                  "models": {}, "steps": {}})
                    rec["runs"] += 1
                    state = state_by_id.get(rid_s, "")
                    if state == "done":
                        rec["done"] += 1
                    elif state == "failed":
                        rec["failed"] += 1
                for rid, cost in run_cost.items():
                    day = id_day.get(rid)
                    if day is None:
                        continue
                    rec = by_day[day]
                    rec["requests"] += 1
                    rec["pico_usd"] += cost
                    rec["tokens"] += run_tokens.get(rid, 0)
                for rid, models in run_model_cost.items():
                    day = id_day.get(rid)
                    if day is None:
                        continue
                    rec = by_day[day]
                    meta = meta_by_id.get(rid)
                    step_name = meta[1] if meta else None
                    for model, model_cost in models:
                        rec["models"][model] = rec["models"].get(model, 0) + model_cost
                        if step_name:
                            step_models = rec["steps"].setdefault(step_name, {})
                            step_models[model] = step_models.get(model, 0) + model_cost
            days_out = []
            for day in day_labels:
                rec = by_day.get(day, {})
                days_out.append({
                    "day": day, "done": rec.get("done", 0),
                    "failed": rec.get("failed", 0), "runs": rec.get("runs", 0),
                    "requests": rec.get("requests", 0), "tokens": rec.get("tokens", 0),
                    "cost_usd": rec.get("pico_usd", 0) / 1e12,
                    "models": {str(model): pico / 1e12
                               for model, pico in (rec.get("models") or {}).items()},
                    "steps": {str(step): {str(model): pico / 1e12
                                          for model, pico in (models or {}).items()}
                              for step, models in (rec.get("steps") or {}).items()},
                })
            recent_days = [d for d in days_out if d["cost_usd"] or d["runs"]]
            burn = (sum(d["cost_usd"] for d in recent_days[-7:]) / len(recent_days[-7:])
                    if recent_days else 0.0)
            steps = sorted(step_stats.values(), key=lambda row: (-row["pico_usd"], -row["runs"]))[:30]
            items = sorted(item_stats.values(), key=lambda row: (-row["pico_usd"], -row["runs"]))[:25]
            providers = []
            if {"state", "route", "input", "output", "cost"} <= req_cols:
                if {"run"} <= req_cols and {"id", "timestamp"} <= run_cols:
                    cost_expr = ("COALESCE(SUM(COALESCE(q.reported_cost,q.cost)),0)"
                                 if "reported_cost" in req_cols else "COALESCE(SUM(q.cost),0)")
                    provider_rows = db.execute(
                        "SELECT COALESCE(json_extract(q.route,'$.provider'),'unknown'),"
                        " COALESCE(json_extract(q.route,'$.model'),'unknown'),"
                        " json_extract(q.route,'$.input_usd_per_token'),"
                        " json_extract(q.route,'$.output_usd_per_token'), COUNT(*),"
                        " COALESCE(SUM(q.input+q.output),0), " + cost_expr +
                        " FROM requests q JOIN runs r ON r.id=q.run"
                        " WHERE q.state='settled' AND r.timestamp>=?"
                        " GROUP BY 1,2,3,4 ORDER BY 7 DESC", (month_start,))
                else:
                    cost_expr = ("COALESCE(SUM(COALESCE(reported_cost,cost)),0)"
                                 if "reported_cost" in req_cols else "COALESCE(SUM(cost),0)")
                    provider_rows = db.execute(
                        "SELECT COALESCE(json_extract(route,'$.provider'),'unknown'),"
                        " COALESCE(json_extract(route,'$.model'),'unknown'),"
                        " json_extract(route,'$.input_usd_per_token'),"
                        " json_extract(route,'$.output_usd_per_token'), COUNT(*),"
                        " COALESCE(SUM(input+output),0), " + cost_expr + " FROM requests"
                        " WHERE state='settled' GROUP BY 1,2,3,4 ORDER BY 7 DESC")
                for provider, model, input_rate, output_rate, count, tokens, cost in provider_rows:
                    providers.append({"provider": str(provider), "model": str(model),
                                      "input_usd_per_token": input_rate,
                                      "output_usd_per_token": output_rate,
                                      "requests": int(count or 0), "tokens": int(tokens or 0),
                                      "pico_usd": int(cost or 0)})
            events = []
            if "events" in tables:
                ev_cols = _table_columns(db, "PRAGMA table_info(events)")
                if {"at", "kind"} <= ev_cols:
                    detail_col = "detail" if "detail" in ev_cols else "''"
                    for at, kind, detail in db.execute(
                            f"SELECT at, kind, {detail_col} FROM events ORDER BY rowid DESC LIMIT 60"):
                        events.append({"at": str(at), "date": _local_day(at, zone),
                                       "kind": str(kind), "detail": str(detail or "")[:180]})
            pool = None
            if "pool" in tables:
                pool_cols = _table_columns(db, "PRAGMA table_info(pool)")
                if {"soft", "hard"} <= pool_cols:
                    row = db.execute("SELECT * FROM pool LIMIT 1").fetchone()
                    if row:
                        names = [c[0] for c in db.execute("SELECT * FROM pool LIMIT 1").description]
                        raw = dict(zip(names, row))
                        pool = {"soft_usd": (raw.get("soft") or 0) / 1e12,
                                "hard_usd": (raw.get("hard") or 0) / 1e12,
                                "paused": raw.get("paused"), "reset_at": raw.get("reset_at"),
                                "period": raw.get("period")}
            steps = [{**row, "cost_usd": row.pop("pico_usd") / 1e12} for row in steps]
            items = [{**row, "cost_usd": row.pop("pico_usd") / 1e12} for row in items]
            providers = [{**row, "cost_usd": row.pop("pico_usd") / 1e12} for row in providers]
            result = {"series": days_out, "steps": steps, "items": items, "events": events,
                      "providers": providers, "pool": pool, "burn_per_day": burn, "error": ""}
            if len(_DASHBOARD_CACHE) > 16:
                _DASHBOARD_CACHE.clear()
            _DASHBOARD_CACHE[key] = copy.deepcopy(result)
            return result
    except sqlite3.Error as exc:
        return {**empty, "error": str(exc)}


def recent_runs(ledger_path, limit):
    """The newest `limit` step runs, read from the ledger without writing to it.

    Each row carries id, item, step, state, timestamp, error and error_class, newest
    first. A missing ledger yields no rows, the same way `_ledger` does. SQLite reads a
    negative LIMIT as "no upper bound", so the limit is clamped to zero: a caller asking
    for no rows gets none, never the whole history.
    """
    # as_uri() in the shared opener needs an absolute path, so only a relative caller path
    # is resolved: recent_runs('ledger.db', 5) yields rows instead of ValueError, while an
    # absolute path reaches the opener unchanged, so the URI a ledger test pins is not
    # rewritten by symlink resolution (macOS /var, /tmp). The resolve stays out of the
    # shared opener, whose one-line body the dashboard sensor guard mutates to prove the
    # read-only pin.
    path = Path(ledger_path)
    limit = max(0, int(limit))
    if not path.is_file() or not limit:
        return []
    with closing(_read_only(path if path.is_absolute() else path.resolve())) as db:
        if not _has_runs_table(db):
            return []
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT id, item, step, state, timestamp, error, error_class FROM runs"
            " ORDER BY timestamp DESC, id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]


def _upstream_providers():
    """Map each installed gateway model alias to the upstream provider serving it.

    `project_config` reads this same catalog to validate a project's deployments
    (sofa/project_config.py:model_entry); the report reads it through the same
    `gateway_rows` view to label a cost row by the provider that billed it instead
    of by the gateway route name. One rule, one catalog, so a local `strata` member
    is labelled like any other, not dropped. A missing or unreadable catalog yields
    an empty map, so a broken catalog cannot raise out of a report or blank its cost
    table, and every row keeps the provider the ledger recorded.

    Pure: no caching, so a second call re-reads the catalog and agrees with it.
    """
    try:
        rows = project_config.gateway_rows()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        return {}
    providers: dict[str, str] = {}
    for row in rows if isinstance(rows, list) else []:
        alias = row.get("model_name") if isinstance(row, dict) else None
        provider = project_config.model_entry(row)[0]
        # An entry that names no provider (no field, no route to fall back to) keeps the provider the
        # ledger recorded instead of relabelling its cost row to a blank one.
        if isinstance(alias, str) and alias and provider:
            providers[alias] = provider
    return providers


def _rate_equal(left, right):
    if left is None or right is None:
        return False
    try:
        a, b = float(left), float(right)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= max(abs(a), abs(b), 1e-18) * 1e-9


def _model_history_map():
    try:
        from .project_config import model_history
        return model_history()
    except Exception:  # noqa: BLE001 - an unreadable optional registry cannot blank a report
        return {}


def _local_model_ids():
    try:
        from . import model_pools
        from .project_config import registry_document
        return set(model_pools.local_ids(registry_document()))
    except Exception:  # noqa: BLE001 - absence of a registry keeps the recorded provider
        return set()


def _relabel_cost(ledger, providers, *, history=None, local_ids=None):
    """Resolve each cost row to the provider/model that actually served it and merge duplicates.

    Historical route ids are attributed through ``model_history`` by their recorded route rates;
    aliases with one historical binding map directly. Unresolved hosted routes recorded under the
    local ``strata`` gateway are attributed to the hosted provider, and remaining aliases use the
    catalog's provider mapping. Rows that collapse to the same provider/model are summed so one
    model never appears twice.
    """
    rows = ledger.get("cost") or []
    if not rows:
        return ledger
    providers = providers or {}
    history = _model_history_map() if history is None else history
    local_ids = _local_model_ids() if local_ids is None else local_ids
    merged = {}
    order = []
    for raw in rows:
        row = dict(raw)
        raw_provider, raw_model = row.get("provider"), row.get("model")
        provider = model = None
        entries = history.get(str(raw_model)) if raw_model is not None else None
        input_rate = row.get("input_usd_per_token")
        output_rate = row.get("output_usd_per_token")
        has_rates = input_rate is not None and output_rate is not None
        if entries:
            chosen = entries[0] if len(entries) == 1 else None
            if chosen is None and has_rates:
                for entry in entries:
                    if (_rate_equal(entry.get("input_rate"), input_rate)
                            and _rate_equal(entry.get("output_rate"), output_rate)):
                        chosen = entry
                        break
            if chosen is None and not has_rates:
                zero_cost = not row.get("pico_usd")
                for entry in entries:
                    local = entry.get("provider") == raw_provider and entry.get("input_rate") == 0
                    if local == zero_cost:
                        chosen = entry
                        break
            if chosen is not None:
                provider = str(chosen.get("provider") or "")
                model = str(chosen.get("upstream") or "")
        if provider is None or model is None:
            mapped = providers.get(raw_model)
            provider = str(mapped) if mapped is not None else raw_provider
            model = raw_model
        row.pop("input_usd_per_token", None)
        row.pop("output_usd_per_token", None)
        row["provider"], row["model"] = provider, model
        key = (provider, model)
        if key not in merged:
            merged[key] = row
            order.append(key)
        else:
            target = merged[key]
            target["requests"] = int(target.get("requests") or 0) + int(row.get("requests") or 0)
            target["tokens"] = int(target.get("tokens") or 0) + int(row.get("tokens") or 0)
            target["pico_usd"] = int(target.get("pico_usd") or 0) + int(row.get("pico_usd") or 0)
    combined = [merged[key] for key in order]
    combined.sort(key=lambda row: -int(row.get("pico_usd") or 0))
    ledger["cost"] = combined
    ledger["requests"] = sum(int(row.get("requests") or 0) for row in combined)
    ledger["spent_pico_usd"] = sum(int(row.get("pico_usd") or 0) for row in combined)
    return ledger


def _self_deploy(log_dir):
    """The self-change state `sofa deploy` left in `log_dir/deploy.json`, or None.

    Read through `deploy.read_state` so the report and the deploy launcher agree on one
    file format instead of the report parsing the marker itself. A missing module or an
    unreadable, malformed marker degrades to None rather than raising out of a read-only
    report; an empty state is reported as no self-change.
    """
    try:
        from . import deploy

        state = deploy.read_state(log_dir)
    except (ImportError, AttributeError, OSError, ValueError, TypeError, KeyError):
        return None
    return state if isinstance(state, dict) and state else None


def _source_audit(issues):
    """Audit every trusted-source record's recorded digest against its stored body.

    A record carrying metadata.sofa.source is trusted: its entry_sha256 is the sha256 of the
    body it was filed with (project.file_issue / stored_digest). A hand edit or an interrupted
    write can leave the recorded digest stale; naming the record with the recorded and the
    recomputed digest lets an operator see the drift without reading the store by hand. A
    trusted record with no recorded digest is named in `missing`, never skipped or raised over.
    Returns None when no trusted record exists, so a store without trusted records keeps the
    report's top-level key set unchanged (the build() key-set pin).
    """
    mismatches = []
    missing = []
    trusted = 0
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        meta = _meta(issue)
        if not isinstance(meta, dict):
            continue
        source = meta.get("source")
        if source is None:
            continue
        trusted += 1
        recorded = source.get("entry_sha256") if isinstance(source, dict) else None
        item_id = str(issue.get("id") or "")
        if not isinstance(recorded, str) or not recorded:
            missing.append(item_id)
            continue
        body = issue.get("description")
        if body is None:
            body = issue.get("body")
        computed = hashlib.sha256((body or "").encode("utf-8")).hexdigest()
        if recorded != computed:
            mismatches.append({"id": item_id, "recorded": recorded, "computed": computed})
    if not trusted:
        return None
    mismatches.sort(key=lambda row: row["id"])
    missing.sort()
    return {"mismatches": mismatches, "missing": missing}


class _Report(dict[str, Any]):
    """The report payload, whose absent `self_deploy` entry reads as None.

    tests/sofa/test_dashboard.py pins the report's top-level key set, so the self-change
    entry is stored only when a deploy marker exists; a caller asking for it on a report
    with no self-change gets None instead of a KeyError, and the empty report's key set
    stays what the dashboard pin expects.

    The None answer holds on this instance only: dict(data), data.copy() and {**data}
    return plain dicts, whose absent `self_deploy` raises KeyError. A derived report must
    be read with .get("self_deploy") or the subclass must be preserved.
    """

    def __missing__(self, key: str) -> Any:
        if key == "self_deploy":
            return None
        raise KeyError(key)


def build(store, ledger_path, log_dir, project):
    now = datetime.now()
    issues = store.list()
    entries = [r for r in issues if _meta(r).get("source") and not _meta(r).get("parent")]
    tasks = [r for r in issues if _meta(r).get("parent")]
    closed = [r for r in entries if r["status"] == "closed"]
    # One parked predicate, shared with storage: the failed-work count and the stalled attribution below cannot
    # name different items parked (C9).
    parked = [r for r in issues if is_parked(r)]
    # Dependents the ready queue withholds because every open `blocks` prerequisite is parked or held.
    stalled = stalled_dependents(issues)
    queued = [r for r in issues if r["status"] != "closed"
              and "sofa:q-ready-for-implementation" in _labels(r)]
    queued_in_progress = sum(1 for r in queued if r["status"] == "in_progress")
    try:
        offered = store.ready(type="task", labels=["sofa:q-ready-for-implementation"])
        claimable = len(offered if isinstance(offered, list) else offered.get("issues", []))
    except (ValueError, TypeError, subprocess.SubprocessError):
        claimable = None
    internal = dict(
        ready_for_implementation=len(queued),
        claimable=claimable,
        blocked=((len(queued) - queued_in_progress - claimable)
                 if claimable is not None else None),
        # A live question, not a stale label: a repair that clears `sofa:waiting` can lag the close, so the
        # decision state decides. Count only open waiters whose decision still reads "waiting".
        human_gate=sum(1 for r in issues if r["status"] != "closed" and "sofa:waiting" in _labels(r)
                       and (_meta(r).get("decision") or {}).get("state") == "waiting"),
        # A close can lag the metadata, leaving next_step=reproduce on a closed entry.
        # Closed work is reported by its outcome, not as waiting: the status decides.
        reproduce=sum(1 for r in entries
                      if r["status"] != "closed" and _meta(r).get("next_step") == "reproduce"),
        failed_work=len(parked),
        in_progress=sum(1 for r in issues if r["status"] == "in_progress"))
    if stalled:
        # An empty section reports nothing: the count appears with the section, so a project with no stalled
        # dependents keeps the report shape its readers already handle.
        internal["stalled"] = len(stalled)
    ledger = _relabel_cost(_ledger(ledger_path, include_rates=True), _upstream_providers())
    failures = _failures(log_dir)
    try:
        # The provider budget (OpenRouter remaining credit), as the controller last read it. A report never
        # calls the network.
        from .provider_budget import cached
        budget = cached(Path(store.workspace))
    except (AttributeError, OSError):
        budget = None
    pull_requests = _pull_requests(issues)
    pr_field: dict[str, object] = {"pull_requests": pull_requests} if pull_requests else {}
    data = _Report(dict(
        project=project, date=f"{now.month}/{now.day}/{now.year}",
        issues=len(issues), incoming=len(entries), backlog=sum(1 for r in entries if r["status"] != "closed"),
        completed=len(closed), tasks=len(tasks), tasks_completed=sum(1 for r in tasks if r["status"] == "closed"),
        input_queues=dict(collections.Counter(_meta(r).get("work_class") or "unclassified" for r in entries)),
        internal=internal,
        parked=[{"id": r["id"], "title": " ".join((r.get("title") or "").split())[:64],
                 "reason": " ".join((_meta(r).get("park_reason")
                                     or "parked without a recorded reason").split())[:110]}
                for r in parked],
        **pr_field,
        outputs=dict(collections.Counter(outcome(r) for r in closed)),
        failed=dict(
            transient=sum(n for (k, _), n in failures.items() if k == "transient"),
            fatal=sum(n for (k, _), n in failures.items() if k == "fatal"),
            fatal_causes=[{"cause": c, "count": n} for (k, c), n in failures.most_common() if k == "fatal"][:8]),
        ledger=ledger, budget=budget))
    audit = _source_audit(issues)
    if audit is not None:
        data["source_audit"] = audit
    self_deploy = _self_deploy(log_dir)
    if self_deploy:
        data["self_deploy"] = self_deploy
    if stalled:
        data["stalled"] = stalled
    return data


def _pairs(mapping):
    return ", ".join(f"{k}={v}" for k, v in sorted(mapping.items())) or "-"


def _table(headers, rows, *, right=()):
    """A fixed-width table: columns not in `right` are left-aligned, those in `right` are right-aligned."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    def line(cells):
        return "  ".join(c.rjust(widths[i]) if i in right else c.ljust(widths[i])
                         for i, c in enumerate(cells))
    return [line(headers), "  ".join("-" * w for w in widths), *(line(r) for r in rows)]


def _self_deploy_line(state):
    """The pending self-change count and the target revision, on the report's one line.

    Only a populated state reaches the format branch. A missing, empty or unreadable state
    all print ``self deploy: none``, so the line never claims a self-change the report could
    not read; a populated state with no readable pending count prints ``0 pending``.
    """
    if not isinstance(state, dict) or not state:
        return "self deploy: none"
    return "self deploy: %s pending, running %s (target %s)" % (
        state.get("pending") or 0, state.get("running") or "-", state.get("target") or "-")


def render(data):
    internal = data["internal"]
    failed = data["failed"]
    ledger = data.get("ledger") or {}
    lines = [
        f"SOFA REPORT for {data.get('project', '?')}, {data.get('date', '?')}",
        "=" * 52,
        f"incoming {data['incoming']}   backlog {data['backlog']}   "
        f"completed {data['completed']}   generated tasks {data['tasks']} "
        f"({data.get('tasks_completed', 0)} closed)",
        "",
        "INPUT QUEUES (accepted new issues, by work class)",
        "  " + _pairs(data["input_queues"]),
        "",
        "INTERNAL QUEUES (work waiting)",
        "  ready-for-implementation %s labeled%s   human-gate %s   reproduce %s   in a step %s" % (
            internal["ready_for_implementation"],
            (" (%s claimable, %s blocked)" % (internal["claimable"], internal["blocked"])
             if internal.get("claimable") is not None else ""),
            internal["human_gate"], internal["reproduce"], internal["in_progress"]),
        "  failed-work %s (parked for operator review)" % internal.get("failed_work", 0),
        "  " + _self_deploy_line(data.get("self_deploy")),
        "",
        "OUTPUTS (left the backlog)",
        "  " + _pairs(data["outputs"]),
        "",
    ]
    parked = data.get("parked") or []
    if parked:
        lines += ["FAILED WORK (parked; their dependents wait)",
                  *["  %-36s %s — %s" % (p["id"], p["title"], p["reason"]) for p in parked[:12]]]
        if len(parked) > 12:
            lines.append("  ... and %d more parked items" % (len(parked) - 12))
        lines.append("")
    pull_requests = data.get("pull_requests") or []
    if pull_requests:
        lines.append("PULL REQUESTS (open; oldest first)")
        for pr in pull_requests:
            lines.append("  %-36s #%s %-11s %s" % (
                pr.get("id") or "", pr.get("number") or "?", pr.get("state") or "",
                pr.get("updated_at") or ""))
        lines.append("")
    stalled = data.get("stalled") or []
    if stalled:
        # A dependent blocked by a parked or held prerequisite is attributed here, with full copyable ids: the
        # ready count alone reported it as blocked with no way to see which failed item held it.
        lines += ["STALLED DEPENDENTS (%d)" % len(stalled),
                  *["  %-38s waits on %-38s %-6s — %s" % (entry["dependent"], entry["prerequisite"],
                                                             entry["state"], entry["reason"])
                    for entry in stalled[:12]]]
        if len(stalled) > 12:
            lines.append("  ... and %d more stalled dependents" % (len(stalled) - 12))
        lines.append("")
    audit = data.get("source_audit")
    if audit:
        lines.append("TRUSTED RECORD DIGESTS (recorded vs sha256 of stored body)")
        for row in audit.get("mismatches") or []:
            lines.append("  %-36s recorded %s computed %s" % (
                row.get("id") or "", row.get("recorded") or "", row.get("computed") or ""))
        for item_id in audit.get("missing") or []:
            lines.append("  %-36s missing entry_sha256" % item_id)
        lines.append("")
    lines += [
        "STEP RUNS",
        "  runs: done %s   failed %s  (all time)" % (ledger.get("runs", {}).get("done", 0),
                                                      ledger.get("runs", {}).get("failed", 0)),
        f"  failures by cause (since this launch): transient (retry waste) {failed['transient']}   "
        f"fatal (needs attention) {failed['fatal']}",
    ]
    for row in failed["fatal_causes"]:
        lines.append(f"      {row['count']:>3}× {row['cause']}")
    if ledger.get("cost"):
        # Normalize the cost rows through the same helper build() uses, so a caller that
        # renders data directly sees the provider the catalog names: `sofa report --json`
        # and this table cannot disagree, and render keeps no mapping table of its own.
        # Rows are copied first (render never mutates its input) and the pass is
        # idempotent: a relabelled row maps to itself, and an alias the catalog does not
        # know keeps the provider the ledger recorded.
        cost = _relabel_cost({"cost": [dict(row) for row in ledger["cost"]]},
                             _upstream_providers())["cost"]
        lines += ["", "COST BY PROVIDER / MODEL"]
        rows = [[c["provider"], c["model"], str(c["requests"]), str(c["tokens"]),
                 "$%.4f" % (c["pico_usd"] / 1e12)] for c in cost]
        rows.append(["Total", "", str(ledger.get("requests", 0)),
                     str(sum(c["tokens"] for c in cost)),
                     "$%.4f" % (ledger.get("spent_pico_usd", 0) / 1e12)])
        lines += ["  " + row for row in
                  _table(["Provider", "Model", "Requests", "Tokens", "Cost"], rows, right=(2, 3, 4))]
    budget = data.get("budget")
    if budget and budget.get("remaining_usd") is not None:
        limit = budget.get("limit_usd")
        lines += ["", "PROVIDER BUDGET (OpenRouter key, shared by every model)",
                  "  remaining $%.4f%s   spent $%.4f" % (
                      budget["remaining_usd"],
                      (" of $%.4f" % limit) if limit is not None else "",
                      budget.get("spend_usd") or 0)]
    return "\n".join(lines)
