"""Initialize a project-owned Beads store. No experiment, budget or model setup."""

import argparse
import hashlib
import json
import os
import re
import secrets
import select
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from .storage import Beads, BeadsError
from .intake import import_records, proposals
from diwan import Refused


# sofa-78w.12 C8 route record - chosen route: keep the controller-local keepalive (sofa/controller.py,
# Controller.keep_alive) and do NOT add `--proxied-server-idle-timeout 0` to this init argv. Route A is not
# complete for this task: controller.diagnostics and controller.launch open the store with initialize=False, an
# existing store is never re-initialized or rewritten here, and nothing rewrites .beads/metadata.json, so a flag
# added below would reach only stores initialized after the change and would leave C9 (the proxy stays warm for
# every supervised store) unmet without a metadata migration: at least high risk. The persistence check this rests
# on needs bd and could not be run in this step, so it is a failed check, never an assumed fact: in a scratch repo
# run this exact STORE_INIT argv, then read .beads/metadata.json for the key carrying --proxied-server-idle-timeout
# (key name UNVERIFIED: read from the bd CLI, not from a recorded init or metadata read). Escalated, not narrowed.
# Operator decision, 2026-12-10 (vscode): route A rejected; the controller-local keepalive is kept. sofa-78w.12 C3
# ("Disable proxy idle exit in project_store init") therefore does not apply to this init argv, and STORE_INIT
# below stays exactly as recorded: no --proxied-server-idle-timeout pair, no other change.
# Pinned as a regression guard by tests/test_route_record_guard.py (RouteRecordTests): STORE_INIT must equal the
# recorded tuple and must stay free of the idle-timeout flag. project_store runs subprocess.run(list(STORE_INIT)),
# so any injected flag has to change this constant and turns that guard red. sofa/backup.py:99 init_store keeps
# the flag at 0 for restoration, unrelated to this init argv (pinned by BackupInitStoreGuardTests).
STORE_INIT = ("bd", "--sandbox", "init", "--stealth", "--non-interactive", "--skip-hooks", "--skip-agents",
              "--proxied-server", "-p", "sofa")


def command(repo, env, *args):
    if args[0] == "bd":
        p = subprocess.run(args, cwd=repo, env=env, text=True, timeout=120, capture_output=True)
        notice = ("NOTE: bd --json output format will change in v2.0. Set BD_JSON_ENVELOPE=1 "
                  "to opt in early. See docs/reference/json-schema.md for migration details.")
        detail = "\n".join(s for s in p.stderr.splitlines() if s != notice)
        if p.returncode:
            raise ValueError(f"bd {args[1:]} exited {p.returncode}: {detail or p.stdout.strip() or '(no diagnostic)'}")
        if detail:
            print(detail, file=sys.stderr)
        return p.stdout.strip()
    return subprocess.check_output(args, cwd=repo, env=env, text=True, timeout=120).strip()


def project_root(path, env):
    repo = path.expanduser().resolve(strict=True)
    if not repo.is_dir() or not (repo/".git").exists():
        raise ValueError(f"expected the root of a Git working tree: {repo}")
    root = command(repo, env, "git", "rev-parse", "--show-toplevel")
    gitdir, common = command(repo, env, "git", "rev-parse", "--path-format=absolute",
                             "--git-dir", "--git-common-dir").splitlines()
    if Path(root).resolve() != repo or gitdir != common:
        raise ValueError("use the project's primary Git working tree, not a linked worktree")
    return repo


def project_store(repo, env, *, initialize, progress=lambda msg: None, rollback=None):
    """Ensure the project tracker exists under .sofa; return whether it was created."""
    created = not (repo / ".sofa" / "issues").exists()
    if created and not initialize:
        raise ValueError("no project issue store; run sofa init first")
    progress("Opening the project tracker store")
    Beads(repo).tracker.health()
    return created


@contextmanager
def serving(repo, env):
    """The project's tracker: a file store under the checkout's .sofa — no server to start."""
    yield Beads(repo)


def _serve_error(stream):
    stream.flush()
    stream.seek(0)
    tail = stream.read()[-2000:].strip()
    return (": " + tail) if tail else ""


def file_issue(repo, env, title, description):
    """File one trusted internal issue for intake. The runner trusts a record whose source path matches the
    profile's, whose revision is a real commit in the project, and whose entry_sha256 is the body's digest."""
    from .project_config import load_workflow
    from .profile import load_profile
    title = title.strip()
    if not title or not description.strip():
        raise ValueError("expected a nonempty title and description")
    if len(title) > 255:
        raise ValueError("issue title exceeds 255 characters")
    _, template, _ = load_workflow(repo)
    name = template.get("profile") or template.get("planner") or "mvp"
    profile, _versions = load_profile(name=name)
    source = (profile.get("source") or {}).get("path") or "internal"
    revision = command(repo, env, "git", "rev-parse", "HEAD^{commit}")
    metadata = {"sofa": {"schema_version": 1, "source": {
        "path": source, "revision": revision, "entry_sha256": hashlib.sha256(description.encode()).hexdigest()}}}
    with serving(repo, env) as store:
        saved = store.create(title=title, description=description, issue_type="chore",
                             labels=["sofa:q-internal-issues"], metadata=metadata)
    return {"id": saved["id"], "title": title, "source": source, "revision": revision}


