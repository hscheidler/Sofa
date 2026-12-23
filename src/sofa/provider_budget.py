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
CREDITS_URL = "https://openrouter.ai/api/v1/credits"
TIMEOUT = 10
# Poll cadence by predicted time-to-exhaustion: a day or more left reads hourly, an hour or less every minute.
MAX_INTERVAL = 3600
MID_INTERVAL = 300
MIN_INTERVAL = 60


def credential(binding):
    """The provider API key from the gateway's private env file."""
    from . import gateway_admin
    return gateway_admin.read_env_file(binding["env_file"])["OPENROUTER_API_KEY"]


def _read(url, api_key, timeout):
    """The `data` mapping from one OpenRouter API response, refusing unreadable answers."""
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + api_key})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise Refused("cannot read the OpenRouter budget: " + type(exc).__name__ + ": " + str(exc)) from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    return data if isinstance(data, dict) else {}


def remaining(api_key, *, timeout=TIMEOUT):
    """{"provider", "remaining_usd", "limit_usd", "spend_usd"} for the OpenRouter key.

    An explicit key or effective budget wins. A key with no credit limit set still has account credits:
    fall back to `/api/v1/credits` so the Budget and remaining columns show the purchased credit and what
    is left. `remaining_usd` and `limit_usd` are None only when neither endpoint reports a limit.
    """
    data = _read(KEY_URL, api_key, timeout)
    budgets = data.get("budgets") if isinstance(data.get("budgets"), list) else []
    effective = data.get("effective_budget")
    budget = effective if isinstance(effective, dict) else (budgets[0] if budgets and isinstance(budgets[0], dict) else {})
    remaining_usd = budget.get("remaining_usd", data.get("limit_remaining"))
    limit_usd = budget.get("limit_usd", data.get("limit"))
    spend_usd = budget.get("spend_usd", data.get("usage"))
    if remaining_usd is None and limit_usd is None:
        credits = _read(CREDITS_URL, api_key, timeout)
        total_credits = credits.get("total_credits")
        total_usage = credits.get("total_usage")
        if isinstance(total_credits, (int, float)) and not isinstance(total_credits, bool):
            limit_usd = total_credits
            if isinstance(total_usage, (int, float)) and not isinstance(total_usage, bool):
                spend_usd = total_usage
                remaining_usd = round(max(0.0, float(total_credits) - float(total_usage)), 12)
            else:
                remaining_usd = float(total_credits)
    return {"provider": "openrouter", "remaining_usd": remaining_usd,
            "limit_usd": limit_usd, "spend_usd": spend_usd}


def from_gateway(binding=None):
    """Read the provider budget using the key in the machine gateway's env file."""
    from . import gateway_admin
    binding = binding or gateway_admin.load_binding()
    if not binding.get("env_file"):
        raise Refused("the gateway binding carries no env file for the provider key")
    return remaining(credential(binding))


def refresh(repo, binding=None):
    """Best-effort startup read: fetch the provider budget and cache it for read-only views.

    Returns the budget mapping, or None when the gateway/key/provider read is unavailable. Startup never
    fails because the provider or its key is temporarily unreachable.
    """
    try:
        budget = from_gateway(binding)
    except (OSError, ValueError, KeyError, Refused):
        return None
    try:
        remember(repo, budget)
    except OSError:
        pass
    return budget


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
