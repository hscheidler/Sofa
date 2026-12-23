"""Project-level gateway optimizer: cost vs speed provider selection for OpenRouter.

The setting is stored in ``<project>/.sofa/project.json`` under ``gateway_optimizer``.
OpenRouter provider preferences travel with each gateway request, so one shared machine-level
gateway can honour every project's setting independently.

Only the selected model's catalog offer is routed, and the catalog's existing provider limits
(``allow_fallbacks``, ``max_price`` and any future provider options) are preserved. Cost mode
sorts by price; speed mode uses latency for ordinary prompts and throughput for large contexts.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

OPTIMIZERS = ("speed", "cost")
DEFAULT_OPTIMIZER = "speed"
PROJECT_KEY = "gateway_optimizer"
# Prompt/tool context at or above this estimated token count is "large context": latency stops
# dominating end-to-end time there and provider throughput matters more.
LARGE_CONTEXT_TOKENS = 32768


def normalize(value: Any) -> str:
    """Return a stored optimizer value, or refuse anything except speed and cost."""
    if not isinstance(value, str):
        raise ValueError("gateway optimizer must be speed or cost")
    chosen = value.strip().lower()
    if chosen not in OPTIMIZERS:
        raise ValueError("gateway optimizer must be speed or cost")
    return chosen


def configured(config: Mapping[str, Any] | None) -> str:
    """The validated optimizer from a project.json mapping; absent means the default."""
    if not isinstance(config, Mapping):
        return DEFAULT_OPTIMIZER
    raw = config.get(PROJECT_KEY)
    if raw is None:
        return DEFAULT_OPTIMIZER
    return normalize(raw)


def current(repo: Path | str | None) -> str:
    """Read the optimizer for ``repo``; missing project files keep the default."""
    if repo is None:
        return DEFAULT_OPTIMIZER
    path = Path(repo) / ".sofa" / "project.json"
    try:
        if path.is_symlink() or not path.is_file():
            return DEFAULT_OPTIMIZER
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_OPTIMIZER
    if not isinstance(data, Mapping):
        return DEFAULT_OPTIMIZER
    return configured(data)


def set_optimizer(repo: Path | str, value: Any) -> dict[str, str]:
    """Persist the optimizer in the project's project.json without disturbing its other keys."""
    chosen = normalize(value)
    path = Path(repo) / ".sofa" / "project.json"
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or linked configuration resource: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"project configuration is not readable JSON: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"project configuration must be an object: {path}")
    data[PROJECT_KEY] = chosen
    from .project_config import write_json
    write_json(path, data)
    return {PROJECT_KEY: chosen}


def estimate_context_tokens(messages: list[Any] | None, tools: list[Any] | None = None) -> int:
    """Estimate the input context in tokens through the gateway's one bytes-to-tokens seam."""
    from .gateway import token_estimate
    raw = sum(len(json.dumps(message).encode()) + 64 for message in (messages or [])) + 64
    if tools:
        raw += len(json.dumps(tools).encode()) + 64
    return token_estimate(raw)


def _openrouter_params(alias: str) -> Mapping[str, Any] | None:
    try:
        from .project_config import gateway_rows, model_entry
        rows = gateway_rows()
    except Exception:  # noqa: BLE001 - a missing catalog leaves the request on gateway defaults
        return None
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, Mapping) or row.get("model_name") != alias:
            continue
        params = row.get("litellm_params")
        if not isinstance(params, Mapping):
            return None
        route = params.get("model")
        try:
            provider = model_entry(row)[0]
        except Exception:  # noqa: BLE001 - fall back to the route prefix below
            provider = ""
        if provider != "openrouter" and not (
                isinstance(route, str) and route.startswith("openrouter/")):
            return None
        return params
    return None


def _optimized_provider(base: Mapping[str, Any] | None, optimizer: str,
                        context_tokens: int) -> dict[str, Any]:
    provider = copy.deepcopy(dict(base)) if isinstance(base, Mapping) else {}
    if optimizer == "cost":
        provider.pop("preferred_max_latency", None)
        provider.pop("preferred_min_throughput", None)
        provider["sort"] = "price"
    elif context_tokens >= LARGE_CONTEXT_TOKENS:
        provider["sort"] = "throughput"
    else:
        provider["sort"] = "latency"
    return provider


def provider_preferences(alias: str, optimizer: str, context_tokens: int) -> dict[str, Any] | None:
    """OpenRouter provider preferences for one selected model alias, or None when not OpenRouter."""
    chosen = normalize(optimizer)
    params = _openrouter_params(alias)
    if params is None:
        return None
    extra = params.get("extra_body")
    base = extra.get("provider") if isinstance(extra, Mapping) else None
    return _optimized_provider(base if isinstance(base, Mapping) else None, chosen, context_tokens)


def request_extra_body(alias: str, optimizer: str, messages: list[Any] | None = None,
                       tools: list[Any] | None = None, *, context_tokens: int | None = None
                       ) -> dict[str, Any] | None:
    """The extra_body map to attach to a gateway request for ``alias``, or None when not hosted by OpenRouter."""
    chosen = normalize(optimizer)
    params = _openrouter_params(alias)
    if params is None:
        return None
    extra = params.get("extra_body")
    base_extra = copy.deepcopy(dict(extra)) if isinstance(extra, Mapping) else {}
    base_provider = base_extra.get("provider")
    tokens = (estimate_context_tokens(messages, tools)
              if context_tokens is None else context_tokens)
    base_extra["provider"] = _optimized_provider(
        base_provider if isinstance(base_provider, Mapping) else None, chosen, tokens)
    return base_extra
