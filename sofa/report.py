"""A read-only status report over a project's work records and step ledger.

No dashboard yet: this summarizes where the work is — how much entered, what reached a
dead end, what is ready, what is implemented and what waits at a human gate — from the
Beads store and the operator's SQLite ledger. It never writes.
"""

import collections
import json
import sqlite3
from pathlib import Path


def _meta(issue):
    return (issue.get("metadata") or {}).get("sofa") or {}


def _labels(issue):
    return issue.get("labels") or []


def outcome(issue):
    """Why a closed entry reached a dead end."""
    if _meta(issue).get("duplicate_of"):
        return "duplicate"
    reason = _meta(issue).get("closure_reason") or ""
    if reason.startswith("Not reproduced"):
        return "not reproducible"
    return "closed with reason" if reason else "closed"


def build(store, ledger_path):
    issues = json.loads(store.native("list", "--all", "--limit", "0", "--json")) or []
    entries = [r for r in issues if _meta(r).get("source") and not _meta(r).get("parent")]
    tasks = [r for r in issues if _meta(r).get("parent")]
    ledger = {}
    path = Path(ledger_path)
    if path.is_file():
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
            ledger = {
                "runs": {s: n for s, n in db.execute("SELECT state, COUNT(*) FROM runs GROUP BY state")},
                "requests": db.execute("SELECT COUNT(*) FROM requests").fetchone()[0],
                "spent_pico_usd": db.execute("SELECT COALESCE(SUM(cost),0) FROM requests").fetchone()[0],
            }
    return dict(
        beads=len(issues), entries=len(entries), tasks=len(tasks),
        entries_by_class=dict(collections.Counter(_meta(r).get("work_class") or "unclassified" for r in entries)),
        entries_by_step=dict(collections.Counter(_meta(r).get("next_step") or "-" for r in entries)),
        dead_ends=dict(collections.Counter(outcome(r) for r in entries if r["status"] == "closed")),
        ready_for_implementation=sum(1 for r in issues if "sofa:q-ready-for-implementation" in _labels(r)),
        human_gate=sum(1 for r in issues if "sofa:waiting" in _labels(r)
                       or _meta(r).get("next_step") == "human-gate"),
        implemented=sum(1 for r in issues if (_meta(r).get("closure_reason") or "").startswith("Accepted")),
        ledger=ledger)


def render(data):
    def pairs(mapping):
        return ", ".join(f"{k}={v}" for k, v in sorted(mapping.items())) or "-"
    lines = [
        "SOFA REPORT",
        "=" * 44,
        f"beads {data['beads']}   entries {data['entries']}   generated tasks {data['tasks']}",
        "",
        "entered by work_class:    " + pairs(data["entries_by_class"]),
        "entered by step:          " + pairs(data["entries_by_step"]),
        "dead ends:                " + pairs(data["dead_ends"]),
        f"ready for implementation: {data['ready_for_implementation']}",
        f"waiting at a human gate:  {data['human_gate']}",
        f"implemented:              {data['implemented']}",
    ]
    ledger = data.get("ledger") or {}
    if ledger:
        lines += ["", "step runs:                " + pairs(ledger.get("runs", {})),
                  f"requests {ledger.get('requests', 0)}   "
                  f"spend ${ledger.get('spent_pico_usd', 0) / 1e12:.4f}"]
    return "\n".join(lines)
