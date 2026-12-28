"""M3 read projections for the operator dashboard: metrics, alarms, experiments, settings and charts.

Everything here is read-only. The helpers extend the same store/ledger projections the
dashboard already uses and degrade missing optional artifacts (provider budget cache,
quality review state, experiment checkpoints) to explicit empty states rather than failing
a page render.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any, Mapping, Sequence

from . import report

ALARM_SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "trivial": 3}
SETTINGS_KEYS = ("workflow", "models", "skills")


def _field(issue: Any, name: str, default: Any = None) -> Any:
    if isinstance(issue, Mapping):
        return issue.get(name, default)
    return getattr(issue, name, default)


def _metadata(issue: Any) -> Mapping[str, Any]:
    raw = _field(issue, "metadata")
    return raw if isinstance(raw, Mapping) else {}


def _labels(issue: Any) -> list[str]:
    raw = _field(issue, "labels")
    return [str(label) for label in raw] if isinstance(raw, list) else []


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _short(value: Any, limit: int = 220) -> str:
    return " ".join(str(value or "").split())[:limit]


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    if " " in text and "T" not in text:
        text = text.replace(" ", "T", 1)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def collect_alarms(issues: list[Any]) -> dict[str, Any]:
    """Alarm records from the work-item store, with severity counts and silence state."""
    rows: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for issue in issues:
        sofa = _metadata(issue).get("sofa")
        alarm = sofa.get("alarm") if isinstance(sofa, Mapping) else None
        if not isinstance(alarm, Mapping) and "sofa:alarm" not in _labels(issue):
            continue
        alarm = alarm if isinstance(alarm, Mapping) else {}
        severity = str(alarm.get("severity") or "minor")
        silenced = _parse_time(alarm.get("silenced_until"))
        open_state = _field(issue, "status") != "closed"
        state = "open" if open_state else "closed"
        if open_state and silenced and silenced > now:
            state = "silenced"
        rows.append({
            "title": _short(_field(issue, "title"), 160),
            "severity": severity,
            "kind": _short(alarm.get("kind"), 80),
            "key": _short(alarm.get("key"), 120),
            "occurrences": int(alarm.get("occurrences") or 1),
            "first_seen": str(alarm.get("first_seen") or ""),
            "last_seen": str(alarm.get("last_seen") or ""),
            "silenced_until": str(alarm.get("silenced_until") or ""),
            "state": state,
        })
    rows.sort(key=lambda row: (0 if row["state"] == "open" else 1,
                               ALARM_SEVERITY_ORDER.get(row["severity"], 9),
                               row["last_seen"]), reverse=False)
    counts = Counter(row["severity"] for row in rows if row["state"] == "open")
    return {
        "items": rows[:30],
        "open": sum(1 for row in rows if row["state"] == "open"),
        "silenced": sum(1 for row in rows if row["state"] == "silenced"),
        "counts": {name: counts.get(name, 0) for name in ("critical", "major", "minor", "trivial")},
    }


def _experiment_paths(repo: Path) -> list[Path]:
    root = repo / ".sofa"
    paths: list[Path] = []
    direct = root / "experiment.json"
    if direct.is_file():
        paths.append(direct)
    folder = root / "experiments"
    if folder.is_dir():
        for path in sorted(folder.glob("*.json")):
            if path.is_file() and path not in paths:
                paths.append(path)
        for path in sorted(folder.glob("*/checkpoint.json")):
            if path.is_file() and path not in paths:
                paths.append(path)
        for path in sorted(folder.glob("*.checkpoint.json")):
            if path.is_file() and path not in paths:
                paths.append(path)
    return paths


def collect_experiments(repo: Path | str | None) -> list[dict[str, Any]]:
    """Summaries of experiment checkpoints using the shared experiment_report summarizer."""
    if repo is None:
        return []
    repo = Path(repo)
    rows: list[dict[str, Any]] = []
    from .experiment_report import summarize
    for path in _experiment_paths(repo):
        try:
            point = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            rows.append({"name": path.stem, "status": "error", "error": _short(exc),
                         "file": str(path.relative_to(repo))})
            continue
        if not isinstance(point, dict) or "manifest" not in point or "items" not in point:
            continue
        name = path.stem if path.name != "checkpoint.json" else path.parent.name
        try:
            summary = summarize(point)
        except Exception as exc:  # noqa: BLE001 - a damaged checkpoint is an error row, not a dashboard crash
            rows.append({"name": name, "status": "error", "error": _short(exc),
                         "file": str(path.relative_to(repo))})
            continue
        quality = summary.get("quality") or {}
        rows.append({
            "name": name,
            "file": str(path.relative_to(repo)),
            "status": summary.get("status"),
            "kind": summary.get("kind"),
            "stop_reason": summary.get("stop_reason"),
            "started_at": summary.get("started_at"),
            "observed_at": summary.get("observed_at"),
            "elapsed_seconds": summary.get("elapsed_seconds"),
            "offered": summary.get("offered"),
            "accepted_merges": summary.get("accepted_merges"),
            "unfinished": len(summary.get("unfinished") or []),
            "parked": len(summary.get("parked") or {}),
            "usage": summary.get("usage") or {},
            "pool": summary.get("pool") or {},
            "available_pico_usd": summary.get("available_pico_usd"),
            "reserved_pico_usd": summary.get("reserved_pico_usd"),
            "quality": {key: quality.get(key) for key in
                        ("reviewed_rounds", "rejected_rounds", "started_tasks", "corrected_tasks",
                         "accepted_denominator", "recorded_defects", "recorded_reverts",
                         "fewer_than_two_merges", "interpretation")},
            "error": "",
        })
    rows.sort(key=lambda row: (0 if row.get("status") == "running" else 1,
                               str(row.get("observed_at") or "")), reverse=False)
    return rows[:20]


def _git_remote(repo: Path | str | None) -> str:
    """The checkout's origin remote URL, from .git/config, normalized for display."""
    if repo is None:
        return ""
    try:
        text = (Path(repo) / ".git" / "config").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""
    in_origin = False
    url = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_origin = line.lower() == '[remote "origin"]'
            continue
        if in_origin and line.startswith("url") and "=" in line:
            url = line.split("=", 1)[1].strip()
            break
    if not url:
        return ""
    if url.startswith("git@") and ":" in url:
        host, path = url[4:].split(":", 1)
        url = f"https://{host}/{path}"
    elif url.startswith("ssh://git@"):
        url = "https://" + url[len("ssh://git@"):]
    return url[:-4] if url.endswith(".git") else url


