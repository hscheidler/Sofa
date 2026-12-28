"""Initialize a project-owned Store store. No experiment, budget or model setup."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .storage import Store, StoreError
from .intake import import_records, proposals
from diwan import Refused


# The project store is a plain-file tracker under .sofa, initialised by Store(repo); there is
# no database daemon and no init argv to pin.


def command(repo, env, *args):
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
    Store(repo).tracker.health()
    return created


@contextmanager
def serving(repo, env):
    """The project's tracker: a file store under the checkout's .sofa — no server to start."""
    yield Store(repo)


def _serve_error(stream):
    stream.flush()
    stream.seek(0)
    tail = stream.read()[-2000:].strip()
    return (": " + tail) if tail else ""


def stored_digest(body):
    """Digest of the body as the store persists it, not as the caller passed it in.

    The store strips surrounding whitespace (ottoman Store.create), so a digest of the raw input never
    matched the stored record and dispatch refused the item as "claim or source changed". Computed once
    before the single create so a crash after the write still leaves a correct digest -- no corrective
    second write hides it.
    """
    return hashlib.sha256(body.strip().encode()).hexdigest()


def declared_profile(template):
    """The profile name a workflow template declares, or a refusal naming `profile`.

    One normalization site for every caller in this module: a template that is not a mapping is handed to
    profile_name as an empty mapping, so a malformed workflow reaches the named ValueError instead of raising
    AttributeError from `.get` - the silent-default class these call sites remove. profile_name is imported
    here, not at module scope, so a test that patches sofa.profile still sees its patch take effect.

    The returned name is never compared with the loaded profile's project name: a workflow may declare
    `mvp` while that profile's project is `chufu`, and that difference is legitimate. The only mismatch this
    code base refuses is a declared name against the child env's recomputation of it.

    controller.py's concurrency_limits and scheduled-review branch apply this same Mapping check before calling
    sofa.profile.declared_profile_name, so a malformed workflow is refused or degraded by name at every call
    site instead of raising AttributeError into a silent default (dc-7).
    """
    from .profile import profile_name
    if not isinstance(template, Mapping):
        # A list or a string template has no `.get`: normalizing here keeps the refusal named instead of
        # letting the caller's first lookup raise AttributeError. A Mapping that is not a `dict` (a loader's
        # node wrapper) keeps its declared name instead of being refused as if it declared none.
        template = {}
    return profile_name(template)


def file_issue(repo, env, title, description, *, intake_evidence=None, trivial=False):
    """File one trusted internal issue for intake. The runner trusts a record whose source path matches the
    profile's, whose revision is a real commit in the project, and whose entry_sha256 is the body's digest.
    Optional intake_evidence (complete failing sensor, expected/observed, location, revision) or trivial
    marks a fast-track internal defect for the planner."""
    from .project_config import load_workflow
    from .profile import load_profile
    # NFC before any digest: a decomposed body ("cafe" + U+0301) and its precomposed twin are the
    # same text to a reader but encode to different bytes, so the digest recorded below disagreed
    # with a caller that normalized first and the item could be refused as "claim or source
    # changed". One normalization site, ahead of the digest and the store, keeps entry_sha256
    # stable for both spellings.
    title = unicodedata.normalize("NFC", title).strip()
    description = unicodedata.normalize("NFC", description)
    if not title or not description.strip():
        raise ValueError("expected a nonempty title and description")
    if len(title) > 255:
        raise ValueError("issue title exceeds 255 characters")
    _, template, _ = load_workflow(repo)
    # declared_profile refuses a template that declares neither `profile` nor `planner`, so the silent mvp
    # default is gone: it ran an undeclared workflow under Chufu's bindings. A template that is
    # not a mapping is refused the same way, instead of raising AttributeError from `.get`.
    name = declared_profile(template)
    profile, _versions = load_profile(name=name)
    source = (profile.get("source") or {}).get("path") or "internal"
    revision = command(repo, env, "git", "rev-parse", "HEAD^{commit}")
    sofa = {"schema_version": 1, "source": {
        "path": source, "revision": revision,
        "entry_sha256": stored_digest(description)}}
    if intake_evidence is not None:
        from .improvements import evidence_from_metadata
        if evidence_from_metadata({"intake_evidence": intake_evidence}) is None:
            raise ValueError("intake evidence needs location, test_ref or command, expected and observed")
        sofa["intake_evidence"] = intake_evidence
    if trivial:
        sofa["trivial"] = True
    metadata = {"sofa": sofa}
    with serving(repo, env) as store:
        # The same problem may already be in the system: add this filing's detail to that item instead of
        # creating a second one, so intake is not spent on a duplicate the dedupe step would close later.
        from .planning import add_occurrence, already_filed
        existing = already_filed(store, title, description)
        if existing:
            add_occurrence(store, existing["id"], "Filed again: " + description)
            return {"id": existing["id"], "title": existing.get("title") or title,
                    "source": source, "revision": revision, "reused": True}
        saved = store.create(title=title, description=description, issue_type="chore",
                             labels=["sofa:q-internal-issues"], metadata=metadata)
    return {"id": saved["id"], "title": title, "source": source, "revision": revision}


def _forge_auth(repo, env):
    """The API base and authenticated headers for the repository's forge remote."""
    from . import forge
    from .project_config import state_dir
    op = json.loads((state_dir(repo) / "operator.json").read_text(encoding="utf-8"))
    token = forge.forge_token(op)
    remote = forge.remote(lambda _repo, *args: command(repo, env, "git", *args), repo)
    if not remote or not token:
        raise Refused("pull-request reconciliation needs a forge remote and token")
    return forge.api_base(remote), forge.headers(remote, token)


