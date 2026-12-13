"""Cause-specific step-failure policy.

``decide`` is the pure mapping from a failure's observed inputs to the action a
rerun takes: transient backoff, no-progress model reroute, near-done budget
boost, or wrong-direction park for human review. It is deliberately stateless
and takes no ledger, store or connection handle: the policy is a decision, not
a write, and replaying the same inputs must return the same decision.
"""

from __future__ import annotations

FAILED_WORK_QUEUE = "sofa:q-failed-work"
NEAR_DONE_FRACTION = 0.8

# Step retry delays are either plain seconds or the profile's unit-suffixed
# form validated in src/sofa/profile.py (step `retry.delays`).
_UNIT_SECONDS: dict[str, int] = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def _delay_seconds(value: object) -> int | None:
    """Convert one profile delay value to seconds, or None when unreadable."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        digits, suffix = value[:-1], value[-1:]
        if digits.isdigit() and suffix in _UNIT_SECONDS:
            return int(digits) * _UNIT_SECONDS[suffix]
    return None


def _first_delay(retry: dict[str, object] | None) -> int | None:
    if not isinstance(retry, dict):
        return None
    delays = retry.get("delays")
    if not isinstance(delays, list) or not delays:
        return None
    return _delay_seconds(delays[0])


def _next_model(model_ladder: list[str] | None, attempt: int) -> str | None:
    """The next stronger alias: index ``attempt``, clamped to the ladder end."""
    if not model_ladder:
        return None
    index = min(max(attempt, 0), len(model_ladder) - 1)
    return model_ladder[index]


def _near_done(usage_fraction: float | None) -> bool:
    """True when the run made progress with the usage ceiling near (>= 0.8)."""
    return usage_fraction is not None and usage_fraction >= NEAR_DONE_FRACTION


def _base() -> dict[str, object]:
    return {
        "cause": None,
        "action": None,
        "delay_seconds": None,
        "model_override": None,
        "budget_boost": None,
        "park_reason": None,
        "queue": None,
    }


def decide(
    *,
    error_class: str = "fatal",
    progress: int = 0,
    usage_fraction: float | None = None,
    attempt: int = 1,
    retry: dict[str, object] | None = None,
    model_ladder: list[str] | None = None,
) -> dict[str, object]:
    """Map one step failure to the next action.

    ``retry`` is read but never mutated: the caller's counter and profile
    delays stay exactly as supplied. A transient failure retries after the
    first profile delay, and parks naming the delay when none is readable. A
    non-transient failure with no progress reroutes to
    the next stronger model, or parks naming the missing ladder. A
    non-transient failure with progress boosts budget when the usage ceiling is
    near (``usage_fraction >= 0.8``) and otherwise parks as wrong-direction for
    human review. No branch consults or writes a ledger.
    """
    decision = _base()

    if error_class == "transient":
        delay = _first_delay(retry)
        decision["cause"] = "transient"
        # Fail closed: 'retry' is only executable with a non-negative delay.
        # Returning delay_seconds=None would hand the caller a crash (sleep(None))
        # or an immediate retry against the provider that just rate-limited it,
        # so an unreadable profile delay parks like the missing-ladder branch.
        if delay is None:
            decision["action"] = "park"
            decision["queue"] = FAILED_WORK_QUEUE
            decision["park_reason"] = (
                "transient failure with no readable profile retry delay"
            )
            return decision
        decision["action"] = "retry"
        decision["delay_seconds"] = delay
        return decision

    # Each branch below owns its own condition. The wrong-direction park used to
    # be the fallthrough of the near-done `if`, so no single mutation could flip
    # its guard red without also moving the near-done guard: the c4 mutation
    # proof stayed green. Separate guards give that proof a target.
    if progress and _near_done(usage_fraction):
        decision["cause"] = "near-done"
        decision["action"] = "rerun"
        decision["budget_boost"] = 2
        return decision

    if progress:
        decision["cause"] = "wrong-direction"
        decision["action"] = "park"
        decision["queue"] = FAILED_WORK_QUEUE
        decision["park_reason"] = (
            "progress with budget left: wrong-direction, needs human review"
        )
        return decision

    decision["cause"] = "no-progress"
    override = _next_model(model_ladder, attempt)
    if override is None:
        decision["action"] = "park"
        decision["queue"] = FAILED_WORK_QUEUE
        decision["park_reason"] = "no progress and no model ladder to reroute"
        return decision
    decision["action"] = "rerun"
    decision["model_override"] = override
    return decision
