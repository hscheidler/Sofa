"""The OpenRouter provider budget: the credit its key can still spend.

A budget belongs to the provider, not to a project or a model. Every OpenRouter-backed route
(GLM, DeepSeek) draws down one key, and OpenRouter is the only authority on what is left, so
Sofa reads the remaining credit from OpenRouter instead of counting it locally.
"""

import json
import os
import time
import urllib.error
import urllib.request

from diwan import Refused

KEY_URL = "https://openrouter.ai/api/v1/key"
TIMEOUT = 10
# Poll cadence by predicted time-to-exhaustion: a day or more left reads hourly, an hour or less every minute.
MAX_INTERVAL = 3600
MID_INTERVAL = 300
MIN_INTERVAL = 60


def credential(binding):
    """The provider API key from the gateway's private env file."""
    from . import gateway_admin
    return gateway_admin.read_env_file(binding["env_file"])["OPENROUTER_API_KEY"]


def remaining(api_key, *, timeout=TIMEOUT):
    """{"provider", "remaining_usd", "limit_usd", "spend_usd"} for the OpenRouter key.

    `remaining_usd` and `limit_usd` are None when the key sets no credit limit (unmetered).
    """
    request = urllib.request.Request(KEY_URL, headers={"Authorization": "Bearer " + api_key})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8")).get("data") or {}
    except (OSError, ValueError) as exc:
        raise Refused("cannot read the OpenRouter budget: " + type(exc).__name__ + ": " + str(exc)) from exc
    budgets = data.get("budgets") or []
    budget = data.get("effective_budget") or (budgets[0] if budgets else {})
    remaining_usd = budget.get("remaining_usd", data.get("limit_remaining"))
    return {"provider": "openrouter", "remaining_usd": remaining_usd,
            "limit_usd": budget.get("limit_usd", data.get("limit")),
            "spend_usd": budget.get("spend_usd", data.get("usage"))}


def from_gateway(binding=None):
    """Read the provider budget using the key in the machine gateway's env file."""
    from . import gateway_admin
    binding = binding or gateway_admin.load_binding()
    if not binding.get("env_file"):
        raise Refused("the gateway binding carries no env file for the provider key")
    return remaining(credential(binding))


def interval(remaining_usd, previous, *, now):
    """Seconds until the next provider read, from the depletion rate since `previous`.

    Closer to empty means read more often. `previous` is (remaining_usd, read_at) of the last read; a day or
    more left polls hourly, an hour or less every minute, in between every five minutes. With no usable rate
    (first read, no change) poll at the slow end: the local cap and the 402 signal cover the fast end."""
    if previous is None or remaining_usd is None or previous[0] is None:
        return MAX_INTERVAL
    elapsed = now - previous[1]
    spent = previous[0] - remaining_usd
    if elapsed <= 0 or spent <= 0:
        return MAX_INTERVAL
    left = remaining_usd / (spent / elapsed)
    if left > 86400:
        return MAX_INTERVAL
    if left > 3600:
        return MID_INTERVAL
    return MIN_INTERVAL


def cache_path(repo):
    from .project_config import state_dir
    return state_dir(repo) / "provider-budget.json"


def cached(repo):
    """The last budget the controller read, or None. Status and report read this, never the network."""
    try:
        data = json.loads(cache_path(repo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def remember(repo, budget):
    """Record the budget the controller just read, atomically, so a reader never sees a partial file."""
    path = cache_path(repo)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".new")
    temp.write_text(json.dumps({**budget, "at": time.time()}) + "\n", encoding="utf-8")
    os.replace(temp, path)