class _ApiForge:
    """The forge calls the sweep needs, through the repository REST API.

    Uses the same API base and auth headers as the controller and merge step, so
    GitHub and Codeberg work without a separate forge CLI installed on the host.
    """

    def __init__(self, repo, env):
        self.repo = Path(repo)
        self.env = env

    def _request(self, method, path, body=None):
        from .gateway import local_json
        api, headers = _forge_auth(self.repo, self.env)
        data, _ = local_json(api + path, headers, body, 60, allow_empty=True, method=method)
        return data

    def comment(self, number, body):
        self._request("POST", f"/issues/{int(number)}/comments", {"body": body})

    def close(self, number):
        self._request("PATCH", f"/pulls/{int(number)}", {"state": "closed"})

    def closed(self, number):
        """True when the forge already reports this pull request closed or merged.

        A sweep killed between a successful close and the clearing write leaves the marker at
        ``commented`` over a pull request the forge already closed, and re-closing it refuses. The
        recovery state needs a way to tell "already done" from "the forge failed": an unreadable
        answer reads as not closed, so a real failure still reaches the caller as a failure.
        """
        data = self._request("GET", f"/pulls/{int(number)}")
        if not isinstance(data, dict):
            return False
        return bool(data.get("merged")) or str(data.get("state") or "").lower() == "closed"


# Compatibility name for callers and older tests of the pre-API adapter.
_GhForge = _ApiForge


def _forge_closed(forge, number):
    """True when the forge says the pull request is closed already; no probe, or a refusal, reads False."""
    probe = getattr(forge, "closed", None)
    if not callable(probe):
        return False
    try:
        return bool(probe(number))
    except (OSError, subprocess.SubprocessError, Refused, ValueError):
        return False


def _pr_number(sofa):
    """Return the pull-request number a parked waiter carries, or None.

    Promote records the number as ``pr``; older records carry ``pull_request`` or
    ``delivery.pr``. A malformed number is refused by name instead of being sent to the forge.
    """
    candidates = [sofa.get("pr"), sofa.get("pull_request")]
    delivery = sofa.get("delivery")
    if isinstance(delivery, dict):
        candidates.append(delivery.get("pr"))
    for value in candidates:
        if isinstance(value, dict):
            value = value.get("number")
        if value is None:
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise Refused("parked waiter has an unreadable pull-request number") from None
        if number <= 0:
            raise Refused("pull-request number must be positive")
        return number
    return None


def _mark_skipped(store, item_id, reason, skipped, failed):
    """Clear one marker the sweep cannot act on, contained: a refused write is a per-item failure."""
    try:
        store.update(item_id, metadata={"sofa": {"pr_reconcile": "skipped"}})
    except StoreError as exc:
        failed.append({"item": item_id, "pr": None, "stage": "skip", "error": str(exc)})
    else:
        skipped.append({"item": item_id, "reason": reason})


