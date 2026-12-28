"""Operator dashboard for the Sofa project.

``build`` reads the issues once through ``store.list()`` and projects queue,
step and item rows:

- queue: the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- step: the ``sofa:next-<step>`` label, else ``sofa:step-pending``
  (src/sofa/storage.py:94-96), else the ``sofa.next_step`` metadata key

An issue is counted at most once per group. ``build`` and ``render`` never
write and never mutate the store; ``render`` prints the data through the
project's markdown table helper (``sofa.report._table``). ``make_server`` and
``serve`` add HTTP routes on the loopback address only: the listener binds
``127.0.0.1`` and nothing else (docs/design/dashboard-design.md), so the
dashboard cannot be reached from another machine. The routes are URL-addressable
server-rendered tab pages, the snapshot JSON, paginated/filterable item JSON,
the step transcripts under ``<state_dir>/steps``, and the M2 ``POST`` control
route. Every control action delegates to an existing entry point through the
control surface; the handler itself holds no mutable request state. A snapshot
provider callable is invoked per request so pages rebuild current state.
"""

from __future__ import annotations

import hmac
import html
import inspect
import json
import math
import os
import queue
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from http import server as http_server
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from diwan import Refused
from sofa import controller, dashboard_m3, report

QUEUE_PREFIX = "sofa:q-"
NEXT_PREFIX = "sofa:next-"
STEP_PENDING_LABEL = "sofa:step-pending"
PENDING_STEP = "step-pending"
NEXT_STEP_KEY = "sofa.next_step"
RETRY_LABEL = "sofa:retry"
RECENT_LIMIT = 5
CONTROLLER_STOPPED = "controller stopped"
CONTROLLER_RUNNING = "controller running"
CONTROLLER_DRAINING = "controller draining"
CONTROLLER_UNREACHABLE = "controller unreachable"
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
PAGE_SIZE_OPTIONS = (10, 25, 50, 100)
PAGER_WINDOW = 10
TABS = (
    ("status", "System Status", "/"),
    ("inputs", "Inputs", "/inputs"),
    ("in-progress", "In Progress", "/in-progress"),
    ("completed", "Completed Work", "/completed"),
    ("inbox", "Inbox", "/inbox"),
    ("experiments", "Experiments", "/experiments"),
    ("settings", "Settings", "/settings"),
)
TAB_PATHS = {"/": "status", "/status": "status", "/inputs": "inputs",
             "/in-progress": "in-progress", "/completed": "completed",
             "/inbox": "inbox", "/experiments": "experiments", "/settings": "settings"}
LIST_TABS: dict[str, dict[str, Any]] = {
    "inputs": {"status": "open"},
    "in-progress": {"status": "in_progress"},
    "completed": {"status": "closed"},
    "inbox": {"waiting": True},
}
FILTER_KEYS = ("status", "queue", "step", "type", "priority")
CONTROL_PATH = "/api/control"
CONTROL_ACTIONS = ("start", "stop", "update", "restart-dashboard", "pause", "resume", "restart", "decide",
                   "guidance", "retrospective", "set-priority", "reopen", "create-issue", "set-budget",
                   "set-pool-parallel-tasks", "set-gateway-optimizer", "run-scheduled-task")
CONTROL_TOKEN_HEADER = "X-Sofa-Control-Token"


def _field(issue: Any, name: str, default: Any = None) -> Any:
    """Read one field from a mapping or an object; the store returns mappings, tests use objects."""
    if isinstance(issue, Mapping):
        return issue.get(name, default)
    return getattr(issue, name, default)


def _labels(issue: Any) -> list[str]:
    """Return the issue's labels as strings; empty when it has none."""
    raw = _field(issue, "labels")
    return [str(label) for label in raw or []] if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)) else []


def _metadata(issue: Any) -> Mapping[str, Any]:
    """Return the issue's metadata; empty when it is not a mapping."""
    metadata = _field(issue, "metadata")
    if isinstance(metadata, Mapping):
        return metadata
    return {}


def _queue_of(labels: Sequence[str]) -> str | None:
    """Return the queue named by ``sofa:q-<name>``, if the issue has one."""
    for label in labels:
        if label.startswith(QUEUE_PREFIX):
            name = label.removeprefix(QUEUE_PREFIX)
            if name:
                return name
    return None


def _metadata_next_step(metadata: Mapping[str, Any]) -> str:
    pending = metadata.get(NEXT_STEP_KEY)
    if isinstance(pending, str) and pending:
        return pending
    sofa = metadata.get("sofa")
    if isinstance(sofa, Mapping):
        for key in (NEXT_STEP_KEY, "next_step"):
            pending = sofa.get(key)
            if isinstance(pending, str) and pending:
                return pending
    return ""


def _step_of(labels: Sequence[str], metadata: Mapping[str, Any]) -> str | None:
    """Return the step an issue waits at, or ``None``.

    Precedence: ``sofa:next-<step>``, then ``sofa:step-pending``, then the
    ``sofa.next_step`` metadata key. Only one value is returned per issue, so
    the fallbacks cannot count the same issue twice.
    """
    for label in labels:
        if label.startswith(NEXT_PREFIX):
            name = label.removeprefix(NEXT_PREFIX)
            if name:
                return name
    if STEP_PENDING_LABEL in labels:
        return PENDING_STEP
    pending = _metadata_next_step(metadata)
    if pending:
        return pending
    return None


def _count(values: Iterable[str]) -> dict[str, int]:
    """Count values, sorted by name so the render is stable."""
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return {name: counts[name] for name in sorted(counts)}


def _project_name(project: Any) -> str:
    """Return the project name from a string, mapping or object."""
    if isinstance(project, str):
        return project
    if isinstance(project, Mapping):
        return str(project.get("name") or "")
    return str(getattr(project, "name", "") or "")


def _blocked_counts(issues: Sequence[Any]) -> dict[str, int]:
    """Count open work items whose `blocks` link points at each issue.

    This is the meaningful value for the Inputs "waiting" column: how many tasks are blocked
    waiting for this task to finish, not whether this task itself sits behind a gate.
    """
    counts: dict[str, int] = {}
    for issue in issues:
        if str(_field(issue, "status") or "") == "closed":
            continue
        links = _field(issue, "links")
        if not isinstance(links, Sequence) or isinstance(links, (str, bytes)):
            continue
        for link in links:
            if not isinstance(link, Mapping) or str(link.get("type") or "") != "blocks":
                continue
            target = str(link.get("target") or "")
            if target:
                counts[target] = counts.get(target, 0) + 1
    return counts


def _display_step(labels: Sequence[str], metadata: Mapping[str, Any]) -> str:
    """The step an item is going to run next: explicit cursor label, then metadata, then pending."""
    for label in labels:
        if label.startswith(NEXT_PREFIX):
            name = label.removeprefix(NEXT_PREFIX)
            if name:
                return name
    pending = _metadata_next_step(metadata)
    if pending:
        return pending
    if STEP_PENDING_LABEL in labels:
        return PENDING_STEP
    return ""


def _attempts_count(labels: Sequence[str]) -> int:
    count = 0
    for label in labels:
        if not label.startswith(("sofa:deferred:", "sofa:retry:")):
            continue
        tail = label.rsplit(":", 1)[-1]
        if tail.isdigit():
            count = max(count, int(tail))
    return count


def _execution_ranks(issues: Sequence[Any]) -> dict[str, int]:
    """Map issue id to the ready/claim order the system uses (priority, started issue, age, attempts)."""
    try:
        from .storage import issue_parent, started_issues
        started = started_issues(issues)
    except Exception:
        issue_parent = lambda row: str(_field(row, "id", "") or "")  # noqa: E731
        started = set()

    def priority(issue: Any) -> int:
        try:
            return int(_field(issue, "priority", 2))
        except (TypeError, ValueError):
            return 2

    def age(issue: Any) -> str:
        return str(_field(issue, "created_at") or _field(issue, "created") or "")

    def key(issue: Any) -> tuple[Any, ...]:
        return (priority(issue),
                0 if issue_parent(issue) in started else 1,
                age(issue), _attempts_count(_labels(issue)),
                str(_field(issue, "id", "") or ""))

    ordered = sorted(enumerate(issues), key=lambda pair: (key(pair[1]), pair[0]))
    return {str(_field(issue, "id", "") or ""): index
            for index, (_original, issue) in enumerate(ordered)}


def _completed_hierarchy(issue: Any) -> str:
    """Issue-level entries are source issues without a parent; generated work is task/chore."""
    sofa = _metadata(issue).get("sofa")
    if isinstance(sofa, Mapping) and sofa.get("source") and not sofa.get("parent"):
        return "issue"
    return "task"


def _item_detail(issue: Any, by_id: Mapping[str, Any], *, repo: Path | str | None = None) -> dict[str, Any]:
    """Full read-only detail for one item popup: metadata, timeline, links and operator notes."""
    iid = str(_field(issue, "id", "") or "")
    metadata = dict(_metadata(issue))
    raw_sofa = metadata.get("sofa")
    sofa: Mapping[str, Any] = raw_sofa if isinstance(raw_sofa, Mapping) else {}
    labels = _labels(issue)
    links = []
    raw_links = _field(issue, "links")
    if isinstance(raw_links, Sequence) and not isinstance(raw_links, (str, bytes)):
        for edge in raw_links:
            if not isinstance(edge, Mapping):
                continue
            target = str(edge.get("target") or "")
            related = by_id.get(target)
            links.append({
                "type": str(edge.get("type") or ""),
                "target": target,
                "title": str(_field(related, "title", "") or "") if related is not None else "",
                "status": str(_field(related, "status", "") or "") if related is not None else "",
                "priority": "" if related is None or _field(related, "priority") is None
                else str(_field(related, "priority")),
            })
    parent = str(sofa.get("parent") or metadata.get("parent") or "")
    if parent and not any(link["target"] == parent and link["type"] in ("parent-child", "child-of")
                          for link in links):
        related = by_id.get(parent)
        links.append({"type": "parent-child", "target": parent,
                      "title": str(_field(related, "title", "") or "") if related is not None else "",
                      "status": str(_field(related, "status", "") or "") if related is not None else "",
                      "priority": "" if related is None or _field(related, "priority") is None
                      else str(_field(related, "priority"))})
    duplicate_of = sofa.get("duplicate_of")
    if isinstance(duplicate_of, str) and duplicate_of and not any(
            link["target"] == duplicate_of and link["type"] == "duplicate" for link in links):
        related = by_id.get(duplicate_of)
        links.append({"type": "duplicate", "target": duplicate_of,
                      "title": str(_field(related, "title", "") or "") if related is not None else "",
                      "status": str(_field(related, "status", "") or "") if related is not None else "",
                      "priority": "" if related is None or _field(related, "priority") is None
                      else str(_field(related, "priority"))})
    planned = sofa.get("planned_tasks")
    planned_ids = ({str(task) for task in planned}
                   if isinstance(planned, Sequence) and not isinstance(planned, (str, bytes))
                   else set())
    for candidate in by_id.values():
        child_id = str(_field(candidate, "id", "") or "")
        if not child_id or child_id == iid:
            continue
        is_child = _parent_id(candidate) == iid or child_id in planned_ids
        if not is_child:
            continue
        if any(link["target"] == child_id and link["type"] in ("child", "parent-child") for link in links):
            continue
        links.append({"type": "child", "target": child_id,
                      "title": str(_field(candidate, "title", "") or ""),
                      "status": str(_field(candidate, "status", "") or ""),
                      "priority": "" if _field(candidate, "priority") is None
                      else str(_field(candidate, "priority"))})
    notes = [line.strip() for line in str(_field(issue, "notes") or "").splitlines() if line.strip()]
    history: list[dict[str, Any]] = []
    if repo is not None and iid:
        history_path = Path(repo) / ".sofa" / "history" / f"{iid}.jsonl"
        try:
            history = [json.loads(line) for line in history_path.read_text(encoding="utf-8").splitlines()
                       if line.strip()]
        except (OSError, ValueError):
            history = []
    raw_guidance = sofa.get("operator_guidance")
    guidance = [dict(entry) for entry in raw_guidance if isinstance(entry, Mapping)] \
        if isinstance(raw_guidance, list) else []
    retrospective = sofa.get("operator_retrospective")
    priority = _field(issue, "priority")
    return {
        "id": iid,
        "title": str(_field(issue, "title", "") or ""),
        "type": str(_field(issue, "type", "") or ""),
        "status": str(_field(issue, "status", "") or ""),
        "priority": "" if priority is None else str(priority),
        "priority_label": dashboard_m3.priority_label(priority),
        "assignee": str(_field(issue, "assignee") or ""),
        "labels": list(labels),
        "created_at": str(_field(issue, "created_at") or _field(issue, "created") or ""),
        "updated_at": str(_field(issue, "updated") or ""),
        "closed_at": str(_field(issue, "closed_at") or ""),
        "close_reason": str(_field(issue, "close_reason") or ""),
        "next_step": _display_step(labels, metadata),
        "queue": _queue_of(labels) or "default",
        "description": str(_field(issue, "description") or _field(issue, "body") or ""),
        "metadata": metadata,
        "notes": notes,
        "history": history,
        "links": links,
        "parent": parent,
        "duplicate_of": duplicate_of if isinstance(duplicate_of, str) else "",
        "guidance": guidance,
        "retrospective": dict(retrospective) if isinstance(retrospective, Mapping) else None,
    }


def item_detail_from_store(store: Any, item_id: str, *, repo: Path | str | None = None) -> dict[str, Any]:
    """Build one item detail from the live store without rebuilding the full dashboard snapshot."""
    issue = store.issue(item_id)
    metadata = _metadata(issue)
    sofa = metadata.get("sofa") if isinstance(metadata.get("sofa"), Mapping) else {}
    targets: set[str] = set()
    raw_links = _field(issue, "links")
    if isinstance(raw_links, Sequence) and not isinstance(raw_links, (str, bytes)):
        targets.update(str(edge.get("target") or "") for edge in raw_links
                       if isinstance(edge, Mapping) and edge.get("target"))
    for candidate in (sofa.get("parent") if isinstance(sofa, Mapping) else None,
                      metadata.get("parent") if isinstance(metadata, Mapping) else None,
                      sofa.get("duplicate_of") if isinstance(sofa, Mapping) else None):
        if isinstance(candidate, str) and candidate:
            targets.add(candidate)
    by_id: dict[str, Any] = {str(_field(issue, "id", "") or ""): issue}
    for candidate in (store.list() if hasattr(store, "list") else []):
        cid = str(_field(candidate, "id", "") or "")
        if cid:
            by_id.setdefault(cid, candidate)
    for target in targets:
        if target in by_id or not target:
            continue
        try:
            by_id[target] = store.issue(target)
        except Exception:
            continue
    return _item_detail(issue, by_id, repo=repo)


def _item_rows(issues: Sequence[Any], blocked: Mapping[str, int] | None = None,
               execution: Mapping[str, int] | None = None) -> list[dict[str, Any]]:
    """Project issues to the safe, allow-listed row shape used by the read pages and /api/items."""
    rows: list[dict[str, Any]] = []
    blocked = blocked or {}
    execution = execution or {}
    for issue in issues:
        labels = _labels(issue)
        metadata = _metadata(issue)
        raw_sofa = metadata.get("sofa")
        sofa = raw_sofa if isinstance(raw_sofa, Mapping) else {}
        raw_origin = sofa.get("origin")
        origin = raw_origin if isinstance(raw_origin, Mapping) else {}
        scheduled_kind = str(origin.get("kind") or "") in (
            "scheduled-review", "quality-scan", "scheduled-manual")
        work_class = str(sofa.get("work_class") or ("operations" if scheduled_kind else "unclassified"))
        step = _display_step(labels, metadata)
        queue = _queue_of(labels) or "default"
        priority = _field(issue, "priority")
        issue_id = str(_field(issue, "id", "") or "")
        rows.append({
            "id": issue_id,
            "title": str(_field(issue, "title", "") or ""),
            "status": str(_field(issue, "status", "") or ""),
            "type": str(_field(issue, "type", "") or ""),
            "kind": _completed_hierarchy(issue),
            "work_class": work_class,
            "priority": "" if priority is None else str(priority),
            "queue": queue,
            "step": step,
            "waiting": "sofa:waiting" in labels or step == "human-gate",
            "waiting_count": int(blocked.get(issue_id, 0)),
            "created_at": str(_field(issue, "created_at") or _field(issue, "created") or ""),
            "execution_order": int(execution.get(issue_id, 0)),
            "model": "",
        })
    return rows


def _plain_text(value: Any, limit: int = 600) -> str:
    if isinstance(value, Mapping):
        parts = []
        for key in sorted(value, key=str):
            child = value[key]
            if isinstance(child, (Mapping, Sequence)) and not isinstance(child, (str, bytes)):
                continue
            if child not in (None, ""):
                parts.append(f"{key}: {child}")
        text = "; ".join(parts)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        text = "; ".join(str(item) for item in value if item not in (None, ""))
    else:
        text = "" if value is None else str(value)
    return " ".join(text.split())[:limit]


