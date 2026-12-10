"""Import reviewed Chufu TODO entries into an explicitly selected Beads workspace."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .beads import Beads, BeadsError
from .preview import proposed_issue, select_entries, source_entries


# Git variables that redirect repository discovery. Inherited from the caller they
# make `rev-parse --is-inside-work-tree` answer about a repository other than the
# one named by --checkout, so a bad path validates and the verdict depends on the
# caller's shell instead of on the path.
DISCOVERY_ENV = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_CEILING_DIRECTORIES", "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_PREFIX",
})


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


def import_records(store, records):
    for record in records:
        try:
            saved = store.create(**record)
            outcome = "created"
        except BeadsError as exc:
            if (exc.status, exc.code) != (409, "already_exists"):
                raise
            saved = store.issue(record["id"])
            old = saved.get("metadata", {}).get("sofa", {}).get("source", {})
            new = record["metadata"]["sofa"]["source"]
            if (saved.get("external_ref") != record["external_ref"] or
                    any(old.get(k) != new[k] for k in ("heading", "context", "entry_sha256"))):
                raise ValueError(f"{record['id']}: source identity or context changed; reconcile before import")
            outcome = "reused"
        if saved["id"] != record["id"]:
            raise ValueError("Beads returned a different issue ID")
        yield {"id": saved["id"], "outcome": outcome}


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
    if not args.checkout.exists():
        raise ValueError(f"--checkout {args.checkout} does not exist; name the "
                         "Chufu checkout that holds TODO.md")
    if not args.checkout.is_dir():
        raise ValueError(f"--checkout {args.checkout} is not a directory; name the "
                         "Chufu checkout that holds TODO.md")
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
    # instead of escaping as a late CalledProcessError. The probe runs without
    # the caller's repository-redirecting git variables, so it answers for
    # --checkout rather than for whatever repository the environment names.
    probe_argv = ["git", "-C", str(args.checkout), "rev-parse",
                  "--is-inside-work-tree"]
    probe_env = {name: value for name, value in os.environ.items()
                 if name not in DISCOVERY_ENV}
    try:
        probe = subprocess.run(probe_argv, capture_output=True, text=True,
                               env=probe_env)
    except OSError as exc:
        raise ValueError(f"--checkout {args.checkout}: the git work-tree probe "
                         f"could not be launched: {exc}") from exc
    probed = (probe.stdout or "").strip()
    if probe.returncode != 0:
        detail = (probe.stderr or "").strip() or f"git exited {probe.returncode}"
        raise ValueError(f"--checkout {args.checkout} is not inside a git work tree: {detail}")
    if probed != "true":
        raise ValueError(f"--checkout {args.checkout} is not inside a git work tree: "
                         f"rev-parse --is-inside-work-tree said {probed!r}")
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