def _reconcile_abandoned(store, item_id, marker, number, skipped, failed):
    """True when the waiter moved on before the close; clear the marker this sweep wrote.

    The per-item live re-read at the top of the loop narrows the race to one item, not to zero: a
    decide can land while the sweep posts the comment, writes the recovery marker or waits on the
    forge. This second read runs immediately before ``forge.close`` so the pull request is not
    closed after its gate was re-approved. The residual window is one forge round-trip and cannot be
    removed without a transaction shared with the operator's decide.
    """
    try:
        live = (store.issue(item_id).get("metadata") or {}).get("sofa") or {}
    except StoreError as exc:
        failed.append({"item": item_id, "pr": number, "stage": "reread", "error": str(exc)})
        return True
    if isinstance(live, dict) and live.get("next_step") == "parked" and live.get("pr_reconcile") == marker:
        return False
    if isinstance(live, dict) and live.get("pr_reconcile") == marker:
        try:
            store.update(item_id, metadata={"sofa": {"pr_reconcile": None}})
        except StoreError as exc:
            failed.append({"item": item_id, "pr": number, "stage": "clear", "error": str(exc)})
            return True
    skipped.append({"item": item_id, "reason": "resumed during the sweep"})
    return True


def reconcile_prs(repo, env, *, forge=None):
    """Comment, close and clear every pull request parked behind a denied or expired gate.

    ``decide`` records ``metadata.sofa.pr_reconcile=pending`` and never reaches the forge itself; this
    sweep is the consumer. It acts only on a waiter still at ``next_step='parked'``: a resumed and
    re-approved waiter keeps the pull request its gate approved, so a marker left on it must not close
    that pull request. The batch listing is a candidate filter only: each candidate is re-read live
    before the forge is reached, so a marker a concurrent resume cleared is never acted on. The sweep
    comments the park reason, closes the pull request, then clears the marker. ``commented`` is the recovery state for a crash between the comment and the close, so a retry
    whose marker write landed closes without posting the reason twice -- that promise holds only once the
    write succeeded, which is why a ``failed`` entry carries the ``stage`` the sweep stopped at
    (``mark-commented`` means the reason was already posted). A ``commented`` marker whose re-close the forge
    refuses because the pull request is already closed clears instead of retrying that stage for ever.
    A marker with an unreadable or missing
    pull-request number is cleared to ``skipped`` rather than left dangling. One item's forge or store
    failure is recorded and the batch continues through the rest of it.
    """
    from .planning import rows
    forge = forge or _ApiForge(repo, env)
    swept, skipped, failed = [], [], []
    with serving(repo, env) as store:
        for item in rows(store, "--all"):
            sofa = (item.get("metadata") or {}).get("sofa") or {}
            if not isinstance(sofa, dict):
                continue
            state = sofa.get("pr_reconcile")
            if state not in ("pending", "commented"):
                continue
            # The batch listing is only a candidate filter. Each candidate is re-read live here, before the
            # parked guard and the forge round-trips below: one sweep spends a gh call per item, so an
            # operator's decide can resume a later waiter while the sweep is still working through earlier
            # ones, and acting on the batch snapshot would then comment on and close a pull request whose gate
            # was just approved. A live marker that moved on (cleared on resume, or already changed) is left
            # alone. The re-read narrows the window to one item, not to zero: the pre-close re-read below is
            # the closest the sweep can get to the forge without a transaction shared with decide.
            try:
                live = (store.issue(item["id"]).get("metadata") or {}).get("sofa") or {}
            except StoreError as exc:
                failed.append({"item": item["id"], "pr": None, "stage": "reread", "error": str(exc)})
                continue
            if not isinstance(live, dict):
                continue
            # A resumed waiter is not parked: the marker is cleared on resume, and this guard keeps a marker
            # already written from reaching the forge after the waiter moved on.
            if live.get("next_step") != "parked" or live.get("pr_reconcile") != state:
                continue
            sofa = live
            decision = sofa.get("decision")
            reason = sofa.get("park_reason")
            if not reason and isinstance(decision, dict):
                reason = decision.get("answer")
            reason = str(reason or "parked by decision")
            try:
                number = _pr_number(sofa)
            except Refused as exc:
                _mark_skipped(store, item["id"], str(exc), skipped, failed)
                continue
            if number is None:
                _mark_skipped(store, item["id"], "no pull-request number", skipped, failed)
                continue
            # Every write sits inside this try: a store refusal on the recovery or the clearing marker is a
            # per-item failure like a forge refusal, so the batch keeps going and the CLI still reports.
            stage = "comment" if state == "pending" else "close"
            try:
                if state == "pending":
                    forge.comment(number, "Sofa parked this pull request: " + reason)
                    stage = "mark-commented"
                    store.update(item["id"], metadata={"sofa": {"pr_reconcile": "commented"}})
                    stage = "close"
                if _reconcile_abandoned(store, item["id"], "commented", number, skipped, failed):
                    continue
                try:
                    forge.close(number)
                except (OSError, subprocess.SubprocessError, Refused, ValueError):
                    # A crash between a successful close and the clearing write leaves the marker at
                    # 'commented' over a pull request the forge already closed, and re-closing refuses.
                    # The forge is the only authority on whether the close landed: a CLOSED/MERGED answer
                    # clears the item, and a failure to answer leaves the refusal standing. This is
                    # consulted for a pending marker too, so a pull request merged out-of-band converges
                    # instead of re-commenting and re-failing on every run.
                    if not _forge_closed(forge, number):
                        raise
                stage = "clear"
                store.update(item["id"], metadata={"sofa": {"pr_reconcile": None}})
            except (OSError, subprocess.SubprocessError, Refused, StoreError, ValueError) as exc:
                failed.append({"item": item["id"], "pr": number, "stage": stage, "error": str(exc)})
                continue
            swept.append({"item": item["id"], "pr": number})
    return {"swept": swept, "skipped": skipped, "failed": failed}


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


