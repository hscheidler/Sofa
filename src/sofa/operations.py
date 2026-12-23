"""Operations queue preparation: dedupe, grouping, classification and done criteria.

Diagnostic tasks produced by ``diagnostic-coverage`` enter the ``operations`` queue. They are not
implementation-ready as-is: the ``operations-planning`` process runs them through dedupe, grouping by
touched code area, classification for priority and define-done before releasing them to
``ready-for-implementation``. This module holds the queue-specific metadata helpers so planning and
delivery stay the generic machinery.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

QUEUE = "operations"
PROCESS = "operations-planning"
ENTRY_STEP = "dedupe"
STEPS = ("dedupe", "group-operations", "classify", "define-done")
GROUP_LIMIT = 12

_PATH = re.compile(r"(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.(?:py|yaml|yml|md|json|toml|sh|txt|cfg|ini)")
_TOUCHPOINT_REMOVE = ("sofa:step-pending", "sofa:waiting")


def _digest(description: str) -> str:
    return hashlib.sha256((description or "").encode()).hexdigest()


def _meta(item: dict[str, Any]) -> dict[str, Any]:
    metadata = item.setdefault("metadata", {})
    return metadata.setdefault("sofa", {})


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def source_for_task(meta: dict[str, Any], description: str, *, path: str | None = None,
                    revision: str | None = None) -> dict[str, str]:
    """Return a runner-valid source record for an operations task.

    Planning dispatch pins the base revision from ``source.revision`` and checks the description digest
    against ``source.entry_sha256``. A diagnostic task carries its own description as the source entry, so
    neither field can be copied from the parent defect without rewriting them for the task.
    """
    existing = _dict(meta.get("source"))
    chosen_revision = (existing.get("revision") or revision or meta.get("base") or "")
    chosen_path = existing.get("path") or path or "internal"
    return {"path": str(chosen_path), "revision": str(chosen_revision),
            "entry_sha256": _digest(description)}


def enqueue_task(store: Any, task: dict[str, Any], *, parent_path: str | None = None,
                 revision: str | None = None) -> bool:
    """Put one diagnostic task at the entry of the operations planning pipeline.

    Idempotent: an already-enqueued task keeps its source and labels and is left untouched. Existing legacy
    operations tasks have no source record and ``next_step: worktree``; this gives them the pipeline entry
    cursor instead of direct implementation.
    """
    m = _meta(task)
    if m.get("work_class") not in (None, "operations"):
        return False
    description = str(task.get("description") or "")
    labels = list(task.get("labels") or [])
    source = source_for_task(m, description, path=parent_path, revision=revision)
    current_source = _dict(m.get("source"))
    if (m.get("next_step") == ENTRY_STEP and labels
            and f"sofa:q-{QUEUE}" in labels and f"sofa:next-{ENTRY_STEP}" in labels
            and current_source.get("path") == source["path"]
            and current_source.get("revision") == source["revision"]
            and current_source.get("entry_sha256") == source["entry_sha256"]
            and not any(label in labels for label in _TOUCHPOINT_REMOVE)
            and not any(label.startswith("sofa:next-") and label != f"sofa:next-{ENTRY_STEP}"
                        for label in labels)):
        return False
    m["source"] = source
    m["next_step"] = ENTRY_STEP
    remove = [label for label in labels
              if (label.startswith("sofa:next-") and label != f"sofa:next-{ENTRY_STEP}")
              or (label.startswith("sofa:q-") and label != f"sofa:q-{QUEUE}")
              or label in _TOUCHPOINT_REMOVE]
    add = [label for label in (f"sofa:q-{QUEUE}", f"sofa:next-{ENTRY_STEP}") if label not in labels]
    store.update(task["id"], metadata={"sofa": m}, add=add, remove=remove)
    return True


def migrate_operations_queue(store: Any) -> dict[str, Any]:
    """Move existing open operations tasks onto the planning pipeline entry.

    Only open operations task records are changed; closed history and unrelated queues are untouched.
    """
    tasks = store.list(labels=[f"sofa:q-{QUEUE}"], status="open")
    migrated = []
    for task in tasks:
        m = _meta(task)
        if m.get("work_class") != "operations" or task.get("type") not in (None, "task"):
            continue
        parent = m.get("parent")
        parent_path, parent_revision = "internal", ""
        if isinstance(parent, str):
            try:
                parent_item = store.issue(parent)
                parent_meta = _meta(parent_item)
                parent_source = _dict(parent_meta.get("source"))
                parent_path = str(parent_source.get("path") or "internal")
                parent_revision = str(parent_source.get("revision") or parent_meta.get("base") or "")
            except Exception:  # noqa: BLE001 - a missing parent must not stop the queue migration
                pass
        revision = str(m.get("base") or parent_revision or "")
        if enqueue_task(store, task, parent_path=parent_path, revision=revision):
            migrated.append(task["id"])
    return {"scanned": len(tasks), "migrated": len(migrated), "ids": migrated}


def code_areas(meta: dict[str, Any], title: str = "", description: str = "") -> set[str]:
    """Extract normalized repository paths a task's change touches or its criteria verify."""
    texts: list[str] = []
    for touchpoint in meta.get("touchpoints") or []:
        if isinstance(touchpoint, str):
            texts.append(touchpoint)
    for criterion in meta.get("done_criteria") or []:
        if isinstance(criterion, dict):
            for key in ("artifact", "check", "expected"):
                value = criterion.get(key)
                if isinstance(value, str):
                    texts.append(value)
    texts.extend((title or "", description or ""))
    areas: set[str] = set()
    for text in texts:
        for found in _PATH.findall(text):
            areas.add(found.strip(".,:;()[]{}<>\"'"))
    return areas


