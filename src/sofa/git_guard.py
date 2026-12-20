"""Central destructive-git guard shared by every Sofa git wrapper.

Push is a narrow positive allowlist: one plain fast-forward push of one branch to one remote.
Force flags, force refspecs (`+...`), deletions, broad/mirror/tag pushes, and direct pushes to
``main`` are refused unless the caller is the dedicated store publisher (``allow_main=True``).
"""
from __future__ import annotations

import re

from diwan import Refused

_GLOBAL_VALUE_OPTIONS = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
    "--super-prefix", "--exec-path",
}
_SAFE_LONG_PUSH_OPTIONS = {"--quiet", "--set-upstream", "--porcelain", "--atomic"}
_SAFE_SHORT_PUSH_OPTIONS = frozenset("qu")
_BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")


def _subcommand(args):
    """Return ``(subcommand, tail)`` from git args that may carry global options."""
    items = [str(a) for a in args]
    i = 0
    while i < len(items):
        token = items[i]
        if token in _GLOBAL_VALUE_OPTIONS:
            i += 2
            continue
        if token.startswith(("--git-dir=", "--work-tree=", "--namespace=", "--config-env=",
                             "--super-prefix=", "--exec-path=")):
            i += 1
            continue
        if token.startswith("-"):
            i += 1
            continue
        return token, items[i + 1:]
    return None, []


def _normalize_branch(ref):
    if ref.startswith("refs/heads/"):
        branch = ref[len("refs/heads/"):]
    elif ref.startswith("refs/"):
        raise Refused("push destination must be a branch under refs/heads: " + ref)
    else:
        branch = ref
    if not branch or not _BRANCH.fullmatch(branch) or ".." in branch or branch.endswith("/"):
        raise Refused("unsafe push destination: " + ref)
    if branch in ("main", "HEAD"):
        return branch
    return branch


def _push_violation(tail, *, allow_main=False):
    positional = []
    end_options = False
    for token in tail:
        if not end_options and token == "--":
            end_options = True
            continue
        if not end_options and token.startswith("--"):
            name = token.split("=", 1)[0]
            if name.startswith("--force"):
                return "force push is forbidden: remote history may only advance fast-forward"
            if name in ("--delete", "--mirror", "--prune", "--all", "--tags"):
                return "destructive or broad push is forbidden: " + name
            if name not in _SAFE_LONG_PUSH_OPTIONS:
                return "unsupported push option: " + name
            continue
        if not end_options and token.startswith("-") and token != "-":
            chars = token[1:]
            if "f" in chars:
                return "force push is forbidden: remote history may only advance fast-forward"
            if "d" in chars:
                return "deletion push is forbidden"
            if not chars or any(ch not in _SAFE_SHORT_PUSH_OPTIONS for ch in chars):
                return "unsupported push option: " + token
            continue
        positional.append(token)
    if len(positional) < 2:
        return "push requires an explicit remote and one destination refspec"
    if len(positional) > 2:
        return "push may name only one destination refspec"
    remote, refspec = positional
    if not remote or remote.startswith("-"):
        return "unsafe push remote: " + remote
    if refspec.startswith("+"):
        return "force push refspec is forbidden"
    if refspec.startswith(":"):
        return "deletion push is forbidden"
    if "*" in refspec:
        return "wildcard push refspec is forbidden"
    if ":" in refspec:
        source, dest = refspec.split(":", 1)
        if not source or not dest:
            return "push refspec must name a source and destination"
    else:
        dest = refspec
    branch = _normalize_branch(dest)
    if branch == "main" and not allow_main:
        return "refusing to push directly to main"
    return None


def forbid_destructive_git(args, *, allow_main=False):
    """Raise Refused when a git argument vector contains a forbidden push shape."""
    command, tail = _subcommand(args)
    if command != "push":
        return
    violation = _push_violation(tail, allow_main=allow_main)
    if violation:
        raise Refused(violation)
