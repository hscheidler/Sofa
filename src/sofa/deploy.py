"""The self-deploy core: the deployable set, the installed revision, and the pending count the
launcher waits on.

`pending()` answers one question: how much of what ships is missing from the installed copy?
Only DEPLOYABLE paths count, so a commit touching `.sofa/` alone (the ledger, transcripts, the
issue store) never asks for a deploy - that is project state, not program. An absent or
unreadable installed revision bootstraps instead of pretending to be current, because a marker
that cannot be read is not evidence of an up-to-date install.
"""

import os
import subprocess
import sys
from pathlib import Path

from .activity import activity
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


def _installer(repo=None):
    """The shipped installer's ``install`` action, loaded by name at call time.

    The installer ships beside the ``sofa`` package (``src/install/install.py``), so it is a
    top-level module, not a ``sofa`` submodule: the package-relative spelling named a module that
    does not exist and failed the type check (import-not-found). The call-time lookup keeps this
    module's pending/state readers usable on a host that carries no installer, and keeps the
    controller's lazy import of this module cheap. Installed CLIs may carry no top-level ``install``
    module, so the checkout's own ``src/install/install.py`` is loaded by path as a fallback.
    """
    from importlib import import_module, util
    tried = []
    for name in ("install", "install.install"):
        try:
            module = import_module(name)
        except ImportError:
            tried.append(name)
            continue
        action = getattr(module, "install", None)
        if callable(action):
            return action
        tried.append(name + " (no install action)")
    if repo is not None:
        candidate = Path(repo) / "src" / "install" / "install.py"
        if candidate.is_file():
            try:
                spec = util.spec_from_file_location("sofa_shipped_install", candidate)
                if spec is not None and spec.loader is not None:
                    module = util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    action = getattr(module, "install", None)
                    if callable(action):
                        return action
                    tried.append("repo:src/install/install.py (no install action)")
            except Exception as exc:  # noqa: BLE001 - surface the path failure as a named refusal
                tried.append(f"repo:src/install/install.py ({exc})")
    # A named refusal, not a bare AttributeError: the deploy run records it as deploy.failed with
    # the target kept, so the next launch retries the install instead of exec'ing a stale tree.
    raise ImportError("no shipped installer entry point: tried " + ", ".join(tried))


def install(repo, prefix=None):
    """Install the checkout at ``repo`` through the shipped installer."""
    return _installer(repo)(repo, LIB if prefix is None else prefix)


def _launcher(prefix=None):
    """The launcher an exec restarts: this process's own argv[0], else the installed sofa.

    A relative argv[0] would be resolved against the wrong directory, so only an absolute
    argv[0] is reused; the installed ``bin/sofa`` is the fallback.
    """
    argv0 = sys.argv[0] if sys.argv else ""
    if argv0 and os.path.isabs(argv0):
        return argv0
    base = Path(prefix) if prefix is not None else Path(LIB)
    if base.name == "sofa" and base.parent.name == "libexec":
        base = base.parent.parent
    return str(base / "bin" / "sofa")


def _head_or_none(repo):
    """HEAD when this checkout can resolve it, else None: a revision is recorded, never invented."""
    try:
        text = _git(repo, "rev-parse", "HEAD")
    except Exception:  # noqa: BLE001 - an unreadable revision is not itself a failed deploy
        return None
    return text.strip() if isinstance(text, str) else None


def _failed(repo, recorded, target, exc):
    """Record a failed deploy with the target kept, and log it; a fault here never masks it."""
    try:
        write_state(repo, {**recorded, "state": "failed", "target": target})
    except Exception:  # noqa: BLE001 - the log below is the remaining evidence of the failure
        pass
    try:
        activity("deploy.failed", target=target, reason=str(exc))
    except Exception:  # noqa: BLE001 - recording the failure must not become a second failure
        pass


def run(repo, env=None):
    """Sync origin main, install the result and re-exec the launcher.

    The drained controller calls this once, after it released the project instance. Only a
    recorded deploy intent (``deploying``, or a ``failed`` one the next launch retries) is acted
    on, so an ordinary shutdown never merges or reinstalls. The sync is a fast-forward merge of
    ``origin/main`` and never resets the tree or touches ``.sofa``: project state is not program.
    Any fault leaves ``state=failed`` with the recorded target kept, logs ``deploy.failed`` and
    re-raises without an exec, so the next launch retries the install. ``env`` is accepted for the
    controller's call contract and is not consumed: the re-exec inherits this process's ``os.environ``,
    so a caller must not read the argument as environment isolation or injection.
    """
    repo = Path(repo)
    recorded = read_state(repo)
    if recorded.get("state") not in ("deploying", "failed"):
        return
    target = recorded.get("target")
    try:
        _git(repo, "fetch", "origin", "main")
        _git(repo, "merge", "--ff-only", "origin/main")
        installed = install(repo, LIB)
    except Exception as exc:  # noqa: BLE001 - recorded and logged here, then surfaced to the caller
        _failed(repo, recorded, target, exc)
        raise
    # The record names the revision actually installed: HEAD after the ff-only merge. The intent
    # target stays in `target` and is only the fallback for a checkout whose HEAD cannot be read, so a
    # deploy that merged newer commits never reports the older target as the deployed revision
    # (deployed-revision-records-intent-target-not-synced-head).
    revision = _head_or_none(repo) or target
    write_state(repo, {**recorded, "state": "deployed", "target": target,
                       "deployed_revision": revision, "revision": revision})
    launcher = _launcher(installed)
    # The handoff window belongs to the same failure contract as the sync and the install: an activity
    # or execv fault after the deployed write left the record reading deployed with no pending retry and
    # a contradicting log (handoff-window-fault-leaves-deployed-no-retry,
    # failed-reexec-after-deployed-write-has-no-retry). A fault here rewrites state=failed with the
    # target kept, so the next launch retries the handoff instead of leaving the contradiction.
    try:
        activity("deploy.completed", target=target, revision=revision)
        os.execv(launcher, [launcher, "launch", str(repo)])
    except (OSError, ValueError) as exc:
        _failed(repo, recorded, target, exc)
        raise
