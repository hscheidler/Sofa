"""Import reviewed Chufu TODO entries into an explicitly selected Beads workspace."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from stat import S_ISDIR

from .storage import Beads, BeadsError
from .preview import proposed_issue, select_entries, source_entries


# Git variables that redirect repository discovery. Inherited from the caller they
# make `rev-parse --is-inside-work-tree` answer about a repository other than the
# one named by --checkout, so a bad path validates and the verdict depends on the
# caller's shell instead of on the path.
DISCOVERY_ENV = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_PREFIX",
})


def probe_environment(environ):
    """The environment the read-only work-tree probe runs under: the caller's, minus the variables that
    redirect discovery to another repository (those would make the probe answer about a repository the
    caller's shell names). Variables that only shape discovery of --checkout's own repository
    (GIT_CEILING_DIRECTORIES, GIT_DISCOVERY_ACROSS_FILESYSTEM) are kept, exactly as the rev-parse/show
    calls below inherit them, so the probe and the calls that follow cannot disagree about this path."""
    return {name: value for name, value in environ.items() if name not in DISCOVERY_ENV}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def proposals(snapshot, revision, lines=None, *, prefix="sofa"):
    entries = list(source_entries(snapshot))
    snapshot_hash = sha256(snapshot)
    seen = set()
    records = []
    for entry in entries:
        key = sha256(json.dumps(["chufu", "TODO.md", entry["heading"], entry["title"]],
                                ensure_ascii=False, separators=(",", ":")).encode())
        if key in seen:
            raise ValueError(f"ambiguous TODO identity at line {entry['line']}; distinguish the source titles")
        seen.add(key)
        source = {"path": "TODO.md", "revision": revision, "snapshot_sha256": snapshot_hash,
                  "line": entry["line"], "end_line": entry["end_line"], "heading": entry["heading"],
                  "context": entry["context"], "entry_sha256": sha256(entry["text"].encode())}
        issue = proposed_issue(entry, "internal-issues")
        issue.update(id=prefix + "-" + key[:32], external_ref="chufu:TODO.md:" + key)
        issue["metadata"]["sofa"]["source"] = source
        records.append(issue)
    if lines is None:
        return records
    by_line = {r["metadata"]["sofa"]["source"]["line"]: r for r in records}
    return [by_line[e["line"]] for e in select_entries(entries, lines)]


def _existing(store, record):
    """The stored issue with this record's external ref, if any (the file store has no 409)."""
    ref = record.get("external_ref")
    for item in store.list():
        if ref is not None and item.get("external_ref") == ref:
            return item
    return None


def import_records(store, records):
    for record in records:
        saved = _existing(store, record)
        if saved is None:
            saved = store.create(**record)
            outcome = "created"
        else:
            old = saved.get("metadata", {}).get("sofa", {}).get("source", {})
            new = record["metadata"]["sofa"]["source"]
            if (saved.get("external_ref") != record["external_ref"] or
                    any(old.get(k) != new[k] for k in ("heading", "context", "entry_sha256"))):
                raise ValueError(f"{saved['id']}: source identity or context changed; reconcile before import")
            outcome = "reused"
        yield {"id": saved["id"], "outcome": outcome}


def checkout_stat(checkout):
    """Refuse a --checkout that is absent, unreadable or not a directory, and return its stat() result.

    This runs before any subprocess, so a bad path fails here, naming ``--checkout`` and the path, instead
    of surfacing later as a CalledProcessError from ``rev-parse --verify``.
    """
    try:
        info = checkout.stat()
    except FileNotFoundError as exc:
        # stat() follows symlinks, so a dangling symlink reports
        # FileNotFoundError for a path that is present. Name that cause
        # instead of sending the operator after a path that is there.
        if checkout.is_symlink():
            raise ValueError(f"--checkout {checkout} is a broken symlink; "
                             "name the Chufu checkout that holds TODO.md") from exc
        raise ValueError(f"--checkout {checkout} does not exist; name the "
                         "Chufu checkout that holds TODO.md") from exc
    except OSError as exc:
        raise ValueError(f"--checkout {checkout} cannot be accessed: {exc}") from exc
    # One stat decides both questions: is_dir() would look the path up a second
    # time and could answer about a different inode than the existence check saw.
    if not S_ISDIR(info.st_mode):
        raise ValueError(f"--checkout {checkout} is not a directory; name the "
                         "Chufu checkout that holds TODO.md")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, default=None,
                        help="Chufu checkout holding TODO.md; required, no default")
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--workspace", type=Path, required=True, help="private initialized Beads repository")
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="import the entire offered TODO snapshot")
    group.add_argument("--line", action="append", type=int, help="select by line in the pinned TODO (repeatable)")
    args = parser.parse_args()
    if args.checkout is None:
        parser.error("--checkout is required: name the Chufu checkout that holds TODO.md")
    # Validate --checkout locally, before the git calls that read TODO.md: a
    # missing path or a non-directory is refused before any subprocess runs;
    # a path that is not inside a git work tree is refused by the probe below,
    # after the cheaper workspace guard. The entry point at the bottom of this
    # module turns each ValueError into `intake blocked: {exc}` with a non-zero
    # exit, so a bad path never surfaces as a late CalledProcessError from
    # `rev-parse --verify`.
    # stat(), not exists(): exists() answers False for a path that is present
    # but unreadable (unreadable parent directory, dangling symlink), and the
    # "does not exist" wording would send the operator after a path that is
    # there. checkout_stat() keeps that split and names --checkout and the path
    # for every cause, before the workspace guard and before any git call.
    checkout_stat(args.checkout)
    if args.workspace.resolve().is_relative_to(args.checkout.resolve()):
        # Blocked intake keeps this ValueError: the entry point at the bottom of
        # this module turns it into `intake blocked: {exc}` with a non-zero
        # exit, deliberately not parser.error/exit 2 (so the message prefix and
        # status the guards assert stay stable). --checkout accepts any path git
        # can resolve, including a subdirectory of a work tree; no
        # `rev-parse --show-toplevel` equality check is applied here.
        raise ValueError("use a separate work store outside the Chufu checkout")
    # Read-only work-tree probe: subprocess.run (captured, unchecked) rather
    # than check_output, so a probe failure names the flag and the path
    # instead of escaping as a late CalledProcessError. Only the variables that
    # redirect discovery to another repository are stripped: they would make
    # the probe answer about a repository the caller's shell names, so a bad
    # path could validate. GIT_CEILING_DIRECTORIES and
    # GIT_DISCOVERY_ACROSS_FILESYSTEM shape discovery of --checkout's own
    # repository and are inherited, exactly as the rev-parse/git show calls
    # below inherit them, so a path those calls accept can never be refused by
    # the probe and a path they reject fails here, naming --checkout.
    # DISCOVERY_ENV holds redirection variables only: every other git variable
    # the caller sets shapes discovery the same way for the probe and for the
    # rev-parse/show calls below, so probe and execution cannot disagree about
    # this path.
    probe_argv = ["git", "-C", str(args.checkout), "rev-parse",
                  "--is-inside-work-tree"]
    probe_env = probe_environment(os.environ)
    # Decode the probe's output here with errors="replace" instead of passing
    # text=True: a repository path or a git diagnostic in a non-UTF-8 locale
    # would otherwise raise UnicodeDecodeError out of subprocess and escape the
    # `intake blocked:` channel, naming neither --checkout nor the path. The
    # verdict reads only the ASCII token "true", so a replacement character in
    # a diagnostic string cannot flip it.
    try:
        probe = subprocess.run(probe_argv, capture_output=True, env=probe_env)
    except OSError as exc:
        # git itself could not be launched (not on PATH, not executable): name
        # --checkout, the path and that cause, so the operator is not sent
        # looking for a missing .git directory when the fault is the probe.
        raise ValueError(f"--checkout {args.checkout} could not be probed: git could not be "
                         f"launched ({exc}); name the Chufu checkout that holds TODO.md and "
                         "sits inside a git work tree") from exc
    probed = (probe.stdout or b"").decode("utf-8", "replace").strip()
    if probe.returncode != 0:
        detail = (probe.stderr or b"").decode("utf-8", "replace").strip() or f"git exited {probe.returncode}"
    elif probed != "true":
        detail = f"rev-parse --is-inside-work-tree said {probed!r}"
    else:
        detail = None
    if detail is not None:
        # One refusal channel for every probe outcome, always naming the flag and
        # the offending path; the git detail says which of the two it was (a
        # non-zero exit, or a well-formed `false`), so the operator is not left
        # with a late CalledProcessError from `rev-parse --verify`.
        raise ValueError(f"--checkout {args.checkout} is not inside a git work tree: {detail}; "
                         "name a path inside a git working tree that holds TODO.md")
    git = ["git", "-C", str(args.checkout)]
    revision = subprocess.check_output([*git, "rev-parse", "--verify", "--end-of-options",
                                        args.base + "^{commit}"], text=True).strip()
    snapshot = subprocess.check_output([*git, "show", revision + ":TODO.md"])
    records = proposals(snapshot, revision, args.line)
    store = Beads(args.endpoint, args.token_file, args.workspace)
    for result in import_records(store, records):
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, BeadsError, subprocess.CalledProcessError) as exc:
        sys.exit(f"intake blocked: {exc}")
