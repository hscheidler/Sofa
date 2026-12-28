"""Improvement observations, measured value thresholds, and bounded opportunistic fixes.

Observations discovered during work are cheap file-scoped memory entries, not tracker chores. A periodic
review step reads and consolidates them, removes entries that are stale or promoted, and files ordinary
refactoring intake when the grouped value clears the system's own measured overhead. Classification may park
items in the low-value-candidates queue; a second scheduled review groups related candidates into one item.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from diwan import Refused, encode
from .model_values import RISK_LEVELS, canonical_enum

FILE_PREFIX = "source-file--"
LOW_VALUE_QUEUE = "low-value-candidates"
LOW_VALUE_LABEL = "sofa:q-low-value-candidates"
LOW_VALUE_NEXT = "low-value-candidates"
OBSERVATION_KEYS = ("id", "path", "location", "scenario", "expected", "observed", "evidence",
                    "severity", "source", "revision", "created")
RISK_ORDER = ("low", "medium", "high", "extreme")
MANDATORY_PERSPECTIVES = ("review-behavior", "review-test-evidence")
DRIVE_BY_MAX_LINES = 50
DRIVE_BY_MAX_RATIO = 0.10
DRIVE_BY_MAX_OBSERVATIONS = 2


def utcnow():
    return datetime.now(timezone.utc)


def _now():
    return utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _text(value, field, *, optional=False):
    if value is None and optional:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise Refused("missing improvement " + field)
    return " ".join(value.split())


def _safe_name(path):
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", path.strip())
    if len(cleaned) > 120:
        digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:16]
        cleaned = cleaned[:100].rstrip("._-") + "-" + digest
    return cleaned


def file_memory_key(path):
    """Stable memory key for one source path; the key is a safe single filename component."""
    path = _text(path, "source path").lstrip("./")
    return FILE_PREFIX + _safe_name(path)


def _note_entries(text):
    entries = []
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("id"), str):
            entries.append(value)
    return entries


def _note_text(entries):
    return "\n".join(json.dumps({k: entry.get(k) for k in OBSERVATION_KEYS if entry.get(k) not in (None, "")},
                                sort_keys=True, ensure_ascii=False) for entry in entries)


def _observation(observation, *, path=None, source=(), revision=""):
    if not isinstance(observation, dict):
        raise Refused("improvement observation must be an object")
    result = dict(observation)
    path = _text(path or result.get("path"), "path").lstrip("./")
    location = _text(result.get("location") or path, "location")
    scenario = _text(result.get("scenario") or result.get("observed"), "scenario")
    expected = _text(result.get("expected"), "expected", optional=True)
    observed = _text(result.get("observed"), "observed", optional=True)
    evidence = _text(result.get("evidence"), "evidence", optional=True)
    identity = _text(result.get("id"), "observation id", optional=True)
    if not identity:
        identity = hashlib.sha256(encode([path, location, scenario]).encode()).hexdigest()[:16]
    result.update(id=identity, path=path, location=location, scenario=scenario, expected=expected,
                  observed=observed, evidence=evidence, severity=_text(result.get("severity") or "minor",
                                                                         "severity", optional=True),
                  source=" ".join(str(s) for s in source) if source else str(result.get("source") or ""),
                  revision=str(revision or result.get("revision") or ""), created=_now())
    return result


def file_observations(store, *, path=None, key=None):
    """All structured observations in file-memory notes, optionally for one path/key."""
    if key:
        keys = [key]
    else:
        if not hasattr(store, "memory_keys"):
            return []
        raw = store.memory_keys()
        keys = raw if isinstance(raw, (list, tuple)) else []
    if not hasattr(store, "memory"):
        return []
    found = []
    for name in keys:
        if not str(name).startswith(FILE_PREFIX):
            continue
        note = store.memory(name)
        if not isinstance(note, dict):
            continue
        for entry in _note_entries(note.get("text")):
            entry.setdefault("path", str(name).removeprefix(FILE_PREFIX))
            entry["memory_key"] = name
            if path is None or entry["path"] == path:
                found.append(entry)
    return sorted(found, key=lambda e: (e.get("path", ""), e.get("created", ""), e.get("id", "")))


def record_file_observation(store, path, observation, *, source=(), revision=""):
    """Append one observation to the source file's memory note, deduplicated by id."""
    entry = _observation(observation, path=path, source=source, revision=revision)
    key = file_memory_key(entry["path"])
    note = store.memory(key)
    entries = _note_entries(note.get("text")) if note else []
    if not any(old.get("id") == entry["id"] for old in entries):
        entries.append(entry)
        store.memory_put(key, _note_text(entries), source=list(source), links=())
    return entry


