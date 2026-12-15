"""The self-deploy core: the deployable set, the installed revision, and the pending count the
launcher waits on.

`pending()` answers one question: how much of what ships is missing from the installed copy?
Only DEPLOYABLE paths count, so a commit touching `.sofa/` alone (the ledger, transcripts, the
issue store) never asks for a deploy - that is project state, not program. An absent or
unreadable installed revision bootstraps instead of pretending to be current, because a marker
that cannot be read is not evidence of an up-to-date install.
"""

import subprocess
from pathlib import Path

from .project_config import LIB, read_json, state_dir, write_json

# What an install actually ships, as paths rather than files, so a new module under src/ counts
# without this tuple being edited.
DEPLOYABLE = ("src/", "tests/", "config/", "pyproject.toml", "README.md", "docs/",
              "requirements.txt")
# The marker install.py leaves beside the installed package, and the per-project state file.
REVISION_MARKER = ".revision"
STATE_FILE = "deploy.json"


def _git(repo, *args):
    run = subprocess.run(("git", "-C", str(repo), *args), check=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return run.stdout.decode()


def head(repo):
    """The revision `repo` is checked out at."""
    return _git(repo, "rev-parse", "HEAD").strip()


def installed_revision(prefix=None):
    """The revision recorded at install time, or None when the marker is absent.

    `prefix` is the installed `libexec/sofa` directory; a source checkout carries no marker there
    and reads as None, which is what makes `pending()` bootstrap instead of reporting zero.
    """
    root = Path(prefix) if prefix is not None else LIB
    try:
        text = (root / REVISION_MARKER).read_text(encoding="utf-8").strip()
    # ValueError too: a marker whose bytes are not UTF-8 raises UnicodeDecodeError, which is a
    # ValueError and not an OSError. An undecodable marker is an unreadable marker, so it bootstraps
    # here instead of raising past the launcher.
    except (OSError, ValueError):
        return None
    return text or None


def pending(repo):
    """Deployable commits between the installed revision and HEAD.

    A non-zero answer is what makes the launcher deploy. An unreadable marker or a revision this
    checkout cannot resolve returns 1 rather than 0: refusing to claim the installed copy is
    current is the safe direction, and 1 already carries the meaning "deploy".
    """
    # The marker read sits inside the try as well: whatever installed_revision() can raise on a
    # damaged install (not only the faults it already answers None for) becomes the deploy answer 1.
    try:
        installed = installed_revision()
        if not installed:
            return 1
        count = _git(repo, "rev-list", "--count", f"{installed}..HEAD", "--", *DEPLOYABLE)
        return max(int(count.strip()), 0)
    # OSError too: a repo path this process cannot enter (gone, unreadable) is the same "cannot tell,
    # so deploy" answer as a revision git refuses, instead of raising past the launcher.
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 1


def state_path(repo):
    """state_dir(repo)/deploy.json: one state file per project, outside the project tree."""
    return state_dir(repo) / STATE_FILE


def read_state(repo):
    """The last written deploy state, or {} when none was ever written."""
    try:
        state = read_json(state_path(repo))
    except (OSError, ValueError):
        return {}
    # A file that parses but is not one object is not deploy state either; {} keeps the caller's
    # `state.get(...)` reads total instead of failing on a list or a bare string.
    return state if isinstance(state, dict) else {}


def write_state(repo, state):
    """Persist the deploy state privately (mode 600) through the atomic writer."""
    if not isinstance(state, dict):
        raise ValueError("expected a deploy state object")
    path = state_path(repo)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # The mode goes on the temp file before the replace, so deploy.json is never readable by another
    # local user - not in a window, and not permanently after a crash between write and chmod.
    write_json(path, state, mode=0o600)
    path.chmod(0o600)