def gateway_command(args):
    """The machine-level gateway: read or (re)write its binding, then start, stop or report it."""
    from . import gateway_admin
    if args.endpoint or args.env_file or args.local_base:
        try:
            current = gateway_admin.load_binding()
        except Refused:
            current = {}
        binding = {"endpoint": args.endpoint or current.get("endpoint") or gateway_admin.DEFAULT_ENDPOINT,
                   "env_file": args.env_file or current.get("env_file"),
                   "local_base": args.local_base or current.get("local_base") or gateway_admin.DEFAULT_LOCAL_BASE}
        if not binding["env_file"]:
            raise ValueError("--env-file is required for the first gateway binding")
        gateway_admin.endpoint_parts(binding["endpoint"])
        gateway_admin.save_binding(binding)
    else:
        binding = gateway_admin.load_binding()
    if args.gate_action == "up":
        print(json.dumps(gateway_admin.up(binding, force=args.force)))
    elif args.gate_action == "status":
        print(json.dumps(gateway_admin.status(binding)))
    else:
        print(json.dumps(gateway_admin.down(binding)))
    return 0


def dashboard_context(repo):
    """The project name, ledger path and log directory the dashboard view reads.

    Deliberately unannotated: these are the same configuration lookups main() already makes, and a
    project the operator has not configured yet still gets a readable view -- the name falls back
    to the directory name and the log directory to the tracker's own .sofa/logs, so an absent
    ledger renders as the dashboard's unreadable marker instead of a failed command.
    """
    from .project_config import ledger_path, load_workflow
    try:
        _cfg, template, _shared = load_workflow(repo)
        from .profile import load_profile
        # A non-mapping template is refused the same way an undeclared one is, instead of raising
        # AttributeError from `.get` inside the dashboard's read-only view.
        name = declared_profile(template)
        project = load_profile(name=name)[0]["project"]
    except Exception:
        project = {"name": repo.name}
    try:
        ledger = ledger_path(repo)
    except Exception:
        ledger = repo/".sofa"/"ledger.db"
    return project, ledger, repo/".sofa"/"logs"





