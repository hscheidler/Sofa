"""Shared fixtures for the conformance runners.

This module used to be the Beads-client conformance test and supplied a ``serving`` context
that started a ``bd serve`` HTTP service. The store is files now and has no server, so
``serving`` just yields the project's tracker; ``CHECKOUT``/``REVISION`` remain the pinned
Chufu fixtures the runners use.
"""

from contextlib import contextmanager
from pathlib import Path

from sofa.storage import Beads

CHECKOUT = Path("/workspaces/b-tree")
REVISION = "757a76f0ecff9652e572fd5588a2f8e4abcc7ef9"


@contextmanager
def serving(repo, token=None):
    yield Beads(repo)
