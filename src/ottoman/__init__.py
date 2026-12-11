"""Ottoman: Sofa's issue tracker.

A workflow-agnostic store of issues — attributes, labels, typed links and one opaque
metadata blob — on top of a pluggable adapter. Only the git-plain-files adapter is built
in; a Jira/Sentry/... adapter would map the same API onto its backend. The store knows
nothing about workflows; the Sofa layer interprets the attributes it writes.
"""

from urllib.request import HTTPRedirectHandler

from .ids import new_id
from .model import IssueError, merge_metadata
from .schema import Schema
from .store import Tracker

__all__ = ["Tracker", "Schema", "IssueError", "merge_metadata", "new_id", "_NoRedirect"]


class _NoRedirect(HTTPRedirectHandler):
    """Refuse redirects: a one-turn loopback call must never follow one."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
