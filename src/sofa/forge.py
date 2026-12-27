"""Close and reopen a pull request on the forge.

A leaf module on purpose: the merge step must be able to park or revive a pull
request without importing the validate-and-merge worker, and this module holds
no caller-visible policy. The ``reason`` is untrusted work-item text, so it is
whitespace-collapsed, markdown-escaped, clamped and placed inside one fixed
sentence: the fixed sentence adds no host, no URL and no link of its own, and
the reason's own link, image and HTML syntax is escaped to plain characters, so
a reason cannot forge a markdown link in the comment the forge renders. A bare
URL the reason itself carries stays visible text and the forge may autolink it;
this module never claims to delete text the caller wrote.

A refused request is never swallowed: ``gateway.local_json`` raises on a non-2xx
answer, and ``_send`` also checks a returned status, so ``close`` and
``reopen`` surface a forge refusal to the caller instead of reporting success.
"""

import os
import re
from pathlib import Path

from .gateway import local_json
from diwan import Refused

# A longer reason is how a work-item title turns a park into a forge error, so
# the text is cut here rather than at the forge's own limit.
REASON_LIMIT = 500
CLOSE_TEMPLATE = "Sofa closed this pull request without merging. Reason: %s"
# Posted when the caller supplies no reason: the clause is dropped rather than
# substituted empty, so a park comment never ends with a dangling "Reason: ".
CLOSE_BARE = "Sofa closed this pull request without merging."
# The forge renders a comment body as markdown, so the reason's own link, image
# and HTML syntax is escaped to plain characters before it enters the sentence.
_MARKDOWN = re.compile(r"([\\`\[\]<>])")


def _number(number: int) -> int:
    """The pull-request number, validated: an int above zero, never a path segment."""
    if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
        raise ValueError("pull request number must be a positive int: " + repr(number))
    return number


def _reason(reason: str) -> str:
    """Untrusted reason as one clamped line: collapsed, escaped, then cut.

    The clamp runs after the escape so the posted sentence stays inside
    ``REASON_LIMIT`` characters however much markup the reason carried.
    """
    text = " ".join(str(reason or "").split())
    return _MARKDOWN.sub(r"\\\1", text)[:REASON_LIMIT].rstrip()


def is_github(remote) -> bool:
    """Whether a parsed remote points at GitHub's REST API."""
    host = str((remote or {}).get("host") or "").lower()
    return host in ("github.com", "www.github.com", "api.github.com")


def headers(remote, token: str) -> dict:
    """Authentication and media headers for one parsed remote (GitHub or Gitea/Codeberg)."""
    if is_github(remote):
        return {"Authorization": "Bearer " + token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}
    return {"Authorization": "token " + token, "Accept": "application/json"}


def _headers(token: str, api: str = "") -> dict:
    if "api.github.com" in str(api):
        return {"Authorization": "Bearer " + token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}
    return {"Authorization": "token " + token, "Accept": "application/json"}


def _send(api: str, token: str, path: str, body: dict, timeout: int, *, method: str | None = None) -> None:
    """One forge request whose refusal is never swallowed.

    ``local_json`` raises on a non-2xx answer; a returned non-2xx status raises
    ``RuntimeError`` here too, so a transport that answers a refusal instead of
    raising cannot make a park, a reopen or a reason comment look applied. Both
    calls go through here so neither result is discarded unread.
    """
    if method is None:
        result = local_json(api + path, _headers(token, api), body, timeout)
    else:
        result = local_json(api + path, _headers(token, api), body, timeout, method=method)
    status = result[1] if isinstance(result, tuple) and len(result) > 1 else None
    if isinstance(status, int) and not 200 <= status < 300:
        raise RuntimeError("forge refused %s: HTTP %s" % (path, status))


def _state(api: str, token: str, number: int, state: str) -> None:
    """Send one state change to the pull request itself; never to /merge."""
    _send(api, token, "/pulls/%d" % number, {"state": state}, 60, method="PATCH")


def close(api: str, token: str, number: int, reason: str = "") -> None:
    """Close pull request ``number`` and record ``reason`` as a comment on it.

    The state change is sent first by design. If the comment post then fails,
    the failure is raised to the caller, not swallowed, and the pull request is
    already closed without a reason; rerunning ``close`` repairs that by
    re-sending both, accepting a possible duplicate comment when the first post
    landed but its response was lost.
    """
    number = _number(number)
    _state(api, token, number, "closed")
    text = _reason(reason)
    # An empty reason drops the clause: substituting it into the template left
    # "Reason: " dangling at the end of the audit comment this module produces.
    body = CLOSE_TEMPLATE % text if text else CLOSE_BARE
    _send(api, token, "/issues/%d/comments" % number, {"body": body}, 60)


def reopen(api: str, token: str, number: int) -> None:
    """Reopen pull request ``number`` so a parked change stays visible on the forge."""
    number = _number(number)
    _state(api, token, number, "open")


def api_base(remote):
    """The forge API base for a parsed remote, so the URL scheme lives in one module."""
    if is_github(remote):
        return f"https://api.github.com/repos/{remote['owner']}/{remote['repo']}"
    return f"https://{remote['host']}/api/v1/repos/{remote['owner']}/{remote['repo']}"


def pull_list_path(remote, state: str = "open") -> str:
    """List pull requests on either forge with the API's page-size parameter."""
    if is_github(remote):
        return f"/pulls?state={state}&per_page=100"
    return f"/pulls?state={state}&limit=50"


def pull_page_size(remote) -> int:
    return 100 if is_github(remote) else 50


def merge_request(remote, number: int) -> tuple[str, str, dict]:
    """Method, path and payload for merging pull request ``number`` on this forge."""
    if is_github(remote):
        return "PUT", f"/pulls/{number}/merge", {"merge_method": "merge"}
    return "POST", f"/pulls/{number}/merge", {"Do": "merge", "DeleteBranchAfterMerge": True}


def merge_not_mergeable_codes(remote):
    """Refusal statuses that mean the pull request cannot merge as-is (conflict or red checks)."""
    return (405, 409, 423) if is_github(remote) else (405, 423)


def remote(git, repo):
    """The origin remote parsed into host/owner/repo, or None when it does not parse."""
    try:
        url = git(repo, "remote", "get-url", "origin")
    except Refused:
        return None
    match = re.search(r"(?:git@|https?://)([^/:]+)[/:](.+?)(?:\.git)?$", url)
    if not match:
        return None
    parts = match[2].split("/")
    return dict(host=match[1], owner="/".join(parts[:-1]), repo=parts[-1])


def forge_token(op):
    """The forge token from the environment or the operator's private token file."""
    if token := os.environ.get("SOFA_FORGE_TOKEN"):
        return token.strip()
    name = op.get("forge_token_file")
    if not name:
        return None
    path, uid = Path(name), os.getuid() if hasattr(os, "getuid") else None
    info = path.stat()
    if (not path.is_file() or path.is_symlink() or (uid is not None and info.st_uid != uid)
            or info.st_mode & 0o077):
        raise Refused(f"forge token file must be a private regular file you own (mode 600): {path}")
    return path.read_text(encoding="utf-8").strip()
