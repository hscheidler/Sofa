"""Model-pool registry seam: the one place a pool member becomes a route.

Why this seam exists: the ledger and planner-timing.json already hold model ids
chosen before the routing data was centralised. Deriving provider, endpoint and
upstream model in one module lets config/models/models.yaml change the routing
without rewriting those recorded strings, and makes the derivation checkable
without a gateway or a network.

`load` only parses. Every other entry point validates first, so a bad registry
fails once with the document named, not at the first metered request.
"""

from __future__ import annotations

import pathlib
from collections.abc import Mapping
from typing import Any

import yaml

REGISTRY = "config/models/models.yaml"
REQUIRED_POOLS = ("classification", "decision", "implementation", "verification")
_NUMERIC_KEYS = (
    "input_rate",
    "output_rate",
    "max_price",
    "max_parallel_requests",
    "context_tokens",
)

Document = dict[str, Any]
Entry = dict[str, Any]


def _refused(problem: str) -> ValueError:
    """Name the registry document in every refusal: it is the file to fix."""
    return ValueError(f"{REGISTRY}: {problem}")


def load(path: str | pathlib.Path) -> Document:
    """Parse the registry document at `path`. Validation is `validate`."""
    registry = pathlib.Path(path)
    try:
        text = registry.read_text(encoding="utf-8")
    except OSError as exc:
        raise _refused(f"cannot read registry: {exc}") from exc
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise _refused("registry document must be a mapping")
    return data


def _check_numbers(model_id: str, settings: Mapping[str, Any]) -> None:
    """A rate that is present must be a number; a bool is not a number here."""
    for key in _NUMERIC_KEYS:
        value = settings.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _refused(f"model {model_id} has a non-numeric {key}: {value!r}")


def validate(doc: Document) -> None:
    """Refuse a document that would route a pool member to a missing provider."""
    pools = doc.get("pools")
    models = doc.get("models")
    providers_table = doc.get("providers")
    if not isinstance(pools, dict):
        raise _refused("`pools` must be a mapping of pool name to members")
    if not isinstance(models, dict):
        raise _refused("`models` must be a mapping of model id to settings")
    if not isinstance(providers_table, dict):
        raise _refused("`providers` must be a mapping of provider name to settings")
    missing = [name for name in REQUIRED_POOLS if name not in pools]
    if missing:
        raise _refused(f"missing pools: {', '.join(missing)}")
    for pool in REQUIRED_POOLS:
        members = pools[pool]
        if not isinstance(members, list) or not members:
            raise _refused(f"pool {pool} must be a non-empty list of model ids")
        for member in members:
            if member not in models:
                raise _refused(f"pool {pool} names undeclared model {member}")
    for model_id, settings in models.items():
        if not isinstance(settings, dict):
            raise _refused(f"model {model_id} must be a mapping")
        provider = settings.get("provider")
        if provider not in providers_table:
            raise _refused(f"model {model_id} names unknown provider {provider!r}")
        upstream_model = settings.get("upstream")
        if not isinstance(upstream_model, str) or not upstream_model:
            raise _refused(f"model {model_id} needs a non-empty `upstream`")
        _check_numbers(model_id, settings)


def providers(doc: Document) -> dict[str, Entry]:
    """Provider name to its declared settings (kind, base_url, key_ref)."""
    validate(doc)
    return {name: dict(settings) for name, settings in doc["providers"].items()}


def local_ids(doc: Document) -> list[str]:
    """Model ids served by a local provider, in registry order."""
    local = {
        name
        for name, settings in providers(doc).items()
        if settings.get("kind") == "local"
    }
    return [
        model_id
        for model_id, settings in doc["models"].items()
        if settings.get("provider") in local
    ]


def upstream(doc: Document) -> dict[str, str]:
    """Model id to the upstream model name the provider itself serves."""
    validate(doc)
    return {
        model_id: settings["upstream"]
        for model_id, settings in doc["models"].items()
    }


def resolve(doc: Document, pool: str, member: str | None = None) -> Entry:
    """Route one pool member (default: the first) to its provider and model."""
    validate(doc)
    pools = doc["pools"]
    if pool not in pools:
        raise _refused(f"unknown pool {pool!r}")
    members = pools[pool]
    chosen = members[0] if member is None else member
    if chosen not in members:
        raise _refused(f"pool {pool} has no member {chosen!r}")
    model = doc["models"][chosen]
    provider = doc["providers"][model["provider"]]
    return {
        "model": chosen,
        "provider": model["provider"],
        "kind": provider.get("kind"),
        "base": provider.get("base_url"),
        "key_ref": provider.get("key_ref"),
        "upstream": model["upstream"],
        "input_rate": model.get("input_rate"),
        "output_rate": model.get("output_rate"),
        "max_price": model.get("max_price"),
        "max_parallel_requests": model.get("max_parallel_requests"),
        "context_tokens": model.get("context_tokens"),
    }


def litellm_catalog(binding: Mapping[str, Any]) -> Entry:
    """One litellm `model_list` entry for a `resolve` record.

    `model_name` stays the ledger-visible id; a local provider binds no base
    URL, so `api_base` is omitted rather than guessed. The key reference becomes
    an environment name, never a secret written into the catalog.
    """
    params: Entry = {"model": binding["upstream"]}
    if binding.get("base"):
        params["api_base"] = binding["base"]
    key_ref = binding.get("key_ref") or ""
    env_name = key_ref.partition(":")[2]
    if env_name:
        params["api_key"] = f"os.environ/{env_name}"
    return {"model_name": binding["model"], "litellm_params": params}
