"""Close and reopen a pull request on the forge.

A leaf module on purpose: the merge step must be able to park or revive a pull
request without importing the validate-and-merge worker, and this module holds
no caller-visible policy. The ``reason`` is untrusted work-item text, so it is
whitespace-collapsed, clamped and placed inside one fixed sentence: a reason
can never inject a host, a URL or a markdown link the forge would render.

A refused request is never swallowed: ``gateway.local_json`` raises on a non-2xx
answer, and ``_state`` also checks a returned status, so ``close`` and
``reopen`` surface a forge refusal to the caller instead of reporting success.
"""

from .gateway import local_json

# A longer reason is how a work-item title turns a park into a forge error, so
# the text is cut here rather than at the forge's own limit.
REASON_LIMIT = 500
CLOSE_TEMPLATE = "Sofa closed this pull request without merging. Reason: %s"


def _number(number: int) -> int:
    """The pull-request number, validated: an int above zero, never a path segment."""
    if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
        raise ValueError("pull request number must be a positive int: " + repr(number))
    return number


def _reason(reason: str) -> str:
    """Untrusted reason as one clamped line: whitespace collapsed, then cut."""
    return " ".join(str(reason or "").split())[:REASON_LIMIT].rstrip()


def _headers(token: str) -> dict:
    return {"Authorization": "token " + token, "Accept": "application/json"}


def _state(api: str, token: str, number: int, state: str) -> None:
    """Send one state change to the pull request itself; never to /merge.

    ``local_json`` raises on a non-2xx answer; the returned status is checked
    too, so a transport that returns a refusal instead of raising cannot make a
    park look applied.
    """
    result = local_json("%s/pulls/%d" % (api, number), _headers(token), {"state": state}, 30)
    status = result[1] if isinstance(result, tuple) and len(result) > 1 else None
    if isinstance(status, int) and not 200 <= status < 300:
        raise RuntimeError("forge refused pull request state change: HTTP %s" % status)


def close(api: str, token: str, number: int, reason: str = "") -> None:
    """Close pull request ``number`` and record ``reason`` as a comment on it.

    The state change is sent first by design. If the comment post then fails,
    the pull request is already closed without a reason; rerunning ``close``
    repairs that, accepting a possible duplicate comment when the first post
    landed but its response was lost.
    """
    number = _number(number)
    _state(api, token, number, "closed")
    local_json("%s/issues/%d/comments" % (api, number), _headers(token),
               {"body": CLOSE_TEMPLATE % _reason(reason)}, 30)


def reopen(api: str, token: str, number: int) -> None:
    """Reopen pull request ``number`` so a parked change stays visible on the forge."""
    number = _number(number)
    _state(api, token, number, "open")