def dashboard_command(repo: Path, env: dict[str, str], as_json: bool) -> int:
    """Print the read-only operator dashboard for the project at repo; return the exit code.

    Annotated on purpose: mypy skips the body of an unannotated function, so while this dispatch
    sat inside main() the type check could not see it at all. The tracker is opened through
    serving() and the ledger is read mode=ro inside report._ledger, so a status command never
    writes to the project it reports on.
    """
    from . import dashboard as dashboard_module
    project, ledger, state = dashboard_context(repo)
    with serving(repo, env) as store:
        data = dashboard_module.build(store, ledger, state, project, repo=repo)
    # default=str: the view may carry a Path an operator can still read; a non-JSON leaf must not
    # turn a read-only status command into a traceback.
    print(json.dumps(data, indent=2, default=str) if as_json else dashboard_module.render(data))
    return 0


_PROJECT_HELP = "the project root (default: the current directory)"


def _add_project_argument(parser: argparse.ArgumentParser, documented: bool = False) -> None:
    """Declare the project root once, so one place decides its shape.

    The parsing shape is written once, so the documented and terse site classes
    cannot drift apart in how they parse. ``documented`` changes one thing only:
    whether the root help sentence is printed; it never makes the argument
    argparse-required, so a terse site omits the sentence deliberately.
    """
    # The shape is written once and expanded into both declarations, so the two
    # site classes cannot drift apart in how they parse. The value type is Any
    # because add_argument's keyword values are heterogeneous and the argparse
    # stubs reject a narrower dict at the ** expansion (the type check the last
    # round left failing).
    shape: dict[str, Any] = {"type": Path, "nargs": "?", "default": Path(".")}
    if documented:
        parser.add_argument("project", help=_PROJECT_HELP, **shape)
    else:
        parser.add_argument("project", **shape)