def remove_file_observations(store, memory_key, observation_ids):
    """Remove observations by id from one file-memory note; delete the note when emptied."""
    wanted = {str(i) for i in observation_ids if str(i)}
    note = store.memory(memory_key)
    if note is None:
        return 0
    entries = _note_entries(note.get("text"))
    kept = [entry for entry in entries if entry.get("id") not in wanted]
    removed = len(entries) - len(kept)
    if not removed:
        return 0
    # Keep the file-memory note file even when its last observation is removed: an empty note stays
    # tracked in git so additions/removals of file memory are visible in history.
    store.memory_put(memory_key, _note_text(kept), source=note.get("source") or [],
                     links=note.get("links") or [])
    return removed


def remove_file_observation_ids(store, observation_ids):
    """Remove observation ids across their owning file-memory notes."""
    wanted = {str(i) for i in observation_ids if str(i)}
    if not wanted:
        return 0
    removed = 0
    for entry in file_observations(store):
        if entry.get("id") in wanted:
            removed += remove_file_observations(store, entry["memory_key"], [entry["id"]])
    return removed


def observation_from_finding(finding, task, *, key=None):
    """Shape a review finding as a file observation; None when it cites no source file."""
    location = str((finding or {}).get("location") or "").strip()
    match = re.match(r"([^:\n]+)", location)
    path = match.group(1).strip().lstrip("./") if match else ""
    if not path or path in ("unchanged", "none") or "/" not in path:
        return None
    return _observation({
        "id": key,
        "location": location,
        "scenario": finding.get("scenario") or finding.get("observed") or finding.get("fix"),
        "expected": finding.get("expected"),
        "observed": finding.get("observed"),
        "evidence": finding.get("evidence"),
        "severity": finding.get("severity") or "minor",
        "source": str((task or {}).get("id") or ""),
    }, path=path, source=[str((task or {}).get("id") or "")],
        revision=str(((task or {}).get("metadata") or {}).get("sofa", {}).get("impl", {}).get("base") or ""))


def record_review_finding(store, task, finding, *, key=None):
    """Record an out-of-scope review finding in the cited source file's memory note."""
    entry = observation_from_finding(finding, task, key=key)
    if entry is None:
        return None
    return record_file_observation(store, entry["path"], entry, source=[str(task.get("id") or "")],
                                   revision=entry.get("revision") or "")


