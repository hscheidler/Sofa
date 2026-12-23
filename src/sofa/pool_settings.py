"""Per-model-pool Sofa parallelism: defaults, operator overrides and safe persistence."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import model_pools

FIXED_PARALLEL_TASKS = {model_pools.ASSISTANT_POOL: 1}
OVERRIDE_KEY = "pool_parallel_tasks"


def _private_file(repo: Path | str) -> Path:
    from .project_config import state_dir
    return state_dir(Path(repo)) / "operator.json"


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def binding(repo: Path | str) -> dict[str, Any]:
    try:
        return _read_json(_private_file(repo))
    except Exception:
        return {}


def overrides(repo: Path | str) -> dict[str, int]:
    raw = binding(repo).get(OVERRIDE_KEY)
    if not isinstance(raw, Mapping):
        return {}
    result: dict[str, int] = {}
    for name, value in raw.items():
        if isinstance(name, str) and name and type(value) is int and value > 0:
            result[name] = value
    return result


def editable(pool: str) -> bool:
    return pool not in FIXED_PARALLEL_TASKS


def _profile_limits(repo: Path | str | None) -> tuple[int, int]:
    if repo is None:
        return 1, 1
    try:
        from .profile import declared_profile_name, load_profile
        from .project_config import load_workflow
        _, template, _ = load_workflow(Path(repo))
        name = declared_profile_name(template if isinstance(template, Mapping) else {})
        if not name:
            return 1, 1
        profile, _versions = load_profile(name=name)
        limits = profile["scheduling"]["concurrency"]
        return max(1, int(limits["per_project"])), max(1, int(limits.get("classifier", 1)))
    except Exception:
        return 1, 1


def selected_member(repo: Path | str, pool: str, doc: dict[str, Any] | None = None) -> str | None:
    try:
        if doc is None:
            from .project_config import registry_document
            doc = registry_document()
        members = model_pools.pools(doc)[pool]
    except Exception:
        return None
    chosen = None
    config = _read_json(Path(repo) / ".sofa" / "project.json")
    models = config.get("models") if isinstance(config, Mapping) else None
    if isinstance(models, Mapping):
        declared = models.get("pools")
        if isinstance(declared, Mapping) and isinstance(declared.get(pool), list) and declared[pool]:
            chosen = declared[pool][0]
        else:
            key = {"implementation": "planner", "verification": "verifier"}.get(pool)
            if pool == "planner":
                key = "planner"
            if key and isinstance(models.get(key), str):
                chosen = models.get(key)
            elif pool == "classification":
                chosen = models.get("classifier_model") or models.get("classifier")
    op = binding(repo)
    pools = op.get("pools") if isinstance(op, Mapping) else None
    if isinstance(pools, Mapping) and isinstance(pools.get(pool), list) and pools[pool]:
        chosen = pools[pool][0]
    else:
        key = {"implementation": "model", "planner": "model", "verification": "verifier_model",
               "classification": "classifier_model"}.get(pool)
        if key and isinstance(op.get(key), str):
            chosen = op.get(key)
    return chosen if isinstance(chosen, str) and chosen in members else str(members[0])


def provider_max_parallel(repo: Path | str, pool: str, chosen: str | None = None) -> int:
    try:
        from .project_config import registry_document
        doc = registry_document()
        member = chosen or selected_member(repo, pool, doc)
        record = model_pools.resolve(doc, pool, member)
        try:
            from .project_config import route_parallel_caps
            caps = route_parallel_caps()
        except Exception:
            caps = {}
        cap = caps.get(member)
        if type(cap) is not int or cap <= 0:
            cap = record.get("max_parallel_requests")
        if type(cap) is not int or cap <= 0:
            cap = 1
        return cap
    except Exception:
        return 1


def default_tasks(repo: Path | str | None, pool: str, max_parallel: int | None = None) -> int:
    if pool in FIXED_PARALLEL_TASKS:
        return FIXED_PARALLEL_TASKS[pool]
    delivery, classifier = _profile_limits(repo)
    value = classifier if pool == "classification" else delivery
    if max_parallel is not None and max_parallel > 0:
        value = min(value, max_parallel)
    return max(1, int(value))


def configured_tasks(repo: Path | str | None, pool: str, max_parallel: int | None = None) -> int:
    if pool in FIXED_PARALLEL_TASKS:
        return FIXED_PARALLEL_TASKS[pool]
    if repo is not None:
        value = overrides(repo).get(pool)
        if value is not None:
            return value
    return default_tasks(repo, pool, max_parallel)


def set_parallel_tasks(repo: Path | str, pool: str, tasks: Any) -> dict[str, Any]:
    from .project_config import registry_document, write_json
    if not isinstance(pool, str) or not pool.strip():
        raise ValueError("pool is required")
    pool = pool.strip()
    doc = registry_document()
    if pool not in model_pools.pools(doc):
        raise ValueError("unknown model pool: " + pool)
    if pool in FIXED_PARALLEL_TASKS:
        raise ValueError(f"{pool} pool is fixed at {FIXED_PARALLEL_TASKS[pool]} parallel task")
    if isinstance(tasks, str):
        stripped = tasks.strip()
        if not stripped.isdecimal():
            raise ValueError("parallel tasks must be a positive integer")
        value = int(stripped)
    elif type(tasks) is int:
        value = tasks
    else:
        raise ValueError("parallel tasks must be a positive integer")
    if value <= 0:
        raise ValueError("parallel tasks must be a positive integer")
    maximum = provider_max_parallel(repo, pool)
    if value > maximum:
        raise ValueError(f"parallel tasks for {pool} cannot exceed provider limit {maximum}")
    path = _private_file(repo)
    if path.is_symlink():
        raise ValueError(f"refusing linked configuration: {path}")
    data = _read_json(path)
    raw = data.get(OVERRIDE_KEY)
    table = dict(raw) if isinstance(raw, Mapping) else {}
    table[pool] = value
    data[OVERRIDE_KEY] = table
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_json(path, data, mode=0o600)
    return {"pool": pool, "parallel_tasks": value}


def apply_route_caps(repo: Path | str, caps: Mapping[str, int]) -> dict[str, int]:
    """Apply explicit pool-task caps to their selected model aliases, never above provider caps."""
    result = {str(k): int(v) for k, v in caps.items()}
    for pool, tasks in overrides(repo).items():
        if not editable(pool):
            continue
        member = selected_member(repo, pool)
        if member and member in result:
            result[member] = min(result[member], tasks)
    return result


def classifier_override(repo: Path | str) -> int | None:
    value = overrides(repo).get("classification")
    return value if isinstance(value, int) and value > 0 else None