def build_parser():
    """The sofa CLI parser, built without resolving a root or dispatching an action.

    Extracted from main() so a test can pin every subcommand's parsed project
    argument without a Git checkout behind it.
    """
    parser = argparse.ArgumentParser(prog="sofa", description="Manage a project's issue store and workflow.")
    # A subcommand registered with help= is printed under "positional arguments", and
    # tests/sofa/test_project_help_listing_guard.py requires every name listed there to appear in this
    # usage metavar. The metavar is derived from the public choices at the end of this function, so a new
    # registration is named automatically while the internal `_`-prefixed actions stay hidden.
    actions = parser.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init", help="initialize project configuration and the local issue store")
    _add_project_argument(init)
    init.add_argument("--workflow", choices=["sofa", "chufu", "none"],
                      help="select or reconfigure the project workflow")
    importing = actions.add_parser("import-chufu-todo", help="explicitly import Chufu's working TODO.md")
    _add_project_argument(importing)
    filing = actions.add_parser("file", help="file one trusted internal issue for intake")
    _add_project_argument(filing, documented=True)
    # --title is validated at dispatch rather than by argparse: the project root is resolved before
    # any subcommand validates its own arguments, so a bare `sofa file` reports the missing title
    # with the action prefix instead of exiting 2 before the root is known.
    filing.add_argument("--title", help="the issue title")
    filing.add_argument("--evidence", help="JSON object of pinned intake evidence "
                        "(location, test_ref or command, expected, observed, optional revision/scenario)")
    filing.add_argument("--trivial", action="store_true",
                        help="mark an internally logged defect trivial to skip the heavy intake graph")
    body = filing.add_mutually_exclusive_group()
    body.add_argument("--description", help="the issue body")
    body.add_argument("--body-file", help="read the issue body from a file, or - for stdin")
    reporting = actions.add_parser("report", help="print a read-only work and ledger status report")
    _add_project_argument(reporting, documented=True)
    reporting.add_argument("--json", action="store_true", help="print the report as JSON")
    # The dashboard is a read-only view of the same tracker and ledger the report reads, so its
    # project argument, --json flag and default match report's: an operator learns one shape.
    # help= is only printed in the parent `sofa --help` listing; the subparser's own
    # `sofa dashboard --help` prints description=, so the read-only promise must sit in both
    # or the C-cli criterion reads green in the listing and empty in the command itself.
    dashboard = actions.add_parser("dashboard", help="print the read-only operator dashboard",
                                   description="print a read-only operator dashboard: queue, step, "
                                               "controller and ledger status")
    _add_project_argument(dashboard, documented=True)
    dashboard.add_argument("--json", action="store_true", help="print the dashboard as JSON")
    from .dashboard_runtime import DEFAULT_PORT as _DASHBOARD_PORT
    dashboard.add_argument("--port", type=int, default=_DASHBOARD_PORT,
                           help=f"loopback port for the dashboard server (default: {_DASHBOARD_PORT})")
    gateway = actions.add_parser("gateway",
                                 help="run the machine-level LiteLLM gateway shared by every Sofa instance")
    gateway.add_argument("gate_action", choices=["up", "status", "down"])
    gateway.add_argument("--endpoint", metavar="URL", help="gateway URL, http://host:port/v1")
    gateway.add_argument("--env-file", metavar="FILE",
                         help="operator secret file (mode 600) with OPENROUTER_API_KEY")
    gateway.add_argument("--local-base", metavar="URL", help="how the gateway reaches the local model server")
    gateway.add_argument("--force", action="store_true", help="rewrite a changed gateway config")
    for name, summary in (("launch", "start the configured project controller"),
                          ("shutdown", "drain and stop the controller"),
                          ("status", "show controller, ready work and health"), ("_controller", None), ("_plan", None)):
        cmd = actions.add_parser(name, **({"help": summary} if summary else {}))
        _add_project_argument(cmd)
        if name == "launch":
            cmd.add_argument("--step-logs", metavar="DIRECTORY", help="directory for per-attempt transcripts")
            cmd.add_argument("--controller-log", metavar="FILEPATH", help="controller log to rotate and write on startup")
            cmd.add_argument("-v", "--verbose", action="store_true", help="report launch checks and services on stderr")
        if name == "shutdown":
            cmd.add_argument("--force", action="store_true", help="interrupt the current step and hold it for inspection")
        if name == "_controller":
            cmd.add_argument("notify_fd", type=int)
            cmd.add_argument("listener_fd", type=int)
    listing = actions.add_parser("list", help="list project issues")
    # Every project-scoped subcommand takes the optional project root, defaulting to the current directory. The
    # metavar task added `list` without it, so `sofa list` crashed (the dispatch reads args.project) and
    # `sofa list .` was an argparse error - a guard that only checked the usage metavar passed.
    _add_project_argument(listing, documented=True)
    # The table can be capped without a second global flag: --count only shortens the rows the
    # controller's own ordering produced, so the scheduler and the listing still agree on which
    # task comes first. Default zero keeps `sofa list` printing every claimable task; the
    # subparser help text stays unchanged.
    listing.add_argument("--count", type=int, default=0, metavar="N",
                         help="cap the listed rows (default: every claimable task)")
    # No help= on purpose: this action stays dispatchable without adding a line to the parent help
    # listing; the derived usage metavar still names it. description= reaches `reconcile-prs --help`.
    reconciling = actions.add_parser("reconcile-prs",
                                     description="comment and close parked pull requests")
    _add_project_argument(reconciling, documented=True)
    quality = actions.add_parser("quality", description="run and read the quality smell scan")
    quality_actions = quality.add_subparsers(dest="quality_action", required=True)
    quality_scan = quality_actions.add_parser("scan", description="run a quality smell scan now")
    _add_project_argument(quality_scan)
    quality_scan.add_argument("--json", action="store_true", help="print the scan snapshot as JSON")
    quality_scan.add_argument("--refresh-components", action="store_true",
                              help="rediscover the component map before scanning")
    quality_report = quality_actions.add_parser("report", description="print the latest quality report")
    _add_project_argument(quality_report)
    quality_report.add_argument("--format", choices=["markdown", "html", "json"], default="markdown",
                                help="report format (default: markdown)")
    quality_report.add_argument("--json", action="store_true",
                                help="alias for --format=json (kept for compatibility)")
    quality_review = quality_actions.add_parser("review", description="run a quality code-review scan now")
    _add_project_argument(quality_review)
    quality_review.add_argument("--mode", choices=["project", "daily"], default="project",
                                help="project-wide perspectives or the next daily component review")
    quality_review.add_argument("--json", action="store_true", help="print the review summary as JSON")
    # Derived after every registration: a hand-written literal drifts from the parser, and the
    # fault-injection sensor adds a subparser before this point to prove the derivation follows.
    actions.metavar = "{" + ",".join(
        name for name in actions.choices if not name.startswith("_")
    ) + "}"
    return parser