def import_chufu(repo, env):
    todo = repo/"TODO.md"
    if todo.is_symlink() or not todo.is_file():
        raise ValueError(f"expected a regular Chufu TODO file: {todo}")
    revision = command(repo, env, "git", "rev-parse", "--verify", "HEAD^{commit}")
    prefix = "sofa"
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", prefix):
        raise ValueError("invalid project issue prefix")
    records = proposals(todo.read_bytes(), revision, prefix=prefix)
    if not records:
        raise ValueError("no Chufu TODO entries to import")
    with serving(repo, env) as store:
        counts = Counter(r["outcome"] for r in import_records(store, records))
    return {"entries": len(records), "created": counts["created"], "reused": counts["reused"]}


def main():
    parser = argparse.ArgumentParser(prog="sofa", description="Manage a project-owned Beads database and workflow.")
    actions = parser.add_subparsers(dest="action", required=True, metavar="{init,import-chufu-todo,launch,shutdown,status}")
    init = actions.add_parser("init", help="initialize project configuration and the local issue database")
    init.add_argument("project", type=Path)
    init.add_argument("--workflow", choices=["chufu", "none"], help="select or reconfigure the project workflow")
    actions.add_parser("import-chufu-todo", help="explicitly import Chufu's working TODO.md").add_argument(
        "project", type=Path)
    filing = actions.add_parser("file", help="file one trusted internal issue for intake")
    filing.add_argument("project", type=Path, nargs="?", default=Path("."),
                        help="the project root (default: the current directory)")
    filing.add_argument("--title", required=True, help="the issue title")
    body = filing.add_mutually_exclusive_group()
    body.add_argument("--description", help="the issue body")
    body.add_argument("--body-file", help="read the issue body from a file, or - for stdin")
    reporting = actions.add_parser("report", help="print a read-only work and ledger status report")
    reporting.add_argument("project", type=Path, nargs="?", default=Path("."),
                           help="the project root (default: the current directory)")
    reporting.add_argument("--json", action="store_true", help="print the report as JSON")
    for name, summary in (("launch", "start the configured project controller"),
                          ("shutdown", "drain and stop the controller"),
                          ("status", "show controller, ready work and health"), ("_controller", None), ("_plan", None)):
        cmd = actions.add_parser(name, **({"help": summary} if summary else {}))
        cmd.add_argument("project", type=Path)
        if name == "launch":
            cmd.add_argument("--step-logs", metavar="DIRECTORY", help="directory for per-attempt transcripts")
            cmd.add_argument("--controller-log", metavar="FILEPATH", help="controller log to rotate and write on startup")
            cmd.add_argument("-v", "--verbose", action="store_true", help="report launch checks and services on stderr")
        if name == "shutdown":
            cmd.add_argument("--force", action="store_true", help="interrupt the current step and hold it for inspection")
        if name == "_controller":
            cmd.add_argument("notify_fd", type=int)
            cmd.add_argument("listener_fd", type=int)
    args = parser.parse_args()
    os.umask(0o077)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "BD_", "BEADS_"))}
    env["BD_NON_INTERACTIVE"] = "1"
    if not shutil.which("bd", path=env["PATH"]):
        env["PATH"] += os.pathsep + str(Path.home()/".local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin")
    try:
        def progress(msg):
            if getattr(args, "verbose", False):
                print(f"sofa launch: {msg}", file=sys.stderr, flush=True)
        progress(f"Checking Git project root: {args.project}")
        repo = project_root(args.project, env)
        env["BEADS_DIR"] = str(repo/".beads")
        if args.action == "_plan":
            from .project_planner import main as plan
            plan()
            return 0
        if args.action == "file":
            if not (repo/".beads").is_dir():
                raise ValueError("no project issue database; run sofa init first")
            if args.description is not None:
                description = args.description
            elif args.body_file not in (None, "-"):
                description = Path(args.body_file).read_text(encoding="utf-8")
            elif not sys.stdin.isatty():
                description = sys.stdin.read()  # a heredoc, a pipe or a redirect
            else:
                raise ValueError("provide the issue body with --description, --body-file, or on stdin")
            print(json.dumps(file_issue(repo, env, args.title, description)))
            return 0
        if args.action == "report":
            from . import report as report_module
            from .project_config import load_workflow, state_dir
            try:
                _cfg, template, _shared = load_workflow(repo)
                from .profile import load_profile
                project = load_profile(name=template.get("profile") or template.get("planner") or "mvp")[0]["project"]
            except Exception:
                project = repo.name
            with serving(repo, env) as store:
                data = report_module.build(store, state_dir(repo)/"ledger.db", state_dir(repo), project)
            print(json.dumps(data, indent=2) if args.json else report_module.render(data))
            return 0
        if args.action not in ("init", "import-chufu-todo"):
            from .controller import lifecycle
            return lifecycle(args.action, repo, env, force=getattr(args, "force", False),
                             notify_fd=getattr(args, "notify_fd", None), listener_fd=getattr(args, "listener_fd", None),
                             step_logs=getattr(args, "step_logs", None), log=getattr(args, "controller_log", None),
                             progress=progress)
        created = project_store(repo, env, initialize=args.action == "init")
        if args.action == "init":
            from .project_config import initialize_config
            config = initialize_config(repo, args.workflow)
            print(f"{'Initialized' if created else 'Reused'} project issue store: {repo/'.sofa/issues'}")
            print("Project configuration:", config)
        else:
            print(json.dumps(import_chufu(repo, env)))
        return 0
    except KeyboardInterrupt:
        if args.action != "launch":
            raise
        print("sofa launch: interrupted; check sofa status before relaunching", file=sys.stderr)
        return 130
    except (ValueError, OSError, ImportError, Refused, BeadsError, subprocess.SubprocessError) as exc:
        print(f"sofa {args.action}: {exc}", file=sys.stderr)
        if args.action == "launch":
            print("Correct the reported check, then rerun sofa launch with -v for startup details.", file=sys.stderr)
        return 1
