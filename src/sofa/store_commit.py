"""Commit and publish the live work-item store.

The .sofa store changes on almost every step run, and those changes have to reach origin without dragging the
code tree along. Every git command here is limited to SCOPE, so a code edit or the ignored planning lock in
the same worktree is neither counted, committed nor pushed.

pending() feeds due(): a store that is never committed is the defect this module prevents, so the thresholds
are changed-path count and minutes since the last store commit. The project's optional store.commit overrides
are validated in sofa.project_config.commit_settings and read by settings().
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from diwan import Refused
from .project_config import commit_settings, local_file, read_json

SCOPE = ('.sofa/issues', '.sofa/memory', '.sofa/history', '.sofa/quality')
SUBJECT = 'Save the live work-item store'
TIMEOUT_SECONDS = 120
IDENTITY = ('user.name=Sofa', 'user.email=runner@localhost')


def settings(repo):
    """The store commit knobs for a project: {'max_files': 100, 'max_minutes': 60} unless project.json
    overrides them.

    Reads through `local_file` so a linked or missing project.json is refused the same way every other
    project resource is, and validates with `commit_settings` so a bad value is named (a non-int, a bool,
    an unknown key, an out-of-bounds number) instead of reaching the commit loop.
    """
    path = local_file(Path(repo) / ".sofa", "project.json")
    return commit_settings(read_json(path))


def _git(repo, *args, check=True):
    if args and args[0] == "push":
        if any(token in ("--force", "-f") or str(token).startswith("--force-with-lease") for token in args[1:]):
            raise Refused("force push is forbidden: remote history may only advance fast-forward")
    try:
        proc = subprocess.run(
            ['git', '-C', str(repo), *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused('git %s failed in %s: %s' % (' '.join(args), repo, exc)) from exc
    if check and proc.returncode != 0:
        raise Refused('git %s failed in %s: %s' % (' '.join(args), repo, proc.stderr.strip()))
    return proc


def _in_scope(path):
    """True when a repo path is part of the store.

    SCOPE entries are prefixes, not directories: a dated store file such as
    .sofa/issues-00045 only carries live work when it is counted alongside
    .sofa/issues, otherwise a run that appends those files never commits.
    """
    return any(path.startswith(prefix) for prefix in SCOPE)


def _changed_paths(repo):
    """Changed and untracked paths git reports, ignored files excluded."""
    proc = _git(repo, 'status', '--porcelain=v1', '-z', '--untracked-files=all')
    records = proc.stdout.split('\0')
    paths = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if len(record) < 4:
            continue
        status, path = record[:2], record[3:]
        paths.append(path)
        if 'R' in status or 'C' in status:
            index += 1  # -z gives the original path of a rename its own record
    return paths


def pending(repo):
    """Number of store paths whose content differs from HEAD."""
    return len([path for path in _changed_paths(repo) if _in_scope(path)])


def last(repo):
    """Committer timestamp of the newest commit that touched the store."""
    proc = _git(repo, 'log', '-1', '--format=%ct', '--', *SCOPE, check=False)
    if proc.returncode != 0:
        return None
    stamp = proc.stdout.strip()
    return int(stamp) if stamp else None


def due(repo, now, max_files=100, max_minutes=60):
    """True when pending store work has waited long enough or grown enough."""
    count = pending(repo)
    if count == 0:
        return False
    if count >= max_files:
        return True
    stamp = last(repo)
    if stamp is None:
        return True
    return now - stamp >= max_minutes * 60


def save(repo):
    """Commit pending store work and push it; None when nothing is pending.

    A refused push is reconciled through sync(); when sync leaves a reason the caller (the controller)
    handles it as a deferred push/conflict instead of claiming the store was committed.
    """
    paths = [path for path in _changed_paths(repo) if _in_scope(path)]
    if not paths:
        return None
    _git(repo, 'add', '-A', '--', *paths)
    identity = []
    for pair in IDENTITY:
        identity.extend(('-c', pair))
    # Pathspec commit ignores anything else staged in the index, so a caller's staged code change can never
    # ride into the store commit.
    _git(repo, *identity, 'commit', '-m', SUBJECT, '--', *paths)
    pushed = _git(repo, 'push', 'origin', 'main', check=False)
    if pushed.returncode != 0:
        reason = sync(repo)
        if reason:
            raise Refused(reason)
    return _git(repo, 'rev-parse', 'HEAD').stdout.strip()


def sync(repo):
    """Reconcile a refused push without losing the local store commit.

    Returns a reason when the store is left alone: a local commit touching
    files outside SCOPE belongs to the merge step, and a conflicted rebase is
    aborted so the local commit survives untouched.
    """
    fetched = _git(repo, 'fetch', 'origin', 'main', check=False)
    if fetched.returncode != 0:
        return 'fetch of origin/main failed: %s' % fetched.stderr.strip()
    ahead = _ahead_commits(repo)
    if not ahead:
        return None
    if not _store_only(repo, ahead):
        return 'local commits touch files outside %s; left for the merge step' % (SCOPE,)
    rebased = _git(repo, 'rebase', 'origin/main', check=False)
    if rebased.returncode != 0:
        _git(repo, 'rebase', '--abort', check=False)
        return 'store rebase conflicted with origin/main; local commit kept'
    pushed = _git(repo, 'push', 'origin', 'main', check=False)
    if pushed.returncode != 0:
        return 'push refused after rebase: %s' % pushed.stderr.strip()
    return None


def _ahead_commits(repo):
    """Commits HEAD has that origin/main does not."""
    proc = _git(repo, 'rev-list', 'origin/main..HEAD', check=False)
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def _store_only(repo, commits):
    """True when every named commit touches only store paths."""
    for sha in commits:
        shown = _git(repo, 'show', '--name-only', '--format=', sha, check=False)
        if shown.returncode != 0:
            return False
        for line in shown.stdout.splitlines():
            path = line.strip()
            if path and not _in_scope(path):
                return False
    return True