def _utf8_streams():
    """Bind stdin, stdout and stderr to UTF-8 before anything reads or prints.

    A child launched under a legacy locale (PYTHONIOENCODING=cp1252) otherwise decodes a UTF-8
    issue body as cp1252 -- storing mojibake as the body -- and raises UnicodeEncodeError on the
    first non-ASCII print from `file` or `report`. stdin keeps errors="strict": invalid bytes must
    reach _read_stdin as UnicodeDecodeError and be refused with an actionable message, never
    silently rewritten to U+FFFD in the stored body. stdout and stderr use errors="replace" so a
    legacy console still prints a non-ASCII report. A stream with no reconfigure (a StringIO under
    a test, a raw redirected buffer) is skipped, and a stream that refuses the change keeps its
    own encoding: neither turns startup into a traceback.
    """
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "replace"), (sys.stderr, "replace")):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors=errors)
        except (ValueError, OSError, AttributeError):
            continue


def _read_stdin():
    """The issue body on stdin as text, or a named ValueError the caller can act on.

    _utf8_streams makes a decode failure rare, but a stream that could not be reconfigured can
    still raise UnicodeDecodeError; the caller's handler prints a ValueError's message, so it is
    converted here instead of escaping as a bare traceback.
    """
    try:
        return sys.stdin.read()
    except UnicodeDecodeError as exc:
        raise ValueError(f"the issue body on stdin is not valid UTF-8: {exc}") from exc