def _gateway_catalog() -> dict[str, tuple[Any, Any, Any, str]]:
    """Alias to (billing provider, input rate, output rate, upstream model) from the catalog."""
    from .project_config import gateway_catalog
    return gateway_catalog()


def display_model(
    model: Any,
    catalog: Mapping[str, tuple[Any, Any, Any, str]] | None = None,
) -> str:
    """Return the configured upstream model name for a model id.

    Current model ids are canonical provider model names. The gateway catalog can
    still resolve a legacy recorded id when present; an unknown or retired model is
    left unchanged so it renders literally.
    """
    from .project_config import display_model as resolve_display_model
    if catalog is None:
        catalog = _gateway_catalog()
    return resolve_display_model(model, catalog)


def _model_pool_rows(repo: Path | str | None,
                     config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Registry pools with their configured member and cost, for the read-only Settings page."""
    from . import model_pools
    from .project_config import registry_document, state_dir
    try:
        doc = registry_document()
        table = model_pools.pools(doc)
    except Exception:
        return []
    overrides: dict[str, str] = {}
    models = config.get("models") if isinstance(config, Mapping) else None
    if isinstance(models, Mapping):
        declared = models.get("pools")
        if isinstance(declared, Mapping):
            for name, members in declared.items():
                if (isinstance(name, str) and isinstance(members, list) and members
                        and isinstance(members[0], str)):
                    overrides[name] = members[0]
        for role, key in (("planner", "planner"), ("implementation", "planner"),
                          ("verification", "verifier")):
            value = models.get(key)
            if isinstance(value, str) and value:
                overrides.setdefault(role, value)
        for key in ("classifier_model", "classifier"):
            value = models.get(key)
            if isinstance(value, str) and value:
                overrides.setdefault("classification", value)
                break
    if repo is not None:
        try:
            binding = _read_json(state_dir(Path(repo)) / "operator.json")
        except Exception:
            binding = None
        if isinstance(binding, Mapping):
            pools = binding.get("pools")
            if isinstance(pools, Mapping):
                for name, members in pools.items():
                    if (isinstance(name, str) and isinstance(members, list) and members
                            and isinstance(members[0], str)):
                        overrides.setdefault(name, members[0])
            for role, key in (("planner", "model"), ("implementation", "model"),
                              ("verification", "verifier_model"),
                              ("classification", "classifier_model")):
                value = binding.get(key)
                if isinstance(value, str) and value:
                    overrides.setdefault(role, value)
    catalog = _gateway_catalog()
    try:
        from .project_config import route_parallel_caps
        route_caps = route_parallel_caps()
    except Exception:
        route_caps = {}
    from . import pool_settings
    rows: list[dict[str, Any]] = []
    for name, members in table.items():
        chosen = overrides.get(name)
        if not isinstance(chosen, str) or chosen not in members:
            chosen = str(members[0])
        try:
            record = model_pools.resolve(doc, name, chosen)
        except Exception:
            continue
        if record.get("kind") == "hosted":
            route = f"{record.get('provider')}/{record.get('upstream')}"
        else:
            route = str(record.get("upstream") or record.get("model") or chosen)
        display_model = str(record.get("upstream") or record.get("model") or chosen)
        input_rate, output_rate = record.get("input_rate"), record.get("output_rate")
        catalog_provider, catalog_input, catalog_output, catalog_model = catalog.get(
            chosen, (None, None, None, ""))
        if catalog_model:
            display_model = catalog_model
        if name == model_pools.ASSISTANT_POOL and os.environ.get("SOFA_DASHBOARD_AGENT_MODEL"):
            route = os.environ["SOFA_DASHBOARD_AGENT_MODEL"]
            display_model = route.split("/", 1)[1] if "/" in route else route
        provider = catalog_provider or record.get("provider")
        if input_rate is None:
            input_rate = catalog_input
        if output_rate is None:
            output_rate = catalog_output
        display_members = []
        for member in members:
            info = catalog.get(member)
            display_members.append(str(info[3]) if info is not None and info[3] else str(member))
        max_parallel = route_caps.get(chosen)
        if type(max_parallel) is not int or max_parallel <= 0:
            max_parallel = record.get("max_parallel_requests")
        if type(max_parallel) is not int or max_parallel <= 0:
            max_parallel = 1
        parallel_tasks = (pool_settings.configured_tasks(repo, name, max_parallel)
                          if repo is not None else pool_settings.default_tasks(repo, name, max_parallel))
        rows.append({
            "pool": name,
            "model": chosen,
            "display_model": display_model,
            "route": route,
            "provider": provider,
            "upstream": record.get("upstream"),
            "members": display_members,
            "max_parallel_requests": max_parallel,
            "parallel_tasks": parallel_tasks,
            "parallel_tasks_editable": pool_settings.editable(name),
            "input_usd_per_million": input_rate * 1e6 if isinstance(input_rate, (int, float))
            and not isinstance(input_rate, bool) else None,
            "output_usd_per_million": output_rate * 1e6 if isinstance(output_rate, (int, float))
            and not isinstance(output_rate, bool) else None,
        })
    return rows


def _model_provider_kinds() -> dict[str, str]:
    from . import model_pools
    from .project_config import registry_document
    try:
        providers = model_pools.providers(registry_document())
    except Exception:
        return {}
    return {str(name): str(settings.get("kind") or "")
            for name, settings in providers.items() if isinstance(settings, Mapping)}


def _collect_settings(repo: Path | str | None, project: Any, ledger_path: Any,
                      logs: Any) -> dict[str, Any]:
    config: dict[str, Any] = {}
    if repo is not None:
        raw = _read_json(Path(repo) / ".sofa" / "project.json")
        if isinstance(raw, Mapping):
            config = {key: raw[key] for key in SETTINGS_KEYS if key in raw}
    budget = None
    if repo is not None:
        try:
            from .provider_budget import cached
            budget = cached(Path(repo))
        except Exception:
            budget = None
    from . import gateway_optimizer
    return {
        "project_config": config,
        "paths": {"ledger": str(ledger_path), "logs": str(logs), "repo": str(repo or ""),
                  "git_remote": _git_remote(repo)},
        "gateway_optimizer": gateway_optimizer.current(repo),
        "provider_budget": budget,
        "model_pools": _model_pool_rows(repo, config),
        "model_providers": _model_provider_kinds(),
    }


def _quality_summary(repo: Path | str | None) -> dict[str, Any]:
    if repo is None:
        return {}
    state = _read_json(Path(repo) / ".sofa" / "quality" / "review-state.json")
    if not isinstance(state, Mapping):
        return {}
    raw_daily = state.get("daily")
    daily = raw_daily if isinstance(raw_daily, Mapping) else {}
    raw_last = daily.get("last_run")
    last = raw_last if isinstance(raw_last, Mapping) else {}
    raw_completed = daily.get("completed")
    completed = raw_completed if isinstance(raw_completed, Mapping) else {}
    return {
        "completed": len(completed),
        "last_component": last.get("component"),
        "last_at": last.get("at"),
        "last_status": last.get("status"),
        "filed": len(last.get("filed") or []),
        "reused": len(last.get("reused") or []),
        "leads": last.get("leads", 0),
    }


def _display_zone(name):
    """Return the requested IANA zone, or UTC when it is absent or invalid."""
    try:
        return ZoneInfo(str(name)) if name else timezone.utc
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return timezone.utc


def _intake_series(items: list[dict[str, Any]], timezone_name: str = "UTC") -> dict[str, Any]:
    """Daily intake counts for the last seven local days, split by queue and by work type."""
    from datetime import timedelta
    zone = _display_zone(timezone_name)
    now = datetime.now(zone)
    days = [(now - timedelta(days=6 - offset)).strftime("%Y-%m-%d") for offset in range(7)]
    index = {day: idx for idx, day in enumerate(days)}
    queues: dict[str, list[int]] = {}
    types: dict[str, list[int]] = {}
    for row in items:
        created = _parse_time(row.get("created_at"))
        if created is None:
            continue
        day = created.astimezone(zone).strftime("%Y-%m-%d")
        if day not in index:
            continue
        pos = index[day]
        queue = str(row.get("queue") or "default")
        kind = str(row.get("type") or "unknown")
        queues.setdefault(queue, [0] * 7)[pos] += 1
        types.setdefault(kind, [0] * 7)[pos] += 1
    return {"days": days, "queues": {key: queues[key] for key in sorted(queues)},
            "types": {key: types[key] for key in sorted(types)}}


def _item_ages(issues: list[Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    ages: list[float] = []
    for issue in issues:
        if _field(issue, "status") == "closed":
            continue
        created = _parse_time(_field(issue, "created_at"))
        if created is not None:
            ages.append(max(0.0, (now - created).total_seconds() / 86400.0))
    if not ages:
        return {"open_count": 0, "avg_age_days": None, "max_age_days": None}
    return {"open_count": len(ages), "avg_age_days": round(sum(ages) / len(ages), 1),
            "max_age_days": round(max(ages), 1)}


PRIORITY_LABELS = {
    "0": "0-urgent",
    "1": "1-high",
    "2": "2-normal",
    "3": "3-low",
    "4": "4-backlog",
}
PRIORITY_RANKS = {int(key): label for key, label in PRIORITY_LABELS.items()}


def priority_key(value: Any) -> str:
    """The numeric prefix of a priority value or label, or the stripped raw value."""
    raw = str(value or "").strip()
    prefix = raw.split("-", 1)[0]
    return prefix if prefix in PRIORITY_LABELS else raw


def priority_label(value: Any) -> str:
    """Canonical display label: ``0-urgent`` through ``4-backlog``; unknown stays literal."""
    raw = str(value or "").strip()
    key = priority_key(raw)
    if key in PRIORITY_LABELS:
        return PRIORITY_LABELS[key]
    return raw or "unassigned"


def priority_rank(value: Any) -> int:
    """Numeric sort rank for a raw priority or display label; unknown values sort last."""
    key = priority_key(value)
    try:
        return int(key)
    except (TypeError, ValueError):
        return 10**9


def _priority_label(row: Mapping[str, Any]) -> str:
    return priority_label(row.get("priority"))


def _runtime_alarm_rows(ledger: Mapping[str, Any], health: Mapping[str, Any],
                        pool: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Alarms visible from current runtime health and the active ledger pause.

    Historical ledger alarm events are not open alarms: once the pause clears they disappear
    instead of keeping the Alarms widget red forever.
    """
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    paused = str((pool or {}).get("paused") or "") if isinstance(pool, Mapping) else ""
    if paused:
        matching_at = ""
        for event in ledger.get("events") or []:
            if isinstance(event, Mapping) and str(event.get("kind") or "") == "alarm":
                detail = str(event.get("detail") or "")
                if detail and (detail in paused or paused in detail):
                    matching_at = str(event.get("at") or "")
                    break
        title = _short(paused, 180)
        rows.append({
            "title": title,
            "severity": "major",
            "kind": "provider_budget" if "budget" in paused.lower() else "provider_configuration",
            "key": "ledger-pause",
            "occurrences": 1,
            "first_seen": matching_at,
            "last_seen": matching_at,
            "silenced_until": "",
            "state": "open",
        })
        seen.add(("ledger", title))
    for name, check in health.items():
        if not isinstance(check, Mapping) or check.get("ok") is not False:
            continue
        key = ("health", str(name))
        if key in seen:
            continue
        seen.add(key)
        if str(name) == "interrupted_or_failed":
            raw_items: Any = check.get("items")
            items = ([item for item in raw_items if isinstance(item, Mapping)]
                     if isinstance(raw_items, Sequence) and not isinstance(raw_items, (str, bytes)) else [])
            if not items:
                items = [{"id": str(i), "title": str(i), "reason": ""}
                         for i in (check.get("issues") or []) if i]
            if items:
                details = []
                for item in items[:3]:
                    label = str(item.get("title") or item.get("id") or "item")
                    ident = str(item.get("id") or "")
                    reason = str(item.get("reason") or "")
                    entry = f"{label} [{ident}]" if ident and ident != label else label
                    details.append(entry + (f": {reason}" if reason else ""))
                if len(items) > 3:
                    details.append(f"and {len(items) - 3} more")
                rows.append({
                    "title": f"{len(items)} item(s) held for inspection after repeated failures",
                    "description": "These items stopped retrying and need inspection: " + "; ".join(details),
                    "severity": "major", "kind": "health", "key": str(name), "occurrences": len(items),
                    "first_seen": "", "last_seen": "", "silenced_until": "", "state": "open",
                })
                continue
        detail = _short(check.get("error") or check.get("note") or name, 240)
        rows.append({
            "title": f"{name}: {detail}" if detail else str(name),
            "description": _short(check.get("error") or check.get("note") or "", 600),
            "severity": "major",
            "kind": "health",
            "key": str(name),
            "occurrences": 1,
            "first_seen": "",
            "last_seen": "",
            "silenced_until": "",
            "state": "open",
        })
    return rows


def _rate_equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return False
    try:
        a, b = float(left), float(right)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= max(abs(a), abs(b), 1e-18) * 1e-9


def build_extras(
    *,
    issues: list[Any],
    items: list[dict[str, Any]],
    ledger_path: Any,
    repo: Path | str | None,
    project: Any,
    logs: Any,
    ledger_figures: Mapping[str, Any],
    health: Mapping[str, Any] | None = None,
    timezone_name: str = "UTC",
) -> dict[str, Any]:
    """Build the M3 snapshot sections from one issues list and one bounded ledger read."""
    ledger = report.ledger_dashboard(ledger_path, timezone_name=timezone_name)
    titles = {str(row.get("id")): str(row.get("title") or "") for row in items if row.get("id")}
    steps = [{**row, "title": row.get("step") or ""} for row in ledger.get("steps") or []]
    cost_items = [{**row, "title": titles.get(str(row.get("item")), "(untitled)")}
                  for row in ledger.get("items") or []]
    priorities = Counter(_priority_label(row) for row in items)
    types = Counter(str(row.get("type") or "unknown") for row in items)
    statuses = Counter(str(row.get("status") or "unknown") for row in items)
    queues = Counter(str(row.get("queue") or "default") for row in items)
    step_counts = Counter(str(row.get("step") or "none") for row in items)
    pool = ledger.get("pool")
    budget = None
    if repo is not None:
        try:
            from .provider_budget import cached
            budget = cached(Path(repo))
        except Exception:
            budget = None
    remaining = None
    if isinstance(budget, Mapping) and budget.get("remaining_usd") is not None:
        remaining = float(budget["remaining_usd"])
    elif isinstance(pool, Mapping) and pool.get("hard_usd") is not None:
        remaining = max(0.0, float(pool["hard_usd"]) - float(ledger_figures.get("spend") or 0.0))
    burn = float(ledger.get("burn_per_day") or 0.0)
    forecast = {
        "burn_per_day": round(burn, 4),
        "remaining_usd": remaining,
        "runway_days": round(remaining / burn, 1) if remaining is not None and burn > 0 else None,
        "source": "provider" if isinstance(budget, Mapping) and budget.get("remaining_usd") is not None
                  else "ledger",
    }
    series = ledger.get("series") or []
    active_days = [day for day in series if day.get("runs") or day.get("cost_usd")]
    throughput = (sum(d.get("done", 0) for d in active_days) / max(1, len(active_days))
                  if active_days else 0.0)
    ordered_priorities = {PRIORITY_RANKS[rank]: priorities.get(PRIORITY_RANKS[rank], 0)
                          for rank in sorted(PRIORITY_RANKS)
                          if priorities.get(PRIORITY_RANKS[rank])}
    for label, count in sorted(priorities.items()):
        if label not in ordered_priorities:
            ordered_priorities[label] = count
    metrics = {
        "priorities": ordered_priorities,
        "types": dict(types),
        "statuses": dict(statuses),
        "queues": dict(queues),
        "steps": dict(step_counts),
        "waiting": sum(1 for row in items if row.get("waiting")),
        "in_progress": statuses.get("in_progress", 0),
        "ages": _item_ages(issues),
        "throughput_per_day": round(throughput, 1),
        "waste": {"failed": int(ledger_figures.get("failed") or 0),
                  "retries": int(ledger_figures.get("retries") or 0)},
        "spend_per_closed": (float(ledger_figures.get("spend") or 0.0) /
                             int(ledger_figures.get("done") or 1)),
    }
    catalog = _gateway_catalog()
    try:
        from .project_config import model_history
        history = model_history()
    except Exception:
        history = {}
    local_ids: set[str] = set()
    try:
        from . import model_pools
        from .project_config import registry_document
        local_ids = set(model_pools.local_ids(registry_document()))
    except Exception:
        local_ids = set()
    hosted_provider = str(budget.get("provider") or "openrouter") if isinstance(budget, Mapping) else "openrouter"
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for row in ledger.get("providers") or []:
        if not isinstance(row, Mapping):
            continue
        item = dict(row)
        raw_provider = str(item.get("provider") or "")
        raw_model = str(item.get("model") or "")
        # Resolve a retargeted shared id through its recorded route history (matched by the settled
        # route rates) when available; the historical row keeps the model that actually served it,
        # where an alias like `strata` is a provider/gateway id rather than a model name. Otherwise
        # preserve the settled model id instead of rewriting it to the alias's current upstream model,
        # so retired-model spend remains visible. Billing provider still comes from the catalog so old
        # gateway-local rows are labelled by the provider that billed them.
        provider = model = None
        entries = history.get(raw_model) or []
        input_rate = item.get("input_usd_per_token")
        output_rate = item.get("output_usd_per_token")
        has_rates = input_rate is not None and output_rate is not None
        if entries:
            if len(entries) == 1 and isinstance(entries[0], Mapping):
                provider = str(entries[0].get("provider") or "")
                model = str(entries[0].get("upstream") or "")
            else:
                for entry in entries:
                    if (has_rates and isinstance(entry, Mapping)
                            and _rate_equal(entry.get("input_rate"), input_rate)
                            and _rate_equal(entry.get("output_rate"), output_rate)):
                        provider, model = str(entry.get("provider") or ""), str(entry.get("upstream") or "")
                        break
            if provider is None and not has_rates:
                # The legacy aggregate row carries no per-route rates: zero cost is the unmetered
                # local entry; positive cost picks the metered hosted entry of the shared id.
                zero_cost = float(item.get("cost_usd") or 0) == 0
                for entry in entries:
                    if not isinstance(entry, Mapping):
                        continue
                    local = entry.get("provider") == raw_provider and entry.get("input_rate") == 0
                    if local == zero_cost:
                        provider, model = str(entry.get("provider") or ""), str(entry.get("upstream") or "")
                        break
        if provider is None or model is None:
            info = catalog.get(raw_model)
            if info is not None:
                provider = info[0] or raw_provider
            elif raw_provider == "strata" and "/" in raw_model and raw_model not in local_ids:
                provider = hosted_provider
            else:
                provider = raw_provider
            model = raw_model
        key = (str(provider), str(model))
        target = merged.get(key)
        if target is None:
            merged[key] = {**item, "provider": key[0], "model": key[1]}
        else:
            for field in ("requests", "tokens"):
                target[field] = int(target.get(field) or 0) + int(item.get(field) or 0)
            target["cost_usd"] = float(target.get("cost_usd") or 0) + float(item.get("cost_usd") or 0)
            if "pico_usd" in target or "pico_usd" in item:
                target["pico_usd"] = int(target.get("pico_usd") or 0) + int(item.get("pico_usd") or 0)
    for row in merged.values():
        row.pop("input_usd_per_token", None)
        row.pop("output_usd_per_token", None)
    providers = sorted(merged.values(), key=lambda row: (-float(row.get("cost_usd") or 0),
                                                         str(row.get("provider") or ""),
                                                         str(row.get("model") or "")))
    alarms = collect_alarms(issues)
    existing = {(str(row.get("kind") or ""), str(row.get("key") or "")) for row in alarms["items"]}
    extra = [row for row in _runtime_alarm_rows(ledger, health or {}, pool)
             if (str(row.get("kind") or ""), str(row.get("key") or "")) not in existing]
    if extra:
        rows = [*alarms.get("items", []), *extra]
        rows.sort(key=lambda row: (0 if row["state"] == "open" else 1,
                                   ALARM_SEVERITY_ORDER.get(row["severity"], 9),
                                   row["last_seen"]), reverse=False)
        counts = Counter(row["severity"] for row in rows if row["state"] == "open")
        alarms = {"items": rows[:30],
                  "open": sum(1 for row in rows if row["state"] == "open"),
                  "silenced": sum(1 for row in rows if row["state"] == "silenced"),
                  "counts": {name: counts.get(name, 0) for name in
                             ("critical", "major", "minor", "trivial")}}
    settings = _collect_settings(repo, project, ledger_path, logs)
    try:
        from .project_config import load_workflow
        from .profile import declared_profile_name, load_profile
        from .triggers import scheduled_task_rows
        if repo is not None:
            _cfg, template, _shared = load_workflow(repo)
            profile, _versions = load_profile(name=declared_profile_name(template))
            settings["scheduled_tasks"] = scheduled_task_rows(profile, issues)
    except Exception:
        settings.setdefault("scheduled_tasks", [])
    settings["budgets"] = {"pool": pool, "provider": budget, "forecast": forecast}
    settings["providers"] = providers
    return {
        "series": series,
        "events": ledger.get("events") or [],
        "ledger_steps": steps,
        "ledger_items": cost_items,
        "cost_by_provider": providers,
        "budget": {"provider": budget, "pool": pool, "forecast": forecast},
        "alarms": alarms,
        "experiments": collect_experiments(repo),
        "settings": settings,
        "metrics": metrics,
        "quality": _quality_summary(repo),
        "intake_series": _intake_series(items, timezone_name),
    }
