"""Pure aggregation of published retrospective blurbs into internal-enhancement findings.

A retrospective is published as one ``*.retro.jsonl`` payload per step run
(``LocalTraces.publish``, src/sofa/project_planner.py). The findings it carries become work
items only if the same input always yields the same items, so this module keeps no clock, no
store handle and no network grant: a finding is keyed by a hash of its normalized text and a
watermark counts occurrences instead of stamping a time. A timestamp in the key would change on
every pass and re-file the same finding forever - that is the failure the key shape prevents.
"""

import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # Isolated script mode (-I) does not prepend the package parent; the scheduled
    # compute workers run this file directly, so expose this checkout's src/.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The blurb fields that name an actionable inefficiency. The blurb's other fields (fit, notes)
# describe the step run itself and are not work items.
FIELDS = ("missing", "wanted", "friction", "cost", "cheaper")
# Every finding this scan emits is internal-enhancement work: it improves the factory, not the
# product a customer uses.
KIND = "internal-enhancements"
# The blurb writes `none` for "I looked and found nothing"; a blank is the same answer.
PLACEHOLDERS = frozenset({"", "none", "n/a", "na", "unknown"})
TITLE_MAX = 120
BODY_MAX = 1000
_WHITESPACE = re.compile(r"\s+")


def normalize(value: object) -> str:
    """One canonical form per blurb text: whitespace collapsed, lowercased.

    The finding key is built from this form, so a re-published retrospective that differs only in
    wrapping or case must not file a second item.
    """
    return _WHITESPACE.sub(" ", "" if value is None else str(value)).strip().lower()


