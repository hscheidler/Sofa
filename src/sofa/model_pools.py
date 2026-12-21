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
# Operator-visible pools declared separately from the four workflow-role pools: the protected
# workflow-pool contract pins `doc["pools"]` to REQUIRED_POOLS, while the planner/controller checks
# and the assistant are tool routes and must not become workflow step pools by accident.
PLANNER_POOL = "planner"
ASSISTANT_POOL = "assistant"
# A hosted provider's key_ref is `env:NAME`; NAME becomes litellm's
# `os.environ/NAME` api_key, so the catalog carries an environment name and
# never a secret. A value outside this scheme is refused, not silently unkeyed.
KEY_REF_SCHEME = "env:"
_PROVIDER_KINDS = ("local", "hosted")
_NUMERIC_KEYS = (
    "input_rate",
    "output_rate",
    "max_price",
    "max_parallel_requests",
    "context_tokens",
)

Document = dict[str, Any]
Entry = dict[str, Any]

__all__ = [
    "load",
    "validate",
    "providers",
    "local_ids",
    "upstream",
    "pools",
    "resolve",
    "litellm_catalog",
]


def _refused(problem: str) -> ValueError:
    """Name the registry document in every refusal: it is the file to fix."""
    return ValueError(f"{REGISTRY}: {problem}")


def load(path: str | pathlib.Path) -> Document:
    """Parse the registry document at `path`. Validation is `validate`."""
    registry = pathlib.Path(path)
    try:
        text = registry.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _refused(f"cannot read registry: {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise _refused(f"cannot parse registry: {exc}") from exc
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


def _check_provider(name: str, settings: Any) -> None:
    """A provider entry must be the shape its kind documents.

    A hosted provider is metered, so it carries an endpoint and an `env:NAME`
    key reference; a local provider binds neither. Refusing here keeps a bad
    entry from surfacing as a keyless request at the gateway.
    """
    if not isinstance(settings, dict):
        raise _refused(f"provider {name} must be a mapping")
    kind = settings.get("kind")
    if kind not in _PROVIDER_KINDS:
        raise _refused(f"provider {name} has unknown kind {kind!r}")
    base_url = settings.get("base_url")
    key_ref = settings.get("key_ref")
    if kind == "hosted":
        if not isinstance(base_url, str) or not base_url:
            raise _refused(f"hosted provider {name} needs a non-empty `base_url`")
        if not isinstance(key_ref, str) or not key_ref.startswith(KEY_REF_SCHEME):
            raise _refused(f"hosted provider {name} needs a key_ref of form env:NAME")
        if not key_ref[len(KEY_REF_SCHEME):]:
            raise _refused(f"hosted provider {name} needs a key_ref of form env:NAME")
    else:
        if base_url is not None:
            raise _refused(f"local provider {name} must bind base_url: null")
        if key_ref is not None:
            raise _refused(f"local provider {name} must bind key_ref: null")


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
            if not isinstance(member, str):
                raise _refused(f"pool {pool} has a non-string member {member!r}")
            if member not in models:
                raise _refused(f"pool {pool} names undeclared model {member}")
    for key, label in (("planner_pool", PLANNER_POOL), ("assistant_pool", ASSISTANT_POOL)):
        members = doc.get(key)
        if members is None:
            continue
        if not isinstance(members, list) or not members:
            raise _refused(f"{key} must be a non-empty list of model ids")
        for member in members:
            if not isinstance(member, str):
                raise _refused(f"{key} has a non-string member {member!r}")
            if member not in models:
                raise _refused(f"{key} names undeclared model {member}")
    for name, settings in providers_table.items():
        _check_provider(name, settings)
    for model_id, settings in models.items():
        if not isinstance(settings, dict):
            raise _refused(f"model {model_id} must be a mapping")
        provider = settings.get("provider")
        if not isinstance(provider, str):
            raise _refused(f"model {model_id} needs a string `provider`")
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
    validate(doc)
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


def pools(doc: Document) -> dict[str, list[str]]:
    """All declared pools, including the optional planner and assistant pools, as name to member ids."""
    validate(doc)
    table = {name: list(members) for name, members in doc["pools"].items()}
    planner = doc.get("planner_pool")
    if planner is not None:
        table[PLANNER_POOL] = list(planner)
    assistant = doc.get("assistant_pool")
    if assistant is not None:
        table[ASSISTANT_POOL] = list(assistant)
    return table


def resolve(doc: Document, pool: str, member: str | None = None) -> Entry:
    """Route one pool member (default: the first) to its provider and model."""
    validate(doc)
    pools = doc["pools"]
    planner = doc.get("planner_pool")
    if planner is not None and pool == PLANNER_POOL:
        pools = {**pools, PLANNER_POOL: planner}
    assistant = doc.get("assistant_pool")
    if assistant is not None and pool == ASSISTANT_POOL:
        pools = {**pools, ASSISTANT_POOL: assistant}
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
    URL, so `api_base` is omitted rather than guessed. A `key_ref` of the form
    `env:NAME` becomes litellm's `os.environ/NAME` api_key - an environment name
    the gateway resolves, never a secret written into the catalog. A key_ref
    outside that scheme is refused here as well as in `validate`, so the
    catalog is never built keyless by accident.
    """
    params: Entry = {"model": binding["upstream"]}
    if binding.get("base"):
        params["api_base"] = binding["base"]
    key_ref = binding.get("key_ref")
    if key_ref is not None:
        if not isinstance(key_ref, str) or not key_ref.startswith(KEY_REF_SCHEME):
            raise _refused(f"key_ref {key_ref!r} must have form env:NAME")
        env_name = key_ref[len(KEY_REF_SCHEME):]
        if not env_name:
            raise _refused(f"key_ref {key_ref!r} must have form env:NAME")
        params["api_key"] = f"os.environ/{env_name}"
    return {"model_name": binding["model"], "litellm_params": params}