def _description_sections(description: Any) -> dict[str, str]:
    """Extract labelled paragraphs from a work-item description (quality-review and intake forms)."""
    known = {"work class", "quality review", "location", "observed", "expected", "evidence",
             "suggested change", "impact", "check/sensor", "affected paths"}
    sections: dict[str, str] = {}
    current: str | None = None
    for raw in str(description or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            name = key.strip().lower()
            if name in known:
                sections[name] = value.strip()
                current = name
                continue
        if current:
            sections[current] = (sections[current] + " " + line).strip()
    return sections


def _deadline_label(deadline: Any, now: datetime | None = None) -> str:
    if not isinstance(deadline, str) or not deadline.strip():
        return ""
    text = deadline.strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return deadline.strip()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    seconds = (moment - now).total_seconds()
    if seconds <= 0:
        return "expired"
    if seconds >= 86400:
        days = math.ceil(seconds / 86400)
        return f"{days}day" if days == 1 else f"{days}days"
    if seconds >= 3600:
        hours = math.ceil(seconds / 3600)
        return f"{hours}hour" if hours == 1 else f"{hours}hours"
    minutes = max(1, math.ceil(seconds / 60))
    return f"{minutes}min"


def _decision_recommendation(sofa: Mapping[str, Any], decision: Mapping[str, Any],
                             sections: Mapping[str, str], description: str,
                             title: str) -> tuple[str, str, str]:
    """Recommendation plus justification and source (referee ruling or recorded assessment)."""
    impl = sofa.get("impl") if isinstance(sofa.get("impl"), Mapping) else {}
    directive = impl.get("referee_directive") if isinstance(impl, Mapping) else None
    if not isinstance(directive, Mapping):
        history = impl.get("referee_history") if isinstance(impl, Mapping) else None
        if isinstance(history, list):
            directive = next((entry for entry in reversed(history)
                              if isinstance(entry, Mapping)), None)
    if isinstance(directive, Mapping) and (directive.get("decision") or directive.get("instruction")):
        choice = str(directive.get("decision") or "").strip()
        instruction = _plain_text(directive.get("instruction"), 500)
        root_cause = _plain_text(directive.get("root_cause"), 500)
        label = {"allow_exception": "Allow the exception",
                 "retry": "Retry with a focused instruction",
                 "park": "Park for an operator decision"}.get(choice, choice.replace("_", " ").title())
        recommendation = (label + (": " + instruction if instruction else "")).strip()
        return recommendation or "Review the referee history.", root_cause or instruction, "referee"
    if decision.get("recommendation"):
        return (_plain_text(decision.get("recommendation"), 500),
                _plain_text(decision.get("recommendation_reason") or decision.get("justification"), 500),
                str(decision.get("recommendation_source") or "referee"))
    assessment = _mapping_of(sofa.get("assessment"))
    evidence = _plain_text(sections.get("evidence") or sections.get("observed")
                           or assessment.get("basis") or description, 600)
    suggestion = _plain_text(sections.get("suggested change") or sections.get("expected"), 500)
    if suggestion:
        return suggestion, evidence or "Derived from the recorded task evidence.", "assessment"
    return ("Review the evidence and answer the question.",
            evidence or _plain_text(description, 500) or title, "assessment")


def _decision_options(decision: Mapping[str, Any]) -> list[dict[str, str]]:
    raw = decision.get("options")
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    options = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        label = _plain_text(entry.get("label"), 300)
        answer = _plain_text(entry.get("answer"), 2000)
        consequence = _plain_text(entry.get("consequence"), 1000)
        if label and answer:
            options.append({"label": label, "answer": answer, "consequence": consequence})
    return options


def _decision_rows(issues: Sequence[Any]) -> list[dict[str, Any]]:
    """Waiting operator decisions projected for the Inbox cards.

    Each row carries the concise situation, the problem to solve, the exact decision needed, its
    consequences and either multiple-choice options or why the answer is open-ended, the compact
    relative deadline, and a recommendation with its justification. The gate id is kept only
    for the hidden form field.
    """
    rows: list[dict[str, Any]] = []
    for issue in issues:
        metadata = _metadata(issue)
        sofa = metadata.get("sofa")
        if not isinstance(sofa, Mapping):
            continue
        decision = sofa.get("decision")
        if not isinstance(decision, Mapping) or decision.get("state") != "waiting":
            continue
        title = str(_field(issue, "title", "") or "")
        description = str(_field(issue, "description") or "")
        sections = _description_sections(description)
        assessment = _mapping_of(sofa.get("assessment"))
        structured_problem = _plain_text(decision.get("problem"), 900)
        situation = "" if structured_problem else (_plain_text(
            sections.get("observed") or sofa.get("problem")
            or sofa.get("evidence") or assessment.get("basis") or description, 600
        ) or title)
        problem = structured_problem or _plain_text(
            sofa.get("problem") or sections.get("expected") or sections.get("suggested change")
            or title, 500
        )
        decision_needed = _plain_text(decision.get("decision") or decision.get("question"), 800)
        consequences = _plain_text(decision.get("consequences"), 1000)
        if not consequences:
            resume = str(decision.get("resume") or "")
            if resume:
                consequences = (f"Approving resumes `{resume}` with your answer; denying parks this item.")
        alternatives = _plain_text(decision.get("alternatives"), 1500)
        options = _decision_options(decision)
        recommendation, justification, source = _decision_recommendation(
            sofa, decision, sections, description, title)
        deadline = str(decision.get("deadline") or "")
        rows.append({
            "title": title,
            "gate": str(decision.get("id") or ""),
            "question": str(decision.get("question") or ""),
            "decision_needed": decision_needed,
            "owner": str(decision.get("owner") or ""),
            "deadline": deadline,
            "deadline_left": _deadline_label(deadline),
            "situation": situation,
            "problem": problem,
            "consequences": consequences,
            "options": options,
            "alternatives": alternatives,
            "recommendation": recommendation,
            "recommendation_reason": justification,
            "recommendation_source": source,
            "revisit": str(decision.get("revisit") or ""),
        })
    return sorted(rows, key=lambda row: (row["deadline"], row["gate"]))


def _parent_id(issue: Any) -> str:
    metadata = _metadata(issue)
    sofa = metadata.get("sofa")
    if isinstance(sofa, Mapping) and isinstance(sofa.get("parent"), str) and sofa["parent"]:
        return str(sofa["parent"])
    if isinstance(metadata.get("parent"), str) and metadata["parent"]:
        return str(metadata["parent"])
    links = _field(issue, "links")
    if isinstance(links, Sequence) and not isinstance(links, (str, bytes)):
        for link in links:
            if isinstance(link, Mapping) and link.get("type") in ("child-of", "parent-child"):
                target = str(link.get("target") or "")
                if target:
                    return target
    return ""


def _completed_rows(issues: Sequence[Any]) -> list[dict[str, Any]]:
    """Completed-work projection: closing reason plus parent task progress instead of workflow state."""
    titles: dict[str, str] = {}
    parents: dict[str, str] = {}
    children: dict[str, list[Any]] = {}
    for issue in issues:
        iid = str(_field(issue, "id", "") or "")
        if not iid:
            continue
        titles[iid] = str(_field(issue, "title", "") or "")
        parent = _parent_id(issue)
        parents[iid] = parent
        if parent and parent != iid:
            children.setdefault(parent, []).append(issue)
    rows: list[dict[str, Any]] = []
    for issue in issues:
        if str(_field(issue, "status") or "") != "closed":
            continue
        if str(_field(issue, "type") or "") == "gate":
            continue
        iid = str(_field(issue, "id", "") or "")
        labels = _labels(issue)
        metadata = _metadata(issue)
        parent = parents.get(iid, "")
        siblings = children.get(parent, []) if parent else []
        completed = sum(1 for child in siblings
                        if str(_field(child, "status") or "") == "closed")
        total = len(siblings)
        priority = _field(issue, "priority")
        rows.append({
            "id": iid,
            "title": titles.get(iid, ""),
            "status": "closed",
            "type": str(_field(issue, "type", "") or ""),
            "priority": "" if priority is None else str(priority),
            "queue": _queue_of(labels) or "default",
            "step": _display_step(labels, metadata),
            "waiting": False,
            "waiting_count": 0,
            "close_reason": str(_field(issue, "close_reason") or ""),
            "closing_reason": str(report.outcome(issue)),
            "description": str(_field(issue, "description") or _field(issue, "body") or ""),
            "work_class": str((metadata.get("sofa") or {}).get("work_class") or "")
            if isinstance(metadata.get("sofa"), Mapping) else "",
            "hierarchy": _completed_hierarchy(issue),
            "closed_at": str(_field(issue, "closed_at") or ""),
            "parent_title": titles.get(parent, "") if parent else "",
            "tasks_completed": completed,
            "tasks_total": total,
            "tasks_left": total - completed,
        })
    return rows


def _completed_summary(issues: Sequence[Any]) -> list[dict[str, Any]]:
    """Closing-reason counts matching `sofa report`'s OUTPUTS line (closed source entries, no tasks/gates)."""
    counts: dict[str, int] = {}
    for issue in issues:
        metadata = _metadata(issue)
        sofa = metadata.get("sofa")
        if not isinstance(sofa, Mapping):
            continue
        if not sofa.get("source") or sofa.get("parent"):
            continue
        if str(_field(issue, "status") or "") != "closed":
            continue
        name = str(report.outcome(issue))
        counts[name] = counts.get(name, 0) + 1
    return [{"reason": name, "count": counts[name]} for name in sorted(counts)]


def _query_value(query: Mapping[str, Any] | None, name: str) -> str:
    raw = (query or {}).get(name)
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    return "" if raw is None else str(raw).strip()


def _query_int(query: Mapping[str, Any] | None, name: str, default: int,
               minimum: int, maximum: int | None = None) -> int:
    try:
        value = int(_query_value(query, name)) if _query_value(query, name) else default
    except ValueError:
        value = default
    value = max(minimum, value)
    return min(maximum, value) if maximum is not None else value


def _filter_rows(rows: Sequence[Any], query: Mapping[str, Any] | None,
                 defaults: Mapping[str, Any] | None = None,
                 keys: Sequence[str] | None = None):
    """Return matching item rows plus the active filter values and waiting-only mode."""
    defaults = defaults or {}
    keys = tuple(keys) if keys is not None else FILTER_KEYS
    filters = {key: _query_value(query, key) for key in keys}
    if "status" in filters and not filters["status"] and defaults.get("status"):
        filters["status"] = str(defaults["status"])
    waiting = bool(defaults.get("waiting"))
    matched: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if any(filters[key] and str(row.get(key, "")) != filters[key] for key in keys):
            continue
        if waiting and not row.get("waiting"):
            continue
        matched.append(dict(row))
    return matched, filters, waiting


def _paginate_rows(rows: Sequence[Any], query: Mapping[str, Any] | None):
    page_size = _query_int(query, "page_size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)
    total = len(rows)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(_query_int(query, "page", 1, 1), pages)
    start = (page - 1) * page_size
    return list(rows[start:start + page_size]), page, page_size, total, pages


def _url_for(path: str, params: Mapping[str, Any]) -> str:
    clean = {str(key): str(value) for key, value in params.items() if value not in (None, "")}
    return path + ("?" + urlencode(sorted(clean.items())) if clean else "")


def _pager_window(page: int, pages: int, width: int = PAGER_WINDOW) -> tuple[int, int]:
    """Inclusive page-number window of at most `width`, keeping the current page near the center."""
    if pages <= width:
        return 1, pages
    start = max(1, min(page - (width // 2), pages - width + 1))
    return start, start + width - 1


def _render_page_size_form(path: str, params: Mapping[str, Any], page_size: int) -> list[str]:
    """Popup menu to change the page size while preserving filters, sort and hierarchy state."""
    lines = [f'<form class="page-size-form" method="get" action="{_esc(path)}">']
    for name, value in params.items():
        if name in ("page", "page_size") or value in (None, ""):
            continue
        lines.append(f'<input type="hidden" name="{_esc(str(name))}" value="{_esc(str(value))}">')
    options = list(PAGE_SIZE_OPTIONS)
    if page_size not in options:
        options.append(page_size)
        options.sort()
    lines.append('<label class="page-size-control">Show '
                 '<select name="page_size" aria-label="Items per page">')
    for option in options:
        selected = " selected" if option == page_size else ""
        lines.append(f'<option value="{option}"{selected}>{option}</option>')
    lines.append("</select> items per page</label></form>")
    return lines


def _render_pager(path: str, page: int, pages: int, params: Mapping[str, Any],
                  page_size: int) -> list[str]:
    """Numeric pager with arrow navigation and the page-size popup menu."""
    lines = ['<div class="pager-row">', '<nav class="pager" aria-label="Pagination">']
    if page > 1:
        href = _url_for(path, {**params, "page": page - 1})
        lines.append(f'<a class="pager-arrow" href="{_esc(href)}" aria-label="Previous page" '
                     f'title="Previous page">&lt;</a>')
    else:
        lines.append('<span class="pager-arrow disabled" aria-disabled="true" '
                     'aria-label="Previous page">&lt;</span>')
    start, end = _pager_window(page, pages)
    for number in range(start, end + 1):
        if number == page:
            lines.append(f'<span class="pager-page current" aria-current="page">{number}</span>')
        else:
            href = _url_for(path, {**params, "page": number})
            lines.append(f'<a class="pager-page" href="{_esc(href)}" '
                         f'aria-label="Page {number}">{number}</a>')
    if page < pages:
        href = _url_for(path, {**params, "page": page + 1})
        lines.append(f'<a class="pager-arrow" href="{_esc(href)}" aria-label="Next page" '
                     f'title="Next page">&gt;</a>')
    else:
        lines.append('<span class="pager-arrow disabled" aria-disabled="true" '
                     'aria-label="Next page">&gt;</span>')
    lines.append("</nav>")
    lines.extend(_render_page_size_form(path, params, page_size))
    lines.append("</div>")
    return lines


MISSING_SCHEMA_MARKERS = ("no such table",)


def _missing_schema_reason(reason: str) -> bool:
    """True when a reader failure names only an absent table.

    Only the proven shape counts: ``runs`` present, ``requests`` absent, the
    shape ``report.build`` degrades to an empty cost table. A missing column,
    or any other reason, keeps the unreadable marker -- no check shows the
    report surface treating that shape as readable, so the dashboard must not
    vouch for it either.

    One predicate answers for both shapes the reader produces: an exception
    it raises and an ``error`` mapping it returns. Two copies of the marker
    check drift, and the dashboard would then degrade one shape and mark the
    other for the same ledger.
    """
    return any(marker in reason for marker in MISSING_SCHEMA_MARKERS)


def _missing_schema_error(exc: BaseException) -> bool:
    """True when the reader raised only because the requests table is absent.

    A runs-only ledger (``runs`` without ``requests``) is readable data, so
    the dashboard shows zero cost figures for it, as ``report.build`` does on
    the cost side; the unreadable marker stays for a file that cannot be read
    at all. Runs-derived figures are not shown for this shape: the reader
    raises mid-read, so ``build`` cannot recover the runs table through it and
    ``failed`` reads zero here where ``sofa report`` still counts the run.
    An ``isinstance`` check keeps a lookalike message on another exception
    type out of the readable branch, which a class-name comparison let in.
    """
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    return _missing_schema_reason(str(exc))


_LEDGER_DATA_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _ledger_data(ledger_path: Path | str) -> dict[str, Any]:
    """Read the ledger once through the read-only reader.

    A ledger that cannot be read yields ``{"error": <reason>}`` so the
    renderer can say it is unreadable instead of showing zero figures that
    look like a genuinely empty project. Successful reads are memoized by the
    ledger's main/WAL file stat and reader identity so a quiet ledger answers a
    page refresh without another full scan; a write invalidates the key.
    """
    path = Path(ledger_path)
    reader = report._ledger
    key: tuple[Any, ...] | None = None
    try:
        resolved = path if path.is_absolute() else path.resolve()
        stat = resolved.stat()
        wal = Path(str(resolved) + "-wal")
        try:
            wal_stat = wal.stat()
            wal_key = (wal_stat.st_mtime_ns, wal_stat.st_size)
        except OSError:
            wal_key = (0, 0)
        key = (str(resolved), stat.st_mtime_ns, stat.st_size, wal_key, id(reader))
        cached = _LEDGER_DATA_CACHE.get(key)
        if cached is not None:
            return dict(cached)
    except OSError:
        key = None
    try:
        data = reader(path)
    except Exception as exc:
        # A runs-only ledger is readable: report.build already degrades it to
        # an empty cost table, so the dashboard must not turn the same shape
        # into the unreadable marker. An absent table is that shape; a missing
        # column or any other failure keeps the reason.
        if _missing_schema_error(exc):
            return {"runs": [], "requests": [], "cost": []}
        return {"error": str(exc) or type(exc).__name__}
    if isinstance(data, Mapping):
        result = dict(data)
        error = result.get("error")
        if error:
            # The reader can also surface the missing table as an error mapping
            # instead of raising; the same missing-table shape is readable and
            # must show zero figures, not the marker.
            if _missing_schema_reason(str(error)):
                return {"runs": [], "requests": [], "cost": []}
            return result
        if key is not None:
            if len(_LEDGER_DATA_CACHE) > 16:
                _LEDGER_DATA_CACHE.clear()
            _LEDGER_DATA_CACHE[key] = dict(result)
        return result
    return {"error": "ledger reader returned no mapping"}


def _ledger_figures(ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Spend, done, failed and failure classes from one ledger read.

    ``report._ledger`` returns aggregate ``runs`` state counts and a
    ``spent_pico_usd`` total (with per-provider cost rows); test fakes may pass
    chronological run/request rows. Support both shapes instead of reporting
    zeroes for the real aggregate reader.
    """
    requests = ledger.get("requests")
    runs = ledger.get("runs")
    spend = 0.0
    if isinstance(ledger.get("spent_pico_usd"), (int, float)):
        spend = float(ledger["spent_pico_usd"])
    elif isinstance(requests, Sequence) and not isinstance(requests, (str, bytes)):
        for request in requests:
            if not isinstance(request, Mapping):
                continue
            try:
                spend += float(request.get("cost") or 0)
            except (TypeError, ValueError):
                continue
    elif isinstance(ledger.get("cost"), Sequence) and not isinstance(ledger.get("cost"), (str, bytes)):
        for row in ledger["cost"]:
            if isinstance(row, Mapping) and isinstance(row.get("pico_usd"), (int, float)):
                spend += float(row["pico_usd"])
    done = 0
    failed = 0
    failures: dict[str, int] = {}
    if isinstance(runs, Mapping):
        # A runs-only ledger (no requests/cost data) renders zero figures by
        # contract; only count aggregate run states when the ledger has its
        # request/cost surface too.
        has_usage = bool(ledger.get("cost")) or (
            isinstance(requests, int) and requests > 0
        )
        if has_usage:
            done = int(runs.get("done") or 0)
            failed = int(runs.get("failed") or 0)
    elif isinstance(runs, Sequence) and not isinstance(runs, (str, bytes)):
        for run in runs:
            if not isinstance(run, Mapping):
                continue
            state = run.get("state")
            if state == "done":
                done += 1
            elif state == "failed":
                failed += 1
                error_class = run.get("error_class")
                if error_class:
                    name = str(error_class)
                    failures[name] = failures.get(name, 0) + 1
    return {
        "spend": spend / 1e12,
        "done": done,
        "failed": failed,
        "failures": {name: failures[name] for name in sorted(failures)},
    }


def _recent_runs(ledger: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the last runs, newest first, synthesized from the ledger."""
    runs = ledger.get("runs")
    if not isinstance(runs, Sequence) or isinstance(runs, (str, bytes)):
        return []
    tail = [run for run in runs if isinstance(run, Mapping)][-RECENT_LIMIT:]
    return [dict(run) for run in reversed(tail)]


_WORKFLOW_ACTIVITY_CACHE: dict[str, tuple[float, dict[str, list[dict[str, Any]]]]] = {}
_WORKFLOW_ACTIVITY_TTL = 30.0
WORKFLOW_TIME_WINDOWS = {"": "All time", "1h": "Last hour", "24h": "Last 24 hours", "7d": "Last week"}
_WORKFLOW_WINDOW_SECONDS = {"1h": 3600.0, "24h": 86400.0, "7d": 7 * 86400.0}


def _duration_label(seconds: Any) -> str:
    """Render one execution duration compactly for a table cell."""
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "—"
    if value < 0 or not math.isfinite(value):
        return "—"
    if value < 60:
        return f"{value:.1f}s"
    if value < 3600:
        minutes, secs = divmod(int(round(value)), 60)
        return f"{minutes}m {secs:02d}s"
    hours, rem = divmod(int(round(value)), 3600)
    minutes = rem // 60
    return f"{hours}h {minutes:02d}m"


def _percentile(values: Sequence[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(percent / 100.0 * len(ordered)) - 1))
    return ordered[index]


def _run_moved_forward(step: str, state: str, output: Any) -> bool:
    """Whether a completed run advanced the workflow instead of looping backward."""
    if str(state or "") != "done":
        return False
    short = str(step or "").rsplit(".", 1)[-1]
    if short not in ("adversarial-review", "protect-tests", "verify-done", "merge-conflict", "referee"):
        return True
    if isinstance(output, str):
        try:
            payload = json.loads(output)
        except (TypeError, ValueError):
            return False
    else:
        payload = output
    if not isinstance(payload, Mapping):
        return False
    if short == "adversarial-review":
        if str(payload.get("verdict") or "") != "LGTM":
            return False
        findings = payload.get("findings")
        if not isinstance(findings, Sequence) or isinstance(findings, (str, bytes)):
            return True
        for finding in findings:
            if not isinstance(finding, Mapping):
                continue
            if str(finding.get("status") or "open").lower() == "open":
                return False
        return True
    if short == "protect-tests":
        return str(payload.get("verdict") or "") in ("protected", "protected-after-additions")
    if short == "verify-done":
        criteria = payload.get("criteria")
        if not isinstance(criteria, Sequence) or isinstance(criteria, (str, bytes)) or not criteria:
            return False
        return all(isinstance(row, Mapping) and str(row.get("verdict") or "") == "pass"
                   for row in criteria)
    if short == "merge-conflict":
        return str(payload.get("outcome") or "") == "resolved"
    if short == "referee":
        return str(payload.get("decision") or "") in ("allow_exception", "retry")
    return True


def _workflow_timestamp(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _workflow_activity_windows(ledger_path: Path | str) -> dict[str, list[dict[str, Any]]]:
    """Aggregate ledger runs by workflow step/model for all time and the requested windows."""
    empty: dict[str, list[dict[str, Any]]] = {key: [] for key in WORKFLOW_TIME_WINDOWS}
    path = Path(ledger_path)
    if not path.is_file():
        return empty
    cache_key = str(path.resolve())
    cached = _WORKFLOW_ACTIVITY_CACHE.get(cache_key)
    if cached is not None and time.monotonic() < cached[0]:
        return {key: [dict(row) for row in rows] for key, rows in cached[1].items()}
    from . import report
    try:
        from contextlib import closing
        resolved = path if path.is_absolute() else path.resolve()
        with closing(report._read_only(resolved)) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(runs)")}
            if not {"step", "pin", "state"} <= columns:
                return empty
            timestamp_expr = "timestamp" if "timestamp" in columns else "NULL"
            output_expr = "output" if "output" in columns else "NULL"
            process_expr = "json_extract(pin, '$.process')"
            model_expr = ("COALESCE(json_extract(pin, '$.routes[0].model'),"
                          " json_extract(pin, '$.classifier_slot'), json_extract(pin, '$.model'),"
                          " 'unknown')")
            rows = db.execute(
                "SELECT step, " + process_expr + ", " + model_expr + ", state, " + output_expr
                + ", " + timestamp_expr + " FROM runs").fetchall()
            recent = db.execute(
                "SELECT step, " + process_expr + ", " + model_expr + ", pin, " + timestamp_expr +
                " FROM runs WHERE state IN ('done','failed','cancelled')"
                " ORDER BY rowid DESC LIMIT 3000").fetchall()
    except Exception:
        return empty
    now = time.time()
    cutoffs = {key: now - seconds for key, seconds in _WORKFLOW_WINDOW_SECONDS.items()}
    groups: dict[str, dict[tuple[str, str], dict[str, Any]]] = {key: {} for key in WORKFLOW_TIME_WINDOWS}
    for step, process, model, state, output, stamp in rows:
        step_name = str(step or "").strip() or "unknown"
        process_name = str(process or "").strip()
        if process_name:
            step_name = f"{process_name}.{step_name}"
        model_name = str(model or "unknown")
        forward = _run_moved_forward(step_name, state, output)
        when = _workflow_timestamp(stamp)
        for window, window_groups in groups.items():
            cutoff = cutoffs.get(window)
            if cutoff is not None and (when is None or when < cutoff):
                continue
            group = window_groups.setdefault((step_name, model_name), {
                "step": step_name, "model": model_name, "executions": 0, "successes": 0,
                "durations": [],
            })
            group["executions"] += 1
            if forward:
                group["successes"] += 1
    for step, process, model, pin_raw, stamp in recent:
        step_name = str(step or "").strip() or "unknown"
        process_name = str(process or "").strip()
        if process_name:
            step_name = f"{process_name}.{step_name}"
        model_name = str(model or "unknown")
        start = _workflow_timestamp(stamp)
        if start is None or not isinstance(pin_raw, str):
            continue
        try:
            pin = json.loads(pin_raw)
        except (TypeError, ValueError):
            continue
        step_log = pin.get("step_log") if isinstance(pin, Mapping) else None
        if not isinstance(step_log, str) or not step_log:
            continue
        try:
            finished = Path(step_log).stat().st_mtime
        except OSError:
            continue
        if finished < start:
            continue
        duration = finished - start
        for window, window_groups in groups.items():
            cutoff = cutoffs.get(window)
            if cutoff is not None and start < cutoff:
                continue
            recent_group = window_groups.get((step_name, model_name))
            if recent_group is not None:
                recent_group["durations"].append(duration)
    window_outputs: dict[str, list[dict[str, Any]]] = {}
    for window, window_groups in groups.items():
        result = []
        for group in window_groups.values():
            count = group["executions"]
            durations = group["durations"]
            result.append({
                "step": group["step"],
                "model": group["model"],
                "executions": count,
                "success_pct": (100.0 * group["successes"] / count) if count else 0.0,
                "p50": _percentile(durations, 50),
                "p90": _percentile(durations, 90),
                "p100": _percentile(durations, 100),
            })
        result.sort(key=lambda row: (-row["executions"], row["step"], row["model"]))
        window_outputs[window] = result
    if len(_WORKFLOW_ACTIVITY_CACHE) > 16:
        _WORKFLOW_ACTIVITY_CACHE.clear()
    _WORKFLOW_ACTIVITY_CACHE[cache_key] = (
        time.monotonic() + _WORKFLOW_ACTIVITY_TTL,
        {key: [dict(row) for row in rows] for key, rows in window_outputs.items()},
    )
    return window_outputs


def _workflow_activity(ledger_path: Path | str, window: str = "") -> list[dict[str, Any]]:
    windows = _workflow_activity_windows(ledger_path)
    return windows.get(window if window in WORKFLOW_TIME_WINDOWS else "", [])


_WORKFLOW_SORT_KEYS = ("step", "model", "executions", "success_pct", "p50", "p90", "p100")


def _workflow_sort_header(label: str, key: str, query: Mapping[str, Any] | None,
                          wsort: str, worder: str, *, numeric: bool = False) -> str:
    current = key == wsort
    next_order = "desc" if current and worder == "asc" else "asc"
    params = {k: _query_value(query, k) for k in (query or {}) if _query_value(query, k)}
    params["wsort"] = key
    params["worder"] = next_order
    href = _url_for("/in-progress", params)
    arrow = " ▲" if current and worder == "asc" else " ▼" if current else ""
    aria = f' aria-sort="{"ascending" if worder == "asc" else "descending"}"' if current else ""
    cls = ' class="num"' if numeric else ""
    return (f'<th{cls}{aria}><a class="sort-link" href="{_esc(href)}">'
            f'{_esc(label)}{arrow}</a></th>')


def _render_workflow_activity_card(snapshot: Mapping[str, Any],
                                   query: Mapping[str, Any] | None = None) -> list[str]:
    wtime = _query_value(query, "wtime") or ""
    if wtime not in WORKFLOW_TIME_WINDOWS:
        wtime = ""
    windows = snapshot.get("workflow_activity_windows")
    if isinstance(windows, Mapping) and isinstance(windows.get(wtime), Sequence):
        rows = windows.get(wtime)
    else:
        rows = snapshot.get("workflow_activity") if not wtime else []
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        rows = []
    wsort = _query_value(query, "wsort") or "executions"
    if wsort not in _WORKFLOW_SORT_KEYS:
        wsort = "executions"
    worder = (_query_value(query, "worder") or ("asc" if wsort in ("step", "model") else "desc")).lower()
    if worder not in ("asc", "desc"):
        worder = "desc"

    def sort_value(row: Mapping[str, Any]) -> Any:
        value = row.get(wsort)
        if wsort in ("executions", "success_pct", "p50", "p90", "p100"):
            try:
                return float(value) if value is not None else -1.0
            except (TypeError, ValueError):
                return -1.0
        return str(value or "").casefold()

    ordered = sorted((dict(row) for row in rows if isinstance(row, Mapping)),
                     key=sort_value, reverse=(worder == "desc"))
    lines = ['<section class="card" data-workflow-activity><div class="card-head"><div>'
             '<h2>Workflow execution</h2>'
             '<div class="card-sub">Success means the workflow moved forward; backward transitions and '
             'failed runs are failures. Timing shows execution time percentiles (p50, p90, p100).'
             '</div></div>']
    lines.append('<form class="workflow-filter" method="get" action="/in-progress">')
    params = {k: _query_value(query, k) for k in (query or {}) if _query_value(query, k)}
    for key, value in params.items():
        if key not in ("wtime", "page"):
            lines.append(f'<input type="hidden" name="{_esc(key)}" value="{_esc(value)}">')
    lines.append('<label>Timeframe <select name="wtime" data-workflow-time-filter>')
    for key, label in WORKFLOW_TIME_WINDOWS.items():
        selected = " selected" if key == wtime else ""
        lines.append(f'<option value="{_esc(key)}"{selected}>{_esc(label)}</option>')
    lines.append('</select></label></form></div>')
    if not ordered:
        lines.append('<div class="empty-state">No workflow execution records in this timeframe.</div></section>')
        return lines
    lines.append('<div class="table-scroll"><table><thead><tr>'
                 + _workflow_sort_header("Step", "step", query, wsort, worder)
                 + _workflow_sort_header("Model", "model", query, wsort, worder)
                 + _workflow_sort_header("Execution count", "executions", query, wsort, worder, numeric=True)
                 + _workflow_sort_header("Success %", "success_pct", query, wsort, worder, numeric=True)
                 + _workflow_sort_header("p50", "p50", query, wsort, worder, numeric=True)
                 + _workflow_sort_header("p90", "p90", query, wsort, worder, numeric=True)
                 + _workflow_sort_header("p100", "p100", query, wsort, worder, numeric=True)
                 + '</tr></thead><tbody>')
    catalog = dashboard_m3._gateway_catalog()
    for row in ordered:
        model = dashboard_m3.display_model(row.get("model"), catalog)
        success = row.get("success_pct")
        try:
            success_text = f"{float(success if success is not None else 0.0):.1f}%"
        except (TypeError, ValueError):
            success_text = "—"
        lines.append(
            f"<tr><td>{_esc(row.get('step'))}</td><td>{_esc(model)}</td>"
            f'<td class="num">{_esc(_format_count(row.get("executions") or 0))}</td>'
            f'<td class="num">{_esc(success_text)}</td>'
            f'<td class="num">{_esc(_duration_label(row.get("p50")))}</td>'
            f'<td class="num">{_esc(_duration_label(row.get("p90")))}</td>'
            f'<td class="num">{_esc(_duration_label(row.get("p100")))}</td></tr>')
    lines.append("</tbody></table></div></section>")
    return lines

def _active_steps(
    status: Any, repo: Path | str | None
) -> list[dict[str, str]]:
    """Return issue ids and absolute step-log paths from the controller."""
    if not isinstance(status, Mapping):
        return []
    entries = status.get("active_steps")
    if not isinstance(entries, Sequence) or isinstance(entries, (str, bytes)):
        return []
    result: list[dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        raw = entry.get("step_log")
        if raw is None:
            continue
        path = Path(str(raw))
        if not path.is_absolute() and repo is not None:
            path = Path(repo) / path
        result.append(
            {
                "issue": str(entry.get("issue") or ""),
                "step_log": str(path.resolve()),
                "step": str(entry.get("step") or ""),
                "model": str(entry.get("model") or ""),
            }
        )
    return result


def _controller_status(repo: Path | str | None) -> tuple[str, Any, str]:
    """Ask the controller for its status; a stopped controller is ``None``.

    Only the documented ``None`` contract renders as ``controller stopped``.
    An exception is a distinct state: a live controller that cannot be
    reached must never be reported as stopped.
    """
    try:
        status = controller.request(cast(Any, repo), "status")
    except Exception as exc:
        return CONTROLLER_UNREACHABLE, None, str(exc) or type(exc).__name__
    if status is None:
        return CONTROLLER_STOPPED, None, ""
    if isinstance(status, Mapping) and status.get("state") == "draining":
        return CONTROLLER_DRAINING, status, ""
    return CONTROLLER_RUNNING, status, ""


def _valid_timezone(value: Any) -> str:
    """Return a valid IANA timezone name, else UTC so chart dates stay renderable."""
    name = str(value or "").strip()
    if not name:
        return "UTC"
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return "UTC"
    return name


def build(
    store: Any,
    ledger_path: Path | str,
    log_dir: Path | str,
    project: Any,
    repo: Path | str | None = None,
    timezone_name: str = "UTC",
) -> dict[str, Any]:
    """Read the issues, controller status and ledger once; group the issues.

    ``store`` must provide ``list()``. The controller status comes from
    ``controller.request(repo, "status")`` and the ledger from
    ``report._ledger`` so the ledger is opened read-only only.
    """
    # The three reads are independent: issue projection, controller status and the
    # ledger aggregate run concurrently so a request pays the slowest, not their sum.
    with ThreadPoolExecutor(max_workers=3) as pool:
        issues_future = pool.submit(lambda: list(store.list()))
        controller_future = pool.submit(_controller_status, repo)
        ledger_future = pool.submit(_ledger_data, ledger_path)
        issues = issues_future.result()
        controller_state, status, controller_error = controller_future.result()
        ledger = ledger_future.result()
    health = _health_status(repo, status)
    queues = _count(
        name for name in (_queue_of(_labels(issue)) for issue in issues) if name
    )
    steps = _count(
        name
        for name in (_step_of(_labels(issue), _metadata(issue)) for issue in issues)
        if name
    )
    items = _item_rows(issues, _blocked_counts(issues), _execution_ranks(issues))
    issue_by_id = {str(_field(issue, "id", "") or ""): issue for issue in issues}
    titles = {row["id"]: row["title"] for row in items if row.get("id")}
    types = {row["id"]: row["type"] for row in items if row.get("id")}
    active_steps = _active_steps(status, repo)
    active_catalog = dashboard_m3._gateway_catalog()
    active_models = {}
    for entry in active_steps:
        issue_id = str(entry.get("issue") or "")
        entry["title"] = titles.get(issue_id, issue_id)
        entry["type"] = types.get(issue_id, "")
        if entry.get("model"):
            entry["model"] = dashboard_m3.display_model(entry.get("model"), active_catalog)
            active_models[issue_id] = str(entry.get("model"))
    for row in items:
        if row.get("id") in active_models:
            row["model"] = active_models[row["id"]]
    open_prs = []
    seen_prs = set()
    for issue in issues:
        if not isinstance(issue, Mapping) or str(_field(issue, "status", "")) == "closed":
            continue
        sofa = (_metadata(issue).get("sofa") or {})
        if not isinstance(sofa, Mapping):
            continue
        impl = sofa.get("impl") if isinstance(sofa.get("impl"), Mapping) else {}
        pr = sofa.get("pull_request") or (impl.get("pull_request") if isinstance(impl, Mapping) else None)
        if not isinstance(pr, Mapping):
            continue
        state = str(pr.get("state") or "").strip().lower()
        if state in ("merged", "closed", "abandoned") or not pr.get("opened") and not pr.get("number"):
            continue
        number = pr.get("number")
        key = str(number) if number is not None else str(_field(issue, "id", ""))
        if key in seen_prs:
            continue
        seen_prs.add(key)
        open_prs.append({"id": _field(issue, "id"), "number": number,
                         "state": state or "open",
                         "updated_at": str(pr.get("updated_at") or _field(issue, "updated") or "")})
    figures = _ledger_figures(ledger)
    figures["retries"] = (
        sum(1 for issue in issues if RETRY_LABEL in _labels(issue))
        + figures["failed"]
    )
    ledger_error = str(ledger["error"]) if "error" in ledger else ""
    recent = [] if ledger_error else _recent_runs(ledger)
    for run in recent:
        ident = str(run.get("item") or run.get("issue") or "")
        if ident and ident in titles:
            run["title"] = titles[ident]
    try:
        extras = dashboard_m3.build_extras(
            issues=issues, items=items, ledger_path=ledger_path, repo=repo,
            project=project, logs=log_dir, ledger_figures=figures, health=health,
            timezone_name=_valid_timezone(timezone_name))
    except Exception as exc:  # noqa: BLE001 - optional M3 panels never fail the read snapshot
        extras = {"series": [], "events": [], "ledger_steps": [], "ledger_items": [],
                  "cost_by_provider": [], "budget": {}, "alarms": {"items": [], "open": 0,
                  "silenced": 0, "counts": {}}, "experiments": [], "settings": {},
                  "metrics": {}, "quality": {}, "extras_error": str(exc)}
    return {
        "project": _project_name(project),
        "issues": len(issues),
        "queues": queues,
        "steps": steps,
        "controller": controller_state,
        "controller_error": controller_error,
        "health": health,
        "pull_requests": open_prs,
        "active_steps": active_steps,
        "ledger": figures,
        "ledger_error": ledger_error,
        "recent": recent,
        "ledger_path": str(ledger_path),
        "logs": str(log_dir),
        "repo": str(repo) if repo is not None else "",
        "items": items,
        "_detail_lookup": lambda item_id: (
            _item_detail(issue_by_id[item_id], issue_by_id, repo=repo)
            if item_id in issue_by_id else None),
        "decisions": _decision_rows(issues),
        "completed_rows": _completed_rows(issues),
        "completed_summary": _completed_summary(issues),
        "workflow_activity": _workflow_activity(ledger_path),
        "workflow_activity_windows": _workflow_activity_windows(ledger_path),
        **extras,
    }


def _table_block(title: str, counts: Any) -> list[str]:
    """Render one ``{name: count}`` mapping as a markdown table block."""
    items = sorted((counts or {}).items())
    if not items:
        return [f"No {title} counts.", ""]
    table = cast(Callable[..., object], report._table)
    rows = [[str(name), str(value)] for name, value in items]
    return [*str(table([title, "issues"], rows)).splitlines(), ""]


def render(data: Mapping[str, Any]) -> str:
    """Render dashboard data as text tables."""
    lines = [f"Sofa dashboard: {data.get('project') or 'unknown'}", ""]
    lines.extend(_table_block("queue", data.get("queues")))
    lines.extend(_table_block("step", data.get("steps")))

    controller_state = data.get("controller")
    if controller_state:
        lines.append(f"Controller: {controller_state}")
        controller_error = data.get("controller_error")
        if controller_error:
            lines.append(f"Reason: {controller_error}")
        lines.append("")

    active = data.get("active_steps")
    if (
        isinstance(active, Sequence)
        and not isinstance(active, (str, bytes))
        and active
    ):
        rows = [
            [str(entry.get("issue", "")), str(entry.get("step_log", ""))]
            for entry in active
            if isinstance(entry, Mapping)
        ]
        if rows:
            table = cast(Callable[..., object], report._table)
            lines.extend(
                [*str(table(["issue", "step_log"], rows)).splitlines(), ""]
            )

    ledger = data.get("ledger")
    ledger_error = data.get("ledger_error")
    if ledger_error:
        lines.extend([f"ledger unreadable: {ledger_error}", ""])
    elif isinstance(ledger, Mapping):
        lines.extend(
            [
                "Ledger",
                "",
                f"spend: {ledger.get('spend', 0.0)}",
                f"done: {ledger.get('done', 0)}",
                f"failed: {ledger.get('failed', 0)}",
                f"retries: {ledger.get('retries', 0)}",
                "",
            ]
        )
        failures = ledger.get("failures")
        if isinstance(failures, Mapping) and failures:
            rows = [
                [str(name), str(count)] for name, count in sorted(failures.items())
            ]
            table = cast(Callable[..., object], report._table)
            lines.extend(
                [*str(table(["failure", "runs"], rows)).splitlines(), ""]
            )

    recent = data.get("recent")
    if (
        isinstance(recent, Sequence)
        and not isinstance(recent, (str, bytes))
        and recent
    ):
        rows = [
            [str(run.get("id", "")), str(run.get("state", ""))]
            for run in recent
            if isinstance(run, Mapping)
        ]
        if rows:
            table = cast(Callable[..., object], report._table)
            lines.extend([*str(table(["run", "state"], rows)).splitlines(), ""])

    return "\n".join(lines).rstrip() + "\n"


TRANSCRIPT_PREFIX = "/transcript/"
TRANSCRIPT_DIR = "steps"
NOT_FOUND = b"not found\n"


def _text(value: Any) -> str:
    """Render a snapshot value as plain text, deterministically.

    Mappings and sequences flatten with sorted keys, so the page does not
    change shape when a dict's insertion order does.
    """
    if isinstance(value, Mapping):
        return ", ".join(
            f"{name}={_text(value[name])}" for name in sorted(value, key=str)
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return ", ".join(_text(item) for item in value)
    if value is None:
        return ""
    return str(value)


def _esc(value: Any) -> str:
    """Escape untrusted text: the only path from a value into the page body."""
    return html.escape(str(value))


SNAPSHOT_LABELS = {
    "project": "project",
    "issues": "work items (all statuses)",
    "queues": "work items by queue",
    "steps": "work items by next step",
    "controller": "controller",
    "controller_error": "controller error",
    "active_steps": "active steps",
    "ledger": "ledger summary",
    "ledger_error": "ledger error",
    "recent": "recent runs",
    "ledger_path": "ledger path",
    "logs": "logs path",
    "repo": "repository",
    "decisions": "waiting decisions",
}

# Columns that carry internal task/issue identity are never rendered as table
# content; the operator sees the title instead.
HIDDEN_TABLE_FIELDS = frozenset({"id", "issue", "item", "run", "waiter", "gate"})
CURRENCY_FIELDS = frozenset({"spend", "cost", "usd"})


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _mapping_of(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _format_count(value: Any) -> str:
    """Thousands-separated integer/decimal text for displayed numbers."""
    if isinstance(value, bool) or value is None:
        return _text(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if not math.isfinite(value):
            return _text(value)
        if value.is_integer():
            return f"{int(value):,}"
        places = 2 if abs(value - round(value, 2)) < 1e-9 else 4
        return f"{value:,.{places}f}"
    return _text(value)


def _format_currency(value: Any) -> str:
    """Dollar-prefixed money with thousands separators and bounded fractional digits.

    Two decimals are the usual cent representation; values that carry finer token-cost
    precision keep up to four decimals instead of rounding away a material sub-cent unit.
    """
    if isinstance(value, bool) or value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _text(value)
    if not math.isfinite(number):
        return _text(value)
    places = 2 if abs(number - round(number, 2)) < 1e-9 else 4
    sign = "-" if number < 0 else ""
    return f"{sign}${abs(number):,.{places}f}"


def _format_currency_fixed(value: Any, places: int = 4) -> str:
    if isinstance(value, bool) or value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _text(value)
    if not math.isfinite(number):
        return _text(value)
    sign = "-" if number < 0 else ""
    return f"{sign}${abs(number):,.{places}f}"


def _field_is_currency(field: str) -> bool:
    return field in CURRENCY_FIELDS or field.endswith("_usd") or field.endswith("_cost")


def _table_cell(field: str, value: Any) -> str:
    """One escaped table cell with numeric right-alignment and number/currency formatting."""
    if isinstance(value, Mapping):
        return f"<td>{_esc(_text(value))}</td>"
    if field == "priority":
        return f'<td class="num">{_esc(dashboard_m3.priority_label(value))}</td>'
    if _field_is_currency(field):
        return f'<td class="num">{_esc(_format_currency(value))}</td>'
    if _is_number(value):
        return f'<td class="num">{_esc(_format_count(value))}</td>'
    return f"<td>{_esc(_text(value))}</td>"


def _timestamp_tag(value: Any) -> str:
    """Render a timestamp as a browser-localized <time> element with a safe fallback."""
    text = str(value or "").strip()
    if not text:
        return "—"
    return (f'<time data-timestamp="{_esc(text)}" datetime="{_esc(text)}">'
            f'{_esc(text)}</time>')


def _table_header(name: str) -> str:
    cls = ""
    if name in CURRENCY_FIELDS or name.endswith(("_usd", "_cost")) or name in ("waiting", "priority"):
        cls = ' class="num"'
    return f"<th{cls}>{_esc(name)}</th>"


def _rows(values: Sequence[Any]) -> list[str]:
    """Render a table body with an explicit header row; every cell is escaped."""
    items = list(values)
    if not items:
        return ["<thead><tr><th>value</th></tr></thead>"]
    if all(isinstance(value, Mapping) for value in items):
        names = sorted({
            str(name) for value in items for name in value
            if str(name) not in HIDDEN_TABLE_FIELDS
        })
        if not names:
            names = ["title"]
        rows = ["<thead><tr>" + "".join(_table_header(name) for name in names) + "</tr></thead>"]
        for value in items:
            cells = "".join(_table_cell(name, value.get(name, "")) for name in names)
            rows.append(f"<tr>{cells}</tr>")
        return rows
    rows = ["<thead><tr><th>value</th></tr></thead>"]
    for value in items:
        rows.append("<tr>" + _table_cell("", value) + "</tr>")
    return rows


def _health_status(repo: Path | str | None, status: Any) -> dict[str, Any]:
    """Run the same read-only diagnostics as `sofa status` for header/alarm consistency."""
    if repo is None:
        return {}
    profile = Path(repo) / ".sofa" / "project.json"
    if not profile.is_file():
        return {}
    try:
        result = controller.diagnostics(Path(repo), os.environ, profile, status)
    except Exception as exc:  # noqa: BLE001 - health is additive to the dashboard snapshot
        return {"diagnostics": {"ok": False, "error": str(exc)}}
    health = result.get("health") if isinstance(result, Mapping) else None
    return dict(health) if isinstance(health, Mapping) else {}


_TEMPORARY_HEALTH_WORDS = (
    "temporarily", "timeout", "timed out", "rate limit", "rate-limit", "429",
    "connection refused", "connection reset", "network connection", "deferred",
)


def _header_health_tone(health: Mapping[str, Any], failing: list[str]) -> str:
    """Red for a fault Sofa cannot clear itself; yellow only for a transient/retryable fault."""
    if any(str(name) == "controller" for name in failing):
        return "unreachable"
    diwan = health.get("diwan")
    if isinstance(diwan, Mapping) and diwan.get("paused"):
        return "unreachable"
    for name in failing:
        check = health.get(name)
        text = ""
        if isinstance(check, Mapping):
            text = str(check.get("error") or check.get("note") or "").lower()
        if any(word in text for word in ("provider configuration", "provider budget", "budget-exhausted",
                                         "paused", "hold", "inspection", "404", "401", "402", "403",
                                         "credentials", "unreconciled", "configuration")):
            return "unreachable"
        if text and not any(word in text for word in _TEMPORARY_HEALTH_WORDS):
            return "unreachable"
    return "warning"


def _header(project: str, active: str, controller_state: str = "",
            health: Mapping[str, Any] | None = None) -> list[str]:
    """Render the common page header and URL-addressable horizontal tab list."""
    state_label = controller_state or "controller status unavailable"
    tone = _controller_class(state_label)
    if isinstance(health, Mapping) and tone == "running":
        # Held/failed work items are queue alarms, not a controller component health failure.
        failing = [str(name) for name, check in health.items()
                   if str(name) != "interrupted_or_failed"
                   and isinstance(check, Mapping) and check.get("ok") is False]
        if failing:
            tone = _header_health_tone(health, failing)
            state_label = f"{state_label} · {len(failing)} component(s) unhealthy"
    lines = [
        '<header class="app-header">',
        '<div class="brand"><div class="brand-mark">S</div><div>'
        f"<h1>Sofa dashboard: {project}</h1>"
        '<div class="brand-sub">Lights-out software factory · operator console</div></div></div>',
        '<nav aria-label="Dashboard tabs" style="flex:1 1 460px">',
        '<ul class="tabs">',
    ]
    for key, label, path in TABS:
        current = ' aria-current="page"' if key == active else ""
        lines.append(f'<li><a href="{_esc(path)}"{current}>{_esc(label)}</a></li>')
    lines.extend(["</ul>", "</nav>", '<div class="header-tools">'])
    lines.append(f'<span class="status-chip {_esc(tone)}">'
                 f'{_esc(state_label)}</span>')
    lines.extend(["</div>", "</header>"])
    return lines


def _issue_titles(snapshot: Mapping[str, Any]) -> dict[str, str]:
    titles: dict[str, str] = {}
    items = snapshot.get("items")
    if isinstance(items, Sequence) and not isinstance(items, (str, bytes)):
        for row in items:
            if isinstance(row, Mapping) and row.get("id"):
                titles[str(row["id"])] = str(row.get("title") or "")
    return titles


M3_SNAPSHOT_KEYS = frozenset({
    "series", "events", "ledger_steps", "ledger_items", "cost_by_provider", "budget",
    "alarms", "experiments", "settings", "metrics", "quality", "extras_error",
    "completed_rows", "completed_summary", "intake_series",
})
EVENT_COLORS = {
    "alarm": "#fb7185", "budget": "#fbbf24", "operator": "#22d3ee",
    "model-held": "#c084fc", "resumed": "#34d399", "failed": "#94a3b8",
}


STATUS_FACT_CARDS = (
    ("health", "Health"),
    ("ledger", "Ledger Summary"),
    ("pull_requests", "Pull Requests"),
    ("queues", "Work Items by Queue"),
    ("steps", "Work Item by next step"),
)


def _render_status_facts(snapshot: Mapping[str, Any]) -> list[str]:
    """Render only the useful operational fact cards as separate sections."""
    lines: list[str] = []
    for key, title in STATUS_FACT_CARDS:
        value = snapshot.get(key)
        lines.append('<section class="card"><div class="card-head"><div>'
                     f'<h2>{_esc(title)}</h2>'
                     '<div class="card-sub">Read fresh from the current snapshot.</div>'
                     '</div></div>')
        if isinstance(value, Mapping):
            if value:
                lines.append('<div class="table-scroll"><table><thead><tr><th>field</th><th>value</th>'
                             '</tr></thead><tbody>')
                for name in sorted(value, key=str):
                    lines.append(f"<tr><td>{_esc(name)}</td>{_table_cell(str(name), value[name])}</tr>")
                lines.append("</tbody></table></div>")
            else:
                lines.append('<div class="empty-state">No data recorded.</div>')
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            if value:
                lines.append('<div class="table-scroll"><table>')
                lines.extend(_rows(value))
                lines.append("</table></div>")
            else:
                lines.append('<div class="empty-state">No data recorded.</div>')
        elif value is None or value == "":
            lines.append('<div class="empty-state">No data recorded.</div>')
        else:
            shown = _format_count(value) if _is_number(value) else _text(value)
            lines.append(f'<p class="snapshot-scalar">{_esc(shown)}</p>')
        lines.append("</section>")
    return lines


FILTER_LABELS = {"queue": "Queue", "status": "Status", "step": "Step", "type": "Type",
                 "kind": "Kind", "work_class": "Work class", "priority": "Priority",
                 "closing_reason": "Closing reason"}
COMPLETED_FILTER_KEYS = ("closing_reason", "type", "priority")
NUMERIC_SORT_KEYS = frozenset({"priority", "waiting", "tasks_completed", "tasks_total",
                               "tasks_left", "execution_order"})


def _filter_options(rows: Sequence[Any], keys: Sequence[str] | None = None) -> dict[str, list[str]]:
    options: dict[str, list[str]] = {}
    for key in tuple(keys) if keys is not None else FILTER_KEYS:
        values = {str(row.get(key) or "").strip() for row in rows if isinstance(row, Mapping)}
        values.discard("")
        if key == "priority":
            options[key] = sorted(values, key=lambda value: (dashboard_m3.priority_rank(value), value))
        else:
            options[key] = sorted(values)
    return options


def _render_filter_form(path: str, filters: Mapping[str, str], page_size: str,
                        options: Mapping[str, Sequence[str]] | None = None,
                        keys: Sequence[str] | None = None, *,
                        hidden: Mapping[str, Any] | None = None,
                        extras: Sequence[tuple[str, str, str, Sequence[tuple[str, str]]]] = ()) -> list[str]:
    options = options or {}
    keys = tuple(keys) if keys is not None else FILTER_KEYS
    lines = [f'<form class="filters" method="get" action="{_esc(path)}">']
    for name, value in (hidden or {}).items():
        if value not in (None, ""):
            lines.append(f'<input type="hidden" name="{_esc(str(name))}" value="{_esc(str(value))}">')
    for key in keys:
        values = list(options.get(key) or [])
        current = filters.get(key, "")
        if current and current not in values:
            values.append(current)
        lines.append(f'<label>{FILTER_LABELS.get(key, key.title())} <select name="{key}">')
        lines.append(f'<option value=""{" selected" if not current else ""}>All</option>')
        for value in values:
            selected = " selected" if value == current else ""
            shown = dashboard_m3.priority_label(value) if key == "priority" else value
            lines.append(f'<option value="{_esc(value)}"{selected}>{_esc(shown)}</option>')
        lines.append("</select></label>")
    for name, label, current, choices in extras:
        lines.append(f'<label>{_esc(label)} <select name="{_esc(name)}">')
        for value, text in choices:
            selected = " selected" if value == current else ""
            lines.append(f'<option value="{_esc(value)}"{selected}>{_esc(text)}</option>')
        lines.append("</select></label>")
    if page_size:
        lines.append(f'<input type="hidden" name="page_size" value="{_esc(page_size)}">')
    lines.append('<button type="submit" class="primary">Filter</button></form>')
    return lines


ITEM_COLUMNS = ("title", "status", "type", "priority", "queue", "step", "waiting")
INPUT_COLUMNS = ("title", "kind", "work_class", "status", "type", "priority", "queue", "step", "waiting")
IN_PROGRESS_COLUMNS = ("title", "type", "priority", "step", "waiting", "model")
COLUMN_LABELS = {"waiting": "waiting", "model": "model", "closing_reason": "closing reason",
                 "closed_at": "closed", "parent_title": "parent issue", "tasks_left": "parent tasks"}


def _sort_state(query: Mapping[str, Any] | None, default_key: str, default_order: str = "asc") -> tuple[str, str]:
    sort = _query_value(query, "sort") or default_key
    order = _query_value(query, "order").lower()
    if order not in ("asc", "desc"):
        order = default_order
    return sort, order


def _sort_value(row: Mapping[str, Any], key: str) -> Any:
    if key == "waiting":
        return row.get("waiting_count", 0)
    raw = row.get(key, "")
    if key == "priority":
        return dashboard_m3.priority_rank(raw)
    if key in NUMERIC_SORT_KEYS:
        try:
            return int(raw)
        except (TypeError, ValueError):
            try:
                return float(raw)
            except (TypeError, ValueError):
                return 10**9
    return str(raw or "").casefold()


def _sort_rows(rows: Sequence[Mapping[str, Any]], key: str, order: str,
               *, execution_tie: bool = False) -> list[dict[str, Any]]:
    def sort_key(pair: tuple[int, Mapping[str, Any]]):
        index, row = pair
        value = _sort_value(row, key)
        tie = int(row.get("execution_order") or index) if execution_tie else index
        return (value, tie)

    ordered = sorted(enumerate(rows), key=sort_key, reverse=(order == "desc"))
    return [dict(row) for _index, row in ordered]


def _sortable_header(path: str, key: str, query: Mapping[str, Any] | None,
                     sort: str, order: str, base_params: Mapping[str, Any],
                     *, numeric: bool = False) -> str:
    current = key == sort
    next_order = "desc" if current and order == "asc" else "asc"
    href = _url_for(path, {**base_params, "sort": key, "order": next_order})
    arrow = " ▲" if current and order == "asc" else " ▼" if current else ""
    aria = f' aria-sort="{"ascending" if order == "asc" else "descending"}"' if current else ""
    cls = ' class="num"' if numeric else ""
    label = COLUMN_LABELS.get(key, key)
    return (f'<th{cls}{aria}><a class="sort-link" href="{_esc(href)}">'
            f'{_esc(label)}{arrow}</a></th>')


def _render_items_table(rows: Sequence[Mapping[str, Any]], *, path: str = "",
                        query: Mapping[str, Any] | None = None,
                        base_params: Mapping[str, Any] | None = None,
                        sort: str = "priority", order: str = "asc",
                        columns: Sequence[str] = ITEM_COLUMNS) -> list[str]:
    if not rows:
        return ['<div class="empty-state">No matching items.</div>']
    lines = ['<div class="table-scroll"><table><thead><tr>']
    for name in columns:
        if path:
            lines.append(_sortable_header(path, name, query, sort, order, base_params or {},
                                          numeric=name in NUMERIC_SORT_KEYS or name in ("priority", "waiting")))
        else:
            lines.append(_table_header(name))
    lines.append("</tr></thead><tbody>")
    for row in rows:
        cells = []
        for name in columns:
            value = row.get("waiting_count", 0) if name == "waiting" else row.get(name, "")
            if name == "model" and not value:
                value = "—"
            cells.append(_table_cell(name, value))
        item_id = str(row.get("id") or "")
        attr = f' class="item-row" data-item-id="{_esc(item_id)}" tabindex="0"' if item_id else ""
        lines.append(f"<tr{attr}>{''.join(cells)}</tr>")
    lines.append("</tbody></table></div>")
    return lines


def _token_input(token: str) -> str:
    return f'<input type="hidden" name="token" value="{_esc(token)}">'


def _render_item_popup(token: str = "") -> list[str]:
    """Empty dialog shell populated from /api/item/<id> when a table row is opened."""
    options = "".join(
        f'<option value="{_esc(key)}">{_esc(dashboard_m3.PRIORITY_LABELS[key])}</option>'
        for key in sorted(dashboard_m3.PRIORITY_LABELS)
    )
    return [
        '<dialog id="item-popup" class="item-popup" aria-labelledby="item-popup-title">',
        '<div class="item-popup-head"><div><div class="card-sub" data-item-summary></div>'
        '<h2 id="item-popup-title" data-item-title>Item details</h2></div>'
        '<button type="button" class="item-popup-close" data-item-close aria-label="Close item details">×</button></div>',
        '<div class="item-popup-body">',
        '<div class="item-popup-status" data-item-status role="status" aria-live="polite"></div>',
        '<div class="item-popup-grid" data-item-fields></div>',
        '<section><h3>Description</h3><pre data-item-description></pre></section>',
        '<section><h3>Previous-step comments</h3><ul data-item-notes></ul></section>',
        '<section class="item-popup-guidance"><h3>Guidance and controls</h3>',
        '<ul data-item-guidance></ul>',
        '<form data-item-guidance-form method="post" action="/api/control">'
        f'<input type="hidden" name="action" value="guidance">{_token_input(token)}'
        '<input type="hidden" name="item" data-item-id-input>'
        '<label>Comment or instruction for the next step boundary'
        '<textarea name="text" rows="3" required placeholder="Add guidance for this item"></textarea></label>'
        '<div class="item-popup-actions"><button type="submit" class="primary">Add guidance</button>'
        '<button type="button" data-item-reopen>Reopen</button></div></form>',
        '<form data-item-priority-form class="item-popup-inline" method="post" action="/api/control">'
        f'<input type="hidden" name="action" value="set-priority">{_token_input(token)}'
        '<input type="hidden" name="item" data-item-id-input>'
        f'<label>Priority <select name="priority">{options}</select></label>'
        '<button type="submit">Update priority</button></form>',
        '<details class="item-popup-retro"><summary>Request retrospective</summary>'
        '<form data-item-retro-form method="post" action="/api/control">'
        f'<input type="hidden" name="action" value="retrospective">{_token_input(token)}'
        '<input type="hidden" name="item" data-item-id-input>'
        '<label>Retrospective request <input name="reason" required></label>'
        '<label>Human retrospective <input name="human"></label>'
        '<button type="submit">Request retrospective</button></form></details>',
        '</section>',
        '<section><h3>Linked items</h3><ul data-item-links></ul></section>',
        '<section><h3>History</h3><div data-item-history></div></section>',
        '<section><h3>Metadata</h3><pre data-item-metadata></pre></section>',
        '</div></dialog>',
    ]


def _decision_status_class(state: Any) -> str:
    return {"open": "accent", "silenced": "warn", "closed": "done"}.get(str(state), "")


def _render_inbox_tab(snapshot: Mapping[str, Any], query: Mapping[str, Any],
                      token: str = "") -> list[str]:
    lines = ['<section class="card"><div class="card-head"><div><h2>Inbox</h2>'
             '<div class="card-sub">Open operator decisions, ordered by deadline. Each card shows the '
             'problem, the exact decision needed, its consequences, the available choices or why the answer '
             'is open-ended, and a recommendation with its source.</div></div></div>']
    decisions = snapshot.get("decisions")
    if isinstance(decisions, Sequence) and not isinstance(decisions, (str, bytes)) and decisions:
        lines.append('<div class="decision-list">')
        for row in decisions:
            if not isinstance(row, Mapping):
                continue
            gate = str(row.get("gate") or "")
            title = str(row.get("title") or "")
            left = str(row.get("deadline_left") or _deadline_label(row.get("deadline")))
            deadline = str(row.get("deadline") or "")
            source = str(row.get("recommendation_source") or "assessment")
            source_label = "Referee" if source == "referee" else "Assessment"
            situation = str(row.get("situation") or "")
            problem = str(row.get("problem") or "")
            decision_needed = str(row.get("decision_needed") or row.get("question") or "")
            consequences = str(row.get("consequences") or "")
            alternatives = str(row.get("alternatives") or "")
            raw_options = row.get("options")
            options = [option for option in raw_options
                       if isinstance(option, Mapping) and str(option.get("label") or "")
                       and str(option.get("answer") or "")] if isinstance(raw_options, Sequence) \
                and not isinstance(raw_options, (str, bytes)) else []
            recommendation = str(row.get("recommendation") or "")
            why = str(row.get("recommendation_reason") or "")
            lines.append('<article class="decision-card">')
            lines.append('<div class="card-head"><div><h3>' + _esc(title) + '</h3></div>'
                         f'<span class="badge {"bad" if left == "expired" else "warn"}" '
                         f'title="{_esc(deadline)}" data-title-timestamp="{_esc(deadline)}">'
                         f'{_esc(left)} left</span></div>')
            if situation:
                lines.append('<div class="decision-section"><h4>Current situation</h4>'
                             f'<p>{_esc(situation)}</p></div>')
            if problem:
                lines.append('<div class="decision-section"><h4>Problem to solve</h4>'
                             f'<p>{_esc(problem)}</p></div>')
            if decision_needed:
                lines.append('<div class="decision-section"><h4>Question / decision needed</h4>'
                             f'<p>{_esc(decision_needed)}</p></div>')
            if consequences:
                lines.append('<div class="decision-section"><h4>Consequences</h4>'
                             f'<p>{_esc(consequences)}</p></div>')
            if options:
                lines.append('<div class="decision-section"><h4>Choices</h4><ul class="decision-choices">')
                for option in options:
                    consequence = str(option.get("consequence") or "")
                    lines.append('<li><strong>' + _esc(option.get("label") or "") + '</strong>'
                                 + (f'<div class="muted">{_esc(consequence)}</div>' if consequence else "")
                                 + '</li>')
                lines.append('</ul></div>')
            if alternatives:
                heading = "Alternatives considered" if options else "Why this is open-ended"
                lines.append(f'<div class="decision-section"><h4>{heading}</h4>'
                             f'<p>{_esc(alternatives)}</p></div>')
            if recommendation:
                lines.append('<div class="decision-recommendation"><h4>Recommendation '
                             f'<span class="badge accent">{_esc(source_label)}</span></h4>'
                             f'<p>{_esc(recommendation)}</p>')
                if why:
                    lines.append(f'<p class="muted">Why: {_esc(why)}</p>')
                lines.append("</div>")
            form = (
                '<form class="decision-form" method="post" action="/api/control">'
                f'<input type="hidden" name="action" value="decide">{_token_input(token)}'
                f'<input type="hidden" name="gate" value="{_esc(gate)}">'
            )
            if options:
                choices = "".join(
                    f'<option value="{_esc(str(option.get("answer") or ""))}">'
                    f'{_esc(str(option.get("label") or ""))}</option>' for option in options)
                form += ('<label>Choose an option <select name="answer" required>'
                         f'<option value="">— choose —</option>{choices}</select></label>')
            else:
                form += '<label>Answer <input name="answer" required></label>'
            form += (
                '<button type="submit" class="primary" name="decision" value="approved">Approve</button>'
                '<button type="submit" class="danger" name="decision" value="denied">Deny</button>'
            )
            if row.get("revisit"):
                form += '<button type="submit" name="decision" value="revise">Revise</button>'
            form += "</form>"
            lines.append(form)
            lines.append("</article>")
        lines.append("</div>")
    else:
        lines.append('<div class="empty-state">No open decisions waiting for input.</div>')
    lines.append("</section>")
    return lines


def _chart_json(value: Any) -> str:
    return (json.dumps(value, sort_keys=True, default=str)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def _render_charts(charts: Sequence[Mapping[str, Any]]) -> list[str]:
    charts = [chart for chart in charts if isinstance(chart, Mapping) and chart.get("id")]
    if not charts:
        return []
    lines = ['<section class="charts-grid">']
    for chart in charts:
        chart_id = str(chart["id"])
        title = str(chart.get("title") or chart_id)
        wide = " wide" if chart.get("wide") else ""
        initial_type = str(chart.get("type") or "bar")
        types = [str(kind) for kind in (chart.get("types") or ("line", "bar", "doughnut"))
                 if isinstance(kind, str) and kind]
        config = {key: chart[key] for key in ("type", "data", "options", "overlays") if key in chart}
        data = _mapping_of(config.get("data"))
        raw_labels = data.get("labels")
        labels = raw_labels if isinstance(raw_labels, list) else []
        raw_datasets = data.get("datasets")
        datasets = [d for d in raw_datasets if isinstance(d, Mapping)] if isinstance(raw_datasets, list) else []
        lines.append(f'<figure class="card chart-card{wide}">')
        lines.append('<div class="chart-head"><div><h3>' + _esc(title) + '</h3>'
                     '<div class="card-sub">' + _esc(chart.get("sub") or "configurable Chart.js chart") + '</div></div>'
                     '<div class="chart-tools"><label class="card-sub">Type '
                     f'<select class="chart-type" data-chart-target="{_esc(chart_id)}">')
        for kind in types:
            selected = " selected" if kind == initial_type else ""
            lines.append(f'<option value="{_esc(kind)}"{selected}>{_esc(kind)}</option>')
        lines.append("</select></label></div></div>")
        stage = str(chart.get("stage") or "")
        lines.append(f'<div class="chart-stage {_esc(stage)}"><canvas data-chart="{_esc(chart_id)}" '
                     f'id="canvas-{_esc(chart_id)}" aria-label="{_esc(title)}"></canvas></div>')
        lines.append(f'<script type="application/json" id="chart-data-{_esc(chart_id)}">'
                     + _chart_json(config) + "</script>")
        if labels and datasets:
            lines.append('<details class="chart-table"><summary>Accessible data table</summary>'
                         '<div class="table-scroll"><table><thead><tr><th>label</th>')
            for dataset in datasets:
                lines.append(f"<th>{_esc(dataset.get('label') or 'value')}</th>")
            lines.append("</tr></thead><tbody>")
            for index, label in enumerate(labels):
                lines.append(f"<tr><td>{_esc(_text(label))}</td>")
                for dataset in datasets:
                    raw_values = dataset.get("data")
                    values = raw_values if isinstance(raw_values, list) else []
                    value = values[index] if index < len(values) else ""
                    field_name = str(dataset.get("label") or "")
                    if "$" in field_name or "spend" in field_name.lower() or "cost" in field_name.lower():
                        cell = _table_cell("cost", value)
                    else:
                        cell = _table_cell("", value)
                    lines.append(cell)
                lines.append("</tr>")
            lines.append("</tbody></table></div></details>")
        lines.append("</figure>")
    lines.append("</section>")
    return lines


def _event_overlays(events: Any, labels: Sequence[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    if not isinstance(events, Sequence) or isinstance(events, (str, bytes)):
        return out
    wanted = {"alarm", "budget", "operator", "model-held", "resumed"}
    for event in reversed(events):
        if not isinstance(event, Mapping):
            continue
        kind = str(event.get("kind") or "")
        date = str(event.get("date") or str(event.get("at") or "")[:10])
        if kind not in wanted or date not in labels or (date, kind) in seen:
            continue
        seen.add((date, kind))
        out.append({"date": date, "kind": kind, "label": kind.replace("-", " "),
                    "color": EVENT_COLORS.get(kind, "#94a3b8")})
    return out[-8:]


def _series_chart(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    series = [row for row in snapshot.get("series") or [] if isinstance(row, Mapping)]
    if not series:
        return None
    labels = [str(row.get("day") or "") for row in series]
    budget = _mapping_of(snapshot.get("budget"))
    forecast = _mapping_of(budget.get("forecast"))
    burn = forecast.get("burn_per_day")
    # Guard None before float(): the mapping value is Any | None, and float() refuses None.
    goal_lines = ([{"value": float(burn), "label": "avg burn/day", "color": "#fbbf24"}]
                  if burn is not None and burn else [])
    return {
        "id": "spend-series", "title": "Spend and run outcomes", "type": "line", "wide": True,
        "sub": "Daily ledger spend with done/failed runs; event markers come from the ledger event log.",
        "data": {"labels": labels, "datasets": [
            {"label": "Spend ($)", "data": [row.get("cost_usd", 0) for row in series],
             "borderColor": "#22d3ee", "backgroundColor": "rgba(34,211,238,.14)", "fill": True,
             "yAxisID": "y", "tension": .32},
            {"label": "done", "type": "bar", "data": [row.get("done", 0) for row in series],
             "backgroundColor": "rgba(52,211,153,.55)", "borderColor": "#34d399", "yAxisID": "y1"},
            {"label": "failed", "type": "bar", "data": [row.get("failed", 0) for row in series],
             "backgroundColor": "rgba(251,113,133,.55)", "borderColor": "#fb7185", "yAxisID": "y1"},
        ]},
        "options": {"scales": {
            "x": {"grid": {"display": False}, "ticks": {"maxRotation": 0, "maxTicksLimit": 8}},
            "y": {"position": "left", "title": {"display": True, "text": "USD"}, "beginAtZero": True,
                  "grid": {"color": "rgba(148,163,184,.10)"}},
            "y1": {"position": "right", "title": {"display": True, "text": "runs"}, "beginAtZero": True,
                   "grid": {"drawOnChartArea": False}},
        }},
        "overlays": {"goalLines": goal_lines, "events": _event_overlays(snapshot.get("events"), labels)},
    }


def _count_chart(chart_id: str, title: str, counts: Any, *, horizontal: bool = False,
                 sub: str = "Current work-item counts.") -> dict[str, Any] | None:
    if not isinstance(counts, Mapping) or not counts:
        return None
    if chart_id == "priority-chart":
        entries = sorted(((dashboard_m3.priority_label(k), v) for k, v in counts.items()
                          if _is_number(v) and v),
                         key=lambda pair: (dashboard_m3.priority_rank(pair[0]), pair[0]))
    else:
        entries = sorted(((str(k), v) for k, v in counts.items() if _is_number(v) and v),
                         key=lambda pair: (-float(pair[1]), pair[0]))
    if not entries:
        return None
    labels = [name for name, _value in entries]
    values = [value for _name, value in entries]
    palette = ["#22d3ee", "#818cf8", "#c084fc", "#34d399", "#fbbf24", "#fb7185", "#60a5fa", "#f472b6"]
    return {
        "id": chart_id, "title": title, "type": "bar", "sub": sub,
        "data": {"labels": labels, "datasets": [{
            "label": title, "data": values,
            "backgroundColor": [palette[i % len(palette)] + "99" for i in range(len(values))],
            "borderColor": [palette[i % len(palette)] for i in range(len(values))],
            "borderWidth": 1.2,
        }]},
        "options": {"indexAxis": "y" if horizontal else "x",
                    "plugins": {"legend": {"display": False}},
                    "scales": {"x": {"beginAtZero": True, "grid": {"color": "rgba(148,163,184,.10)"}},
                               "y": {"beginAtZero": True, "grid": {"display": False}}}},
    }


def _providers_chart(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    providers = [row for row in snapshot.get("cost_by_provider") or [] if isinstance(row, Mapping)]
    if not providers:
        return None
    rows = [row for row in providers if float(row.get("cost_usd") or 0) > 0][:8]
    if not rows:
        return None
    labels = [f"{row.get('provider')}/{row.get('model')}" for row in rows]
    palette = ["#22d3ee", "#818cf8", "#c084fc", "#34d399", "#fbbf24", "#fb7185", "#60a5fa", "#f472b6"]
    return {
        "id": "provider-spend", "title": "Spend by provider and model", "type": "doughnut",
        "types": ["bar", "doughnut"],
        "sub": "Settled request cost from the ledger.",
        "data": {"labels": labels, "datasets": [{
            "label": "Spend ($)", "data": [row.get("cost_usd", 0) for row in rows],
            "backgroundColor": [palette[i % len(palette)] + "cc" for i in range(len(rows))],
            "borderColor": "rgba(8,13,26,.9)", "borderWidth": 2,
        }]},
        "options": {"plugins": {"legend": {"position": "bottom"}}},
    }


def _step_cost_chart(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    steps = [row for row in snapshot.get("ledger_steps") or [] if isinstance(row, Mapping)]
    rows = [row for row in steps if float(row.get("cost_usd") or 0) > 0][:10]
    if not rows:
        return None
    labels = [str(row.get("step") or "") for row in rows]
    return {
        "id": "step-cost", "title": "Spend by workflow step", "type": "bar",
        "sub": "Request cost attributed through the run's step.",
        "data": {"labels": labels, "datasets": [{
            "label": "Spend ($)", "data": [row.get("cost_usd", 0) for row in rows],
            "backgroundColor": "rgba(129,140,248,.65)", "borderColor": "#818cf8", "borderWidth": 1.2,
        }]},
        "options": {"indexAxis": "y", "plugins": {"legend": {"display": False}},
                    "scales": {"x": {"beginAtZero": True, "grid": {"color": "rgba(148,163,184,.10)"}},
                               "y": {"grid": {"display": False}}}},
    }


def _intake_chart(snapshot: Mapping[str, Any], kind: str) -> dict[str, Any] | None:
    series = snapshot.get("intake_series")
    if not isinstance(series, Mapping):
        return None
    days = series.get("days")
    data_map = series.get(kind)
    if not isinstance(days, list) or not isinstance(data_map, Mapping) or not data_map:
        return None
    palette = ["#22d3ee", "#818cf8", "#c084fc", "#34d399", "#fbbf24", "#fb7185", "#60a5fa", "#f472b6"]
    datasets = []
    for index, (name, values) in enumerate(sorted(data_map.items())):
        color = palette[index % len(palette)]
        datasets.append({"label": str(name), "data": list(values) if isinstance(values, list) else [],
                         "borderColor": color, "backgroundColor": color + "22", "tension": .3,
                         "pointRadius": 2})
    title = ("Input queues over the last 7 days" if kind == "queues"
             else "Work by type over the last 7 days")
    return {
        "id": f"intake-{kind}", "title": title, "type": "line", "wide": True,
        "sub": "Daily intake counts across the last week; one line per " + ("queue" if kind == "queues" else "type") + ".",
        "data": {"labels": [str(day) for day in days], "datasets": datasets},
        "options": {"scales": {"x": {"grid": {"display": False}, "ticks": {"maxTicksLimit": 7}},
                               "y": {"beginAtZero": True, "grid": {"color": "rgba(148,163,184,.10)"}}}},
        "overlays": {"goalLines": [], "events": []},
    }


CHART_PALETTE = ["#22d3ee", "#818cf8", "#c084fc", "#34d399", "#fbbf24",
                 "#fb7185", "#60a5fa", "#f472b6", "#2dd4bf", "#a3e635"]


def _week_series(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    series = [row for row in snapshot.get("series") or [] if isinstance(row, Mapping)]
    return series[-7:]


def _daily_model_spend_chart(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    """Last seven days of settled spend as daily stacked bars, one segment per model."""
    week = _week_series(snapshot)
    if not week:
        return None
    labels = [str(row.get("day") or "") for row in week]

    def model_map_of(row: Mapping[str, Any]) -> Mapping[str, Any]:
        mapping = row.get("models")
        return mapping if isinstance(mapping, Mapping) else {}

    models = sorted({
        str(model) for row in week
        for model, cost in model_map_of(row).items()
        if float(cost or 0) > 0
    })
    total_only = not models
    if total_only:
        if not any(float(row.get("cost_usd") or 0) > 0 for row in week):
            return None
        models = ["all models"]

    def value(row: Mapping[str, Any], model: str) -> float:
        if total_only:
            return float(row.get("cost_usd") or 0)
        return float(model_map_of(row).get(model) or 0)

    datasets = []
    for index, model in enumerate(models):
        color = CHART_PALETTE[index % len(CHART_PALETTE)]
        datasets.append({
            "label": model, "data": [value(row, model) for row in week],
            "backgroundColor": color + "cc", "borderColor": color, "borderWidth": 1,
            "stack": "spend",
        })
    return {
        "id": "provider-spend", "title": "Daily spend by model (last 7 days)", "type": "bar", "wide": True,
        "sub": "Settled ledger spend per day over the last week, stacked by model.",
        "data": {"labels": labels, "datasets": datasets},
        "options": {
            "plugins": {"legend": {"display": True, "position": "bottom"}},
            "scales": {
                "x": {"stacked": True, "grid": {"display": False},
                      "ticks": {"maxRotation": 0, "maxTicksLimit": 7}},
                "y": {"stacked": True, "beginAtZero": True,
                      "title": {"display": True, "text": "USD"},
                      "grid": {"color": "rgba(148,163,184,.10)"}},
            },
        },
        "overlays": {"goalLines": [], "events": []},
    }


def _daily_step_spend_chart(snapshot: Mapping[str, Any]) -> dict[str, Any] | None:
    """Last seven days of spend grouped by workflow step, each step stacked by model."""
    week = _week_series(snapshot)
    if not week:
        return None
    labels = [str(row.get("day") or "") for row in week]
    steps: set[str] = set()
    models: set[str] = set()

    def step_map_of(row: Mapping[str, Any]) -> Mapping[str, Any]:
        step_map = row.get("steps")
        return step_map if isinstance(step_map, Mapping) else {}

    for row in week:
        for step, model_costs in step_map_of(row).items():
            steps.add(str(step))
            if isinstance(model_costs, Mapping):
                for model, cost in model_costs.items():
                    if float(cost or 0) > 0:
                        models.add(str(model))
    if not steps or not models:
        return _step_cost_chart(snapshot)
    model_order = sorted(models)
    color_for = {model: CHART_PALETTE[index % len(CHART_PALETTE)]
                 for index, model in enumerate(model_order)}

    datasets = []
    for step in sorted(steps):
        step_models: set[str] = set()
        for row in week:
            model_costs = step_map_of(row).get(step)
            if isinstance(model_costs, Mapping):
                step_models.update(str(model) for model, cost in model_costs.items()
                                   if float(cost or 0) > 0)
        for model in sorted(step_models):
            color = color_for.get(model, CHART_PALETTE[0])
            data = []
            for row in week:
                model_costs = step_map_of(row).get(step)
                data.append(float(model_costs.get(model) or 0)
                            if isinstance(model_costs, Mapping) else 0)
            datasets.append({
                "label": f"{step} · {model}", "data": data,
                "backgroundColor": color + "cc", "borderColor": color, "borderWidth": 1,
                "stack": str(step),
            })
    return {
        "id": "step-cost", "title": "Spend by workflow step over time (last 7 days)",
        "type": "bar", "wide": True,
        "sub": "Daily settled spend over the last week grouped by workflow step, stacked by model.",
        "data": {"labels": labels, "datasets": datasets},
        "options": {
            "plugins": {"legend": {"display": True, "position": "bottom"}},
            "scales": {
                "x": {"stacked": True, "grid": {"display": False},
                      "ticks": {"maxRotation": 0, "maxTicksLimit": 7}},
                "y": {"stacked": True, "beginAtZero": True,
                      "title": {"display": True, "text": "USD"},
                      "grid": {"color": "rgba(148,163,184,.10)"}},
            },
        },
        "overlays": {"goalLines": [], "events": []},
    }


def _charts_for_tab(snapshot: Mapping[str, Any], active: str) -> list[dict[str, Any]]:
    charts: list[dict[str, Any]] = []
    metrics = _mapping_of(snapshot.get("metrics"))
    if active == "status":
        if chart := _series_chart(snapshot):
            charts.append(chart)
        if chart := _count_chart("queue-chart", "Work by queue", snapshot.get("queues")):
            charts.append(chart)
        if chart := _count_chart("step-chart", "Work by next step", snapshot.get("steps"), horizontal=True):
            charts.append(chart)
        if chart := _providers_chart(snapshot):
            charts.append(chart)
    elif active == "inputs":
        if chart := _intake_chart(snapshot, "queues"):
            charts.append(chart)
        elif chart := _count_chart("queue-chart", "Input queues", snapshot.get("queues")):
            charts.append(chart)
        if chart := _intake_chart(snapshot, "types"):
            charts.append(chart)
        elif chart := _count_chart("type-chart", "Work by type", metrics.get("types")):
            charts.append(chart)
    elif active == "in-progress":
        if chart := _count_chart("priority-chart", "In-progress by priority", metrics.get("priorities")):
            charts.append(chart)
        if chart := _count_chart("step-chart", "In-progress by step", metrics.get("steps"), horizontal=True):
            charts.append(chart)
    elif active == "completed":
        if chart := _daily_model_spend_chart(snapshot):
            charts.append(chart)
        if chart := _daily_step_spend_chart(snapshot):
            charts.append(chart)
        if chart := _series_chart(snapshot):
            charts.append(chart)
    elif active == "settings":
        if chart := _providers_chart(snapshot):
            charts.append(chart)
    return charts


def _render_list_tab(snapshot: Mapping[str, Any], tab: str, query: Mapping[str, Any],
                     *, token: str = "") -> list[str]:
    label = next((name for key, name, _path in TABS if key == tab), tab)
    path = next((route for key, _name, route in TABS if key == tab), "/")
    rows = snapshot.get("items")
    rows = rows if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
    filter_keys: Sequence[str] = FILTER_KEYS
    if tab == "in-progress":
        rows = [dict(row) for row in rows
                if isinstance(row, Mapping) and str(row.get("status") or "") == "in_progress"]
        catalog = dashboard_m3._gateway_catalog()
        for row in rows:
            row["model"] = dashboard_m3.display_model(row.get("model"), catalog)
        filter_keys = ("step", "type", "priority", "model")
        matched, filters, waiting = _filter_rows(rows, query, None, filter_keys)
    elif tab == "inputs":
        # Inputs is the open-intake view: closed and in-progress items belong to other tabs, and
        # a status filter here would only let an operator ask for rows this view never owns.
        rows = [dict(row) for row in rows
                if isinstance(row, Mapping) and str(row.get("status") or "") == "open"]
        filter_keys = ("kind", "work_class", "queue", "step", "type", "priority")
        matched, filters, waiting = _filter_rows(rows, query, None, filter_keys)
    else:
        matched, filters, waiting = _filter_rows(rows, query, LIST_TABS.get(tab))
    columns = (IN_PROGRESS_COLUMNS if tab == "in-progress"
               else INPUT_COLUMNS if tab == "inputs" else ITEM_COLUMNS)
    sort, order = _sort_state(query, "priority", "asc")
    matched = _sort_rows(matched, sort, order, execution_tie=(sort == "priority"))
    page_rows, page, page_size, total, pages = _paginate_rows(matched, query)
    page_size_param = _query_value(query, "page_size")
    filter_params = {key: filters[key] for key in filter_keys if filters.get(key)}
    if page_size_param:
        filter_params["page_size"] = page_size_param
    charts = _charts_for_tab(snapshot, tab)
    lines = _render_charts(charts)
    if tab == "in-progress":
        lines.extend(_render_workflow_activity_card(snapshot, query))
    lines.append('<section class="card">')
    lines.append('<div class="card-head"><div>')
    lines.append(f"<h2>{_esc(label)}</h2>")
    if waiting:
        lines.append('<div class="card-sub">Items waiting for human input.</div>')
    else:
        lines.append(f'<div class="card-sub">{_format_count(total)} matching item(s) in this view.</div>')
    lines.append("</div></div>")
    lines.extend(_render_filter_form(path, filters, page_size_param, _filter_options(rows, filter_keys),
                                     keys=filter_keys))
    lines.append(
        f"<p>Showing {len(page_rows):,} of {total:,} item(s); page {page:,} of {pages:,}.</p>"
    )
    lines.extend(_render_items_table(page_rows, path=path, query=query,
                                     base_params=filter_params, sort=sort, order=order,
                                     columns=columns))
    pager_params = {**filter_params, "sort": sort, "order": order}
    lines.extend(_render_pager(path, page, pages, pager_params, page_size))
    lines.append("</section>")
    return lines


def _completed_rows_from_snapshot(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = snapshot.get("completed_rows")
    if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)):
        return [dict(row) for row in rows if isinstance(row, Mapping)]
    items = snapshot.get("items")
    items = items if isinstance(items, Sequence) and not isinstance(items, (str, bytes)) else []
    derived = []
    for row in items:
        if not isinstance(row, Mapping) or str(row.get("status") or "") != "closed":
            continue
        if str(row.get("type") or "") == "gate":
            continue
        derived.append({**dict(row), "close_reason": row.get("close_reason", ""),
                        "closing_reason": row.get("closing_reason") or row.get("close_reason") or "closed-without-reason",
                        "description": str(row.get("description") or ""),
                        "work_class": str(row.get("work_class") or ""),
                        "hierarchy": row.get("hierarchy") or "issue",
                        "closed_at": row.get("closed_at", ""), "parent_title": "",
                        "tasks_completed": 0, "tasks_total": 0, "tasks_left": 0})
    return derived


COMPLETED_LEVELS = (("issues", "Issues"), ("tasks", "Tasks/chores"))
COMPLETED_TIMES = (("", "All time"), ("hour", "Last hour"), ("day", "Last day"), ("week", "Last week"))
COMPLETED_WINDOWS = {"hour": timedelta(hours=1), "day": timedelta(days=1), "week": timedelta(days=7)}


def _completed_instant(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=timezone.utc)


def _in_completed_window(value: Any, window: str, now: datetime | None = None) -> bool:
    if not window:
        return True
    moment = _completed_instant(value)
    if moment is None:
        return False
    delta = COMPLETED_WINDOWS.get(window)
    if delta is None:
        return True
    return moment >= (now or datetime.now(timezone.utc)) - delta


RELEASE_NOTE_WINDOWS = {
    "24h": ("last 24 hours", timedelta(hours=24)),
    "week": ("last week", timedelta(days=7)),
    "month": ("last month", timedelta(days=30)),
}
_RELEASE_EXCLUDED_OUTCOMES = frozenset({
    "duplicate", "not-a-defect", "not-reproducible", "other", "superseded", "abandoned",
    "closed-without-reason",
})


def _release_note_value(row: Mapping[str, Any]) -> bool:
    if str(row.get("hierarchy") or "issue") != "issue":
        return False
    outcome = str(row.get("closing_reason") or "").lower()
    close = str(row.get("close_reason") or "").lower()
    return outcome in ("done", "fixed-directly") or close.startswith("merged pull request") or (
        bool(outcome) and outcome not in _RELEASE_EXCLUDED_OUTCOMES)


def _release_notes_model_summary(rows: Sequence[Mapping[str, Any]], label: str,
                                 repo: Path | str | None) -> dict[str, Any] | None:
    """Ask the configured model for user-facing release notes, never exposing internal implementation details."""
    if not repo or len(rows) == 0:
        return None
    path = Path(repo)
    if not path.is_dir():
        return None
    entries = []
    budget = 30000
    for row in rows[:80]:
        title = _plain_text(row.get("title"), 180)
        description = _plain_text(row.get("description"), 500)
        work_class = str(row.get("work_class") or "change")
        entry = {"title": title, "work_class": work_class,
                 "user_problem": description or title}
        encoded = json.dumps(entry, ensure_ascii=False)
        if len(encoded) > budget:
            break
        budget -= len(encoded)
        entries.append(entry)
    if not entries:
        return None
    prompt = (
        "Write release notes for a user of Sofa. Summarize the solved problems a user could "
        "experience, not the implementation. Do not mention files, code, tests, issue IDs, "
        "internal architecture, model names, tasks, or refactoring details. Use plain language "
        "focused on user-visible workflow problems and their resolution. Do not invent outcomes. "
        "Return exactly one JSON object with keys: title (short), summary (2-4 sentences), "
        "highlights (array of 3-8 short user-facing strings, each naming a solved problem or "
        "concrete improvement). Timeframe: " + label + ". Completed issues:\n" +
        json.dumps(entries, ensure_ascii=False, sort_keys=True)
    )
    try:
        from . import quality
        value = quality.default_model_call(path)(prompt)
    except Exception:
        return None
    if not isinstance(value, Mapping):
        return None
    summary = _plain_text(value.get("summary"), 1200)
    title = _plain_text(value.get("title"), 160) or ("Release Notes — " + label)
    raw_highlights = value.get("highlights")
    highlights = []
    if isinstance(raw_highlights, Sequence) and not isinstance(raw_highlights, (str, bytes)):
        for entry in raw_highlights[:10]:
            text_value = _plain_text(entry, 300)
            if text_value:
                highlights.append(text_value)
    if not summary and not highlights:
        return None
    return {"title": title, "summary": summary, "highlights": highlights}


def _release_notes_html(snapshot: Mapping[str, Any], window: str) -> str:
    """Render customer-facing HTML release notes from completed source issues in one window."""
    key = window if window in RELEASE_NOTE_WINDOWS else "week"
    label, delta = RELEASE_NOTE_WINDOWS[key]
    rows = _completed_rows_from_snapshot(snapshot)
    cutoff = datetime.now(timezone.utc) - delta
    selected = []
    for row in rows:
        if not _release_note_value(row):
            continue
        stamp = _completed_instant(row.get("closed_at"))
        if stamp is None or stamp < cutoff:
            continue
        selected.append(row)
    selected.sort(key=lambda row: str(row.get("closed_at") or ""), reverse=True)
    if not selected:
        return ('<article class="release-notes-document">'
                f'<h2>Release Notes — {_esc(label)}</h2>'
                f'<p class="muted">No completed customer-value issues in the {_esc(label)}.</p>'
                '</article>')
    generated = _release_notes_model_summary(selected, label, snapshot.get("repo"))
    if generated:
        lines = ['<article class="release-notes-document">',
                 f'<h2>{_esc(generated["title"])}</h2>']
        if generated["summary"]:
            lines.append(f'<p>{_esc(generated["summary"])}</p>')
        if generated["highlights"]:
            lines.append('<h3>What changed for you</h3><ul>')
            for highlight in generated["highlights"]:
                lines.append(f'<li>{_esc(highlight)}</li>')
            lines.append('</ul>')
        lines.append('</article>')
        return "".join(lines)
    # Fallback when no model is available: still summarize user-visible outcomes from issue text.
    lines = ['<article class="release-notes-document">',
             f'<h2>Release Notes — {_esc(label)}</h2>',
             f'<p class="muted">{len(selected)} completed issue(s) delivered customer value.</p>',
             '<h3>What changed for you</h3><ul>']
    for issue_row in selected:
        issue_title = str(issue_row.get("title") or issue_row.get("id") or "Untitled issue")
        summary = _plain_text(issue_row.get("description"), 280)
        item = _esc(issue_title) + (": " + _esc(summary) if summary else "")
        lines.append(f"<li>{item}</li>")
    lines.append('</ul></article>')
    return "".join(lines)


def _render_release_notes_card() -> list[str]:
    lines = ['<section class="card" data-release-notes-card><div class="card-head"><div>'
             '<h2>Release Notes</h2><div class="card-sub">Summarize customer value from completed issues '
             'in the selected timeframe. Tasks are excluded.</div></div></div>'
             '<div class="release-notes-controls">'
             '<label>Timeframe <select data-release-notes-time>']
    for key, (label, _delta) in RELEASE_NOTE_WINDOWS.items():
        selected = " selected" if key == "week" else ""
        lines.append(f'<option value="{_esc(key)}"{selected}>{_esc(label)}</option>')
    lines.append('</select></label>'
                 '<button type="button" class="primary" data-release-notes-generate>Generate Release Notes</button>'
                 '<span class="muted" data-release-notes-status role="status"></span>'
                 '</div></section>')
    return lines


def _render_release_notes_popup() -> list[str]:
    return [
        '<dialog id="release-notes-popup" class="item-popup release-notes-popup" '
        'aria-labelledby="release-notes-title">',
        '<div class="item-popup-head"><div><div class="card-sub" data-release-notes-summary></div>'
        '<h2 id="release-notes-title">Release Notes</h2></div>'
        '<button type="button" class="item-popup-close" data-release-notes-close '
        'aria-label="Close release notes">×</button></div>',
        '<div class="item-popup-body" data-release-notes-content></div>',
        '</dialog>',
    ]


def _render_completed_tab(snapshot: Mapping[str, Any], query: Mapping[str, Any],
                          token: str = "") -> list[str]:
    rows = _completed_rows_from_snapshot(snapshot)
    path = "/completed"
    level = _query_value(query, "level") or "issues"
    if level not in {key for key, _label in COMPLETED_LEVELS}:
        level = "issues"
    window = _query_value(query, "time")
    if window not in COMPLETED_WINDOWS:
        window = ""
    hierarchy = "issue" if level == "issues" else "task"
    rows = [row for row in rows if str(row.get("hierarchy") or "issue") == hierarchy]
    rows = [row for row in rows if _in_completed_window(row.get("closed_at"), window)]
    filters = {key: _query_value(query, key) for key in COMPLETED_FILTER_KEYS}
    facet_rows = [
        row for row in rows
        if all(not filters[key] or str(row.get(key, "")) == filters[key]
               for key in ("type", "priority"))
    ]
    summary_counts: dict[str, int] = {}
    for row in facet_rows:
        reason = str(row.get("closing_reason") or "closed-without-reason")
        summary_counts[reason] = summary_counts.get(reason, 0) + 1
    matched = [
        row for row in facet_rows
        if not filters["closing_reason"]
        or str(row.get("closing_reason") or "") == filters["closing_reason"]
    ]
    sort, order = _sort_state(query, "closed_at", "desc")
    matched = _sort_rows(matched, sort, order)
    page_rows, page, page_size, total, pages = _paginate_rows(matched, query)
    page_size_param = _query_value(query, "page_size")
    filter_params = {key: filters[key] for key in COMPLETED_FILTER_KEYS if filters.get(key)}
    filter_params["level"] = level
    if window:
        filter_params["time"] = window
    if page_size_param:
        filter_params["page_size"] = page_size_param
    lines = _render_charts(_charts_for_tab(snapshot, "completed"))
    lines.extend(_render_release_notes_card())
    lines.append('<section class="card"><div class="card-head"><div><h2>Completed Work</h2>'
                 '<div class="card-sub">Closing reason, outcome totals and parent-task progress.</div>'
                 '</div></div>')
    toggle_params = {**filter_params, "sort": sort, "order": order}
    lines.append('<nav class="level-toggle" aria-label="Completed work hierarchy level"><span class="muted">'
                 'Hierarchy level:</span>')
    for key, label in COMPLETED_LEVELS:
        active = key == level
        href = _url_for(path, {**toggle_params, "level": key})
        current_attr = ' aria-current="page"' if active else ""
        lines.append(f'<a class="level-link{" active" if active else ""}" href="{_esc(href)}"'
                     f'{current_attr}>{_esc(label)}</a>')
    lines.append("</nav>")
    if summary_counts:
        lines.append('<div class="outcome-grid">')
        for reason in sorted(summary_counts):
            count = summary_counts[reason]
            selected = filters["closing_reason"] == reason
            shortcut = _url_for(path, {
                **toggle_params,
                "closing_reason": "" if selected else reason,
            })
            lines.append(
                f'<a class="outcome-chip{" active" if selected else ""}" href="{_esc(shortcut)}"'
                f' aria-pressed="{"true" if selected else "false"}">'
                f'<span class="metric-value">{_esc(_format_count(count))}</span>'
                f'<span class="metric-label">{_esc(reason)}</span></a>'
            )
        lines.append("</div>")
    lines.extend(_render_filter_form(
        path, filters, page_size_param,
        _filter_options(rows, COMPLETED_FILTER_KEYS), keys=COMPLETED_FILTER_KEYS,
        hidden={"level": level},
        extras=[("time", "Time", window, COMPLETED_TIMES)],
    ))
    lines.append(
        f"<p>Showing {len(page_rows):,} of {total:,} item(s); page {page:,} of {pages:,}.</p>"
    )
    if not page_rows:
        lines.append('<div class="empty-state">No completed work matches these filters.</div>')
    else:
        columns = (("title", False), ("priority", True), ("closed_at", False),
                   ("closing_reason", False), ("parent_title", False), ("tasks_left", True))
        lines.append('<div class="table-scroll"><table><thead><tr>')
        for key, numeric in columns:
            lines.append(_sortable_header(path, key, query, sort, order, filter_params, numeric=numeric))
        lines.append("</tr></thead><tbody>")
        for row in page_rows:
            total_tasks = int(row.get("tasks_total") or 0)
            if total_tasks:
                done = int(row.get("tasks_completed") or 0)
                left = int(row.get("tasks_left") or max(0, total_tasks - done))
                task_cell = f"{_format_count(done)}/{_format_count(total_tasks)} done, {_format_count(left)} left"
            else:
                task_cell = "—"
            reason = str(row.get("closing_reason") or "closed-without-reason")
            raw = str(row.get("close_reason") or "")
            reason_cell = f'<span class="badge">{_esc(reason)}</span>'
            if raw:
                reason_cell += f'<div class="card-sub">{_esc(raw)}</div>'
            item_id = str(row.get("id") or "")
            row_attr = f' class="item-row" data-item-id="{_esc(item_id)}" tabindex="0"' if item_id else ""
            lines.append(
                f"<tr{row_attr}>"
                f"<td>{_esc(_text(row.get('title', '')))}</td>"
                f"{_table_cell('priority', row.get('priority', ''))}"
                f"<td>{_timestamp_tag(row.get('closed_at'))}</td>"
                f"<td>{reason_cell}</td>"
                f"<td>{_esc(_text(row.get('parent_title', '') or '—'))}</td>"
                f"<td>{_esc(task_cell)}</td>"
                "</tr>"
            )
        lines.append("</tbody></table></div>")
    pager_params = {**filter_params, "sort": sort, "order": order}
    lines.extend(_render_pager(path, page, pages, pager_params, page_size))
    lines.append("</section>")
    return lines


def _render_experiments_tab(snapshot: Mapping[str, Any] | None = None) -> list[str]:
    snapshot = snapshot or {}
    experiments = [row for row in snapshot.get("experiments") or [] if isinstance(row, Mapping)]
    lines = ['<section class="card"><div class="card-head"><div><h2>Experiments</h2>'
             '<div class="card-sub">Frozen checkpoint summaries from <span class="mono">experiment_report.summarize</span>.</div>'
             '</div></div>']
    if not experiments:
        lines.append('<div class="empty-state">No experiment checkpoints found. Place a checkpoint at '
                     '<span class="mono">.sofa/experiments/&lt;name&gt;.json</span> to inspect its measures, '
                     'sample size, spend and quality summary here.</div></section>')
        return lines
    for experiment in experiments:
        name = str(experiment.get("name") or "experiment")
        status = str(experiment.get("status") or "unknown")
        if experiment.get("error"):
            lines.append(f'<div class="experiment-card"><h3>{_esc(name)}</h3>'
                         f'<span class="badge error">error</span> '
                         f'<div class="card-sub">{_esc(experiment.get("file") or "")}</div>'
                         f'<p>{_esc(experiment.get("error"))}</p></div>')
            continue
        usage = _mapping_of(experiment.get("usage"))
        pool = _mapping_of(experiment.get("pool"))
        quality = _mapping_of(experiment.get("quality"))
        elapsed_hours = (float(experiment.get("elapsed_seconds") or 0) / 3600.0)
        lines.append('<div class="experiment-card">')
        lines.append(f'<div class="card-head"><div><h3>{_esc(name)}</h3>'
                     f'<div class="card-sub">{_esc(experiment.get("kind") or "")} · '
                     f'{_esc(experiment.get("file") or "")}</div></div>'
                     f'<span class="badge {_esc(status)}">{_esc(status)}</span></div>')
        lines.append('<div class="metrics-grid">')
        cards = [
            ("Accepted merges", _format_count(experiment.get("accepted_merges") or 0),
             f"of {_format_count(experiment.get('offered') or 0)} offered"),
            ("Spend", _format_currency((usage.get("pico_usd") or 0) / 1e12),
             "settled experiment requests"),
            ("Unfinished", _format_count(experiment.get("unfinished") or 0),
             f"{_format_count(experiment.get('parked') or 0)} parked"),
            ("Review rounds", _format_count(quality.get("reviewed_rounds") or 0),
             f"{_format_count(quality.get('rejected_rounds') or 0)} rejected"),
            ("Available", _format_currency((experiment.get("available_pico_usd") or 0) / 1e12),
             "ledger pool after reservations"),
        ]
        for label, value, sub in cards:
            lines.append(f'<div class="metric-card"><div class="metric-label">{_esc(label)}</div>'
                         f'<div class="metric-value">{value}</div>'
                         f'<div class="metric-sub">{_esc(sub)}</div></div>')
        lines.append(f'<div class="metric-card"><div class="metric-label">Wall time</div>'
                     f'<div class="metric-value">{elapsed_hours:,.1f} h</div>'
                     f'<div class="metric-sub">{_timestamp_tag(experiment.get("observed_at"))}</div></div>')
        lines.append("</div>")
        stop_reason = experiment.get("stop_reason")
        if stop_reason:
            lines.append(f'<p class="card-sub">Stop reason: {_esc(stop_reason)}</p>')
        if quality.get("interpretation"):
            lines.append(f'<p class="card-sub">{_esc(quality.get("interpretation"))}</p>')
        lines.append(f'<details class="more"><summary>Usage and pool detail</summary>'
                     f'<dl><div class="kv"><dt>Input tokens</dt><dd>{_format_count(usage.get("input_tokens") or 0)}</dd></div>'
                     f'<div class="kv"><dt>Output tokens</dt><dd>{_format_count(usage.get("output_tokens") or 0)}</dd></div>'
                     f'<div class="kv"><dt>Iterations</dt><dd>{_format_count(usage.get("iterations") or 0)}</dd></div>'
                     f'<div class="kv"><dt>Pool hard limit</dt><dd>{_esc(_format_currency((pool.get("hard") or 0) / 1e12))}</dd></div>'
                     f'<div class="kv"><dt>Pool paused</dt><dd>{_esc(pool.get("paused") or "no")}</dd></div></dl></details>')
        lines.append("</div>")
    lines.append("</section>")
    return lines


MODEL_POOL_ROLES = {
    "planner": "planner / controller checks",
    "classification": "classification steps",
    "decision": "decisions / referee",
    "implementation": "planning and implementation",
    "verification": "verification and review",
    "assistant": "Sofa Assistant",
}


def _format_rate(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    return f"${number:.3f}"


def _format_remaining_time(days: Any) -> str:
    if not _is_number(days):
        return "—"
    value = float(days)
    if value <= 0:
        return "now"
    if value < 1 / 24:
        return "<1 hour"
    if value < 1:
        return f"{value * 24:.1f} hours"
    return f"{value:.1f} days"


def _render_settings_tab(snapshot: Mapping[str, Any], token: str = "") -> list[str]:
    settings = _mapping_of(snapshot.get("settings"))
    paths = _mapping_of(settings.get("paths"))
    budgets = _mapping_of(settings.get("budgets"))
    forecast = _mapping_of(budgets.get("forecast"))
    provider_budget = _mapping_of(budgets.get("provider"))
    pool = _mapping_of(budgets.get("pool"))
    provider_kinds = _mapping_of(settings.get("model_providers"))
    lines = ['<section class="card"><div class="card-head"><div><h2>Settings</h2>'
             '<div class="card-sub">Read-only configuration, provider budget and workflow inventory.</div>'
             '</div></div>']
    lines.append('<div class="snapshot-grid">')
    lines.append('<section class="snapshot-block"><h2>Paths and project</h2>'
                 '<table><thead><tr><th>setting</th><th>value</th></tr></thead><tbody>')
    for key in ("project", "ledger_path", "logs", "repo"):
        if key in snapshot:
            lines.append(f"<tr><td>{_esc(key)}</td><td>{_esc(_text(snapshot[key]))}</td></tr>")
    for key, value in sorted(paths.items()):
        if not value:
            continue
        if key == "git_remote":
            text = _text(value)
            lines.append(f'<tr><td>git remote</td><td class="path"><a href="{_esc(text)}" '
                         f'target="_blank" rel="noopener noreferrer">{_esc(text)}</a></td></tr>')
        else:
            lines.append(f"<tr><td>{_esc(key)}</td><td class=\"path\">{_esc(_text(value))}</td></tr>")
    from . import gateway_optimizer
    optimizer = gateway_optimizer.DEFAULT_OPTIMIZER
    raw_optimizer = settings.get("gateway_optimizer")
    if isinstance(raw_optimizer, str):
        try:
            optimizer = gateway_optimizer.normalize(raw_optimizer)
        except ValueError:
            optimizer = gateway_optimizer.DEFAULT_OPTIMIZER
    options = "".join(
        f'<option value="{_esc(value)}"{" selected" if value == optimizer else ""}>{_esc(value)}</option>'
        for value in gateway_optimizer.OPTIMIZERS)
    lines.append(
        '<tr><td>gateway optimizer</td><td>'
        '<form class="gateway-optimizer-form" method="post" action="/api/control">'
        '<input type="hidden" name="action" value="set-gateway-optimizer">'
        + _token_input(token) +
        f'<select name="gateway_optimizer" aria-label="Gateway optimizer">{options}</select>'
        '<button type="submit" class="small">Save</button></form></td></tr>')
    lines.append("</tbody></table></section>")

    provider_spend: dict[str, float] = {}
    provider_rows = [row for row in settings.get("providers") or [] if isinstance(row, Mapping)]
    for row in provider_rows:
        name = str(row.get("provider") or "")
        if name:
            provider_spend[name] = provider_spend.get(name, 0.0) + float(row.get("cost_usd") or 0)
    budget_provider = str(provider_budget.get("provider")
                          or ("openrouter" if provider_budget else ""))
    ledger = _mapping_of(snapshot.get("ledger"))
    pool_spend = ledger.get("spend")
    if not isinstance(pool_spend, (int, float)) or isinstance(pool_spend, bool):
        pool_spend = sum(provider_spend.values())
    pool_hard = pool.get("hard_usd") if isinstance(pool.get("hard_usd"), (int, float)) else None
    pool_remaining = (max(0.0, pool_hard - float(pool_spend))
                      if pool_hard is not None and isinstance(pool_spend, (int, float)) else None)
    burn = forecast.get("burn_per_day")
    burn_value = (float(burn) if isinstance(burn, (int, float)) and not isinstance(burn, bool)
                  and float(burn) > 0 else 0.0)
    lines.append("</div></section>")

    provider_names = sorted({name for name in [budget_provider, *provider_spend, *provider_kinds]
                             if isinstance(name, str) and name})
    if not provider_names and provider_budget:
        provider_names = ["openrouter"]
    lines.append('<section class="card"><div class="card-head"><div><h2>Provider and pool budgets</h2>'
                 '<div class="card-sub">Provider remaining, current spend, remaining budget and remaining '
                 'time per provider and for the Sofa ledger pool.</div></div></div>'
                 '<div class="table-scroll"><table><thead><tr><th>provider / pool</th><th class="num">budget</th>'
                 '<th class="num">current spend</th><th class="num">remaining budget</th>'
                 '<th class="num">remaining time</th><th>state</th></tr></thead><tbody>')
    for name in provider_names:
        local_unlimited = provider_kinds.get(name) == "local"
        budget_read = name == budget_provider and bool(provider_budget)
        if name == budget_provider and not local_unlimited:
            limit = provider_budget.get("limit_usd")
            spend = provider_budget.get("spend_usd")
            remaining = provider_budget.get("remaining_usd")
            if spend is None:
                spend = provider_spend.get(name, 0.0)
        else:
            limit = None
            spend = provider_spend.get(name, 0.0)
            remaining = None
        if local_unlimited:
            limit_cell = "unlimited"
            spend_cell = (_format_currency(spend) if _is_number(spend)
                          else _format_currency(0.0))
            remaining_cell = "unlimited"
            remaining_time_cell = "—"
            state_cell = "unmetered"
        else:
            remaining_time = (float(remaining) / burn_value
                              if isinstance(remaining, (int, float)) and not isinstance(remaining, bool)
                              and burn_value > 0 else None)
            limit_cell = (_format_currency(limit) if _is_number(limit)
                          else ("no limit" if budget_read else "—"))
            spend_cell = _format_currency(spend) if _is_number(spend) else "—"
            remaining_cell = (_format_currency(remaining) if _is_number(remaining)
                              else ("unlimited" if budget_read
                                    else ("not read yet" if name == budget_provider else "—")))
            remaining_time_cell = _format_remaining_time(remaining_time)
            state_cell = "—"
        lines.append(
            f"<tr><td>{_esc(name)}</td>"
            f"<td class=\"num\">{_esc(limit_cell)}</td>"
            f"<td class=\"num\">{_esc(spend_cell)}</td>"
            f"<td class=\"num\">{_esc(remaining_cell)}</td>"
            f"<td class=\"num\">{_esc(remaining_time_cell)}</td>"
            f"<td>{_esc(state_cell)}</td></tr>"
        )
    pool_time = (float(pool_remaining) / burn_value
                 if isinstance(pool_remaining, (int, float)) and not isinstance(pool_remaining, bool)
                 and burn_value > 0 else None)
    pool_state = str(pool.get("paused") or "—") if pool else "—"
    if isinstance(pool_hard, (int, float)) and not isinstance(pool_hard, bool):
        budget_value = f"{float(pool_hard):.6f}".rstrip("0").rstrip(".")
        budget_editor = (
            f'<button type="button" class="budget-display" data-budget-display '
            f'aria-label="Edit Sofa ledger pool budget" title="Edit budget">'
            f'<span class="budget-edit-icon" aria-hidden="true">✎</span>'
            f'<span class="budget-display-value">{_esc(_format_currency(pool_hard))}</span></button>'
            f'<form class="budget-editor-form" data-budget-form method="post" action="/api/control" hidden>'
            f'<input type="hidden" name="action" value="set-budget">{_token_input(token)}'
            f'<label class="budget-editor"><span class="budget-currency">$</span>'
            f'<input class="budget-input" type="number" name="budget" min="0.01" step="0.01" '
            f'value="{_esc(budget_value)}" inputmode="decimal" '
            f'aria-label="Sofa ledger pool budget" required>'
            f'<button type="button" class="budget-cancel" data-budget-cancel '
            f'aria-label="Cancel budget edit" title="Cancel">✕</button>'
            f'<button type="submit" class="budget-ok" data-budget-ok '
            f'aria-label="Save ledger pool budget" title="Save">✓</button></label>'
            f'<span class="budget-error" data-budget-error role="alert"></span></form>'
        )
    else:
        budget_value = ""
        budget_editor = _esc(_format_currency(pool_hard) if _is_number(pool_hard) else "—")
    lines.append(
        "<tr><td>Sofa ledger pool</td>"
        f"<td class=\"num budget-cell\" data-budget-cell data-budget-value=\"{_esc(budget_value)}\">"
        f"{budget_editor}</td>"
        f"<td class=\"num\">{_esc(_format_currency(pool_spend) if _is_number(pool_spend) else '—')}</td>"
        f"<td class=\"num\">{_esc(_format_currency(pool_remaining) if _is_number(pool_remaining) else '—')}</td>"
        f"<td class=\"num\">{_esc(_format_remaining_time(pool_time))}</td>"
        f"<td>{_esc(pool_state)}</td></tr>"
    )
    lines.append("</tbody></table></div></section>")

    pools = [row for row in settings.get("model_pools") or [] if isinstance(row, Mapping)]
    lines.append('<section class="card"><div class="card-head"><div><h2>Model pools</h2>'
                 '<div class="card-sub">Registered pools, their configured model and provider '
                 'list-price cost per million tokens.</div></div></div>')
    if pools:
        lines.append('<div class="table-scroll"><table><thead><tr><th>pool</th><th>used by</th>'
                     '<th>provider</th><th>configured model</th><th class="num">input $/1M</th>'
                     '<th class="num">output $/1M</th>'
                     '<th class="num" title="Maximum parallel requests based on provider limits">'
                     'max Task</th>'
                     '<th class="num" title="Configured parallel tasks in Sofa">Task</th>'
                     '<th>members</th></tr></thead><tbody>')
        for row in pools:
            raw_members = row.get("members")
            members = (list(raw_members) if isinstance(raw_members, Sequence)
                       and not isinstance(raw_members, (str, bytes)) else [])
            members_text = ", ".join(str(member) for member in members if isinstance(member, str))
            pool_name = str(row.get("pool") or "")
            model_name = str(row.get("display_model") or row.get("upstream") or row.get("model") or "")
            maximum = row.get("max_parallel_requests")
            maximum_int = maximum if isinstance(maximum, int) and not isinstance(maximum, bool) and maximum > 0 else 0
            maximum_text = str(maximum_int) if maximum_int else "—"
            tasks = row.get("parallel_tasks")
            tasks_int = tasks if isinstance(tasks, int) and not isinstance(tasks, bool) and tasks > 0 else 0
            tasks_text = str(tasks_int) if tasks_int else "—"
            editable = bool(row.get("parallel_tasks_editable")) and tasks_text != "—" and maximum_text != "—"
            if editable:
                max_attr = maximum_int
                value_attr = str(tasks_int)
                tasks_cell = (
                    f'<button type="button" class="pool-display" data-pool-display '
                    f'aria-label="Edit parallel tasks for {_esc(pool_name)}" title="Edit parallel tasks">'
                    f'<span class="budget-edit-icon" aria-hidden="true">✎</span>'
                    f'<span class="pool-display-value">{_esc(value_attr)}</span></button>'
                    f'<form class="pool-editor-form" data-pool-form method="post" action="/api/control" hidden>'
                    f'<input type="hidden" name="action" value="set-pool-parallel-tasks">'
                    f'<input type="hidden" name="pool" value="{_esc(pool_name)}">{_token_input(token)}'
                    f'<label class="pool-editor">'
                    f'<input class="pool-input" type="number" name="parallel_tasks" min="1" '
                    f'max="{max_attr}" step="1" value="{_esc(value_attr)}" inputmode="numeric" '
                    f'aria-label="Parallel tasks for {_esc(pool_name)}" required>'
                    f'<button type="button" class="pool-cancel" data-pool-cancel '
                    f'aria-label="Cancel parallel tasks edit" title="Cancel">✕</button>'
                    f'<button type="submit" class="pool-ok" data-pool-ok '
                    f'aria-label="Save parallel tasks for {_esc(pool_name)}" title="Save">✓</button>'
                    f'</label><span class="pool-error" data-pool-error role="alert"></span></form>'
                )
            else:
                tasks_cell = (f'<span class="pool-fixed" title="Fixed for this pool">'
                              f'{_esc(tasks_text)}</span>')
            lines.append(
                f"<tr><td>{_esc(pool_name)}</td>"
                f"<td>{_esc(MODEL_POOL_ROLES.get(pool_name, ''))}</td>"
                f"<td>{_esc(row.get('provider') or '')}</td>"
                f"<td class=\"path\">{_esc(model_name)}</td>"
                f"<td class=\"num\">{_esc(_format_rate(row.get('input_usd_per_million')))}</td>"
                f"<td class=\"num\">{_esc(_format_rate(row.get('output_usd_per_million')))}</td>"
                f"<td class=\"num\">{_esc(maximum_text)}</td>"
                f"<td class=\"num pool-cell\" data-pool-cell data-pool-name=\"{_esc(pool_name)}\" "
                f"data-pool-value=\"{_esc(tasks_text)}\">{tasks_cell}</td>"
                f"<td>{_esc(members_text)}</td></tr>"
            )
        lines.append("</tbody></table></div>")
    else:
        lines.append('<div class="card-sub">No model-pool registry found.</div>')
    lines.append("</section>")

    scheduled = [row for row in settings.get("scheduled_tasks") or [] if isinstance(row, Mapping)]
    lines.append('<section class="card"><div class="card-head"><div><h2>Scheduled tasks</h2>'
                 '<div class="card-sub">Configured background tasks. Run now triggers the task '
                 'immediately without changing its schedule.</div></div></div>')
    if scheduled:
        lines.append('<div class="table-scroll"><table><thead><tr><th>step</th><th>schedule</th>'
                     '<th>last run</th><th>next run</th><th>action</th></tr></thead><tbody>')
        for row in scheduled:
            last = _timestamp_tag(row.get("last_run")) if row.get("last_run") else "never"
            nxt = _timestamp_tag(row.get("next_run")) if row.get("next_run") else "—"
            schedule_name = str(row.get("name") or "")
            lines.append(
                f'<tr><td class="path">{_esc(row.get("step") or "")}</td>'
                f'<td>{_esc(row.get("schedule") or "")}</td>'
                f'<td>{last}</td><td>{nxt}</td>'
                '<td><form method="post" action="/api/control" class="inline-control">'
                '<input type="hidden" name="action" value="run-scheduled-task">'
                f'<input type="hidden" name="schedule" value="{_esc(schedule_name)}">'
                + _token_input(token) +
                '<button type="submit" class="small">Run now</button></form></td></tr>')
        lines.append("</tbody></table></div>")
    else:
        lines.append('<div class="empty-state">No scheduled tasks configured.</div>')
    lines.append("</section>")

    charts = _render_charts(_charts_for_tab(snapshot, "settings"))
    lines.extend(charts)
    providers = provider_rows
    if providers:
        lines += ['<section class="card"><div class="card-head"><div><h2>Provider spend</h2>'
                  '<div class="card-sub">Current-month ledger totals by provider and model.</div></div></div>'
                  '<div class="table-scroll"><table><thead><tr><th>provider</th><th>model</th>'
                  '<th class="num">requests (current month)</th><th class="num">tokens (current month)</th>'
                  '<th class="num">cost (current month)</th>'
                  '</tr></thead><tbody>']
        for row in providers:
            lines.append("<tr>" + f"<td>{_esc(row.get('provider'))}</td>"
                         f"<td>{_esc(row.get('model'))}</td>"
                         f"{_table_cell('requests', row.get('requests') or 0)}"
                         f"{_table_cell('tokens', row.get('tokens') or 0)}"
                         f'<td class="num">{_esc(_format_currency_fixed(row.get("cost_usd") or 0))}</td>'
                         "</tr>")
        lines.append("</tbody></table></div></section>")
    return lines


def _render_controller_controls(snapshot: Mapping[str, Any], token: str = "") -> list[str]:
    state = str(snapshot.get("controller") or "").lower()
    running = ("running" in state or "draining" in state) and "stopped" not in state
    form = [
        '<form class="control controller-form" method="post" action="/api/control">',
        _token_input(token),
        '<label><span class="field-label">Reason <span class="muted">(optional)</span></span>'
        ' <input name="reason"></label>',
        '<div class="control-buttons">',
    ]
    if running:
        form.append('<button type="submit" class="danger" name="action" value="stop">Stop</button>')
    else:
        form.append('<button type="submit" class="primary" name="action" value="start">Start</button>')
    form.extend(["</div>", "</form>"])
    return form


def _render_update_control(token: str = "") -> list[str]:
    return [
        '<form class="control controller-form" method="post" action="/api/control">',
        _token_input(token),
        '<label><span class="field-label">Reason <span class="muted">(optional)</span></span>'
        ' <input name="reason"></label>',
        '<div class="control-buttons">'
        '<button type="submit" class="primary" name="action" value="update">Update</button>'
        '<button type="submit" class="ghost" name="action" value="restart-dashboard">'
        'Restart dashboard</button></div>',
        "</form>",
    ]


def _metric_card(label: str, value: str, sub: str = "", tone: str = "") -> str:
    return (f'<div class="metric-card {_esc(tone)}"><div class="metric-label">{_esc(label)}</div>'
            f'<div class="metric-value">{value}</div>'
            f'<div class="metric-sub">{_esc(sub)}</div></div>')


def _render_metric_cards(snapshot: Mapping[str, Any]) -> list[str]:
    ledger = _mapping_of(snapshot.get("ledger"))
    metrics = _mapping_of(snapshot.get("metrics"))
    budget = _mapping_of(snapshot.get("budget"))
    forecast = _mapping_of(budget.get("forecast"))
    alarms = _mapping_of(snapshot.get("alarms"))
    issues_raw = snapshot.get("issues")
    if isinstance(issues_raw, Sequence) and not isinstance(issues_raw, (str, bytes)):
        issue_count = len(issues_raw)
    elif isinstance(issues_raw, (int, float)) and not isinstance(issues_raw, bool):
        issue_count = int(issues_raw)
    else:
        issue_count = metrics.get("open_count", 0) or 0
    in_progress = metrics.get("in_progress", 0) or 0
    waiting = metrics.get("waiting", 0) or 0
    done = ledger.get("done", 0) or 0
    failed = ledger.get("failed", 0) or 0
    spend = ledger.get("spend", 0) or 0
    remaining = forecast.get("remaining_usd")
    runway = forecast.get("runway_days")
    alarm_open = alarms.get("open", 0) or 0
    raw_prs = snapshot.get("pull_requests")
    pull_requests = [row for row in raw_prs if isinstance(row, Mapping)] if isinstance(raw_prs, Sequence) and not isinstance(raw_prs, (str, bytes)) else []
    health = _mapping_of(snapshot.get("health"))
    checks = [(str(name), check) for name, check in health.items()
              if str(name) != "interrupted_or_failed" and isinstance(check, Mapping)
              and "ok" in check]
    failing_checks = [name for name, check in checks if check.get("ok") is False]
    if not checks:
        component_value, component_sub, component_tone = "—", "no health data", ""
    elif failing_checks:
        component_value = f"{_format_count(len(failing_checks))} failing"
        component_sub = f"{len(checks) - len(failing_checks)}/{len(checks)} healthy"
        component_tone = "bad"
    else:
        component_value, component_sub, component_tone = "OK", f"all {len(checks)} components healthy", "good"
    cards = [
        _metric_card("Components", _esc(component_value), component_sub, component_tone),
        _metric_card("Work items", _esc(_format_count(issue_count)), "all statuses in the store", "accent"),
        _metric_card("In progress", _esc(_format_count(in_progress)), f"{_format_count(waiting)} waiting for input"),
        _metric_card("Runs done", _esc(_format_count(done)), f"{_format_count(failed)} failed all time", "good"),
        _metric_card("Ledger spend", _esc(_format_currency(spend)), "metered requests"),
        _metric_card("Remaining budget", _esc(_format_currency(remaining)) if remaining is not None else "—",
                     (f"~{_format_count(runway)} day runway at current burn" if runway is not None
                      else "provider budget not read yet"), "warn"),
        _metric_card("Open alarms", _esc(_format_count(alarm_open)),
                     f"{_format_count(alarms.get('silenced', 0) or 0)} silenced",
                     "bad alarm-active" if alarm_open else "good"),
        _metric_card("Open PRs", _esc(_format_count(len(pull_requests))),
                     (f"oldest #{pull_requests[0].get('number')}" if pull_requests
                      else "no open pull requests"), "accent"),
        _metric_card("Throughput", _esc(_format_count(metrics.get("throughput_per_day", 0))),
                     "done runs per active day"),
    ]
    return ['<section class="metrics-grid">', *cards, "</section>"]


def _controller_class(state: str) -> str:
    lower = state.lower()
    if "unreachable" in lower:
        return "unreachable"
    if "stopped" in lower or "unavailable" in lower:
        return "stopped"
    if "draining" in lower:
        return "draining"
    return "running"


def _render_active_steps_card(snapshot: Mapping[str, Any], query: Mapping[str, Any] | None = None,
                              sort: str = "title", order: str = "asc") -> list[str]:
    active = [dict(entry) for entry in snapshot.get("active_steps") or [] if isinstance(entry, Mapping)]
    active = _sort_rows(active, sort, order)
    lines = ['<section class="card"><div class="card-head"><div><h2>Active steps</h2>'
             '<div class="card-sub">What is running right now: title, type and step.</div></div></div>']
    if active:
        lines.append('<div class="table-scroll"><table><thead><tr>')
        for key in ("title", "type", "step"):
            lines.append(_sortable_header("/", key, query, sort, order, {}))
        lines.append("</tr></thead><tbody>")
        for entry in active:
            lines.append(f"<tr><td>{_esc(_text(entry.get('title') or entry.get('issue') or ''))}</td>"
                         f"<td>{_esc(_text(entry.get('type') or ''))}</td>"
                         f"<td>{_esc(_text(entry.get('step') or ''))}</td></tr>")
        lines.append("</tbody></table></div>")
    else:
        lines.append('<div class="empty-state">No active steps right now.</div>')
    lines.append("</section>")
    return lines


def _render_recent_card(snapshot: Mapping[str, Any], query: Mapping[str, Any] | None = None,
                        sort: str = "title", order: str = "asc") -> list[str]:
    recent = [dict(run) for run in snapshot.get("recent") or [] if isinstance(run, Mapping)]
    titles = _issue_titles(snapshot)
    for run in recent:
        ident = str(run.get("item") or run.get("issue") or "")
        run["title"] = run.get("title") or titles.get(ident) or "(untitled)"
    recent = _sort_rows(recent, sort, order)
    lines = ['<section class="card"><div class="card-head"><div><h2>Recent runs</h2>'
             '<div class="card-sub">Newest ledger runs with titles instead of internal ids.</div></div></div>']
    if recent:
        lines.append('<div class="table-scroll"><table><thead><tr>')
        for key in ("title", "state", "step", "timestamp"):
            lines.append(_sortable_header("/", key, query, sort, order, {}))
        lines.append("</tr></thead><tbody>")
        for run in recent:
            cells = [run.get("title"), run.get("state", ""), run.get("step", "")]
            lines.append("<tr>" + "".join(f"<td>{_esc(_text(cell))}</td>" for cell in cells)
                         + f"<td>{_timestamp_tag(run.get('timestamp'))}</td></tr>")
        lines.append("</tbody></table></div>")
    else:
        lines.append('<div class="empty-state">No recent run rows recorded.</div>')
    lines.append("</section>")
    return lines


def _render_alarms_card(snapshot: Mapping[str, Any], query: Mapping[str, Any] | None = None,
                        sort: str = "title", order: str = "asc") -> list[str]:
    alarms = _mapping_of(snapshot.get("alarms"))
    rows = [dict(row) for row in alarms.get("items") or [] if isinstance(row, Mapping)]
    rows = _sort_rows(rows, sort, order)
    lines = ['<section class="card"><div class="card-head"><div><h2>Alarms</h2>'
             '<div class="card-sub">Severity, occurrence and silence state from alarm work items.</div></div>'
             f'<span class="badge {"bad" if alarms.get("open") else "good"}">'
             f'{_esc(_format_count(alarms.get("open", 0) or 0))} open</span></div>']
    if not rows:
        lines.append('<div class="empty-state">No alarm records in the store.</div></section>')
        return lines
    lines.append('<div class="table-scroll"><table><thead><tr>')
    for key in ("title", "severity", "kind", "occurrences", "state", "last_seen"):
        lines.append(_sortable_header("/", key, query, sort, order, {},
                                      numeric=key == "occurrences"))
    lines.append("</tr></thead><tbody>")
    for row in rows:
        severity = str(row.get("severity") or "minor")
        state = str(row.get("state") or "")
        description = str(row.get("description") or "")
        title_html = _esc(row.get("title") or "")
        if description:
            title_html += f'<div class="card-sub">{_esc(description)}</div>'
        lines.append(
            '<tr class="severity-' + _esc(severity) + '">'
            f"<td>{title_html}</td>"
            f'<td><span class="badge {_esc(severity)}">{_esc(severity)}</span></td>'
            f"<td>{_esc(row.get('kind') or '')}</td>"
            f"{_table_cell('occurrences', row.get('occurrences') or 0)}"
            f'<td><span class="badge {_decision_status_class(state)}">{_esc(state)}</span></td>'
            f"<td>{_timestamp_tag(row.get('last_seen'))}</td></tr>"
        )
    lines.append("</tbody></table></div></section>")
    return lines


def _render_issue_preview(snapshot: Mapping[str, Any]) -> list[str]:
    """Render a small escaped preview for static snapshots that carry direct issue rows."""
    issues = snapshot.get("issues")
    if not isinstance(issues, Sequence) or isinstance(issues, (str, bytes)) or not issues:
        return []
    lines = ['<section class="card"><div class="card-head"><div><h2>Work items</h2>'
             '<div class="card-sub">Escaped work-item preview from the snapshot.</div></div></div>'
             '<div class="table-scroll"><table><thead><tr><th>id</th><th>title</th>'
             '<th>park reason</th><th>error</th></tr></thead><tbody>']
    for issue in issues:
        if not isinstance(issue, Mapping):
            continue
        lines.append("<tr>" + "".join(
            f"<td>{_esc(str(issue.get(key) or ''))}</td>"
            for key in ("id", "title", "park_reason", "error")) + "</tr>")
    lines.append("</tbody></table></div></section>")
    return lines


def _render_status_page(snapshot: Mapping[str, Any], token: str,
                        query: Mapping[str, Any] | None = None) -> list[str]:
    sort, order = _sort_state(query, "title", "asc")
    lines = _render_metric_cards(snapshot)
    lines.append('<section class="card"><div class="card-head"><div><h2>Controller controls</h2>'
                 '<div class="card-sub">Lifecycle actions for the local controller. Reason is optional.'
                 '</div></div></div><div class="controller-layout">')
    lines.append('<div class="sub-card"><div class="card-head"><div><h3>Start / Stop</h3>'
                 '<div class="card-sub">Start launches a stopped controller; Stop drains it gracefully; '
                 'this dashboard stays running.</div></div></div><div class="controls">')
    lines.extend(_render_controller_controls(snapshot, token))
    lines.append("</div></div>")
    lines.append('<div class="sub-card"><div class="card-head"><div><h3>Update</h3>'
                 '<div class="card-sub">Drains the controller, deploys the latest build, restarts this '
                 'dashboard, then starts the controller.</div></div></div><div class="controls">')
    lines.extend(_render_update_control(token))
    lines.append("</div></div></div></section>")
    lines.extend(_render_charts(_charts_for_tab(snapshot, "status")))
    lines.extend(_render_active_steps_card(snapshot, query, sort, order))
    lines.extend(_render_recent_card(snapshot, query, sort, order))
    lines.extend(_render_alarms_card(snapshot, query, sort, order))
    lines.extend(_render_issue_preview(snapshot))
    lines.extend(_render_status_facts(snapshot))
    return lines


def _render_agent_panel() -> list[str]:
    return [
        '<aside id="agent-panel" class="agent-panel" aria-label="Sofa Assistant sidebar">',
        '<div class="agent-head"><div class="brand-mark">AI</div>'
        '<div><h2>Sofa Assistant</h2><div class="card-sub">OpenCode sidebar bridge</div></div>'
        '<span class="agent-status" id="agent-status"></span>'
        '<button id="agent-reset" type="button" class="small ghost agent-reset" '
        'title="Clear this conversation and start a fresh OpenCode session">New session</button></div>',
        '<div id="agent-context" class="agent-context">Syncing page context…</div>',
        '<div id="agent-messages" class="agent-messages">'
        '<div class="agent-empty">Ask about the current page, findings, budgets or next steps. '
        'Sofa Assistant has full project access; control proposals need your confirmation.</div></div>',
        '<div id="agent-working" class="agent-working" role="status" aria-live="polite" hidden>'
        '<span class="spinner" aria-hidden="true"></span>'
        '<span>Working on your prompt…</span></div>',
        '<form id="agent-form" class="agent-form">'
        '<textarea id="agent-input" rows="2" placeholder="Ask Sofa Assistant…" '
        'aria-describedby="agent-working"></textarea>'
        '<button id="agent-send" type="submit" class="primary agent-send">Send</button></form>',
        "</aside>",
    ]


def _render_new_issue_card(token: str = "") -> list[str]:
    return [
        '<section id="new-issue-card" class="card new-issue-card" aria-labelledby="new-issue-title">',
        '<div class="card-head"><div><h2 id="new-issue-title">New issue</h2>'
        '<div class="card-sub">File a trusted internal issue for intake. Duplicate wording attaches to the '
        'existing issue.</div></div></div>',
        '<form id="new-issue-form" class="new-issue-form" data-new-issue-form '
        'method="post" action="/api/control">',
        _token_input(token),
        '<input type="hidden" name="action" value="create-issue">',
        '<label><span class="field-label">Title</span>'
        '<input id="new-issue-title-input" name="title" maxlength="255" required '
        'autocomplete="off" placeholder="Short issue title"></label>',
        '<label><span class="field-label">Description</span>'
        '<textarea id="new-issue-description" name="description" rows="4" required '
        'placeholder="What needs to change, and why?"></textarea></label>',
        '<div class="new-issue-actions">'
        '<span class="new-issue-status" data-new-issue-status role="status" aria-live="polite"></span>'
        '<button id="new-issue-send" type="submit" class="primary">Create issue</button></div>',
        "</form></section>",
    ]


def _render_sidebar(token: str = "") -> list[str]:
    return [
        '<div class="sidebar-column">',
        *_render_agent_panel(),
        *_render_new_issue_card(token),
        "</div>",
    ]


def _snapshot_for_api(snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
    """Expose snapshot scalar sections without the full item list (items are paged via /api/items)."""
    if not isinstance(snapshot, Mapping):
        return {}
    return {key: value for key, value in snapshot.items()
            if key != "items" and not str(key).startswith("_")}


def _item_payload(snapshot: Mapping[str, Any], item_id: str) -> dict[str, Any] | None:
    """Resolve one item's popup detail from a live snapshot or a static fixture row."""
    lookup = snapshot.get("_detail_lookup") if isinstance(snapshot, Mapping) else None
    if callable(lookup):
        try:
            detail = lookup(item_id)
        except Exception:
            detail = None
        if isinstance(detail, Mapping):
            return dict(detail)
    details = snapshot.get("item_details") if isinstance(snapshot, Mapping) else None
    if isinstance(details, Mapping) and isinstance(details.get(item_id), Mapping):
        return dict(details[item_id])
    rows = snapshot.get("items") if isinstance(snapshot, Mapping) else None
    if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)):
        index = {str(row.get("id") or ""): row for row in rows if isinstance(row, Mapping)}
        row = index.get(item_id)
        if row is not None:
            detail = _item_detail(row, index)
            if row.get("history") and not detail["history"]:
                detail["history"] = list(row.get("history") or [])
            return detail
    return None


def _items_payload(snapshot: Mapping[str, Any], query: Mapping[str, Any] | None) -> dict[str, Any]:
    rows = snapshot.get("items") if isinstance(snapshot, Mapping) else []
    rows = rows if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
    matched, filters, _waiting = _filter_rows(rows, query)
    page_rows, page, page_size, total, pages = _paginate_rows(matched, query)
    return {"items": page_rows, "page": page, "page_size": page_size,
            "total": total, "pages": pages, "filters": filters}


def _html(snapshot: Mapping[str, Any], active: str = "status",
          query: Mapping[str, Any] | None = None, *,
          csrf_token: str = "") -> bytes:
    """Render one self-contained HTML page for the active URL-addressable tab.

    Issue titles, park reasons and errors come from work items, so every
    value passes through ``_esc``; the body never carries raw markup.
    """
    project = _esc(_project_name(snapshot.get("project")) or "unknown")
    controller_state = str(snapshot.get("controller") or "")
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta name="csrf-token" content="{_esc(csrf_token)}">',
        f"<title>Sofa dashboard: {project}</title>",
        '<link rel="stylesheet" href="/assets/dashboard.css">',
        "</head>",
        f'<body data-tab="{_esc(active)}">',
    ]
    lines.extend(_header(project, active, controller_state, snapshot.get("health")))
    lines.append('<div class="layout">')
    lines.append("<main>")
    if active == "status":
        lines.extend(_render_status_page(snapshot, csrf_token, query))
    elif active == "completed":
        lines.extend(_render_completed_tab(snapshot, query or {}, csrf_token))
    elif active == "inbox":
        lines.extend(_render_inbox_tab(snapshot, query or {}, csrf_token))
    elif active in LIST_TABS:
        lines.extend(_render_list_tab(snapshot, active, query or {}, token=csrf_token))
    elif active == "experiments":
        lines.extend(_render_experiments_tab(snapshot))
    elif active == "settings":
        lines.extend(_render_settings_tab(snapshot, csrf_token))
    lines.append("</main>")
    lines.extend(_render_sidebar(csrf_token))
    lines.append("</div>")
    lines.extend(_render_item_popup(csrf_token))
    lines.extend(_render_release_notes_popup())
    lines.append('<script src="/assets/chart.umd.min.js"></script>')
    lines.append('<script src="/assets/dashboard.js"></script>')
    lines.extend(["</body>", "</html>", ""])
    return "\n".join(lines).encode("utf-8")


def _transcript_path(name: str, state_dir: Path | str | None) -> Path | None:
    """Return the transcript a route names, or ``None`` to answer 404.

    Only one plain file name directly inside ``<state_dir>/steps`` is served:
    ``..``, absolute paths, encoded separators, directory names and a symlink
    leaving that directory all fail the containment check, so no request can
    read outside the transcript root.
    """
    if state_dir is None or not name:
        return None
    decoded = unquote(name)
    if not decoded or "\x00" in decoded or decoded in {".", ".."}:
        return None
    if decoded != Path(decoded).name:
        return None
    try:
        root = (Path(state_dir) / TRANSCRIPT_DIR).resolve()
        candidate = (root / decoded).resolve()
        if candidate.parent != root or not candidate.is_file():
            return None
    except (OSError, ValueError):
        # An illegal or vanished name answers 404, never a traceback.
        return None
    return candidate


class SnapshotProvider:
    """Zero-argument build callable carrying cheap header/path metadata for static tabs.

    ``meta`` is a mapping when the caller can answer header/path data without a rebuild, or a
    zero-argument callable when the settings/experiments tabs need a fresh read projection.
    """

    def __init__(self, build: Callable[[], Mapping[str, Any]],
                 meta: Mapping[str, Any] | Callable[[], Mapping[str, Any]]):
        self._build = build
        self.meta = dict(meta) if isinstance(meta, Mapping) else meta

    def __call__(self, timezone_name: str | None = None) -> Mapping[str, Any]:
        if timezone_name is None:
            return self._build()
        parameters: Iterable[inspect.Parameter]
        try:
            parameters = list(inspect.signature(self._build).parameters.values())
        except (TypeError, ValueError):
            parameters = []
        accepts = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
                      for p in parameters)
        if accepts:
            return cast(Callable[..., Mapping[str, Any]], self._build)(timezone_name)
        return self._build()


def _request_timezone(handler: Any) -> str:
    """Read the browser-selected IANA timezone cookie, falling back to UTC."""
    raw = str(handler.headers.get("Cookie") or "")
    for part in raw.split(";"):
        key, sep, value = part.strip().partition("=")
        if sep and key == "sofa_timezone":
            return _valid_timezone(unquote(value.strip()))
    return "UTC"


def _server_snapshot(server: "_DashboardServer", timezone_name: str = "UTC") -> Mapping[str, Any]:
    """Rebuild the snapshot per request when the server was given a provider callable."""
    snapshot = server.snapshot
    if callable(snapshot):
        parameters: Iterable[inspect.Parameter]
        try:
            parameters = list(inspect.signature(snapshot).parameters.values())
        except (TypeError, ValueError):
            parameters = []
        accepts = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
                      for p in parameters)
        snapshot = (cast(Callable[..., Mapping[str, Any]], snapshot)(timezone_name)
                    if accepts else snapshot())
    return snapshot if isinstance(snapshot, Mapping) else {}


def _server_meta(server: "_DashboardServer") -> Mapping[str, Any] | None:
    """Return cheap metadata without building the full snapshot when available."""
    source = server.snapshot
    if isinstance(source, Mapping):
        return source
    meta = getattr(source, "meta", None)
    if callable(meta):
        try:
            meta = meta()
        except Exception:
            return None
    return meta if isinstance(meta, Mapping) else None


ASSET_DIR = Path(__file__).resolve().parent / "assets"
ASSET_FILES = {
    "chart.umd.min.js": "application/javascript; charset=utf-8",
    "dashboard.js": "application/javascript; charset=utf-8",
    "dashboard.css": "text/css; charset=utf-8",
}
AGENT_PATHS = frozenset({"/api/agent/context", "/api/agent/message", "/api/agent/confirm",
                         "/api/agent/reset"})


def _asset_path(name: str) -> Path | None:
    if name not in ASSET_FILES:
        return None
    path = ASSET_DIR / name
    return path if path.is_file() else None


class _DashboardHandler(http_server.BaseHTTPRequestHandler):
    """Answer dashboard routes, including the loopback control POST and Assistant bridge."""

    # The base handler closes an idle connection on this timeout, so a
    # silent client cannot hold a request thread open indefinitely.
    timeout = 30

    @staticmethod
    def _known_read(path: str) -> bool:
        return (
            path in TAB_PATHS
            or path in ("/api/snapshot", "/api/items", "/api/release-notes",
                        "/api/agent/state", "/api/agent/events")
            or path.startswith("/api/item/")
            or path.startswith(TRANSCRIPT_PREFIX)
        )

    def do_GET(self) -> None:
        server = cast(_DashboardServer, self.server)
        parsed = urlsplit(self.path)
        path, query = parsed.path, parse_qs(parsed.query, keep_blank_values=True)
        if path == CONTROL_PATH:
            self._method_not_allowed("POST")
            return
        if path.startswith("/assets/"):
            asset = _asset_path(path[len("/assets/"):])
            if asset is None:
                self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
                return
            try:
                content = asset.read_bytes()
            except OSError:
                self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
                return
            content_type = ASSET_FILES.get(asset.name, "application/octet-stream")
            self._reply(200, content_type, content, headers={"Cache-Control": "no-store"})
            return
        if path == "/api/agent/events":
            agent = server.agent
            if agent is None:
                self._json(503, {"ok": False, "error": "agent unavailable"})
                return
            self._stream_agent(agent)
            return
        if path == "/api/agent/state":
            agent = server.agent
            if agent is None:
                self._json(503, {"ok": False, "error": "agent unavailable"})
                return
            self._json(200, agent.state())
            return
        if path in ("/experiments", "/settings"):
            meta = _server_meta(server)
            if meta is not None:
                # These tabs need only header/path metadata, not the issue and ledger rebuild,
                # but the top-bar controller signal must stay live on every tab.
                meta_snapshot = dict(meta)
                if not meta_snapshot.get("controller"):
                    meta_snapshot["controller"] = _controller_status(
                        meta_snapshot.get("repo") or None)[0]
                self._reply(200, "text/html; charset=utf-8",
                            _html(meta_snapshot, TAB_PATHS[path], query,
                                  csrf_token=server.csrf_token))
                return
        try:
            snapshot = _server_snapshot(server, _request_timezone(self))
        except Exception:
            self._reply(500, "text/plain; charset=utf-8", b"snapshot unavailable\n")
            return
        if path in TAB_PATHS:
            self._reply(200, "text/html; charset=utf-8",
                        _html(snapshot, TAB_PATHS[path], query, csrf_token=server.csrf_token))
            return
        if path == "/api/snapshot":
            payload = json.dumps(_snapshot_for_api(snapshot), sort_keys=True, default=str)
            self._reply(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            return
        if path == "/api/items":
            payload = json.dumps(_items_payload(snapshot, query), sort_keys=True, default=str)
            self._reply(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            return
        if path == "/api/release-notes":
            window = _query_value(query, "timeframe") or _query_value(query, "time") or "week"
            body = _release_notes_html(snapshot, window)
            self._reply(200, "text/html; charset=utf-8", body.encode("utf-8"))
            return
        if path.startswith("/api/item/"):
            item_id = unquote(path[len("/api/item/"):])
            detail = None
            lookup = getattr(server, "item_detail", None)
            if item_id and "/" not in item_id and callable(lookup):
                try:
                    detail = lookup(item_id)
                except Exception:
                    detail = None
            if not isinstance(detail, Mapping) and item_id and "/" not in item_id:
                detail = _item_payload(snapshot, item_id)
            if detail is None:
                self._json(404, {"ok": False, "error": "item not found"})
                return
            payload = json.dumps(dict(detail), sort_keys=True, default=str)
            self._reply(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            return
        found = (
            _transcript_path(path[len(TRANSCRIPT_PREFIX):], server.state_dir)
            if path.startswith(TRANSCRIPT_PREFIX)
            else None
        )
        if found is None:
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
            return
        try:
            content = found.read_bytes()
        except (OSError, ValueError):
            # File vanished or turned unreadable after the check: 404, never a
            # dropped connection or a traceback.
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
            return
        self._reply(200, "text/plain; charset=utf-8", content)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == CONTROL_PATH:
            self._handle_control()
            return
        if path in AGENT_PATHS:
            self._handle_agent(path)
            return
        if self._known_read(path):
            self._method_not_allowed("GET")
            return
        self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)

    def _reject_other_method(self) -> None:
        path = urlsplit(self.path).path
        if path == CONTROL_PATH:
            self._method_not_allowed("POST")
        elif self._known_read(path):
            self._method_not_allowed("GET")
        else:
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)

    do_PUT = _reject_other_method
    do_PATCH = _reject_other_method
    do_DELETE = _reject_other_method
    do_OPTIONS = _reject_other_method

    def _method_not_allowed(self, allow: str) -> None:
        self._reply(405, "text/plain; charset=utf-8", b"method not allowed\n",
                    headers={"Allow": allow})

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if origin:
            parsed = urlsplit(origin)
            host = (self.headers.get("Host") or "").strip().lower()
            if parsed.scheme.lower() != "http" or parsed.netloc.lower() != host:
                return False
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() in ("cross-site", "same-site"):
            return False
        return True

    def _control_token_ok(self, server: _DashboardServer, *, form_token: str | None = None) -> bool:
        given = form_token if form_token is not None else (self.headers.get(CONTROL_TOKEN_HEADER) or "")
        return hmac.compare_digest(given.encode("utf-8"), server.csrf_token.encode("utf-8"))

    def _redirect_target(self) -> str:
        referer = self.headers.get("Referer")
        if referer:
            parsed = urlsplit(referer)
            host = (self.headers.get("Host") or "").strip().lower()
            if parsed.netloc.lower() == host and parsed.path.startswith("/") and not parsed.path.startswith("//"):
                target = parsed.path
                if parsed.query:
                    target += "?" + parsed.query
                return target
        return "/"

    def _handle_control(self) -> None:
        server = cast(_DashboardServer, self.server)
        if not self._origin_allowed():
            self._json(403, {"ok": False, "error": "origin not allowed"})
            return
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type not in ("application/json", "application/x-www-form-urlencoded"):
            self._json(415, {"ok": False, "error": "Content-Type must be application/json or form-encoded"})
            return
        form_mode = content_type == "application/x-www-form-urlencoded"
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            self._json(400, {"ok": False, "error": "invalid content length"})
            return
        if not 0 < size <= 65536:
            self._json(400, {"ok": False, "error": "invalid request size"})
            return
        try:
            raw_body = self.rfile.read(size).decode("utf-8")
        except UnicodeDecodeError:
            self._json(400, {"ok": False, "error": "invalid request body"})
            return
        if form_mode:
            fields = parse_qs(raw_body, keep_blank_values=True)
            payload: Any = {key: values[0] if values else "" for key, values in fields.items()}
            if not self._control_token_ok(server, form_token=str(payload.get("token") or "")):
                self._json(403, {"ok": False, "error": "control token mismatch"})
                return
        else:
            if not self._control_token_ok(server):
                self._json(403, {"ok": False, "error": "control token mismatch"})
                return
            try:
                payload = json.loads(raw_body)
            except ValueError:
                self._json(400, {"ok": False, "error": "invalid JSON body"})
                return
        if not isinstance(payload, Mapping):
            self._json(400, {"ok": False, "error": "request body must be a JSON object"})
            return

        raw_action = payload.get("action")
        if not isinstance(raw_action, str) or not raw_action.strip():
            self._json(400, {"ok": False, "error": "missing action"})
            return
        action = raw_action.strip()
        if action not in CONTROL_ACTIONS:
            self._json(400, {"ok": False, "error": "unknown action: " + action})
            return

        reason = payload.get("reason")
        actor_raw = payload.get("actor")
        actor = actor_raw.strip() if isinstance(actor_raw, str) and actor_raw.strip() else "operator"
        gate = decision = item = guidance_text = human = ""
        pool = ""
        parallel_tasks: Any = ""
        optimizer = ""
        priority: Any = ""
        answer = ""
        issue_title = issue_description = ""
        if action == "decide":
            # Local console without users/auth: omit actor and the delegate resolves the gate owner.
            actor = actor_raw.strip() if isinstance(actor_raw, str) and actor_raw.strip() else ""
            raw_gate, raw_decision, raw_answer = payload.get("gate"), payload.get("decision"), payload.get("answer")
            if not isinstance(reason, str) or not reason.strip():
                if isinstance(raw_answer, str) and raw_answer.strip():
                    reason = raw_answer
            if not isinstance(reason, str) or not reason.strip():
                self._json(400, {"ok": False, "error": "missing reason"})
                return
            if not isinstance(raw_gate, str) or not raw_gate.strip():
                self._json(400, {"ok": False, "error": "missing gate"})
                return
            if not isinstance(raw_decision, str) or not raw_decision.strip():
                self._json(400, {"ok": False, "error": "missing decision"})
                return
            if not isinstance(raw_answer, str) or not raw_answer.strip():
                raw_answer = reason
            gate, decision, answer = raw_gate.strip(), raw_decision.strip(), raw_answer.strip()
        else:
            if action not in ("start", "stop", "update", "restart-dashboard", "create-issue",
                              "set-budget", "set-pool-parallel-tasks", "set-gateway-optimizer",
                              "run-scheduled-task", "set-priority", "reopen"):
                if not isinstance(reason, str) or not reason.strip():
                    self._json(400, {"ok": False, "error": "missing reason"})
                    return
        if action == "create-issue":
            raw_title, raw_description = payload.get("title"), payload.get("description")
            if not isinstance(raw_title, str) or not raw_title.strip():
                self._json(400, {"ok": False, "error": "missing title"})
                return
            if not isinstance(raw_description, str) or not raw_description.strip():
                self._json(400, {"ok": False, "error": "missing description"})
                return
            issue_title, issue_description = raw_title.strip(), raw_description.strip()
        if action == "set-pool-parallel-tasks":
            raw_pool, raw_tasks = payload.get("pool"), payload.get("parallel_tasks")
            if not isinstance(raw_pool, str) or not raw_pool.strip():
                self._json(400, {"ok": False, "error": "missing pool"})
                return
            if not isinstance(raw_tasks, (str, int)) or isinstance(raw_tasks, bool):
                self._json(400, {"ok": False, "error": "missing parallel_tasks"})
                return
            pool, parallel_tasks = raw_pool.strip(), raw_tasks
        if action == "set-gateway-optimizer":
            raw_optimizer = payload.get("gateway_optimizer")
            if not isinstance(raw_optimizer, str) or not raw_optimizer.strip():
                self._json(400, {"ok": False, "error": "missing gateway_optimizer"})
                return
            optimizer = raw_optimizer.strip()
        scheduled_task = ""
        if action == "run-scheduled-task":
            raw_schedule = payload.get("schedule")
            if not isinstance(raw_schedule, str) or not raw_schedule.strip():
                self._json(400, {"ok": False, "error": "missing schedule"})
                return
            scheduled_task = raw_schedule.strip()
        reason_text = reason.strip() if isinstance(reason, str) else ""

        if action in ("guidance", "retrospective", "set-priority", "reopen"):
            raw_item = payload.get("item")
            if not isinstance(raw_item, str) or not raw_item.strip():
                self._json(400, {"ok": False, "error": "missing item"})
                return
            item = raw_item.strip()
        if action == "set-priority":
            raw_priority = payload.get("priority")
            if isinstance(raw_priority, bool) or raw_priority is None or not str(raw_priority).strip():
                self._json(400, {"ok": False, "error": "missing priority"})
                return
            priority = raw_priority
        if action == "guidance":
            raw_text = payload.get("text")
            guidance_text = (raw_text.strip() if isinstance(raw_text, str) and raw_text.strip()
                             else reason_text)
        if action == "retrospective":
            raw_human = payload.get("human")
            human = raw_human.strip() if isinstance(raw_human, str) else ""

        control = server.control
        if control is None:
            self._json(503, {"ok": False, "error": "control unavailable"})
            return
        try:
            if action == "start":
                state = control.start(reason_text)
            elif action == "stop":
                state = control.stop(reason_text)
            elif action == "update":
                state = control.update(reason_text)
            elif action == "restart-dashboard":
                state = {"state": "restarting"}
            elif action == "pause":
                state = control.pause(reason_text)
            elif action == "resume":
                state = control.resume(reason_text, actor)
            elif action == "restart":
                state = control.restart(reason_text)
            elif action == "decide":
                state = control.decide(gate, decision, actor, answer)
            elif action == "guidance":
                state = control.guidance(item, guidance_text, actor)
            elif action == "set-priority":
                state = control.set_priority(item, priority, actor)
            elif action == "reopen":
                state = control.reopen(item, reason_text, actor)
            elif action == "create-issue":
                state = control.create_issue(issue_title, issue_description, actor)
            elif action == "set-budget":
                state = control.set_budget(payload.get("budget"), actor)
            elif action == "set-pool-parallel-tasks":
                state = control.set_pool_parallel_tasks(pool, parallel_tasks, actor)
            elif action == "set-gateway-optimizer":
                state = control.set_gateway_optimizer(optimizer, actor)
            elif action == "run-scheduled-task":
                state = control.run_scheduled_task(scheduled_task, actor)
            else:
                state = control.retrospective(item, reason_text, human, actor)
        except (Refused, ValueError, KeyError) as exc:
            self._json(400, {"ok": False, "action": action, "error": str(exc)})
            return
        except Exception as exc:
            self._json(500, {"ok": False, "action": action, "error": str(exc) or type(exc).__name__})
            return
        if form_mode:
            self._reply(303, "text/html; charset=utf-8", b"",
                        headers={"Location": self._redirect_target()})
        else:
            self._json(200, {"ok": True, "action": action, "state": state})
        if action in ("update", "restart-dashboard") and hasattr(server, "request_restart"):
            server.request_restart()

    def _handle_agent(self, path: str) -> None:
        server = cast(_DashboardServer, self.server)
        if not self._origin_allowed():
            self._json(403, {"ok": False, "error": "origin not allowed"})
            return
        if not self._control_token_ok(server):
            self._json(403, {"ok": False, "error": "control token mismatch"})
            return
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._json(415, {"ok": False, "error": "Content-Type must be application/json"})
            return
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            self._json(400, {"ok": False, "error": "invalid content length"})
            return
        if not 0 < size <= 65536:
            self._json(400, {"ok": False, "error": "invalid request size"})
            return
        try:
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._json(400, {"ok": False, "error": "invalid JSON body"})
            return
        if not isinstance(payload, Mapping):
            self._json(400, {"ok": False, "error": "request body must be a JSON object"})
            return
        agent = server.agent
        if agent is None:
            self._json(503, {"ok": False, "error": "agent unavailable"})
            return
        try:
            if path == "/api/agent/context":
                context = payload.get("context", payload)
                data = agent.update_context(context)
                self._json(200, {"ok": True, "context": data})
            elif path == "/api/agent/message":
                data = agent.send(payload.get("text"))
                self._json(200, data)
            elif path == "/api/agent/reset":
                data = agent.reset()
                self._json(200, {"ok": True, "state": data})
            else:
                confirm_raw = payload.get("confirm", True)
                data = agent.confirm(str(payload.get("id") or ""), confirm_raw is not False)
                self._json(200 if data.get("ok") else 400, data)
        except (Refused, ValueError, KeyError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - bridge failures stay visible as JSON
            self._json(500, {"ok": False, "error": str(exc) or type(exc).__name__})

    def _stream_agent(self, agent: Any) -> None:
        subscriber = agent.subscribe()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.wfile.write(self._sse("state", agent.state()))
            self.wfile.flush()
            while True:
                try:
                    event = subscriber.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                if event.get("type") == "closed":
                    break
                self.wfile.write(self._sse(str(event.get("type") or "message"), event.get("data")))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            agent.unsubscribe(subscriber)
            self.close_connection = True

    @staticmethod
    def _sse(kind: str, data: Any) -> bytes:
        payload = json.dumps(data, sort_keys=True, default=str)
        return f"event: {kind}\ndata: {payload}\n\n".encode("utf-8")

    def _reply(self, status: int, content_type: str, body: bytes,
               headers: Mapping[str, str] | None = None) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A viewer navigating away or refreshing routinely drops the socket
            # mid-response; that is not a server fault worth a traceback.
            self.close_connection = True

    def _json(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        self._reply(status, "application/json; charset=utf-8", body)

    def log_message(self, *args: Any) -> None:
        """Stay quiet; the CLI prints the one URL a reader needs."""


class _DashboardServer(http_server.ThreadingHTTPServer):
    """Threading server carrying the snapshot provider, control surface and transcript root.

    Each connection gets its own thread, so one slow or idle viewer cannot
    block the others. The read handler stays read-only; control calls invoke the
    injected control surface, which owns every delegated state change.
    """

    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]]
    state_dir: Path | str | None
    control: Any
    agent: Any
    csrf_token: str

    def __init__(
        self,
        address: tuple[str, int],
        snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
        state_dir: Path | str | None,
        *,
        control: Any = None,
        agent: Any = None,
        csrf_token: str | None = None,
        restart: Callable[[], None] | None = None,
        item_detail: Callable[[str], Mapping[str, Any] | None] | None = None,
    ) -> None:
        self.snapshot = snapshot
        self.state_dir = state_dir
        self.control = control
        self.agent = agent
        self.csrf_token = csrf_token or secrets.token_urlsafe(32)
        self.restart_callback = restart
        self.item_detail = item_detail
        self._restarting = False
        self._restart_lock = threading.Lock()
        super().__init__(address, _DashboardHandler)

    def request_restart(self) -> bool:
        """Stop serving after the reply flushes so serve() can re-exec this dashboard."""
        if self.restart_callback is None:
            return False
        with self._restart_lock:
            if self._restarting:
                return True
            self._restarting = True

        def stop_soon() -> None:
            timer = threading.Timer(0.4, self.shutdown)
            timer.daemon = True
            timer.start()

        stop_soon()
        return True

    def server_close(self) -> None:
        agent = getattr(self, "agent", None)
        if agent is not None:
            try:
                agent.stop()
            except Exception:
                pass
        super().server_close()


def make_server(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
    *,
    control: Any = None,
    agent: Any = None,
    csrf_token: str | None = None,
    restart: Callable[[], None] | None = None,
    item_detail: Callable[[str], Mapping[str, Any] | None] | None = None,
) -> _DashboardServer:
    """Bind the dashboard to a free loopback port; return the idle server.

    ``snapshot`` may be a mapping or a zero-argument provider callable; a
    provider is invoked per request so the pages rebuild current state while
    the server itself remains stateless. ``control`` is the delegated action
    surface for ``POST /api/control``; ``agent`` is the sidebar bridge; the
    per-process token is embedded in pages and required on write calls. There
    is no host argument on purpose: the dashboard exposes ledger and
    transcript data, so it must never listen on anything but the loopback
    address, and a caller cannot widen that.
    """
    return _DashboardServer(("127.0.0.1",0), snapshot, state_dir, control=control,
                            agent=agent, csrf_token=csrf_token, restart=restart,
                            item_detail=item_detail)


def serve(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
    port: int = 0,
    *,
    control: Any = None,
    agent: Any = None,
    csrf_token: str | None = None,
    state_path: Path | str | None = None,
    restart: Callable[[], None] | None = None,
    item_detail: Callable[[str], Mapping[str, Any] | None] | None = None,
) -> None:
    """Print the dashboard URL and serve until Ctrl-C.

    ``snapshot`` may be a mapping or a per-request provider callable. An
    explicit port chooses the port and nothing else: the bind address stays
    the loopback one make_server uses, so a chosen port cannot widen what the
    dashboard exposes. The CLI passes the stable default port; zero keeps the
    ephemeral bind for direct callers/tests. When ``state_path`` is supplied,
    the serving process records its pid/port/url there for ``sofa status`` and
    removes it on clean exit.
    """
    extra = (control is not None or agent is not None or csrf_token is not None or restart is not None
             or item_detail is not None)
    if port == 0:
        server = (
            make_server(snapshot, state_dir, control=control, agent=agent, csrf_token=csrf_token,
                        restart=restart, item_detail=item_detail)
            if extra else make_server(snapshot, state_dir)
        )
    else:
        server = (
            _DashboardServer(("127.0.0.1", port), snapshot, state_dir,
                             control=control, agent=agent, csrf_token=csrf_token, restart=restart,
                             item_detail=item_detail)
            if extra else _DashboardServer(("127.0.0.1", port), snapshot, state_dir)
        )
    address = server.server_address
    host, port = str(address[0]), int(address[1])
    url = f"http://{host}:{port}/"
    runtime = None
    if state_path is not None:
        from . import dashboard_runtime
        runtime = dashboard_runtime
        runtime.record_start(state_path, pid=os.getpid(), host=host, port=port, url=url)
    print(f"Sofa dashboard: {url} (Ctrl-C stops it)", flush=True)
    try:
        with suppress(KeyboardInterrupt):
            server.serve_forever()
    finally:
        server.server_close()
        if runtime is not None and state_path is not None:
            runtime.record_stop(state_path, os.getpid())
    if restart is not None and getattr(server, "_restarting", False):
        restart()