def _artifacts(meta: dict[str, Any]) -> list[str]:
    return sorted({str(c.get("artifact")) for c in meta.get("done_criteria") or []
                   if isinstance(c, dict) and str(c.get("artifact") or "").strip()})


def group_candidates(store: Any, item: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the bounded open operations tasks most likely to share code area with ``item``."""
    from .planning import _similar

    m = _meta(item)
    current_areas = code_areas(m, str(item.get("title") or ""), str(item.get("description") or ""))
    current_text = f"{item.get('title') or ''} {item.get('description') or ''}"
    current_parent = m.get("parent")
    ranked = []
    for row in store.list(labels=[f"sofa:q-{QUEUE}"], status="open"):
        if row.get("id") == item.get("id") or row.get("assignee"):
            continue
        row_meta = _meta(row)
        labels = set(row.get("labels") or [])
        if row.get("type") not in (None, "task") or row_meta.get("work_class") != "operations":
            continue
        if row_meta.get("next_step") not in STEPS:
            continue
        if labels & {"sofa:waiting", "sofa:on-hold", "sofa:hold"}:
            continue
        areas = code_areas(row_meta, str(row.get("title") or ""), str(row.get("description") or ""))
        shared = sorted(current_areas & areas)
        similarity = _similar(current_text, f"{row.get('title') or ''} {row.get('description') or ''}")
        same_defect = bool(current_parent and row_meta.get("parent") == current_parent)
        if not (shared or same_defect or similarity >= 0.2):
            continue
        ranked.append(((len(shared), int(same_defect), similarity), row, row_meta, areas, shared))
    ranked.sort(key=lambda entry: (-entry[0][0], -entry[0][1], -entry[0][2], entry[1]["id"]))
    candidates = []
    for score, row, row_meta, _areas, shared in ranked[:GROUP_LIMIT]:
        candidates.append({
            "id": row["id"],
            "title": row.get("title") or "",
            "description": str(row.get("description") or "")[:1200],
            "touchpoints": list(row_meta.get("touchpoints") or []),
            "artifacts": _artifacts(row_meta),
            "shared_areas": shared,
            "same_defect": bool(score[1]),
        })
    return candidates


def _unique_criteria(existing: list[Any], incoming: list[Any], prefix: str) -> list[Any]:
    seen = {str(c.get("id")) for c in existing if isinstance(c, dict)}
    merged = list(existing)
    for index, criterion in enumerate(incoming or []):
        if not isinstance(criterion, dict):
            continue
        raw = str(criterion.get("id") or f"c{index + 1}")
        identifier = f"{prefix}-{raw}"
        suffix = 2
        while identifier in seen:
            identifier = f"{prefix}-{raw}-{suffix}"
            suffix += 1
        seen.add(identifier)
        merged.append({**criterion, "id": identifier})
    return merged


def _unique_strings(*groups: Any) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for group in groups:
        values = group if isinstance(group, (list, tuple)) else []
        for value in values:
            if isinstance(value, str) and value.strip() and value not in seen:
                seen.add(value)
                result.append(value)
    return result


def _absorb(store: Any, target_id: str, target_meta: dict[str, Any], source: dict[str, Any]) -> bool:
    """Merge one open operations task's criteria, areas and provenance into ``target_meta``."""
    grouped = list(target_meta.get("grouped_tasks") or [])
    already = {str(entry.get("id")) for entry in grouped if isinstance(entry, dict)}
    if source["id"] in already:
        return False
    source_meta = _meta(source)
    prefix = str(source["id"])[-8:]
    target_meta["done_criteria"] = _unique_criteria(
        list(target_meta.get("done_criteria") or []),
        list(source_meta.get("done_criteria") or []), prefix)
    nested = [entry for entry in source_meta.get("grouped_tasks") or []
              if isinstance(entry, dict) and str(entry.get("id")) not in already]
    target_meta["touchpoints"] = _unique_strings(
        target_meta.get("touchpoints"), source_meta.get("touchpoints"),
        *(entry.get("touchpoints") if isinstance(entry, dict) else [] for entry in nested))
    grouped.append({
        "id": source["id"],
        "title": str(source.get("title") or ""),
        "description": str(source.get("description") or "")[:2000],
        "parent": source_meta.get("parent"),
        "touchpoints": list(source_meta.get("touchpoints") or []),
        "criteria": list(source_meta.get("done_criteria") or []),
        "assessment": source_meta.get("assessment"),
        "base": source_meta.get("base"),
    })
    grouped.extend(dict(entry) for entry in nested)
    target_meta["grouped_tasks"] = grouped
    parent_ids = [source_meta.get("parent")] + [entry.get("parent") for entry in nested]
    for parent in parent_ids:
        if isinstance(parent, str) and parent and parent != target_meta.get("parent"):
            try:
                store.link(target_id, parent, "discovered-from")
            except Exception:  # noqa: BLE001 - a missing historical parent must not block grouping
                pass
    return True


def merge_duplicate(store: Any, original: dict[str, Any], duplicate: dict[str, Any]) -> bool:
    """Merge a duplicate operations task's criteria/provenance into an open pipeline original."""
    if original.get("id") == duplicate.get("id"):
        return False
    labels = set(original.get("labels") or [])
    if original.get("status") != "open" or f"sofa:q-{QUEUE}" not in labels:
        return False
    m = _meta(original)
    if not _absorb(store, original["id"], m, duplicate):
        return False
    store.update(original["id"], metadata={"sofa": m})
    return True


def group_into(store: Any, current: dict[str, Any], m: dict[str, Any], member_id: str,
               evidence: str) -> bool:
    """Fold one still-open operations task into the current task and close it as grouped."""
    if member_id == current.get("id"):
        return False
    try:
        member = store.issue(member_id)
    except Exception:  # noqa: BLE001 - a concurrent grouping may have closed/removed it
        return False
    labels = set(member.get("labels") or [])
    member_meta = _meta(member)
    if (member.get("status") != "open" or f"sofa:q-{QUEUE}" not in labels
            or member.get("assignee") or member_meta.get("work_class") != "operations"):
        return False
    if not _absorb(store, current["id"], m, member):
        return False
    try:
        store.link(member_id, current["id"], "grouped-into")
    except Exception:  # noqa: BLE001 - a link writer fault is surfaced by the metadata merge
        pass
    remove = [label for label in labels
              if label.startswith(("sofa:next-", "sofa:q-")) or label in _TOUCHPOINT_REMOVE]
    try:
        store.update(member_id, metadata={"sofa": {"grouped_into": current["id"]}}, remove=remove)
        store.close(member_id, f"Grouped into {current['id']}: {evidence}")
    except Exception:  # noqa: BLE001 - the current item's merge is retained; projection reports the fault
        return False
    return True


def release_operations_task(store: Any, iid: str, run: str, policy: dict[str, Any]) -> None:
    """Release a planned operations task into ``ready-for-implementation``.

    The diagnostic task keeps its original parent/run identity: ``released_by`` must equal ``origin_run``
    for the delivery validator. Approval required by the final classification opens (or reuses an already
    approved) gate before the task reaches the implementation queue.
    """
    from .decisions import open_decision
    from .planning import cursor_labels, need, persist, plannable

    task = store.issue(iid)
    m = _meta(task)
    assessment = m.get("assessment") or {}
    origin = m.get("origin_run")
    need(plannable(assessment) and isinstance(origin, str) and origin, "invalid operations task release")
    approval = (policy["risk"][assessment["change_risk"]]["human_gate"] == "required"
                or policy["severity"].get(assessment["severity"], {}).get("human_gate") == "required")
    m["released_by"] = origin
    m["approval_required"] = approval
    existing = _dict(m.get("decision"))
    already_approved = (existing.get("state") == "approved" and existing.get("resume") == "worktree")
    remove = [*cursor_labels(task), "sofa:step-pending"]
    if approval and not already_approved:
        open_decision(store, task, run, "Approve " + assessment["change_risk"] + " risk for " + task["title"] +
                      "? Rollback: " + assessment["rollback"], policy, "ready-for-implementation", "worktree")
        m["next_step"] = "human-gate"
        persist(store, task, add=["sofa:waiting"], remove=remove)
        return
    m["next_step"] = "worktree"
    persist(store, task, add=["sofa:q-ready-for-implementation"], remove=[*remove, "sofa:waiting"])
