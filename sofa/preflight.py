"""Chufu M1.0: read-only preview, validation, and an explicit isolated baseline."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import yaml

from .baseline import run_baseline
from .operator import blockers, resolve
from .preview import preview_entries
from .profile import ROOT, digest, load_profile, load_yaml
from .sandbox import InsideChufu, Sandbox


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--inside-container", action="store_true", help="run directly in the Chufu devcontainer")
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--operator", type=Path, help="operator-owned YAML bindings")
    actions = parser.add_subparsers(dest="action", required=True)
    preview = actions.add_parser("preview", help="read committed TODO entries; never dispatch")
    preview.add_argument("--line", action="append", type=int, required=True,
                         help="select entry containing line; repeatable")
    actions.add_parser("validate", help="check configuration; never activate or dispatch")
    baseline = actions.add_parser("baseline", help="run Chufu checks in a new private worktree")
    baseline.add_argument("--output", type=Path, required=True, help="new host evidence directory")
    baseline.add_argument("--timeout", type=int, help="manual baseline time limit in seconds per check")
    baseline.add_argument("--allow-crc-skip", action="store_true", help="allow only the pinned Chufu WAL CRC skip")
    args = parser.parse_args()
    profile, versions = load_profile()
    args.checkout = args.checkout or (Path(Sandbox.checkout) if args.inside_container else ROOT.parent / "b-tree")
    box = (InsideChufu if args.inside_container else Sandbox)(args.checkout)
    sha = box.revision(args.base)
    snapshot = box.read("git", "show", f"{sha}:TODO.md")
    settings = load_yaml(args.operator.read_bytes()) if args.operator else {}
    errors = blockers(profile, settings, box.capacity())
    result = {"mode": args.action, "container": box.id, "base_revision": sha,
              "source": "TODO.md", "todo_sha256": digest(snapshot), "versions_sha256": versions,
              "configuration_blockers": errors}
    if not errors:
        effective = json.dumps({"profile": resolve(profile, settings), "versions": versions},
                               sort_keys=True, allow_nan=False).encode()
        result["effective_version_sha256"] = digest(effective)
    if args.action == "preview":
        result.update(preview_entries(snapshot, profile, args.line))
    elif args.action == "baseline":
        if args.output.resolve().is_relative_to(args.checkout.resolve()):
            raise ValueError("baseline evidence must be outside the Chufu checkout")
        result["tool_versions"] = {}
        for tool in ("git", "cmake", "clang", "clang-tidy", "cppcheck", "opencode", "python3"):
            result["tool_versions"][tool] = box.read(tool, "--version").decode().strip()
        if args.timeout is not None and args.timeout <= 0:
            raise ValueError("baseline timeout must be positive")
        result = run_baseline(box, args.output, result, snapshot, timeout=args.timeout,
                              allow_crc_skip=args.allow_crc_skip)
    print(json.dumps(result, indent=2, ensure_ascii=True))
    if ((args.action == "validate" and errors) or
            (args.action == "baseline" and result["baseline"] != "passed")):
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError, yaml.YAMLError) as e:
        sys.exit(f"preflight blocked: {e}")