def finding_key(step: str, field: str, text: str) -> str:
    """The dedupe key: a hash of the fixed parts plus the normalized text, and nothing else.

    ``text`` is already normalized. No timestamp, run id or index enters the key: any of those
    would make an unchanged retrospective produce a new finding on the next pass.
    """
    payload = json.dumps(["2a", KIND, step, field, text], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clip(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[:limit]


def _finding(key: str, step: str, field: str, text: str, occurrences: int) -> dict[str, Any]:
    """One bounded finding.

    The blurb text is copied as data into the title and description: it is never executed, never
    formatted into a command and never handed to a shell or a store write.
    """
    description = "Retrospective inefficiency on step %s, field %s (%d occurrence(s) in this scan).\n\n%s" % (
        step, field, occurrences, text)
    return {
        "id": key,
        "kind": KIND,
        "step": step,
        "field": field,
        "title": _clip("%s: %s - %s" % (step, field, text), TITLE_MAX),
        "description": _clip(description, BODY_MAX),
        "occurrences": occurrences,
    }


def scan(retros: Iterable[object], watermarks: Mapping[str, object] | None,
         limit: int) -> dict[str, Any]:
    """Aggregate blurb fields into at most ``limit`` findings, idempotent against ``watermarks``.

    ``retros`` is the retrospective payload's dicts, ``watermarks`` is the mapping a previous scan
    returned (empty on the first pass) and ``limit`` caps the findings one pass may return. Only a
    key whose occurrence count exceeds the recorded watermark is a finding, so replaying an
    unchanged payload returns none and leaves the watermarks as they were. A fresh key gets no
    watermark until it is emitted: when ``limit`` truncates a pass, withheld keys keep their prior
    value and re-emit on a later pass with a larger limit, so a small limit cannot silently lose a
    finding (the flood valve must not become a shredder). A limit that is not a positive integer
    is refused, because ``findings == []`` from a degenerate cap is indistinguishable from
    "nothing new". The call is pure: it reads no store and writes none, so the caller owns filing
    and can retry it.
    """
    counts: dict[str, int] = {}
    detail: dict[str, tuple[str, str, str]] = {}
    for retro in retros:
        if not isinstance(retro, dict):
            continue
        step = normalize(retro.get("step")) or "unknown"
        for field in FIELDS:
            text = normalize(retro.get(field))
            if text in PLACEHOLDERS:
                continue
            key = finding_key(step, field, text)
            counts[key] = counts.get(key, 0) + 1
            detail.setdefault(key, (step, field, text))
    prior: dict[str, int] = {}
    for key, value in (watermarks or {}).items():
        if isinstance(value, int) and not isinstance(value, bool):
            prior[str(key)] = value
    # A degenerate cap used to behave like a successful empty scan while still consuming every
    # counted key: the caller could not tell "nothing new" from "everything swallowed". Refuse it.
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise ValueError("scan limit must be a positive integer")
    fresh = sorted((key for key, count in counts.items() if count > prior.get(key, 0)),
                   key=lambda key: (detail[key][0], detail[key][1], key))
    emitted = fresh[:limit]
    findings = [_finding(key, *detail[key], counts[key]) for key in emitted]
    # Advance a watermark only for a key this pass actually returned. Marking every counted key
    # suppressed the keys the cap truncated: their next count never again exceeded the recorded
    # value, so those findings were unfilable forever. A withheld fresh key stays out of the map
    # (or keeps its lower prior value), which is what makes a replay with a larger cap emit it.
    next_watermarks: dict[str, int] = {key: prior[key] for key in sorted(prior)}
    for key in emitted:
        next_watermarks[key] = counts[key]
    return {"findings": findings, "next_watermarks": next_watermarks}


# ---------------------------------------------------------------------------
# Retrospective memory: hourly scan, weekly review

RETROSPECTIVE_MEMORY_PREFIX = "retrospective-learning--"
RETROSPECTIVE_STATE_DIR = "retrospectives"
RETROSPECTIVE_STATE_FILE = "scan-state.json"
MEMORY_PLACEHOLDERS = frozenset(PLACEHOLDERS | {"unsure"})
MAX_REVIEW_ISSUES = 10
REVIEW_MEMORY_LIMIT = 200


class SelfImprovementError(ValueError):
    """A retrospective scan or review could not be completed."""


def _store(repo):
    from sofa.storage import Store
    return Store(Path(repo))


def _log_dirs(repo):
    repo = Path(repo)
    dirs = [repo / ".sofa" / "logs" / "steps"]
    try:
        from sofa.project_config import state_dir
        state = state_dir(repo)
        dirs.append(state / "steps")
        last = state / "last-logs.json"
        if last.is_file():
            data = json.loads(last.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("step_logs"), str):
                dirs.append(Path(data["step_logs"]))
    except Exception:  # noqa: BLE001 - optional private state lookup must not break the scan
        pass
    unique = []
    seen = set()
    for directory in dirs:
        try:
            resolved = directory.resolve()
        except OSError:
            continue
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            unique.append(resolved)
    return unique


def _retro_records(repo):
    """Yield (record id, path, record) for every valid retrospective line under the step logs."""
    repo = Path(repo)
    records = []
    for directory in _log_dirs(repo):
        for path in sorted(directory.glob("*.retro.jsonl")):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            try:
                label = path.resolve().relative_to(repo.resolve()).as_posix()
            except (OSError, ValueError):
                label = path.name
            for index, line in enumerate(lines):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                ident = hashlib.sha256(
                    (label + "\n" + str(index) + "\n" + line).encode("utf-8")).hexdigest()
                records.append((ident, path, record))
    return records


def _state_path(repo):
    return Path(repo) / ".sofa" / RETROSPECTIVE_STATE_DIR / RETROSPECTIVE_STATE_FILE


def _load_state(repo):
    path = _state_path(repo)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"schema": 1, "seen": []}
    seen = raw.get("seen") if isinstance(raw, dict) else []
    return {"schema": 1, "seen": sorted({str(item) for item in seen
                                          if isinstance(item, str) and item})}


def _save_state(repo, seen):
    from sofa.project_config import write_json
    path = _state_path(repo)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_json(path, {"schema": 1, "seen": sorted(seen)}, mode=0o600)


def _memory_group_key(step, field):
    payload = json.dumps(["2a-memory", KIND, step, field], ensure_ascii=False)
    return RETROSPECTIVE_MEMORY_PREFIX + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _memory_group_payload(step, field, entries):
    ordered = [entries[key] for key in sorted(entries)]
    return json.dumps({"step": step, "field": field, "entries": ordered},
                      ensure_ascii=False, sort_keys=True)


def _entry_from_record(entry, memory_key, *, default_step="unknown", default_field="unknown"):
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
        return None
    count = entry.get("count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        count = 1
    return {
        "id": entry["id"],
        "memory_key": memory_key,
        "step": str(entry.get("step") or default_step),
        "field": str(entry.get("field") or default_field),
        "text": str(entry.get("text") or ""),
        "count": count,
    }


def retrospective_learnings(store):
    """All retrospective learning memories, sorted by descending observed count.

    Memory notes are grouped by ``(step, field)`` so a long history stays a small set of files,
    while each distinct friction keeps its own stable id and occurrence count. The legacy
    single-entry note shape is still parsed.
    """
    if not hasattr(store, "memory_keys"):
        return []
    keys = store.memory_keys()
    entries = []
    for memory_key in keys if isinstance(keys, (list, tuple)) else []:
        name = str(memory_key)
        if not name.startswith(RETROSPECTIVE_MEMORY_PREFIX):
            continue
        note = store.memory(name)
        if not isinstance(note, dict):
            continue
        try:
            data = json.loads(note.get("text") or "")
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        grouped = data.get("entries")
        if isinstance(grouped, list):
            default_step = str(data.get("step") or "unknown")
            default_field = str(data.get("field") or "unknown")
            for item in grouped:
                entry = _entry_from_record(item, name, default_step=default_step,
                                           default_field=default_field)
                if entry is not None:
                    entries.append(entry)
        else:
            entry = _entry_from_record(data, name)
            if entry is not None:
                entries.append(entry)
    return sorted(entries, key=lambda item: (-item["count"], item["step"], item["field"],
                                             item["text"], item["id"]))


def scan_retrospectives(repo, *, now=None):
    """Read new published retrospectives and merge their learnings into project memory.

    A processed record is remembered by its content/file/line digest in a project state
    file, so step logs can be deleted when convenient without losing the accumulated
    memories and without recounting old retrospectives on every hourly scan. Learnings are
    stored in one memory note per (step, field) holding the distinct friction ids/counts, so
    history does not create one memory file per unique sentence.
    """
    repo = Path(repo)
    if not repo.is_dir():
        raise SelfImprovementError(f"not a directory: {repo}")
    state = _load_state(repo)
    seen = set(state["seen"])
    records = _retro_records(repo)
    fresh = [(ident, path, record) for ident, path, record in records if ident not in seen]
    store = _store(repo)
    existing_entries = retrospective_learnings(store)
    existing = {entry["id"]: entry for entry in existing_entries}
    groups: dict[str, dict] = {}
    for entry in existing_entries:
        group_key = entry["memory_key"]
        group = groups.setdefault(group_key, {
            "step": entry["step"], "field": entry["field"], "entries": {},
        })
        group["entries"][entry["id"]] = {
            "id": entry["id"], "text": entry["text"], "count": entry["count"],
        }
    counts: dict[str, int] = {}
    detail: dict[str, tuple[str, str, str]] = {}
    for _ident, _path, retro in fresh:
        step = normalize(retro.get("step")) or "unknown"
        for field in FIELDS:
            text = normalize(retro.get(field))
            if text in MEMORY_PLACEHOLDERS:
                continue
            key = finding_key(step, field, text)
            counts[key] = counts.get(key, 0) + 1
            detail.setdefault(key, (step, field, text))
    updated = 0
    created = 0
    touched: set[str] = set()
    for key in sorted(counts):
        step, field, text = detail[key]
        group_key = _memory_group_key(step, field)
        group = groups.setdefault(group_key, {"step": step, "field": field, "entries": {}})
        old = group["entries"].get(key) or existing.get(key)
        total = (int(old.get("count") or 0) if old else 0) + counts[key]
        group["entries"][key] = {"id": key, "text": text, "count": total}
        groups[group_key] = group
        touched.add(group_key)
        if old:
            updated += 1
        else:
            created += 1
    for group_key in sorted(touched):
        group = groups[group_key]
        store.memory_put(group_key, _memory_group_payload(group["step"], group["field"],
                                                          group["entries"]),
                         source=["retrospective-scan"], links=("process",))
    if fresh:
        seen.update(ident for ident, _path, _record in fresh)
        _save_state(repo, seen)
    return {
        "records": len(records),
        "new_records": len(fresh),
        "learnings": len(counts),
        "created": created,
        "updated": updated,
        "memories": len(existing_entries) + created,
    }


def remove_retrospective_learnings(store, identities):
    """Remove retrospective learning entries by finding id or memory note key."""
    wanted = {str(item) for item in identities if isinstance(item, str) and item}
    if not wanted:
        return 0
    entries = retrospective_learnings(store)
    touched = {entry["memory_key"] for entry in entries
               if entry["id"] in wanted or entry["memory_key"] in wanted}
    if not touched:
        return 0
    remaining: dict[str, dict] = {}
    meta: dict[str, tuple[str, str]] = {}
    removed = 0
    for entry in entries:
        note_key = entry["memory_key"]
        if note_key not in touched:
            continue
        if entry["id"] in wanted or note_key in wanted:
            removed += 1
            continue
        meta.setdefault(note_key, (entry["step"], entry["field"]))
        remaining.setdefault(note_key, {})[entry["id"]] = {
            "id": entry["id"], "text": entry["text"], "count": entry["count"],
        }
    for note_key in sorted(touched):
        entries_left = remaining.get(note_key) or {}
        if entries_left:
            step, field = meta[note_key]
            store.memory_put(note_key, _memory_group_payload(step, field, entries_left),
                             source=["retrospective-scan"], links=("process",))
        elif hasattr(store, "forget_memory"):
            store.forget_memory(note_key)
        else:
            store.memory_delete(note_key)
    return removed


def _skill_text():
    from sofa.profile import ROOT, resource
    path = resource(ROOT, "Process Skill Drafts/review-retrospectives/SKILL.md")
    return path.read_text(encoding="utf-8-sig")


def _parse_model_json(raw, what="model response"):
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        raise SelfImprovementError(f"{what} returned {type(raw).__name__}, expected a JSON object")
    text = raw.strip()
    fenced = re.fullmatch(r"\s*```(?:json)?\s*\n(.*?)\n```\s*", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        value = json.loads(text)
    except ValueError as exc:
        raise SelfImprovementError(f"{what} did not return valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise SelfImprovementError(f"{what} must return a JSON object")
    return value


def _default_model_call(repo):
    """Build a completion callable from the project's approved operator binding."""
    from urllib.error import HTTPError
    from sofa.gateway import local_json
    from sofa.project_config import bound_models, load_workflow, local_file, project_models, read_json, state_dir

    repo = Path(repo)

    def call(prompt):
        cfg, _template, _shared = load_workflow(repo)
        models = project_models(repo, cfg["models"])
        state = state_dir(repo)
        if not (state / "operator.json").is_file():
            raise SelfImprovementError("retrospective review needs an operator model binding; run sofa init first")
        op = read_json(local_file(state, "operator.json"))
        alias = (bound_models(op).get("model") or op.get("model") or models.get("planner"))
        base = op.get("base")
        if not isinstance(alias, str) or not alias or not isinstance(base, str) or not base:
            raise SelfImprovementError("operator model binding names no usable model or gateway base")
        messages = [{"role": "user", "content": prompt}]
        payload = {
            "model": alias,
            "messages": messages,
            "stream": False,
            "max_tokens": int(op.get("output") or 16384),
        }
        from sofa import gateway_optimizer
        extra_body = gateway_optimizer.request_extra_body(
            alias, gateway_optimizer.current(repo), messages)
        if extra_body is not None:
            payload["extra_body"] = extra_body
        if op.get("json_mode"):
            payload["response_format"] = {"type": "json_object"}
        url = base.rstrip("/") + "/chat/completions"
        headers = op.get("gateway_headers") or {}
        timeout = int(op.get("timeout") or 300)
        try:
            data, _ = local_json(url, headers, payload, timeout)
        except HTTPError as exc:
            if exc.code not in (400, 422) or "response_format" not in payload:
                raise SelfImprovementError(f"model call failed: HTTP {exc.code}") from exc
            payload.pop("response_format", None)
            data, _ = local_json(url, headers, payload, timeout)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SelfImprovementError("model response has no assistant content") from exc
        return _parse_model_json(content, "retrospective review model")

    return call


def _repo_revision(repo):
    try:
        from sofa.quality import revision_of
        return revision_of(Path(repo))
    except Exception:  # noqa: BLE001 - optional revision metadata
        return ""


def _open_issue_digest(store, limit=200):
    rows = []
    try:
        issues = store.list(status="open")
    except Exception:  # noqa: BLE001 - a lite store may not list
        return []
    for row in issues or []:
        if not isinstance(row, Mapping) or row.get("type") == "gate":
            continue
        rows.append({
            "id": str(row.get("id") or ""),
            "title": str(row.get("title") or "")[:200],
            "description": str(row.get("description") or row.get("body") or "")[:1000],
            "labels": list(row.get("labels") or []),
        })
    return sorted(rows, key=lambda row: row["id"])[:limit]


def _memory_lines(entries):
    lines = []
    for entry in entries:
        lines.append("- [%s] %s.%s (%d occurrence%s): %s" % (
            entry["id"], entry["step"], entry["field"], entry["count"],
            "" if entry["count"] == 1 else "s", entry["text"]))
    return "\n".join(lines)


def _review_prompt(memories, open_issues):
    return "\n\n".join((
        _skill_text(),
        "Output contract: return one raw JSON object with keys issues (array), remove (array of "
        "retrospective memory ids), and evidence (nonempty text).",
        "Each issue has title, description, work_class (enhancement or refactoring), memory_ids "
        "(nonempty array of supplied retrospective memory ids grouped by this issue), "
        "existing_issue (an id from the supplied open issues, or null) and update (extra information "
        "to append when existing_issue is set; empty otherwise).",
        "Identify the biggest repeated friction across the supplied memories, grouping related "
        "memories into one complete issue. Prefer updating an existing open issue when one already "
        "covers the problem; otherwise propose a new issue. Put any memories that are stale, already "
        "addressed or not worth acting on into remove. Every memory id must appear at most once "
        "across issues and remove. Do not invent memory ids or issue ids.",
        "Retrospective memories (JSON):\n" + json.dumps(memories, ensure_ascii=False, indent=1),
        "Open issues (JSON):\n" + json.dumps(open_issues, ensure_ascii=False, indent=1),
    ))


def _find_existing_issue(store, title, description):
    from sofa.planning import _similar
    try:
        rows = store.list(status="open")
    except Exception:  # noqa: BLE001
        rows = []
    for row in rows or []:
        if not isinstance(row, Mapping) or row.get("type") == "gate":
            continue
        if (_similar(title, row.get("title") or "") >= 0.6
                and _similar(description, row.get("description") or row.get("body") or "") >= 0.6):
            return row
    return None


def _issue_labels_and_meta(work_class, body, revision, memory_ids, evidence):
    if work_class == "refactoring":
        labels = ["sofa:q-refactoring", "sofa:next-classify-indirect", "sofa:step-pending"]
        next_step = "classify-indirect"
    else:
        work_class = "enhancement"
        labels = ["sofa:q-internal-enhancements", "sofa:next-understand-problem", "sofa:step-pending"]
        next_step = "understand-problem"
    metadata = {"sofa": {
        "schema_version": 1,
        "source": {"path": "internal", "revision": revision or "",
                   "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
        "work_class": work_class,
        "next_step": next_step,
        "origin": {"kind": "retrospective-review", "memories": list(memory_ids),
                   "evidence": str(evidence or "")[:1000]},
    }}
    return labels, metadata


def review_retrospectives(repo, *, model_call=None, store=None, now=None):
    """Weekly model review of retrospective memories: file/update issues and remove addressed memories."""
    from sofa.model_values import canonical_enum, WORK_CLASSES
    from sofa.planning import add_occurrence
    repo = Path(repo)
    if not repo.is_dir():
        raise SelfImprovementError(f"not a directory: {repo}")
    store = store if store is not None else _store(repo)
    all_memories = retrospective_learnings(store)
    memories = all_memories[:REVIEW_MEMORY_LIMIT]
    if not memories:
        return {"memories": 0, "issues": [], "removed": 0, "evidence": ""}
    open_issues = _open_issue_digest(store)
    model_call = model_call or _default_model_call(repo)
    raw = _parse_model_json(model_call(_review_prompt(memories, open_issues)),
                           "retrospective review model")
    raw_issues = raw.get("issues")
    if raw_issues is None:
        raw_issues = []
    if not isinstance(raw_issues, list):
        raise SelfImprovementError("retrospective review issues must be an array")
    if len(raw_issues) > MAX_REVIEW_ISSUES:
        raise SelfImprovementError(f"retrospective review returned more than {MAX_REVIEW_ISSUES} issues")
    raw_remove = raw.get("remove", raw.get("remove_memory_ids", []))
    if raw_remove is None:
        raw_remove = []
    if not isinstance(raw_remove, list) or not all(isinstance(item, str) for item in raw_remove):
        raise SelfImprovementError("retrospective review remove must be an array of memory ids")
    known = {entry["id"]: entry for entry in memories}
    consumed = set()
    for ident in raw_remove:
        if ident not in known:
            raise SelfImprovementError("retrospective review names an unknown memory id: " + ident)
        consumed.add(ident)
    evidence = str(raw.get("evidence") or "").strip()
    if not evidence:
        raise SelfImprovementError("retrospective review evidence must be nonempty text")
    revision = _repo_revision(repo)
    results = []
    for item in raw_issues:
        if not isinstance(item, Mapping):
            raise SelfImprovementError("retrospective review issue must be an object")
        title = " ".join(str(item.get("title") or "").split())[:220]
        description = " ".join(str(item.get("description") or "").split())
        if not title or not description:
            raise SelfImprovementError("retrospective review issue needs a title and description")
        raw_ids = item.get("memory_ids", item.get("memories", []))
        if not isinstance(raw_ids, list) or not raw_ids or not all(isinstance(i, str) for i in raw_ids):
            raise SelfImprovementError("retrospective review issue needs nonempty memory_ids")
        ids = list(dict.fromkeys(raw_ids))
        for ident in ids:
            if ident not in known:
                raise SelfImprovementError("retrospective review names an unknown memory id: " + ident)
            if ident in consumed:
                raise SelfImprovementError("retrospective review reuses memory id: " + ident)
        consumed.update(ids)
        work_class = canonical_enum(item.get("work_class") or "enhancement", WORK_CLASSES)
        if work_class not in ("enhancement", "refactoring"):
            work_class = "enhancement"
        grouped = [known[ident] for ident in ids]
        memory_block = _memory_lines(grouped)
        update = " ".join(str(item.get("update") or "").split())
        existing_id = str(item.get("existing_issue") or "").strip()
        target = None
        if existing_id:
            try:
                target = store.issue(existing_id)
            except Exception as exc:  # noqa: BLE001
                raise SelfImprovementError("unknown existing issue: " + existing_id) from exc
            if target.get("status") != "open":
                raise SelfImprovementError("existing issue is not open: " + existing_id)
        else:
            target = _find_existing_issue(store, title, description)
        if target is not None:
            detail = "Retrospective review update:\n\n" + (update or description)
            detail += "\n\nGrouped retrospective memories:\n" + memory_block
            note = detail
            if note.strip() not in str(target.get("notes") or ""):
                add_occurrence(store, target["id"], note)
            results.append({"id": target["id"], "title": target.get("title") or title,
                            "reused": True, "memories": ids})
            continue
        body = description
        if update:
            body += "\n\n" + update
        body += "\n\nGrouped retrospective memories:\n" + memory_block
        body += "\n\nEvidence: " + evidence
        body = body[:8000]
        labels, metadata = _issue_labels_and_meta(work_class, body, revision, ids, evidence)
        saved = store.create(title=title, description=body, issue_type="chore",
                             external_ref="sofa:retrospective-review:" + hashlib.sha256(
                                 json.dumps(sorted(ids), ensure_ascii=False).encode()).hexdigest()[:32],
                             labels=labels, metadata=metadata)
        try:
            stored = store.issue(saved["id"]).get("description") or body
        except Exception:  # noqa: BLE001
            stored = body
        if stored != body:
            metadata["sofa"]["source"]["entry_sha256"] = hashlib.sha256(stored.encode()).hexdigest()
            try:
                store.update(saved["id"], metadata=metadata)
            except Exception:  # noqa: BLE001
                pass
        results.append({"id": saved["id"], "title": title, "reused": False, "memories": ids})
    removed = remove_retrospective_learnings(store, consumed)
    return {"memories": len(memories), "issues": results, "removed": removed, "evidence": evidence}


def fire_due_retrospective_items(store, repo, profile, revision, *, processes=None, now=None):
    """Create due hourly retrospective-scan / weekly retrospective-review run items.

    Schedules are declared in the profile's ``scheduling.retrospectives`` list (kept
    outside the legacy trigger block so existing schedule guards remain untouched).
    """
    from sofa.storage import StoreError
    from sofa.triggers import (TRIGGER_KINDS, TriggersState, fire_key, parse_triggers,
                               pending_scheduled_item)
    from sofa.improvements import utcnow

    repo = Path(repo)
    time_now = float(now if now is not None else utcnow().timestamp())
    declared = [entry for entry in ((profile.get("scheduling") or {}).get("retrospectives") or [])
                if isinstance(entry, dict) and entry.get("kind") in TRIGGER_KINDS]
    parsed, _diagnostics = parse_triggers(declared)
    proc_table = {proc["name"]: proc for proc in profile.get("processes") or []}
    selected = set(processes) if processes is not None else None
    state = TriggersState(repo)
    created = []
    changed = False
    source_path = (profile.get("source") or {}).get("path") or "internal"
    for trigger in parsed:
        if trigger.kind != "interval" or trigger.inert:
            continue
        targets = [name for name in trigger.processes
                   if name in proc_table and (selected is None or name in selected)]
        if not targets:
            continue
        key = fire_key(str(repo.resolve()), trigger, time_now)
        if state.fired(key):
            continue
        fired_item = key
        for process_name in targets:
            proc = proc_table.get(process_name)
            if not proc or not isinstance(proc.get("graph"), str):
                continue
            first = proc["graph"].split("->")[0].strip()
            if not first:
                continue
            item_id = key if len(targets) == 1 else (
                key[:-8] + hashlib.sha256((key + ":" + process_name).encode()).hexdigest()[:8])
            existing = pending_scheduled_item(store, "scheduled-review", process_name)
            if existing is not None:
                fired_item = str(existing.get("id") or fired_item)
                continue
            if isinstance(proc.get("in"), str):
                labels = ["sofa:q-" + proc["in"], "sofa:next-" + first, "sofa:step-pending"]
            else:
                labels = ["sofa:step:" + process_name + "." + first]
            title = ("Scheduled retrospective scan" if process_name == "self-improvement"
                     else "Weekly retrospective review" if process_name == "retrospective-review"
                     else "Scheduled review: " + process_name)
            body = f"Retrospective {process_name} at revision {revision}."
            try:
                store.issue(item_id)
            except (KeyError, StoreError):
                store.create(
                    id=item_id, title=title, description=body, issue_type="chore",
                    external_ref="sofa:trigger-fire:" + item_id, labels=labels,
                    metadata={"sofa": {
                        "schema_version": 1,
                        "work_class": "operations",
                        "source": {"path": source_path, "revision": revision,
                                   "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
                        "next_step": first,
                        "origin": {"kind": "scheduled-review", "process": process_name,
                                   "trigger": trigger.name or trigger.every},
                    }})
                created.append(item_id)
            fired_item = item_id
        state.mark_fired(key, fired_item)
        changed = True
    if changed:
        state.save()
    return created


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = os.environ.get("SOFA_PROJECT_ROOT")
    if not root:
        print("self_improvement.py: SOFA_PROJECT_ROOT is unset", file=sys.stderr)
        return 2
    repo = Path(root)
    try:
        if "--scan" in argv:
            summary = scan_retrospectives(repo)
            print("retrospective scan: %d new record(s), %d learning(s), %d memory note(s)" % (
                summary["new_records"], summary["learnings"], summary["memories"]), flush=True)
            return 0
        if "--review" in argv:
            summary = review_retrospectives(repo)
            print("retrospective review: %d issue(s) touched, %d memory(s) removed" % (
                len(summary["issues"]), summary["removed"]), flush=True)
            return 0
        print("usage: self_improvement.py --scan | --review", file=sys.stderr)
        return 2
    except (SelfImprovementError, OSError, ValueError) as exc:
        print(f"self-improvement failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