def main():
    _utf8_streams()
    parser = build_parser()
    args = parser.parse_args()
    os.umask(0o077)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "BD_", "BEADS_"))}
    try:
        def progress(msg):
            if getattr(args, "verbose", False):
                print(f"sofa launch: {msg}", file=sys.stderr, flush=True)
        if args.action == "gateway":
            return gateway_command(args)
        progress(f"Checking Git project root: {args.project}")
        repo = project_root(args.project, env)
        if args.action == "_plan":
            from .project_planner import main as plan
            plan()
            return 0
        if args.action == "file":
            if args.title is None:
                raise ValueError("--title is required to file an issue")
            if not (repo/".sofa"/"issues").is_dir():
                raise ValueError("no project issue store; run sofa init first")
            if args.description is not None:
                description = args.description
            elif args.body_file not in (None, "-"):
                description = Path(args.body_file).read_text(encoding="utf-8")
            elif not sys.stdin.isatty():
                description = _read_stdin()  # a heredoc, a pipe or a redirect
            else:
                raise ValueError("provide the issue body with --description, --body-file, or on stdin")
            evidence = json.loads(args.evidence) if args.evidence else None
            print(json.dumps(file_issue(repo, env, args.title, description,
                                        intake_evidence=evidence, trivial=args.trivial)))
            return 0
        if args.action == "report":
            from . import report as report_module
            from .project_config import ledger_path, load_workflow, state_dir
            try:
                _cfg, template, _shared = load_workflow(repo)
                from .profile import load_profile
                project = load_profile(name=declared_profile(template))[0]["project"]
            except Exception:
                project = repo.name
            with serving(repo, env) as store:
                data = report_module.build(store, ledger_path(repo), state_dir(repo), project)
            print(json.dumps(data, indent=2) if args.json else report_module.render(data))
            return 0
        if args.action == "dashboard":
            if args.json:
                return dashboard_command(repo, env, True)
            # Without --json the dashboard is served over loopback. Pass a provider so each
            # page/API request rebuilds the snapshot through the same read-only serving() seam.
            from . import dashboard as dashboard_module
            from . import dashboard_agent as agent_module
            from . import dashboard_control as control_module
            from . import dashboard_runtime
            from .project_config import state_dir
            project_view, ledger, logs = dashboard_context(repo)

            def snapshot_provider(timezone_name="UTC"):
                with serving(repo, env) as store:
                    return dashboard_module.build(store, ledger, logs, project_view, repo=repo,
                                                  timezone_name=timezone_name)

            control = control_module.ControlSurface(repo, env, ledger)
            agent = agent_module.DashboardAgent(control=control, repo=repo,
                                                ledger_path=ledger,
                                                state_path=state_dir(repo) / "dashboard-agent.json").start()

            def restart_dashboard():
                argv = list(getattr(sys, "orig_argv", [sys.executable, *sys.argv]))
                os.execv(sys.executable, [sys.executable, *argv[1:]])

            def item_detail_provider(item_id):
                try:
                    with serving(repo, env) as store:
                        return dashboard_module.item_detail_from_store(store, item_id, repo=repo)
                except Exception:
                    return None

            try:
                with dashboard_runtime.claim(repo, args.port) as state_file:
                    from .provider_budget import refresh as refresh_provider_budget
                    refresh_provider_budget(repo)
                    dashboard_module.serve(
                        dashboard_module.SnapshotProvider(
                            snapshot_provider,
                            snapshot_provider,
                        ),
                        logs,
                        port=args.port,
                        control=control,
                        agent=agent,
                        state_path=state_file,
                        restart=restart_dashboard,
                        item_detail=item_detail_provider,
                    )
            finally:
                agent.stop()
            return 0
        if args.action == "list":
            # Read-only listing: initialize=False refuses a missing store instead of creating one,
            # so `sofa list` cannot mutate a project it only reports on.
            project_store(repo, env, initialize=False)
            # Lazy imports: a repo with no workflow must fall back to the bare stem listing without
            # dragging the controller and the table renderer in, and a workflow that cannot be
            # resolved degrades to that listing instead of refusing a read-only command.
            try:
                from . import controller, project_config, tasklist
                try:
                    # selection resolves the whole project configuration, so a checkout that carries only
                    # .sofa/project.json refuses there - that refusal is not a missing workflow. The
                    # declared name still reaches controller.workflow, and that call alone decides
                    # between the claimable table and the bare-id fallback.
                    name = str(project_config.selection(repo)[1])
                except (ValueError, OSError, IndexError, KeyError, AttributeError):
                    declared = json.loads((repo/".sofa"/"project.json").read_text(encoding="utf-8"))
                    name = str(declared.get("workflow") or "") if isinstance(declared, dict) else ""
                steps = controller.workflow(name, repo)
            except (ValueError, OSError):
                print("no workflow configured; listing issue ids", file=sys.stderr)
                for path in sorted((repo/".sofa"/"issues").glob("*.md")):
                    print(path.stem)
                return 0
            # The rows come from tasklist.build_queue, the controller's own claim order, so the
            # listing and the scheduler cannot disagree about what would run next.
            print(tasklist.render_table(tasklist.build_queue(Store(repo), steps, args.count)), end="")
            return 0
        if args.action == "reconcile-prs":
            result = reconcile_prs(repo, env)
            print(json.dumps(result))
            return 1 if result["failed"] else 0
        if args.action == "quality":
            from . import quality as quality_module
            if args.quality_action == "scan":
                def quality_progress(message):
                    print(f"quality scan: {message}", file=sys.stderr, flush=True)
                snapshot = quality_module.scan_project(repo, refresh_components=args.refresh_components,
                                                       progress=quality_progress)
                print(json.dumps(snapshot, indent=2, sort_keys=True) if args.json
                      else quality_module.latest_report(repo))
                return 0
            if args.quality_action == "review":
                if args.mode == "project":
                    summary = quality_module.run_project_review(repo)
                else:
                    summary = quality_module.run_daily_review(repo)
                print(json.dumps(summary, indent=2, sort_keys=True) if args.json
                      else f"quality {args.mode} review: {len(summary.get('filed') or [])} filed, "
                           f"{len(summary.get('reused') or [])} reused, {summary.get('leads', 0)} leads")
                return 0
            report_format = "json" if args.json else args.format
            snapshot = quality_module.latest_snapshot(repo)
            if snapshot is None:
                raise ValueError("no quality snapshot yet; run `sofa quality scan` first")
            if report_format == "json":
                print(json.dumps(snapshot, indent=2, sort_keys=True))
            elif report_format == "html":
                from . import quality_html
                print(quality_html.render_repo_html(repo))
            else:
                print(quality_module.latest_report(repo))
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
    except (ValueError, OSError, ImportError, Refused, StoreError, subprocess.SubprocessError) as exc:
        print(f"sofa {args.action}: {exc}", file=sys.stderr)
        if args.action == "launch":
            print("Correct the reported check, then rerun sofa launch with -v for startup details.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # `python -m sofa.project` is the entry point the CLI criterion runs; without this guard the module
    # imported and exited 0 with no help text, so `dashboard --help` looked green while printing nothing.
    sys.exit(main())