def record_diagnostic_gaps(store, item, gaps, *, revision=""):
    """Record unreproducible-defect diagnostic gaps as observations rather than forcing operations tasks."""
    recorded = []
    for gap in gaps or []:
        gap = " ".join(str(gap).split())
        if not gap:
            continue
        paths = re.findall(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+\.(?:py|yaml|yml|md|json|toml|sh)", gap)
        path = paths[0] if paths else "unreproducible-diagnostics"
        entry = record_file_observation(store, path, {
            "location": path,
            "scenario": gap,
            "expected": "the system's own output makes the next occurrence reproducible",
            "observed": "the defect could not be reproduced and named this diagnostic gap",
            "evidence": "diagnostic-coverage observation",
            "severity": "minor",
            "source": str((item or {}).get("id") or ""),
            "revision": revision,
        }, source=[str((item or {}).get("id") or "")], revision=revision)
        recorded.append(entry)
    return recorded


def _median(values):
    values = sorted(values)
    if not values:
        return 0
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2


def overhead_baseline(ledger_path):
    """Measure the current system overhead automatically from the ledger; no configured threshold.

    The snapshot reports median runs, inference requests and settled cost per item that has completed at least
    one run. Classification and scanners use it as the cost floor: when overhead rises the value bar rises with
    it, and when execution becomes cheaper more work clears the bar.
    """
    default = {"basis": "no-ledger-sample", "sample_items": 0, "median_runs": 0,
               "median_requests": 0, "median_cost_usd": 0.0}
    path = Path(ledger_path)
    if not path.is_file():
        return default
    try:
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            runs = con.execute("SELECT item, COUNT(*), SUM(CASE WHEN state='done' THEN 1 ELSE 0 END) "
                               "FROM runs WHERE item IS NOT NULL GROUP BY item").fetchall()
            requests = dict(con.execute("SELECT run, COUNT(*) FROM requests WHERE state<>'not-sent' "
                                        "GROUP BY run").fetchall())
            costs = dict(con.execute("SELECT run, COALESCE(SUM(cost), 0) FROM requests "
                                     "WHERE state='settled' GROUP BY run").fetchall())
            run_items = dict(con.execute("SELECT id, item FROM runs").fetchall())
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return default
    per_item_runs, per_item_reqs, per_item_cost = {}, {}, {}
    for run_id, item in run_items.items():
        per_item_runs[item] = per_item_runs.get(item, 0) + 1
        per_item_reqs[item] = per_item_reqs.get(item, 0) + requests.get(run_id, 0)
        per_item_cost[item] = per_item_cost.get(item, 0) + costs.get(run_id, 0)
    items = [item for item, _count, done in runs if done > 0]
    if not items:
        return default
    return {
        "basis": "ledger-median-completed-item",
        "sample_items": len(items),
        "median_runs": _median(per_item_runs.get(item, 0) for item in items),
        "median_requests": _median(per_item_reqs.get(item, 0) for item in items),
        "median_cost_usd": round(_median(per_item_cost.get(item, 0) / 1e12 for item in items), 6),
    }


def evidence_from_metadata(meta):
    """The normalized internal-defect evidence contract, or None.

    Complete evidence names the failing sensor/command, expected and observed result, and the source location
    at the pinned revision. Internally logged defects carrying it can skip reproduce/bisect/define-done/plan.
    """
    if not isinstance(meta, dict):
        return None
    ev = meta.get("intake_evidence")
    if not isinstance(ev, dict):
        return None
    location = ev.get("location")
    sensor = ev.get("test_ref") or ev.get("command")
    expected = ev.get("expected")
    observed = ev.get("observed")
    revision = ev.get("revision")
    if not all(isinstance(v, str) and v.strip() for v in (location, sensor, expected, observed)):
        return None
    if revision is not None and not (isinstance(revision, str) and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", revision)):
        return None
    return {"location": location.strip(), "sensor": sensor.strip(), "expected": expected.strip(),
            "observed": observed.strip(), "revision": (revision or "").strip().lower(),
            "scenario": str(ev.get("scenario") or "").strip()}


def intake_shortcut(meta, queue, entry_step):
    """Route an internal intake item by its evidence level.

    * complete defect evidence -> classification step, marking metadata fast_track for direct task release;
    * a `trivial` item -> classification step, bypassing the heavier research graph;
    * otherwise the normal entry step.
    """
    meta = meta if isinstance(meta, dict) else {}
    cls = meta.get("work_class")
    classify_step = "classify" if cls in ("defect", "enhancement", None) else "classify-indirect"
    if meta.get("intake_evidence") is not None:
        evidence = evidence_from_metadata(meta)
        if evidence is None:
            raise Refused("invalid intake evidence")
        if cls == "defect":
            meta["fast_track"] = {"kind": "evidence", "evidence": evidence}
            return "internal-defects", "classify"
        if cls == "refactoring":
            # A code-quality review can attach the same complete evidence intake would otherwise
            # reconstruct; classify-indirect then releases one executable task from it.
            meta["fast_track"] = {"kind": "evidence", "evidence": evidence}
            return "refactoring", "classify-indirect"
    if meta.get("trivial") is True:
        meta["fast_track"] = {"kind": "trivial"}
        return queue, classify_step
    return queue, entry_step


def fast_track_criteria(evidence):
    """Turn complete normalized intake evidence into one executable criterion, or None."""
    if isinstance(evidence, dict) and "sensor" in evidence:
        location, sensor = evidence.get("location"), evidence.get("sensor")
        expected, observed = evidence.get("expected"), evidence.get("observed")
        if not all(isinstance(v, str) and v.strip() for v in (location, sensor, expected, observed)):
            return None
        ev = {"location": location.strip(), "sensor": sensor.strip(), "expected": expected.strip(),
              "observed": observed.strip()}
    else:
        ev = evidence_from_metadata({"intake_evidence": evidence})
        if ev is None:
            return None
    artifact = ev["sensor"].split()[0]
    return [{"id": "c1", "kind": "executable", "check": ev["sensor"],
             "expected": ev["expected"] + " (observed: " + ev["observed"] + ")", "artifact": artifact}]


def _risk_rank(risk):
    return RISK_ORDER.index(risk) if risk in RISK_ORDER else len(RISK_ORDER)


def validate_risk_audit(risk_policy, severity_policy, assessment, output):
    """Validate the risk-audit answer and compute the approved review subset.

    The audit may not downgrade below classification. A raised actual risk expands the perspectives to the
    full actual-risk set; a matching/lower risk may select a subset, but it must keep the mandatory behavior and
    test-evidence perspectives and stay inside the policy's allowed perspectives.
    """
    if not isinstance(output, dict):
        raise Refused("risk audit must be an object")
    classified = assessment.get("change_risk") if isinstance(assessment, dict) else None
    actual = canonical_enum(output.get("change_risk"), RISK_LEVELS)
    if actual not in RISK_ORDER:
        raise Refused("risk audit needs change_risk low, medium, high or extreme")
    if classified in RISK_ORDER and _risk_rank(actual) < _risk_rank(classified):
        actual = classified
    raised = _risk_rank(actual) > _risk_rank(classified)
    risk = risk_policy.get(actual) or {}
    severity = severity_policy.get(assessment.get("severity")) or {}
    allowed = list(dict.fromkeys([*risk.get("review_perspectives", []),
                                  *severity.get("review_extra_perspectives", [])]))
    if not allowed:
        allowed = list(MANDATORY_PERSPECTIVES)
    requested = output.get("perspectives")
    if not isinstance(requested, list) or not requested or not all(isinstance(p, str) and p for p in requested):
        raise Refused("risk audit needs a nonempty perspectives list")
    if len(set(requested)) != len(requested) or not set(requested) <= set(allowed):
        raise Refused("risk audit perspectives must be a unique subset of the actual risk perspectives")
    if not set(MANDATORY_PERSPECTIVES) <= set(requested):
        raise Refused("risk audit must keep the mandatory behavior and test-evidence perspectives")
    if raised:
        requested = allowed
    cap = min(int(risk.get("reviewers_max") or 1),
              int(severity.get("reviewers_max") or len(requested)))
    reviewers = output.get("reviewers")
    if reviewers is not None and (type(reviewers) is not int or not 1 <= reviewers <= max(1, cap)):
        raise Refused("risk audit reviewers must be within the risk and severity reviewer cap")
    return {"classified_risk": classified, "change_risk": actual, "raised": raised,
            "perspectives": list(requested), "reviewers": max(1, reviewers if reviewers is not None else cap),
            "rationale": str(output.get("rationale") or ""), "evidence": str(output.get("evidence") or "")}


def review_perspectives_for(policy, assessment, audit=None):
    """Default risk/severity review selection, narrowed by a valid prior risk audit.

    A risk audit that raised the actual risk makes the actual-risk perspective set authoritative; a matching
    or lower audit may only select a policy-valid subset of the classified risk's allowed perspectives.
    """
    assessment = assessment or {}
    classified = assessment.get("change_risk")
    risk_name = classified
    if isinstance(audit, dict) and audit.get("change_risk") in RISK_ORDER:
        if classified not in RISK_ORDER or _risk_rank(audit["change_risk"]) > _risk_rank(classified):
            risk_name = audit["change_risk"]
        elif _risk_rank(audit["change_risk"]) == _risk_rank(classified):
            risk_name = classified
    risk = policy["risk"].get(risk_name, {})
    severity = policy["severity"].get(assessment.get("severity"), {})
    names = list(dict.fromkeys([*risk.get("review_perspectives", []),
                                *severity.get("review_extra_perspectives", [])]))
    if not names:
        names = list(MANDATORY_PERSPECTIVES)
    reviewers = min(risk.get("reviewers_max") or 1, severity.get("reviewers_max") or len(names))
    if isinstance(audit, dict) and audit.get("perspectives"):
        allowed = set(names)
        selected = [p for p in audit["perspectives"] if p in allowed]
        valid = (len(selected) == len(audit["perspectives"])
                 and len(set(selected)) == len(selected)
                 and set(MANDATORY_PERSPECTIVES) <= set(selected))
        if valid:
            names = selected
            if isinstance(audit.get("reviewers"), int):
                reviewers = min(reviewers, max(1, audit["reviewers"]))
    return names, max(1, reviewers)


def drive_by_eligible(observation, touchpoints):
    """Whether an observation is small/related enough to fold into an in-progress task's rework."""
    if not isinstance(observation, dict):
        return False
    path = str(observation.get("path") or "").lstrip("./")
    paths = {str(t).split(":", 1)[0].lstrip("./") for t in (touchpoints or [])}
    if not path or path not in paths:
        return False
    severity = str(observation.get("severity") or "minor").lower()
    if severity in ("major", "critical", "unknown"):
        return False
    if str(observation.get("effort") or "").lower() in ("large", "xl", "l"):
        return False
    estimate = observation.get("lines")
    if type(estimate) is int and estimate > DRIVE_BY_MAX_LINES:
        return False
    return True


def drive_by_candidates(store, touchpoints, *, limit=DRIVE_BY_MAX_OBSERVATIONS):
    """File-memory observations eligible to ride along with the task's current rework, capped."""
    return [entry for entry in file_observations(store)
            if drive_by_eligible(entry, touchpoints)][:max(0, limit)]


def drive_by_within_bounds(edits, touchpoints, base_lines=0, *, observation_count=1):
    """Pure bound check for edits proposed as drive-by fixes alongside the task's own rework."""
    paths = {str(t).split(":", 1)[0].lstrip("./") for t in (touchpoints or [])}
    if observation_count > DRIVE_BY_MAX_OBSERVATIONS:
        return False
    changed = 0
    for edit in edits or []:
        if not isinstance(edit, dict):
            return False
        path = str(edit.get("path") or "").lstrip("./")
        if path not in paths and not (path.startswith("tests/") and not str(edit.get("old") or "")):
            return False
        old = str(edit.get("old") or "")
        new = str(edit.get("new") or "")
        old_lines = old.splitlines() if old else []
        new_lines = new.splitlines() if new else []
        changed += max(len(old_lines), len(new_lines), 1 if (old or new) else 0)
    if type(base_lines) is int and base_lines > 0:
        return changed <= max(DRIVE_BY_MAX_LINES, int(base_lines * DRIVE_BY_MAX_RATIO))
    return changed <= DRIVE_BY_MAX_LINES


def fire_due_reviews(store, repo, profile, revision, *, now=None):
    """Create one trusted intake item for each due interval review process (monthly by default).

    The item is idempotent per interval window through the trigger fire key. It enters the process's own queue
    with its first step already recorded, so the ordinary controller serves it like any other planning step.
    """
    from .storage import StoreError
    from .triggers import TRIGGER_KINDS, TriggersState, fire_key, parse_triggers

    time_now = float(now if now is not None else utcnow().timestamp())
    declared = [entry for entry in ((profile.get("scheduling") or {}).get("triggers") or [])
                if isinstance(entry, dict) and entry.get("kind") in TRIGGER_KINDS]
    parsed, _diagnostics = parse_triggers(declared)
    processes = {proc["name"]: proc for proc in profile.get("processes") or []}
    state = TriggersState(repo)
    created = []
    changed = False
    source_path = (profile.get("source") or {}).get("path") or "internal"
    for trigger in parsed:
        if trigger.kind != "interval" or trigger.inert:
            continue
        key = fire_key(str(Path(repo).resolve()), trigger, time_now)
        if state.fired(key):
            continue
        fired_item = key
        for process_name in trigger.processes:
            proc = processes.get(process_name)
            if not proc or not isinstance(proc.get("in"), str):
                continue
            first = proc["graph"].split("->")[0].strip()
            title = "Scheduled review: " + process_name
            body = ("Periodic review for process %s at revision %s." % (process_name, revision))
            digest = hashlib.sha256(body.encode()).hexdigest()
            item_id = key if len(trigger.processes) == 1 else key[:-8] + hashlib.sha256(
                encode([key, process_name]).encode()).hexdigest()[:8]
            try:
                store.issue(item_id)
                fired_item = item_id
                continue
            except (KeyError, StoreError):
                pass
            store.create(
                id=item_id, title=title, description=body, issue_type="chore",
                external_ref="sofa:trigger-fire:" + item_id,
                labels=["sofa:q-" + proc["in"], "sofa:next-" + first, "sofa:step-pending"],
                metadata={"sofa": {
                    "schema_version": 1,
                    "work_class": "operations",
                    "source": {"path": source_path, "revision": revision, "entry_sha256": digest},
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
